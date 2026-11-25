"""Edição por script: remove silêncios, normaliza áudio e renderiza com ffmpeg."""
import bisect
import math
from pathlib import Path

from .util import run


def segmentos_fala(palavras, dur, pausa_max, folga, fps):
    """Trechos (início, fim) com fala, no tempo do vídeo original.
    Pausas > pausa_max entre palavras viram corte. Bordas alinhadas ao frame (sem dessincronizar)."""
    segs = []
    for w in palavras:
        s, e = max(0.0, w["s"] - folga), min(dur, w["e"] + folga)
        if segs and s - segs[-1][1] <= max(0.0, pausa_max - 2 * folga):
            segs[-1][1] = max(segs[-1][1], e)
        else:
            segs.append([s, e])
    alinhados = []
    for s, e in segs:
        a, b = math.floor(s * fps) / fps, math.ceil(e * fps) / fps
        if alinhados and a <= alinhados[-1][1]:
            alinhados[-1][1] = max(alinhados[-1][1], b)
        elif b > a:
            alinhados.append([a, b])
    return alinhados


def recortar(segs, ini, fim, fps):
    """Pega só os trechos de fala dentro de [ini, fim] e desloca pra começar em 0."""
    ini = math.floor(ini * fps) / fps
    out = []
    for a, b in segs:
        a2, b2 = max(a, ini), min(b, fim)
        if b2 - a2 > 1 / fps:
            out.append([round(a2 - ini, 4), round(b2 - ini, 4)])
    return ini, out


class Mapa:
    """Converte tempo do original -> tempo no vídeo editado (sem as pausas)."""

    def __init__(self, segs, deslocamento=0.0):
        self.segs = segs
        self.desl = deslocamento
        self.ini = [a for a, _ in segs]
        self.acum, t = [], 0.0
        for a, b in segs:
            self.acum.append(t)
            t += b - a
        self.total = t

    def __call__(self, t):
        t -= self.desl
        i = bisect.bisect_right(self.ini, t) - 1
        if i < 0:
            return 0.0 if self.segs else None
        a, b = self.segs[i]
        return self.acum[i] + (min(t, b) - a)

    def duracao_entre(self, s, e):
        return (self(e) or 0) - (self(s) or 0)


def _expr(segs, fps):
    eps = 0.5 / fps
    return "+".join(f"between(t,{a - eps:.4f},{b - eps:.4f})" for a, b in segs)


def renderizar(video, segs, saida, cfg_ed, cadeia_video="[v0]format=yuv420p[v]",
               ss=None, t=None, crf=21, audio_extra=""):
    """Renderiza só os `segs` do vídeo (tempos relativos a `ss`), com loudness normalizado.
    `cadeia_video` recebe [v0] e deve produzir [v] (ex: formato vertical + legenda)."""
    fps = cfg_ed["fps"]
    sel = _expr(segs, fps)
    spf = 48000 // fps  # amostras de áudio por frame -> corte de áudio exato no frame
    grafo = (
        f"[0:v]fps={fps},select='{sel}',setpts=N/{fps}/TB[v0];\n{cadeia_video};\n"
        f"[0:a]aresample=48000,asetnsamples=n={spf}:p=0,aselect='{sel}',asetpts=N/SR/TB,"
        f"loudnorm=I={cfg_ed['loudness']}:TP=-1.5:LRA=11,aresample=48000"
        + (f",{audio_extra}" if audio_extra else "") + "[a]"
    )
    script = Path(saida).with_suffix(".filtro.txt")
    script.write_text(grafo, encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.4f}"]
    if t is not None:
        cmd += ["-t", f"{t:.4f}"]
    cmd += ["-i", video, "-filter_complex_script", str(script), "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", saida]
    run(cmd)
    script.unlink(missing_ok=True)
