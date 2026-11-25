"""Formato vertical 9:16 + legenda animada palavra a palavra (estilo Reels/TikTok)."""


def _cor_ass(rgb):
    rgb = rgb.lstrip("#")
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def _t(s):
    h, r = divmod(max(s, 0), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(txt):
    return txt.replace("\\", "").replace("{", "(").replace("}", ")")


def gerar_ass(palavras, mapa, caminho, cfg_leg, formato, marca="", duracao=None):
    """palavras em tempo original; mapa converte pro tempo do corte."""
    blur = formato == "blur"
    # blur: legenda logo abaixo do vídeo central; crop: terço inferior
    al_leg, mv_leg = (8, 1330) if blur else (2, cfg_leg.get("altura", 380))
    contorno = cfg_leg.get("contorno", 4)
    branco, destaque = _cor_ass(cfg_leg["cor"]), _cor_ass(cfg_leg["destaque"])
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Leg,{cfg_leg['fonte']},{cfg_leg['tamanho']},{branco},{branco},&H00000000&,&H80000000&,-1,0,0,0,100,100,0,0,1,{contorno},{max(1, contorno // 2)},{al_leg},60,60,{mv_leg},1
Style: Marca,{cfg_leg['fonte']},54,&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&H80000000&,-1,0,0,0,100,100,0,0,1,4,2,8,60,60,{420 if blur else 160},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ws = []
    for w in palavras:
        s, e = mapa(w["s"]), mapa(w["e"])
        if s is None or e is None:
            continue
        txt = w["w"].upper() if cfg_leg["maiusculas"] else w["w"]
        ws.append({"w": _esc(txt), "s": s, "e": max(e, s + 0.05)})

    # agrupa em blocos curtos, quebrando em pontuação/pausa
    blocos, atual = [], []
    for i, w in enumerate(ws):
        atual.append(w)
        prox = ws[i + 1] if i + 1 < len(ws) else None
        if (prox is None or len(atual) >= cfg_leg["palavras_por_bloco"]
                or w["w"][-1:] in ".!?," or prox["s"] - w["e"] > 0.5):
            blocos.append(atual)
            atual = []

    linhas = []
    for n, b in enumerate(blocos):
        prox_bloco = blocos[n + 1][0]["s"] if n + 1 < len(blocos) else 1e9
        for k, w in enumerate(b):
            fim = b[k + 1]["s"] if k + 1 < len(b) else min(w["e"] + 0.15, prox_bloco)
            partes = [(f"{{\\c{destaque}}}{x['w']}{{\\c{branco}}}" if x is w else x["w"]) for x in b]
            linhas.append(f"Dialogue: 0,{_t(w['s'])},{_t(fim)},Leg,,0,0,0,,{' '.join(partes)}")
    if marca and duracao:
        linhas.append(f"Dialogue: 1,{_t(0)},{_t(duracao)},Marca,,0,0,0,,{_esc(marca)}")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(cab + "\n".join(linhas) + "\n")


def _esc_caminho(p):
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def cadeia(formato, ass_path, crop_x=0.5, cmds=None, cw=None, x0=0, libras=None):
    """libras: [x0,y0,x1,y1] (fração do quadro) = área do intérprete, vira quadrinho no vertical."""
    ass = _esc_caminho(ass_path)
    if formato == "pessoa":
        enq = (f"sendcmd=f='{_esc_caminho(cmds)}',crop@enq=w={cw}:h=ih:x={x0}:y=0,"
               f"scale=1080:1920:flags=lanczos,setsar=1")
        if not libras:
            return f"[v0]{enq},ass='{ass}',format=yuv420p[v]"
        a, b, c, d = libras
        # quadrinho no canto direito, acima da legenda, com borda branca fina
        return (f"[v0]split[m][l];[m]{enq}[base];"
                f"[l]crop=iw*{c - a:.4f}:ih*{d - b:.4f}:iw*{a:.4f}:ih*{b:.4f},"
                f"scale=-2:560,pad=iw+8:ih+8:4:4:white[pip];"
                f"[base][pip]overlay=W-w-36:H-h-560,ass='{ass}',format=yuv420p[v]")
    if formato == "crop":
        return (f"[v0]scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920:(iw-1080)*{crop_x}:(ih-1920)/2,ass='{ass}',format=yuv420p[v]")
    return ("[v0]split[a][b];"
            "[a]scale=540:960:force_original_aspect_ratio=increase,crop=540:960,"
            "gblur=sigma=18,eq=brightness=-0.10,scale=1080:1920[bg];"
            "[b]scale=1080:-2[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,ass='{ass}',format=yuv420p[v]")
