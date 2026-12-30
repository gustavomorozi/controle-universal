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
| `ordem` | Ordem da troca pela casinha, com todas as opções (opcional; sem ela, `este_pc` vem primeiro) |
| `controle.botoes` | Código de mídia para nome do botão |
| `controle.casinha_no_pc` | `true` para a casinha e a pesquisa abrirem o navegador quando `este_pc` está escolhido. Sem ele, ficam bloqueadas, também no teclado do computador (opcional) |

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
| `letras` | `true` para mandar o teclado do controle. O aparelho precisa ter `mouse` ou `teclas_adb` funcionando: as letras vão pela mesma ligação |
| `mouse` | `true` para mandar o mouse do controle (Android TV) |
| `acordar` | IP do emissor infravermelho, para ele responder mais rápido (opcional; veja [por quê](como-foi-feito.md#8-tirando-o-atraso-do-infravermelho)) |
| `voz` | `true` se o botão do microfone fala com a busca desta Android TV (veja [Voz](#voz-pelo-microfone-do-controle)) |
| `teclas_adb` | Manda os botões direto pela rede (veja [Aparelho com Android](#botões-direto-pela-rede)) |
| `clima` | Entidade `climate`, para falar o modo e a temperatura quando mudarem |

Sem o campo `ordem`, a ordem dos aparelhos no arquivo é a da troca pela casinha.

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

## Botões direto pela rede

Para um projetor ou TV box com Android e depuração pela rede, no lugar do infravermelho. Prepare como no [mouse](#mouse) e acrescente no aparelho:

```json
"teclas_adb": { "adb": "C:/platform-tools/adb.exe", "endereco": "IP-DO-APARELHO:5555" }
```

Mantenha também `botoes` e `energia`: eles são usados quando o aparelho está fora da rede, nos 2 segundos seguintes à escolha e para ligar e desligar. Só os botões que estão em `botoes` funcionam. Com `"letras": true`, o teclado do controle também digita nele.

### Pausar o filme no primeiro OK

No Stremio, o primeiro OK só mostra o menu, e o segundo pausa. Para pausar já no primeiro, diga o pacote do aplicativo:

```json
"teclas_adb": { "adb": "C:/platform-tools/adb.exe", "endereco": "IP-DO-APARELHO:5555", "ok_pausa": "com.stremio.one" }
```

- Vale com o filme na tela e nenhum outro botão nos últimos 10 segundos; o volume não conta. Fora disso, o OK é o de sempre.
- Se aparecer um botão sozinho na tela, como "próximo episódio", aperte uma seta antes do OK. Senão ele pausa.
- Só funciona em aparelhos com chip Amlogic que deixam a depuração ler `/sys/class/vdec/vdec_status`. Confira com um filme aberto: `adb shell cat /sys/class/vdec/vdec_status` precisa mostrar `frame width`. Nos outros, o OK continua normal.

## Botão do microfone

```json
"botao_microfone": { "url": "http://127.0.0.1:8000/chamar" }
```

Ao apertar, o programa faz um `POST` vazio nesse endereço. Pode ser um webhook do Home Assistant ou um assistente no próprio PC, que ouve pelo microfone dele.

## Voz pelo microfone do controle

O microfone só abre quando você aperta o botão, e a fala não é gravada em disco.

**1. Instale os requisitos** em um ambiente separado, na pasta do projeto:

```powershell
python -m venv .venv-voz
```

```powershell
.venv-voz/Scripts/python.exe -m pip install -r requisitos-voz.txt
```

**2. Se o controle estiver no Bluetooth**, crie o programa que lê o microfone. Com o adaptador USB, pule:

```powershell
powershell -ExecutionPolicy Bypass -File ferramentas/compilar_microfone.ps1
```

**3. No `config.json`**, diga onde está a TV e como se chama o microfone do adaptador no Windows:

```json
"voz": { "android_tv": "IP-DA-TV", "microfone_usb": "Mic Device" }
```

Coloque também `"voz": true` no aparelho da Android TV.

**4. Pareie uma vez.** A TV mostra um código; digite-o:

```powershell
.venv-voz/Scripts/python.exe -m controle.voz parear
```

Os arquivos `tv_cert.pem` e `tv_chave.pem` dão acesso à TV: não publique.

Se o controle não mandar som em 1,2 segundo, a TV ouve pelo microfone padrão do PC.

### Com um assistente no PC

Nos outros aparelhos, a voz pode ir para um assistente:

```json
"voz": { "microfone_usb": "Mic Device" },
"botao_microfone": { "url": "http://127.0.0.1:8000/v1/ultron/chamar", "som": true }
```

Esse endereço é o da [BruninhaAI](https://github.com/gustavomorozi/BruninhaAI). Qualquer assistente serve, se responder a isto a partir do endereço em `url`:

| Pedido | O que significa | Resposta |
|---|---|---|
| `POST url` | Botão apertado; ouça pelo seu microfone | `{"ok": true}` |
| `POST url?microfone=true` | Botão apertado; a fala vai chegar | `{"ok": true}` |
| `POST url/som?rate=16000` | A fala em PCM de 16 bits, mono. Vazio: ninguém falou | `{"ok": true, "resposta": 7}` |
| `GET url/continua?visto=7` | Espera até 20 segundos pela resposta à fala | `{"resposta": 8, "segundos": 20}` |

`segundos` maior que zero quer dizer que ele perguntou algo: a continuação também é ouvida pelo controle, sem novo aperto. Sem `resposta`, a conversa acaba na primeira fala.

## Cartão para a tela do Home Assistant

O [controle-universal-cartao.js](../home-assistant/controle-universal-cartao.js) mostra os botões do aparelho escolhido e se cada comando saiu. Se a ligação cair, ele tenta de novo sozinho. Copie para `config/www/`, adicione `/local/controle-universal-cartao.js` em Recursos do painel (tipo módulo JavaScript) e crie um cartão manual:

```yaml
type: custom:controle-universal-cartao
seletor: input_select.controle_universal
aparelhos:
  - opcao: Android TV
    nome: Android TV
    checar: { tipo: rede, entidade: remote.android_tv }
    botoes:
      - { n: Voltar, i: mdi:arrow-left, acao: remote.send_command, alvo: remote.android_tv, data: { command: BACK } }
      - { n: Início, i: mdi:home, acao: remote.send_command, alvo: remote.android_tv, data: { command: HOME } }
  - opcao: TV
    nome: TV
    checar: { tipo: ir, entidade: remote.broadlink }
    botoes:
      - { n: Volume +, i: mdi:volume-plus, repetir: true, acao: remote.send_command, alvo: remote.broadlink, data: { device: tv, command: volume_mais } }
```

Todo aparelho do seletor que você quiser comandar pela tela precisa estar na lista.
