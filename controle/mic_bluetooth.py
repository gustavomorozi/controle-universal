"""Microfone do controle pelo Bluetooth. Quem fala com ele é o mic_bluetooth.exe (veja ferramentas/mic_bluetooth.cs);
aqui o som vira PCM de 16 bits, mono, em 16 kHz. Só abre quando mandado."""
import array
import base64
import subprocess
import threading
import time

from .registro import PASTA

PROGRAMA = PASTA / 'mic_bluetooth.exe'
# tabelas do IMA ADPCM
PASSOS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
          157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411,
          1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
          11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
MUDA = (-1, -1, -1, -1, 2, 4, 6, 8)


def decodificar(pacote):
    """Cabeçalho de 6 bytes (sequência, id, valor inicial, passo) e IMA ADPCM com a metade alta primeiro."""
    valor, passo = int.from_bytes(pacote[3:5], 'big', signed=True), min(pacote[5], 88)
    som = array.array('h')
    for b in pacote[6:]:
        for n in (b >> 4, b & 15):
            p = PASSOS[passo]
            d = (p >> 3) + (p if n & 4 else 0) + (p >> 1 if n & 2 else 0) + (p >> 2 if n & 1 else 0)
            valor = max(-32768, min(32767, valor - d if n & 8 else valor + d))
            passo = max(0, min(88, passo + MUDA[n & 7]))
            som.append(valor)
    return som


class MicBluetooth:
    def __init__(self, avisar=print):
        self.avisar, self.p, self.pronto, self.dar, self.abriu = avisar, None, False, None, -99.0

    def preparar(self):
        if (self.p and self.p.poll() is None) or not PROGRAMA.exists() or time.monotonic() - self.abriu < 5:
            return
        self.abriu, self.pronto = time.monotonic(), False
        self.p = subprocess.Popen([str(PROGRAMA)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=0x08000000, text=True)
        threading.Thread(target=self._ler, args=(self.p,), daemon=True).start()

    def _ler(self, p):
        for linha in p.stdout:
            if linha.startswith('som '):
                dar = self.dar
                if dar:
                    dar(decodificar(base64.b64decode(linha[4:])))
            elif linha.startswith('pronto'):
                self.pronto = True
            elif linha.startswith('erro'):
                self.avisar('microfone Bluetooth: ' + linha.strip())
        if p is self.p:
            self.pronto = False

    def _mandar(self, linha):
        try:
            self.p.stdin.write(linha + '\n')
            self.p.stdin.flush()
            return True
        except (OSError, AttributeError):
            self.pronto = False
            return False

    def abrir(self, dar):
        self.preparar()
        self.dar = dar
        return self.pronto and self._mandar('abrir')

    def fechar(self):
        self.dar = None
        if self.pronto:
            self._mandar('fechar')
