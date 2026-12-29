"""python -m controle"""
import threading
import time
import urllib.request

from .acordado import Acordado
from .config import carregar, token
from .fala import Fala
from .logica import Maestro, Teclado
from .mouse_tv import MouseTV
from .rede import Rede
from .registro import PASTA, log
from .windows import Entrada


def chamar(url):
    try:
        urllib.request.urlopen(urllib.request.Request(url, b'', method='POST'), timeout=4).close()
        log('microfone: chamou')
    except Exception as e:
        log('microfone: sem resposta', type(e).__name__, getattr(e, 'code', ''))


def principal():
    cfg = carregar(PASTA)
    fala = Fala(PASTA / 'falas')
    mouse = MouseTV(cfg.mouse_tv['adb'], cfg.mouse_tv['endereco']) if cfg.mouse_tv else None

    def microfone():
        if cfg.microfone_url:
            threading.Thread(target=chamar, args=(cfg.microfone_url,), daemon=True).start()

    maestro = Maestro(cfg, lambda *a: rede.enviar(*a), fala.falar, microfone, mouse, log)
    teclado = Teclado(maestro.agir)
    entrada = Entrada(cfg, maestro, teclado, mouse)

    def escolheu(opcao):
        if opcao != maestro.opcao:
            maestro.opcao = opcao
            log('aparelho:', opcao or 'sem Home Assistant')
            entrada.escolha_mudou()

    rede = Rede(cfg, token(PASTA), escolheu, lambda *a: maestro.clima_novo(*a, time.monotonic()))
    fala.start()
    if mouse:
        mouse.start()
    rede.start()
    Acordado(maestro).start()
    log('iniciou')
    entrada.rodar()


if __name__ == '__main__':
    try:
        principal()
    except SystemExit as e:
        log('saiu:', e)
        raise
    except Exception as e:
        log('parou:', type(e).__name__, e)
        raise
