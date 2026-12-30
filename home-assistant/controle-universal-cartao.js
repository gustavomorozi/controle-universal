// Controle universal com situacao: Conectando / Conectado / Erro e o resultado de cada toque.
// type: custom:controle-universal-cartao | seletor: input_select.x | aparelhos: [{opcao, nome, checar, botoes}]
// checar: {tipo: 'rede'|'ir', entidade, presenca?, mostrar?}
// botao: {n, i, acao, data?, alvo?, repetir?, col?, longo?(s), exige?, espera_ligar?}
const MC_RUIM = ['unavailable', 'unknown', undefined];
const mcEspera = (ms) => new Promise((r) => setTimeout(r, ms));
const mcLimite = (p, ms) => {
  let t;
  return Promise.race([p, new Promise((_, no) => { t = setTimeout(() => no(new Error('sem resposta')), ms); })])
    .finally(() => clearTimeout(t));
};
class ControleUniversalCartao extends HTMLElement {
  setConfig(c) {
    if (!c.seletor || !Array.isArray(c.aparelhos) || !c.aparelhos.length) throw new Error('falta seletor ou aparelhos');
    this._c = c;
    this._vez = 0;
    this._toque = 0;
    this._opcao = null;
    this._ligado = false;
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this._base();
    if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, rows: 'auto' }; }
  disconnectedCallback() { this._parar(); }
  _st(e) { const s = this._hass && this._hass.states[e]; return s ? s.state : undefined; }
  get _ap() { return this._c.aparelhos.find((a) => a.opcao === this._opcao); }
  set hass(h) {
    this._hass = h;
    if (!this._c) return;
    const op = this._st(this._c.seletor);
    if (this._pedido) {
      if (op === this._pedido) this._pedido = null;
    } else if (op !== this._opcao && this._c.aparelhos.some((a) => a.opcao === op)) {
      this._trocar(op);
    }
    this._vigiar();
    this._info();
  }
  _base() {
    this.shadowRoot.innerHTML = `<style>
      ha-card{display:block;padding:16px}
      select{width:100%;box-sizing:border-box;font:inherit;font-size:17px;padding:12px;border-radius:12px;
        border:1px solid var(--divider-color,#ccc);background:var(--secondary-background-color,#eee);color:var(--primary-text-color,#111)}
      select option{background:var(--card-background-color,#fff);color:var(--primary-text-color,#111)}
      #sit{display:flex;align-items:center;gap:10px;margin:12px 0;padding:10px 12px;border-radius:12px;min-height:44px;box-sizing:border-box;
        color:var(--primary-text-color,#111);background:color-mix(in srgb,var(--cor) 16%,transparent)}
      #sit ha-icon{color:var(--cor);flex:none}
      #txt{flex:1;min-width:0;overflow-wrap:anywhere}#txt b{display:block}#txt span{font-size:13px;color:var(--secondary-text-color,#555)}
      .ocupado{--cor:var(--info-color,#039be5)}.ok{--cor:var(--success-color,#43a047)}.erro{--cor:var(--error-color,#db4437)}
      .ocupado ha-icon{animation:g 1s linear infinite}@keyframes g{to{transform:rotate(360deg)}}
      @media (prefers-reduced-motion:reduce){.ocupado ha-icon{animation:none}}
      #de{border:0;background:none;color:var(--primary-color,#03a9f4);font:inherit;font-weight:600;padding:8px;cursor:pointer}
      #de[hidden]{display:none}
      #bs{display:grid;grid-template-columns:repeat(12,1fr);gap:8px}
      #bs button{font:inherit;font-size:13px;min-height:66px;padding:8px 4px;border-radius:12px;cursor:pointer;
        border:1px solid var(--divider-color,#ccc);background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);
        display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;
        user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;touch-action:manipulation}
      #bs button:active,#bs button.indo{border-color:var(--primary-color,#03a9f4);background:color-mix(in srgb,var(--primary-color,#03a9f4) 18%,transparent)}
      button:focus-visible,select:focus-visible{outline:2px solid var(--primary-color,#03a9f4);outline-offset:2px}
    </style><ha-card><select aria-label="Aparelho"></select>
      <div id="sit" class="ocupado" role="status"><ha-icon icon="mdi:loading"></ha-icon><div id="txt"><b></b><span></span></div>
      <button id="de">Tentar de novo</button></div><div id="bs"></div></ha-card>`;
    const $ = (q) => this.shadowRoot.querySelector(q);
    this._sel = $('select'); this._sit = $('#sit'); this._bs = $('#bs'); this._de = $('#de');
    for (const a of this._c.aparelhos) { const o = document.createElement('option'); o.value = o.textContent = a.opcao; this._sel.append(o); }
    this._sel.addEventListener('change', () => this._escolher(this._sel.value));
    this._de.addEventListener('click', () => this._conectar());
  }
  _mostrar(classe, titulo, detalhe = '', refazer = false) {
    this._sit.className = classe;
    this._sit.querySelector('ha-icon').setAttribute('icon', { ocupado: 'mdi:loading', ok: 'mdi:check-circle', erro: 'mdi:alert-circle' }[classe]);
    this._sit.querySelector('b').textContent = titulo;
    this._detalhe = detalhe;
    this._de.hidden = !refazer;
    this._info();
  }
  _info() {
    const m = this._ap && this._ap.checar.mostrar;
    let x = '';
    if (m && this._hass.states[m]) {
      const s = this._hass.states[m];
      const modo = { off: 'Desligado', cool: 'Frio', heat: 'Quente', dry: 'Seco', fan_only: 'Ventilar' }[s.state] || s.state;
      x = s.state === 'off' ? modo : `${modo}, ${s.attributes.temperature} °C`;
    }
    this._sit.querySelector('span').textContent = [x, this._detalhe].filter(Boolean).join(' · ');
  }
  _chamar(acao, data, alvo, ms = 6000) {
    if (this._hass.connected === false) return Promise.reject(new Error('sem ligação com o Home Assistant'));
    const [d, s] = acao.split('.');
    return mcLimite(this._hass.callService(d, s, data || {}, alvo ? { entity_id: alvo } : undefined, false), ms);
  }
  _erro(e) { return String((e && (e.message || (e.body && e.body.message))) || 'falhou').slice(0, 140); }
  async _escolher(op) {
    this._pedido = op;
    this._trocar(op);
    try { await this._chamar('input_select.select_option', { option: op }, this._c.seletor); }
    catch (e) {
      if (this._pedido !== op) return;
      this._vez++; this._ligado = false;
      this._mostrar('erro', 'Não consegui trocar', this._erro(e), true);
    } finally { if (this._pedido === op) this._pedido = null; }
  }
  _trocar(op) {
    this._parar();
    this._opcao = op;
    this._sel.value = op;
    this._bs.replaceChildren(...this._ap.botoes.map((b) => this._botao(b)));
    this._conectar();
  }
  async _conectar() {
    const vez = ++this._vez, a = this._ap, ck = a.checar;
    this._toque++;
    this._ligado = false; this._ocupado = true;
    this._mostrar('ocupado', 'Conectando…', a.nome);
    const t0 = Date.now();
    let falha = '';
    try {
      if (this._hass.connected === false) throw new Error('sem ligação com o Home Assistant');
      await this._chamar('homeassistant.update_entity', { entity_id: ck.entidade }, null, 12000);
      while (vez === this._vez && MC_RUIM.includes(this._st(ck.entidade)) && Date.now() - t0 < 8000) await mcEspera(250);
      if (MC_RUIM.includes(this._st(ck.entidade))) falha = ck.tipo === 'ir' ? 'o emissor infravermelho não respondeu' : `${a.nome} não respondeu na rede`;
    } catch (e) { falha = this._erro(e); }
    if (vez !== this._vez) return;
    this._ocupado = false;
    if (falha) { this._caiu = true; this._falhou = Date.now(); return this._mostrar('erro', 'Não conectou', falha, true); }
    this._ligado = true;
    this._pronto();
    // aparelho desligado demora ~9 s para responder: confere depois, sem segurar o "pronto"
    if (ck.presenca) {
      const toque = this._toque;
      this._chamar('homeassistant.update_entity', { entity_id: ck.presenca }, null, 20000).catch(() => {})
        .then(() => { if (vez === this._vez && toque === this._toque && this._ligado) this._pronto(); });
    }
  }
  _pronto() {
    const a = this._ap, ck = a.checar;
    if (ck.tipo === 'rede') return this._mostrar('ok', 'Conectado', this._st(ck.entidade) === 'off' ? `${a.nome} em repouso` : a.nome);
    let d = 'o aparelho não confirma por infravermelho';
    if (ck.presenca) d = this._st(ck.presenca) === 'on' ? `${a.nome} ligado e na rede` : `${a.nome} desligado ou fora da rede`;
    this._mostrar('ok', 'Infravermelho pronto', d);
  }
  _vigiar() {
    if (!this._ap || this._ocupado) return;
    const caiu = this._hass.connected === false || MC_RUIM.includes(this._st(this._ap.checar.entidade));
    if (caiu && this._ligado) {
      this._ligado = false; this._caiu = true; this._parar();
      this._mostrar('erro', 'Desconectou', this._hass.connected === false ? 'sem ligação com o Home Assistant' : this._ap.nome, true);
    } else if (!caiu && !this._ligado && this._caiu && Date.now() - (this._falhou || 0) > 10000) { this._caiu = false; this._conectar(); }
  }
  _botao(b) {
    const el = document.createElement('button');
    el.style.gridColumn = `span ${b.col || 4}`;
    const ic = document.createElement('ha-icon'); ic.setAttribute('icon', b.i);
    const t = document.createElement('span'); t.textContent = b.n;
    el.append(ic, t);
    let segurou = false;
    el.addEventListener('click', () => { if (segurou) { segurou = false; return; } this._apertar(b, el); });
    el.addEventListener('contextmenu', (e) => e.preventDefault());
    if (b.repetir) {
      el.addEventListener('pointerdown', (e) => {
        if (e.button > 0) return;
        this._parar(); segurou = false;
        const meu = this._seg = {};
        const fim = () => { if (this._seg === meu) this._parar(); };
        for (const n of ['pointerup', 'pointercancel']) window.addEventListener(n, fim, { once: true });
        el.addEventListener('pointerleave', fim, { once: true });
        this._timer = setTimeout(async () => {
          segurou = true;
          // so manda o proximo depois que o anterior terminou: soltar para na hora
          for (let i = 0; i < 80 && this._seg === meu && !document.hidden && this.isConnected; i++) {
            const antes = Date.now();
            if (!(await this._apertar(b, el))) break;
            await mcEspera(Math.max(0, 150 - (Date.now() - antes)));
          }
        }, 300);
      });
    }
    return el;
  }
  _parar() { clearTimeout(this._timer); this._seg = null; }
  async _apertar(b, el) {
    const vez = this._vez, a = this._ap, meu = ++this._toque;
    const vale = () => vez === this._vez && meu === this._toque;
    if (b.exige && MC_RUIM.concat('off').includes(this._st(b.exige))) {
      this._mostrar('erro', `${b.n}: não enviado`, `${a.nome} está desligado ou fora da rede`, true);
      return false;
    }
    el.classList.add('indo');
    this._mostrar('ocupado', `${b.n}: ${b.espera_ligar ? 'ligando…' : 'enviando…'}`, b.espera_ligar ? 'pode levar até 1 minuto e meio' : '');
    let erro = '';
    try {
      await this._chamar(b.acao, b.data, b.alvo, (b.longo || 6) * 1000);
      if (b.espera_ligar) {
        const t0 = Date.now();
        while (vale() && this._st(b.espera_ligar) !== 'on' && Date.now() - t0 < 35000) await mcEspera(500);
        if (vale() && this._st(b.espera_ligar) !== 'on') erro = `${a.nome} não apareceu na rede`;
      }
    } catch (e) { erro = this._erro(e); }
    el.classList.remove('indo');
    if (!vale()) return !erro;
    if (erro) this._mostrar('erro', `${b.n}: erro`, erro, true);
    else if (b.espera_ligar) this._mostrar('ok', `${a.nome} ligou`, 'apareceu na rede');
    else this._mostrar('ok', `${b.n}: enviado`, a.checar.tipo === 'ir' && !b.exige ? 'o aparelho não confirma por infravermelho' : a.nome);
    return !erro;
  }
}
if (!customElements.get('controle-universal-cartao')) customElements.define('controle-universal-cartao', ControleUniversalCartao);
