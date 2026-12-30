"""Ligação com o Home Assistant por WebSocket, só com a biblioteca padrão."""
import base64
import json
import os
import queue
import socket
import ssl
import struct
import threading
import time

from .registro import log


class Rede(threading.Thread):
    def __init__(self, cfg, token, ao_escolher, ao_clima, atalho=lambda chamada, nome: False):
        super().__init__(daemon=True)
        self.atalho = atalho  # True se o comando já foi por um caminho mais curto
        self.cfg, self.token, self.ao_escolher, self.ao_clima = cfg, token, ao_escolher, ao_clima
        self.climas = {a.clima: {} for a in cfg.aparelhos.values() if a.clima}
        self.voo, self.id, self.trava, self.s = {}, 0, threading.Lock(), None
        self.fila = queue.Queue()
        threading.Thread(target=self._despachar, daemon=True).start()

    # --- mandar ---
    def enviar(self, chamada, nome, repetido):
        self.fila.put((chamada, nome, repetido))

    def _despachar(self):
        while True:
            chamada, nome, repetido = self.fila.get()
            if not self.s or (repetido and self._ocupado()):
                continue  # segurando: só manda o próximo quando o anterior terminar, para parar assim que soltar
            if self.atalho(chamada, nome):
                continue
            try:
                self.voo[self._comando(type='call_service', **chamada)] = (time.monotonic(), nome)
            except OSError as e:
                log('envio falhou', e)

    def _ocupado(self):
        limite = time.monotonic() - 3
        for i, (quando, _) in list(self.voo.items()):
            if quando < limite:
                self.voo.pop(i, None)
        return bool(self.voo)

    # --- WebSocket ---
    def _ler(self, n):
        while len(self.buf) < n:
            d = self.s.recv(65536)
            if not d:
                raise ConnectionError('a ligação fechou')
            self.buf += d
        r, self.buf = self.buf[:n], self.buf[n:]
        return r

    def _quadro(self, tipo, dados):
        m, n = os.urandom(4), len(dados)
        if n < 126:
            tam = bytes([0x80 | n])
        elif n < 65536:
            tam = b'\xfe' + struct.pack('>H', n)
        else:
            tam = b'\xff' + struct.pack('>Q', n)
        with self.trava:
            self.s.sendall(bytes([0x80 | tipo]) + tam + m + bytes(b ^ m[i & 3] for i, b in enumerate(dados)))

    def _mensagem(self):
        texto = b''
        while True:
            a, b = self._ler(2)
            n = b & 127
            if n == 126:
                n = struct.unpack('>H', self._ler(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._ler(8))[0]
            dados, tipo = self._ler(n), a & 15
            if tipo == 9:
                self._quadro(10, dados)
            elif tipo == 8:
                raise ConnectionError('o Home Assistant encerrou')
            elif tipo != 10:
                texto += dados
                if a & 128:
                    return json.loads(texto)

    def _comando(self, **k):
        with self.trava:
            self.id += 1
            k['id'] = self.id
        self._quadro(1, json.dumps(k).encode())
        return k['id']

    def _pulso(self, s):
        while self.s is s:
            time.sleep(5)
            try:
                if self.s is s:
                    self._comando(type='ping')
            except OSError:
                return

    def _entrar(self):
        s = socket.create_connection((self.cfg.endereco, self.cfg.porta), 8)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # sem isto, cada toque pode esperar o próximo pacote
        if self.cfg.https:
            s = ssl.create_default_context().wrap_socket(s, server_hostname=self.cfg.endereco)
        s.settimeout(13)
        self.s, self.buf, self.voo, self.id = s, b'', {}, 0
        chave = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f'GET /api/websocket HTTP/1.1\r\nHost: {self.cfg.endereco}:{self.cfg.porta}\r\nUpgrade: websocket\r\n'
                   f'Connection: Upgrade\r\nSec-WebSocket-Key: {chave}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        while b'\r\n\r\n' not in self.buf:
            d = s.recv(4096)
            if not d:
                raise ConnectionError('a ligação fechou')
            self.buf += d
        cabecalho, self.buf = self.buf.split(b'\r\n\r\n', 1)
        if b' 101 ' not in cabecalho.split(b'\r\n')[0]:
            raise ConnectionError('o Home Assistant recusou a ligação')
        self._mensagem()
        self._quadro(1, json.dumps({'type': 'auth', 'access_token': self.token}).encode())
        if self._mensagem().get('type') != 'auth_ok':
            raise ConnectionError('o Home Assistant não aceitou o token')
        return s

    def _evento(self, e):
        def novo(entidade):
            return e.get('a', {}).get(entidade) or e.get('c', {}).get(entidade, {}).get('+') or {}

        if 's' in novo(self.cfg.seletor):
            self.ao_escolher(novo(self.cfg.seletor)['s'])
        if self.cfg.seletor in e.get('r', []):
            self.ao_escolher(None)
        for entidade, antes in self.climas.items():
            n = novo(entidade)
            if not n:
                continue
            atrib, agora = n.get('a', {}), dict(antes)
            if 's' in n:
                agora['modo'] = n['s']
            if atrib.get('temperature') is not None:
                agora['graus'] = int(atrib['temperature'])
            if 'swing_mode' in atrib:
                agora['aleta'] = atrib['swing_mode']
            if agora != antes:
                self.climas[entidade] = agora
                self.ao_clima(entidade, antes, agora)

    def run(self):
        espera = 1
        while True:
            s = None
            try:
                s = self._entrar()
                assinatura = self._comando(type='subscribe_entities', entity_ids=[self.cfg.seletor, *self.climas])
                threading.Thread(target=self._pulso, args=(s,), daemon=True).start()
                log('ligado ao Home Assistant')
                espera = 1
                while True:
                    m = self._mensagem()
                    if m.get('type') == 'event' and m.get('id') == assinatura:
                        self._evento(m['event'])
                    elif m.get('type') == 'result':
                        v = self.voo.pop(m['id'], None)
                        if v and not m.get('success'):
                            log('erro em', v[1], (m.get('error') or {}).get('message'))
            except Exception as e:
                log('sem Home Assistant:', type(e).__name__, e)
            s, self.s = self.s, None
            self.ao_escolher(None)  # sem o Home Assistant, o controle volta a mexer no PC
            if s:
                s.close()
            time.sleep(espera)
            espera = min(espera * 2, 15)
