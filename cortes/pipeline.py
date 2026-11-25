"""Duas etapas, com revisão do Claude no meio:

  preparar   vídeo -> transcrição + candidatos + revisao_base.txt (texto compacto pro Claude ler)
  [Claude]   lê revisao_base.txt e escreve revisao.json (correções, onde começa/termina a
             pregação, cortes escolhidos, títulos e descrições)
  finalizar  aplica revisao.json -> pregação editada + cortes verticais + publicacao.md

Sem revisao.json, `finalizar` usa a escolha automática (modo 100% script).
"""
import csv
import re
from pathlib import Path

from . import editar, selecionar, transcrever, vertical
from .util import duracao, hms, ler_json, normalizar, salvar_json, slug


def _tempo(txt):
    """'12:30' / '1:02:30' / 750 -> segundos"""
    if isinstance(txt, (int, float)):
        return float(txt)
    s = 0.0
    for p in str(txt).strip().split(":"):
        s = s * 60 + float(p)
    return s


def _paths(pasta):
    pasta = Path(pasta)
    tmp = pasta / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    return pasta, tmp, tmp / "audio.wav", pasta / "transcricao.json"


# ----------------------------------------------------------------- etapa 1
def preparar(video, pasta, cfg):
    pasta, tmp, wav, tj = _paths(pasta)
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

    ed, ct = cfg["edicao"], cfg["cortes"]
    dur = duracao(video)
    segs = editar.segmentos_fala(palavras, dur, ed["pausa_max"], ed["folga"], ed["fps"])
    mapa = editar.Mapa(segs)
    db, jan = transcrever.energia(str(wav))
    cands = selecionar.candidatos(palavras, db, jan, mapa, ct)
    top = selecionar.escolher(cands, ct["quantidade"] * 3, ct["separacao_min"])
    salvar_json([{k: v for k, v in c.items() if not k.startswith("_")} for c in top],
                pasta / "candidatos.json")
    _revisao_base(palavras, top, dur, pasta / "revisao_base.txt")
    transcrever.texto_corrido(palavras, pasta / "transcricao.txt")
    print(f"== Preparado. Próximo passo: revisar {pasta / 'revisao_base.txt'}", flush=True)


def _revisao_base(palavras, cands, dur, caminho, bloco=20):
    """Transcrição compacta: uma linha a cada ~20s, marcando trechos duvidosos.
    ⚠ = Whisper inseguro (palavra provavelmente errada ou música/louvor)."""
    linhas = [f"# duracao {hms(dur)} | {len(palavras)} palavras",
              "# formato: [inicio] (confianca) texto   ⚠ = baixa confiança, (?) = palavra duvidosa", ""]
    atual, ini = [], None
    for w in palavras:
        if ini is None:
            ini = w["s"]
        atual.append(w)
        if w["e"] - ini >= bloco and w["w"][-1:] in ".!?,":
            linhas.append(_linha(atual, ini))
            atual, ini = [], None
        elif w["e"] - ini >= bloco * 1.6:
            linhas.append(_linha(atual, ini))
            atual, ini = [], None
    if atual:
        linhas.append(_linha(atual, ini))
    # buracos sem fala longos (louvor sem letra reconhecida, intervalo…)
    linhas += ["", "# candidatos automáticos (nota | inicio-fim | abertura)"]
    for c in sorted(cands, key=lambda x: x["s"]):
        linhas.append(f"{c['nota']:5.1f} | {hms(c['s'])}-{hms(c['e'])} | {c['abertura'][:80]}")
    Path(caminho).write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _linha(ws, ini):
    conf = sum(w["p"] for w in ws) / len(ws)
    txt = " ".join(w["w"] + ("(?)" if w["p"] < 0.4 else "") for w in ws)
    return f"[{hms(ini)}] ({conf:.2f}){' ⚠' if conf < 0.6 else ''} {txt}"


# ----------------------------------------------------------------- etapa 2
def aplicar_correcoes(palavras, correcoes):
    """correcoes: {"texto errado": "texto certo"} — aceita expressões de várias palavras."""
    if not correcoes:
        return palavras
    regras = [(normalizar(a).split(), b.split()) for a, b in correcoes.items() if normalizar(a)]
    out, i = [], 0
    norm = [normalizar(w["w"]) for w in palavras]
    while i < len(palavras):
        for errado, certo in regras:
            n = len(errado)
            if norm[i:i + n] == errado:
                s, e = palavras[i]["s"], palavras[i + n - 1]["e"]
                fim_pont = re.findall(r"[.,!?;:]+$", palavras[i + n - 1]["w"])
                passo = (e - s) / len(certo)
                for k, t in enumerate(certo):
                    if k == len(certo) - 1 and fim_pont and not re.search(r"[.,!?;:]$", t):
                        t += fim_pont[0]
                    out.append({"w": t, "s": round(s + k * passo, 3),
                                "e": round(s + (k + 1) * passo, 3), "p": 1.0})
                i += n
                break
        else:
            out.append(palavras[i])
            i += 1
    return out


def finalizar(video, pasta, cfg, revisao=None):
    video = str(Path(video).resolve())
    pasta, tmp, wav, tj = _paths(pasta)
    (pasta / "cortes").mkdir(exist_ok=True)
    ed, ct, lg = cfg["edicao"], cfg["cortes"], cfg["legenda"]
    rev = ler_json(revisao) if revisao else {}

    palavras = aplicar_correcoes(ler_json(tj), rev.get("correcoes"))
    dur = duracao(video)
    ini_p, fim_p = 0.0, dur
    if rev.get("pregacao"):
        ini_p, fim_p = _tempo(rev["pregacao"]["inicio"]), _tempo(rev["pregacao"]["fim"])
    pal_preg = [w for w in palavras if ini_p <= w["s"] < fim_p]

    segs = editar.segmentos_fala(pal_preg, dur, ed["pausa_max"], ed["folga"], ed["fps"])
    mapa = editar.Mapa(segs)
    print(f"== Pregação {hms(ini_p)}–{hms(fim_p)}: {hms(fim_p - ini_p)} -> {hms(mapa.total)} "
          f"de fala ({len(segs)} trechos)", flush=True)
    transcrever.srt(pal_preg, pasta / "transcricao_revisada.srt")
    transcrever.texto_corrido(pal_preg, pasta / "transcricao.txt")

    if ed.get("gerar_editada", True):
        out = pasta / "pregacao_editada.mp4"
        print("== Renderizando pregação editada…", flush=True)
        editar.renderizar(video, segs, str(out), ed, crf=22)
        transcrever.srt(pal_preg, pasta / "pregacao_editada.srt", mapear=mapa)

    # cortes: os do Claude (revisao.json) ou os automáticos
    if rev.get("cortes"):
        escolhidos = [{"s": _tempo(c["inicio"]), "e": _tempo(c["fim"]), "nota": "revisado",
                       "titulo": c.get("titulo", ""), "descricao": c.get("descricao", ""),
                       "texto_tela": c.get("texto_tela", "")} for c in rev["cortes"]]
    else:
        wav.exists() or transcrever.extrair_audio(video, wav)
        db, jan = transcrever.energia(str(wav))
        cands = selecionar.candidatos(pal_preg, db, jan, mapa, ct)
        escolhidos = selecionar.escolher(cands, ct["quantidade"], ct["separacao_min"])

    for p in (pasta / "cortes").glob("*.mp4"):
        p.unlink()
    linhas = []
    for n, c in enumerate(sorted(escolhidos, key=lambda x: x["s"]), 1):
        ws = [w for w in palavras if c["s"] - 0.05 <= w["s"] <= c["e"]]
        if not ws:
            continue
        texto = " ".join(w["w"] for w in ws)
        nome = f"{n:02d}_{slug(c.get('titulo') or texto, 35)}"
        ini, sub = editar.recortar(segs, c["s"], c["e"], ed["fps"])
        if not sub:
            continue
        mapa_c = editar.Mapa(sub, deslocamento=ini)
        topo = c.get("texto_tela") or ct.get("marca", "")
        ass = tmp / f"{nome}.ass"
        vertical.gerar_ass(ws if rev.get("legenda", lg.get("ativa", True)) else [], mapa_c, ass, lg, ct["formato"], topo, mapa_c.total)
        print(f"== Corte {n}: {hms(c['s'])}–{hms(c['e'])} ({mapa_c.total:.0f}s)", flush=True)
        editar.renderizar(video, sub, str(pasta / "cortes" / f"{nome}.mp4"), ed,
                          vertical.cadeia(ct["formato"], ass, ct.get("crop_x", 0.5)),
                          ss=ini, t=sub[-1][1] + 0.1)
        frase = re.split(r"(?<=[.!?])\s", texto)[0][:150]
        linhas.append({"arquivo": f"{nome}.mp4", "inicio": hms(c["s"]), "fim": hms(c["e"]),
                       "duracao_s": round(mapa_c.total),
                       "titulo": c.get("titulo") or frase,
                       "descricao": (c.get("descricao") or frase) + f"\n\n{lg['hashtags']}",
                       "texto": texto})

    with open(pasta / "cortes" / "cortes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]) if linhas else ["arquivo"], delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    _publicacao(pasta / "publicacao.md", rev.get("editada"), linhas)
    print(f"== Pronto: {pasta}", flush=True)
    return linhas


def _publicacao(caminho, editada, linhas):
    md = ["# Textos pra publicar", ""]
    if editada:
        md += ["## Pregação completa (YouTube)", f"**Título:** {editada.get('titulo', '')}", "",
               editada.get("descricao", ""), ""]
    for l in linhas:
        md += [f"## {l['arquivo']}  ({l['inicio']}–{l['fim']}, {l['duracao_s']}s)",
               f"**Título:** {l['titulo']}", "", l["descricao"], ""]
    Path(caminho).write_text("\n".join(md), encoding="utf-8")


def processar(video, pasta, cfg, revisao=None):
    """Modo 100% script (sem revisão): prepara e finaliza direto."""
    preparar(video, pasta, cfg)
    return finalizar(video, pasta, cfg, revisao)
