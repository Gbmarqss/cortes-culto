# Cortes do Culto

Você joga o vídeo da pregação numa pasta do Google Drive. O GitHub Actions confere o Drive a cada 3h e, quando acha vídeo novo:

1. **Transcreve** com Whisper rodando local (sem API, sem pagar token)
2. **Edita a pregação inteira**: tira os silêncios e normaliza o volume (-14 LUFS)
3. **Escolhe os melhores trechos** por regras: palavras-chave, ênfase na voz, frase de gancho, ritmo
4. **Renderiza os cortes 9:16** com legenda animada palavra por palavra
5. **Devolve tudo no Drive** e move o original pra `Processados`

```
Cultos/Entrada/        ← você joga o vídeo aqui
Cultos/Saida/<nome>/
   pregacao_editada.mp4 + .srt
   transcricao.txt
   cortes/01_….mp4, 02_….mp4 …
   cortes/cortes.csv   ← horário, nota e legenda pronta pro post
Cultos/Processados/    ← original vai pra cá
```

## Configuração (só uma vez)

### 1. Conectar o rclone ao seu Google Drive (no seu PC)
Instale o rclone (https://rclone.org/downloads/) e rode:
```bash
rclone config
```
`n` (novo) → nome **gdrive** → tipo **drive** → client_id/secret em branco → scope **1** (acesso total) → resto Enter → faz login no navegador.

Depois mostre o conteúdo gerado:
```bash
rclone config show gdrive
```
Copie tudo, incluindo a linha `[gdrive]`.

### 2. Criar as pastas no Drive
`Cultos/Entrada`, `Cultos/Saida`, `Cultos/Processados` (os nomes ficam no `config.yaml`).

### 3. Subir este projeto pro GitHub
Crie um repositório e envie estes arquivos. Em **Settings → Secrets and variables → Actions → New repository secret**:
- Nome: `RCLONE_CONF`
- Valor: o texto copiado no passo 1

Pronto. Pra testar na hora: aba **Actions → Cortes do culto → Run workflow**.

## Custos
- **Repositório público:** minutos do GitHub Actions ilimitados e grátis (o secret continua privado).
- **Repositório privado:** 2.000 min/mês grátis. Um culto de 1h leva uns 40–80 min (transcrição + render) e cada checagem sem vídeo leva ~1 min. Dá pra uns 4 cultos por mês com folga.
- Zero token de IA no processamento.

## Ajustes (config.yaml)
| O que | Onde |
|---|---|
| Quantos cortes e duração | `cortes.quantidade`, `duracao_min`, `duracao_max` |
| Vídeo inteiro com fundo desfocado ou tela cheia | `cortes.formato: blur` ou `crop` (+ `crop_x`) |
| Nome do pastor/igreja no topo | `cortes.marca` |
| O que conta como "bom momento" | `cortes.palavras_chave`, `ganchos`, `pesos` |
| Agressividade do corte de silêncio | `edicao.pausa_max` |
| Qualidade da transcrição | `transcricao.modelo` (`small` → `medium` = melhor e ~2x mais lento) |
| Visual da legenda | bloco `legenda` |

## Rodar no seu PC (opcional)
Precisa de Python 3.10+ e ffmpeg.
```bash
pip install -r requirements.txt
```
```bash
python -m cortes minha_pregacao.mp4
```
Não gostou de algum corte? Escolha os horários na mão (a transcrição é reaproveitada):
```bash
python -m cortes minha_pregacao.mp4 --manual "12:30-13:20,45:10-46:00"
```
