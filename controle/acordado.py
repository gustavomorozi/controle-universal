"""O Wi-Fi de um emissor como o Broadlink cochila entre os comandos, e o próximo toque espera ele acordar.
Um pacote mínimo a cada 0,1 s evita isso, só enquanto o aparelho está em uso."""
import socket
import threading
import time

EM_USO = 600  # segundos depois do último toque
PORTA_DESCARTE = 9  # ninguém escuta nela: o pacote só precisa chegar


class Acordado(threading.Thread):
    def __init__(self, maestro):
        super().__init__(daemon=True)
        self.maestro = maestro

    def endereco(self, agora):
        a = self.maestro.aparelho
        return a.acordar if a and agora - self.maestro.tocado < EM_USO else None

    def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        while True:
            destino = self.endereco(time.monotonic())
            try:
                if destino:
                    s.sendto(b'\0', (destino, PORTA_DESCARTE))
            except OSError:
                pass
            time.sleep(0.1 if destino else 0.5)
