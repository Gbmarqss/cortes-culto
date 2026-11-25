---
name: cortes-culto
description: Processa vídeos do culto (pregação, avisos) em pregação editada + cortes verticais com legenda, títulos e descrições. Use quando o usuário pedir pra verificar o Drive por vídeo novo, processar/cortar um vídeo, revisar transcrição ou gerar títulos/descrições dos cortes.
---

# Cortes do culto — roteiro (siga isto, NÃO explore o código)

Projeto: `/home/user/cortes-culto`. Script faz o trabalho pesado (Whisper local + ffmpeg, custo zero).
Claude só faz o que script não faz bem: revisar texto, achar onde a pregação começa e termina, escolher cortes, escrever títulos.

## 0. Máquina nova (toda sessão começa limpa)
```bash
cd /home/user/cortes-culto && pip install -q -r requirements.txt && which ffmpeg
```
O modelo do Whisper (~500 MB) baixa sozinho na 1ª transcrição.

## 1. Achar vídeo novo (conector Google Drive)
- `search_files` com `parentId = '<pasta de entrada>'` e `mimeType contains 'video/'`, `excludeContentSnippets: true`.
- Pasta raiz `Videos` = `18fJo6_gZz2xpLtRlLysY9IySCdETXwOM` (dono: o usuário)
  - Entrada **Brutos** = `1mALBwCOYTq85ye6BJLP8gtOATfCyNoVP`
  - Saída **Editados** = `1naml3f1lQe8WzVte1hzd0BnuKC2XChKH`
- Já processado = existe em Editados uma subpasta com o nome do vídeo. Não reprocessar.
- NUNCA use `download_file_content` em vídeo (vem em base64 pra conversa = token caríssimo).

## 2. Baixar + preparar (bash, rodar em background se o vídeo for longo)
```bash
cd /home/user/cortes-culto
python -m cortes baixar <fileId> <nome>.mp4     # precisa estar como "qualquer pessoa com o link"
python -m cortes preparar entrada/<nome>.mp4     # ~1 min de processamento por 1 min de vídeo (4 CPU)
```

## 3. Revisar (a parte do Claude)
Leia SÓ `saida/<nome>/revisao_base.txt` (linhas de ~20s, ⚠ = trecho duvidoso/louvor, (?) = palavra duvidosa).
Pra tempos exatos de frases: `python3 -c` listando `transcricao.json` só nos fins de frase. Nunca imprima o json inteiro.
Tire 1 frame (`ffmpeg -ss X -frames:v 1 -vf scale=360:-1`) pra ver se o vídeo já tem legenda gravada.

Escreva `saida/<nome>/revisao.json`:
```json
{
 "pregacao": {"inicio": "mm:ss", "fim": "mm:ss"},   // tira louvor, avisos, oração final
 "correcoes": {"texto errado": "texto certo"},     // vale expressão de várias palavras; não invente o que não dá pra deduzir
 "legenda": true,                                  // false se o vídeo já tem legenda na imagem
 "cortes": [{"inicio": "mm:ss.s", "fim": "mm:ss.s", "texto_tela": "CURTO, MAIÚSCULO, SEM EMOJI",
             "titulo": "...", "descricao": "..."}],  // 20-60s, começa e termina em frase completa
 "editada": {"titulo": "...", "descricao": "..."}   // vídeo completo (YouTube)
}
```
Cortes bons: frase de impacto/pergunta logo no início, ideia completa, sem depender de contexto anterior.

## 4. Finalizar
```bash
python -m cortes finalizar entrada/<nome>.mp4
```
Saída em `saida/<nome>/`: `pregacao_editada.mp4`, `cortes/*.mp4`, `publicacao.md` (títulos/descrições), `transcricao_revisada.srt`.
Confira 1 frame de 1 corte. Entregue ao usuário `publicacao.md` + um corte (SendUserFile).

## 5. Devolver pro Drive
- `create_file` com `contentMimeType: application/vnd.google-apps.folder`, `parentId` = Editados, título = nome do vídeo.
- Dentro dela: cada mp4 com `base64Content: "sha256:<hash>:<caminho absoluto>"` (o app preenche; NUNCA cole base64),
  `contentMimeType: video/mp4`, `disableConversionToGoogleType: true`. Hash: `sha256sum arquivo`.
- `publicacao.md` como `textContent` (vira Google Doc, fica fácil de copiar no celular).
- Se der "missing a permission": o conector do Drive está só leitura -> usuário reconecta em claude.ai/customize/connectors permitindo escrita e abre sessão nova.

## Ajustes gerais
`config.yaml` (formato blur/crop, tamanho/cor da legenda, marca, pesos da escolha automática). `python -m cortes auto <video>` = tudo sem revisão.
