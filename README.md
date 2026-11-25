# Cortes do Culto

Roda na sessão do Claude Code na nuvem. O script faz o trabalho pesado sem custo de IA, e o Claude revisa no meio.

```
Drive (vídeo bruto)
  └─ Claude acha o vídeo novo (conector do Drive) e baixa pelo link
      └─ preparar   [script]  Whisper local transcreve → revisao_base.txt (texto compacto)
          └─ revisão [Claude]  corrige erros da legenda, acha onde a pregação começa/termina,
                               escolhe os cortes, escreve títulos e descrições → revisao.json
              └─ finalizar [script]  ffmpeg: pregação editada (sem silêncio, volume normalizado)
                                     + cortes 9:16 com legenda animada + publicacao.md
```

Pra usar, peça ao Claude: **"processa o vídeo novo do culto"**. O roteiro está na skill `cortes-culto`.

## Comandos
```bash
python -m cortes baixar <id_drive> nome.mp4
python -m cortes preparar entrada/nome.mp4
python -m cortes finalizar entrada/nome.mp4      # usa saida/nome/revisao.json se existir
python -m cortes auto entrada/nome.mp4           # tudo automático, sem revisão
```

## Saída (`saida/<nome>/`)
- `pregacao_editada.mp4` + `.srt`
- `cortes/01_….mp4 …` + `cortes.csv`
- `publicacao.md`: títulos e descrições prontos
- `transcricao.txt`, `transcricao_revisada.srt`

## Ajustes (`config.yaml`)
Formato `blur`/`crop`, legenda (fonte, cor, liga/desliga), marca no topo, palavras-chave e pesos da escolha automática, modelo do Whisper (`small` → `medium` dá mais precisão e leva o dobro do tempo).

Requisitos: Python 3.10+, ffmpeg, `pip install -r requirements.txt`. O vídeo no Drive precisa estar compartilhado como "qualquer pessoa com o link".
