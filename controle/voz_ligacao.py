"""Abre o voz.py no ambiente Python dele e manda os pedidos de fala."""
import subprocess
import threading
import time

from .registro import PASTA, log


class Voz:
    def __init__(self, python='.venv-voz/Scripts/python.exe'):
        self.python, self.p, self.tv_pronta, self.abriu = PASTA / python, None, False, -99.0

    def preparar(self):
        if (self.p and self.p.poll() is None) or time.monotonic() - self.abriu < 20:
            return
        self.abriu, self.tv_pronta = time.monotonic(), False
        if not self.python.exists():
            log('voz: falta instalar os requisitos (veja docs/configurar.md)')
            return
        self.p = subprocess.Popen([str(self.python), '-u', '-X', 'utf8', '-m', 'controle.voz'], cwd=PASTA, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000, text=True, encoding='utf8')
        threading.Thread(target=self._ouvir, args=(self.p,), daemon=True).start()

    def _ouvir(self, p):
        for linha in p.stdout:
            log('voz:', linha.strip())
            if linha.startswith('TV pronta'):
                self.tv_pronta = True

    def falar(self, para):
        """True se o pedido foi entregue; False: quem chamou usa o caminho sem o som do controle."""
        if not self.p or self.p.poll() is not None:
            self.preparar()
            return False
        if para == 'tv' and not self.tv_pronta:
            return False
        try:
            self.p.stdin.write(para + '\n')
            self.p.stdin.flush()
            return True
        except OSError:
            return False
