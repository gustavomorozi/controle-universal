"""Botões pela rede para um aparelho com Android e depuração ligada, como muitos projetores.
O comando `hid` do Android cria um controle remoto virtual lá dentro. Nada é instalado no aparelho.
A ligação fica aberta enquanto ele está escolhido: abrir uma a cada toque custaria uns 0,3 segundo."""
import json
import queue
import subprocess
import threading
import time

from .digitar import digitar, registrar
from .registro import log

SEM_JANELA = 0x08000000
NOME = 'Controle Universal'
# botão -> uso HID da página de mídia (0x0C)
USOS = {'cima': 0x42, 'baixo': 0x43, 'esquerda': 0x44, 'direita': 0x45, 'ok': 0x41, 'voltar': 0x224, 'inicio': 0x223, 'menu': 0x40,
        'volume_mais': 0xE9, 'volume_menos': 0xEA, 'mudo': 0xE2, 'pausar': 0xCD}
# descritor HID de um controle remoto: um uso de mídia por vez, em 16 bits
DESCRITOR = [5, 0x0C, 9, 1, 0xA1, 1, 0x15, 0, 0x26, 0xFF, 3, 0x19, 0, 0x2A, 0xFF, 3, 0x75, 16, 0x95, 1, 0x81, 0, 0xC0]
# Fica rodando no aparelho, à espera: a cada número recebido responde "número 1" se o aplicativo está na frente e com vídeo aberto,
# tocando ou pausado. Só lê arquivos do sistema. O vdec existe nos chips Amlogic; nos outros a resposta é sempre 0.
TEM_FILME = '''while read x; do c=; [ -n "$P" ] && read c < /proc/$P/cmdline; case "$c" in APP*) ;; *) P=$(pidof APP);; esac
r=0; if [ -n "$P" ]; then o=9; read o < /proc/$P/oom_score_adj; if [ "$o" = 0 ]; then while read l; do case "$l" in *"frame width"*) r=1;; esac
done < /sys/class/vdec/vdec_status; fi; fi; echo "$x $r"; done 2>/dev/null'''
LISTAR = 'for e in /dev/input/event*; do getevent -p $e | grep name; done'


class TeclasADB(threading.Thread):
    def __init__(self, adb, endereco, nome, ok_pausa=None):
        super().__init__(daemon=True)
        self.adb, self.endereco, self.nome = adb, endereco, nome
        self.p, self.pronto, self.querer, self.ultimo = None, False, False, ''
        self.trava, self.acorda = threading.Lock(), threading.Event()
        self.ok_pausa, self.olho, self.respostas, self.pergunta = ok_pausa, None, queue.Queue(), 0

    def escolher(self, sim):
        self.querer = sim
        self.acorda.set()

    def tecla(self, botao):
        """True se foi pela rede. False: quem chamou usa a ação do Home Assistant."""
        uso = USOS.get(botao)
        if uso is None:
            return False
        with self.trava:
            if self.pronto and self.p.poll() is None:
                try:
                    self._manda(command='report', report=[uso & 255, uso >> 8])
                    time.sleep(.008)
                    self._manda(command='report', report=[0, 0])
                    return True
                except OSError:
                    pass
            self.pronto = False
        self.acorda.set()
        return False

    def letra(self, tecla, shift=False):
        with self.trava:
            if not self.pronto or self.p.poll() is not None:
                return False
            try:
                return digitar(self._manda, tecla, shift)
            except OSError:
                self.pronto = False
        self.acorda.set()
        return False

    def tem_filme(self, prazo=.8):
        """True se há filme na tela. Sem resposta a tempo é False: o OK segue como OK comum."""
        try:
            if not self.pronto or not self.olho or self.olho.poll() is not None:
                return False
            self.pergunta += 1
            fim = time.monotonic() + prazo
            self.olho.stdin.write(f'{self.pergunta}\n'.encode())
            self.olho.stdin.flush()
            while True:
                r = self.respostas.get(timeout=max(.001, fim - time.monotonic())).split()
                if r[:1] == [str(self.pergunta)]:  # as atrasadas, de perguntas anteriores, são puladas
                    return r[1:] == ['1']
        except (OSError, ValueError, AttributeError, queue.Empty):
            return False

    def _vigiar(self):
        self.olho = p = subprocess.Popen([self.adb, '-s', self.endereco, 'shell', TEM_FILME.replace('APP', self.ok_pausa)],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA)
        threading.Thread(target=lambda: [self.respostas.put(x.decode(errors='ignore')) for x in p.stdout], daemon=True).start()

    def _manda(self, **k):
        self.p.stdin.write((json.dumps({'id': 1, **k}) + '\n').encode())
        self.p.stdin.flush()

    def _adb(self, *args):
        return subprocess.run([self.adb, *args], timeout=8, creationflags=SEM_JANELA, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors='ignore')

    def _abrir(self):
        self._adb('connect', self.endereco)
        if self._adb('-s', self.endereco, 'get-state').strip() != 'device':
            raise OSError('fora da rede, ou falta aceitar este PC na tela dele')
        self.p = subprocess.Popen([self.adb, '-s', self.endereco, 'shell', 'hid', '-'], stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA)
        self._manda(command='register', name=NOME, vid=0x1234, pid=0x5679, bus='bluetooth', descriptor=DESCRITOR)
        registrar(self._manda)
        for _ in range(12):  # o aparelho leva uns 2 segundos para criar o controle; antes disso os toques se perdem
            if self.p.poll() is not None:
                raise OSError('o aparelho não aceitou o controle')
            if NOME in self._adb('-s', self.endereco, 'shell', LISTAR):
                break
            time.sleep(.4)
        else:
            raise OSError('o aparelho não criou o controle')
        if self.ok_pausa:
            self._vigiar()
        self.pronto = True
        self._diz('comandos pela rede')

    def _diz(self, texto):
        if texto != self.ultimo:
            self.ultimo = texto
            log(f'{self.nome}:', texto)

    def _fechar(self):
        self.pronto = False
        for p in (self.olho, self.p):
            if p:
                try:
                    p.stdin.close()
                    p.wait(2)
                except Exception:
                    p.kill()
        self.olho = self.p = None

    def run(self):
        while True:
            espera = 5
            try:
                if not self.querer:
                    self._fechar()
                    espera = None
                elif not self.pronto or self.p.poll() is not None:
                    self._fechar()
                    self._abrir()
            except Exception as e:
                self._fechar()
                self._diz(f'pelo Home Assistant ({type(e).__name__} {e})')
                espera = 20
            self.acorda.wait(espera)
            self.acorda.clear()
