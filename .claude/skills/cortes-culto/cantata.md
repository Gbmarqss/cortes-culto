# Padrão CANTATA (musical, peça, coral) — um filme contínuo

O que o usuário pediu, e vale sempre:
- **Imagem inteira.** Nada de recorte, zoom ou reenquadramento. As câmeras (central, móvel, direita com zoom) já vêm cortadas ao vivo.
- **Suave.** Ninguém pode notar que houve corte seco: cenas se fundem (imagem e som) e os cortes da mesa são amaciados.
- **Não perder detalhe.** Tire só tempo morto: blackout longo, troca de cenário, espera, microfonia. Pausa dramática, reação e fim de música FICAM. Na dúvida, fica.
- **Efeito sonoro** só em momento de impacto, sem copyright.

## Passos
1. Baixe (seção 2 do SKILL.md, só o `baixar`; `preparar` só se precisar do texto das falas pra se localizar).
2. Mapa visual (um quadro a cada ~24 s) e leia a imagem:
```bash
ffmpeg -y -v error -skip_frame nokey -i entrada/X.mp4 -vf "select='isnan(prev_selected_t)+gte(t-prev_selected_t,24)',scale=230:-1,drawtext=text='%{pts\:hms}':fontsize=17:fontcolor=yellow:x=3:y=3,tile=11x12" -fps_mode vfr -frames:v 1 mapa.png
```
3. Escreva `saida/X/filme.json` (formato no topo de `cortes/cinema.py`). `inicio`/`fim` das cenas em respiro (silêncio, luz mudando),
   nunca no meio de fala, nota ou movimento. `entrada`: `dissolve` (padrão) ou `preto` quando muda tempo/lugar da história. `titulo` da cena só nas músicas.
4. `python -m cortes cantata entrada/X.mp4 --previa` -> `decupagem.jpg` (5 quadros por cena: confira que começo e fim não são tela preta
   nem gente arrumando palco) e `momentos.txt` (saltos de som e de luz, candidatos a efeito).
5. Preencha `efeitos` (tempo do vídeo ORIGINAL, no instante exato do acontecimento) e rode sem `--previa` (~3x a duração em 4 núcleos).
6. Confira 6 quadros em volta de cada fusão e mostre ao usuário um trecho de 1-2 min ANTES de renderizar a peça inteira.

## Efeitos sonoros (gerados por código em `cortes/efeitos.py`)
| `som` | uso |
|---|---|
| `subida` + `impacto` (mesmo `tempo`) | revelação, luz que acende, entrada do coro, virada da história |
| `reverso` | puxa pra dentro de uma cena ou acorde |
| `sopro` | passagem de cena, movimento grande de dança |
| `brilho` | anjo, estrela, milagre, momento terno |
| `sino` (`nota` em Hz) | Natal, abertura, cartela (`"filme": 2.0` = tempo do filme em vez de `tempo`) |
| `coracao`, `tensao` (`duracao`) | medo, dúvida, espera antes da virada |
| `vento` (`duracao`) | noite, deserto, solidão, só em cena SEM música |
Regras: 1 efeito marcante a cada 2-4 min no máximo; nunca por cima de fala; com música tocando, só os sem nota (`impacto`, `subida`, `sopro`, `reverso`)
e em cima do tempo forte. `volume` em dB (+/-). Se dá pra notar o efeito antes da emoção, está alto.
Copyright: os efeitos são nossos, mas as MÚSICAS da cantata podem ter dono; avise o usuário que o YouTube pode reivindicar.

## Ajustes no filme.json
`fusao` 1.6 s (lento: 2-2.5) · `amaciar` 0.3 s (0 = mantém corte da mesa) · `cor.intensidade` 0.45 (a live já sai do OBS com LUT; 0 = não mexe) ·
`cor.grao`, `cor.brilho_difuso` · `abertura`/`encerramento` · `volume` -16 LUFS.
`"recorte": true` cria planos falsos a partir de uma câmera só: NÃO usar, a menos que o usuário peça.
