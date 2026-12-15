"""Edição produzida (opcional) com o FilmCraft: trechos do vídeo original em sequência, com
transição entre eles e exportação H.264. Serve pra resumo do culto, vídeo de aniversário etc.

Não faz parte do fluxo padrão (esse segue com ffmpeg + Remotion). Precisa do `filmcraft-cli`
(https://github.com/storytold/filmcraft): `cargo build --release -p filmcraft-cli` (~10 min).

Uso:  python -m cortes produzir entrada/<video>.mp4
Lê o bloco "produzido" do saida/<video>/revisao.json:
  "produzido": {
    "nome": "resumo",                       # arquivo de saída: saida/<video>/produzido/<nome>.mp4
    "trechos": [{"inicio": "h:mm:ss", "fim": "h:mm:ss"}, ...],
    "transicao": {"efeito": "cross_dissolve", "quadros": 15},   # opcional
    "kbps": 6000                            # opcional (padrão 6000)
  }
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .util import ler_json

TICKS = 254016000000  # ticks por segundo do FilmCraft


def _tempo(txt):
    if isinstance(txt, (int, float)):
        return float(txt)
    t = 0.0
    for p in str(txt).split(":"):
        t = t * 60 + float(p)
    return t


def achar_cli(cfg=None):
    """config.yaml (filmcraft.cli) > $FILMCRAFT_CLI > PATH > checkout irmão em ../storytold/filmcraft."""
    candidatos = [(cfg or {}).get("filmcraft", {}).get("cli"), os.environ.get("FILMCRAFT_CLI"),
                  shutil.which("filmcraft-cli"),
                  str(Path(__file__).resolve().parents[2] / "storytold/filmcraft/target/release/filmcraft-cli")]
    for c in candidatos:
        if c and Path(c).is_file():
            return str(c)
    raise SystemExit("filmcraft-cli não encontrado. Compile (cargo build --release -p filmcraft-cli em "
                     "github.com/storytold/filmcraft) e informe o caminho em FILMCRAFT_CLI ou em "
                     "filmcraft.cli no config.yaml.")


def _rodar(cli, linhas, tmp, nome, projeto=None, salvar_como=None, salvar=False):
    """Roda um script JSONL; devolve {linha: resultado}. Para no primeiro erro."""
    script = tmp / f"{nome}.jsonl"
    script.write_text("\n".join(json.dumps(l, ensure_ascii=False) for l in linhas) + "\n", encoding="utf-8")
    cmd = [cli]
    if projeto:
        cmd += ["--project", str(projeto)]
    if salvar:
        cmd += ["--save"]
    if salvar_como:
        cmd += ["--save-as", str(salvar_como)]
    cmd += ["run", str(script)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = {}
    for ln in r.stdout.splitlines():
        try:
            j = json.loads(ln)
        except ValueError:
            continue
        if not j.get("ok", False):
            raise SystemExit(f"FilmCraft falhou em '{j.get('id')}': {j.get('error')}")
        out[j["line"]] = j["result"]
    if r.returncode != 0:
        raise SystemExit(f"FilmCraft saiu com código {r.returncode}:\n{r.stderr[-800:]}")
    return out


def _info(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "json", str(video)],
                       capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    n, d = s["r_frame_rate"].split("/")
    return s["width"], s["height"], float(n) / float(d)


def produzir(video, pasta, cfg):
    video = Path(video).resolve()
    rev = ler_json(pasta / "revisao.json") if (pasta / "revisao.json").exists() else {}
    p = rev.get("produzido")
    if not p or not p.get("trechos"):
        raise SystemExit('Nada a produzir: ponha "produzido": {"trechos": [...]} no revisao.json.')
    cli = achar_cli(cfg)
    nome = p.get("nome", "resumo")
    saida_dir = pasta / "produzido"
    saida_dir.mkdir(exist_ok=True)
    tmp = saida_dir / ".tmp"
    tmp.mkdir(exist_ok=True)
    projeto = saida_dir / f"{nome}.fcproj"
    if projeto.exists():
        shutil.rmtree(projeto) if projeto.is_dir() else projeto.unlink()
    destino = saida_dir / f"{nome}.mp4"
    w, h, fps = _info(video)

    # 1) projeto + importação (o id do item vem do resultado)
    r = _rodar(cli, [{"id": "file.newProject", "params": {"name": nome, "path": str(projeto)}},
                     {"id": "file.import", "params": {"paths": [str(video)]}}], tmp, "1_importar",
               salvar_como=projeto)
    item = r[2]["items"][0]

    # 2) sequência na resolução/fps do original + trechos um depois do outro
    linhas = [{"id": "file.newSequence", "params": {"name": nome, "width": w, "height": h, "fps": fps}}]
    t = 0.0
    for tr in p["trechos"]:
        ini, fim = _tempo(tr["inicio"]), _tempo(tr["fim"])
        linhas.append({"id": "timeline.place", "params": {
            "item": item, "track": "V1", "audioTrack": "A1", "seconds": round(t, 3),
            "sourceIn": {"seconds": ini}, "duration": {"seconds": round(fim - ini, 3)}}})
        t += fim - ini
    r = _rodar(cli, linhas, tmp, "2_trechos", projeto=projeto, salvar=True)
    clipes = [r[i + 2]["clips"][:2] for i in range(len(p["trechos"]))]  # [[video, audio], ...]

    # 3) transições entre trechos + exportação
    linhas = []
    tz = p.get("transicao", {"efeito": "cross_dissolve", "quadros": 15})
    if tz:
        for v, a in clipes[1:]:
            linhas.append({"id": "sequence.applyVideoTransition",
                           "params": {"clip": v, "edge": "in", "frames": tz.get("quadros", 15),
                                      "effect": tz.get("efeito", "cross_dissolve")}})
            linhas.append({"id": "sequence.applyAudioTransition",
                           "params": {"clip": a, "edge": "in", "frames": tz.get("quadros", 15),
                                      "effect": "constant_power"}})
    linhas.append({"id": "file.exportMedia", "params": {
        "path": str(destino), "format": "h264", "bitrateMode": "vbr1Pass",
        "bitrateKbps": p.get("kbps", 6000), "loudnessLufs": cfg["edicao"].get("loudness", -14),
        "wait": True}})
    r = _rodar(cli, linhas, tmp, "3_exportar", projeto=projeto, salvar=True)
    res = r[len(linhas)]
    dur = res["result"]["frames"] / fps
    print(f"== Pronto: {destino} ({dur:.0f}s de vídeo, renderizado a {res['result']['render_fps']:.0f} quadros/s)")
    print(f"   Projeto editável no FilmCraft: {projeto}")
    return destino
