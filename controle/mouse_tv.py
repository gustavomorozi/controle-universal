"""Mouse de verdade numa Android TV, pela rede: `adb shell hid -` cria um mouse virtual lá dentro."""
import json
import subprocess
import threading
import time

from .digitar import digitar, registrar
from .registro import log

SEM_JANELA = 0x08000000
# descritor HID de um mouse comum: 3 botões, X, Y e roda
DESCRITOR = [5, 1, 9, 2, 0xA1, 1, 9, 1, 0xA1, 0, 5, 9, 0x19, 1, 0x29, 3, 0x15, 0, 0x25, 1, 0x95, 3, 0x75, 1, 0x81, 2, 0x95, 1, 0x75, 5,
             0x81, 1, 5, 1, 9, 0x30, 9, 0x31, 9, 0x38, 0x15, 0x81, 0x25, 0x7F, 0x75, 8, 0x95, 3, 0x81, 6, 0xC0, 0xC0]


class MouseTV(threading.Thread):
    def __init__(self, adb, endereco):
        super().__init__(daemon=True)
        self.adb, self.endereco = adb, endereco
        self.querer, self.p, self.pronto = False, None, False
        self.dx = self.dy = self.cliques = 0
        self.trava, self.acorda, self.envio = threading.Lock(), threading.Event(), threading.Lock()

    def escolher(self, sim):
        self.querer = sim
        self.acorda.set()

    def mover(self, dx, dy):
        with self.trava:
            self.dx += dx
            self.dy += dy
        self.acorda.set()

    def clicar(self):
        with self.trava:
            self.cliques += 1
        self.acorda.set()

    def tirar(self):
        """Próximo pedaço do movimento (cada relatório vai de -127 a 127) e os cliques pendentes."""
        with self.trava:
            x, y = (max(-127, min(127, v)) for v in (self.dx, self.dy))
            self.dx -= x
            self.dy -= y
            c, self.cliques = self.cliques, 0
        return x, y, c

    def _manda(self, **k):
        with self.envio:
            self.p.stdin.write((json.dumps(k) + '\n').encode())
            self.p.stdin.flush()

    def letra(self, tecla, shift=False):
        if not self.pronto:
            return False
        try:
            return digitar(self._manda, tecla, shift)
        except (OSError, AttributeError):  # caiu agora: a outra linha reabre
            self.acorda.set()
            return False

    def _relatorio(self, botoes, x, y):
        self._manda(id=1, command='report', report=[botoes, x & 255, y & 255, 0])

    def _abrir(self):
        op = dict(creationflags=SEM_JANELA, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
        subprocess.run([self.adb, 'connect', self.endereco], **op)
        estado = subprocess.run([self.adb, '-s', self.endereco, 'get-state'], **op).stdout.decode(errors='ignore').strip()
        if estado != 'device':
            raise OSError('a TV ainda não liberou este PC: aceite o aviso na tela dela')
        self.p = subprocess.Popen([self.adb, '-s', self.endereco, 'shell', 'hid', '-'], stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA)
        self._manda(id=1, command='register', name='Controle Universal', vid=0x1234, pid=0x5678, bus='bluetooth', descriptor=DESCRITOR)
        registrar(self._manda)
        time.sleep(2)
        if self.p.poll() is not None:
            raise OSError('a TV fechou o mouse')
        self.tirar()
        self.pronto = True
        log('mouse ligado na TV')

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
            try:
                if not self.querer:
                    if self.p:
                        self._fechar()
                        log('mouse solto da TV')
                    self.acorda.wait()
                    self.acorda.clear()
                    continue
                if not self.p:
                    self._abrir()
                if not self.acorda.wait(5):
                    if self.p.poll() is not None:
                        raise OSError('o mouse caiu')
                    continue
                self.acorda.clear()
                while True:
                    x, y, cliques = self.tirar()
                    if not (x or y or cliques):
                        break
                    if x or y:
                        self._relatorio(0, x, y)
                    for _ in range(cliques):
                        self._relatorio(1, 0, 0)
                        time.sleep(.03)
                        self._relatorio(0, 0, 0)
                    time.sleep(.012)
            except Exception as e:
                log('mouse:', type(e).__name__, e)
                self._fechar()
                time.sleep(15)
