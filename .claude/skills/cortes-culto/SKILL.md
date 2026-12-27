---
name: cortes-culto
description: Edita a live/vídeo do culto - gera a pregação editada pro YouTube (horizontal) e cortes verticais (Reels/Shorts/TikTok) com enquadramento automático no pregador, legenda discreta, títulos e descrições. Use quando o usuário pedir pra verificar o Drive por vídeo novo, processar/editar/cortar um vídeo ou live, revisar transcrição ou gerar títulos/descrições.
---

# Cortes do culto — roteiro (siga isto, NÃO explore o código)

Projeto: `/home/user/cortes-culto`. Script faz o pesado (Whisper local + OpenCV + ffmpeg, custo zero).
Claude só faz o que script não faz bem: revisar texto, achar início/fim da pregação, escolher cortes, escrever títulos/descrições.

## Entregas por vídeo
| Arquivo | Pra quê |
|---|---|
| `pregacao_youtube.mp4` | só a pregação, horizontal, pausas longas (>2s) cortadas, fade, volume -14 LUFS. SEM legenda gravada |
| `pregacao_youtube.srt` | legenda revisada pra subir no YouTube como arquivo |
| `cortes/NN_*.mp4` | verticais 1080x1920 tela cheia seguindo o pregador, legenda discreta, sem título na tela |
| `publicacao.md` | títulos e descrições (YouTube + cada corte) |

## Modo do vídeo do YouTube (`edicao.modo_youtube` ou `--modo`)
- `rapido` (padrão): copia a imagem, trata só o áudio. Poucos minutos. Não corta pausas, sem fade/filtros de imagem/LUT;
  começa até ~5 s antes da fala, mudo (só dá pra iniciar num keyframe).
- `completo`: recria tudo (~45 min por hora de pregação no notebook). Use se precisar de LUT, filtros ou pausas cortadas.
Os verticais sempre são recriados.

## Qualidade (config.yaml → `edicao`)
Já vem ligado: tratamento de voz (`edicao.audio`: passa-alta 80 Hz, redução de ruído, EQ, de-esser, compressor,
loudnorm em 2 passadas), melhoria de imagem (`edicao.video`: redução de ruído + nitidez leve) e x264 `preset: slow`
(~3,5x mais lento que veryfast). Vídeo baixado do YouTube: `video.reducao_ruido` 2-3. `video.lut` SÓ pra vídeo
gravado antes da LUT entrar no OBS (senão aplica 2x). Pressa: `preset: medium`.
A maior melhora é a fonte: prefira a gravação do OBS/ATEM (H:/Gravacoes) ao download do YouTube.

## 0. Máquina nova (toda sessão começa limpa)
```bash
cd /home/user/cortes-culto && pip install -q -r requirements.txt && which ffmpeg
git config user.name "Gabriel" && git config user.email "122058898+Gbmarqss@users.noreply.github.com"
```
Modelo do Whisper (~500 MB) baixa sozinho na 1ª transcrição. Detector de rosto já está em `modelos/`.

## 1. Achar vídeo novo (conector Google Drive)
- Pasta raiz `Videos` = `18fJo6_gZz2xpLtRlLysY9IySCdETXwOM` (dono: o usuário)
  - Entrada **Brutos** = `1mALBwCOYTq85ye6BJLP8gtOATfCyNoVP`
  - Saída **Editados** = `1naml3f1lQe8WzVte1hzd0BnuKC2XChKH`
- `search_files`: `parentId = '<Brutos>' and mimeType contains 'video/'`, `excludeContentSnippets: true`.
- Já processado = existe em Editados uma subpasta com o nome do vídeo. Não reprocessar.
- NUNCA `download_file_content` em vídeo (vem em base64 pra conversa = token caríssimo).
- Link do YouTube: o YouTube bloqueia download daqui (403). Peça o arquivo no Brutos.

## 2. Baixar + preparar (rode em BACKGROUND: live de 2-3h leva ~40-90 min)
```bash
python -m cortes baixar <fileId> <nome>.mp4     # arquivo precisa estar "qualquer pessoa com o link"
python -m cortes preparar entrada/<nome>.mp4
```

## 3. Revisar (a parte do Claude)
Leia SÓ `saida/<nome>/revisao_base.txt`: linhas de ~20s; `♪ até ...` = louvor agrupado; ⚠ = duvidoso; (?) = palavra duvidosa.
Tempos exatos de frase: `python3 -c` filtrando `transcricao.json` numa faixa de tempo. Nunca imprima o json inteiro.

Numa live completa, a `pregacao` normalmente começa depois do louvor/avisos/oferta (procure leitura bíblica,
"abram a Bíblia", saudação do pregador) e termina antes do apelo/oração final/louvor de encerramento.

**Enquadramento (Libras / projeção):** tire 2-3 frames da pregação em tempos diferentes
(`ffmpeg -ss T -i entrada/X -frames:v 1 -vf scale=640:-1 f.png` e leia a imagem). Se houver intérprete de Libras,
projeção/telão, PiP ou outra pessoa fixa no quadro, marque as áreas em fração do quadro [x0,y0,x1,y1]:
- `"ignorar": [[...]]` = projeção, telão, plateia — o detector não segue ninguém ali.
- `"libras": [...]` = área do intérprete — já é ignorada E vira quadrinho no canto do vertical (acessibilidade).
Marque justo: se o pregador entrar numa área ignorada, ele some do detector (câmera fica parada).
Se o layout da igreja for fixo, sugira ao usuário gravar essas áreas no `config.yaml` (`cortes.ignorar`/`cortes.libras`).

Escreva `saida/<nome>/revisao.json`:
```json
{
 "pregacao": {"inicio": "h:mm:ss", "fim": "h:mm:ss"},
 "correcoes": {"texto errado": "texto certo"},
 "ignorar": [[0.0, 0.0, 0.30, 0.35]],
 "libras": [0.72, 0.40, 1.0, 1.0],
 "cortes": [{"inicio": "h:mm:ss.s", "fim": "h:mm:ss.s", "titulo": "...", "descricao": "..."}],
 "editada": {"titulo": "...", "descricao": "..."}
}
```
- `correcoes`: aceita várias palavras; só corrija o que dá pra deduzir com certeza (nomes, termos bíblicos, referências).
- Cortes: 4-8 por pregação, 30-60s, começam com frase forte/pergunta e fecham uma ideia completa, sem depender do contexto.
- NÃO usar `texto_tela` (usuário não quer título em cima do vídeo; vai na descrição).
- Opcionais: `"legenda": false` (vídeo já tem legenda gravada), `"formato": "blur"` (se o pregador não aparece/tela é slide).
- Descrição do YouTube: resumo da mensagem + referência bíblica + capítulos (`00:00 Título`) com tempos do vídeo editado
  (converta com `saida/<nome>/pregacao_youtube.srt` depois de finalizar, ou omita capítulos).

## 4. Finalizar
```bash
python -m cortes finalizar entrada/<nome>.mp4              # YouTube + verticais
python -m cortes finalizar entrada/<nome>.mp4 --so-cortes  # refaz só os verticais (ajuste de corte)
```
Confira: 1 frame de 2 cortes (`ffmpeg -ss 5 -i X -frames:v 1 -vf scale=360:-1 f.png`) — pessoa centralizada, legenda legível.
Se o enquadramento errar: ajuste `ignorar`/`libras` e rode `--so-cortes`; último recurso `"formato": "blur"`.

## 5. Devolver pro Drive
- `create_file` pasta: `contentMimeType: application/vnd.google-apps.folder`, `parentId` = Editados, título = nome do vídeo.
- Cada mp4/srt: `base64Content: "sha256:<hash>:<caminho absoluto>"` (o app preenche; NUNCA cole base64),
  `contentMimeType` certo (`video/mp4`, `application/x-subrip`), `disableConversionToGoogleType: true`. Hash: `sha256sum arquivo`.
- `publicacao.md` como `textContent` (vira Google Doc, fácil de copiar no celular).
- Erro "missing a permission" = conector só leitura -> usuário reconecta em claude.ai/customize/connectors e abre sessão nova.
- Se o upload de arquivo grande falhar, avise e mande via SendUserFile.

## Ajustes gerais (`config.yaml`)
Legenda (tamanho 58, contorno, altura, cor), formato padrão `pessoa`, pausas (`pausa_max` verticais, `pausa_max_youtube`),
fade, qualidade. `python -m cortes auto <video>` = tudo sem revisão.
