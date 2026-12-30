"""Câmera virtual: recria o enquadramento quadro a quadro em subpixel (sem degraus) e monta o vídeo.

É o motor dos cortes (vertical e horizontal) e da cantata (cinema.py). Ideia: um operador de verdade
segura o plano, antecipa o movimento e só muda de enquadramento por um motivo (ideia nova, emenda)."""
import json
import re
import subprocess
from pathlib import Path

import numpy as np

from .editar import cadeia_audio, cadeia_imagem

MODELO = Path(__file__).resolve().parent.parent / "modelos" / "face_yunet.onnx"
FONTES = Path(__file__).resolve().parent.parent / "fontes"
LARG = 960          # resolução de análise (rosto de palco é pequeno: 640 perdia muito)
A_CADA = 6          # detecta 5x por segundo


def dimensoes(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, check=True).stdout.strip().split(",")
    return int(r[0]), int(r[1])


def quadros(video, ss, n, fps, larg, alt, filtro=""):
    """Exatamente n quadros BGR a partir de ss (repete o último se o arquivo acabar)."""
    vf = f"fps={fps}," + (f"{filtro}," if filtro else "") + f"scale={larg}:{alt}:in_color_matrix=bt709,format=bgr24"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(ss, 0):.4f}", "-i", str(video), "-an", "-vf", vf,
                          "-frames:v", str(n), "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=10 ** 8)
    tam, ult = larg * alt * 3, None
    try:
        for _ in range(n):
            buf = p.stdout.read(tam)
            if len(buf) == tam:
                ult = np.frombuffer(buf, np.uint8).reshape(alt, larg, 3)
            if ult is None:
                raise RuntimeError(f"Nenhum quadro em {ss:.1f}s de {video}")
            yield ult
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


class Pessoas:
    """Pessoas no quadro: lista de (cx, cy do rosto, altura do rosto) em fração do quadro."""

    def __init__(self):
        import cv2
        self.cv2 = cv2
        self.face = cv2.FaceDetectorYN.create(str(MODELO), "", (LARG, LARG), 0.6, 0.3, 200)
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def achar(self, img, ignorar=(), corpo=True):
        h, w = img.shape[:2]
        self.face.setInputSize((w, h))
        _, fs = self.face.detect(img)
        out = [((f[0] + f[2] / 2) / w, (f[1] + f[3] / 2) / h, f[3] / h) for f in (fs if fs is not None else [])]
        if not out and corpo:            # rosto de lado/escuro -> corpo inteiro (a caixa do HOG tem sobra em cima)
            r, _ = self.hog.detectMultiScale(img, winStride=(8, 8), padding=(8, 8), scale=1.05)
            out = [((x + cw / 2) / w, (y + ch * 0.13) / h, ch * 0.11 / h) for x, y, cw, ch in r]
        return [p for p in out if not any(z[0] <= p[0] <= z[2] and z[1] <= p[1] <= z[3] for z in ignorar or ())]


def analisar(video, a, b, fps, ignorar=(), pessoas=None):
    """Segue a pessoa principal em [a, b]. Devolve (x, y, rosto) por quadro e os quadros com troca de câmera."""
    det = pessoas or Pessoas()
    n = max(1, round((b - a) * fps))
    iw, ih = dimensoes(video)
    alt = int(round(LARG * ih / iw / 2) * 2)
    ks, vs, trocas, ant_img, ant = [], [], [0], None, None
    for k, img in enumerate(quadros(video, a, n, fps, LARG, alt)):
        peq = det.cv2.resize(det.cv2.cvtColor(img, det.cv2.COLOR_BGR2GRAY), (64, 36),
                             interpolation=det.cv2.INTER_AREA).astype(np.int16)
        troca = ant_img is not None and np.abs(peq - ant_img).mean() > 24
        ant_img = peq
        if troca:
            trocas.append(k)
            ant = None
        if troca or k % A_CADA == 0:
            ps = det.achar(img, ignorar)
            if ps:                        # maior rosto, com preferência por quem já estava em quadro
                ant = max(ps, key=lambda p: p[2] / (1 + (6 * abs(p[0] - ant[0]) if ant else 0)))
                ks.append(k)
                vs.append(ant)
    x, y, r = np.full(n, 0.5), np.full(n, 0.42), np.full(n, 0.0)
    lim = trocas + [n]
    for i, j in zip(lim, lim[1:]):
        idx = [q for q, k in enumerate(ks) if i <= k < j]
        if not idx:
            continue
        kk = np.array([ks[q] for q in idx])
        v = np.array([vs[q] for q in idx], float)
        for c in range(2):                # mediana de ~1 s: tira detecção errada isolada
            v[:, c] = [np.median(v[max(0, q - 3): q + 4, c]) for q in range(len(v))]
        t = np.arange(i, j)
        x[i:j], y[i:j], r[i:j] = np.interp(t, kk, v[:, 0]), np.interp(t, kk, v[:, 1]), np.median(v[:, 2])
    return x, y, r, trocas


def suavizar(v, trocas, zona, fps, tempo=0.9):
    """Segura o plano enquanto a pessoa está na zona e, quando sai, desliza com aceleração e freio.
    O filtro é centrado: a câmera começa a mover um instante ANTES, como quem acompanha de verdade."""
    out = v.copy()
    lim = list(trocas) + [len(v)]
    s = max(1.0, tempo * fps / 2.5)
    nuc = np.exp(-0.5 * (np.arange(-int(3 * s), int(3 * s) + 1) / s) ** 2)
    nuc /= nuc.sum()
    for i, j in zip(lim, lim[1:]):
        if j <= i:
            continue
        cam, alvo = float(np.median(v[i:min(j, i + int(1.5 * fps))])), []
        for q in v[i:j]:
            if abs(q - cam) > zona:
                cam = float(q)
            alvo.append(cam)
        a = np.pad(np.array(alvo), len(nuc) // 2, mode="edge")
        out[i:j] = np.convolve(a, nuc, mode="valid")[: j - i]
    return out


def audio_montado(video, segs, destino, emenda=0.04, cauda=0.35):
    """Junta os trechos com emenda cruzada (sem clique nem buraco), mantendo a duração exata, e fecha com fade."""
    sr = 48000
    m = int(emenda * sr / 2)
    total = sum(round((b - a) * sr) for a, b in segs)
    out, pos = np.zeros((total + 2 * m, 2), np.float32), m
    for i, (a, b) in enumerate(segs):
        n, ini = round((b - a) * sr), max(0.0, a - m / sr)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ini:.5f}", "-t", f"{b - a + 3 * m / sr:.5f}", "-i",
                              str(video), "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.float32).reshape(-1, 2)
        if a < m / sr:
            x = np.pad(x, ((m - round(a * sr), 0), (0, 0)))
        x = np.pad(x[: n + 2 * m], ((0, max(0, n + 2 * m - len(x))), (0, 0))).copy()
        g = np.sin(np.linspace(0, np.pi / 2, 2 * m))[:, None]
        x[: 2 * m] *= g
        x[-2 * m:] *= g[::-1]
        out[pos - m: pos + n + m] += x
        pos += n
    out = out[m: m + total]
    f = min(int(cauda * sr), total)
    if f:
        out[-f:] *= np.linspace(1, 0, f)[:, None] ** 1.5
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_f32le", str(destino)], input=out.astype(np.float32).tobytes(), check=True)


def tratar_audio(wav, cfg_ed, voz=True, alvo=None, lra=11):
    """Filtros de voz (só em fala) + normalização em 2 passadas. Devolve a cadeia pro ffmpeg."""
    alvo = cfg_ed["loudness"] if alvo is None else alvo
    trat = cadeia_audio(cfg_ed) if voz else ""
    pre = f"{trat}," if trat else ""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af",
                        f"{pre}loudnorm=I={alvo}:TP=-1.5:LRA={lra}:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"\{[^{}]*\}", r.stderr)
    if r.returncode or not m:
        raise RuntimeError(f"Medição de volume falhou:\n{r.stderr[-800:]}")
    d = json.loads(m[-1])
    if not voz:                           # música: só ganho + limitador, preserva a dinâmica
        g = alvo - float(d["input_i"])
        return f"volume={g:.2f}dB,alimiter=limit=0.84:attack=5:release=120:level=false"
    return (f"{pre}loudnorm=I={alvo}:TP=-1.5:LRA={lra}:measured_I={d['input_i']}:measured_TP={d['input_tp']}"
            f":measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")


def _esc(p):
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def renderizar(video, segs, cameras, destino, L, A, cfg_ed, ass=None, final="", voz=True, crf=19, filtro=None,
               alvo=None, lra=11, cauda=0.35, preset=None, cru="",
               emenda=0.04, prontos=None, efeitos=None, antes=0.0, depois=0.0):
    """segs: [(ini, fim)] no original. cameras(i): [(cx, cy, largura, ganho), ...] do quadro de saída i, em
    pixels do original; mais de uma câmera = dissolve (soma ponderada pelos ganhos; soma < 1 = escurece).
    prontos: iterador de quadros já montados (ignora `cameras`). efeitos: wav somado depois da normalização.
    antes/depois: segundos de silêncio nas pontas (cartela e créditos)."""
    import cv2
    fps = cfg_ed["fps"]
    iw, ih = dimensoes(video)
    destino = Path(destino)
    wav = destino.with_suffix(".audio.wav")
    audio_montado(video, segs, wav, emenda=emenda, cauda=cauda)
    af = tratar_audio(wav, cfg_ed, voz, alvo, lra)
    vf = ([cru] if cru else []) + ["scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]
    if final:
        vf.append(final)
    if ass:
        vf.append(f"subtitles=filename='{_esc(ass)}':fontsdir='{_esc(FONTES)}'")
    vf.append("format=yuv420p")
    som = f"[1:a]{af},aresample=48000"
    if antes or depois:
        som += f",afade=in:d=0.8,adelay={round(antes * 1000)}:all=1,apad=pad_dur={depois}"
    if efeitos:
        som += "[prog];[prog][2:a]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.84:level=false"
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{L}x{A}", "-r", str(fps), "-i", "-",
         "-i", str(wav)] + (["-i", str(efeitos)] if efeitos else []) +
        ["-filter_complex", f"[0:v]{','.join(vf)}[v];{som}[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", preset or cfg_ed.get("preset", "medium"),
         "-crf", str(crf), "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
         "-color_trc", "bt709", "-color_range", "tv", "-c:a", "aac", "-b:a", cfg_ed.get("audio_bitrate", "192k"),
         "-shortest", "-movflags", "+faststart", str(destino)], stdin=subprocess.PIPE)
    filtro = cadeia_imagem(cfg_ed) if filtro is None else filtro
    i = 0
    try:
        for q in prontos or ():
            enc.stdin.write(q.tobytes())
            i += 1
        for a, b in segs if prontos is None else ():
            for img in quadros(video, a, round((b - a) * fps), fps, iw, ih, filtro):
                acc, soma = None, 0.0
                cams = cameras(i)
                for cx, cy, larg, g in cams:
                    e = L / larg
                    M = np.float32([[e, 0, L / 2 - cx * e], [0, e, A / 2 - cy * e]])
                    q = cv2.warpAffine(img, M, (L, A), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                    if len(cams) == 1 and g >= 0.999:
                        acc = q
                    else:
                        acc = cv2.addWeighted(acc, 1, q, g, 0) if acc is not None else cv2.convertScaleAbs(q, alpha=g)
                enc.stdin.write(acc.tobytes())
                i += 1
    finally:
        enc.stdin.close()
        cod = enc.wait()
        wav.unlink(missing_ok=True)
    if cod:
        raise RuntimeError(f"ffmpeg falhou ao gravar {destino}")
    return i


def limitar(cx, cy, larg, L, A, iw, ih, area=None):
    """Mantém o recorte dentro do quadro (ou de `area` = [x0,y0,x1,y1] em fração)."""
    x0, y0, x1, y1 = [v * d for v, d in zip(area or (0, 0, 1, 1), (iw, ih, iw, ih))]
    larg = min(larg, x1 - x0, (y1 - y0) * L / A)
    alt = larg * A / L
    return (min(max(cx, x0 + larg / 2), x1 - larg / 2), min(max(cy, y0 + alt / 2), y1 - alt / 2), larg)


def trechos_de_fala(ws, ini, fim, cfg_ed):
    """Só corta silêncio de verdade: pausa até `pausa_max` fica inteira (é respiração/ênfase do pregador);
    acima disso encurta pra `pausa_resto`, sem zerar."""
    pmax, resto, fps = cfg_ed["pausa_max"], cfg_ed.get("pausa_resto", 1.6), cfg_ed["fps"]
    ini = max(ini, ws[0]["s"] - 0.18)
    fim_real = max(fim, ws[-1]["e"]) + cfg_ed.get("respiro_final", 0.5)
    segs, a = [], ini
    for p, q in zip(ws, ws[1:]):
        if q["s"] - p["e"] > pmax:
            segs.append((a, p["e"] + resto * 0.6))   # mais respiro depois da frase do que antes da próxima
            a = q["s"] - resto * 0.4
    segs.append((a, fim_real))
    return [(round(a * fps) / fps, round(b * fps) / fps) for a, b in segs]


def planos_de_fala(ws, segs, cfg):
    """Tempos (no original) em que o enquadramento muda e o quanto fecha. Muda por motivo: emenda de silêncio
    ou frase nova depois de uma respiração, nunca antes de `plano_min` segundos."""
    fechado, pmin = cfg.get("punch_in", 1.14), cfg.get("plano_min", 8.0)
    trocas, ult, perto = [(segs[0][0], 1.0)], segs[0][0], False
    emendas = {round(b[0], 3) for b in segs[1:]}
    cand = [(a, True) for a in emendas]
    for p, q in zip(ws, ws[1:]):
        if p["w"][-1:] in ".!?…" and q["s"] - p["e"] >= 0.6:
            cand.append((q["s"] - 0.10, False))
    for t, emenda in sorted(cand):
        if emenda or t - ult >= pmin:
            if emenda and trocas[-1][0] > t - 1.2 and len(trocas) > 1:   # duas mudanças coladas: fica só a emenda
                trocas.pop()
                perto = not perto
            perto = not perto
            trocas.append((t, fechado if perto else 1.0))
            ult = t
    return trocas


def corte_de_fala(video, ws, ini, fim, destino, cfg, formato="vertical", ass=None, ignorar=(), pessoas=None):
    """Monta um corte de pregação. Devolve (segs, função original->corte)."""
    ed, ct = cfg["edicao"], cfg["cortes"]
    fps = ed["fps"]
    L, A = (1080, 1920) if formato == "vertical" else (1920, 1080)
    iw, ih = dimensoes(video)
    segs = trechos_de_fala(ws, ini, fim, ed)
    X, Y, R, T = [], [], [], []
    ini_q = []
    for a, b in segs:
        x, y, r, tr = analisar(video, a, b, fps, ignorar, pessoas)
        base = (ih * L / A if formato == "vertical" else iw)
        zona = base / iw * (0.13 if formato == "vertical" else 0.07)
        X.append(suavizar(x, tr, zona, fps) * iw)
        Y.append(suavizar(y, tr, 0.06, fps, 1.2) * ih)
        R.append(r * ih)
        T += [len(np.concatenate(X)) - len(x) + k for k in tr]
        ini_q.append((a, len(np.concatenate(X)) - len(x)))
    X, Y, R = map(np.concatenate, (X, Y, R))
    n = len(X)

    def quadro_de(t):
        for a, q in reversed(ini_q):
            if t >= a - 1e-6:
                return min(n - 1, q + int(round((t - a) * fps)))
        return 0

    mult, desde = np.ones(n), np.zeros(n)
    pl = [(quadro_de(t), m) for t, m in planos_de_fala(ws, segs, ct)]
    for (q, m), (q2, _) in zip(pl, pl[1:] + [(n, 0)]):
        mult[q:q2] = m
        desde[q:q2] = np.arange(q2 - q)
    zmax = ct.get("zoom_max", 1.6)
    # áreas ignoradas ao lado do pregador (intérprete, músico…): só interessam no horizontal
    zona_dir, zona_esq = np.ones(n), np.zeros(n)
    if formato != "vertical":
        xm = float(np.median(X)) / iw
        for z0 in ignorar or ():
            if z0[1] < 0.5 < z0[3]:
                if z0[0] > xm:
                    zona_dir = np.minimum(zona_dir, z0[0])
                elif z0[2] < xm:
                    zona_esq = np.maximum(zona_esq, z0[2])

    def cam(i):
        rosto = R[i] or 0.08 * ih
        # rosto ~8% da altura no vertical (plano médio); no horizontal a pessoa ocupa menos
        alvo = (0.085 if formato == "vertical" else 0.12) * A
        larg0 = ih * L / A if formato == "vertical" else iw
        z = min(max(alvo / (rosto * L / larg0), 1.0), zmax / ct.get("punch_in", 1.14))
        if zona_dir[i] < 1 or zona_esq[i] > 0:
            z = max(z, min(1.5, zmax / ct.get("punch_in", 1.14)))
        z *= mult[i] * (1 + ct.get("aproximacao", 0.004) * min(desde[i] / fps, 12))
        lado = max(1 / max(zona_dir[i], 0.1), 1 / max(1 - zona_esq[i], 0.1))   # zoom que tira o vizinho do quadro
        z = min(max(z, min(lado, 1.75)), max(zmax, min(lado, 1.75)))
        larg = larg0 / z
        # olhos no terço superior; no horizontal, pessoa centralizada
        cy = Y[i] + (0.5 - (0.30 if formato == "vertical" else 0.34)) * larg * A / L
        cx = X[i]
        if formato != "vertical":          # tem alguém ignorado ao lado: pregador no terço, pra essa pessoa sair do quadro
            if zona_dir[i] < 1:
                cx = max(min(cx, zona_dir[i] * iw - larg / 2), X[i] - 0.27 * larg)
            elif zona_esq[i] > 0:
                cx = min(max(cx, zona_esq[i] * iw + larg / 2), X[i] + 0.27 * larg)
        return [(*limitar(cx, cy, larg, L, A, iw, ih), 1.0)]

    renderizar(video, segs, cam, destino, L, A, ed, ass=ass(segs) if ass else None, crf=ed.get("crf_cortes", 19))
    return segs


def mapa(segs):
    """Função tempo original -> tempo no corte."""
    def f(t):
        ac = 0.0
        for a, b in segs:
            if t <= b:
                return ac + max(0.0, t - a)
            ac += b - a
        return ac
    return f
