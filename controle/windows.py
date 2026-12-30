"""A parte do Windows. Dois mecanismos juntos, porque nenhum basta sozinho:
- gancho de baixo nível: consegue BLOQUEAR a tecla, mas não diz de qual teclado ela veio;
- Raw Input: diz de qual aparelho veio, mas não bloqueia. Uma tecla bloqueada nem chega nele; um clique, sim.
Os botões de mídia (casinha, voltar, volume, microfone) são lidos pelo Raw Input HID, página 0x0C."""
import ctypes as C
import ctypes.wintypes as W
import struct
import time

from .logica import ABRE_PROGRAMA, CASINHA_E_PESQUISA, Volume
from .registro import log

LR = C.c_ssize_t
WM_INPUT, WM_TIMER, WM_ESCOLHA = 0xFF, 0x113, 0x8001
WNDPROC = C.WINFUNCTYPE(LR, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
HOOKPROC = C.WINFUNCTYPE(LR, C.c_int, W.WPARAM, W.LPARAM)
# mensagem do mouse -> (bit no Raw Input, código para devolver o clique ao PC)
CLIQUES = {0x201: (1, 2), 0x202: (2, 4), 0x204: (4, 8), 0x205: (8, 16), 0x207: (16, 32), 0x208: (32, 64)}


class WNDCLASS(C.Structure):
    _fields_ = [('style', W.UINT), ('proc', WNDPROC), ('extra1', C.c_int), ('extra2', C.c_int), ('inst', W.HINSTANCE), ('icone', W.HANDLE),
                ('cursor', W.HANDLE), ('fundo', W.HANDLE), ('menu', W.LPCWSTR), ('nome', W.LPCWSTR)]


class RAWINPUTDEVICE(C.Structure):
    _fields_ = [('pagina', W.USHORT), ('uso', W.USHORT), ('flags', W.DWORD), ('janela', W.HWND)]


class RAWINPUTHEADER(C.Structure):
    _fields_ = [('tipo', W.DWORD), ('tamanho', W.DWORD), ('aparelho', W.HANDLE), ('wparam', W.WPARAM)]


class KBDLL(C.Structure):
    _fields_ = [('vk', W.DWORD), ('sc', W.DWORD), ('flags', W.DWORD), ('hora', W.DWORD), ('extra', C.c_size_t)]


class MSLL(C.Structure):
    _fields_ = [('x', W.LONG), ('y', W.LONG), ('dados', W.DWORD), ('flags', W.DWORD), ('hora', W.DWORD), ('extra', C.c_size_t)]


class MOUSEINPUT(C.Structure):
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('dados', W.DWORD), ('flags', W.DWORD), ('hora', W.DWORD), ('extra', C.c_size_t)]


class INPUT(C.Structure):
    _fields_ = [('tipo', W.DWORD), ('mi', MOUSEINPUT)]


def bibliotecas():
    u, k = C.WinDLL('user32', use_last_error=True), C.WinDLL('kernel32', use_last_error=True)
    u.DefWindowProcW.argtypes, u.DefWindowProcW.restype = [W.HWND, W.UINT, W.WPARAM, W.LPARAM], LR
    u.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[C.c_int] * 4, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
    u.CreateWindowExW.restype = W.HWND
    u.SetWindowsHookExW.argtypes, u.SetWindowsHookExW.restype = [C.c_int, HOOKPROC, W.HINSTANCE, W.DWORD], W.HHOOK
    u.CallNextHookEx.argtypes, u.CallNextHookEx.restype = [W.HHOOK, C.c_int, W.WPARAM, W.LPARAM], LR
    u.keybd_event.argtypes, u.keybd_event.restype = [C.c_ubyte, C.c_ubyte, W.DWORD, C.c_size_t], None
    u.UnhookWindowsHookEx.argtypes = [W.HHOOK]
    u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    u.SetTimer.argtypes = [W.HWND, C.c_size_t, W.UINT, W.LPVOID]
    u.GetRawInputData.argtypes = [W.LPARAM, W.UINT, W.LPVOID, C.POINTER(W.UINT), W.UINT]
    u.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, W.LPVOID, C.POINTER(W.UINT)]
    k.GetModuleHandleW.argtypes, k.GetModuleHandleW.restype = [W.LPCWSTR], W.HMODULE
    return u, k


def nome_do_aparelho(u, aparelho):
    n = W.UINT(0)
    u.GetRawInputDeviceInfoW(aparelho, 0x20000007, None, C.byref(n))
    if not n.value:
        return ''
    b = C.create_unicode_buffer(n.value + 1)
    u.GetRawInputDeviceInfoW(aparelho, 0x20000007, b, C.byref(n))
    return b.value.upper()


def ler_raw(u, lparam):
    """(cabeçalho, corpo) de uma mensagem WM_INPUT."""
    n = W.UINT(0)
    u.GetRawInputData(lparam, 0x10000003, None, C.byref(n), C.sizeof(RAWINPUTHEADER))
    b = C.create_string_buffer(n.value)
    u.GetRawInputData(lparam, 0x10000003, b, C.byref(n), C.sizeof(RAWINPUTHEADER))
    return RAWINPUTHEADER.from_buffer(b), b.raw[C.sizeof(RAWINPUTHEADER):]


def codigo_midia(corpo):
    """Código do botão num relatório da página 0x0C (0 = soltou)."""
    tamanho = int.from_bytes(corpo[0:4], 'little')
    return int.from_bytes(corpo[9:8 + tamanho][:2], 'little')


class Entrada:
    """Escuta o controle e entrega os toques ao Maestro."""

    def __init__(self, cfg, maestro, teclado, mouse=None):
        self.cfg, self.maestro, self.teclado, self.mouse = cfg, maestro, teclado, mouse
        maestro.shift = lambda: bool(u.GetAsyncKeyState(0x10) & 0x8000)
        self.u, self.k = bibliotecas()
        self.k.CreateMutexW(None, False, 'ControleUniversalHA')
        if C.get_last_error() == 183:
            raise SystemExit('já está rodando')
        self.nomes, self.gancho_t, self.gancho_m, self.novos, self.cliques = {}, None, None, set(), maestro.cliques
        self.mexeu, self.volume = -9.0, Volume()
        # o Windows guarda só o endereço destas funções: precisam continuar vivas
        self._proc, self._gt, self._gm = WNDPROC(self._janela), HOOKPROC(self._gancho_tecla), HOOKPROC(self._gancho_mouse)
        self.inst = self.k.GetModuleHandleW(None)
        c = WNDCLASS()
        c.proc, c.inst, c.nome = self._proc, self.inst, 'ControleUniversalHA'
        self.u.RegisterClassW(C.byref(c))
        self.hw = self.u.CreateWindowExW(0, c.nome, 'Controle universal', 0, 0, 0, 0, 0, None, None, self.inst, None)

    def escolha_mudou(self):
        """Pode ser chamada de outra linha de execução."""
        self.u.PostMessageW(self.hw, WM_ESCOLHA, 0, 0)

    def _do_controle(self, aparelho):
        if not aparelho:
            return False
        if aparelho not in self.nomes:
            if len(self.nomes) > 60:
                self.nomes.clear()
            nome = nome_do_aparelho(self.u, aparelho)
            self.nomes[aparelho] = any(i in nome for i in self.cfg.ids)
        return self.nomes[aparelho]

    def _raw(self, liga, pagina, uso):
        r = RAWINPUTDEVICE(pagina, uso, 0x100 if liga else 1, self.hw if liga else None)
        self.u.RegisterRawInputDevices(C.byref(r), 1, C.sizeof(r))

    def _ajustar(self):
        """Com "este PC" escolhido, o mouse fica sem gancho e o do teclado só barra a casinha e a pesquisa:
        a troca de aparelho passa pelo PC, e cada toque abriria o navegador."""
        desvia = self.maestro.aparelho is not None
        if self.mouse:
            self.mouse.escolher(bool(desvia and self.maestro.aparelho.mouse))
        velho, self.gancho_t = self.gancho_t, None
        if desvia or not self.cfg.casinha_no_pc:  # refeito a cada troca, caso o Windows o tenha largado
            self.gancho_t = self.u.SetWindowsHookExW(13, self._gt, self.inst, 0)
        if velho:
            self.u.UnhookWindowsHookEx(velho)
        if desvia and not self.gancho_m:
            self.gancho_m = self.u.SetWindowsHookExW(14, self._gm, self.inst, 0)
        elif not desvia:
            if self.gancho_m:
                self.u.UnhookWindowsHookEx(self.gancho_m)
                self.gancho_m = None
            self.teclado.presas.clear()
            for volta in self.cliques.limpar():
                self._devolver(volta)
        self.maestro.soltar_tudo()
        self._raw(desvia, 1, 6)
        self._raw(desvia, 1, 2)
        self._raw(True, 0x0C, 1)  # sempre: a casinha também troca a partir do PC

    def _devolver(self, flags):
        i = INPUT(0, MOUSEINPUT(0, 0, 0, flags, 0, 0))
        self.u.SendInput(1, C.byref(i), C.sizeof(INPUT))

    def _gancho_tecla(self, n, w, l):
        try:
            a = self.maestro.aparelho
            if n == 0:
                e = C.cast(l, C.POINTER(KBDLL)).contents
                if not a:
                    barra = e.vk in CASINHA_E_PESQUISA and not self.cfg.casinha_no_pc
                    return 1 if barra else self.u.CallNextHookEx(None, n, w, l)
                if e.flags & 0x10 and e.vk in ABRE_PROGRAMA:
                    return 1
                if e.flags & 0x10 and self.volume.gancho(e.vk, w in (0x100, 0x104), e.extra, time.monotonic()):
                    return 1
                self.teclado.letra = self.maestro.letra if a.letras else None
                if self.teclado.tecla(e.vk, w in (0x100, 0x104), bool(e.flags & 0x10), time.monotonic()):
                    return 1
        except Exception as x:
            log('gancho do teclado:', x)
        return self.u.CallNextHookEx(None, n, w, l)

    def _gancho_mouse(self, n, w, l):
        try:
            if n == 0 and self.maestro.aparelho:
                e = C.cast(l, C.POINTER(MSLL)).contents
                toque_na_tela = (e.extra & 0xFFFFFF00) == 0xFF515700
                if not e.flags & 1 and not toque_na_tela:
                    if w == 0x200:
                        if time.monotonic() - self.mexeu < 0.4:
                            return 1
                    elif w in CLIQUES:  # segura o clique até o Raw Input dizer de quem é
                        self.cliques.gancho(*CLIQUES[w], time.monotonic())
                        return 1
        except Exception as x:
            log('gancho do mouse:', x)
        return self.u.CallNextHookEx(None, n, w, l)

    def _raw_mouse(self, meu, corpo, agora):
        a = self.maestro.aparelho
        if meu:
            self.mexeu = agora
            x, y = struct.unpack('<ii', corpo[12:20])
            relativo = not int.from_bytes(corpo[0:2], 'little') & 1
            if (x or y) and relativo and self.mouse and a and a.mouse:
                self.mouse.mover(x, y)
        botoes = int.from_bytes(corpo[4:6], 'little')
        for bit in (1, 2, 4, 8, 16, 32):
            if botoes & bit:
                self._clique(self.cliques.raw(bit, meu, agora), agora)

    def _clique(self, resultado, agora):
        if not resultado:
            return
        de_quem, valor = resultado
        if de_quem == 'devolver':
            self._devolver(valor)
        elif valor in (1, 2, 4):
            self.maestro.agir({1: 'ok', 2: 'ok_solto', 4: 'voltar'}[valor], False, 'clique', agora)

    def _volume_do_pc(self, nome, codigo, agora):
        if not codigo:
            self.volume.soltou(agora)
        elif nome and self.maestro.aparelho:
            vk = self.volume.apertou(nome, agora)
            if vk:
                self.u.keybd_event(vk, 0, 0, Volume.MARCA)
                self.u.keybd_event(vk, 0, 2, Volume.MARCA)

    def _janela(self, h, m, w, l):
        try:
            agora = time.monotonic()
            if m == WM_INPUT:
                r, corpo = ler_raw(self.u, l)
                meu = self._do_controle(r.aparelho)
                if r.tipo == 0:
                    self._raw_mouse(meu, corpo, agora)
                elif r.tipo == 1:
                    self.teclado.veio_de(int.from_bytes(corpo[6:8], 'little'), not corpo[2] & 1, meu, agora)
                elif meu:
                    codigo = codigo_midia(corpo)
                    nome = self.cfg.midia.get(codigo)
                    self._volume_do_pc(nome, codigo, agora)
                    if nome:
                        self.maestro.segurar.apertou(nome, agora)
                        self.maestro.agir(nome, False, 'midia', agora)
                    elif not codigo:
                        self.maestro.segurar.soltou()
                    elif codigo not in self.novos:
                        self.novos.add(codigo)
                        log('botão desconhecido', hex(codigo))
            elif m == WM_TIMER:
                self.maestro.tempo(agora)
                for resultado in self.cliques.vencidos(agora):
                    self._clique(resultado, agora)
            elif m == WM_ESCOLHA:
                self._ajustar()
        except Exception as x:
            log('janela:', type(x).__name__, x)
        return self.u.DefWindowProcW(h, m, w, l)

    def rodar(self):
        self._ajustar()
        self.u.SetTimer(self.hw, 1, 50, None)
        m = W.MSG()
        while self.u.GetMessageW(C.byref(m), None, 0, 0) > 0:
            self.u.DispatchMessageW(C.byref(m))
