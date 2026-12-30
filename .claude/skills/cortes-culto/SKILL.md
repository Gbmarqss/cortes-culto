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
| `cortes/NN_*.mp4` | verticais 1080x1920 (e `_horizontal` 1920x1080 se pedir em `formatos`): câmera virtual, legenda por sentido, faixa com nome |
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
- Link do YouTube: `python -m cortes baixar <link> <nome>.mp4` usa o yt-dlp. Testado em 16/12: daqui (nuvem) o YouTube devolve 403 no download; no computador do usuário deve funcionar. Se der 403, peça o arquivo no Brutos.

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

**Enquadramento:** tire 2-3 frames da pregação em tempos diferentes
(`ffmpeg -ss T -i entrada/X -frames:v 1 -vf scale=640:-1 f.png` e leia a imagem). Se houver intérprete de Libras,
projeção/telão, PiP ou outra pessoa fixa no quadro, marque as áreas em fração do quadro [x0,y0,x1,y1]:
- `"ignorar": [[...]]` = intérprete, projeção, telão, plateia — o detector não segue ninguém ali.
Marque justo: se o pregador entrar numa área ignorada, ele some do detector (câmera fica parada).
Se o layout da igreja for fixo, sugira ao usuário gravar essas áreas no `config.yaml` (`cortes.ignorar`).

Escreva `saida/<nome>/revisao.json`:
```json
{
 "pregacao": {"inicio": "h:mm:ss", "fim": "h:mm:ss"},
 "correcoes": {"texto errado": "texto certo"},
 "ignorar": [[0.0, 0.0, 0.30, 0.35]],
 "formatos": ["vertical"],
 "cortes": [{"inicio": "h:mm:ss.s", "fim": "h:mm:ss.s", "titulo": "...", "descricao": "...", "destaques": ["prata e ouro"], "referencia": "Atos 3.6"}],
 "editada": {"titulo": "...", "descricao": "..."}
}
```
- `correcoes`: aceita várias palavras; só corrija o que dá pra deduzir com certeza (nomes, termos bíblicos, referências).
- Cortes: 4-8 por pregação, 30-60s, começam com frase forte/pergunta e fecham uma ideia completa, sem depender do contexto.
- NÃO usar `texto_tela` (usuário não quer título em cima do vídeo; vai na descrição).
- `destaques`: 1 a 3 expressões curtas por corte (a ideia, não palavra solta); saem em serifada amarela. Sem exagero: destaque em tudo = em nada.
- `inicio` numa frase que se entende sozinha; confira o tempo exato em `transcricao.json` pra não começar no meio.
- Opcionais: `"legenda": false` (vídeo já tem legenda gravada), `"formatos": ["vertical", "horizontal"]`.
- Descrição do YouTube (modelo da igreja, montado pelo script): em `editada` ponha `descricao` (só o resumo), `texto_base`,
  `hashtags` (2 do tema) e `capitulos: [{"inicio": "h:mm:ss" do ORIGINAL, "titulo": "..."}]` (4-8 temas da pregação; o script converte
  pro tempo do vídeo editado). Rodapé (pregador, cultos, endereço, site, Pix, WhatsApp) vem de `publicacao:` no config.yaml;
  `site` e `whatsapp` estão vazios (omitidos) até o usuário passar os links completos.

## 4. Finalizar
```bash
python -m cortes finalizar entrada/<nome>.mp4              # YouTube + verticais
python -m cortes finalizar entrada/<nome>.mp4 --so-cortes  # refaz só os verticais (ajuste de corte)
```
Confira: 1 frame de 2 cortes (`ffmpeg -ss 5 -i X -frames:v 1 -vf scale=360:-1 f.png`) — pessoa centralizada, legenda legível.
Se o enquadramento errar: ajuste `ignorar` e rode `--so-cortes`.

## 4a. Critérios de edição (o que faz parecer editado por gente)
- Pausa curta é respiração e ênfase: fica INTEIRA até `pausa_max` (2,8 s). Acima disso encurta pra 1,6 s, nunca zera.
- Enquadramento só muda por motivo: emenda de silêncio ou ideia nova depois de respirar, com no mínimo `plano_min` (8 s).
- Legenda quebra por sentido (nunca "de / Deus"), 2 linhas, sem palavra pulando.
- No horizontal, quem está em `ignorar` ao lado do pregador (intérprete) sai do quadro: ele vai pro terço.
Ajustes em `config.yaml` (`edicao.pausa_*`, `cortes.plano_min/punch_in/aproximacao/zoom_max/faixa`, `legenda`).

## 4b. Card de frase (opcional, Remotion em `motion/`)
`"cards": [{"inicio": "h:mm:ss.s", "fim": "h:mm:ss.s", "titulo": "curto", "referencia": "Livro 1.2"}]` no revisao.json (frase completa, 8-15 s),
depois `finalizar` e `python -m cortes motion entrada/<nome>.mp4` -> `saida/<nome>/motion/`.

## 4c. Edição produzida (opcional, FilmCraft) — resumo do culto, vídeo de aniversário
Só quando o usuário pedir uma peça montada com transições (não é o fluxo padrão). Precisa do `filmcraft-cli`
(github.com/storytold/filmcraft, `cargo build --release -p filmcraft-cli`, ~10 min; caminho em `FILMCRAFT_CLI` ou `filmcraft.cli`).
Escolha 5-12 trechos (de preferência de 15-40s) do vídeo ORIGINAL, em ordem, e escreva no revisao.json:
`"produzido": {"nome": "resumo", "trechos": [{"inicio": "h:mm:ss", "fim": "h:mm:ss"}], "transicao": {"efeito": "cross_dissolve", "quadros": 15}, "kbps": 6000}`
```bash
python -m cortes produzir entrada/<nome>.mp4     # -> saida/<nome>/produzido/<nome>.mp4 + .fcproj (editável na janela do FilmCraft)
```
Limites: horizontal na resolução do original (sem reenquadrar pro vertical), renderiza só na CPU (~0,8x tempo real em 4 núcleos,
1080p), sem título/legenda automáticos (use Remotion pra isso). Precisa do vídeo bruto: baixe de novo se já foi apagado.

## 4d. Cantata / musical como filme (`cinema.py`)
Uma câmera aberta vira planos geral/médio/fechado em 2,39:1; corte no fim da frase musical ou na pausa da fala; dissolve no lento;
preto entre cenas; LUT, brilho difuso, grão; cartela e créditos. O som nunca é cortado dentro da cena.
1. Mapa: `ffmpeg -skip_frame nokey -i entrada/X.mp4 -vf "select='isnan(prev_selected_t)+gte(t-prev_selected_t,24)',scale=230:-1,drawtext=text='%{pts\\:hms}':fontcolor=yellow,tile=11x12" -fps_mode vfr -frames:v 1 mapa.png`
2. Escreva `saida/X/filme.json` (formato no topo de `cortes/cinema.py`): cenas só com o que é da peça (fora blackout, troca de cenário, espera),
   `tipo`, `ritmo`, e `area` = parte da imagem sem QR/letra gravada/intérprete (pode ser por cena). Sem nada gravado na tela: `[0,0,1,1]`.
3. `python -m cortes cantata entrada/X.mp4 --previa` (~20 s por minuto) -> `decupagem.jpg`: veja plano a plano. Câmera seguindo a pessoa errada = ajuste `ignorar`/`area`/`foco`.
4. Sem `--previa` renderiza (~3x o tempo do filme em 4 núcleos).

## 5. Devolver pro Drive
- `create_file` pasta: `contentMimeType: application/vnd.google-apps.folder`, `parentId` = Editados, título = nome do vídeo.
- Cada mp4/srt: `base64Content: "sha256:<hash>:<caminho absoluto>"` (o app preenche; NUNCA cole base64),
  `contentMimeType` certo (`video/mp4`, `application/x-subrip`), `disableConversionToGoogleType: true`. Hash: `sha256sum arquivo`.
- `publicacao.md` como `textContent` (vira Google Doc, fácil de copiar no celular).
- Erro "missing a permission" = conector só leitura -> usuário reconecta em claude.ai/customize/connectors e abre sessão nova.
- Se o upload de arquivo grande falhar, avise e mande via SendUserFile.

## Ajustes gerais (`config.yaml`)
Legenda (tamanho, altura, cor), pausas (`pausa_max` verticais, `pausa_max_youtube`),
fade, qualidade. `python -m cortes auto <video>` = tudo sem revisão.
