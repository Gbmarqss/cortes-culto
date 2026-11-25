"""Enquadramento automático 9:16: acha a pessoa (rosto -> corpo) e move o recorte
como um cinegrafista: parado enquanto ela está no quadro, acompanha suave quando ela anda,
e pula direto quando a câmera da live troca de plano."""
import subprocess
from pathlib import Path

import numpy as np

MODELO = Path(__file__).resolve().parent.parent / "modelos" / "face_yunet.onnx"
FPS = 30           # mesma cadência do render (edicao.fps) -> quadros idênticos
A_CADA = 8         # roda o detector a cada 8 quadros (~4x por segundo)
LARG = 640         # resolução de análise (rápido)


def _frames(video, ss, dur, fps=FPS):
    """TODOS os quadros (reduzidos), na mesma cadência do render: t = k/fps exato."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", video],
                           capture_output=True, text=True, check=True).stdout.split(",")
    iw, ih = int(probe[0]), int(probe[1])
    h = int(round(LARG * ih / iw / 2) * 2)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{ss:.4f}", "-t", f"{dur:.3f}",
                          "-i", video, "-vf", f"fps={fps},scale={LARG}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    k, tam = 0, LARG * h * 3
    while True:
        buf = p.stdout.read(tam)
        if len(buf) < tam:
            break
        yield k / fps, np.frombuffer(buf, np.uint8).reshape(h, LARG, 3), iw, ih
        k += 1
    p.wait()


def _dentro(c, w, h, zonas):
    cx, cy = (c[0] + c[1] / 2) / w, (c[3] + c[4] / 2) / h
    return any(z[0] <= cx <= z[2] and z[1] <= cy <= z[3] for z in zonas or ())


class Detector:
    def __init__(self):
        import cv2
        self.cv2 = cv2
        self.face = cv2.FaceDetectorYN.create(str(MODELO), "", (LARG, LARG), 0.6, 0.3, 50)
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def centro(self, img, anterior=None, ignorar=()):
        """Centro x (0..1) da pessoa principal, ou None.
        ignorar: retângulos [x0,y0,x1,y1] em fração do quadro (projeção, intérprete de Libras…)."""
        h, w = img.shape[:2]
        self.face.setInputSize((w, h))
        _, faces = self.face.detect(img)
        caixas = [] if faces is None else [(f[0], f[2], f[2] * f[3], f[1], f[3]) for f in faces]
        caixas = [c for c in caixas if not _dentro(c, w, h, ignorar)]
        if not caixas:  # rosto longe/de lado -> corpo inteiro
            rects, _ = self.hog.detectMultiScale(img, winStride=(8, 8), padding=(8, 8), scale=1.05)
            caixas = [(x, cw, cw * ch, y, ch) for x, y, cw, ch in rects]
        caixas = [c for c in caixas if not _dentro(c, w, h, ignorar)]
        if not caixas:
            return None
        # maior pessoa, com preferência por quem já estava em quadro
        def nota(c):
            cx = (c[0] + c[1] / 2) / w
            perto = 1.0 if anterior is None else 1.0 / (1 + 4 * abs(cx - anterior))
            return c[2] * perto
        x, cw = max(caixas, key=nota)[:2]
        return (x + cw / 2) / w


def trajetoria(video, ss, dur, fps=FPS, ignorar=()):
    """Caminho da câmera virtual: lista (t, centro_x 0..1, eh_corte_de_cena), + dimensões."""
    det = Detector()
    ts, alvos, cortes = [], [], set()
    ant_cx, ant_img, iw, ih, k = None, None, 1920, 1080, 0
    for t, img, iw, ih in _frames(video, ss, dur, fps):
        peq = det.cv2.resize(det.cv2.cvtColor(img, det.cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.int16)
        corte = ant_img is not None and np.abs(peq - ant_img).mean() > 28
        ant_img = peq
        if corte:
            ant_cx = None
        if corte or k % A_CADA == 0:          # sempre analisa o 1º quadro depois da troca de câmera
            cx = det.centro(img, ant_cx, ignorar)
            if corte:
                cortes.add(len(ts))
            ts.append(t)
            alvos.append(cx)
            ant_cx = cx if cx is not None else ant_cx
        k += 1
    if not ts:
        return [], iw, ih

    v = np.array([np.nan if a is None else a for a in alvos], float)
    if np.isnan(v).all():
        return [(t, 0.5, False) for t in ts], iw, ih
    idx = np.arange(len(v))
    ok = ~np.isnan(v)
    v = np.interp(idx, idx[ok], v[ok])
    # mediana curta (sem atravessar troca de câmera) tira detecção errada isolada
    lim = sorted(cortes | {0, len(v)})
    for a, b in zip(lim, lim[1:]):
        bloco = v[a:b].copy()
        v[a:b] = [np.median(bloco[max(0, i - 2): i + 3]) for i in range(len(bloco))]

    # cinegrafista virtual: zona morta + aproximação suave; troca de cena = corte seco
    meia = (ih * 9 / 16) / iw / 2
    zona = meia * 0.45
    cam, out = v[0], []
    for i, alvo in enumerate(v):
        if i in cortes:
            cam = alvo
        elif abs(alvo - cam) > zona:
            cam += (alvo - cam) * 0.25
        out.append((ts[i], float(cam), i in cortes))
    return out, iw, ih


def comandos(traj, iw, ih, mapa, ss, caminho, passo=0.1):
    """Arquivo sendcmd pro filtro crop@enq, no tempo do corte (já sem as pausas).
    Entre amostras: interpolação suave. Em troca de câmera: salto exato no quadro."""
    cw = int(ih * 9 / 16) // 2 * 2
    if not traj or cw >= iw:
        Path(caminho).write_text("", encoding="utf-8")
        return min(cw, iw), max(0, (iw - cw) // 2)
    # pontos (tempo original, centro); na troca de câmera duplica o ponto -> degrau
    tp, cp = [], []
    for t, c, corte in traj:
        if corte and cp:
            tp.append(ss + t - 1e-4)
            cp.append(cp[-1])
        tp.append(ss + t)
        cp.append(c)
    tp, cp = np.array(tp), np.array(cp)

    def x_em(orig):
        c = float(np.interp(orig, tp, cp))
        return int(min(max(c * iw - cw / 2, 0), iw - cw)) // 2 * 2

    # tempo do corte -> tempo original (inverso do mapa)
    pares = [(mapa.acum[i], a + mapa.desl, b + mapa.desl) for i, (a, b) in enumerate(mapa.segs)]

    def orig_de(t):
        for ac, a, b in reversed(pares):
            if t >= ac - 1e-6:
                return a + (t - ac)
        return pares[0][1]

    def saida_de(orig):
        for ac, a, b in pares:
            if a - 1e-6 <= orig <= b:
                return ac + (orig - a)
        return None

    tempos = set(round(i * passo, 3) for i in range(int(mapa.total / passo) + 1))
    for t, c, corte in traj:                  # comando extra exatamente no quadro da troca
        if corte:
            ts_ = saida_de(ss + t)
            if ts_ is not None:
                tempos.add(round(ts_, 4))
    linhas = [f"{t:.4f} crop@enq x {x_em(orig_de(t))};" for t in sorted(tempos)]
    Path(caminho).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return cw, x_em(orig_de(0.0))
