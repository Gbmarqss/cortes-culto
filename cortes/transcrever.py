"""Transcrição 100% local com faster-whisper (sem API, sem custo)."""
import os
import wave

import numpy as np

from .util import hms, run


def extrair_audio(video, wav):
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", wav])


def transcrever(wav, cfg):
    from faster_whisper import WhisperModel

    model = WhisperModel(cfg["modelo"], device="cpu", compute_type="int8",
                         cpu_threads=os.cpu_count() or 2)
    with wave.open(wav) as f:
        audio = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments, info = model.transcribe(
        audio, language=cfg["idioma"], word_timestamps=True, vad_filter=True,
        beam_size=1, initial_prompt=cfg.get("prompt_inicial"),
        condition_on_previous_text=False,
    )
    palavras = []
    for seg in segments:
        print(f"  [{hms(seg.start)}] {seg.text.strip()[:90]}", flush=True)
        for w in seg.words or []:
            txt = w.word.strip()
            if txt:
                palavras.append({"w": txt, "s": round(w.start, 3), "e": round(w.end, 3),
                                 "p": round(w.probability, 3)})
    return palavras


def energia(wav, janela=0.5):
    """Volume (dB) a cada `janela` segundos — usado pra achar momentos de ênfase."""
    with wave.open(wav) as f:
        sr = f.getframerate()
        dados = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
    n = int(sr * janela)
    k = len(dados) // n
    blocos = dados[: k * n].astype(np.float32).reshape(k, n) / 32768.0
    rms = np.sqrt((blocos ** 2).mean(axis=1)) + 1e-9
    return (20 * np.log10(rms)).round(2).tolist(), janela


def srt(palavras, caminho, mapear=None, max_chars=42, max_dur=4.0):
    """Gera SRT a partir das palavras. `mapear` converte tempo original -> tempo editado."""
    linhas, bloco = [], []
    for w in palavras:
        if bloco and (len(" ".join(x["w"] for x in bloco + [w])) > max_chars
                      or w["e"] - bloco[0]["s"] > max_dur
                      or w["s"] - bloco[-1]["e"] > 0.8):
            linhas.append(bloco)
            bloco = []
        bloco.append(w)
    if bloco:
        linhas.append(bloco)
    out, i = [], 1
    for b in linhas:
        s, e = b[0]["s"], b[-1]["e"]
        if mapear:
            s, e = mapear(s), mapear(e)
            if s is None or e is None or e <= s:
                continue
        out.append(f"{i}\n{hms(s, True)} --> {hms(e, True)}\n{' '.join(x['w'] for x in b)}\n")
        i += 1
    with open(caminho, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def texto_corrido(palavras, caminho, pausa=1.5):
    """Transcrição legível, quebrando parágrafo em pausas, com timestamp."""
    paras, atual, ini = [], [], None
    for i, w in enumerate(palavras):
        if ini is None:
            ini = w["s"]
        atual.append(w["w"])
        prox = palavras[i + 1] if i + 1 < len(palavras) else None
        if prox is None or (prox["s"] - w["e"] > pausa and w["w"][-1:] in ".!?") or len(atual) > 120:
            paras.append(f"[{hms(ini)}] {' '.join(atual)}")
            atual, ini = [], None
    with open(caminho, "w", encoding="utf-8") as f:
        f.write("\n\n".join(paras) + "\n")
