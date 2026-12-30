"""A voz falada no microfone do próprio controle, para a busca do Google na Android TV ou para um assistente neste PC.
Roda separado do resto, porque só ele precisa de programas de terceiros (requisitos-voz.txt).

python -m controle.voz parear : a TV mostra um código; digite-o aqui
python -m controle.voz        : fica ligado; cada linha recebida ("tv" ou "assistente") começa uma fala

O microfone só abre quando o botão é apertado, e nada do que é falado vai para o disco."""
import array
import asyncio
import json
import sys
import threading
import urllib.request

from .config import carregar
from .mic_bluetooth import MicBluetooth
from .registro import PASTA

PEDACO = 8192  # bytes por envio à TV; menos que isso ela completa com silêncio
SILENCIO, MAXIMO, SEM_FALA = 1.0, 12, 7  # segundos


def diz(*partes):
    print(*partes, flush=True)


def para_8k(som):
    return array.array('h', [(som[i] + som[i + 1]) // 2 for i in range(0, len(som) - 1, 2)])


def tem_som(som):
    """O adaptador USB manda silêncio perfeito quando o controle está com o microfone fechado."""
    return bool(som) and max(som) - min(som) > 20


class FimDaFala:
    """Acaba depois de um silêncio que vem depois da fala. O ruído da sala é medido no começo."""

    def __init__(self):
        self.ruido, self.falou, self.quieto, self.total = None, False, 0.0, 0.0

    def ouvir(self, som):
        dura, meio = len(som) / 8000, sum(som) / max(1, len(som))
        nivel = (sum((x - meio) ** 2 for x in som) / max(1, len(som))) ** .5
        self.total += dura
        if self.total - dura < .35:  # estalo do botão e do microfone abrindo
            return False
        self.ruido = nivel if self.ruido is None else min(self.ruido, nivel)
        if nivel > max(250, self.ruido * 2.5):
            self.falou, self.quieto = True, 0.0
        else:
            self.quieto += dura
        return self.total >= MAXIMO or (self.quieto >= SILENCIO if self.falou else self.total >= SEM_FALA)


class Captura:
    """Ouve desde o aperto por todos os caminhos e fica com o que trouxer a voz: adaptador USB, Bluetooth ou, na falta, o PC."""

    def __init__(self, bluetooth, nome_usb, reserva):
        self.bluetooth, self.nome_usb, self.com_reserva, self.abertos = bluetooth, nome_usb, reserva, []

    def _abrir(self, sd, aparelho, fila):
        def chegou(dados, *_):
            self.por(fila, array.array('h', bytes(dados)))
        try:
            s = sd.RawInputStream(device=aparelho, samplerate=16000, channels=1, dtype='int16', blocksize=1024, callback=chegou)
            s.start()
            self.abertos.append(s)
        except Exception as e:
            diz('microfone', aparelho, type(e).__name__)

    async def __aenter__(self):
        import sounddevice as sd
        laco = asyncio.get_running_loop()
        self.por = lambda fila, som: laco.call_soon_threadsafe(fila.put_nowait, som)
        self.bt, self.usb, self.pc = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        self.abrir_bluetooth()
        sd._terminate()  # sem isto, a lista de microfones fica a de quando o programa abriu
        sd._initialize()
        todos = [(i, d['name']) for i, d in enumerate(sd.query_devices()) if d['max_input_channels'] and d['hostapi'] == 0]
        usb = [i for i, nome in todos if self.nome_usb and self.nome_usb in nome]
        if usb:
            self._abrir(sd, usb[0], self.usb)
        padrao = sd.default.device[0]
        if padrao in usb:  # o Windows às vezes faz do adaptador o microfone padrão
            padrao = next((i for i, _ in todos if i and i not in usb), None)  # o 0 é o "mapeador", que só repete o padrão
        if self.com_reserva and padrao is not None:
            self._abrir(sd, padrao, self.pc)
        return self

    async def __aexit__(self, *_):
        self.bluetooth.fechar()
        for s in self.abertos:
            s.abort()
            s.close()

    def abrir_bluetooth(self):
        self.bluetooth.abrir(lambda som: self.por(self.bt, som))

    async def _espera_usb(self, prazo):
        """(caminho, começo do som) do primeiro que falar."""
        laco, veio = asyncio.get_running_loop(), array.array('h')
        fim = laco.time() + prazo
        while laco.time() < fim:
            if not self.bt.empty():
                return 'Bluetooth', array.array('h')
            while not self.usb.empty():
                veio += self.usb.get_nowait()
            if tem_som(veio):
                return 'USB', veio
            await asyncio.sleep(.02)
        return None, array.array('h')

    def fila(self, caminho):
        return {'Bluetooth': self.bt, 'USB': self.usb}.get(caminho, self.pc)

    async def escolher(self, prazo=1.2):
        caminho, comeco = await self._espera_usb(prazo)
        return caminho or ('PC' if self.com_reserva else None), comeco

    async def continuar(self, prazo=1.2):
        """Ainda há som do controle? No Bluetooth dá para abrir de novo; no adaptador, só o próprio controle abre o microfone."""
        for fila in (self.bt, self.usb):
            while not fila.empty():
                fila.get_nowait()  # o que foi dito enquanto a resposta tocava não conta
        self.abrir_bluetooth()
        return await self._espera_usb(prazo)


async def frase(fila, resto):
    """Junta o som até a pessoa parar de falar."""
    fim, junto = FimDaFala(), array.array('h')
    while True:
        while len(resto) >= 2048:
            parte, resto = resto[:2048], resto[2048:]
            junto += parte
            if fim.ouvir(para_8k(parte)):
                return fim.falou, junto
        try:
            resto = resto + await asyncio.wait_for(fila.get(), 2)
        except asyncio.TimeoutError:  # o controle parou de mandar: usa o que veio
            return fim.falou, junto


def controle_da_tv(endereco):
    from androidtvremote2 import AndroidTVRemote
    return AndroidTVRemote('Controle Universal', str(PASTA / 'tv_cert.pem'), str(PASTA / 'tv_chave.pem'), endereco, enable_ime=False, enable_voice=True)


async def falar_na_tv(tv, captura):
    async with captura as c:
        try:
            voz = await tv.start_voice(2.5)
        except asyncio.TimeoutError:
            voz = await tv.start_voice(4)  # a TV ainda respondia à fala anterior
        async with voz:
            caminho, comeco = await c.escolher()
            diz('TV ouvindo por', caminho)
            falou, som = await frase(c.fila(caminho), comeco)
            if falou:  # a frase vai inteira: aos pedaços, no ritmo da fala, o Google da TV não reconheceu nada
                dados = para_8k(som).tobytes() + bytes(8000)
                dados += bytes(-len(dados) % PEDACO)
                for i in range(0, len(dados), 2 * PEDACO):
                    voz.send_chunk(dados[i:i + 2 * PEDACO])
    diz('fim', 'com fala' if falou else 'sem fala')


class Assistente:
    """Um assistente de voz neste PC. O que ele precisa responder está em docs/configurar.md."""

    def __init__(self, url):
        self.url = url

    def _posta(self, resto, dados=b''):
        pedido = urllib.request.Request(self.url + resto, dados, {'Content-Type': 'application/octet-stream'}, method='POST')
        with urllib.request.urlopen(pedido, timeout=8) as r:
            return json.loads(r.read() or b'{}')

    def _pergunta(self, visto):
        with urllib.request.urlopen(f'{self.url}/continua?visto={visto}', timeout=25) as r:
            return json.loads(r.read())

    async def chamar(self, com_som):
        return await asyncio.to_thread(self._posta, '?microfone=true' if com_som else '')

    async def entregar(self, som):
        return await asyncio.to_thread(self._posta, '/som?rate=16000', som)

    async def espera_resposta(self, visto, apertou, limite=60):
        """Segundos que ele espera a continuação; 0 se a conversa acabou, demorou demais ou o botão foi apertado de novo."""
        laco = asyncio.get_running_loop()
        fim = laco.time() + limite
        while laco.time() < fim:
            t = asyncio.create_task(asyncio.to_thread(self._pergunta, visto))
            while not t.done():
                if apertou() or laco.time() >= fim:
                    t.add_done_callback(lambda x: x.cancelled() or x.exception())
                    return 0
                await asyncio.wait({t}, timeout=.1)
            r = t.result()
            if r['resposta'] != visto:
                return r['segundos']
        return 0


async def falar_com_assistente(assistente, captura, apertou=lambda: False, limpar=lambda: None):
    """Sem som do controle, o assistente ouve pelo microfone dele, como em um aperto comum.
    Se ele perguntar algo, a resposta também vem do controle, sem novo aperto."""
    async with captura as c:
        caminho, comeco = await c.escolher()
        r = await assistente.chamar(bool(caminho))
        if not r.get('ok') or not caminho:
            diz('assistente:', r.get('motivo') or 'ouvindo pelo microfone dele')
            limpar()
            return
        for _ in range(6):
            diz('assistente ouvindo por', caminho)
            falou, som = await frase(c.fila(caminho), comeco)
            limpar()
            c.bluetooth.fechar()
            r = await assistente.entregar(som.tobytes() if falou else b'')
            if not falou or 'resposta' not in r or not await assistente.espera_resposta(r['resposta'], apertou):
                return
            caminho, comeco = await c.continuar()
            if not caminho:
                diz('o controle fechou o microfone: a continuação fica com o assistente')
                return
            if not (await assistente.chamar(True)).get('ok'):
                return


async def parear(endereco):
    from androidtvremote2 import InvalidAuth
    tv = controle_da_tv(endereco)
    await tv.async_generate_cert_if_missing()
    await tv.async_start_pairing()
    codigo = await asyncio.to_thread(input, 'Código que apareceu na TV: ')
    try:
        await tv.async_finish_pairing(codigo.strip())
        diz('pareado')
    except InvalidAuth:
        diz('código recusado: rode de novo')


async def ficar(cfg):
    laco, pedidos, erros = asyncio.get_running_loop(), asyncio.Queue(), set()

    def ler():
        for linha in sys.stdin:
            laco.call_soon_threadsafe(pedidos.put_nowait, linha.strip())
        laco.call_soon_threadsafe(pedidos.put_nowait, None)

    def uma_vez(texto):
        if texto not in erros:
            erros.add(texto)
            diz(texto)

    def limpar():
        """Apertos durante a fala não abrem outra."""
        while not pedidos.empty():
            if pedidos.get_nowait() is None:
                pedidos.put_nowait(None)
                return

    bluetooth = MicBluetooth(uma_vez)
    tv = controle_da_tv(cfg.voz['android_tv']) if cfg.voz.get('android_tv') else None
    assistente = Assistente(cfg.microfone_url) if cfg.microfone_url else None

    async def manter_microfone():  # o controle dorme; quando acorda, o microfone volta a ficar pronto
        while True:
            await asyncio.to_thread(bluetooth.preparar)
            await asyncio.sleep(15)

    async def ligar_tv():
        from androidtvremote2 import InvalidAuth
        while True:
            try:
                await tv.async_connect()
                tv.keep_reconnecting()
                diz('TV pronta' if tv.is_voice_enabled else 'esta TV não aceita voz')
                return
            except InvalidAuth:
                diz('falta parear com a TV: python -m controle.voz parear')
                return
            except Exception as e:
                uma_vez(f'TV: {type(e).__name__}')
                await asyncio.sleep(15)

    threading.Thread(target=ler, daemon=True).start()
    fundo = [asyncio.create_task(manter_microfone())] + ([asyncio.create_task(ligar_tv())] if tv else [])
    while True:
        pedido = await pedidos.get()
        if pedido is None:
            for t in fundo:
                t.cancel()
            return
        try:
            captura = Captura(bluetooth, cfg.voz.get('microfone_usb'), pedido == 'tv')
            if pedido == 'tv' and tv:
                await falar_na_tv(tv, captura)
                limpar()
            elif pedido == 'assistente' and assistente:
                await falar_com_assistente(assistente, captura, lambda: not pedidos.empty(), limpar)
        except Exception as e:
            diz('erro', type(e).__name__, e)
            limpar()


if __name__ == '__main__':
    config = carregar(PASTA)
    if not config.voz:
        raise SystemExit('falta "voz" no config.json')
    asyncio.run(parear(config.voz['android_tv']) if sys.argv[1:] == ['parear'] else ficar(config))
