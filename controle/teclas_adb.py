"""Botões pela rede para um aparelho com Android e depuração ligada, como muitos projetores.
O comando `hid` do Android cria um controle remoto virtual lá dentro. Nada é instalado no aparelho.
A ligação fica aberta enquanto ele está escolhido: abrir uma a cada toque custaria uns 0,3 segundo."""
import json
import subprocess
import threading
import time

from .digitar import digitar, registrar
from .registro import log

SEM_JANELA = 0x08000000
NOME = 'Controle Universal'
# botão -> uso HID da página de mídia (0x0C)
USOS = {'cima': 0x42, 'baixo': 0x43, 'esquerda': 0x44, 'direita': 0x45, 'ok': 0x41, 'voltar': 0x224, 'inicio': 0x223, 'menu': 0x40,
        'volume_mais': 0xE9, 'volume_menos': 0xEA, 'mudo': 0xE2}
# descritor HID de um controle remoto: um uso de mídia por vez, em 16 bits
DESCRITOR = [5, 0x0C, 9, 1, 0xA1, 1, 0x15, 0, 0x26, 0xFF, 3, 0x19, 0, 0x2A, 0xFF, 3, 0x75, 16, 0x95, 1, 0x81, 0, 0xC0]
LISTAR = 'for e in /dev/input/event*; do getevent -p $e | grep name; done'


class TeclasADB(threading.Thread):
    def __init__(self, adb, endereco, nome):
        super().__init__(daemon=True)
        self.adb, self.endereco, self.nome = adb, endereco, nome
        self.p, self.pronto, self.querer, self.ultimo = None, False, False, ''
        self.trava, self.acorda = threading.Lock(), threading.Event()

    def escolher(self, sim):
        self.querer = sim
        self.acorda.set()

    def tecla(self, botao):
        """True se foi pela rede. False: quem chamou usa a ação do Home Assistant."""
        uso = USOS.get(botao)
        if uso is None:
            return False
        with self.trava:
            if self.pronto and self.p.poll() is None:
                try:
                    self._manda(command='report', report=[uso & 255, uso >> 8])
                    time.sleep(.008)
                    self._manda(command='report', report=[0, 0])
                    return True
                except OSError:
                    pass
            self.pronto = False
        self.acorda.set()
        return False

    def letra(self, tecla, shift=False):
        with self.trava:
            if not self.pronto or self.p.poll() is not None:
                return False
            try:
                return digitar(self._manda, tecla, shift)
            except OSError:
                self.pronto = False
        self.acorda.set()
        return False

    def _manda(self, **k):
        self.p.stdin.write((json.dumps({'id': 1, **k}) + '\n').encode())
        self.p.stdin.flush()

    def _adb(self, *args):
        return subprocess.run([self.adb, *args], timeout=8, creationflags=SEM_JANELA, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors='ignore')

    def _abrir(self):
        self._adb('connect', self.endereco)
        if self._adb('-s', self.endereco, 'get-state').strip() != 'device':
            raise OSError('fora da rede, ou falta aceitar este PC na tela dele')
        self.p = subprocess.Popen([self.adb, '-s', self.endereco, 'shell', 'hid', '-'], stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA)
        self._manda(command='register', name=NOME, vid=0x1234, pid=0x5679, bus='bluetooth', descriptor=DESCRITOR)
        registrar(self._manda)
        for _ in range(12):  # o aparelho leva uns 2 segundos para criar o controle; antes disso os toques se perdem
            if self.p.poll() is not None:
                raise OSError('o aparelho não aceitou o controle')
            if NOME in self._adb('-s', self.endereco, 'shell', LISTAR):
                break
            time.sleep(.4)
        else:
            raise OSError('o aparelho não criou o controle')
        self.pronto = True
        self._diz('comandos pela rede')

    def _diz(self, texto):
        if texto != self.ultimo:
            self.ultimo = texto
            log(f'{self.nome}:', texto)

    def _fechar(self):
        self.pronto = False
        if self.p:
            try:
                self.p.stdin.close()
                self.p.wait(2)
            except Exception:
                self.p.kill()
            self.p = None

    def run(self):
        while True:
            espera = 5
            try:
                if not self.querer:
                    self._fechar()
                    espera = None
                elif not self.pronto or self.p.poll() is not None:
                    self._fechar()
                    self._abrir()
            except Exception as e:
                self._fechar()
                self._diz(f'pelo Home Assistant ({type(e).__name__} {e})')
                espera = 20
            self.acorda.wait(espera)
            self.acorda.clear()
