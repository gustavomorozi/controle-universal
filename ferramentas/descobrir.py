"""Mostra o que cada botão do seu controle manda ao Windows. Não bloqueia nem grava nada.
Uso: python ferramentas/descobrir.py   (Ctrl+C para sair; não digite senhas enquanto estiver aberto)"""
import ctypes as C
import ctypes.wintypes as W
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from controle.logica import TECLAS  # noqa: E402
from controle.windows import RAWINPUTDEVICE, WNDCLASS, WNDPROC, bibliotecas, codigo_midia, ler_raw, nome_do_aparelho  # noqa: E402


def identificador(nome):
    """Só o trecho VID/PID, que é o que vai em "ids"."""
    m = re.search(r'VID[_&][0-9A-F]+[_&]PID[_&][0-9A-F]+', nome)
    return m.group(0) if m else 'sem VID/PID'


def principal():
    u, k = bibliotecas()
    mexeu = set()

    def janela(h, m, w, l):
        if m == 0xFF:
            r, corpo = ler_raw(u, l)
            quem = identificador(nome_do_aparelho(u, r.aparelho)) if r.aparelho else 'sem aparelho'
            if r.tipo == 1 and not corpo[2] & 1:
                vk = int.from_bytes(corpo[6:8], 'little')
                print(f'{quem:28} tecla  {hex(vk):6} {TECLAS.get(vk, "")}', flush=True)
            elif r.tipo == 2 and codigo_midia(corpo):
                print(f'{quem:28} midia  {hex(codigo_midia(corpo))}   <- vai em "botoes"', flush=True)
            elif r.tipo == 0 and quem not in mexeu:
                mexeu.add(quem)
                print(f'{quem:28} mouse', flush=True)
        return u.DefWindowProcW(h, m, w, l)

    proc, c = WNDPROC(janela), WNDCLASS()
    c.proc, c.inst, c.nome = proc, k.GetModuleHandleW(None), 'DescobrirControle'
    u.RegisterClassW(C.byref(c))
    hw = u.CreateWindowExW(0, c.nome, 'Descobrir', 0, 0, 0, 0, 0, None, None, c.inst, None)
    for pagina, uso in ((1, 6), (1, 2), (0x0C, 1)):
        r = RAWINPUTDEVICE(pagina, uso, 0x100, hw)
        if not u.RegisterRawInputDevices(C.byref(r), 1, C.sizeof(r)):
            raise SystemExit('o Windows não deixou escutar os aparelhos')
    u.SetTimer(hw, 1, 200, None)  # acorda a espera, para o Ctrl+C funcionar
    print('Aperte cada botão do controle, um de cada vez. Botão que não aparece aqui não manda nada ao PC.\n', flush=True)
    m = W.MSG()
    while u.GetMessageW(C.byref(m), None, 0, 0) > 0:
        u.DispatchMessageW(C.byref(m))


if __name__ == '__main__':
    try:
        principal()
    except KeyboardInterrupt:
        pass
