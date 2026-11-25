"""Escolhe os melhores trechos pra corte usando regras (sem IA):
palavras-chave, volume/ênfase do pregador, frase de gancho, ritmo de fala e confiança da transcrição."""
import numpy as np

from .util import normalizar


def frases(palavras, pausa=0.8):
    out, atual = [], []
    for i, w in enumerate(palavras):
        atual.append(w)
        prox = palavras[i + 1] if i + 1 < len(palavras) else None
        if prox is None or w["w"][-1:] in ".!?" or prox["s"] - w["e"] > pausa:
            out.append({"s": atual[0]["s"], "e": atual[-1]["e"], "palavras": atual,
                        "texto": " ".join(x["w"] for x in atual)})
            atual = []
    return out


def _percentil(v):
    v = np.asarray(v, dtype=float)
    if len(v) < 2 or np.ptp(v) == 0:
        return np.full(len(v), 0.5)
    return v.argsort().argsort() / (len(v) - 1)


def candidatos(palavras, db, janela_db, mapa, cfg):
    fr = frases(palavras)
    kw = {normalizar(k): float(v) for k, v in cfg["palavras_chave"].items()}
    ganchos = [normalizar(g) for g in cfg["ganchos"]]
    db = np.asarray(db)
    ref = np.median(db[db > -60]) if (db > -60).any() else -30

    cands = []
    for i in range(len(fr)):
        for j in range(i, len(fr)):
            s, e = fr[i]["s"], fr[j]["e"]
            dur = mapa.duracao_entre(s, e)  # duração real do corte (sem pausas)
            if dur > cfg["duracao_max"]:
                break
            if dur < cfg["duracao_min"]:
                continue
            ws = [w for f in fr[i:j + 1] for w in f["palavras"]]
            texto = " ".join(w["w"] for w in ws)
            norm = f" {normalizar(texto)} "
            c_kw = sum(peso * norm.count(f" {k} ") for k, peso in kw.items()) / (dur / 30)
            fatia = db[int(s / janela_db): int(e / janela_db) + 1]
            fatia = fatia[fatia > -60]
            c_en = float(np.percentile(fatia, 75) - ref) if len(fatia) else -10
            abertura = normalizar(fr[i]["texto"])
            c_gan = (1.0 if fr[i]["texto"].endswith("?") else 0) + \
                    (1.0 if any(abertura.startswith(g) for g in ganchos) else 0)
            c_rit = len(ws) / max(dur, 1)
            c_conf = float(np.mean([w["p"] for w in ws]))
            c_final = 0.3 if fr[j]["texto"][-1:] in ".!" else 0
            cands.append({"s": s, "e": e, "dur": round(dur, 1), "texto": texto,
                          "abertura": fr[i]["texto"], "_kw": c_kw, "_en": c_en,
                          "_gan": c_gan + c_final, "_rit": c_rit, "_conf": c_conf})
    if not cands:
        return []

    p = cfg["pesos"]
    notas = (p["palavras"] * _percentil([c["_kw"] for c in cands])
             + p["energia"] * _percentil([c["_en"] for c in cands])
             + p["gancho"] * _percentil([c["_gan"] for c in cands])
             + p["ritmo"] * _percentil([c["_rit"] for c in cands])
             + p["confianca"] * _percentil([c["_conf"] for c in cands]))
    for c, n in zip(cands, notas):
        c["nota"] = round(float(n) * 100, 1)
        # trecho com transcrição muito incerta costuma ser louvor/música -> derruba
        if c["_conf"] < 0.55:
            c["nota"] *= 0.5
    return sorted(cands, key=lambda c: -c["nota"])


def escolher(cands, qtd, separacao):
    escolhidos = []
    for c in cands:
        if all(c["e"] + separacao < x["s"] or c["s"] > x["e"] + separacao for x in escolhidos):
            escolhidos.append(c)
        if len(escolhidos) >= qtd:
            break
    return escolhidos
