"""Efeitos sonoros gerados por código (síntese): não usam gravação de ninguém, então não têm copyright.

Cada efeito tem um "ponto" (o instante do pico) que é o que casa com o momento da cena:
a subida TERMINA nele, o impacto COMEÇA nele, o sopro PASSA por ele."""
import subprocess

import numpy as np

SR = 48000


def _ruido(dur, freq, larg, env, semente):
    """Ruído estéreo com cor que muda no tempo: freq(u) e larg(u) em Hz/oitavas, env(u) 0..1, u = 0..1."""
    from scipy.signal import istft, stft
    n = int(dur * SR)
    x = np.random.default_rng(semente).standard_normal((2, n))
    f, t, Z = stft(x, SR, nperseg=2048, noverlap=1536)
    u = np.clip(t / dur, 0, 1)
    of = np.log2(np.maximum(f, 20))[:, None]
    Z *= np.exp(-0.5 * ((of - np.log2(freq(u))[None]) / larg(u)[None]) ** 2)[None]
    y = istft(Z, SR, nperseg=2048, noverlap=1536)[1][:, :n]
    y = np.pad(y, ((0, 0), (0, n - y.shape[1])))
    return (y * env(np.linspace(0, 1, n))).T


def _sala(x, dur=2.2, mistura=0.3, semente=9):
    """Reverberação de sala grande (ruído que decai, sem os agudos)."""
    from scipy.signal import butter, fftconvolve, sosfilt
    n = int(dur * SR)
    ir = np.random.default_rng(semente).standard_normal((n, 2)) * np.exp(-6.5 * np.linspace(0, 1, n))[:, None]
    ir = sosfilt(butter(2, 3500, "low", fs=SR, output="sos"), ir, axis=0)
    ir /= np.sqrt((ir ** 2).sum(0))
    w = fftconvolve(np.pad(x, ((0, n), (0, 0))), ir, axes=0)[: len(x) + n]
    return np.pad(x, ((0, n), (0, 0))) + w * mistura


def _k(v):
    return lambda u: np.full(np.shape(u), float(v))


def impacto(dur=2.0, **_):
    t = np.arange(int(dur * SR)) / SR
    fase = 2 * np.pi * np.cumsum(36 + 60 * np.exp(-t * 14)) / SR
    grave = np.sin(fase) * np.exp(-t * 2.6) + 0.35 * np.sin(2 * fase) * np.exp(-t * 5)
    pele = _ruido(dur, lambda u: 900 * np.exp(-6 * u) + 90, _k(1.2), lambda u: np.exp(-u * 16), 1)
    x = grave[:, None] * 0.9 + pele / (np.abs(pele).max() + 1e-9) * 0.5
    x[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))[:, None]
    return _sala(x, 2.6, 0.35), 0.01


def subida(dur=3.5, **_):
    x = _ruido(dur, lambda u: 180 * 2 ** (4.3 * u ** 1.3), lambda u: 0.9 - 0.3 * u, lambda u: u ** 2.6, 2)
    n = int(0.03 * SR)
    x[-n:] *= np.linspace(1, 0, n)[:, None]
    return _sala(x, 1.2, 0.2), dur - 0.03


def reverso(dur=2.2, **_):
    x = _ruido(dur, _k(6500), _k(0.9), lambda u: np.exp(5.5 * (u - 1)), 3)
    n = int(0.04 * SR)
    x[-n:] *= np.linspace(1, 0, n)[:, None]
    return x, dur - 0.04


def sopro(dur=1.3, **_):
    x = _ruido(dur, lambda u: 350 * 2 ** (2.4 * np.sin(np.pi * u)), _k(0.8), lambda u: np.sin(np.pi * u) ** 3, 4)
    p = np.linspace(0.25, 0.75, len(x)) * np.pi / 2           # atravessa da esquerda pra direita
    return x * np.stack([np.cos(p), np.sin(p)], 1), dur / 2


def brilho(dur=3.0, **_):
    r, n = np.random.default_rng(5), int(dur * SR)
    x = np.zeros((n, 2))
    for i in range(38):                                      # partículas agudas, sem nota definida (não briga com o tom)
        a = int(r.uniform(0, 0.55) * n)
        t = np.arange(n - a) / SR
        g = np.sin(2 * np.pi * r.uniform(2600, 9000) * t) * np.exp(-t * r.uniform(4, 10)) * r.uniform(0.2, 1)
        p = r.uniform(0, np.pi / 2)
        x[a:] += g[:, None] * [np.cos(p), np.sin(p)]
    return _sala(x, 2.4, 0.5), 0.15


def sino(dur=5.0, nota=220.0, **_):
    t = np.arange(int(dur * SR)) / SR
    x = sum(a * np.sin(2 * np.pi * nota * k * t) * np.exp(-t * d) for k, a, d in
            ((0.5, .5, .5), (1, 1, .8), (1.19, .6, 1.1), (1.5, .4, 1.3), (2, .7, 1.6), (2.52, .3, 2.4), (3.01, .25, 3), (4.1, .15, 4)))
    x[: int(0.003 * SR)] *= np.linspace(0, 1, int(0.003 * SR))
    return _sala(np.stack([x, x], 1), 3.0, 0.4), 0.01


def coracao(dur=4.0, **_):
    x, t = np.zeros((int(dur * SR), 2)), np.arange(int(0.35 * SR)) / SR
    b = np.sin(2 * np.pi * np.cumsum(42 + 35 * np.exp(-t * 30)) / SR) * np.exp(-t * 14)
    for i in np.arange(0, dur - 0.7, 0.95):
        for d, g in ((0, 1), (0.28, 0.7)):
            a = int((i + d) * SR)
            x[a: a + len(b)] += (b * g)[:, None]
    return x, 0.02


def _cama(u):
    return np.clip(np.minimum(u, 1 - u) / 0.2, 0, 1) ** 1.5


def vento(dur=12.0, **_):
    return _ruido(dur, lambda u: 420 * 2 ** (0.9 * np.sin(2 * np.pi * u * dur / 7) + 0.4 * np.sin(2 * np.pi * u * dur / 3.1)),
                  _k(0.55), _cama, 6), 0.0


def tensao(dur=8.0, **_):
    t = np.arange(int(dur * SR)) / SR
    g = sum(np.sin(2 * np.pi * f * t + p) for f, p in ((41, 0), (41.4, 1), (61.8, 2), (82.6, 3)))
    x = np.stack([g, np.roll(g, 300)], 1) / 4 * ((t / dur) ** 1.4)[:, None]
    x += _ruido(dur, _k(160), _k(0.8), lambda u: u ** 2, 7) * 0.8
    n = int(0.25 * SR)
    x[-n:] *= np.linspace(1, 0, n)[:, None]
    return x, dur - 0.25


SONS = {f.__name__: f for f in (impacto, subida, reverso, sopro, brilho, sino, coracao, vento, tensao)}
# pico de cada efeito (dBFS) contra programa em -16 LUFS: sente-se mais do que se ouve
NIVEL = {"impacto": -9, "subida": -17, "reverso": -18, "sopro": -18, "brilho": -21, "sino": -17, "coracao": -12, "vento": -24, "tensao": -15}


def trilha(eventos, total, destino):
    """eventos: [{"t": segundos no filme, "som", "volume": dB a mais/menos, "duracao", "nota"}] -> wav da duração do filme."""
    out = np.zeros((int(total * SR) + SR, 2), np.float32)
    for e in eventos:
        if e["som"] not in SONS:
            raise SystemExit(f"Efeito desconhecido: {e['som']!r}. Use: {', '.join(SONS)}")
        kw = {k2: e[k] for k, k2 in (("duracao", "dur"), ("nota", "nota")) if k in e}
        x, ponto = SONS[e["som"]](**kw)
        x = x / (np.abs(x).max() + 1e-9) * 10 ** ((NIVEL[e["som"]] + e.get("volume", 0)) / 20)
        a = int((e["t"] - ponto) * SR)
        if a < 0:
            x, a = x[-a:], 0
        x = x[: max(0, len(out) - a)]
        out[a: a + len(x)] += x.astype(np.float32)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-t", f"{total:.3f}",
                    "-c:a", "pcm_f32le", str(destino)], input=out.tobytes(), check=True)
