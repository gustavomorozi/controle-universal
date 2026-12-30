# Controle universal com um controle Bluetooth barato

Um controle Bluetooth comum, de TV box, comandando **tudo**: o computador, a Android TV, a TV antiga e o ar-condicionado.

```
controle ──Bluetooth ou adaptador USB──> PC com Windows ──rede──> Home Assistant ──rede──────────> Android TV
                                              │                          └──Broadlink (infravermelho)──> TV, ar
                                              └──rede, direto (opcional)──> projetor ou TV box com Android
```

O controle continua pareado só com o PC. Um programa pequeno em Python (sem nada para instalar além do Python, a não ser que você queira a voz) percebe qual botão foi apertado e pede ao Home Assistant para mandar o comando ao aparelho escolhido.

**Quer entender como funciona, ou montar o seu com outro controle?** Leia o [passo a passo](docs/como-foi-feito.md).

## Como se usa

| No controle | O que acontece |
|---|---|
| Casinha 2 vezes seguidas | Passa ao próximo aparelho, e o PC fala o nome dele. Cada toque a mais avança outro |
| Casinha 1 vez | Início (ou a função que você escolher) |
| Setas, voltar e volume | Vão para o aparelho escolhido. Setas e volume repetem ao segurar |
| OK rápido | OK |
| OK segurado por 1 segundo | Liga ou desliga o aparelho |
| Mouse e teclado do controle | O mouse funciona na Android TV; o teclado, em aparelhos com Android e depuração pela rede. O Enter depois das letras pesquisa |
| Microfone | Fala com a busca do Google na Android TV, ou com um assistente no PC, pelo microfone do próprio controle (opcional) |

Com o computador escolhido, ou com o Home Assistant fora do ar, o controle mexe no próprio computador, como sempre.

## O que você precisa

- PC com Windows 10 ou 11, Bluetooth (ou o adaptador USB do controle) e [Python](https://www.python.org/downloads/) 3.10 ou mais novo.
- [Home Assistant](https://www.home-assistant.io/).
- Um controle Bluetooth. Este foi feito com o **Lelong LE-7678**, pelo Bluetooth e pelo adaptador USB dele; outros precisam de um ajuste simples (passo 3).
- Para aparelhos de infravermelho: um emissor que o Home Assistant conheça, como o **Broadlink RM4**.

## Instalar

**1. No Home Assistant**, copie [controle_universal.yaml](home-assistant/controle_universal.yaml) para a pasta `packages`, deixe só os seus aparelhos e reinicie. Coloque o `input_select.controle_universal` numa tela, para também trocar pelo celular. Há também um [cartão pronto](docs/configurar.md#cartão-para-a-tela-do-home-assistant), com os botões de cada aparelho.

**2. No PC**, baixe este projeto, pareie o controle pelo Bluetooth do Windows e crie a sua configuração:

```powershell
copy config.exemplo.json config.json
```

**3. Descubra os botões do seu controle** (com o LE-7678, pule):

```powershell
python ferramentas/descobrir.py
```

Aperte um botão de cada vez. O trecho `VID...PID...` vai em `ids`, e os códigos de `midia` vão em `botoes`.

**4. Edite o `config.json`** com o endereço do seu Home Assistant e os seus aparelhos. Está tudo explicado em [docs/configurar.md](docs/configurar.md).

**5. Crie o acesso.** No Home Assistant, abra o seu perfil, vá em Segurança e crie um token de acesso de longa duração. Cole em um arquivo `token.txt`, nesta pasta.

> Esse token dá acesso à sua casa. O `token.txt` e o `config.json` estão no `.gitignore`: não publique nem envie para ninguém.

**6. Grave as falas** (opcional) **e instale:**

```powershell
python ferramentas/gerar_falas.py
```

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1
```

A partir daí ele inicia junto com o Windows. Para remover, rode o mesmo comando com `-Remover` no fim.

## Se algo não funcionar

O arquivo `controle.log` mostra cada botão reconhecido e cada erro. Ele não guarda o que você digita.

| Sintoma | Provável causa |
|---|---|
| `sem Home Assistant` no log | Endereço, porta ou token |
| Nenhum `botão` aparece no log | O `ids` não é o do seu controle: rode `descobrir.py` |
| `botão desconhecido 0x...` | Falta esse código em `botoes` |
| Aparece no log, mas o aparelho não obedece | Teste o mesmo comando no Home Assistant, em Ferramentas de desenvolvedor |
| O adaptador USB parou, mas aparece no Windows | Tire e encaixe de novo. Se vários aparelhos do mesmo hub caírem juntos, tire o hub inteiro por 10 segundos |
| O PC passou a ouvir pelo microfone errado | O adaptador USB virou o microfone padrão: troque de volta nas configurações de som |
| Funciona, mas com atraso | Veja [Atraso no infravermelho](docs/como-foi-feito.md#8-tirando-o-atraso-do-infravermelho) |

## Limites

- A voz e os botões direto pela rede são recentes e foram usados em uma casa só. Se algo falhar no seu, abra uma issue com o trecho do `controle.log`.
- As setas e o Enter do teclado **do computador** também vão para o aparelho enquanto ele estiver escolhido, menos logo depois de você digitar. O Windows não diz de qual teclado veio uma tecla bloqueada.
- A primeira letra digitada no teclado do controle também aparece no computador.
- O teclado fica pronto uns 3 segundos depois de escolher o aparelho. O que for digitado antes se perde.
- Pelo adaptador USB, só o próprio controle abre o microfone. Pelo Bluetooth, o PC também consegue.
- Infravermelho não tem resposta: o programa sabe que enviou, não que o aparelho obedeceu.
- Não funciona sobre janelas abertas como administrador nem com a tela do PC bloqueada.

## Testes

```powershell
python -m unittest discover testes
```

Não precisam do controle, de um microfone nem de um Home Assistant de verdade.

Licença: [Apache 2.0](LICENSE).
