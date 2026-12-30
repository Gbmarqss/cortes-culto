"""Legenda com cara de editor: quebra por sentido (não a cada N palavras) e destaca só o que importa.

Regras de quebra do guia pt-BR da Netflix: quebra depois de pontuação e antes de conjunção/preposição;
nunca separa artigo do nome, preposição do complemento, "não" do verbo etc. No máximo 2 linhas, a de baixo maior."""
from .util import normalizar

# palavras que não podem terminar um bloco/linha: pertencem ao que vem depois
PRENDE = set("""a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para pra pro com sem
sob sobre entre ate ao aos e ou mas que se como quando porque nem nao meu minha meus minhas teu tua seu sua seus suas nosso
nossa nossos nossas este esta esse essa aquele aquela isso cada todo toda todos todas muito mais tao eu tu ele ela nos eles
elas voce voces me te lhe foi ser estar esta estou vai vou tem ha pastor pr santo sao""".split())
ANTES = set("e ou mas porque que quando para pra com sem como nem se".split())  # bom lugar pra começar bloco


def _dentro(ws):
    return len(" ".join(w["w"] for w in ws))


def _custo(ws, prox, alvo, maximo):
    n = _dentro(ws)
    if n > maximo and len(ws) > 1:
        return 1e6
    c = ((n - alvo) / 7.0) ** 2
    ult, pausa = ws[-1], (prox["s"] - ws[-1]["e"]) if prox else 9
    if ult["w"][-1:] in ".!?…":
        c -= 8
    elif ult["w"][-1:] in ",;:":
        c -= 4
    elif prox and normalizar(ult["w"]) in PRENDE:
        c += 14
    if prox and normalizar(prox["w"]) in ANTES:
        c -= 1.5
    if pausa > 0.35:
        c -= 4
    if prox and ult.get("d") and prox.get("d"):   # não parte uma expressão destacada
        c += 16
    for a, b in zip(ws, ws[1:]):          # pausa ou fim de frase no meio do bloco = entrega antes da hora
        if b["s"] - a["e"] > 0.6:
            c += 10
        if a["w"][-1:] in ".!?…":
            c += 9
    dur = ult["e"] - ws[0]["s"] + min(max(pausa, 0), 0.6)
    if dur < 0.8:
        c += 8 * (0.8 - dur) / 0.8 + 2
    if dur > 0 and n / dur > 20:           # rápido demais pra ler
        c += 3
    return c


def blocos(ws, alvo=26, maximo=42):
    """Divide a fala em blocos de leitura (programação dinâmica: melhor divisão da frase toda)."""
    n = len(ws)
    melhor, de = [0.0] + [1e18] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - 12), j):
            c = melhor[i] + _custo(ws[i:j], ws[j] if j < n else None, alvo, maximo)
            if c < melhor[j]:
                melhor[j], de[j] = c, i
    out, j = [], n
    while j > 0:
        out.append(ws[de[j]:j])
        j = de[j]
    return out[::-1]


def linhas(bloco, max_linha=22):
    """1 ou 2 linhas; prefere quebra gramatical e a linha de baixo maior."""
    if _dentro(bloco) <= max_linha or len(bloco) < 2:
        return [bloco]
    def nota(k):
        a, b = _dentro(bloco[:k]), _dentro(bloco[k:])
        c = max(a, b) + (4 if a > b else 0)
        if normalizar(bloco[k - 1]["w"]) in PRENDE:
            c += 12
        if bloco[k - 1].get("d") and bloco[k].get("d"):
            c += 16
        if bloco[k - 1]["w"][-1:] in ",;:.!?":
            c -= 6
        return c
    k = min(range(1, len(bloco)), key=nota)
    return [bloco[:k], bloco[k:]]


def _marcar(ws, destaques):
    """Marca as palavras das expressões em `destaques` (escolhidas na revisão)."""
    norm = [normalizar(w["w"]) for w in ws]
    for d in destaques or ():
        alvo = normalizar(d).split()
        for i in range(len(norm) - len(alvo) + 1):
            if alvo and norm[i:i + len(alvo)] == alvo:
                for w in ws[i:i + len(alvo)]:
                    w["d"] = True


def _t(s):
    s = max(s, 0)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def _cor(rgb):
    rgb = rgb.lstrip("#")
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def _esc(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")")


def faixa(nome, sub, L, A, ini=0.8, dur=4.2, topo=False):
    """Nome + referência: linha fina que cresce e texto que sobe. Discreto, sem caixa."""
    x, y = int(L * 0.07), int(A * (0.14 if topo else 0.80))
    f1, f2, t0, t1 = int(min(L, A) * 0.048), int(min(L, A) * 0.036), _t(ini), _t(ini + dur)
    ev = [f"Dialogue: 2,{t0},{t1},Base,,0,0,0,,{{\\an7\\pos({x},{y})\\fscy0\\t(0,350,0.5,\\fscy100)\\fad(0,300)"
          f"\\bord0\\shad0\\1c&H66E0FF&\\p1}}m 0 0 l 6 0 6 {int(f1 * 2.35)} 0 {int(f1 * 2.35)}{{\\p0}}",
          f"Dialogue: 2,{t0},{t1},Base,,0,0,0,,{{\\an7\\move({x + 26},{y + 14},{x + 26},{y},150,600)\\fad(350,300)\\fs{f1}}}{_esc(nome)}"]
    if sub:
        ev.append(f"Dialogue: 2,{t0},{t1},Base,,0,0,0,,{{\\an7\\move({x + 26},{y + int(f1 * 1.3) + 14},{x + 26},{y + int(f1 * 1.3)},300,750)"
                  f"\\fad(500,300)\\fs{f2}\\1a&H30&}}{_esc(sub)}")
    return ev


def cabecalho(L, A, tam, cor, margem):
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {L}
PlayResY: {A}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Base,Culto Sans,{tam},{_cor(cor)[:-1].replace('&H', '&H00')},&H00FFFFFF,&H50000000,&H70000000,0,0,0,0,100,100,0,0,1,2,2,2,70,70,{margem},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def gerar(ws, caminho, lg, L, A, destaques=(), extras=(), total=None):
    """ws: palavras já no tempo do corte. Escreve o .ass (legenda + eventos extras)."""
    vert = A > L
    tam = lg.get("tamanho", 68) if vert else int(A * 0.05)
    margem = lg.get("altura", 470) if vert else int(A * 0.075)
    cor2 = _cor(lg.get("destaque", "FFE066"))
    ws = [dict(w) for w in ws]
    _marcar(ws, destaques)
    ev = list(extras)
    bs = blocos(ws, 26 if vert else 38, 42 if vert else 74) if ws else []
    for i, b in enumerate(bs):
        ini = max(0, b[0]["s"] - 0.06)
        fim = b[-1]["e"] + 0.4
        if i + 1 < len(bs):               # emenda com o próximo se o intervalo for curto (não pisca)
            px = bs[i + 1][0]["s"] - 0.06
            fim = px if px - b[-1]["e"] < 0.7 else fim
        if total:
            fim = min(fim, total)
        txt = []
        for ln in linhas(b, 22 if vert else 40):
            out, dentro = "", False
            for w in ln:
                d = bool(w.get("d"))
                if d and not dentro:
                    out += f"{{\\fnCulto Serif\\fs{int(tam * 1.32)}\\1c{cor2}}}"
                elif dentro and not d:
                    out += f"{{\\fnCulto Sans\\fs{tam}\\1c{_cor(lg.get('cor', 'FFFFFF'))}}}"
                dentro = d
                out += _esc(w["w"]) + " "
            if dentro:
                out += f"{{\\fnCulto Sans\\fs{tam}\\1c{_cor(lg.get('cor', 'FFFFFF'))}}}"
            txt.append(out.strip())
        # entrada só depois de pausa; no meio da frase troca seca, como legenda de filme
        nova = i == 0 or b[0]["s"] - bs[i - 1][-1]["e"] > 0.3
        anim = f"\\blur0.6\\fad({120 if nova else 0},{0 if i + 1 < len(bs) and fim >= bs[i + 1][0]['s'] - 0.1 else 120})"
        ev.append(f"Dialogue: 1,{_t(ini)},{_t(fim)},Base,,0,0,0,,{{{anim}}}" + "\\N".join(txt))
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(cabecalho(L, A, tam, lg.get("cor", "FFFFFF"), margem) + "\n".join(ev) + "\n")
    return bs
