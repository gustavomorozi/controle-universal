import base64
import hashlib
import json
import socket
import struct
import sys
import threading
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from controle import rede as modulo_rede  # noqa: E402
from controle.acordado import Acordado  # noqa: E402
from controle.config import Config, apelido  # noqa: E402
from controle.logica import BotaoOk, Cliques, Maestro, Segurar, Teclado, clima_mudou  # noqa: E402
from controle.mouse_tv import MouseTV  # noqa: E402

modulo_rede.log = lambda *a: None


def exemplo(**muda):
    return Config({**json.loads((RAIZ / 'config.exemplo.json').read_text(encoding='utf8')), **muda})


class TestConfig(unittest.TestCase):
    def test_modelo_vira_chamada(self):
        c = exemplo().aparelhos['TV'].botoes['cima']
        self.assertEqual(c, {'domain': 'remote', 'service': 'send_command', 'target': {'entity_id': 'remote.broadlink'},
                             'service_data': {'device': 'tv', 'command': 'canal_mais', 'delay_secs': 0}})

    def test_acao_completa_sem_modelo(self):
        c = exemplo(aparelhos=[{'opcao': 'Luz', 'botoes': {'ok': {'acao': 'light.toggle', 'alvo': 'light.sala'}}}])
        self.assertEqual(c.aparelhos['Luz'].botoes['ok']['service'], 'toggle')

    def test_erros_claros(self):
        with self.assertRaisesRegex(ValueError, 'desconhecido'):
            exemplo(aparelhos=[{'opcao': 'X', 'botoes': {'lupa': {'acao': 'a.b'}}}])
        with self.assertRaisesRegex(ValueError, 'modelo'):
            exemplo(aparelhos=[{'opcao': 'X', 'botoes': {'ok': 'OK'}}])
        with self.assertRaisesRegex(ValueError, 'mesmo nome'):
            exemplo(aparelhos=[{'opcao': 'X'}, {'opcao': 'X'}])

    def test_volta_ao_comeco(self):
        c = exemplo()
        self.assertEqual([c.proximo(o) for o in c.ordem], [*c.ordem[1:], c.ordem[0]])
        self.assertEqual(c.proximo('sumiu'), 'Computador')

    def test_apelido(self):
        self.assertEqual(apelido('Televisão (sala)'), 'televisao_sala')

    def test_yaml_tem_as_mesmas_opcoes(self):
        texto = (RAIZ / 'home-assistant' / 'controle_universal.yaml').read_text(encoding='utf8')
        for o in exemplo().ordem:
            self.assertIn(f'      - {o}\n', texto)


class TestMaestro(unittest.TestCase):
    def setUp(self):
        self.enviados, self.falas, self.mic = [], [], []
        self.m = Maestro(exemplo(), lambda c, n, r: self.enviados.append((c, n)), lambda n, e: self.falas.append(n), lambda: self.mic.append(1))
        self.m.opcao = 'TV'

    def nomes(self):
        return [n for _, n in self.enviados]

    def test_casinha_uma_vez(self):
        self.m.agir('inicio', False, 'midia', 10)
        self.m.tempo(10.3)
        self.assertEqual(self.nomes(), [])
        self.m.tempo(10.6)
        self.assertEqual(self.nomes(), ['inicio'])

    def test_casinha_duas_vezes_troca_e_fala(self):
        self.m.agir('inicio', False, 'midia', 10)
        self.m.agir('inicio', False, 'midia', 10.3)
        self.assertEqual(self.enviados[0][0]['service_data'], {'option': 'Ar-condicionado'})
        self.m.opcao = 'Ar-condicionado'
        self.m.clima['climate.ar_condicionado'] = {'modo': 'cool', 'graus': 22}
        self.m.tempo(11)
        self.assertEqual(self.falas, [['ar_condicionado', 'modo_cool', 'graus_22']])
        self.assertEqual(self.nomes(), ['trocar'])

    def test_troca_que_nao_aconteceu(self):
        for t in (10, 10.2):
            self.m.agir('inicio', False, 'midia', t)
        self.m.tempo(11)
        self.assertEqual(self.falas, [['erro']])

    def test_troca_a_partir_do_pc(self):
        self.m.opcao = 'Computador'
        for t in (10, 10.2):
            self.m.agir('inicio', False, 'midia', t)
        self.assertEqual(self.enviados[0][0]['service_data'], {'option': 'Android TV'})
        self.m.agir('cima', False, 'tecla', 12)
        self.assertEqual(self.nomes(), ['trocar'])

    def test_mesmo_toque_por_dois_caminhos(self):
        self.m.agir('volume_mais', False, 'tecla', 10)
        self.m.agir('volume_mais', False, 'midia', 10.02)
        self.assertEqual(self.nomes(), ['volume_mais'])

    def test_ok_curto_e_segurado(self):
        self.m.opcao = 'Android TV'
        self.m.agir('ok', False, 'tecla', 10)
        self.m.agir('ok_solto', False, 'tecla', 10.2)
        self.assertEqual(self.nomes(), ['ok'])
        self.m.agir('ok', False, 'tecla', 20)
        for t in (20.5, 21.1, 21.5):
            self.m.agir('ok', True, 'tecla', t)
        self.m.agir('ok_solto', False, 'tecla', 21.6)
        self.assertEqual(self.nomes(), ['ok', 'energia'])

    def test_ok_segurado_com_o_mouse_ligado(self):
        self.m.agir('ok', False, 'clique', 10)
        self.m.tempo(11.5)
        self.assertEqual(self.nomes(), [])  # nunca viu soltar: não arrisca desligar
        self.m.cliques.viu_soltar = True
        self.m.agir('ok', False, 'clique', 20)
        for t in (20.5, 21.05, 21.5):
            self.m.tempo(t)
        self.assertEqual(self.nomes(), ['energia'])

    def test_segurar_volume_e_canal(self):
        self.m.segurar.apertou('volume_mais', 10)
        for t in (10.2, 10.5, 10.55):
            self.m.tempo(t)
        self.assertEqual(self.nomes(), ['volume_mais'] * 2)
        self.m.agir('cima', False, 'tecla', 20)
        for t in (20.3, 20.6, 20.75):
            self.m.agir('cima', True, 'tecla', t)
        self.assertEqual(self.nomes()[2:], ['cima', 'cima'])

    def test_microfone_em_qualquer_aparelho(self):
        self.m.opcao = None
        self.m.agir('microfone', False, 'midia', 10)
        self.assertEqual(self.mic, [1])

    def test_so_fala_do_ar_quando_foi_o_controle(self):
        self.m.opcao, e = 'Ar-condicionado', 'climate.ar_condicionado'
        self.m.clima_novo(e, {'modo': 'cool', 'graus': 22}, {'modo': 'cool', 'graus': 23}, 100)
        self.assertEqual(self.falas, [])
        self.m.agir('cima', False, 'tecla', 200)
        self.m.clima_novo(e, {'modo': 'cool', 'graus': 23}, {'modo': 'cool', 'graus': 24}, 201)
        self.assertEqual(self.falas, [['graus_24']])


class TestPecas(unittest.TestCase):
    def test_acorda_o_emissor_so_quando_escolhido(self):
        cfg = exemplo(aparelhos=[{'opcao': 'TV', 'acordar': '192.0.2.1'}, {'opcao': 'Outro'}])
        m = Maestro(cfg, lambda *a: None, lambda *a: None)
        a = Acordado(m)
        m.opcao = 'TV'
        self.assertEqual(a.endereco(), '192.0.2.1')
        m.opcao = 'Outro'
        self.assertIsNone(a.endereco())

    def test_soltura_perdida(self):
        ok, s = BotaoOk(), Segurar()
        ok.desceu(10)
        self.assertFalse(ok.segurou(30))
        s.apertou('volume_mais', 10)
        self.assertEqual(s.repetir(11), 'volume_mais')
        self.assertIsNone(s.repetir(21))
        self.assertIsNone(s.repetir(11))

    def test_clima(self):
        self.assertEqual(clima_mudou({'modo': 'off'}, {'modo': 'fan_only', 'graus': 20}, 'ar'), ['ar', 'modo_fan_only'])
        self.assertEqual(clima_mudou({'modo': 'cool'}, {'modo': 'unavailable'}, 'ar'), [])

    def test_mouse_reparte_o_movimento(self):
        m = MouseTV('adb', 'tv')
        m.mover(300, -5)
        self.assertEqual([m.tirar()[:2] for _ in range(4)], [(127, -5), (127, 0), (46, 0), (0, 0)])

    def test_soltura_do_clique_so_pelo_gancho(self):
        c = Cliques()
        c.gancho(1, 2, 10)
        self.assertEqual(c.raw(1, True, 10.01), ('meu', 1))
        c.gancho(2, 4, 10.2)
        self.assertEqual(c.vencidos(10.4), [('meu', 2)])

    def test_avisos_do_clique_fora_de_ordem(self):
        c = Cliques()
        self.assertEqual(c.raw(1, True, 10), ('meu', 1))
        c.gancho(1, 2, 10.01)
        self.assertEqual(c.vencidos(11), [])

    def test_mouse_do_pc_recebe_o_clique_de_volta(self):
        c = Cliques()
        c.gancho(1, 2, 10)
        self.assertEqual(c.raw(1, False, 10.01), ('devolver', 2))
        c.gancho(2, 4, 10.1)
        self.assertEqual(c.vencidos(10.3), [('devolver', 4)])


class TestTeclado(unittest.TestCase):
    def setUp(self):
        self.acoes, self.letras = [], []
        self.t = Teclado(lambda n, r, o, a: self.acoes.append((n, r)))
        self.t.letra = self.letras.append

    def aperta(self, vk, do_controle, agora):
        presa = self.t.tecla(vk, True, False, agora)
        if not presa:
            self.t.veio_de(vk, True, do_controle, agora)
        self.t.tecla(vk, False, False, agora + .05)
        return presa

    def test_letras_do_controle(self):
        self.assertEqual([self.aperta(0x41, True, 10), self.aperta(0x42, True, 11)], [False, True])
        self.assertEqual(self.letras, ['A', 'B'])
        self.assertTrue(self.aperta(0x0D, True, 12))

    def test_teclado_do_pc_fica_livre(self):
        self.assertFalse(self.aperta(0x41, False, 10))
        self.assertFalse(self.aperta(0x42, False, 10.2))
        self.assertFalse(self.aperta(0x0D, False, 11))
        self.assertEqual((self.letras, self.acoes), ([], []))

    def test_tecla_que_nao_serve_nao_mexe_no_pc(self):
        self.t.letra = None  # aparelho sem teclado, como o ar-condicionado
        teclas = [0x41, 0x42, 0x74, 0x5B]  # duas letras, F5 e a tecla Windows
        self.assertEqual([self.aperta(vk, True, 10 + i) for i, vk in enumerate(teclas)], [False, True, True, True])
        self.assertEqual((self.letras, self.acoes), ([], []))
        self.assertFalse(self.aperta(0x74, False, 30))
        self.assertFalse(self.aperta(0x5B, False, 31))

    def test_ignora_teclas_de_programas(self):
        self.assertFalse(self.t.tecla(0x26, True, True, 10))


class FalsoHA(threading.Thread):
    """O mínimo do Home Assistant: aceita a ligação, confere o token e responde aos comandos."""

    def __init__(self):
        super().__init__(daemon=True)
        self.porta = socket.create_server(('127.0.0.1', 0))
        self.chamadas, self.c, self.sub = [], None, None

    def ler(self, n):
        d = b''
        while len(d) < n:
            p = self.c.recv(n - len(d))
            if not p:
                raise OSError
            d += p
        return d

    def receber(self):
        _, b = self.ler(2)
        n = b & 127
        if n == 126:
            n = struct.unpack('>H', self.ler(2))[0]
        m = self.ler(4)
        return json.loads(bytes(x ^ m[i & 3] for i, x in enumerate(self.ler(n))))

    def mandar(self, **k):
        d = json.dumps(k).encode()
        self.c.sendall(b'\x81' + (bytes([len(d)]) if len(d) < 126 else b'\x7e' + struct.pack('>H', len(d))) + d)

    def run(self):
        self.c, _ = self.porta.accept()
        pedido = b''
        while b'\r\n\r\n' not in pedido:
            pedido += self.c.recv(1)
        chave = pedido.split(b'Sec-WebSocket-Key: ')[1].split(b'\r\n')[0]
        aceite = base64.b64encode(hashlib.sha1(chave + b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest()).decode()
        self.c.sendall(f'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {aceite}\r\n\r\n'.encode())
        self.mandar(type='auth_required')
        self.mandar(type='auth_ok' if self.receber().get('access_token') == 'segredo-de-teste' else 'auth_invalid')
        try:
            while True:
                m = self.receber()
                if m['type'] == 'subscribe_entities':
                    self.sub = m['id']
                    self.mandar(id=m['id'], type='result', success=True)
                    self.mandar(id=m['id'], type='event', event={'a': {
                        'input_select.controle_universal': {'s': 'TV', 'a': {'enchimento': 'x' * 200}},
                        'climate.ar_condicionado': {'s': 'cool', 'a': {'temperature': 22}}}})
                elif m['type'] == 'call_service':
                    self.chamadas.append(m)
                    self.mandar(id=m['id'], type='result', success=True)
        except OSError:
            pass


class TestRede(unittest.TestCase):
    def espera(self, condicao):
        fim = time.monotonic() + 5
        while not condicao() and time.monotonic() < fim:
            time.sleep(.01)
        self.assertTrue(condicao())

    def test_escolha_comando_e_queda(self):
        ha, escolhas, climas = FalsoHA(), [], []
        ha.start()
        cfg = exemplo(home_assistant={'endereco': '127.0.0.1', 'porta': ha.porta.getsockname()[1]})
        r = modulo_rede.Rede(cfg, 'segredo-de-teste', escolhas.append, lambda *a: climas.append(a))
        r.start()
        self.espera(lambda: climas)
        self.assertEqual(escolhas, ['TV'])
        self.assertEqual(climas[0][2], {'modo': 'cool', 'graus': 22})
        r.enviar(cfg.aparelhos['TV'].botoes['volume_mais'], 'volume_mais', False)
        self.espera(lambda: ha.chamadas)
        self.assertEqual(ha.chamadas[0]['service_data']['command'], 'volume_mais')
        ha.mandar(id=ha.sub, type='event', event={'c': {'input_select.controle_universal': {'+': {'s': 'Computador'}}}})
        self.espera(lambda: escolhas[-1] == 'Computador')
        ha.c.shutdown(socket.SHUT_RDWR)
        self.espera(lambda: escolhas[-1] is None)
        ha.c.close()
        ha.porta.close()


if __name__ == '__main__':
    unittest.main()
