"""
Uso:
  python -m cortes baixar <id_do_drive|link> [nome]   # id do Drive, ou link do YouTube (yt-dlp) -> entrada/
  python -m cortes preparar entrada/video.mp4         # transcreve + gera revisao_base.txt
  python -m cortes finalizar entrada/video.mp4 [--revisao saida/video/revisao.json]
  python -m cortes auto entrada/video.mp4             # tudo sem revisão (100% script)
  python -m cortes motion entrada/video.mp4           # renderiza os templates de motion (pasta motion/)
  python -m cortes produzir entrada/video.mp4         # (opcional) edição produzida no FilmCraft: trechos + transições
  python -m cortes cantata entrada/video.mp4 [--previa]   # cantata/musical como filme (lê saida/<video>/filme.json)
"""
import argparse
import subprocess
from pathlib import Path

from .util import carregar_config

RAIZ = Path(__file__).resolve().parent.parent


def baixar_link(url, nome=None):
    """Link de YouTube (ou outro site que o yt-dlp suporte) -> entrada/. Melhor rodar no seu computador:
    de servidores em nuvem o YouTube costuma recusar o download (HTTP 403)."""
    import shutil
    if not shutil.which("yt-dlp"):
        raise SystemExit("yt-dlp não encontrado: pip install -U yt-dlp")
    destino = RAIZ / "entrada" / (nome or "%(id)s.mp4")
    destino.parent.mkdir(exist_ok=True)
    cmd = ["yt-dlp", "--no-playlist", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
           "--merge-output-format", "mp4", "-o", str(destino), "--print", "after_move:filepath", url]
    if shutil.which("node") or shutil.which("deno"):  # runtime JS que o yt-dlp usa pro YouTube
        cmd[1:1] = ["--js-runtimes", "deno" if shutil.which("deno") else "node"]
    r = subprocess.run(cmd)
    if r.returncode:
        raise SystemExit("O yt-dlp não conseguiu baixar (HTTP 403 é comum em servidores em nuvem). "
                         "Baixe no seu computador (yt-dlp <link>) e coloque o arquivo em entrada/ "
                         "ou suba no Drive Brutos.")


def baixar(file_id, nome=None):
    if str(file_id).startswith(("http://", "https://")):
        return baixar_link(file_id, nome)
    destino = RAIZ / "entrada" / (nome or f"{file_id}.mp4")
    destino.parent.mkdir(exist_ok=True)
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    subprocess.run(["curl", "-sSL", "--fail", "--retry", "3", "-o", str(destino), url], check=True)
    with open(destino, "rb") as f:
        if b"<html" in f.read(2048).lower():
            destino.unlink()
            raise SystemExit("O Drive devolveu uma página, não o vídeo: o arquivo precisa estar "
                             "compartilhado como 'qualquer pessoa com o link'.")
    print(destino)


def motion(pasta):
    """Renderiza cada JSON de saida/<video>/cortes/motion/ com o template Remotion indicado nele."""
    import glob
    import json
    import os
    origem = pasta / "cortes" / "motion"
    jsons = sorted(origem.glob("*.json"))
    if not jsons:
        raise SystemExit(f"Nada em {origem}: rode 'finalizar' com \"cards\" no revisao.json.")
    dir_motion = RAIZ / "motion"
    if not (dir_motion / "node_modules").exists():
        subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=dir_motion, check=True)
    env = dict(os.environ)
    if not env.get("REMOTION_CHROME"):  # Chrome já instalado (ex.: Playwright) evita o download do Remotion
        achados = glob.glob("/opt/pw-browsers/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell")
        if achados:
            env["REMOTION_CHROME"] = achados[0]
    destino = pasta / "motion"
    destino.mkdir(exist_ok=True)
    for j in jsons:
        template = json.loads(j.read_text(encoding="utf-8"))["template"]
        out = destino / f"{j.stem}.mp4"
        print(f"== {template}: {out.name}", flush=True)
        subprocess.run(["npx", "remotion", "render", "src/index.ts", template, str(out),
                        f"--props={j}", f"--public-dir={origem}", "--log=warn"],
                       cwd=dir_motion, env=env, check=True)
    print(f"== Pronto: {destino}", flush=True)


def main():
    ap = argparse.ArgumentParser(prog="cortes")
    ap.add_argument("etapa", choices=["baixar", "preparar", "finalizar", "auto", "motion", "produzir", "cantata"])
    ap.add_argument("alvo", help="vídeo (ou id do Drive em 'baixar')")
    ap.add_argument("nome", nargs="?", help="nome do arquivo em 'baixar'")
    ap.add_argument("--revisao")
    ap.add_argument("--so-cortes", action="store_true", help="refaz só os verticais")
    ap.add_argument("--modo", choices=["rapido", "completo"],
                    help="vídeo do YouTube: rapido = copia a imagem | completo = recria (corta pausas, filtros)")
    ap.add_argument("--previa", action="store_true", help="cantata: só a folha de planos (rápido)")
    ap.add_argument("--saida", default=str(RAIZ / "saida"))
    ap.add_argument("--config", default=str(RAIZ / "config.yaml"))
    a = ap.parse_args()

    if a.etapa == "baixar":
        return baixar(a.alvo, a.nome)

    from . import pipeline
    cfg = carregar_config(a.config)
    if a.modo:
        cfg["edicao"]["modo_youtube"] = a.modo
    pasta = Path(a.saida) / Path(a.alvo).stem
    if a.etapa == "preparar":
        pipeline.preparar(a.alvo, pasta, cfg)
    elif a.etapa == "cantata":
        from . import cinema
        cinema.montar(a.alvo, pasta, cfg, a.previa)
    elif a.etapa == "motion":
        motion(pasta)
    elif a.etapa == "produzir":
        from . import produzir
        produzir.produzir(a.alvo, pasta, cfg)
    elif a.etapa == "finalizar":
        rev = a.revisao or (pasta / "revisao.json" if (pasta / "revisao.json").exists() else None)
        pipeline.finalizar(a.alvo, pasta, cfg, rev, youtube=not a.so_cortes)
    else:
        pipeline.processar(a.alvo, pasta, cfg)


if __name__ == "__main__":
    main()
