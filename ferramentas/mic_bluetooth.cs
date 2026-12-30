// Microfone de um controle Bluetooth que usa o serviço de voz dos controles de Android TV (ATVV, AB5E0001).
// Entrada: "abrir" ou "fechar". Saída: "pronto", "aberto", "som <pacote em base64>", "aviso <hex>" ou "erro ...".
// Só abre o microfone quando mandado. Compile com ferramentas/compilar_microfone.ps1.
using System; using System.Linq; using System.Threading;
using Windows.Storage.Streams; using Windows.Foundation; using Windows.Devices.Enumeration;
using Windows.Devices.Bluetooth; using Windows.Devices.Bluetooth.GenericAttributeProfile;
class MicBluetooth {
  static Guid G(string n){ return new Guid("AB5E000"+n+"-5A21-4F05-BC7D-AF01F617B664"); }
  static object trava=new object(); static volatile bool querendo=false; static volatile int pacotes=0; static GattCharacteristic tx;
  static T W<T>(IAsyncOperation<T> o){ for(int i=0;i<800&&o.Status==AsyncStatus.Started;i++) Thread.Sleep(5); if(o.Status==AsyncStatus.Started) throw new Exception("demorou"); return o.GetResults(); }
  static byte[] B(IBuffer b){ var r=new byte[b.Length]; DataReader.FromBuffer(b).ReadBytes(r); return r; }
  static void D(string s){ lock(trava){ Console.Out.WriteLine(s); Console.Out.Flush(); } }
  static void Manda(params byte[] b){ var w=new DataWriter(); w.WriteBytes(b); var r=W(tx.WriteValueAsync(w.DetachBuffer(),GattWriteOption.WriteWithoutResponse)); if(r!=GattCommunicationStatus.Success) throw new Exception("envio "+r); }
  static int Main(){
    try {
      var ds=W(DeviceInformation.FindAllAsync(GattDeviceService.GetDeviceSelectorFromUuid(G("1")))); if(ds.Count==0){ D("erro controle sem microfone"); return 2; }
      var s=W(GattDeviceService.FromIdAsync(ds[0].Id)); if(s==null){ D("erro sem acesso"); return 2; } W(s.RequestAccessAsync());
      var rs=W(s.GetCharacteristicsAsync()); if(rs.Status!=GattCommunicationStatus.Success){ D("erro controle dormindo"); return 3; }
      Func<string,GattCharacteristic> c=n=>rs.Characteristics.First(x=>x.Uuid==G(n)); tx=c("2"); var som=c("3"); var ct=c("4");
      ct.ValueChanged+=(o,e)=>D("aviso "+BitConverter.ToString(B(e.CharacteristicValue)));
      som.ValueChanged+=(o,e)=>{ pacotes++; if(querendo) D("som "+Convert.ToBase64String(B(e.CharacteristicValue))); };
      foreach(var x in new[]{ct,som}) if(W(x.WriteClientCharacteristicConfigurationDescriptorAsync(GattClientCharacteristicConfigurationDescriptorValue.Notify))!=GattCommunicationStatus.Success){ D("erro controle dormindo"); return 3; }
      Manda(0x0A,0,4,0,3); D("pronto"); string l;
      while((l=Console.In.ReadLine())!=null){
        try {
          if(l=="abrir"){ pacotes=0; querendo=true; Manda(0x0C,0,2); D("aberto");
            new Thread(()=>{ Thread.Sleep(600); try { if(querendo&&pacotes==0){ Manda(0x0A,0,4,0,3); Thread.Sleep(80); Manda(0x0C,0,2); D("aberto de novo"); } } catch(Exception e){ D("erro "+e.Message); } }){IsBackground=true}.Start(); }
          else if(l=="fechar"){ querendo=false; Manda(0x0D); }
        } catch(Exception e){ D("erro "+(e.InnerException??e).Message); }
      }
      return 0;
    } catch(Exception e){ D("erro "+(e.InnerException??e).Message); return 1; }
  }
}
