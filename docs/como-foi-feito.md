# Como foi feito, passo a passo

A ideia era simples: um controle Bluetooth barato já conversa com o computador, e o Home Assistant já conversa com os aparelhos da casa. Faltava ligar uma ponta na outra.

Aqui está o caminho inteiro, com o que deu errado, porque é a parte que mais economiza o seu tempo.

## 1. Por que o PC fica no meio

Um controle desses guarda um pareamento por vez. Parear na TV, depois no computador, depois na TV de novo cansa rápido. Então ele fica pareado **só com o PC**, e quem muda de aparelho é o programa.

O PC também resolve o infravermelho: o controle não emite, mas o Broadlink sim.

## 2. Guardar a escolha no Home Assistant

O aparelho escolhido fica em um `input_select`. Parece detalhe, mas é o que deixa o projeto simples: o controle, o celular e uma automação mudam a escolha no mesmo lugar, e o programa só acompanha.

O programa fica ligado ao Home Assistant por WebSocket, uma ligação que não fecha. Abrir uma ligação nova a cada toque deixaria tudo mais lento.

## 3. Descobrir o que cada botão manda

Um controle Bluetooth se apresenta como três aparelhos: um teclado, um mouse e um de "botões de mídia". No LE-7678:

| Botão | Chega como |
|---|---|
| Setas e OK | Teclas comuns (setas e Enter) |
| Casinha | Mídia `0x223` |
| Voltar | Mídia `0x224` |
| Microfone | Mídia `0x221` pelo Bluetooth, `0xCF` pelo adaptador USB |
| Volume + e − | Mídia `0xE9` e `0xEA` |
| Mouse ligado | Movimento, e o OK vira clique esquerdo |
| **Liga/desliga** | **Nada.** Ele não envia nada pelo Bluetooth |

Essa última linha custou um bom tempo. Se um botão não aparece no `descobrir.py`, não há programa que resolva: use outro gesto. Aqui, virou o OK segurado.

## 4. Pegar o botão sem deixar o PC reagir

Esta é a parte difícil. O Windows oferece dois caminhos, e nenhum basta sozinho:

- O **gancho de teclado** (`WH_KEYBOARD_LL`) bloqueia a tecla, mas não diz de qual teclado ela veio.
- O **Raw Input** diz de qual aparelho veio, mas não bloqueia. E uma tecla bloqueada pelo gancho nem chega nele.

O programa usa os dois:

- **Setas e Enter** são bloqueadas direto, menos se você acabou de digitar no teclado do PC.
- **Letras** só vão para a TV depois que o Raw Input confirma que a primeira veio do controle.
- **Cliques** são segurados por até 0,12 segundo, até se saber de qual mouse vieram. Se não for do controle, são devolvidos.
- **Botões de mídia** são lidos direto do controle, porque o Windows nem sempre os entrega como tecla.

**O volume deu um trabalho à parte.** Além do aviso do controle, o Windows cria uma tecla de volume "injetada", sem dizer de quem veio. O ar mudava de temperatura e o som do PC mudava junto. O programa barra essa tecla quando o controle acabou de apertar e, se ela passou antes do aviso, desfaz com a tecla contrária.

**A casinha abria o navegador.** O Windows também recria a casinha, a pesquisa e o voltar como teclas injetadas, e elas abrem programas no PC. Isso não se desfaz com a tecla contrária, então elas são barradas antes. Barrar só com outro aparelho escolhido não bastou: a troca passa pelo PC, e um toque nessa hora abria uma janela.

Com o PC escolhido, o gancho do mouse é retirado e o do teclado só barra a casinha e a pesquisa. Se o programa fechar, o Windows retira os dois e o teclado não fica preso.

## 5. Trocar de aparelho sem botão sobrando

A primeira tentativa foi **OK + volume ao mesmo tempo**. Não prestou: os dois botões nem sempre chegam juntos, e às vezes chegava só o OK, que ligava e desligava o ar.

O que funcionou foi **apertar a casinha duas vezes**. É um botão só, então não há como chegar pela metade. O preço é meio segundo de espera no toque único, para saber se vem outro.

Antes de escolher um gesto, leia o manual do seu controle. No LE-7678, OK + casinha e OK + voltar são do pareamento: segurar pode desfazer a conexão com o PC.

## 6. Saber o que está escolhido

Sem tela no controle, é fácil se perder. Por isso o PC **fala** o nome do aparelho ao trocar. Se você passar por três aparelhos depressa, ele fala só o último.

No ar-condicionado, ele também fala o que mudou: "gelando", "22 graus". A fala usa o estado que o Home Assistant tem, não o botão apertado.

## 7. Segurar o botão

O teclado repete sozinho uma tecla segurada, mas os botões de mídia só avisam ao apertar e ao soltar. A repetição deles é feita no programa, com três cuidados:

- O próximo comando só sai quando o anterior terminou. Senão eles se acumulam, e o volume continua subindo depois que você solta.
- Se o aviso de "soltou" se perder no Bluetooth, a repetição para sozinha em 10 segundos.
- A temperatura e o canal repetem mais devagar, para dar tempo de parar no ponto certo.

## 8. Tirando o atraso do infravermelho

Se a TV demora a responder, procure nesta ordem:

1. **O script no meio do caminho.** O nosso mandava um sinal de "ligar" antes de cada comando. Só isso custava de 0,2 a 0,5 segundo por toque. Mande o sinal direto com `remote.send_command`.
2. **O `delay_secs`.** O padrão do Home Assistant acrescenta espera entre comandos. Use `0`.
3. **O cochilo do Broadlink.** Entre um comando e outro, o Wi-Fi dele parece entrar em economia de energia, e o próximo toque espera ele acordar. O campo `acordar` manda um pacote mínimo a cada 0,1 segundo enquanto o aparelho está escolhido. No nosso, com 16 comandos em cada caso, o tempo típico (mediana) caiu de 147 para 54 milésimos de segundo.
4. **O repetidor de Wi-Fi.** Mesmo acordado, o nosso tinha picos de até 1 segundo. Medindo com `ping` cada trecho, o PC e o Home Assistant respondiam em 2 milésimos; só o repetidor e o que passava por ele demoravam. O Broadlink só usa 2,4 GHz: ligue-o direto no roteador. E se um pacote se perder, a biblioteca do Broadlink só tenta de novo depois de 1 segundo.

## 9. O mouse na Android TV

O Android tem um comando de testes, o `hid`, que cria um teclado ou mouse virtual. Pela depuração de rede (`adb shell hid -`), o PC cria um mouse dentro da TV e repassa o movimento do controle. O ponteiro aparece como o de um mouse comum.

Com o ponteiro ligado, o OK do controle já chega ao PC como clique, então é clique na TV também. Com ele desligado, chega como Enter e é o OK da TV.

### As letras e o Enter

As letras iam pelo Home Assistant, que respondia "deu certo", e nada aparecia na TV. O registro dela mostrou o motivo: o controle pela rede do Google recusa teclas de letra. Agora elas vão por um teclado virtual, criado na mesma ligação do mouse.

O Enter teve dois problemas:

- **Ele chega ao PC igual ao OK.** Por isso, depois de letras e até outro botão ser apertado, o programa trata como Enter.
- **O Enter comum nem sempre pesquisa.** No SmartTube, depois de um OK dentro do campo, ele é ignorado. O Enter do teclado numérico funcionou nos dois casos.

## 10. Botões do projetor pela rede

O mesmo `hid` cria um controle remoto virtual em um projetor com Android. No nosso, cada toque levou cerca de 11 milésimos de segundo, contra 17 do Broadlink. A diferença não se sente; a vantagem é não depender do infravermelho.

Duas lições:

- **A ligação fica aberta.** O caminho simples, `adb shell input keyevent`, levou de 270 a 350 milésimos por toque.
- **O controle virtual demora uns 2 segundos para aparecer.** Tocar antes disso perde o comando sem nenhum erro. Por isso o programa confere se ele existe e, até lá, usa o infravermelho.

## 11. A voz do controle

O microfone chega de dois jeitos:

- **Pelo adaptador USB**, é um microfone comum do Windows. Só que ele fica em silêncio perfeito até alguém apertar o botão no controle: o PC não consegue abri-lo.
- **Pelo Bluetooth**, o Windows não mostra microfone nenhum. O som vem por um serviço próprio dos controles de Android TV (`AB5E0001`), em pacotes comprimidos em IMA ADPCM. O [mic_bluetooth.cs](../ferramentas/mic_bluetooth.cs) lê esses pacotes, e aqui o PC abre quando quiser.

O programa escuta os dois desde o aperto e fica com o que trouxer som.

**Na Android TV**, a busca abria e não entendia nada. O motivo era mandar o som aos poucos, no ritmo da fala. Mandando a frase inteira de uma vez, depois que a pessoa para de falar, o Google reconheceu.

**Na conversa com um assistente**, se ele pergunta algo, a resposta também vem do controle. Pelo adaptador, isso só funciona se o microfone ainda estiver aberto desde o aperto; senão, o assistente ouve pelo microfone dele.

## 12. Testar sem irritar ninguém

Todas as decisões ficam em [logica.py](../controle/logica.py), que não conhece Windows nem rede. Os testes simulam os toques e o relógio, e há um Home Assistant de mentira para a ligação.

Nos testes de verdade, use um aparelho inofensivo. Nunca o portão.

## Mapa do código

| Arquivo | O que faz |
|---|---|
| [windows.py](../controle/windows.py) | Lê o controle e bloqueia as teclas |
| [logica.py](../controle/logica.py) | Decide o que cada toque significa |
| [config.py](../controle/config.py) | Transforma o botão em uma ação do Home Assistant |
| [rede.py](../controle/rede.py) | Conversa com o Home Assistant |
| [acordado.py](../controle/acordado.py) | Não deixa o emissor infravermelho cochilar |
| [mouse_tv.py](../controle/mouse_tv.py) | Mouse na Android TV |
| [teclas_adb.py](../controle/teclas_adb.py) | Botões pela rede em aparelhos com Android |
| [digitar.py](../controle/digitar.py) | Teclado virtual para as letras e o Enter |
| [voz.py](../controle/voz.py) | Manda a fala para a TV ou para o assistente |
| [mic_bluetooth.py](../controle/mic_bluetooth.py) | Som do microfone pelo Bluetooth |
| [voz_ligacao.py](../controle/voz_ligacao.py) | Liga o programa principal ao da voz |
| [fala.py](../controle/fala.py) | Toca as falas |
