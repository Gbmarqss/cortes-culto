"""Orquestra tudo: vídeo bruto -> transcrição -> pregação editada -> cortes verticais."""
import csv
import re
from pathlib import Path

from . import editar, selecionar, transcrever, vertical
from .util import duracao, hms, ler_json, salvar_json, slug


def _tempo(txt):
    """'12:30' ou '1:02:30' -> segundos"""
    s = 0.0
    for p in txt.strip().split(":"):
        s = s * 60 + float(p)
    return s


def processar(video, pasta, cfg, manual=None):
    video, pasta = str(Path(video).resolve()), Path(pasta)
    (pasta / "cortes").mkdir(parents=True, exist_ok=True)
    tmp = pasta / ".tmp"
    tmp.mkdir(exist_ok=True)
    ed, ct, lg = cfg["edicao"], cfg["cortes"], cfg["legenda"]

    # 1) áudio + transcrição (cacheada: rodar de novo não retranscreve)
    wav, tj = tmp / "audio.wav", pasta / "transcricao.json"
    if not wav.exists():
        transcrever.extrair_audio(video, wav)
    if tj.exists():
        palavras = ler_json(tj)
    else:
        print("== Transcrevendo (Whisper local)…", flush=True)
        palavras = transcrever.transcrever(str(wav), cfg["transcricao"])
        salvar_json(palavras, tj)
    if not palavras:
        raise RuntimeError("Nenhuma fala detectada no vídeo.")
    transcrever.srt(palavras, pasta / "transcricao_original.srt")
    transcrever.texto_corrido(palavras, pasta / "transcricao.txt")

    dur = duracao(video)
    segs = editar.segmentos_fala(palavras, dur, ed["pausa_max"], ed["folga"], ed["fps"])
    mapa = editar.Mapa(segs)
    print(f"== {hms(dur)} de vídeo -> {hms(mapa.total)} de fala "
          f"({len(segs)} trechos, {100 * (1 - mapa.total / dur):.0f}% cortado)", flush=True)

    # 2) pregação inteira editada (sem silêncios, áudio normalizado)
    if ed.get("gerar_editada", True):
        out = pasta / "pregacao_editada.mp4"
        if not out.exists():
            print("== Renderizando pregação editada…", flush=True)
            editar.renderizar(video, segs, str(out), ed, crf=22)
        transcrever.srt(palavras, pasta / "pregacao_editada.srt", mapear=mapa)

    # 3) escolha dos cortes
    db, jan = transcrever.energia(str(wav))
    if manual:
        escolhidos = []
        for faixa in manual.split(","):
            a, b = (_tempo(x) for x in faixa.split("-"))
            ws = [w for w in palavras if a <= w["s"] < b]
            escolhidos.append({"s": a, "e": b, "dur": round(mapa.duracao_entre(a, b), 1),
                               "nota": "manual", "texto": " ".join(w["w"] for w in ws),
                               "abertura": " ".join(w["w"] for w in ws[:12])})
    else:
        cands = selecionar.candidatos(palavras, db, jan, mapa, ct)
        escolhidos = selecionar.escolher(cands, ct["quantidade"], ct["separacao_min"])
        salvar_json([{k: v for k, v in c.items() if not k.startswith("_")} for c in cands[:30]],
                    pasta / "candidatos.json")

    # 4) render de cada corte
    linhas = []
    for n, c in enumerate(sorted(escolhidos, key=lambda x: x["s"]), 1):
        nome = f"{n:02d}_{slug(c['abertura'], 35)}"
        ini, sub = editar.recortar(segs, c["s"], c["e"], ed["fps"])
        if not sub:
            continue
        mapa_c = editar.Mapa(sub, deslocamento=ini)
        ws = [w for w in palavras if c["s"] - 0.05 <= w["s"] <= c["e"]]
        ass = tmp / f"{nome}.ass"
        vertical.gerar_ass(ws, mapa_c, ass, lg, ct["formato"], ct.get("marca", ""), mapa_c.total)
        print(f"== Corte {n}: {hms(c['s'])}–{hms(c['e'])} ({mapa_c.total:.0f}s) nota {c['nota']}", flush=True)
        editar.renderizar(video, sub, str(pasta / "cortes" / f"{nome}.mp4"), ed,
                          vertical.cadeia(ct["formato"], ass, ct.get("crop_x", 0.5)),
                          ss=ini, t=sub[-1][1] + 0.1)
        frase = re.split(r"(?<=[.!?])\s", c["texto"])[0][:150]
        linhas.append({"arquivo": f"{nome}.mp4", "inicio": hms(c["s"]), "fim": hms(c["e"]),
                       "duracao_s": round(mapa_c.total), "nota": c["nota"],
                       "legenda_post": f"{frase}\n\n{lg['hashtags']}", "texto": c["texto"]})

    with open(pasta / "cortes" / "cortes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]) if linhas else ["arquivo"], delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    for p in tmp.iterdir():
        p.unlink()
    tmp.rmdir()
    print(f"== Pronto: {pasta}", flush=True)
    return linhas
