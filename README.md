# Cortes do Culto

Você joga a live ou a gravação do culto na pasta `Videos/Brutos` do Drive, abre uma conversa no Claude Code com este repositório e escreve **"processa o vídeo novo do culto"**.

O resultado vai pra `Videos/Editados/<nome do vídeo>/`:

| Arquivo | O que é |
|---|---|
| `pregacao_youtube.mp4` | Só a pregação, na horizontal: sem louvor, avisos e pausas longas, com volume normalizado e fade |
| `pregacao_youtube.srt` | Legenda revisada, pra subir no YouTube como arquivo |
| `cortes/*.mp4` | Cortes verticais em tela cheia que seguem o pregador, com legenda discreta |
| `publicacao.md` | Títulos e descrições pro YouTube e pra cada corte |

## Como funciona
```
preparar   [script]  Whisper local transcreve → revisao_base.txt (texto compacto, louvor agrupado)
revisão    [Claude]  corrige a legenda, acha início/fim da pregação, escolhe cortes, escreve títulos
finalizar  [script]  ffmpeg + OpenCV: vídeo do YouTube + verticais com enquadramento automático
```
O processamento pesado não usa IA paga: Whisper, OpenCV (detector de rosto YuNet + detector de corpo) e ffmpeg rodam na própria máquina da sessão. O Claude só entra na revisão. O roteiro completo está na skill `.claude/skills/cortes-culto/SKILL.md`.

## Comandos
```bash
pip install -r requirements.txt
```
```bash
python -m cortes baixar <id_drive> nome.mp4
python -m cortes preparar entrada/nome.mp4
python -m cortes finalizar entrada/nome.mp4            # usa saida/nome/revisao.json
python -m cortes finalizar entrada/nome.mp4 --so-cortes
python -m cortes finalizar entrada/nome.mp4 --modo completo  # recria a imagem (lento)
python -m cortes auto entrada/nome.mp4                 # tudo automático, sem revisão
```

## Ajustes (`config.yaml`)
- Formatos dos cortes: `vertical` e/ou `horizontal` (`cortes.formatos`)
- Cantata/musical: `python -m cortes cantata entrada/video.mp4` (ver `.claude/skills/cortes-culto/cantata.md`)
- Legenda: tamanho, cor, altura, liga/desliga
- Vídeo do YouTube (`edicao.modo_youtube`): `rapido` copia a imagem sem recriar e trata só o áudio (padrão, poucos minutos); `completo` corta pausas e aplica os filtros de imagem
- Quanto de pausa é cortado (`pausa_max` nos verticais, `pausa_max_youtube` no vídeo do YouTube)
- Áudio (`edicao.audio`): passa-alta, redução de ruído, EQ de voz, de-esser, compressor e normalização em 2 passadas — tudo liga/desliga
- Imagem (`edicao.video`): redução de ruído, nitidez leve e LUT opcional; `edicao.preset` troca velocidade por qualidade
- Modelo do Whisper: `small` → `medium` dá mais precisão e leva o dobro do tempo
