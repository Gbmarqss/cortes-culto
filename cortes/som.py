"""Correção de som de cantata/musical: conserta o que estourou e equilibra o volume, sem achatar a música.

1. Estouro: acha o teto onde os picos foram cortados e reconstrói a onda acima dele (adeclip).
2. Volume: um "dedo no fader" lento segura o trecho alto demais e levanta a fala baixa; silêncio não é levantado.
3. Pancada: compressor rápido e leve só nos picos (palma, grito, microfone batido), antes do limitador final."""
import subprocess
from pathlib import Path

import numpy as np

SR = 48000


def estouros(wav):
    """(teto, segundos estourados). Som cortado amontoa picos num teto e não tem nada acima dele; som limpo só rareia.
    Olhar o acúmulo (e não topos retos) funciona mesmo depois do AAC, que ondula o topo."""
    import soundfile as sf
    passo, base = np.log(1.02), 1e-3          # faixas de 2%
    h, por_s = np.zeros(420), []
    for x in sf.blocks(str(wav), blocksize=SR, dtype="float32", always_2d=True):
        y = np.abs(x)
        pk = y[1:-1][(y[1:-1] >= y[:-2]) & (y[1:-1] > y[2:]) & (y[1:-1] > 0.02)]
        hs = np.bincount(np.clip(np.log(pk / base) / passo, 0, 419).astype(int), minlength=420)
        h += hs
        por_s.append(hs)
    for b in range(419 - 6, 160, -1):          # de cima pra baixo: o primeiro amontoado é o teto
        monte, antes, acima = h[b - 1: b + 2].sum(), h[b - 6: b - 3].sum(), h[b + 3:].sum()
        if monte >= 60 and monte > 1.5 * antes and acima < 0.15 * monte and h[b] == h[b - 2: b + 3].max():
            return base * np.exp((b + 0.5) * passo), [i for i, q in enumerate(por_s) if q[b - 1:].sum() >= 5]
    return None, []


def _fader(wav, forca, sobe, desce):
    """Curva de ganho (dB, 10 por segundo): aproxima cada trecho do volume típico da peça."""
    import soundfile as sf
    from scipy.ndimage import gaussian_filter1d, minimum_filter1d
    from scipy.signal import butter, sosfilt
    sos, zi, e = butter(2, 120, "high", fs=SR, output="sos"), None, []      # sem o grave: volume percebido
    for x in sf.blocks(str(wav), blocksize=SR // 10, dtype="float32", always_2d=True):
        m = x.mean(1)
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        m, zi = sosfilt(sos, m, zi=zi)
        e.append(float((m ** 2).mean()))
    e = np.array(e)
    db = 10 * np.log10(gaussian_filter1d(e, 12, mode="nearest") + 1e-10)     # ~3 s de memória
    ativo = db > max(np.percentile(db, 95) - 32, -60)
    ref = np.median(db[ativo])
    g = np.where(ativo, np.clip((ref - db) * forca, -desce, sobe), np.nan)
    idx = np.arange(len(g))
    ok = ~np.isnan(g)
    g = np.interp(idx, idx[ok], g[ok])
    g = np.where(ativo, g, np.minimum(g, 0))                                 # não sobe chiado no silêncio
    g = np.minimum(g, minimum_filter1d(g, 15) + 1.5)                         # antecipa a descida: o susto não passa
    return gaussian_filter1d(g, 8, mode="nearest"), db, ativo


def corrigir(wav, cfg=None):
    """Corrige o wav no lugar. cfg (filme.json "som"): {"forca", "sobe", "desce", "estouro"}."""
    import soundfile as sf
    cfg, wav = cfg or {}, Path(wav)
    teto, ruins = estouros(wav) if cfg.get("estouro", True) else (None, [])
    tmp = wav.with_suffix(".limpo.wav")
    if teto:                                   # deixa o topo reto de novo (o AAC ondulou) pro adeclip achar e refazer
        reto = wav.with_suffix(".reto.wav")
        with sf.SoundFile(str(reto), "w", SR, 2, subtype="FLOAT", format="RF64") as out:
            for x in sf.blocks(str(wav), blocksize=SR * 10, dtype="float32", always_2d=True):
                out.write(np.clip(x, -0.97 * teto, 0.97 * teto) * 0.5)      # folga: a ponta refeita passa do corte
        reto.replace(wav)
    af = ("adeclip=w=55:o=75:t=10," if teto else "") + "highpass=f=35"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af", af, "-c:a", "pcm_f32le", "-rf64", "auto", str(tmp)], check=True)
    g, db, ativo = _fader(tmp, cfg.get("forca", 0.5), cfg.get("sobe", 6), cfg.get("desce", 8))
    t = np.arange(len(g)) * (SR // 10) + SR // 20
    with sf.SoundFile(str(wav), "w", SR, 2, subtype="FLOAT", format="RF64") as out:
        n = 0
        for x in sf.blocks(str(tmp), blocksize=SR * 10, dtype="float32", always_2d=True):
            out.write(x * (10 ** (np.interp(np.arange(n, n + len(x)), t, g) / 20))[:, None].astype(np.float32))
            n += len(x)
    tmp.unlink()
    faixa = lambda v: np.percentile(v[ativo], 95) - np.percentile(v[ativo], 10)
    print(f"   Som: {len(ruins)} s com estouro, reconstruído(s)"
          + (f" (primeiros em {', '.join(f'{r // 60}:{r % 60:02d}' for r in ruins[:6])})" if ruins else "")
          + f"; diferença entre alto e baixo {faixa(db):.0f} -> {faixa(db + g):.0f} dB", flush=True)
    return ruins
