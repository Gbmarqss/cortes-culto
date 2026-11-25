"""
Uso:
  python -m cortes video.mp4                      # processa um vídeo local -> saida/<nome>/
  python -m cortes video.mp4 --manual "12:30-13:20,45:10-46:00"   # cortes escolhidos por você
  python -m cortes --drive                        # ciclo completo: Drive -> processa -> Drive
  python -m cortes --drive --checar               # só diz se tem vídeo novo (pro GitHub Actions)
"""
import argparse
import os
import shutil
from pathlib import Path

from . import drive
from .util import carregar_config


def main():
    ap = argparse.ArgumentParser(prog="cortes")
    ap.add_argument("video", nargs="?")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--manual", help='faixas "mm:ss-mm:ss,..." em vez da escolha automática')
    ap.add_argument("--drive", action="store_true")
    ap.add_argument("--checar", action="store_true")
    a = ap.parse_args()
    cfg = carregar_config(a.config)

    if a.drive:
        lista = drive.novos(cfg["drive"])
        if a.checar:
            print(f"{len(lista)} vídeo(s) novo(s): {lista}")
            if os.environ.get("GITHUB_OUTPUT"):
                with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                    f.write(f"novos={len(lista)}\n")
            return
        from . import pipeline
        for nome in lista:
            base = Path(nome).stem
            local = Path("entrada") / nome
            local.parent.mkdir(exist_ok=True)
            drive.baixar(cfg["drive"], nome, str(local))
            pasta = Path(a.saida) / base
            pipeline.processar(local, pasta, cfg, a.manual)
            drive.enviar(cfg["drive"], pasta, base)
            drive.arquivar(cfg["drive"], nome)
            local.unlink()
            shutil.rmtree(pasta, ignore_errors=True)
        return

    if not a.video:
        ap.error("informe o vídeo ou use --drive")
    from . import pipeline
    pipeline.processar(a.video, Path(a.saida) / Path(a.video).stem, cfg, a.manual)


if __name__ == "__main__":
    main()
