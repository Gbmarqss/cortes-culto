"""Sincroniza com o Google Drive via rclone (usa a SUA conta e a SUA cota do Drive)."""
import json
import subprocess
from pathlib import Path

from .util import run

VIDEO = (".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm")


def _r(cfg, pasta, nome=""):
    return f"{cfg['remoto']}:{pasta}" + (f"/{nome}" if nome else "")


def novos(cfg):
    r = subprocess.run(["rclone", "lsjson", "--files-only", _r(cfg, cfg["entrada"])],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return [f["Path"] for f in json.loads(r.stdout or "[]") if f["Path"].lower().endswith(VIDEO)]


def baixar(cfg, nome, destino):
    run(["rclone", "copyto", "--progress", _r(cfg, cfg["entrada"], nome), destino])


def enviar(cfg, pasta_local, nome_destino):
    run(["rclone", "copy", str(pasta_local), _r(cfg, cfg["saida"], nome_destino),
         "--exclude", ".tmp/**", "--exclude", "*.json"])


def arquivar(cfg, nome):
    run(["rclone", "moveto", _r(cfg, cfg["entrada"], nome), _r(cfg, cfg["processados"], nome)])
