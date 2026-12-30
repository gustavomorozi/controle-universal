"""As decisões, sem nada do Windows nem da rede: dá para testar tudo sem o controle na mão."""
import time

TECLAS = {0x26: 'cima', 0x28: 'baixo', 0x25: 'esquerda', 0x27: 'direita', 0x0D: 'ok', 0xA6: 'voltar', 0xAC: 'inicio',
          0xAA: 'microfone', 0xAF: 'volume_mais', 0xAE: 'volume_menos', 0xAD: 'mudo'}
SETAS_E_ENTER = {0x26, 0x28, 0x25, 0x27, 0x0D}
LETRAS = {**{v: chr(v) for v in (*range(0x41, 0x5B), *range(0x30, 0x3A))},
          0x20: 'SPACE', 0x08: 'DEL', 0x1B: 'BACK', 0x09: 'TAB', 0x21: 'PAGE_UP', 0x22: 'PAGE_DOWN', 0xBE: 'PERIOD', 0xBC: 'COMMA',
          0xBD: 'MINUS', 0xBB: 'EQUALS', 0xDB: 'LEFT_BRACKET', 0xDD: 'RIGHT_BRACKET', 0xBA: 'SEMICOLON', 0xDE: 'APOSTROPHE',
          0xBF: 'SLASH', 0xDC: 'BACKSLASH'}
TECLA_WINDOWS = {0x5B, 0x5C}
MODIFICADORAS = {0x10, 0x11, 0x12, 0x14, *TECLA_WINDOWS, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}
# teclas que abrem programa no PC (navegador, e-mail, música, calculadora). Não dá para desfazer: ou barra antes, ou já abriu
ABRE_PROGRAMA = {*range(0xA6, 0xAD), *range(0xB4, 0xB8)}
CASINHA_E_PESQUISA = {0xAC, 0xAA}


class Teclado:
    """Decide se uma tecla é bloqueada no PC. Quem bloqueia não sabe de qual teclado ela veio, então:
    - setas e Enter são desviadas, menos logo depois de alguém digitar no teclado do PC;
    - a 1ª letra passa, o Windows conta de onde veio, e só então as próximas vão para a TV;
    - as que não servem no aparelho escolhido são bloqueadas do mesmo jeito, para não mexer no PC."""

    def __init__(self, agir):
        self.agir, self.letra = agir, None
        self.presas, self.digitou, self.do_controle = set(), -99.0, -99.0

    def tecla(self, vk, desceu, injetada, agora):
        if injetada:
            return False
        nome = TECLAS.get(vk)
        if nome is None:
            if vk in MODIFICADORAS and vk not in TECLA_WINDOWS:
                return False
            if desceu and (vk in self.presas or agora - self.do_controle < 4):
                self.do_controle = agora
                if vk not in self.presas:
                    self.presas.add(vk)
                    if self.letra and vk in LETRAS:
                        self.letra(LETRAS[vk])
                return True
            if not desceu and vk in self.presas:
                self.presas.discard(vk)
                return True
            return False
        if not desceu:
            if vk not in self.presas:
                return False
            self.presas.discard(vk)
            if nome == 'ok':
                self.agir('ok_solto', False, 'tecla', agora)
            return True
        digitando = agora - self.digitou < 2.5 and agora - self.do_controle > 4
        if vk not in self.presas and vk in SETAS_E_ENTER and digitando:
            self.digitou = agora
            return False
        repetida = vk in self.presas
        self.presas.add(vk)
        self.agir(nome, repetida, 'tecla', agora)
        return True

    def veio_de(self, vk, desceu, do_controle, agora):
        """Tecla que passou para o PC: agora se sabe de qual teclado ela veio."""
        if not desceu or vk in MODIFICADORAS or vk in TECLAS:
            return
        if not do_controle:
            self.digitou, self.do_controle = agora, -99.0
        else:
            if self.letra and vk in LETRAS and agora - self.do_controle > 4:
                self.letra(LETRAS[vk])
            self.do_controle = agora


class SemRepetido:
    """O mesmo toque pode chegar por dois caminhos do Windows: só o primeiro vale."""

    def __init__(self):
        self.ultimo = {}

    def vale(self, nome, origem, agora):
        antes, quando = self.ultimo.get(nome, (None, -9.0))
        if antes not in (None, origem) and agora - quando < 0.25:
            return False
        self.ultimo[nome] = (origem, agora)
        return True


class Volume:
    """O Windows recria o volume do controle como uma tecla "injetada", sem dizer de quem veio, e o PC também obedece.
    Se o controle acabou de apertar, a tecla é barrada. Se ela passou antes do aviso, é desfeita com a tecla contrária."""
    VK = {'volume_mais': 0xAF, 'volume_menos': 0xAE, 'mudo': 0xAD}
    CONTRARIA = {0xAF: 0xAE, 0xAE: 0xAF, 0xAD: 0xAD}
    MARCA = 0x4355  # vai junto da tecla que desfaz, para ela não ser barrada

    def __init__(self):
        self.preso, self.visto, self.passou = None, {}, {}

    def gancho(self, vk, desceu, marca, agora):
        """True se a tecla deve ser barrada."""
        if vk not in self.CONTRARIA or marca == self.MARCA:
            return False
        if self.preso == vk or agora - self.visto.get(vk, -9) < 0.6:
            return True
        if desceu:
            self.passou[vk] = agora
        return False

    def apertou(self, nome, agora):
        """A tecla que desfaz a que já passou, ou None."""
        vk = self.VK.get(nome)
        if not vk:
            return None
        self.preso, self.visto[vk] = vk, agora
        return self.CONTRARIA[vk] if agora - self.passou.pop(vk, -9) < 0.3 else None

    def soltou(self, agora):
        if self.preso:
            self.visto[self.preso], self.preso = agora, None


class BotaoOk:
    """Age ao soltar. Segurado por 1 s vira liga/desliga, uma vez só."""

    def __init__(self):
        self.desde, self.usado = None, False

    def desceu(self, agora):
        self.desde, self.usado = agora, False

    def esquece(self):
        self.desde = None

    def segurou(self, agora):
        if self.desde is None or self.usado or agora - self.desde < 1:
            return False
        self.usado = agora - self.desde < 5  # muito depois disso, a soltura se perdeu: ninguém está segurando
        return self.usado

    def subiu(self, agora):
        curto = self.desde is not None and not self.usado and agora - self.desde < 1
        self.desde = None
        return curto


class Casinha:
    """1 toque = início (espera para ver se vem outro). Do 2º em diante, cada toque passa ao próximo aparelho."""
    PRAZO = 0.5

    def __init__(self):
        self.toques, self.quando = 0, -9.0

    def apertou(self, agora):
        self.toques = self.toques + 1 if self.toques and agora - self.quando < self.PRAZO else 1
        self.quando = agora
        return self.toques > 1

    def acabou(self, agora):
        if not self.toques or agora - self.quando < self.PRAZO:
            return None
        toques, self.toques = self.toques, 0
        return 'inicio' if toques == 1 else 'trocou'


class Segurar:
    """Botões de mídia só avisam ao apertar e ao soltar; a repetição enquanto segura é feita aqui."""

    def __init__(self):
        self.nome, self.desde = None, 0.0

    def apertou(self, nome, agora):
        self.nome, self.desde = nome, agora

    def soltou(self):
        self.nome = None

    def repetir(self, agora):
        if self.nome and agora - self.desde > 10:  # soltura perdida: o volume não sobe para sempre
            self.nome = None
        return self.nome if self.nome and agora - self.desde > 0.4 else None


class Cliques:
    """Clique preso pelo gancho até o próprio mouse dizer de quem é.
    Os dois avisos chegam em qualquer ordem, e o de soltar pode faltar em um deles."""
    PRAZO = 0.12

    def __init__(self):
        self.pendentes, self.adiantados, self.do_controle = [], [], set()
        self.viu_soltar = False  # sem nunca ver a soltura, "segurar" seria chute

    def gancho(self, bit, volta, agora):
        a = next((x for x in self.adiantados if x[1] == bit and agora - x[0] < self.PRAZO), None)
        if a:
            self.adiantados.remove(a)
        else:
            self.pendentes.append((agora, bit, volta))

    def _marca(self, bit):
        if bit in (1, 4, 16):
            self.do_controle.add(bit)
        else:
            self.do_controle.discard(bit // 2)
            self.viu_soltar = self.viu_soltar or bit == 2

    def raw(self, bit, meu, agora):
        """('meu', bit), ('devolver', código) ou None."""
        p = next((x for x in self.pendentes if x[1] == bit), None)
        if p:
            self.pendentes.remove(p)
        if not meu:
            return ('devolver', p[2]) if p else None
        if not p:
            self.adiantados = [x for x in self.adiantados if agora - x[0] < self.PRAZO] + [(agora, bit)]
        self._marca(bit)
        return 'meu', bit

    def vencidos(self, agora):
        prontos = []
        while self.pendentes and agora - self.pendentes[0][0] > self.PRAZO:
            _, bit, volta = self.pendentes.pop(0)
            if bit in (2, 8, 32) and bit // 2 in self.do_controle:  # soltou o que o controle apertou
                self._marca(bit)
                prontos.append(('meu', bit))
            else:
                prontos.append(('devolver', volta))
        return prontos

    def limpar(self):
        volta = [x[2] for x in self.pendentes]
        self.pendentes, self.adiantados = [], []
        self.do_controle.clear()
        return volta


MODOS = ('off', 'cool', 'heat', 'dry', 'fan_only')
ALETAS = ('stop', 'swing', 'horizontal', 'both')


def clima_agora(c):
    """Estado do ar -> nomes dos áudios. Sem temperatura quando ela não importa."""
    if c.get('modo') not in MODOS:
        return []
    graus = [f"graus_{c['graus']}"] if c['modo'] in ('cool', 'heat') and c.get('graus') in range(16, 31) else []
    return [f"modo_{c['modo']}", *graus]


def clima_mudou(antes, c, nome):
    """Só o que mudou: o modo (com o nome do aparelho), a temperatura ou a aleta."""
    if antes.get('modo') != c.get('modo'):
        falas = clima_agora(c)
        return [nome, *falas] if falas else []
    if antes.get('graus') != c.get('graus') and c.get('graus') in range(16, 31):
        return [f"graus_{c['graus']}"]
    if antes.get('aleta') != c.get('aleta') and c.get('aleta') in ALETAS:
        return [f"aleta_{c['aleta']}"]
    return []


class EnterDePesquisa:
    """O Enter do teclado do controle e o OK chegam iguais. Depois de letras e até outro botão, vale como Enter:
    pesquisa, e em cima de um item abre do mesmo jeito."""

    def __init__(self):
        self.quando = -999.0

    def letra(self, agora):
        self.quando = agora

    def botao(self, nome, origem, agora):
        if nome in ('volume_mais', 'volume_menos', 'mudo'):
            return False
        if nome == 'ok' and origem == 'tecla' and agora - self.quando < 120:
            return True
        self.quando = -999.0
        return False


class OkPausa:
    """Em alguns aplicativos de filme o 1º OK só mostra o menu, e o 2º pausa. Sem outro botão há 10 segundos,
    o menu já sumiu: o OK pode pausar direto. Quem chamou confere se há filme; se não houver, avisa com menu()."""
    PRAZO = 10

    def __init__(self):
        self.quando = -999.0

    def menu(self, agora):
        self.quando = agora

    def botao(self, nome, agora):
        if nome in ('volume_mais', 'volume_menos', 'mudo'):
            return False
        if nome == 'ok' and agora - self.quando >= self.PRAZO:
            return True
        self.menu(agora)
        return False


class Maestro:
    """Junta tudo. Recebe os toques e chama: enviar(chamada, nome, repetido), falar(nomes, espera), microfone(), clicar()."""

    def __init__(self, cfg, enviar, falar, microfone=lambda: None, mouse=None, log=lambda *a: None):
        self.cfg, self.enviar, self.falar, self.microfone, self.mouse, self.log = cfg, enviar, falar, microfone, mouse, log
        self.opcao, self.clima = None, {}
        self.unico, self.ok, self.casinha, self.segurar = SemRepetido(), BotaoOk(), Casinha(), Segurar()
        self.cliques, self.pesquisa, self.pausa, self.shift = Cliques(), EnterDePesquisa(), OkPausa(), lambda: False
        self.antes, self.ultimo, self.por_clique = None, 0.0, False

    @property
    def aparelho(self):
        return self.cfg.aparelhos.get(self.opcao)

    def nome_da_fala(self, opcao):
        from .config import apelido
        return apelido(opcao) if opcao in self.cfg.ordem else 'erro'

    def soltar_tudo(self):
        self.segurar.soltou()
        self.ok.esquece()

    def trocar(self, opcao):
        self.log('trocar para', opcao)
        self.enviar({'domain': 'input_select', 'service': 'select_option', 'service_data': {'option': opcao},
                     'target': {'entity_id': self.cfg.seletor}}, 'trocar', False)

    def energia(self, agora):
        if self.aparelho and self.aparelho.energia:
            self.log('liga/desliga', self.opcao)
            self.ultimo = agora
            self.enviar(self.aparelho.energia, 'energia', False)

    def letra(self, tecla):
        if self.aparelho and self.aparelho.letras:
            self.pesquisa.letra(time.monotonic())
            self.enviar({'tecla': tecla, 'shift': self.shift()}, 'letra', False)

    def agir(self, nome, repetido, origem, agora):
        if nome == 'microfone':
            if not repetido and self.unico.vale(nome, origem, agora):
                self.microfone()
            return
        if nome == 'inicio' and origem != 'casinha':
            if not repetido and self.unico.vale(nome, origem, agora):
                if self.casinha.apertou(agora):
                    self.trocar(self.cfg.proximo(self.opcao))
                else:
                    self.antes = self.opcao
            return
        a = self.aparelho
        if not a:
            return
        if nome == 'ok':
            if not repetido:
                self.ok.desceu(agora)
                self.por_clique = origem == 'clique' and self.cliques.viu_soltar
            elif self.ok.segurou(agora):  # a tecla repetindo prova que ainda está apertada
                self.energia(agora)
            return
        if nome == 'ok_solto':
            if not self.ok.subiu(agora):
                return
            nome = 'ok'
            if origem == 'clique' and a.mouse and self.mouse and self.mouse.pronto:
                self.mouse.clicar()
                return
        if not self.unico.vale(nome, origem, agora):
            return
        if not repetido:
            self.log('botão', nome, f'({origem})')
        if not repetido and self.pesquisa.botao(nome, origem, agora) and a.letras:
            self.enviar({'tecla': 'ENTER', 'shift': False}, 'letra', False)
            return
        chamada = a.botoes.get(nome)
        if chamada and a.ok_pausa and not repetido and self.pausa.botao(nome, agora):
            nome = 'ok_pausa'
        if chamada and (not repetido or a.repete(nome, agora - self.ultimo)):
            self.ultimo = agora
            self.enviar(chamada, nome, repetido)

    def tempo(self, agora):
        """Chamado várias vezes por segundo."""
        if self.por_clique and self.aparelho and self.ok.segurou(agora):  # clique do mouse não repete sozinho
            self.energia(agora)
        fim = self.casinha.acabou(agora)
        if fim == 'inicio':
            self.agir('inicio', False, 'casinha', agora)
        elif fim:
            if self.opcao == self.antes:
                self.falar(['erro'], 0)
            else:
                a = self.aparelho
                self.falar([self.nome_da_fala(self.opcao), *(clima_agora(self.clima.get(a.clima, {})) if a and a.clima else [])], 0)
        segurado = self.segurar.repetir(agora)
        if segurado:
            self.agir(segurado, True, 'midia', agora)

    def clima_novo(self, entidade, antes, c, agora):
        """Só fala do que foi mudado pelo controle agora há pouco."""
        self.clima[entidade] = c
        a = self.aparelho
        if antes and a and a.clima == entidade and agora - self.ultimo < 4:
            falas = clima_mudou(antes, c, self.nome_da_fala(a.opcao))
            if falas:
                self.falar(falas, 0.35)
