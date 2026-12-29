"""Anotações em controle.log, com tamanho limitado. Nunca anota o que é digitado."""
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent


def log(*partes):
    arquivo = PASTA / 'controle.log'
    try:
        if arquivo.exists() and arquivo.stat().st_size > 500_000:
            arquivo.replace(PASTA / 'controle.old.log')
        with arquivo.open('a', encoding='utf8') as f:
            f.write(time.strftime('%d/%m %H:%M:%S ') + ' '.join(map(str, partes)) + '\n')
    except OSError:
        pass
