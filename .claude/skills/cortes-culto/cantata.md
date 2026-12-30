# Padrão CANTATA (musical, peça, coral) — um filme contínuo

O que o usuário pediu, e vale sempre:
- **Imagem inteira.** Nada de recorte, zoom ou reenquadramento. As câmeras (central, móvel, direita com zoom) já vêm cortadas ao vivo.
- **Suave.** Ninguém pode notar que houve corte seco: cenas se fundem (imagem e som) e os cortes da mesa são amaciados.
- **Não perder detalhe.** Tire só tempo morto: blackout longo, troca de cenário, espera, microfonia. Pausa dramática, reação e fim de música FICAM. Na dúvida, fica.
- **Som corrigido:** nada estourado, volume parelho entre fala e música. SEM efeitos sonoros (o usuário dispensou).

## Passos
1. Baixe (seção 2 do SKILL.md, só o `baixar`; `preparar` só se precisar do texto das falas pra se localizar).
2. Mapa visual (um quadro a cada ~24 s) e leia a imagem:
```bash
ffmpeg -y -v error -skip_frame nokey -i entrada/X.mp4 -vf "select='isnan(prev_selected_t)+gte(t-prev_selected_t,24)',scale=230:-1,drawtext=text='%{pts\:hms}':fontsize=17:fontcolor=yellow:x=3:y=3,tile=11x12" -fps_mode vfr -frames:v 1 mapa.png
```
3. Escreva `saida/X/filme.json` (formato no topo de `cortes/cinema.py`). `inicio`/`fim` das cenas em respiro (silêncio, luz mudando),
   nunca no meio de fala, nota ou movimento. `entrada`: `dissolve` (padrão) ou `preto` quando muda tempo/lugar da história. `titulo` da cena só nas músicas.
4. `python -m cortes cantata entrada/X.mp4 --previa` -> `decupagem.jpg` (5 quadros por cena: confira que começo e fim não são tela preta
   nem gente arrumando palco).
5. Rode sem `--previa` (~3x a duração em 4 núcleos).
6. Confira 6 quadros em volta de cada fusão e mostre ao usuário um trecho de 1-2 min ANTES de renderizar a peça inteira.

## Som (`cortes/som.py`, automático)
O log diz quantos segundos estavam estourados (com os tempos no FILME, sem contar a cartela) e a diferença entre alto e baixo, antes -> depois.
- Peça ao usuário pra ouvir os trechos apontados: estouro leve some; distorção forte na captação melhora, mas não some.
- Volume ainda desigual: `"som": {"forca": 0.7}`. Música perdeu a emoção/crescendo: `0.3`.
- Não use o tratamento de voz da pregação (redução de ruído, compressor): estraga a música.
- As MÚSICAS podem ter dono: avise que o YouTube pode reivindicar.

## Ajustes no filme.json
`fusao` 1.6 s (lento: 2-2.5) · `amaciar` 0.3 s (0 = mantém corte da mesa) · `cor.intensidade` 0.45 (a live já sai do OBS com LUT; 0 = não mexe) ·
`cor.grao`, `cor.brilho_difuso` · `abertura`/`encerramento` · `volume` -16 LUFS.
`"recorte": true` cria planos falsos a partir de uma câmera só: NÃO usar, a menos que o usuário peça.
