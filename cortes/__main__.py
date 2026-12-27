"""
Uso:
  python -m cortes baixar <id_do_drive> [nome]        # baixa pelo link do Drive -> entrada/
  python -m cortes preparar entrada/video.mp4         # transcreve + gera revisao_base.txt
  python -m cortes finalizar entrada/video.mp4 [--revisao saida/video/revisao.json]
  python -m cortes auto entrada/video.mp4             # tudo sem revisão (100% script)
"""
import argparse
import subprocess
from pathlib import Path

from .util import carregar_config

RAIZ = Path(__file__).resolve().parent.parent


def baixar(file_id, nome=None):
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


def main():
    ap = argparse.ArgumentParser(prog="cortes")
    ap.add_argument("etapa", choices=["baixar", "preparar", "finalizar", "auto"])
    ap.add_argument("alvo", help="vídeo (ou id do Drive em 'baixar')")
    ap.add_argument("nome", nargs="?", help="nome do arquivo em 'baixar'")
    ap.add_argument("--revisao")
    ap.add_argument("--so-cortes", action="store_true", help="refaz só os verticais")
    ap.add_argument("--modo", choices=["rapido", "completo"],
                    help="vídeo do YouTube: rapido = copia a imagem | completo = recria (corta pausas, filtros)")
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
    elif a.etapa == "finalizar":
        rev = a.revisao or (pasta / "revisao.json" if (pasta / "revisao.json").exists() else None)
        pipeline.finalizar(a.alvo, pasta, cfg, rev, youtube=not a.so_cortes)
    else:
        pipeline.processar(a.alvo, pasta, cfg)


if __name__ == "__main__":
    main()
