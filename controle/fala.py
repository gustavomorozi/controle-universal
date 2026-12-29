"""Toca os áudios da pasta falas/ em sequência. Um pedido novo corta o anterior."""
import queue
import threading
import wave

from .registro import log


class Fala(threading.Thread):
    def __init__(self, pasta):
        super().__init__(daemon=True)
        self.pasta, self.fila = pasta, queue.Queue()

    def falar(self, nomes, espera=0):
        if self.pasta.is_dir():
            self.fila.put((nomes, espera))

    def tocar(self, arquivo):
        import winsound
        winsound.PlaySound(str(arquivo), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def run(self):
        proximo = None
        while True:
            nomes, espera = proximo or self.fila.get()
            proximo = None
            if espera:
                try:
                    proximo = self.fila.get(timeout=espera)
                    continue  # mudou de novo antes de falar: fala só a última
                except queue.Empty:
                    pass
            for nome in nomes:
                try:
                    arquivo = self.pasta / f'{nome}.wav'
                    with wave.open(str(arquivo)) as w:
                        dura = w.getnframes() / w.getframerate()
                    self.tocar(arquivo)
                    proximo = self.fila.get(timeout=dura)
                    break
                except queue.Empty:
                    pass
                except Exception as e:
                    log('fala:', nome, type(e).__name__, e)
