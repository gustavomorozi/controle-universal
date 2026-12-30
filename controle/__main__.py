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
from .teclas_adb import TeclasADB
from .voz_ligacao import Voz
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

    voz = Voz() if cfg.voz else None
    teclas = {a.opcao: TeclasADB(a.teclas_adb['adb'], a.teclas_adb['endereco'], a.opcao, a.ok_pausa) for a in cfg.aparelhos.values() if a.teclas_adb}

    def microfone():
        """A voz vai para o aparelho que aceita; nos outros, chama o assistente."""
        a = maestro.aparelho
        if voz and a and a.voz and voz.falar('tv'):
            return
        if voz and cfg.microfone_com_som and voz.falar('assistente'):
            return
        if cfg.microfone_url:
            threading.Thread(target=chamar, args=(cfg.microfone_url,), daemon=True).start()

    maestro = Maestro(cfg, lambda *a: rede.enviar(*a), fala.falar, microfone, mouse, log)
    teclado = Teclado(maestro.agir)
    entrada = Entrada(cfg, maestro, teclado, mouse)

    def digitar(tecla, shift):
        """Pelo teclado virtual. Sem ele, só voltar e Enter têm outro caminho: o botão de mesmo efeito."""
        a, t = maestro.aparelho, teclas.get(maestro.opcao)
        onde = t or (mouse if a and a.mouse else None)
        if onde and onde.letra(tecla, shift):
            return
        botao = {'BACK': 'voltar', 'ENTER': 'ok'}.get(tecla)
        if a and botao in a.botoes:
            rede.enviar(a.botoes[botao], botao, False)
        elif not botao:
            log('letra não enviada: o aparelho está sem teclado pela rede')

    def pela_rede(chamada, nome):
        if nome == 'letra':
            digitar(**chamada)
            return True
        a = maestro.aparelho
        t = teclas.get(maestro.opcao)
        if nome == 'ok_pausa':
            nome = 'ok'
            if t and a and a.botoes.get(nome) is chamada and t.tem_filme() and t.tecla('pausar'):
                log('ok: pausa ou continua o filme')
                return True
            maestro.pausa.menu(time.monotonic())
        return bool(t and a and a.botoes.get(nome) is chamada and t.tecla(nome))

    def escolheu(opcao):
        if opcao != maestro.opcao:
            maestro.opcao = opcao
            log('aparelho:', opcao or 'sem Home Assistant')
            entrada.escolha_mudou()
            for nome, t in teclas.items():
                t.escolher(nome == opcao)

    rede = Rede(cfg, token(PASTA), escolheu, lambda *a: maestro.clima_novo(*a, time.monotonic()), pela_rede)
    fala.start()
    for t in teclas.values():
        t.start()
    if voz:
        voz.preparar()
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
