"""Edição por script: remove silêncios, trata e normaliza áudio, melhora a imagem e renderiza com ffmpeg."""
import bisect
import json
import math
import re
import subprocess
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


def cadeia_audio(cfg_ed):
    """Tratamento da voz antes da normalização (config `edicao.audio`). Vazio = só normaliza."""
    a = cfg_ed.get("audio") or {}
    f = []
    if a.get("passa_alta"):
        f.append(f"highpass=f={a['passa_alta']}")                    # ronco, vento, palco
    if a.get("reducao_ruido"):
        f.append(f"afftdn=nr={a['reducao_ruido']}:nf=-50:tn=1")       # chiado/ar-condicionado (acompanha o ruído)
    if a.get("eq_grave"):
        f.append(f"equalizer=f=250:t=q:w=1:g={a['eq_grave']}")        # embolado da sala
    if a.get("eq_presenca"):
        f.append(f"equalizer=f=3000:t=q:w=1:g={a['eq_presenca']}")    # clareza da voz
    if a.get("deesser"):
        f.append("deesser=i=0.4")                                     # "s" chiado
    if a.get("compressor"):
        f.append("acompressor=threshold=0.1:ratio=3:attack=10:release=150")  # -20 dB, 3:1
    return ",".join(f)


def cadeia_imagem(cfg_ed):
    """Melhora da imagem aplicada em [v0] antes do enquadramento (config `edicao.video`)."""
    v = cfg_ed.get("video") or {}
    f = []
    if v.get("lut"):
        lut = Path(v["lut"])
        if not lut.is_absolute():
            lut = Path(__file__).resolve().parent.parent / lut
        f.append(f"lut3d=file='{str(lut).replace(chr(92), '/').replace(':', chr(92) + ':')}'")
    if v.get("reducao_ruido"):
        n = float(v["reducao_ruido"])
        f.append(f"hqdn3d={n}:{n * 0.75:.2f}:{n * 3:.2f}:{n * 2.25:.2f}")  # tira ruído/blocos antes de afiar
    if v.get("nitidez"):
        f.append(f"unsharp=5:5:{v['nitidez']}:5:5:0")                  # só luma, não realça ruído de cor
    return ",".join(f)


def _medir_loudnorm(video, grafo_audio, ss, t, alvo):
    """1ª passada do loudnorm (só áudio): devolve as medidas pra 2ª passada linear."""
    script = Path(video).with_suffix(".medir.txt")
    script.write_text(grafo_audio + f",loudnorm=I={alvo}:TP=-1.5:LRA=11:print_format=json[a]",
                      encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostats"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.4f}"]
    if t is not None:
        cmd += ["-t", f"{t:.4f}"]
    cmd += ["-i", video, "-vn", "-filter_complex_script", str(script), "-map", "[a]", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    script.unlink(missing_ok=True)
    m = re.findall(r"\{[^{}]*\}", r.stderr)
    if r.returncode != 0 or not m:
        return None
    return json.loads(m[-1])


def renderizar(video, segs, saida, cfg_ed, cadeia_video="[v0]format=yuv420p[v]",
               ss=None, t=None, crf=21, audio_extra=""):
    """Renderiza só os `segs` do vídeo (tempos relativos a `ss`), com loudness normalizado.
    `cadeia_video` recebe [v0] e deve produzir [v] (ex: formato vertical + legenda)."""
    fps = cfg_ed["fps"]
    sel = _expr(segs, fps)
    spf = 48000 // fps  # amostras de áudio por frame -> corte de áudio exato no frame
    img = cadeia_imagem(cfg_ed)
    trat = cadeia_audio(cfg_ed)
    audio = (f"[0:a]aresample=48000,asetnsamples=n={spf}:p=0,aselect='{sel}',asetpts=N/SR/TB"
             + (f",{trat}" if trat else ""))
    alvo = cfg_ed["loudness"]
    norm = f"loudnorm=I={alvo}:TP=-1.5:LRA=11"
    if (cfg_ed.get("audio") or {}).get("loudnorm_2passos"):
        m = _medir_loudnorm(video, audio, ss, t, alvo)
        if m:  # 2ª passada linear: volume constante, sem "bombear"
            norm += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                     f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
                     f":offset={m['target_offset']}:linear=true")
    grafo = (
        f"[0:v]fps={fps},select='{sel}',setpts=N/{fps}/TB" + (f",{img}" if img else "")
        + f"[v0];\n{cadeia_video};\n"
        f"{audio},{norm},aresample=48000"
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
            "-c:v", "libx264", "-preset", cfg_ed.get("preset", "veryfast"), "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", cfg_ed.get("audio_bitrate", "160k"), "-movflags", "+faststart", saida]
    run(cmd)
    script.unlink(missing_ok=True)
