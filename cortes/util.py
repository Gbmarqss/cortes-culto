import functools
import json
import re
import subprocess
import unicodedata
from pathlib import Path

import yaml


def carregar_config(caminho="config.yaml"):
    with open(caminho, encoding="utf-8") as f:
        return yaml.safe_load(f)


def run(cmd, **kw):
    """Roda um comando e explode com a saída de erro se falhar."""
    print("$", " ".join(str(c) for c in cmd)[:300], flush=True)
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"Falhou ({r.returncode}): {cmd[0]}\n{r.stderr[-3000:]}")
    return r.stdout


@functools.lru_cache(maxsize=None)
def opcao_filtro():
    """Opção pra ler o grafo de filtros de um arquivo. ffmpeg 7+ usa `-/filter_complex`
    (o antigo `-filter_complex_script` foi removido no 8)."""
    m = re.match(r"ffmpeg version n?(\d+)\.", run(["ffmpeg", "-version"]))
    return "-filter_complex_script" if m and int(m.group(1)) < 7 else "-/filter_complex"


def duracao(video):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", video])
    return float(out.strip())


def normalizar(texto):
    """minúsculo, sem acento, sem pontuação — pra comparar palavras."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def slug(texto, n=40):
    return re.sub(r"\s+", "_", normalizar(texto))[:n].strip("_") or "corte"


def hms(t, ms=False):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    if ms:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"


def salvar_json(obj, caminho):
    Path(caminho).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def ler_json(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))
