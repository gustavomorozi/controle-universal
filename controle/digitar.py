"""Teclado virtual num aparelho com Android, na mesma ligação `adb shell hid -` do mouse ou dos botões.
O controle pela rede do Google (ação `remote.send_command`) recusa letras, mesmo respondendo que deu certo."""
import time

# descritor HID de um teclado comum: modificadoras e uma tecla por vez
DESCRITOR = [5, 1, 9, 6, 0xA1, 1, 5, 7, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0, 0x25, 1, 0x75, 1, 0x95, 8, 0x81, 2, 0x95, 1, 0x75, 8, 0x81, 1,
             0x95, 1, 0x75, 8, 0x15, 0, 0x25, 0x73, 5, 7, 0x19, 0, 0x29, 0x73, 0x81, 0, 0xC0]
# ENTER é o do teclado numérico: o comum (0x28) não pesquisa no SmartTube depois de um OK dentro do campo
USOS = {**{chr(65 + i): 4 + i for i in range(26)}, **{str(i): 29 + i for i in range(1, 10)}, '0': 39,
        'ENTER': 0x58, 'DEL': 0x2A, 'TAB': 0x2B, 'SPACE': 0x2C, 'MINUS': 0x2D, 'EQUALS': 0x2E, 'LEFT_BRACKET': 0x2F, 'RIGHT_BRACKET': 0x30,
        'BACKSLASH': 0x31, 'SEMICOLON': 0x33, 'APOSTROPHE': 0x34, 'COMMA': 0x36, 'PERIOD': 0x37, 'SLASH': 0x38, 'PAGE_UP': 0x4B, 'PAGE_DOWN': 0x4E}


def registrar(manda):
    manda(id=2, command='register', name='Teclado Universal', vid=0x1234, pid=0x567A, bus='bluetooth', descriptor=DESCRITOR)


def digitar(manda, tecla, shift=False):
    """Aperta e solta. False se não há essa tecla."""
    if tecla not in USOS:
        return False
    manda(id=2, command='report', report=[2 if shift else 0, 0, USOS[tecla]])
    time.sleep(.008)
    manda(id=2, command='report', report=[0, 0, 0])
    return True
