"""Grava em falas/ o nome de cada aparelho do config.json, com a voz do próprio Windows.
Prefere outra voz? Troque os .wav por gravações suas, com os mesmos nomes. Sem a pasta falas/, o controle fica mudo."""
import json
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PASTA))
from controle.config import apelido, carregar  # noqa: E402

AR = {'modo_off': 'Desligado.', 'modo_cool': 'Gelando.', 'modo_heat': 'Aquecendo.', 'modo_dry': 'Tirando a umidade.', 'modo_fan_only': 'Ventilando.',
      'aleta_stop': 'Aletas paradas.', 'aleta_swing': 'Aleta para cima e para baixo.', 'aleta_horizontal': 'Aleta para os lados.',
      'aleta_both': 'Aletas nos dois sentidos.', **{f'graus_{n}': f'{n} graus.' for n in range(16, 31)}}
# os textos entram como dados (JSON pela entrada padrão), nunca como parte do comando
PS = r'''
[Console]::InputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$d = [Console]::In.ReadToEnd() | ConvertFrom-Json
$v = New-Object System.Speech.Synthesis.SpeechSynthesizer
$pt = $v.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'pt-BR' } | Select-Object -First 1
if ($pt) { $v.SelectVoice($pt.VoiceInfo.Name) } else { Write-Output 'aviso: sem voz em portugues neste Windows; usando a padrao' }
foreach ($f in $d) { $v.SetOutputToWaveFile($f.arquivo); $v.Speak($f.texto) }
$v.Dispose()
'''


def frases(cfg):
    f = {apelido(cfg.este_pc): cfg.fala_pc, 'erro': 'Não consegui trocar.'}
    f.update({apelido(a.opcao): a.fala for a in cfg.aparelhos.values()})
    return {**f, **AR} if any(a.clima for a in cfg.aparelhos.values()) else f


if __name__ == '__main__':
    destino = PASTA / 'falas'
    destino.mkdir(exist_ok=True)
    lista = [{'arquivo': str(destino / f'{n}.wav'), 'texto': t} for n, t in frases(carregar(PASTA)).items()]
    r = subprocess.run(['powershell', '-NoProfile', '-Command', PS], input=json.dumps(lista).encode(), stdout=subprocess.PIPE)
    print(r.stdout.decode(errors='replace').strip())
    if r.returncode:
        raise SystemExit('não consegui gravar as falas')
    print(len(lista), 'falas em', destino)
