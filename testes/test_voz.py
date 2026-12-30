"""Voz, teclas pela rede e volume. Nada toca, grava ou sai deste PC."""
import array
import asyncio
import math
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / 'testes'))
from controle import mic_bluetooth, teclas_adb, voz  # noqa: E402
from controle.digitar import USOS, digitar  # noqa: E402
from controle.logica import LETRAS, Maestro, Volume  # noqa: E402
from controle.mouse_tv import MouseTV  # noqa: E402
from controle.rede import Rede  # noqa: E402
from test_controle import exemplo  # noqa: E402

voz.diz = teclas_adb.log = lambda *a: None


def tom(segundos, altura):
    return array.array('h', [int(altura * math.sin(i * .2)) for i in range(int(16000 * segundos))])


FALA = tom(.5, 30) + tom(1, 3000) + tom(1.4, 30)


class TestVolume(unittest.TestCase):
    def test_barra_o_do_controle_e_deixa_o_do_pc(self):
        v = Volume()
        self.assertIsNone(v.apertou('volume_mais', 1))
        self.assertTrue(v.gancho(0xAF, True, 0, 1.01))
        v.soltou(5)
        self.assertTrue(v.gancho(0xAF, False, 0, 5.1))
        self.assertFalse(v.gancho(0xAF, True, 0, 7))

    def test_desfaz_a_que_passou_antes(self):
        v = Volume()
        self.assertFalse(v.gancho(0xAE, True, 0, 1))
        self.assertEqual(v.apertou('volume_menos', 1.05), 0xAF)
        self.assertFalse(v.gancho(0xAF, True, Volume.MARCA, 1.06))
        self.assertIsNone(v.apertou('volume_menos', 1.07))


@unittest.skipUnless(sys.platform == 'win32', 'só no Windows')
class TestCasinhaNoPC(unittest.TestCase):
    """Casinha, pesquisa, e-mail e calculadora abrem programas: o gancho precisa barrar antes."""

    def passa(self, vk, aparelho, injetada=True, **controle):
        import ctypes as C

        from controle import windows
        e = object.__new__(windows.Entrada)
        e.cfg = mock.Mock(casinha_no_pc=controle.get('casinha_no_pc', False))
        e.maestro, e.teclado, e.volume = mock.Mock(aparelho=aparelho), mock.Mock(**{'tecla.return_value': False}), Volume()
        e.u = mock.Mock(**{'CallNextHookEx.return_value': 0})
        k = windows.KBDLL(vk, 0, 0x10 if injetada else 0, 0, 0)
        return e._gancho_tecla(0, 0x100, C.addressof(k)) == 0

    def test_com_outro_aparelho(self):
        self.assertEqual([vk for vk in (0xA6, 0xAA, 0xAC, 0xB4, 0xB7) if self.passa(vk, mock.Mock())], [])
        self.assertTrue(self.passa(0x41, mock.Mock()))

    def test_com_o_pc_escolhido(self):
        self.assertFalse(self.passa(0xAC, None))
        self.assertFalse(self.passa(0xAA, None, injetada=False))
        self.assertTrue(self.passa(0xAC, None, casinha_no_pc=True))
        self.assertEqual([vk for vk in (0x41, 0x0D, 0xA6, 0xAF, 0xB7) if not self.passa(vk, None)], [])


class TestOkPausa(unittest.TestCase):
    def maestro(self, **adb):
        foi = []
        c = exemplo(ordem=None)
        a = c.aparelhos['Android TV']
        a.ok_pausa = adb.get('ok_pausa')
        m = Maestro(c, lambda c, n, r: foi.append(n), lambda *a: None)
        m.opcao = 'Android TV'
        return m, foi

    def ok(self, m, t):
        m.agir('ok', False, 'tecla', t)
        m.agir('ok_solto', False, 'tecla', t + .05)

    def test_so_quando_o_menu_ja_sumiu(self):
        m, foi = self.maestro(ok_pausa='com.stremio.one')
        self.ok(m, 100)
        self.ok(m, 101)  # continua o filme
        m.agir('direita', False, 'tecla', 110)
        self.ok(m, 112)  # escolhe no menu
        m.agir('volume_mais', False, 'midia', 130)
        self.ok(m, 131)  # volume não abre o menu
        m.pausa.menu(140)  # não havia filme
        self.ok(m, 141)
        self.assertEqual(foi, ['ok_pausa', 'ok_pausa', 'direita', 'ok', 'volume_mais', 'ok_pausa', 'ok'])

    def test_desligado_nada_muda(self):
        m, foi = self.maestro()
        self.ok(m, 100)
        self.assertEqual(foi, ['ok'])

    def test_config(self):
        def com(pacote):
            return exemplo(ordem=None, aparelhos=[{'opcao': 'X', 'teclas_adb': {'adb': 'a', 'endereco': 'b', 'ok_pausa': pacote}}])
        self.assertEqual(com('com.stremio.one').aparelhos['X'].ok_pausa, 'com.stremio.one')
        with self.assertRaisesRegex(ValueError, 'ok_pausa'):
            com('com.x; reboot')

    def test_pergunta_ao_aparelho(self):
        t = teclas_adb.TeclasADB('adb', 'aparelho', 'Projetor', 'com.stremio.one')
        self.assertFalse(t.tem_filme(.02))

        def responde(f):
            t.pronto, t.olho = True, mock.Mock(**{'poll.return_value': None})
            t.olho.stdin.write.side_effect = lambda b: [t.respostas.put(r) for r in f(int(b))]
            return t.tem_filme(.05)
        self.assertTrue(responde(lambda n: [f'{n} 1\n']))
        self.assertFalse(responde(lambda n: [f'{n} 0\n']))
        self.assertFalse(responde(lambda n: []))
        self.assertFalse(responde(lambda n: [f'{n - 1} 1\n', f'{n} 0\n']))  # resposta atrasada não vale


class TestConfigNova(unittest.TestCase):
    def test_ordem(self):
        o = ['TV', 'Android TV', 'Ar-condicionado', 'Computador']
        self.assertEqual(exemplo(ordem=o).proximo('Computador'), 'TV')
        with self.assertRaisesRegex(ValueError, 'ordem'):
            exemplo(ordem=o[:3])

    def test_voz_sem_endereco(self):
        with self.assertRaisesRegex(ValueError, 'android_tv'):
            exemplo(aparelhos=[{'opcao': 'X', 'voz': True}])


class TestDigitar(unittest.TestCase):
    def test_letra_com_shift_e_solta(self):
        foi = []
        self.assertTrue(digitar(lambda **k: foi.append((k['id'], k['report'])), 'A', True))
        self.assertEqual(foi, [(2, [2, 0, 4]), (2, [0, 0, 0])])

    def test_todas_as_letras_tem_tecla(self):
        self.assertEqual(set(LETRAS.values()) - set(USOS), {'BACK'})  # Esc é o voltar

    def test_mouse_e_botoes_digitam(self):
        for x in (MouseTV('adb', 'tv'), teclas_adb.TeclasADB('adb', 'tv', 'TV')):
            self.assertFalse(x.letra('A'))
            x.p, x.pronto = mock.Mock(**{'poll.return_value': None}), True
            self.assertTrue(x.letra('A'))
            self.assertIn(b'"id": 2', x.p.stdin.write.call_args.args[0])

    def test_enter_depois_de_letras_pesquisa(self):
        foi = []
        m = Maestro(exemplo(), lambda c, n, r: foi.append(c.get('tecla', n)), lambda *a: None)
        m.opcao = 'Android TV'

        def ok(t):
            m.agir('ok', False, 'tecla', t)
            m.agir('ok_solto', False, 'tecla', t + .05)
        t = teclas_adb.time.monotonic()
        ok(t)
        m.letra('G')
        ok(t + 1)
        ok(t + 2)
        m.agir('baixo', False, 'tecla', t + 3)
        ok(t + 4)
        self.assertEqual(foi, ['ok', 'G', 'ENTER', 'ENTER', 'baixo', 'ok'])


class TestTeclasADB(unittest.TestCase):
    def test_aperta_e_solta(self):
        t = teclas_adb.TeclasADB('adb', 'aparelho', 'Projetor')
        self.assertFalse(t.tecla('ok'))  # ainda não ligou: vai pelo Home Assistant
        t.p, t.pronto = mock.Mock(**{'poll.return_value': None}), True
        self.assertTrue(t.tecla('voltar'))
        mandou = b''.join(c.args[0] for c in t.p.stdin.write.call_args_list).decode()
        self.assertIn('"report": [36, 2]', mandou)
        self.assertIn('"report": [0, 0]', mandou)
        self.assertFalse(t.tecla('energia'))
        t.p.stdin.write.side_effect = OSError
        self.assertFalse(t.tecla('ok'))
        self.assertFalse(t.pronto)

    def test_espera_o_aparelho_criar_o_controle(self):
        t, vezes = teclas_adb.TeclasADB('adb', 'aparelho', 'Projetor'), []

        def adb(*args):
            if 'get-state' in args:
                return 'device\n'
            if 'shell' in args:
                vezes.append(1)
                return teclas_adb.NOME if len(vezes) == 3 else 'outro'
            return ''
        t._adb = adb
        with mock.patch.object(teclas_adb.subprocess, 'Popen', return_value=mock.Mock(**{'poll.return_value': None})), \
                mock.patch.object(teclas_adb.time, 'sleep'):
            t._abrir()
        self.assertTrue(t.pronto)
        self.assertEqual(len(vezes), 3)

    def test_o_que_foi_pela_rede_nao_vai_ao_home_assistant(self):
        foi = []
        r = Rede(exemplo(), 't', None, None, lambda c, n: foi.append(n) or n == 'ok')
        r.s, comandos = object(), []
        r._comando = lambda **k: comandos.append(k) or len(comandos)
        r.enviar({'service': 'a'}, 'ok', False)
        r.enviar({'service': 'b'}, 'mudo', False)
        for _ in range(200):
            if comandos:
                break
            voz.threading.Event().wait(.01)
        self.assertEqual((foi, [c['service'] for c in comandos]), (['ok', 'mudo'], ['b']))


class TestMicrofoneBluetooth(unittest.TestCase):
    def codificar(self, som):
        valor, passo, meios = 0, 0, []
        for s in som:
            p, d = mic_bluetooth.PASSOS[passo], s - valor
            n, d = (8, -d) if d < 0 else (0, d)
            soma = p >> 3
            for bit, parte in ((4, p), (2, p >> 1), (1, p >> 2)):
                if d >= parte:
                    n, d, soma = n | bit, d - parte, soma + parte
            valor = max(-32768, min(32767, valor - soma if n & 8 else valor + soma))
            passo = max(0, min(88, passo + mic_bluetooth.MUDA[n & 7]))
            meios.append(n)
        return bytes([0, 1, 0, 0, 0, 0]) + bytes(meios[i] << 4 | meios[i + 1] for i in range(0, len(meios), 2))

    def test_ida_e_volta(self):
        som = tom(.1, 3000)
        volta = mic_bluetooth.decodificar(self.codificar(som))
        self.assertEqual(len(volta), len(som))
        self.assertLess(max(abs(a - b) for a, b in zip(som[200:], volta[200:])), 900)


class FalsoBluetooth:
    def __init__(self, sons=()):
        self.sons, self.passos = list(sons), []

    def abrir(self, dar):
        self.passos.append('abre')
        if self.sons:
            som = self.sons.pop(0)
            for i in range(0, len(som), 256):
                dar(som[i:i + 256])

    def fechar(self):
        self.passos.append('fecha')


class FalsoAssistente(voz.Assistente):
    def __init__(self, respostas=(), ok=True):
        super().__init__('')
        self.respostas, self.ok, self.n, self.passos = list(respostas), ok, 0, []

    async def chamar(self, com_som):
        self.passos.append('chama com som' if com_som else 'chama')
        return {'ok': self.ok}

    async def entregar(self, som):
        self.passos.append('fala' if som else 'vazio')
        return {'ok': True, 'resposta': self.n}

    def _pergunta(self, visto):
        if self.respostas:
            self.n += 1
            return {'resposta': self.n, 'segundos': self.respostas.pop(0)}
        voz.threading.Event().wait(.3)
        return {'resposta': visto, 'segundos': 0}


def placa_de_som(sons, padrao=1):
    """Um sounddevice de mentira: aparelho 1 é o microfone do PC e o 2 é o adaptador."""
    abertos = []

    class Fluxo:
        def __init__(self, device, callback, **_):
            self.device, self.callback = device, callback
            abertos.append(device)

        def start(self):
            som = sons.get(self.device, array.array('h'))
            for i in range(0, len(som), 1024):
                self.callback(som[i:i + 1024].tobytes(), 0, 0, 0)

        def abort(self):
            abertos.remove(self.device)

        def close(self):
            pass
    nomes = [{'name': n, 'max_input_channels': 1, 'hostapi': 0} for n in ('Mapeador', 'Do PC', 'Microfone (Mic Device)')]
    sd = types.SimpleNamespace(RawInputStream=Fluxo, _terminate=lambda: 0, _initialize=lambda: 0, query_devices=lambda: nomes,
                               default=types.SimpleNamespace(device=[padrao, 0]))
    return mock.patch.dict(sys.modules, sounddevice=sd), abertos


class TestAssistente(unittest.TestCase):
    def conversa(self, assistente, bluetooth, sons=None, apertou=False):
        troca, abertos = placa_de_som(sons or {})
        with troca:
            asyncio.run(voz.falar_com_assistente(assistente, voz.Captura(bluetooth, 'Mic Device', False), lambda: apertou))
        self.assertEqual(abertos, [])  # nenhum microfone esquecido aberto
        self.assertEqual(bluetooth.passos[-1], 'fecha')
        return assistente.passos

    def test_fala_unica(self):
        self.assertEqual(self.conversa(FalsoAssistente([0]), FalsoBluetooth([FALA])), ['chama com som', 'fala'])

    def test_pergunta_continua_pelo_controle(self):
        b = FalsoBluetooth([FALA, FALA])
        self.assertEqual(self.conversa(FalsoAssistente([20, 0]), b), ['chama com som', 'fala'] * 2)
        self.assertEqual(b.passos[:3], ['abre', 'fecha', 'abre'])

    def test_adaptador_que_fechou_o_microfone(self):
        self.assertEqual(self.conversa(FalsoAssistente([20]), FalsoBluetooth(), {2: FALA}), ['chama com som', 'fala'])

    def test_controle_mudo(self):
        self.assertEqual(self.conversa(FalsoAssistente(), FalsoBluetooth(), {2: tom(1, 0), 1: FALA}), ['chama'])

    def test_ninguem_falou(self):
        self.assertEqual(self.conversa(FalsoAssistente(), FalsoBluetooth([tom(9, 30)])), ['chama com som', 'vazio'])

    def test_escuta_desligada_e_novo_aperto(self):
        self.assertEqual(self.conversa(FalsoAssistente(ok=False), FalsoBluetooth([FALA])), ['chama com som'])
        self.assertEqual(self.conversa(FalsoAssistente(), FalsoBluetooth([FALA]), apertou=True), ['chama com som', 'fala'])


class FalsaTV:
    def __init__(self):
        self.som = b''

    async def start_voice(self, _):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    def send_chunk(self, dados):
        self.som += dados


class TestTV(unittest.TestCase):
    def test_a_frase_vai_inteira_de_qualquer_microfone(self):
        for nome, sons, bt, padrao in (('adaptador', {2: FALA}, [], 1), ('reserva', {1: FALA}, [], 1), ('Bluetooth', {}, [FALA], 1),
                                       ('adaptador virou o padrão', {1: FALA}, [], 2)):
            with self.subTest(nome):
                tv, (troca, abertos) = FalsaTV(), placa_de_som(sons, padrao)
                with troca:
                    asyncio.run(voz.falar_na_tv(tv, voz.Captura(FalsoBluetooth(bt), 'Mic Device', True)))
                self.assertGreater(len(tv.som), 30000)
                self.assertEqual(len(tv.som) % voz.PEDACO, 0)
                self.assertEqual(abertos, [])


if __name__ == '__main__':
    unittest.main()
