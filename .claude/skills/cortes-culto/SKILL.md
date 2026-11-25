---
name: cortes-culto
description: Pipeline de cortes da pregação (Drive -> Whisper local -> ffmpeg -> Drive). Use ao ajustar, depurar ou rodar os cortes do culto, mudar legenda/formato/critérios de escolha, ou refazer cortes manuais.
---

# Cortes do culto — mapa rápido (leia isto ANTES de abrir código)

Fluxo: `cortes/__main__.py` → `pipeline.processar()`:
1. `transcrever.py` — ffmpeg extrai wav 16k → faster-whisper (CPU, int8) → `transcricao.json` (lista `{w,s,e,p}`), cacheado.
2. `editar.py` — `segmentos_fala()` corta pausas > `edicao.pausa_max`; `Mapa` converte tempo original→editado; `renderizar()` = ffmpeg select/aselect alinhado ao frame + loudnorm.
3. `selecionar.py` — candidatos por frases entre `duracao_min/max`; nota = pesos de palavras-chave, energia (dB), gancho, ritmo, confiança. Confiança < 0.55 = provável louvor, nota cai pela metade.
4. `vertical.py` — ASS com palavra destacada + cadeia ffmpeg `blur` ou `crop` 1080x1920.
5. `drive.py` — rclone: Entrada → Saida/<nome>, original vai pra Processados.

## Regras
- Quase todo ajuste é no `config.yaml` — prefira mudar lá a mexer em código.
- NÃO use API de IA no pipeline: é por script de propósito (custo zero).
- Não leia `transcricao.json` inteiro (é grande); use `transcricao.txt` ou `candidatos.json`.

## Comandos
```bash
python -m cortes video.mp4                       # local -> saida/<nome>/
python -m cortes video.mp4 --manual "12:30-13:20"  # cortes escolhidos (transcrição reaproveitada)
python -m cortes --drive                         # ciclo completo
```
Teste rápido: gere áudio com `espeak-ng -v pt-br` + `ffmpeg -f lavfi -i testsrc2` e rode com config de duração menor.
