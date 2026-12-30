"""Cantata / musical: edição suave sobre a gravação já cortada entre as câmeras (mesa/OBS).

Padrão: a imagem fica INTEIRA (nada de recorte nem zoom). O script só tira o tempo morto entre as cenas,
funde uma cena na outra (imagem e som juntos), amacia os cortes secos da mesa e soma efeitos sonoros
gerados por código (efeitos.py, sem copyright). O som nunca é cortado dentro da cena.

Uso:  python -m cortes cantata entrada/<video>.mp4 [--previa]     (lê saida/<video>/filme.json)
{
 "titulo": "O Presente", "subtitulo": "Cantata de Natal", "creditos": ["O Presente", "PIB Madureira"],
 "fusao": 1.6,                 # segundos de fusão entre cenas
 "amaciar": 0.3,               # corte seco entre câmeras vira passagem curta (0 = deixa seco)
 "cenas": [{"inicio": "h:mm:ss", "fim": "h:mm:ss", "titulo": "opcional", "entrada": "dissolve|preto"}],
 "efeitos": [{"tempo": "h:mm:ss.s", "som": "impacto", "volume": 0}]      # tempo do vídeo ORIGINAL
}
Só pra gravação de UMA câmera aberta: "recorte": true cria planos geral/médio/fechado em 2,39:1
(aí valem também "area", "ignorar" e, por cena, "tipo", "ritmo", "foco")."""
import subprocess
from pathlib import Path

import numpy as np

from . import camera, efeitos, legenda
from .util import duracao, hms, ler_json

L, A = 1920, 1080                      # montar() troca pra 1920x804 quando "recorte": true
RITMO = {"lento": (8, 15), "medio": (5.5, 10), "vivo": (3.5, 7)}      # duração mínima/máxima do plano (s)
ZOOM = {"aberto": 1.0, "medio": 1.45, "fechado": 1.95}                # teto pensado pra fonte 1080p


def _tempo(t):
    if isinstance(t, (int, float)):
        return float(t)
    s = 0.0
    for p in str(t).split(":"):
        s = s * 60 + float(p)
    return s


def _som(video, a, b, sr=22050):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(video), "-vn",
                          "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32), sr


def pontos_musicais(y, sr):
    """Bons lugares pra cortar: tempo forte perto de onde a música muda (harmonia/timbre). [(t, nota 0..1)]"""
    import librosa
    hop = 512
    on = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    _, bt = librosa.beat.beat_track(onset_envelope=on, sr=sr, hop_length=hop)
    if len(bt) < 8:
        return pontos_de_pausa(y, sr)
    cr = librosa.util.sync(librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop), bt)
    mf = librosa.util.sync(librosa.feature.mfcc(y=y, sr=sr, hop_length=hop, n_mfcc=13), bt)
    mf = (mf - mf.mean(1, keepdims=True)) / (mf.std(1, keepdims=True) + 1e-6)
    t = librosa.frames_to_time(bt, sr=sr, hop_length=hop)
    # fase do compasso (4 tempos): a que concentra os ataques mais fortes
    forca = np.array([on[max(0, b - 1): b + 2].max() for b in bt])
    fase = int(np.argmax([forca[f::4].mean() for f in range(4)]))
    nov = np.zeros(len(t))
    for i in range(4, len(t) - 4):        # contraste entre os 4 tempos antes e os 4 depois
        a, b = cr[:, i - 4:i].mean(1), cr[:, i:i + 4].mean(1)
        nov[i] = 1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9) \
            + 0.08 * np.linalg.norm(mf[:, i - 4:i].mean(1) - mf[:, i:i + 4].mean(1))
    nov = nov / (np.percentile(nov, 95) + 1e-9)
    out = []
    for i in range(len(t)):
        if (i - fase) % 4 == 0:
            frase = 0.35 if ((i - fase) // 4) % 4 == 0 else 0.15 if ((i - fase) // 4) % 2 == 0 else 0
            out.append((float(t[i]), float(min(nov[i], 1.2) * 0.65 + frase)))
    return out


def pontos_de_pausa(y, sr):
    """Fala: corta quando alguém para de falar (fim da pausa), pesando pausas mais longas."""
    h = int(0.05 * sr)
    n = len(y) // h
    if n < 20:
        return []
    db = 20 * np.log10(np.sqrt((y[: n * h].reshape(n, h) ** 2).mean(1)) + 1e-6)
    baixo = db < (np.percentile(db, 20) + np.percentile(db, 75)) / 2 - 2
    out, i = [], 0
    while i < n:
        if baixo[i]:
            j = i
            while j < n and baixo[j]:
                j += 1
            if j - i >= 6:                # >= 0,3 s
                out.append((max(i, j - 3) * 0.05, min((j - i) * 0.05 / 1.2, 1.0)))
            i = j
        else:
            i += 1
    return out


def decupar(pontos, dur, ritmo):
    """Escolhe os cortes: melhor soma de notas respeitando duração mínima e máxima (programação dinâmica)."""
    pmin, pmax = RITMO[ritmo]
    if dur < pmin * 2:
        return [0.0, dur]
    ts = [0.0] + [t for t, _ in pontos if pmin <= t <= dur - pmin] + [dur]
    nota = dict(pontos)
    ideal = (pmin + pmax) / 2
    best, de = [0.0] + [-1e9] * (len(ts) - 1), [0] * len(ts)
    for j in range(1, len(ts)):
        for i in range(j):
            d = ts[j] - ts[i]
            if d < pmin - 0.05:
                break
            v = best[i] + nota.get(ts[j], 0.5) - 0.25 * abs(d - ideal) / ideal - (3 * (d - pmax) / pmax if d > pmax else 0)
            if v > best[j]:
                best[j], de[j] = v, i
    out, j = [], len(ts) - 1
    while j > 0:
        out.append(ts[j])
        j = de[j]
    return [0.0] + out[::-1]


def _gente(video, a, b, det, ignorar, area):
    """Pessoas vistas ao longo do plano (5 amostras) + brilho médio."""
    iw, ih = camera.dimensoes(video)
    alt = int(round(camera.LARG * ih / iw / 2) * 2)
    out, luz = [], []
    for k in range(5):
        t = a + (b - a) * (k + 0.5) / 5
        img = next(camera.quadros(video, t, 1, 30, camera.LARG, alt))
        luz.append(float(img[: int(alt * 0.8), : int(camera.LARG * 0.88)].mean()))
        clara = det.cv2.convertScaleAbs(img, alpha=1.6, beta=15) if luz[-1] < 60 else img
        out.append([p for p in det.achar(clara, ignorar, corpo=True)
                    if area[0] <= p[0] <= area[2] and area[1] <= p[1] <= area[3]])
    return out, float(np.mean(luz))


def _alvo(amostras, tipo, foco, ant_x):
    """Centro (x, y) do plano: grupo = mediana de todos; pessoa = quem está em mais amostras e maior."""
    todos = [p for am in amostras for p in am]
    if len(todos) < 2:
        return None
    if foco == "grupo" and tipo != "fechado":
        return float(np.median([p[0] for p in todos])), float(np.percentile([p[1] for p in todos], 15)), None
    grupos = []                            # junta detecções da mesma pessoa pela posição
    for p in todos:
        for g in grupos:
            if abs(np.mean([q[0] for q in g]) - p[0]) < 0.05:
                g.append(p)
                break
        else:
            grupos.append([p])
    g = max(grupos, key=lambda g: len(g) * np.mean([q[2] for q in g]) *
            (0.7 if ant_x is not None and abs(np.mean([q[0] for q in g]) - ant_x) < 0.05 else 1))
    if len(g) < 2:
        return None
    m = np.median(np.array(g, float), axis=0)
    return float(m[0]), float(m[1]), float(m[2])


def planejar(video, filme, fps):
    """Lista de planos: {a, b, cam0:(cx,cy,larg), cam1, entrada, dur_trans, cena}."""
    iw, ih = camera.dimensoes(video)
    area = filme.get("area", [0, 0, 1, 1])
    det, planos = camera.Pessoas(), []
    area_geral = area
    seq = {"musica": ["aberto", "medio", "fechado", "medio"], "fala": ["aberto", "medio", "fechado", "medio", "fechado"]}
    for ic, c in enumerate(filme["cenas"]):
        a, b = round(_tempo(c["inicio"]) * fps) / fps, round(_tempo(c["fim"]) * fps) / fps
        tipo, ritmo = c.get("tipo", "musica"), c.get("ritmo", "medio")
        y, sr = _som(video, a, b)
        cortes = decupar(pontos_musicais(y, sr) if tipo == "musica" else pontos_de_pausa(y, sr), b - a, ritmo)
        area = c.get("area", area_geral)
        larg_max = min((area[2] - area[0]) * iw, (area[3] - area[1]) * ih * L / A)
        ant_x, ant_tipo = None, None
        for k, (t0, t1) in enumerate(zip(cortes, cortes[1:])):
            p0, p1 = a + round(t0 * fps) / fps, a + round(t1 * fps) / fps
            am, luz = _gente(video, p0, p1, det, filme.get("ignorar"), area)
            quer = seq[tipo][k % len(seq[tipo])]
            if k == len(cortes) - 2 and k > 1:
                quer = "aberto"            # fecha a cena voltando ao geral
            elif k == len(cortes) - 3 and k > 0 and quer == "aberto":
                quer = "medio"             # o penúltimo não repete o geral do fim
            alvo = _alvo(am, quer, c.get("foco", "grupo" if tipo == "musica" else "pessoa"), ant_x) if quer != "aberto" else None
            if quer != "aberto" and (alvo is None or luz < 9):
                quer = "aberto" if ant_tipo != "aberto" else "medio"     # sem gente visível: não inventa close
            z = ZOOM[quer]
            if alvo:
                larg = max(larg_max / z, 0.50 * iw)
                cx, cy = alvo[0] * iw, alvo[1] * ih + 0.24 * larg * A / L     # rosto a ~1/4 do topo: sobra ar na cabeça
                ant_x = alvo[0]
            else:
                cx, cy = (area[0] + area[2]) / 2 * iw, c.get("altura_geral", filme.get("altura_geral", 0.52)) * ih
                ant_x = None
            larg = max(larg_max / z, 0.50 * iw)          # mais que 2x de ampliação o 1080p amolece
            # deriva lenta: aproxima na maioria, afasta no fim da cena; nunca parado, nunca perceptível demais
            d = 1 - min(0.006 * (p1 - p0), 0.07)
            l0, l1 = (larg, larg * d) if not (k == len(cortes) - 2 and k > 1) else (larg * d, larg)
            lim = lambda w, cx=cx, cy=cy: camera.limitar(cx, cy, w, L, A, iw, ih, area)
            ent = c.get("entrada", "preto" if ic == 0 or tipo != filme["cenas"][ic - 1].get("tipo", "musica") else "dissolve") \
                if k == 0 else ("dissolve" if tipo == "musica" and ritmo == "lento" else "corte")
            planos.append({"a": p0, "b": p1, "cam0": lim(l0), "cam1": lim(l1), "entrada": ent, "tipo": quer, "cena": ic,
                           "nova_cena": k == 0, "trans": 1.0 if k == 0 else 0.8, "luz": luz})
            ant_tipo = quer
        print(f"== Cena {ic + 1} ({tipo}, {ritmo}) {hms(a)}–{hms(b)}: {len(cortes) - 1} planos "
              f"[{' '.join(p['tipo'][0].upper() + str(round(p['b'] - p['a'])) for p in planos if p['cena'] == ic)}]", flush=True)
    return planos


def cor(filme):
    """Tratamento: azul de LED domado, contraste em S suave, sombras frias/altas quentes, brilho difuso e grão fino."""
    c = filme.get("cor", {})
    f = [f"huesaturation=saturation=-{c.get('doma_azul', 0.30)}:intensity={c.get('luz_azul', 0.05)}:colors=b+c",
         f"eq=contrast=1.0:saturation={c.get('saturacao', 0.92)}:gamma={c.get('gama', 1.06)}",
         "curves=master='0/0.015 0.22/0.19 0.5/0.52 0.8/0.84 1/0.97'",
         "colorbalance=rs=-0.02:bs=0.03:rm=0.02:bm=-0.02:rh=0.03:bh=-0.04"]
    return ",".join(f)


def cenas_inteiras(video, filme, fps):
    """Sem recorte: cada cena é um plano só, com o quadro inteiro."""
    iw, ih = camera.dimensoes(video)
    c0, out = (iw / 2, ih / 2, float(iw)), []
    for i, c in enumerate(filme["cenas"]):
        a, b = round(_tempo(c["inicio"]) * fps) / fps, round(_tempo(c["fim"]) * fps) / fps
        if b - a < 2:
            raise SystemExit(f"Cena {i + 1} com menos de 2 s: confira inicio/fim no filme.json.")
        out.append({"a": a, "b": b, "cam0": c0, "cam1": c0, "entrada": c.get("entrada", "preto" if i == 0 else "dissolve"),
                    "tipo": "inteiro", "cena": i, "nova_cena": True, "trans": 0, "luz": 0})
    return out


def amaciar(imgs, fps, dur):
    """Corte seco da mesa -> passagem curta: o último quadro da câmera anterior se desfaz sobre a nova.
    Compara a ESTRUTURA da imagem (correlação), então mudança de luz ou blackout não conta como corte."""
    import cv2
    n, ant, ant_p, resto, seguro, achados, normal = max(1, int(dur * fps)), None, None, 0, None, 0, 1.0
    for img in imgs:
        peq = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA).astype(np.float32)
        z = cv2.GaussianBlur(peq, (0, 0), 1.2)
        if ant_p is not None and dur and z.std() > 6 and ant_p.std() > 6:
            c = np.corrcoef(z.ravel(), ant_p.ravel())[0, 1]
            if c < 0.75 and normal - c > 0.2:   # salto isolado; dança rápida baixa o `normal` junto e não conta
                seguro, resto, achados = ant.copy(), n, achados + 1
            else:
                normal = 0.9 * normal + 0.1 * c
        ant, ant_p = img, z
        if resto:
            u = resto / (n + 1)
            u = u * u * (3 - 2 * u)
            img = cv2.addWeighted(seguro, u, img, 1 - u, 0)
            resto -= 1
        yield img
    if achados:
        print(f"   {achados} corte(s) seco(s) amaciado(s)", flush=True)


def momentos(video, filme, destino):
    """Onde um efeito pode caber: saltos de volume e de luz dentro das cenas (sugestão; quem decide é a revisão)."""
    linhas = ["# tempo original | o que acontece | intensidade"]
    for i, c in enumerate(filme["cenas"]):
        a, b = _tempo(c["inicio"]), _tempo(c["fim"])
        y, sr = _som(video, a, b, 8000)
        h = sr // 4
        db = 20 * np.log10(np.sqrt((y[: len(y) // h * h].reshape(-1, h) ** 2).mean(1)) + 1e-5)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(video), "-an", "-vf",
                              "fps=4,scale=32:18,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        luz = np.frombuffer(raw, np.uint8).reshape(-1, 576).mean(1)
        achados = []
        for nome, v, lim in (("som cresce", db, 9), ("som some (silêncio)", -db, 12), ("luz acende", luz, 28), ("luz apaga", -luz, 28)):
            for k in range(6, len(v) - 6):
                d = v[k: k + 6].mean() - v[k - 6: k].mean()
                viz = [v[j: j + 6].mean() - v[j - 6: j].mean() for j in range(max(6, k - 8), min(len(v) - 6, k + 9))]
                if d >= lim and d >= max(viz):
                    achados.append((a + k / 4, nome, d))
        linhas.append(f"## cena {i + 1} {c.get('titulo', '')} {hms(a)}-{hms(b)}")
        linhas += [f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:04.1f} | {n} | {d:.0f}" for t, n, d in sorted(achados)]
    Path(destino).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"== Momentos pra efeito sonoro: {destino}", flush=True)


def lut(filme, destino):
    """Junta toda a correção de cor numa LUT 3D só (várias vezes mais rápido que a corrente de filtros)."""
    n = 6                                  # haldclut nível 6 -> cubo de 36
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"haldclutsrc={n}", "-frames:v", "1", "-vf",
                          f"format=gbrp10,{cor(filme)},format=rgb48le", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    v = np.frombuffer(raw, np.uint16).reshape(-1, 3) / 65535
    g = np.arange(n * n) / (n * n - 1)     # mistura com a imagem original: a live já sai do OBS com LUT
    neutro = np.stack([np.tile(g, n ** 4), np.tile(np.repeat(g, n * n), n * n), np.repeat(g, n ** 4)], 1)
    k = filme.get("cor", {}).get("intensidade", 1.0 if filme.get("recorte") else 0.45)
    v = neutro + (v - neutro) * k
    Path(destino).write_text(f"LUT_3D_SIZE {n * n}\n" + "\n".join(f"{a:.5f} {b:.5f} {c:.5f}" for a, b, c in v) + "\n")
    return f"lut3d=file='{camera._esc(destino)}'"


def filtro_final(filme):
    b = filme.get("cor", {}).get("brilho_difuso", 0.16 if filme.get("recorte") else 0.08)
    return (f"split[x][y];[y]scale=iw/4:-2,gblur=sigma=9,scale={L}:{A}[z];"
            f"[x][z]blend=all_mode=screen:c0_opacity={b}:c1_opacity=0:c2_opacity=0,vignette=angle={'PI/7' if filme.get('recorte') else 'PI/10'}")


def _titulos(filme, planos, inicio_cena, caminho):
    """Cartela de abertura, nome das cenas e créditos: serifa, sem efeito chamativo."""
    ev, t = [], legenda._t
    def linha(txt, a, b, y, tam, serif=True, esp=0, ent=700, sai=700):
        ev.append(f"Dialogue: 3,{t(a)},{t(b)},Base,,0,0,0,,{{\\an5\\pos({L // 2},{y})\\fn{'Culto Serif' if serif else 'Culto Sans'}"
                  f"\\fs{tam}\\fsp{esp}\\t(\\fsp{esp + 2})\\bord0\\shad0\\blur0.5\\fad({ent},{sai})}}{legenda._esc(txt)}")
    ab = filme.get("abertura", 5.0)
    if filme.get("titulo") and ab:
        linha(filme["titulo"], 0.6, ab, int(A * 0.46), 128, ent=1200, sai=900)
        if filme.get("subtitulo"):
            linha(filme["subtitulo"].upper(), 1.4, ab, int(A * 0.63), 30, serif=False, esp=9, ent=1000, sai=900)
    for i, c in enumerate(filme["cenas"]):
        if c.get("titulo"):
            t0 = inicio_cena[i] + 1.5
            ev.append(f"Dialogue: 3,{t(t0)},{t(t0 + 4)},Base,,0,0,0,,{{\\an1\\move(90,{A - 62},90,{A - 72},0,900)\\fnCulto Serif\\fs50"
                      f"\\bord0\\shad1\\blur0.4\\fad(800,700)}}{legenda._esc(c['titulo'])}")
    fim = filme["_total"]
    cred = filme.get("creditos") or []
    dur = filme.get("encerramento", 5.0) if cred else 0
    for i, x in enumerate(cred):
        linha(x, fim - dur + 0.6 + 0.3 * i, fim - 0.1, int(A * 0.5 + (i - (len(cred) - 1) / 2) * 74), 54 if i == 0 else 34, i == 0, 0 if i == 0 else 3)
    Path(caminho).write_text(legenda.cabecalho(L, A, 50, "F4EFE6", 60) + "\n".join(ev) + "\n", encoding="utf-8")


def montar(video, pasta, cfg, previa=False):
    global L, A
    filme = ler_json(pasta / "filme.json")
    video, ed = str(Path(video).resolve()), dict(cfg["edicao"])
    fps, tmp = ed["fps"], pasta / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    L, A = (1920, 804) if filme.get("recorte") else (1920, 1080)
    linha = planejar(video, filme, fps) if filme.get("recorte") else cenas_inteiras(video, filme, fps)
    if previa:
        momentos(video, filme, pasta / "momentos.txt")
        return folha_de_planos(video, linha, pasta / "decupagem.jpg", filme)

    # linha do tempo: cartela + cenas + créditos
    ab = filme.get("abertura", 5.0) if filme.get("titulo") else 0
    enc = filme.get("encerramento", 5.0) if filme.get("creditos") else 0
    partes, inicio_cena, q = [], {}, 0
    for i in range(len(filme["cenas"])):
        ps = [p for p in linha if p["cena"] == i]
        inicio_cena[i] = ab + q / fps
        partes.append((ps[0]["a"], ps[-1]["b"]))
        for p in ps:
            p["q0"] = q
            q += round((p["b"] - p["a"]) * fps)
            p["q1"] = q
    menor = min(b - a for a, b in partes)
    fus = min(filme.get("fusao", 1.6), menor / 2) if len(partes) > 1 else 0.04
    total = ab + q / fps + enc
    filme["_total"] = total

    def no_filme(t):
        for k, (a, b) in enumerate(partes):
            if a <= t <= b:
                return inicio_cena[k] + t - a
        return None

    ev = []
    for e in filme.get("efeitos", []):
        t = e["filme"] if "filme" in e else no_filme(_tempo(e["tempo"]))
        if t is None:
            print(f"   AVISO: efeito {e['som']} em {e['tempo']} está fora das cenas; ignorado.", flush=True)
        else:
            ev.append({**e, "t": t})
    if ev:
        efeitos.trilha(ev, total, tmp / "efeitos.wav")
        print(f"== {len(ev)} efeitos sonoros", flush=True)
    ass = tmp / "titulos.ass"
    _titulos(filme, linha, inicio_cena, ass)
    saida = pasta / f"{pasta.name}_filme.mp4"
    print(f"== Montando {hms(total)} em {len(partes)} cenas…", flush=True)
    camera.renderizar(video, partes, None, saida, L, A, ed, ass=ass, voz=False, crf=filme.get("crf", 18),
                      final=f"{filtro_final(filme)},noise=c0s={filme.get('cor', {}).get('grao', 3)}:c0f=t+u",
                      cru=lut(filme, tmp / "cor.cube"), alvo=filme.get("volume", -16), lra=18, cauda=1.5, emenda=fus,
                      preset=filme.get("preset", "medium"), efeitos=tmp / "efeitos.wav" if ev else None, antes=ab, depois=enc,
                      prontos=_quadros_do_filme(video, filme, linha, partes, fps, ab, enc, fus))
    print(f"== Pronto: {saida} ({hms(total)})", flush=True)
    return saida


def _quadros_do_filme(video, filme, linha, partes, fps, ab, enc, fus):
    """Gera os quadros prontos: cartela preta, cenas fundidas umas nas outras, créditos."""
    import cv2
    iw, ih = camera.dimensoes(video)
    D, preto, m = duracao(video), np.zeros((A, L, 3), np.uint8), int(fus * fps / 2)
    suave = lambda u: 0.5 - 0.5 * np.cos(np.pi * min(max(u, 0.0), 1.0))

    def enquadrar(img, cam):
        cx, cy, larg = cam
        if abs(larg - iw) < 1 and (iw, ih) == (L, A):
            return img
        e = L / larg
        return cv2.warpAffine(img, np.float32([[e, 0, L / 2 - cx * e], [0, e, A / 2 - cy * e]]), (L, A),
                              flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def cena(k):
        """Quadros da cena k com sobra de m quadros em cada ponta que se funde: (índice relativo, imagem)."""
        a, b = partes[k]
        n, antes, depois = round((b - a) * fps), m if k else 0, m if k + 1 < len(partes) else 0
        falta = max(0, antes - int(a * fps))                  # início do arquivo: congela em vez de estourar
        fonte = camera.quadros(video, a - (antes - falta) / fps, n + antes - falta + depois, fps, iw, ih, "hqdn3d=1.5:1:4:3")
        if not filme.get("recorte"):
            fonte = amaciar(fonte, fps, filme.get("amaciar", 0.3))
        ps, j, img = [p for p in linha if p["cena"] == k], 0, None
        for r in range(-antes, n + depois):
            if img is None or r >= -antes + falta:
                img = next(fonte)
            i = ps[0]["q0"] + r
            while j + 1 < len(ps) and i >= ps[j]["q1"]:
                j += 1
            p = ps[j]
            cam = lambda p: tuple(x + (y - x) * min(max((i - p["q0"]) / (p["q1"] - p["q0"]), -0.2), 1.2)
                                  for x, y in zip(p["cam0"], p["cam1"]))
            out, h = enquadrar(img, cam(p)), int(p["trans"] * fps) // 2
            # troca de plano dentro da cena (só existe com "recorte"): dissolve entre enquadramentos do mesmo instante
            if h and not p["nova_cena"] and p["entrada"] == "dissolve" and i - p["q0"] < h:
                out = cv2.addWeighted(out, 0.5 + 0.5 * (i - p["q0"]) / h, enquadrar(img, cam(ps[j - 1])), 0.5 - 0.5 * (i - p["q0"]) / h, 0)
            elif h and j + 1 < len(ps) and ps[j + 1]["entrada"] == "dissolve" and p["q1"] - i <= h:
                u = 0.5 - 0.5 * (p["q1"] - i) / h
                out = cv2.addWeighted(out, 1 - u, enquadrar(img, cam(ps[j + 1])), u, 0)
            yield out

    for _ in range(round(ab * fps)):
        yield preto
    # fusão centrada na emenda, com sobra dos dois lados: nenhum segundo das cenas se perde e o som funde junto
    guardados = []
    for k, (a, b) in enumerate(partes):
        n, ult = round((b - a) * fps), k + 1 == len(partes)
        entrada = next(p for p in linha if p["cena"] == k)["entrada"]
        novos, sobra = [], 2 * m if not ult else 0
        for r, img in enumerate(cena(k)):
            r2 = r - (m if k else 0)
            if k and r < 2 * m:
                u = (r + 0.5) / (2 * m)
                if entrada == "preto":        # apaga a cena anterior e só depois acende a nova
                    img = cv2.convertScaleAbs(guardados[r], alpha=suave(1 - 2 * u)) if u < 0.5 else cv2.convertScaleAbs(img, alpha=suave(2 * u - 1))
                else:
                    img = cv2.addWeighted(guardados[r], 1 - suave(u), img, suave(u), 0)
            elif not k and r < 1.5 * fps:
                img = cv2.convertScaleAbs(img, alpha=suave(r / (1.5 * fps)))
            if ult and n - r2 <= 1.8 * fps:
                img = cv2.convertScaleAbs(img, alpha=suave((n - r2) / (1.8 * fps)))
            if not ult and r2 >= n - m:
                novos.append(img)
            else:
                yield img
        guardados = novos
    for _ in range(round(enc * fps)):
        yield preto


def folha_de_planos(video, planos, destino, filme):
    """Decupagem: um quadro por plano, pra revisar a direção antes de renderizar tudo."""
    import cv2
    iw, ih = camera.dimensoes(video)
    lw, la, thumbs = 384, 161, []
    la = int(lw * A / L)
    marcas = [(i, p, t) for i, p in enumerate(planos) for t in
              (((p["a"] + p["b"]) / 2,) if filme.get("recorte") else np.linspace(p["a"] + 0.1, p["b"] - 0.1, 5))]
    for i, p, t in marcas:
        img = next(camera.quadros(video, t, 1, 30, iw, ih))
        cx, cy, larg = p["cam0"]
        e = lw / larg
        q = cv2.warpAffine(img, np.float32([[e, 0, lw / 2 - cx * e], [0, e, la / 2 - cy * e]]), (lw, la), flags=cv2.INTER_AREA)
        cv2.putText(q, f"{i + 1} {hms(t)} {p['tipo']} {p['b'] - p['a']:.0f}s {p['entrada']}", (6, 16), 0, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
        thumbs.append(q)
    while len(thumbs) % 5:
        thumbs.append(np.zeros((la, lw, 3), np.uint8))
    cv2.imwrite(str(destino), np.vstack([np.hstack(thumbs[i:i + 5]) for i in range(0, len(thumbs), 5)]))
    print(f"== Decupagem ({len(planos)} planos): {destino}", flush=True)
    return destino
