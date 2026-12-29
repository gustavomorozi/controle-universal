# O arquivo config.json

Comece pelo [config.exemplo.json](../config.exemplo.json).

## Geral

| Campo | O que é |
|---|---|
| `home_assistant.endereco` | Nome ou IP, sem `http://` |
| `home_assistant.porta` | Normalmente 8123 |
| `home_assistant.https` | `true` se o seu usa https |
| `seletor` | O `input_select` que guarda o aparelho escolhido |
| `este_pc` | A opção em que o controle mexe no próprio computador |
| `fala_pc` | Como falar essa opção (opcional) |
| `controle.ids` | Trecho `VID...PID...` do controle. Pode ter mais de um, por exemplo Bluetooth e dongle |
| `controle.botoes` | Código de mídia para nome do botão |

Os nomes de botão são: `cima`, `baixo`, `esquerda`, `direita`, `ok`, `voltar`, `inicio`, `menu`, `volume_mais`, `volume_menos`, `mudo`. Em `controle.botoes` também vale `microfone`. As setas e o OK chegam como teclas comuns e não precisam de código.

## Cada aparelho

| Campo | O que é |
|---|---|
| `opcao` | Igual à opção do `input_select` |
| `fala` | Como falar o nome (opcional) |
| `modelo` | A ação do Home Assistant, com `{botao}` no lugar do que muda |
| `botoes` | Para cada botão, o que entra no `{botao}`. Botão que não está na lista não faz nada |
| `energia` | O comando do OK segurado (opcional) |
| `segurar` | Segundos entre as repetições de um botão; `false` para não repetir |
| `letras` | `true` para mandar o teclado do controle (Android TV) |
| `mouse` | `true` para mandar o mouse do controle (Android TV) |
| `acordar` | IP do emissor infravermelho, para ele responder mais rápido (opcional; veja [por quê](como-foi-feito.md#8-tirando-o-atraso-do-infravermelho)) |
| `clima` | Entidade `climate`, para falar o modo e a temperatura quando mudarem |

A ordem dos aparelhos no arquivo é a ordem da troca pela casinha.

Um botão também pode ter uma ação completa, sem usar o `modelo`:

```json
"menu": { "acao": "light.toggle", "alvo": "light.sala" }
```

> Pense bem antes de colocar portão, fechadura ou alarme em um botão: basta alguém sentar no controle.

## Infravermelho com Broadlink

Ensine cada botão uma vez, com o controle original na mão. No Home Assistant, em Ferramentas de desenvolvedor, Ações:

```yaml
action: remote.learn_command
target:
  entity_id: remote.broadlink
data:
  device: tv
  command:
    - volume_mais
    - volume_menos
    - mudo
```

A luz do Broadlink acende e espera: aperte o botão pedido, bem perto dele. O `device` e os nomes ficam iguais no `config.json`.

## Android TV

Adicione a integração **Android TV Remote** no Home Assistant. Ela cria o `remote.…` usado em `alvo`. Os comandos são os nomes das teclas do Android sem o `KEYCODE_`: `DPAD_UP`, `BACK`, `HOME`, `VOLUME_UP`.

### Mouse

1. Na TV, ligue as Opções do desenvolvedor e a Depuração pela rede. Deixe ligada só em uma rede sua: ela dá controle da TV.
2. No PC, baixe o [Platform Tools](https://developer.android.com/tools/releases/platform-tools) do Android.
3. No `config.json`:

```json
"mouse_tv": { "adb": "C:/platform-tools/adb.exe", "endereco": "IP-DA-TV:5555" }
```

4. Na primeira vez, aceite o aviso que aparece na tela da TV.

Precisa que a TV tenha o comando `hid`. Confira com `adb shell hid`: se responder que não existe, o mouse não vai funcionar nela.

## Botão do microfone

```json
"botao_microfone": { "url": "http://127.0.0.1:8000/chamar" }
```

Ao apertar, o programa faz um `POST` vazio nesse endereço. Pode ser um webhook do Home Assistant ou um assistente no próprio PC. O som do microfone do controle não é usado.
