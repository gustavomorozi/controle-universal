"""Lê o config.json e transforma cada botão em uma chamada de serviço do Home Assistant."""
import json
import os
import re
import unicodedata
from pathlib import Path

BOTOES = ('cima', 'baixo', 'esquerda', 'direita', 'ok', 'voltar', 'inicio', 'menu', 'volume_mais', 'volume_menos', 'mudo')
REPETEM = ('cima', 'baixo', 'esquerda', 'direita', 'volume_mais', 'volume_menos')


def apelido(texto):
    """Nome de arquivo a partir da opção: 'Ar-condicionado (IR)' -> 'ar_condicionado_ir'."""
    limpo = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '_', limpo).strip('_')


def _troca(valor, texto):
    if isinstance(valor, str):
        return texto if valor == '{botao}' else valor.replace('{botao}', texto)
    if isinstance(valor, list):
        return [_troca(v, texto) for v in valor]
    if isinstance(valor, dict):
        return {k: _troca(v, texto) for k, v in valor.items()}
    return valor


class Aparelho:
    def __init__(self, d):
        self.opcao = d['opcao']
        self.fala = d.get('fala', self.opcao)
        self.modelo = d.get('modelo')
        self.letras = bool(d.get('letras'))
        self.mouse = bool(d.get('mouse'))
        self.clima = d.get('clima')
        self.acordar = d.get('acordar')
        self.voz = bool(d.get('voz'))
        self.teclas_adb = d.get('teclas_adb')
        self.ok_pausa = (self.teclas_adb or {}).get('ok_pausa')
        if self.ok_pausa and not re.fullmatch(r'\w+(\.\w+)+', self.ok_pausa, re.ASCII):
            raise ValueError(f'{self.opcao}: "ok_pausa" é o nome do pacote do aplicativo, por exemplo com.stremio.one')
        # segundos entre repetições ao segurar; false = não repete
        self.segurar = d.get('segurar', {})
        errados = [b for b in (*d.get('botoes', {}), *self.segurar) if b not in BOTOES]
        if errados:
            raise ValueError(f'{self.opcao}: botão desconhecido {errados}. Use: {", ".join(BOTOES)}')
        self.botoes = {b: self.chamada(c) for b, c in d.get('botoes', {}).items()}
        self.energia = self.chamada(d['energia']) if d.get('energia') else None

    def chamada(self, c):
        """Texto usa o "modelo" do aparelho; objeto é a chamada completa."""
        if isinstance(c, str):
            if not self.modelo:
                raise ValueError(f'{self.opcao}: "{c}" precisa de um "modelo"')
            c = _troca(self.modelo, c)
        dominio, servico = c['acao'].split('.', 1)
        return {'domain': dominio, 'service': servico, 'service_data': c.get('dados', {}),
                **({'target': {'entity_id': c['alvo']}} if c.get('alvo') else {})}

    def repete(self, botao, passou):
        ritmo = self.segurar.get(botao, 0)
        return botao in REPETEM and ritmo is not False and passou >= ritmo


class Config:
    def __init__(self, d):
        ha = d['home_assistant']
        self.endereco, self.https = ha['endereco'], bool(ha.get('https'))
        self.porta = int(ha.get('porta', 443 if self.https else 8123))
        self.seletor, self.este_pc = d['seletor'], d['este_pc']
        self.fala_pc = d.get('fala_pc', self.este_pc)
        self.ids = [i.upper() for i in d['controle']['ids']]
        self.midia = {int(k, 16): v for k, v in d['controle']['botoes'].items()}
        self.casinha_no_pc = bool(d['controle'].get('casinha_no_pc'))
        self.aparelhos = {a.opcao: a for a in map(Aparelho, d['aparelhos'])}
        todos = [self.este_pc, *self.aparelhos]
        if len(set(todos)) != len(d['aparelhos']) + 1:
            raise ValueError('há duas opções com o mesmo nome')
        self.ordem = d.get('ordem') or todos
        if sorted(self.ordem) != sorted(todos):
            raise ValueError(f'"ordem" precisa ter cada opção uma vez: {", ".join(todos)}')
        self.mouse_tv = d.get('mouse_tv')
        microfone = d.get('botao_microfone') or {}
        self.microfone_url, self.microfone_com_som = microfone.get('url'), bool(microfone.get('som'))
        self.voz = d.get('voz') or {}
        if any(a.voz for a in self.aparelhos.values()) and not self.voz.get('android_tv'):
            raise ValueError('um aparelho usa "voz", mas falta o endereço em "voz": {"android_tv": ...}')

    def proximo(self, atual):
        return self.ordem[(self.ordem.index(atual) + 1) % len(self.ordem)] if atual in self.ordem else self.este_pc


def carregar(pasta):
    return Config(json.loads((Path(pasta) / 'config.json').read_text(encoding='utf-8-sig')))


def token(pasta):
    """Variável HA_TOKEN ou arquivo token.txt ao lado do programa (que o git ignora)."""
    if os.environ.get('HA_TOKEN'):
        return os.environ['HA_TOKEN'].strip()
    arquivo = Path(pasta) / 'token.txt'
    if arquivo.exists():
        return arquivo.read_text(encoding='utf-8-sig').strip()
    raise SystemExit('falta o token do Home Assistant: crie o arquivo token.txt')
