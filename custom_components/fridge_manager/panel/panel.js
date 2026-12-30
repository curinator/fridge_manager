// Panneau Fridge Manager : JS natif, sans build. Lecture via WebSocket (subscribe), écriture via services.
const CAT_LABELS = {
  viande: "Viande", volaille: "Volaille", poisson: "Poisson", legumes: "Légumes", fruits: "Fruits",
  plats_cuisines: "Plats cuisinés", pain: "Pain", produits_laitiers: "Produits laitiers", glaces: "Glaces", autre: "Autre",
};
// Vocabulaire par type d'appareil (les clés internes restent « freezer »)
const KINDS = {
  freezer: { name: "congélateur", Name: "Congélateur", loc: "tiroir", Loc: "Tiroir", theLoc: "le tiroir", thisLoc: "ce tiroir", newLoc: "Nouveau tiroir", addLoc: "Ajouter le tiroir", stored: "Congelé le" },
  fridge: { name: "réfrigérateur", Name: "Réfrigérateur", loc: "étagère", Loc: "Étagère", theLoc: "l'étagère", thisLoc: "cette étagère", newLoc: "Nouvelle étagère", addLoc: "Ajouter l'étagère", stored: "Rangé le" },
};
// Icônes par type : flocon (congélateur), porte de frigo ; la teinte (--kc) ne porte jamais seule la distinction
const svg = (d, n) => `<svg class="ki" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const I = {
  back: '<path d="M19 12H5M12 5l-7 7 7 7"/>', menu: '<path d="M4 6h16M4 12h16M4 18h16"/>', plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  hist: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
  up: '<path d="M12 19V5M5 12l7-7 7 7"/>', down: '<path d="M12 5v14M5 12l7 7 7-7"/>', chev: '<path d="M9 6l6 6-6 6"/>', chevd: '<path d="M6 9l6 6 6-6"/>',
  star: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3z"/>', starf: '<path fill="currentColor" d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3z"/>',
  soon: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', over: '<path d="M12 3l10 18H2L12 3zM12 10v5M12 18v.5"/>',
};
const KICON = { freezer: (n = 22) => svg('<path d="M12 2v20M4.2 7l15.6 10M4.2 17L19.8 7M9 3.5l3 2.5 3-2.5M9 20.5l3-2.5 3 2.5"/>', n), fridge: (n = 22) => svg('<rect x="5" y="2" width="14" height="20" rx="2.5"/><path d="M5 10h14M9 6v1.5M9 13v3"/>', n) };
const kindOf = (s, fid) => (s.freezers.find((f) => f.id === fid)?.kind === "fridge" ? "fridge" : "freezer");
const K = (s, fid) => KINDS[kindOf(s, fid)];
const thr = (s, fid) => (kindOf(s, fid) === "fridge" ? s.fridge_threshold_days : s.threshold_days);
const CAT_ICONS = { viande: "🥩", volaille: "🍗", poisson: "🐟", legumes: "🥦", fruits: "🍎", plats_cuisines: "🍲", pain: "🍞", produits_laitiers: "🧀", glaces: "🍦", autre: "📦" };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const unitOf = (i) => { const u = i.unit || "unité"; return i.qty > 1 && !/[sx]$/.test(u) ? u + "s" : u; };
const QF = { 1: "¼", 2: "½", 3: "¾" }; // quarts d'unité (`left` restant, `portion` consommée)
const frDate = (iso) => new Date(iso + "T00:00").toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
// Icône d'unité (texte libre côté données) : correspondance sur le mot sans accent ni pluriel, repli neutre
const UNIT_ICONS = {
  unite: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM4 7.5l8 4.5 8-4.5M12 12v9"/>',
  paquet: '<path d="M7 3h10l-1 4 1.5 13h-12L8 7 7 3zM7.5 7h9"/>',
  portion: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/>',
  bac: '<path d="M3 9h18l-2 11H5L3 9zM7 9V5h10v4"/>',
};
const unitIcon = (u) => svg(UNIT_ICONS[String(u || "unité").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/s$/, "")] || '<rect x="5" y="5" width="14" height="14" rx="4"/>', 16);
const norm = (x) => String(x ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
// distance d'édition avec transposition (une inversion de deux lettres compte pour 1)
const dist = (a, b) => {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) {
    d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
  }
  return d[a.length][b.length];
};
// le mot saisi correspond s'il est contenu dans le texte, ou (dès 4 lettres) à 1 faute près (2 dès 7 lettres) du début d'un mot
const fuzzy = (t, hay) => {
  if (hay.includes(t)) return true;
  if (t.length < 4) return false;
  const k = t.length >= 7 ? 2 : 1;
  return hay.split(/\s+/).some((w) => [t.length - 1, t.length, t.length + 1].some((L) => dist(t, w.slice(0, L)) <= k));
};
const chipIc = (cls) => (cls === "soon" || cls === "over" ? svg(I[cls], 12) : ""); // l'état ne repose pas que sur la couleur
const days = (iso, today) => Math.round((new Date(iso + "T00:00") - new Date(today + "T00:00")) / 864e5);

const STYLE = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,sans-serif);min-height:100%}
*{box-sizing:border-box}
header{display:flex;align-items:center;gap:8px;padding:12px 16px;background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);position:sticky;top:0;z-index:2}
header h1{font-size:20px;margin:0;flex:1}
main{max-width:720px;margin:0 auto;padding:12px 16px 80px}
button{position:relative;overflow:hidden;font:inherit;border:0;border-radius:8px;padding:8px 12px;background:var(--primary-color);color:var(--text-primary-color,#fff);cursor:pointer}
button.sec{background:var(--secondary-background-color);color:var(--primary-text-color)}
button.danger{background:var(--error-color,#c00)}
button.ico{padding:6px 10px}
header button{min-width:44px;min-height:44px;color:inherit;background:color-mix(in srgb,currentColor 18%,transparent)}
.tabs{display:flex;gap:6px;overflow-x:auto;padding:0 24px 8px 0;mask-image:linear-gradient(to right,#000 calc(100% - 24px),transparent)}
.tabs button{white-space:nowrap;flex:none}.tabs button.on{background:var(--primary-color);color:var(--text-primary-color,#fff)}.tabs button.on .ki{color:inherit}button:focus-visible{outline-offset:-2px}
.card{background:var(--card-background-color);border-radius:12px;padding:12px;margin:8px 0;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.2))}
.ripple{position:absolute;border-radius:50%;background:currentColor;opacity:.25;transform:scale(0);animation:rp .5s ease-out forwards;pointer-events:none}@keyframes rp{to{transform:scale(1);opacity:0}}
.ib{width:44px;height:44px;padding:0;flex:none;font-size:18px;display:flex;align-items:center;justify-content:center}.ib:disabled{opacity:.35}
.fzc{display:flex;align-items:center;gap:4px;padding:8px 8px 8px 0}.go{position:relative;overflow:hidden;flex:1;min-width:0;display:flex;align-items:center;gap:12px;padding:8px 8px 8px 16px;cursor:pointer}
.dw{padding:12px 16px;border-top:1px solid var(--divider-color);display:flex;flex-direction:column;gap:8px}.dw .r2{display:flex;align-items:center;gap:8px}.dw .r2 .s{flex:1}
.sc{position:fixed;inset:0;background:rgba(0,0,0,.65);z-index:10}
.sheet{position:fixed;left:0;right:0;bottom:0;z-index:11;max-width:560px;margin:0 auto;background:var(--card-background-color);border-radius:20px 20px 0 0;padding:20px 16px 24px;display:flex;flex-direction:column;gap:14px;box-shadow:0 -4px 24px rgba(0,0,0,.4)}.sheet h2{margin:0;font-size:19px}.sheet p{margin:0}
.sheet label.rd{display:flex;align-items:flex-start;gap:12px;min-height:44px;margin:0;font-size:15px;color:var(--primary-text-color)}.sheet label.rd input{width:22px;height:22px;flex:none}
.durr{display:flex;align-items:center;gap:12px;padding:12px 16px;border-top:1px solid var(--divider-color)}.durr:first-child{border-top:0}.durr input{width:88px;text-align:right}
.fab{position:fixed;right:16px;bottom:16px;width:56px;height:56px;padding:0;border-radius:50%;font-size:28px;line-height:1;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 12px rgba(0,0,0,.4);z-index:4}.toast+.fab{bottom:84px}
[hidden]{display:none!important}.sg{display:flex;flex-direction:column;gap:6px;margin:6px 0}.sg button{display:flex;align-items:center;gap:12px;width:100%;min-height:56px;padding:8px 12px;border-radius:12px;text-align:left}
.sg img{width:40px;height:40px;object-fit:cover;border-radius:6px;flex:none}.sg .tx{display:flex;flex-direction:column;min-width:0}.t1{font-weight:600}.t2{font-size:13px;color:var(--secondary-text-color)}.t3{font-size:12px;color:var(--secondary-text-color)}.starm{color:#ffc107;margin-right:4px}.bar{height:6px;border-radius:3px;background:var(--divider-color,#444);overflow:hidden;margin:8px 0}.bar i{display:block;height:100%;background:var(--primary-color);transition:width .5s}.star{width:44px;height:44px;padding:0;border-radius:50%;background:none;color:var(--secondary-text-color);font-size:28px;line-height:1;display:flex;align-items:center;justify-content:center}.star.on{color:#ffc107}.fltr{margin-bottom:8px}
.n{font-weight:600}.s{font-size:13px;color:var(--secondary-text-color)}
.fz{background:var(--card-background-color);border-radius:12px;margin:12px 0;overflow:hidden;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.2))}
.kc{--kc:color-mix(in srgb,#6db7f5 55%,var(--primary-text-color))}.kc.fridge{--kc:color-mix(in srgb,#8ee6c0 55%,var(--primary-text-color))}.fzh{background:color-mix(in srgb,var(--kc) 16%,var(--card-background-color))}.fzh .ki{color:var(--kc);flex:none}.fzh .kt{color:var(--secondary-text-color)}.tabs .ki{color:var(--kc,currentColor);vertical-align:-3px;margin-right:6px}.fzh{display:flex;align-items:center;gap:12px;padding:14px 16px}.fzh h2{margin:0;font-size:17px}.fzh .chip{margin:0}
button.dr{width:100%;display:flex;align-items:center;gap:10px;min-height:44px;padding:8px 16px;border-radius:0;background:var(--secondary-background-color);color:var(--primary-text-color);text-align:left;font-weight:500;border-top:1px solid var(--divider-color)}
.dr .cnt{font-size:12px;font-weight:400;padding:2px 10px;border-radius:10px;background:var(--divider-color)}
.dr .arr{transition:transform .15s}.dr.shut .arr{transform:rotate(-90deg)}
.it{position:relative;overflow:hidden;display:flex;align-items:center;gap:10px;padding:10px 12px;border-top:1px solid var(--divider-color)}
.it[data-a]{cursor:pointer}
.th{width:48px;height:48px;border-radius:8px;flex:none;object-fit:cover;background:var(--secondary-background-color);color:var(--secondary-text-color);font-size:24px;display:flex;align-items:center;justify-content:center}
button.lnk{flex:1;min-width:0;padding:0;background:none;color:inherit;text-align:left;border-radius:0}.lnk>span{display:block}.lnk>.s{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.lnk>.chip{display:inline-block}
.chip{display:inline-block;white-space:nowrap;margin-top:6px;font-size:12px;font-weight:600;padding:2px 10px;border-radius:10px;background:color-mix(in srgb,currentColor 16%,transparent)}
.qty{display:flex;align-items:stretch;flex:none;border-radius:10px;overflow:hidden;background:var(--secondary-background-color)}
.qty .q{width:52px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:4px 0}
.qty .q .ki{color:var(--secondary-text-color);margin-bottom:2px}.qty .q b{font-size:24px;line-height:1}.qty .q span{font-size:12px;color:var(--secondary-text-color);margin-top:2px}
.qty button{min-width:44px;padding:0 8px;min-height:56px;border-radius:0;font-size:16px;font-weight:600}
.qcard{display:flex;align-items:center;gap:16px;padding:16px}.qcard>div{flex:1}.qcard .qb{flex:none;display:flex;flex-direction:column;gap:8px}.qcard{background:color-mix(in srgb,var(--primary-color) 14%,var(--card-background-color))}.qcard>div>.s:first-child{font-size:15px;font-weight:600;color:var(--primary-text-color);margin-bottom:4px}.qcard button{min-height:56px;padding:0 20px;font-size:17px;font-weight:700;border-radius:12px}
.big{font-size:48px;font-weight:700;line-height:1}
.kv{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 16px;border-top:1px solid var(--divider-color)}.kv:first-child{border-top:0}.kv .chip{margin:0 0 0 8px}.kv>.s{white-space:nowrap}
.acts{display:flex;flex-direction:column;gap:10px}.acts button{min-height:48px;font-size:16px;font-weight:500}
button.outline{background:transparent;border:1px solid var(--error-color,#c00);color:var(--error-color,#c00)}
.step{display:flex;gap:6px}.step button{width:48px;flex:none;font-size:22px;padding:0}.step input{text-align:center;font-size:24px;font-weight:700;padding:0}
.toast{position:fixed;left:16px;right:16px;bottom:16px;max-width:520px;margin:0 auto;display:flex;align-items:center;gap:12px;padding:6px 6px 6px 16px;min-height:52px;border-radius:10px;background:var(--primary-text-color);color:var(--primary-background-color);box-shadow:0 4px 16px rgba(0,0,0,.4);z-index:5}
.toast span{flex:1;font-size:14px}.toast button{min-height:44px;font-weight:700;text-transform:uppercase}
.chip.exp{color:color-mix(in srgb,var(--success-color,#2a2) 55%,var(--primary-text-color))}.chip.soon{color:color-mix(in srgb,var(--warning-color,#e80) 45%,var(--primary-text-color))}.chip.over{color:color-mix(in srgb,var(--error-color,#c00) 70%,var(--primary-text-color))}.chip .ki{vertical-align:-2px;margin-right:4px}.exp{color:var(--success-color,#2a2)}.soon{color:var(--warning-color,#e80)}.over{color:var(--error-color,#c00);font-weight:600}
label{display:block;margin:12px 0 4px;font-size:13px;color:var(--secondary-text-color)}
input,select{width:100%;padding:10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);font:inherit}
input:not([type=checkbox],[type=radio]),select{min-height:48px;border-color:color-mix(in srgb,var(--secondary-text-color) 45%,transparent)}
.row{display:flex;gap:8px;align-items:center}.row>*{flex:1;min-width:0}.row>button{flex:0 0 auto}.row>button:not(.ib,.star){min-height:48px}.fav{display:flex;align-items:center;gap:12px;min-height:44px}.fav input{width:22px;height:22px;flex:none}.chips:empty{margin:0}
#scanov{position:fixed;inset:0;z-index:9;background:#000;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:16px}#scanov .vw{position:relative;max-width:100%;max-height:70%;display:flex}#scanov video{max-width:100%;max-height:100%}#scanov .frame{position:absolute;left:15%;top:30%;width:70%;height:40%;border:2px solid #fff;border-radius:8px;pointer-events:none}#scanov button{min-height:48px;min-width:140px}.row.frm{align-items:flex-end}
.grp{font-size:17px;font-weight:600;margin:24px 0 0}
.find{background:color-mix(in srgb,var(--primary-color) 12%,var(--card-background-color));border-radius:12px;padding:12px}.find h2{margin:16px 0 4px}.find #res .sg{margin-bottom:0}
.scanbtn{width:100%;min-height:56px;margin-top:8px;display:flex;align-items:center;justify-content:center;gap:10px;font-size:16px;font-weight:600}
.pv{display:flex;align-items:center;gap:12px;margin-top:12px}.pv .photo{width:72px;height:72px;margin:0;flex:none}
.stor{margin-top:24px;padding:0 12px 12px;border-radius:12px;background:color-mix(in srgb,var(--kc) 10%,var(--card-background-color))}.stor .grp{margin-top:0;padding-top:14px}
.acts.bot{position:sticky;bottom:0;margin:20px -16px 0;padding:12px 16px;background:linear-gradient(transparent,var(--primary-background-color) 24%);z-index:3}.acts.bot:has(>:nth-child(2)){flex-direction:row}.acts.bot>*{flex:1}
main:has(.acts.bot){padding-bottom:0}main:has(~.toast) .acts.bot{padding-bottom:84px}main:has(input:not([type=date],[type=checkbox]):focus) .acts.bot{position:static}
.find .sec{background:var(--card-background-color)}.find h2{font-size:13px;font-weight:600;color:var(--secondary-text-color)}.fav{font-size:15px;color:var(--primary-text-color)}.fav input{accent-color:var(--primary-color)}
.photo{display:block;max-width:100%;max-height:40vh;margin:0 auto 12px;border-radius:8px;object-fit:contain}.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chips button{min-height:40px;padding:8px 14px;border-radius:16px}.chips button:has(img){display:inline-flex;align-items:center;gap:8px;text-align:left}.chips button img{width:32px;height:32px;object-fit:cover;border-radius:4px;flex:none}
.err{background:var(--error-color,#c00);color:#fff;padding:10px;border-radius:8px;margin:8px 0}
.empty{text-align:center;color:var(--secondary-text-color);padding:32px 0}
h2{font-size:16px;margin:16px 0 4px}
`;

class FridgeManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.state = null; this.view = "list"; this.freezer = "all"; this.flt = ""; this.err = ""; this.draft = {}; this.results = null; this.nameSug = [];
    this.closed = new Set(); this.toast = null; this.detailId = null; this.fzId = null; this.sheet = null; this.nf = { name: "", cnt: 3, kind: "freezer" };
    this._unsub = null;
    // ripple sur tous les boutons (délégation : les boutons sont recréés à chaque rendu)
    this.shadowRoot.addEventListener("pointerdown", (e) => {
      let b = e.target.closest?.("button");
      if (!b || b.classList.contains("lnk")) b = e.target.closest?.(".it[data-a], .go[data-a]") || b; // ligne produit : ripple sur toute la ligne
      if (!b || b.disabled || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height) * 2;
      const s = document.createElement("span");
      s.className = "ripple";
      s.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`;
      s.onanimationend = () => s.remove();
      b.appendChild(s);
    });
  }
  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    if (first) this._subscribe();
  }
  set narrow(v) { if (this._narrow !== v) { this._narrow = v; if (this.state) { this._rendered = null; this._render(true); } } }
  set route(_) {}
  set panel(_) {}
  connectedCallback() { window.addEventListener("popstate", this._pop); }
  _pop = (e) => {
    const fm = e.state?.fm;
    if (!fm || !this.state) return; // entrée d'une autre page HA : on laisse HA gérer
    if (this._stream) { this._stopScan(); history.forward(); return; } // retour pendant le scan : ferme seulement l'overlay
    this.view = fm.view; this.detailId = fm.detailId ?? null; this.fzId = fm.fzId ?? null; this._depth = fm.i;
    this.sheet = null; this.err = "";
    if (this.view !== "add") { this.draft = {}; this.results = null; this.nameSug = []; }
    else if (!Object.keys(this.draft).length) this.view = "list"; // « suivant » vers un formulaire dont le brouillon n'existe plus
    this._navView = this.view; this._rendered = null; this._render(true);
  };
  _back(fallback) { if (this._depth > 0) history.back(); else this._show(fallback); }
  _show(view) {
    if (view === "detail" && this.draft.edit_id) this.detailId = this.draft.edit_id;
    this.view = view; this.draft = {}; this.results = null; this.nameSug = []; this.err = ""; this._rendered = null; this._render(true);
  }
  disconnectedCallback() { this._stopScan(); window.removeEventListener("popstate", this._pop); if (this._unsub) { this._unsub(); this._unsub = null; this._hass = null; } }

  async _subscribe() {
    this._unsub = await this._hass.connection.subscribeMessage((s) => { this.state = s; this._render(); }, { type: "fridge_manager/subscribe" });
  }
  async _call(service, data, withResponse = false) {
    this.err = "";
    try {
      if (!withResponse) return await this._hass.callService("fridge_manager", service, data);
      return (await this._hass.callWS({ type: "call_service", domain: "fridge_manager", service, service_data: data, return_response: true })).response;
    }
    catch (e) { this.err = e.message || String(e); this._render(true); return null; }
  }

  _render(force) {
    const s = this.state;
    if (!s) { this.shadowRoot.innerHTML = `<style>${STYLE}</style><main class="empty">Chargement…</main>`; return; }
    if (!force && this.shadowRoot.activeElement?.matches("input,select")) return; // ne pas écraser la saisie en cours
    if ((this.view === "add" || this.view === "newfz") && !force && this._rendered === this.view) return; // ne pas écraser la saisie en cours
    if ((this.view === "detail" || this.view === "move") && !s.items.some((x) => x.id === this.detailId)) { this.view = "list"; this._guard = true; } // produit supprimé ou vidé
    if (this.view === "freezer" && !s.freezers.some((f) => f.id === this.fzId)) { this.view = "manage"; this._guard = true; } // congélateur supprimé
    // navigation : chaque changement d'écran crée une entrée d'historique, le retour système/navigateur revient à l'écran précédent
    if (this._navView === undefined) { history.replaceState({ ...history.state, fm: { view: this.view, i: 0 } }, ""); this._navView = this.view; this._depth = 0; }
    else if (this.view !== this._navView) {
      const fm = { view: this.view, detailId: this.detailId, fzId: this.fzId };
      if (this._guard) { fm.i = this._depth; history.replaceState({ ...history.state, fm }, ""); }
      else { fm.i = ++this._depth; history.pushState({ ...history.state, fm }, ""); }
      this._navView = this.view;
    }
    this._guard = false;
    this._rendered = this.view;
    const fzTitle = s.freezers.find((f) => f.id === this.fzId)?.name || "Appareil";
    const title = this.view === "add" && this.draft.edit_id ? "Modifier le produit" : { list: "Appareils", history: "Historique", detail: "Détail du produit", move: "Déplacer le produit", add: "Ajouter un produit", manage: "Paramètres", freezer: fzTitle, newfz: "Nouvel appareil", durations: "Durées de conservation", favorites: "Favoris" }[this.view];
    const back = this.view !== "list" ? `<button data-a="back" aria-label="Retour">${svg(I.back, 24)}</button>` : this._narrow ? `<button data-a="menu" aria-label="Menu">${svg(I.menu, 24)}</button>` : "";
    const acts = this.view === "list" ? `<button data-a="hist" aria-label="Historique">${svg(I.hist, 24)}</button><button data-a="go" data-v="manage" aria-label="Paramètres">${svg(I.gear, 24)}</button>` : "";
    if (this._stream) this._stopScan(); // l'overlay est détruit par le rendu : couper la caméra
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><header>${back}<h1>${esc(title)}</h1>${acts}</header><main>${this.err ? `<div class="err">${esc(this.err)}</div>` : ""}${this["_" + this.view](s)}</main>${this._toast()}${this.view === "list" ? '<button class="fab" data-a="go" data-v="add" aria-label="Ajouter un produit">' + svg(I.plus, 28) + '</button>' : ""}${this._sheet(s)}`;
    this.shadowRoot.querySelectorAll("img[data-fb]").forEach((img) => img.addEventListener("error", () => { if (img.src !== img.dataset.fb) img.src = img.dataset.fb; }, { once: true })); // repli .400 → .100 sans JS en ligne (XSS)
    this._bind();
  }

  _list(s) {
    const tabs = [{ id: "all", name: "Tous" }, ...s.freezers].map((f) => `<button class="sec ${this.freezer === f.id ? "on" : ""}" data-a="fz" data-id="${f.id}">${f.id !== "all" ? `<span class="kc ${kindOf(s, f.id)}">${KICON[kindOf(s, f.id)](16)}</span>` : ""}${esc(f.name)}</button>`).join("");
    return `<div class="row fltr"><input id="flt" type="search" placeholder="Filtrer les produits" aria-label="Filtrer les produits" value="${esc(this.flt)}"><button class="ib sec" id="fltreset" data-a="fltreset" aria-label="Réinitialiser le filtre" ${this._filtered() ? "" : "hidden"}>${svg(I.x, 20)}</button></div><div class="tabs">${tabs}</div><div id="lst">${this._cards(s)}</div>`;
  }

  _filtered() { return !!this.flt.trim() || this.freezer !== "all"; }

  _cards(s) {
    const byExp = (a, b) => a.expires_on.localeCompare(b.expires_on);
    // filtre : tous les mots doivent figurer (à une faute de frappe près) dans nom, marque, catégorie, congélateur ou tiroir (sans accents ni casse)
    const toks = norm(this.flt).split(/\s+/).filter(Boolean);
    const fzName = Object.fromEntries(s.freezers.map((f) => [f.id, f.name])), locName = Object.fromEntries(s.locations.map((l) => [l.id, l.name]));
    const match = (i) => { const h = norm([i.name, i.brand, CAT_LABELS[i.category], fzName[i.freezer_id], locName[i.location_id]].join(" ")); return toks.every((t) => fuzzy(t, h)); };
    const cards = s.freezers.filter((f) => this.freezer === "all" || f.id === this.freezer).map((f) => {
      const items = s.items.filter((i) => i.freezer_id === f.id && match(i));
      if (toks.length && !items.length) return "";
      const urgent = items.filter((i) => days(i.expires_on, s.today) <= thr(s, f.id)).length;
      const groups = [...s.locations.filter((l) => l.freezer_id === f.id), { id: "", name: `Sans ${K(s, f.id).loc}` }]
        .map((g) => ({ id: f.id + ":" + g.id, name: g.name, items: items.filter((i) => (i.location_id || "") === g.id).sort(byExp) }))
        .filter((g) => g.items.length);
      const drawers = groups.map((g) => {
        const shut = this.closed.has(g.id) && !toks.length; // un filtre actif déplie tout
        return `<button class="dr ${shut ? "shut" : ""}" data-a="tgl" data-id="${g.id}" aria-expanded="${!shut}"><span class="arr">${svg(I.chevd, 18)}</span><span style="flex:1">${esc(g.name)}</span><span class="cnt">${g.items.length}</span></button>${shut ? "" : g.items.map((i) => this._row(i, s)).join("")}`;
      }).join("");
      const kd = kindOf(s, f.id);
      return `<section class="fz kc ${kd}"><div class="fzh">${KICON[kd](24)}<div style="flex:1;min-width:0"><h2>${esc(f.name)}</h2><div class="s kt">${K(s, f.id).Name} · ${items.length} produit${items.length > 1 ? "s" : ""}</div></div>${urgent ? `<span class="chip soon">${urgent} à consommer</span>` : ""}</div>${drawers || '<div class="empty">Vide.</div>'}</section>`;
    }).join("");
    if (!s.items.length) return '<div class="empty">Aucun produit.<p><button data-a="go" data-v="add">Ajouter un produit</button></p></div>';
    return cards.trim() ? cards : '<div class="empty">Aucun résultat.<p><button class="sec" data-a="fltreset">Réinitialiser le filtre</button></p></div>';
  }

  _row(i, s) {
    const d = days(i.expires_on, s.today);
    const cls = d < 0 ? "over" : d <= thr(s, i.freezer_id) ? "soon" : "exp";
    const when = d < 0 ? `périmé depuis ${-d} j` : d === 0 ? "expire aujourd'hui" : `dans ${d} j`;
    const th = i.image ? `<img class="th" src="${esc(i.image)}" alt="">` : `<span class="th">${CAT_ICONS[i.category] || CAT_ICONS.autre}</span>`;
    const meta = [i.brand, CAT_LABELS[i.category], i.left ? "Entamé" : "", i.thawed ? "Décongelé" : ""].filter(Boolean).join(" · ");
    return `<div class="it" data-a="detail" data-id="${i.id}">${th}<button class="lnk" data-a="detail" data-id="${i.id}"><span class="n">${esc(i.name)}</span><span class="s">${esc(meta)}</span><span class="chip ${cls}">${chipIc(cls)}${when}</span></button>
      <div class="qty"><div class="q">${unitIcon(i.unit)}<b>${i.left ? QF[i.left] : i.qty}</b><span>${esc(unitOf(i))}</span></div>${i.left ? `<button style="font-size:14px" data-a="use" data-id="${i.id}" aria-label="Terminer ce qui reste">Finir</button>` : `<button data-a="use" data-id="${i.id}" aria-label="Consommer 1">−1</button>`}</div></div>`;
  }

  _detail(s) {
    const i = s.items.find((x) => x.id === this.detailId);
    const d = days(i.expires_on, s.today);
    const cls = d < 0 ? "over" : d <= thr(s, i.freezer_id) ? "soon" : "exp";
    const when = d < 0 ? `périmé depuis ${-d} j` : d === 0 ? "expire aujourd'hui" : `dans ${d} j`;
    const name = (list, id) => list.find((x) => x.id === id)?.name ?? "—";
    const kv = (k, v) => `<div class="kv"><span class="s">${k}</span><span>${v}</span></div>`;
    const fav = !!this._favOf(s, i);
    return `${this._photo(i.image)}<div class="row" style="align-items:flex-start"><div style="min-width:0"><h2 style="font-size:22px;margin:4px 0">${esc(i.name)}</h2><div class="s">${esc([i.brand, CAT_LABELS[i.category]].filter(Boolean).join(" · "))}</div></div>
      <button class="star ${fav ? "on" : ""}" data-a="favtoggle" data-id="${i.id}" aria-pressed="${fav}" aria-label="${fav ? "Retirer des favoris" : "Ajouter aux favoris"}">${svg(fav ? I.starf : I.star, 26)}</button></div>
      ${i.left
        ? `<div class="card qcard"><div><div class="s">Reste dans l'unité</div><span class="big">${QF[i.left]}</span> <span class="s">${esc(unitOf(i))}</span><div class="bar"><i style="width:${i.left * 25}%"></i></div></div><div class="qb"><button data-a="use" data-id="${i.id}">Tout finir</button></div></div>`
        : `<div class="card qcard"><div><div class="s">Quantité en stock</div><span class="big">${i.qty}</span> <span class="s">${esc(unitOf(i))}</span></div><div class="qb"><button data-a="use" data-id="${i.id}">Consommer −1</button><button data-a="more" data-id="${i.id}">Ajouter +1</button></div></div>`}
      <div class="card"><div class="s" style="margin-bottom:8px">${i.left ? "Consommer une part" : "Entamer une unité : part consommée"}</div><div class="row">${[1, 2, 3].filter((q) => q < (i.left || 4)).map((q) => `<button class="sec" style="flex:1;min-height:56px;font-size:22px;font-weight:700" data-a="part" data-q="${q}" data-id="${i.id}" aria-label="Consommer ${QF[q]}">−${QF[q]}</button>`).join("")}</div></div>
      <div class="card" style="padding:0">${kv("Appareil", esc(name(s.freezers, i.freezer_id)))}${kv(K(s, i.freezer_id).Loc, esc(name(s.locations, i.location_id)))}${kv(K(s, i.freezer_id).stored, frDate(i.frozen_on))}${i.thawed ? kv("Décongelé", "Ne pas recongeler") : ""}${kv("Expire le", `${frDate(i.expires_on)}<span class="chip ${cls}">${chipIc(cls)}${when}</span>`)}</div>
      <div class="acts"><button class="sec" data-a="edit" data-id="${i.id}">Modifier</button><button class="sec" data-a="dup" data-id="${i.id}">Dupliquer</button><button class="sec" data-a="mvopen" data-id="${i.id}">Déplacer</button><button class="outline" data-a="del" data-id="${i.id}">Supprimer</button></div>`;
  }

  // Déplacer tout ou partie d'un produit (qty < quantité : la ligne est séparée côté serveur)
  _move(s) {
    const i = s.items.find((x) => x.id === this.detailId), m = this.mv ?? { freezer_id: i.freezer_id, location_id: "", qty: i.qty }; // this.mv absent après un retour arrière du navigateur
    const fz = m.freezer_id, K1 = K(s, fz);
    const fzOpts = s.freezers.map((f) => `<option value="${f.id}" ${f.id === fz ? "selected" : ""}>${esc(f.name)}</option>`).join("");
    const locOpts = `<option value="">—</option>` + s.locations.filter((l) => l.freezer_id === fz).map((l) => `<option value="${l.id}" ${l.id === m.location_id ? "selected" : ""}>${esc(l.name)}</option>`).join("");
    const from = kindOf(s, i.freezer_id), to = kindOf(s, fz);
    const note = from === to ? "" : to === "fridge" ? "Décongélation : l'expiration est ramenée à 2 jours au plus." : `${i.thawed ? "Attention : ce produit a déjà été décongelé, la recongélation est déconseillée. " : ""}Congélation : la date de congélation repart d'aujourd'hui, avec la durée du congélateur.`;
    const rest = m.qty < i.qty ? `${i.qty - m.qty} ${esc(unitOf(i))} restent à leur place.` : "";
    return `<h2 style="font-size:20px;margin:4px 0">${esc(i.name)}</h2><div class="s">${i.left ? QF[i.left] : i.qty} ${esc(unitOf(i))} · ${esc(s.freezers.find((f) => f.id === i.freezer_id)?.name ?? "")}</div>
      <label for="mvqty">Quantité à déplacer</label><div class="step"><button type="button" class="sec" data-a="mvminus" aria-label="Retirer 1">−</button><input id="mvqty" type="number" min="1" max="${i.qty}" value="${m.qty}"><button type="button" class="sec" data-a="mvplus" aria-label="Ajouter 1">+</button></div>
      <div class="row frm"><div><label for="mvfz">Appareil</label><select id="mvfz">${fzOpts}</select></div><div><label for="mvloc">${K1.Loc}</label><select id="mvloc">${locOpts}</select></div></div>
      ${rest || note ? `<p class="s">${[rest, note].filter(Boolean).join(" ")}</p>` : ""}
      <div class="acts" style="margin-top:20px"><button data-a="mvdo">Déplacer</button><button class="sec" data-a="back">Annuler</button></div>`;
  }
  _clampMv(q) { const i = this.state.items.find((x) => x.id === this.detailId); return Math.max(1, Math.min(i.qty, q)); }
  _readMv() {
    const i = this.state.items.find((x) => x.id === this.detailId), v = (id) => this.shadowRoot.querySelector(id)?.value ?? "";
    return { freezer_id: v("#mvfz"), location_id: v("#mvloc"), qty: Math.max(1, Math.min(i.qty, Math.trunc(Number(v("#mvqty"))) || 1)) };
  }

  _history(s) {
    if (!this.history) return '<div class="empty">Chargement…</div>';
    if (!this.history.length) return '<div class="empty">Aucun événement.</div>';
    const fz = Object.fromEntries(s.freezers.map((f) => [f.id, f.name]));
    const kind = { added: ["+", "Ajouté", "exp"], consumed: ["−", "Consommé", "soon"], adjusted: ["±", "Ajusté", ""], removed: [svg(I.x, 18), "Supprimé", "over"] };
    let day = "";
    return this.history.map((e) => {
      const t = new Date(e.ts), d = t.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
      let [sign, label, cls] = kind[e.event] || ["", e.event, ""];
      if (e.event === "adjusted") { const up = (e.portion ?? e.qty) > 0; sign = up ? "+" : "−"; cls = up ? "exp" : "soon"; }
      const n = e.portion ? QF[Math.abs(e.portion)] : Math.abs(e.qty);
      const head = d !== day ? `<h2 style="text-transform:capitalize">${esc(d)}</h2>` : "";
      day = d;
      const unit = esc(unitOf({ qty: e.portion ? 1 : n, unit: e.unit }));
      return `${head}<div class="card it" style="border-top:0"><span class="${cls}" style="font-size:20px;font-weight:700;width:28px;text-align:center">${sign}</span>
        <div style="flex:1;min-width:0"><div class="n">${esc(e.name)}</div><div class="s">${label} · ${n} ${unit} · ${esc([e.brand, fz[e.freezer_id]].filter(Boolean).join(" · "))}</div></div>
        <span class="s">${t.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</span></div>`;
    }).join("");
  }

  async _loadHistory() {
    try { this.history = await this._hass.callWS({ type: "fridge_manager/history", limit: 200 }); }
    catch (e) { this.err = e.message || String(e); this.history = []; }
    if (this.view === "history") { this._rendered = null; this._render(true); }
  }

  _favOf(s, i) {
    const k = (x) => `${(x.name || "").trim().toLowerCase()}|${(x.brand || "").trim().toLowerCase()}`;
    return s.favorites.find((f) => k(f) === k(i));
  }

  async _favToggle(i) {
    const s = this.state, fav = this._favOf(s, i);
    const data = { name: i.name, category: i.category };
    if (i.brand) data.brand = i.brand;
    if (i.image) data.image = i.image;
    if (fav) {
      if (await this._call("remove_favorite", { favorite_id: fav.id })) this._notify("Retiré des favoris", () => this._call("add_favorite", data));
      return;
    }
    const res = await this._call("add_favorite", data, true);
    if (res) this._notify("Ajouté aux favoris", () => this._call("remove_favorite", { favorite_id: res.id }));
  }

  _photo(url) {
    return url ? `<img class="photo" src="${esc(url.replace(/\.100\.jpg$/, ".400.jpg"))}" data-fb="${esc(url)}" alt="">` : "";
  }

  _toast() {
    return this.toast ? `<div class="toast" role="status"><span>${esc(this.toast.text)}</span>${this.toast.undo ? '<button data-a="undo">Annuler</button>' : ""}</div>` : "";
  }

  _hideToast() {
    clearTimeout(this._tt); this.toast = null;
    this.shadowRoot.querySelector(".toast")?.remove(); // pas de re-rendu complet : ne pas écraser un formulaire en cours
  }

  _flash(text, undo) { // affiche le toast au prochain rendu (sans rendre tout de suite : sert avant un changement d'écran)
    this.toast = { text, undo };
    clearTimeout(this._tt); this._tt = setTimeout(() => this._hideToast(), 5000);
  }
  _notify(text, undo) {
    this._flash(text, undo);
    this._rendered = null; this._render(true);
  }
  // retour à la page principale : revient au premier écran de l'historique du panneau
  _home() { if (this._depth > 0) history.go(-this._depth); else this._show("list"); }

  async _consume(id, portion) {
    const it = this.state.items.find((x) => x.id === id);
    const res = it && (await this._call("consume_item", portion ? { item_id: id, portion } : { item_id: id }, true));
    if (!res) return;
    if (this.view === "detail" && this.detailId === id && res.id !== id) this.detailId = res.id; // une part séparée d'une ligne de plusieurs : on suit l'unité entamée
    // consommations rapprochées : un seul toast, annulées ensemble (dans l'ordre inverse)
    const t = this.toast?.ids ? this.toast : { ids: [], names: new Set() };
    t.ids.push(res.event_id); t.names.add(it.name);
    const n = t.ids.length;
    if (portion || it.left) t.parts = true; // fractions : « n consommés » n'aurait plus de sens
    // ordre inverse : annuler une consommation qui a vidé le produit avant les précédentes (sinon « produit supprimé »)
    t.undo = async () => { for (const id of [...t.ids].reverse()) if (!(await this._call("undo_consume", { event_id: id }))) break; };
    const one = n === 1 && portion ? `${it.name} : ${QF[portion]} consommé` : n === 1 && it.left ? `${it.name} : ${QF[it.left]} consommé` : `${it.name} : ${n} ${t.parts ? "consommations" : n > 1 ? "consommés" : "consommé"}`;
    this._notify(t.names.size === 1 ? one : `${n} produits consommés`, t.undo);
    this.toast.ids = t.ids; this.toast.names = t.names; this.toast.parts = t.parts;
  }

  async _undo() {
    const t = this.toast;
    if (!t?.undo) return;
    this._hideToast();
    await t.undo();
  }

  _add(s) {
    const d = this.draft;
    const fz = d.freezer_id || (this.freezer !== "all" ? this.freezer : s.freezers[0].id);
    const kz = K(s, fz), dz = kindOf(s, fz) === "fridge" ? s.durations_fridge : s.durations;
    const favs = s.favorites.map((f) => `<button class="sec" data-a="fav" data-id="${f.id}">${esc(f.name)}</button>`).join("");
    const fzOpts = s.freezers.map((f) => `<option value="${f.id}" ${f.id === fz ? "selected" : ""}>${esc(f.name)}</option>`).join("");
    const locOpts = `<option value="">—</option>` + s.locations.filter((l) => l.freezer_id === fz).map((l) => `<option value="${l.id}" ${l.id === d.location_id ? "selected" : ""}>${esc(l.name)}</option>`).join("");
    const catOpts = Object.entries(CAT_LABELS).map(([k, v]) => `<option value="${k}" ${k === (d.category || "autre") ? "selected" : ""}>${v} (${dz[k]} j)</option>`).join("");
    const today = new Date().toLocaleDateString("sv-SE");
    const off = s.off;
    const editing = !!d.edit_id;
    const search = editing ? "" : `<section class="find"><div class="row"><input id="q" placeholder="Rechercher un produit" aria-label="Rechercher un produit" enterkeyhint="search" value="${esc(d.q)}"><button class="ib sec" id="qreset" data-a="qreset" aria-label="Effacer la recherche" ${d.q || this.results ? "" : "hidden"}>${svg(I.x, 20)}</button><button class="sec" data-a="search">Chercher</button></div>${this._canScan() ? `<button data-a="scan" class="scanbtn">${svg('<path d="M4 8V5a1 1 0 011-1h3M16 4h3a1 1 0 011 1v3M20 16v3a1 1 0 01-1 1h-3M8 20H5a1 1 0 01-1-1v-3"/><path d="M8 9v6M12 9v6M16 9v6"/>', 22)}Scanner un code-barres</button>` : ""}<div id="res">${this._hits()}</div>${off.state === "ready" ? "" : '<div class="s">Open Food Facts non installé : seuls les fruits et légumes frais sont proposés (Paramètres pour télécharger la base).</div>'}${favs ? `<h2>Favoris</h2><div class="chips">${favs}</div>` : ""}</section>`;
    const unitOpts = [...new Set(["unité", "paquet", "portion", "bac", d.unit])].filter(Boolean).map((u) => `<option ${u === (d.unit || "unité") ? "selected" : ""}>${esc(u)}</option>`).join("");
    const pv = d.image ? `<div class="pv">${this._photo(d.image)}<button class="sec" data-a="rmimg" style="min-height:44px">Retirer l'image</button></div>` : "";
    return `${search}
      <h2 class="grp">Produit</h2>${pv}<label for="name">Nom</label><input id="name" value="${esc(d.name)}" autocomplete="off"><div id="nsug" class="chips">${editing ? "" : this._nameSug()}</div>
      <label for="brand">Marque</label><input id="brand" value="${esc(d.brand)}" placeholder="Optionnel">
      <label for="category">Catégorie</label><select id="category">${catOpts}</select>
      <div class="row frm"><div>${d.left ? `<label for="left">Reste dans l'unité</label><select id="left">${[1, 2, 3].map((q) => `<option value="${q}" ${q === d.left ? "selected" : ""}>${QF[q]}</option>`).join("")}</select>` : `<label for="qty">Quantité</label><div class="step"><button type="button" class="sec" data-a="qminus" aria-label="Retirer 1" >−</button><input id="qty" type="number" min="1" value="${d.qty || 1}" ><button type="button" class="sec" data-a="qplus" aria-label="Ajouter 1" >+</button></div>`}</div><div style="flex:0 0 120px"><label for="unit">Unité</label><select id="unit">${unitOpts}</select></div></div>
      <section class="stor kc ${kindOf(s, fz)}"><h2 class="grp">Stockage</h2>
      <div class="row frm"><div><label for="freezer">Appareil</label><select id="freezer">${fzOpts}</select></div><div><label for="location">${kz.Loc}</label><select id="location">${locOpts}</select></div></div>
      <div class="row frm"><div><label for="frozen">${kz.stored}</label><input id="frozen" type="date" value="${d.frozen_on || today}"></div><div><label for="expires">Expire le ${editing ? "" : "(auto si vide)"}</label><input id="expires" type="date" value="${d.expires_on || ""}"></div></div></section>
      ${editing ? "" : '<label class="fav"><input id="savefav" type="checkbox"> Ajouter aux favoris</label>'}
      <div class="acts bot"><button data-a="save">${editing ? "Enregistrer" : "Ajouter le produit"}</button>${editing ? '<button class="sec" style="background:transparent" data-a="back">Annuler</button>' : ""}</div>`;
  }

  _manage(s) {
    const o = s.off;
    const offTxt = { missing: "Base non installée.", building: this._offProgress(o.progress), ready: `${o.count.toLocaleString("fr-FR")} produits, mise à jour le ${esc((o.updated || "").slice(0, 10))}.` }[o.state];
    const offBlock = `<h2>Base Open Food Facts (France)</h2><div class="card"><div class="s">${offTxt}${o.error ? ` <span class="over">Erreur : ${esc(o.error)}</span>` : ""}</div>${o.state === "building" ? this._offBar(o.progress) : ""}${o.state === "missing" ? '<div class="s">Environ 1,6 Go lus en flux, plusieurs minutes.</div>' : ""}<p><button data-a="refreshoff" ${o.state === "building" ? "disabled" : ""}>${o.state === "missing" ? "Télécharger" : "Mettre à jour"}</button></p><div class="s">Données © contributeurs Open Food Facts, licence ODbL. Mise à jour automatique toutes les 7 jours une fois installée.</div><div class="s">Fruits et légumes frais : table Ciqual © Anses, licence CC BY 4.0.</div></div>`;
    const plural = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;
    const cards = s.freezers.map((f, k) => {
      const nl = s.locations.filter((l) => l.freezer_id === f.id).length, ni = s.items.filter((i) => i.freezer_id === f.id).length;
      return `<div class="card fzc"><div class="go" data-a="fzopen" data-id="${f.id}"><div style="flex:1;min-width:0"><div class="n">${esc(f.name)}</div><div class="s">${K(s, f.id).Name} · ${plural(nl, K(s, f.id).loc)} · ${plural(ni, "produit")}</div></div><span class="s">${svg(I.chev, 20)}</span></div>
        <div style="display:flex;flex-direction:column;gap:4px"><button class="ib sec" data-a="fzup" data-id="${f.id}" aria-label="Monter ${esc(f.name)}" ${k === 0 ? "disabled" : ""}>${svg(I.up, 20)}</button><button class="ib sec" data-a="fzdown" data-id="${f.id}" aria-label="Descendre ${esc(f.name)}" ${k === s.freezers.length - 1 ? "disabled" : ""}>${svg(I.down, 20)}</button></div></div>`;
    }).join("");
    const nmod = Object.keys(s.durations).filter((c) => s.durations[c] !== s.default_durations[c]).length + Object.keys(s.durations_fridge).filter((c) => s.durations_fridge[c] !== s.default_durations_fridge[c]).length;
    return `${offBlock}<h2>Appareils</h2>${cards}<p><button data-a="addfzpage" style="width:100%;min-height:48px">Ajouter un appareil</button></p>
      <h2>Conservation</h2><div class="card fzc"><div class="go" data-a="go" data-v="durations"><div style="flex:1"><div class="n">Durées de conservation</div><div class="s">${plural(Object.keys(s.durations).length, "catégorie")} · ${nmod} modifiée${nmod > 1 ? "s" : ""}</div></div><span class="s">${svg(I.chev, 20)}</span></div></div>
      <div class="card fzc"><div class="go" data-a="go" data-v="favorites"><div style="flex:1"><div class="n">Favoris</div><div class="s">${plural(s.favorites.length, "favori")}</div></div><span class="s">${svg(I.chev, 20)}</span></div></div>`;
  }

  _favorites(s) {
    if (!s.favorites.length) return '<div class="empty">Aucun favori.<br><span class="s">Ajoutez-en depuis le détail d\'un produit ou à l\'ajout.</span></div>';
    const rows = s.favorites.map((f) => {
      const th = f.image ? `<img class="th" src="${esc(f.image)}" alt="">` : `<span class="th">${CAT_ICONS[f.category] || CAT_ICONS.autre}</span>`;
      return `<div class="it">${th}<div style="flex:1;min-width:0"><div class="n">${esc(f.name)}</div><div class="s">${esc([f.brand, CAT_LABELS[f.category]].filter(Boolean).join(" · "))}</div></div><button class="ib danger" data-a="favdel" data-id="${f.id}" aria-label="Supprimer ${esc(f.name)}">${svg(I.x, 20)}</button></div>`;
    }).join("");
    return `<div class="card" style="padding:0;overflow:hidden">${rows}</div>`;
  }

  _freezer(s) {
    const f = s.freezers.find((x) => x.id === this.fzId);
    const locs = s.locations.filter((l) => l.freezer_id === f.id);
    const ni = s.items.filter((i) => i.freezer_id === f.id).length, K1 = K(s, f.id);
    const rows = locs.map((l, k) => {
      const n = s.items.filter((i) => i.location_id === l.id).length;
      return `<div class="dw"><input data-ch="locname" data-id="${l.id}" value="${esc(l.name)}" aria-label="Nom (${K1.loc})"><div class="r2"><span class="s">${n} produit${n > 1 ? "s" : ""}</span>
        <button class="ib sec" data-a="locup" data-id="${l.id}" aria-label="Monter ${esc(l.name)}" ${k === 0 ? "disabled" : ""}>${svg(I.up, 20)}</button><button class="ib sec" data-a="locdown" data-id="${l.id}" aria-label="Descendre ${esc(l.name)}" ${k === locs.length - 1 ? "disabled" : ""}>${svg(I.down, 20)}</button>
        <button class="ib danger" data-a="locdel" data-id="${l.id}" aria-label="Supprimer ${esc(l.name)}">${svg(I.x, 20)}</button></div></div>`;
    }).join("");
    return `<label>Nom</label><input data-ch="fzname" data-id="${f.id}" value="${esc(f.name)}">
      <label for="fzkind">Type</label><select id="fzkind" data-ch="fzkind" data-id="${f.id}" ${ni ? "disabled" : ""}>${Object.entries(KINDS).map(([k, v]) => `<option value="${k}" ${k === kindOf(s, f.id) ? "selected" : ""}>${v.Name}</option>`).join("")}</select>${ni ? '<div class="s">Le type ne peut changer que si l\'appareil est vide.</div>' : ""}
      <div class="s" style="margin-top:6px">Enregistré automatiquement · ${locs.length} ${K1.loc}${locs.length > 1 ? "s" : ""} · ${ni} produit${ni > 1 ? "s" : ""}</div>
      <h2>${K1.Loc}s</h2><div class="card" style="padding:0;overflow:hidden">${rows}<div class="dw"><div class="row"><input data-newloc="${f.id}" placeholder="${K1.newLoc}" aria-label="${K1.newLoc}"><button class="ib" data-a="addloc" data-id="${f.id}" aria-label="${K1.addLoc}">${svg(I.plus, 24)}</button></div></div></div>
      <p style="margin-top:20px"><button class="outline" style="width:100%;min-height:48px" data-a="fzdel" data-id="${f.id}" ${s.freezers.length < 2 ? "disabled" : ""}>Supprimer cet appareil</button></p>
      <div class="s" style="text-align:center">${s.freezers.length < 2 ? "Impossible de supprimer le dernier appareil." : ni ? `${ni > 1 ? `Les ${ni} produits devront être déplacés.` : "Le produit devra être déplacé."}` : ""}</div>`;
  }

  _newfz() {
    const { name, cnt, kind } = this.nf, K1 = KINDS[kind];
    const chips = Array.from({ length: cnt }, (_, k) => `<span class="chip" style="margin:0;background:var(--secondary-background-color);color:var(--primary-text-color);font-weight:400;font-size:13px;padding:6px 12px;border-radius:16px">${K1.Loc} ${k + 1}</span>`).join("");
    return `<label for="nfkind">Type</label><select id="nfkind">${Object.entries(KINDS).map(([k, v]) => `<option value="${k}" ${k === kind ? "selected" : ""}>${v.Name}</option>`).join("")}</select>
      <label>Nom</label><input id="nfname" value="${esc(name)}" placeholder="Ex. ${K1.Name} ${kind === "fridge" ? "cuisine" : "cave"}">
      <label>Nombre de ${K1.loc}s</label><div class="step"><button type="button" class="sec" data-a="nfminus" aria-label="Retirer ${K1.theLoc === "l'étagère" ? "une étagère" : "un tiroir"}">−</button><input id="nfcnt" type="number" min="0" max="20" value="${cnt}" readonly><button type="button" class="sec" data-a="nfplus" aria-label="Ajouter ${K1.theLoc === "l'étagère" ? "une étagère" : "un tiroir"}">+</button></div>
      <label>${K1.Loc}s créés (renommables ensuite)</label><div class="chips">${chips || '<span class="s">Aucun</span>'}</div>
      <div class="acts" style="margin-top:16px"><button data-a="nfcreate">Créer l'appareil</button><button class="sec" data-a="back">Annuler</button></div>`;
  }

  _durations(s) {
    const section = (kind, cur, def) => {
      const rows = Object.entries(CAT_LABELS).map(([k, v]) => {
        const mod = cur[k] !== def[k];
        return `<div class="durr"><div style="flex:1;min-width:0"><div class="n">${v}</div>${mod ? '<span class="chip soon" style="margin-top:4px">Modifiée</span>' : ""}</div>
        <div style="display:flex;flex-direction:column;align-items:flex-end;gap:2px"><div class="row" style="gap:6px"><input data-ch="dur" data-kind="${kind}" data-id="${k}" type="number" min="1" max="3650" value="${cur[k]}" aria-label="${v} : durée en jours (${KINDS[kind].name})"><span class="s">j</span></div>
        ${mod ? `<button class="sec" data-a="durreset" data-kind="${kind}" data-id="${k}" style="background:none;color:var(--primary-color);min-height:44px">Défaut : ${def[k]} j</button>` : '<span class="s" style="padding:0 12px">Défaut</span>'}</div></div>`;
      }).join("");
      return `<h2>${KINDS[kind].Name}</h2><div class="card" style="padding:0">${rows}</div>`;
    };
    return `<p class="s">Durée utilisée pour calculer la date d'expiration des produits ajoutés. Au réfrigérateur, la date de l'emballage prime : saisissez-la dans « Expire le ». Une durée modifiée ne s'applique qu'aux futurs produits.</p>${section("freezer", s.durations, s.default_durations)}${section("fridge", s.durations_fridge, s.default_durations_fridge)}<p class="s">Seuil d'alerte : ${s.threshold_days} j au congélateur (Paramètres de l'intégration), ${s.fridge_threshold_days} j au réfrigérateur.</p>`;
  }

  _sheet(s) {
    const sh = this.sheet;
    if (!sh) return "";
    const isFz = sh.kind === "freezer";
    const obj = (isFz ? s.freezers : s.locations).find((x) => x.id === sh.id);
    if (!obj) { this.sheet = null; return ""; }
    const n = s.items.filter((i) => (isFz ? i.freezer_id : i.location_id) === sh.id).length;
    const dests = s.freezers.filter((f) => !isFz || f.id !== sh.id);
    const tfz = dests.some((f) => f.id === sh.tfz) ? sh.tfz : isFz ? dests[0].id : obj.freezer_id;
    const locs = s.locations.filter((l) => l.freezer_id === tfz && l.id !== sh.id);
    const mode = isFz ? "move" : sh.mode || "unplaced";
    const KO = K(s, isFz ? sh.id : obj.freezer_id), KT = K(s, tfz); // KO : vocabulaire de l'appareil supprimé ou d'origine, KT : de la destination
    const cross = n && (isFz || mode === "move") && kindOf(s, isFz ? sh.id : obj.freezer_id) !== kindOf(s, tfz);
    const opts = (list, cur) => list.map((x) => `<option value="${x.id}" ${x.id === cur ? "selected" : ""}>${esc(x.name)}</option>`).join("");
    const where = `<div class="row"><div><label>Appareil</label><select data-sh="tfz">${opts(dests, tfz)}</select></div><div><label>${KT.Loc}</label><select data-sh="tloc"><option value="">—</option>${opts(locs, sh.tloc)}</select></div></div>`;
    let body;
    if (!n) body = `<p class="s">Il est vide.</p>`;
    else if (isFz) body = `<p class="s">${n} produit${n > 1 ? "s" : ""} se trouve${n > 1 ? "nt" : ""} dans cet appareil. Choisissez où les ranger.</p>${where}`;
    else body = `<p class="s">${n} produit${n > 1 ? "s" : ""} se trouve${n > 1 ? "nt" : ""} dans ${KO.thisLoc}. Choisissez où les ranger.</p>
      <label class="rd"><input type="radio" name="mode" data-sh="mode" value="unplaced" ${mode === "unplaced" ? "checked" : ""}><span>Les laisser sans ${KO.loc}</span></label>
      <label class="rd"><input type="radio" name="mode" data-sh="mode" value="move" ${mode === "move" ? "checked" : ""}><span>Les déplacer vers…</span></label>${mode === "move" ? where : ""}`;
    return `<div class="sc" data-a="shcancel"></div><div class="sheet" role="dialog" aria-label="Confirmer la suppression"><h2>Supprimer ${isFz ? "l'appareil" : KO.theLoc} « ${esc(obj.name)} » ?</h2>${body}${cross ? '<p class="s">Le type change : les dates d\'expiration des produits seront recalculées.</p>' : ""}
      <div class="acts"><button class="danger" data-a="shconfirm">${n ? `Supprimer et déplacer ${n} produit${n > 1 ? "s" : ""}` : "Supprimer"}</button><button class="sec" data-a="shcancel">Annuler</button></div></div>`;
  }

  _hits() {
    if (!this.results) return "";
    const h = this.results.map((r, i) => {
      const l2 = [r.brand, r.quantities?.length ? r.quantities.join(" · ") : r.quantity].filter(Boolean).join(" · ");
      const l3 = r.fav ? "Favori" : [r.generic, r.subcategory, r.store].filter(Boolean).join(" · ");
      return `<button class="sec" data-a="pick" data-i="${i}">${r.image ? `<img src="${esc(r.image)}" alt="" loading="lazy">` : ""}<span class="tx"><span class="t1">${r.fav ? '<span class="starm">★</span>' : ""}${esc(r.name)}</span>${l2 ? `<span class="t2">${esc(l2)}</span>` : ""}${l3 ? `<span class="t3">${esc(l3)}</span>` : ""}</span></button>`;
    }).join("");
    return h ? `<div class="sg">${h}</div>` : '<div class="s">Aucun résultat.</div>';
  }

  _bind() {
    const $ = (sel) => this.shadowRoot.querySelector(sel);
    const val = (sel) => $(sel)?.value ?? "";
    const s = this.state;
    const mvfz = $("#mvfz");
    if (mvfz) mvfz.onchange = () => { this.mv = { ...this._readMv(), location_id: "" }; this._rendered = null; this._render(true); };
    const mvq = $("#mvqty");
    if (mvq) mvq.onchange = () => { this.mv = this._readMv(); this._rendered = null; this._render(true); };
    const nfk = $("#nfkind");
    if (nfk) nfk.onchange = () => { this.nf = { ...this.nf, name: val("#nfname"), kind: nfk.value }; this._rendered = null; this._render(true); };
    const fzSel = $("#freezer");
    if (fzSel) fzSel.onchange = () => { this.draft = this._readDraft(); this.draft.freezer_id = fzSel.value; this.draft.location_id = ""; this._rendered = null; this._render(true); };
    const flt = $("#flt");
    if (flt) flt.oninput = () => { this.flt = flt.value; $("#fltreset").hidden = !this._filtered(); $("#lst").innerHTML = this._cards(this.state); this._bind(); }; // seul le bloc des cartes est refait : le focus reste dans le champ
    const nm = $("#name");
    if (nm && !this.draft.edit_id) { nm.oninput = () => this._suggestName(nm.value); nm.onkeydown = (e) => { if (e.key === "Escape" && this.nameSug.length) { this._nseq = (this._nseq || 0) + 1; this.nameSug = []; $("#nsug").innerHTML = ""; } }; }
    const q = $("#q");
    if (q) {
      q.onkeydown = (e) => { if (e.key === "Enter") { clearTimeout(this._deb); this._search(); } };
      // autocomplétion : recherche différée, mise à jour du seul bloc résultats (le focus de #q est conservé)
      q.oninput = () => {
        $("#qreset").hidden = !q.value && !this.results;
        clearTimeout(this._deb);
        this._deb = setTimeout(() => this._suggest(q.value), 150);
      };
    }
    this.shadowRoot.querySelectorAll("[data-sh]").forEach((el) => {
      el.onchange = () => { this.sheet[el.dataset.sh] = el.value; if (el.dataset.sh === "tfz") this.sheet.tloc = ""; this._render(true); };
    });
    this.shadowRoot.querySelectorAll("[data-ch]").forEach((el) => {
      el.onchange = async () => {
        const k = el.dataset.ch, id = el.dataset.id, v = el.value.trim();
        if (k === "dur") { const kind = el.dataset.kind, old = (kind === "fridge" ? s.durations_fridge : s.durations)[id], set = (days) => this._call("set_category_duration", { category: id, days, kind }); if (await set(Number(el.value))) this._notify("Durée enregistrée", () => set(old)); return; }
        if (k === "fzkind") { await this._call("update_freezer", { freezer_id: id, kind: el.value }); return; }
        const isFz = k === "fzname", old = (isFz ? s.freezers : s.locations).find((x) => x.id === id)?.name;
        if (!v || v === old) { el.value = old ?? ""; return; }
        const upd = (name) => this._call(isFz ? "update_freezer" : "update_location", isFz ? { freezer_id: id, name } : { location_id: id, name });
        if (await upd(v)) this._notify(`${isFz ? "Appareil" : "Emplacement"} renommé en « ${v} »`, () => upd(old));
      };
    });
    this.shadowRoot.querySelectorAll("[data-a]").forEach((el) => {
      el.onclick = async (ev) => {
        const inner = ev.target.closest("button");
        if (inner && inner !== el && el.contains(inner) && inner.dataset.a) return; // bouton interne : son propre handler agit
        const a = el.dataset.a, id = el.dataset.id;
        if (a === "menu") this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
        else if (a === "go") { this.view = el.dataset.v; this.err = ""; if (this.view === "add" && !this._keepDraft) { this.draft = {}; this.results = null; this.nameSug = []; } this._keepDraft = false; this._rendered = null; this._render(true); }
        else if (a === "fz") { this.freezer = id; this._render(true); }
        else if (a === "use") await this._consume(id);
        else if (a === "part") await this._consume(id, Number(el.dataset.q));
        else if (a === "more") { const i = s.items.find((x) => x.id === id); if (i && !i.left) await this._call("update_item", { item_id: id, qty: i.qty + 1 }); }
        else if (a === "fltreset") { const typing = !!this.flt; this.flt = ""; this.freezer = "all"; this._render(true); if (typing) this.shadowRoot.querySelector("#flt")?.focus(); }
        else if (a === "favdel") {
          const f = s.favorites.find((x) => x.id === id);
          if (f && (await this._call("remove_favorite", { favorite_id: id }))) {
            const data = { name: f.name, category: f.category };
            if (f.brand) data.brand = f.brand;
            if (f.image) data.image = f.image;
            this._notify("Favori supprimé", () => this._call("add_favorite", data));
          }
        }
        else if (a === "favtoggle") { const i = s.items.find((x) => x.id === id); if (i) await this._favToggle(i); }
        else if (a === "detail") { this.detailId = id; this.view = "detail"; this.err = ""; this._rendered = null; this._render(true); }
        else if (a === "back") this._back(["freezer", "newfz", "durations", "favorites"].includes(this.view) ? "manage" : this.view === "move" || (this.view === "add" && this.draft.edit_id) ? "detail" : "list");
        else if (a === "tgl") { this.closed.has(id) ? this.closed.delete(id) : this.closed.add(id); this._render(true); }
        else if (a === "hist") { this.view = "history"; this.history = null; this.err = ""; this._rendered = null; this._render(true); this._loadHistory(); }
        else if (a === "undo") await this._undo();
        else if (a === "qminus" || a === "qplus") { const q = $("#qty"); q.value = Math.max(1, (Number(q.value) || 1) + (a === "qplus" ? 1 : -1)); }
        else if (a === "del") {
          const i = s.items.find((x) => x.id === id);
          if (await this._call("remove_item", { item_id: id })) {
            if (this.view === "detail") this._back("list");
            if (i) { // annuler recrée le produit (nouvel id)
              const data = { name: i.name, category: i.category, qty: i.qty, freezer_id: i.freezer_id, frozen_on: i.frozen_on, expires_on: i.expires_on };
              for (const k of ["brand", "image", "unit", "location_id", "left"]) if (i[k]) data[k] = i[k];
              this._notify("Produit supprimé", () => this._call("add_item", data));
            }
          }
        }
        else if (a === "edit") { const i = s.items.find((x) => x.id === id); this.draft = { edit_id: id, left: i.left, image: i.image, unit: i.unit, name: i.name, brand: i.brand, category: i.category, qty: i.qty, freezer_id: i.freezer_id, location_id: i.location_id || "", frozen_on: i.frozen_on, expires_on: i.expires_on }; this.results = null; this.view = "add"; this._rendered = null; this._render(true); }
        else if (a === "dup") { const i = s.items.find((x) => x.id === id); this.draft = { image: i.image, unit: i.unit, name: i.name, brand: i.brand, category: i.category, qty: i.qty, freezer_id: i.freezer_id, location_id: i.location_id || "" }; this.view = "add"; this._rendered = null; this._render(true); }
        else if (a === "fav") { const f = s.favorites.find((x) => x.id === id); this.draft = { ...this._readDraft(), q: "", name: f.name, brand: f.brand, category: f.category, image: f.image }; this.results = null; this.nameSug = []; this._rendered = null; this._render(true); }
        else if (a === "search") await this._search();
        else if (a === "scan") await this._scan();
        else if (a === "scancancel") this._stopScan();
        else if (a === "rmimg") { this.draft = { ...this._readDraft(), image: "" }; this._rendered = null; this._render(true); }
        else if (a === "qreset") { clearTimeout(this._deb); this.draft.q = ""; this.results = null; const q = $("#q"); q.value = ""; $("#res").innerHTML = ""; el.hidden = true; q.focus(); }
        else if (a === "nclose") { this._nseq = (this._nseq || 0) + 1; this.nameSug = []; $("#nsug").innerHTML = ""; }
        else if (a === "npick") { this._nseq = (this._nseq || 0) + 1; const f = this.nameSug[Number(el.dataset.i)]; this.nameSug = []; this.draft = { ...this._readDraft(), q: "", name: f.name, brand: f.brand || "", category: f.category, image: f.image }; this.results = null; this._rendered = null; this._render(true); }
        else if (a === "pick") { const r = this.results[Number(el.dataset.i)]; this.draft = { ...this._readDraft(), q: "", name: r.name, brand: r.brand, category: r.category, image: r.image }; this.results = null; this.nameSug = []; this._rendered = null; this._render(true); }
        else if (a === "refreshoff") await this._call("refresh_off_db", {});
        else if (a === "save") await this._save();
        else if (a === "mvopen") { const i = s.items.find((x) => x.id === id); this.mv = { freezer_id: i.freezer_id, location_id: i.location_id || "", qty: i.qty }; this.view = "move"; this.err = ""; this._rendered = null; this._render(true); }
        else if (a === "mvminus" || a === "mvplus") { const cur = this._readMv(); this.mv = { ...cur, qty: this._clampMv(cur.qty + (a === "mvplus" ? 1 : -1)) }; this._rendered = null; this._render(true); }
        else if (a === "mvdo") {
          const m = this._readMv(), data = { item_id: this.detailId, freezer_id: m.freezer_id, qty: m.qty };
          if (m.location_id) data.location_id = m.location_id;
          if (await this._call("move_item", data)) {
            const it = s.items.find((x) => x.id === this.detailId);
            this._flash(`${it.name} : ${m.qty} déplacé${m.qty > 1 ? "s" : ""} vers ${s.freezers.find((f) => f.id === m.freezer_id).name}`);
            this._home();
          }
        }
        else if (a === "fzopen") { this.fzId = id; this.view = "freezer"; this.err = ""; this._rendered = null; this._render(true); }
        else if (a === "fzup" || a === "fzdown") await this._reorder("reorder_freezers", {}, s.freezers, id, a === "fzup" ? -1 : 1);
        else if (a === "locup" || a === "locdown") await this._reorder("reorder_locations", { freezer_id: this.fzId }, s.locations.filter((l) => l.freezer_id === this.fzId), id, a === "locup" ? -1 : 1);
        else if (a === "addfzpage") { this.nf = { name: "", cnt: 3, kind: "freezer" }; this.view = "newfz"; this.err = ""; this._rendered = null; this._render(true); }
        else if (a === "nfminus" || a === "nfplus") { this.nf = { name: val("#nfname"), kind: this.nf.kind, cnt: Math.max(0, Math.min(20, this.nf.cnt + (a === "nfplus" ? 1 : -1))) }; this._rendered = null; this._render(true); }
        else if (a === "nfcreate") {
          const name = val("#nfname").trim();
          if (!name) { this.nf.name = ""; this.err = "Le nom est obligatoire"; this._rendered = null; this._render(true); return; }
          const res = await this._call("add_freezer", { name, kind: this.nf.kind }, true);
          if (!res) return;
          for (let k = 1; k <= this.nf.cnt; k++) await this._call("add_location", { freezer_id: res.id, name: `${KINDS[this.nf.kind].Loc} ${k}` });
          this._back("manage");
        }
        else if (a === "addloc") { const n = val(`[data-newloc="${id}"]`).trim(); if (n) await this._call("add_location", { freezer_id: id, name: n }); }
        else if (a === "locdel") {
          if (s.items.some((i) => i.location_id === id)) { this.sheet = { kind: "location", id }; this._render(true); }
          else await this._call("remove_location", { location_id: id });
        }
        else if (a === "fzdel") { this.sheet = { kind: "freezer", id }; this._render(true); }
        else if (a === "shcancel") { this.sheet = null; this._render(true); }
        else if (a === "shconfirm") await this._confirmDelete();
        else if (a === "durreset") { const kind = el.dataset.kind; await this._call("set_category_duration", { category: id, days: (kind === "fridge" ? s.default_durations_fridge : s.default_durations)[id], kind }); }
      };
    });
  }
  async _reorder(service, extra, list, id, dir) {
    const ids = list.map((x) => x.id), i = ids.indexOf(id), j = i + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await this._call(service, { ...extra, ids });
  }

  async _confirmDelete() {
    const sh = this.sheet, s = this.state;
    const isFz = sh.kind === "freezer";
    const n = s.items.filter((i) => (isFz ? i.freezer_id : i.location_id) === sh.id).length;
    const data = isFz ? { freezer_id: sh.id } : { location_id: sh.id };
    if (n && (isFz || sh.mode === "move")) {
      const tfz = sh.tfz || (isFz ? s.freezers.find((f) => f.id !== sh.id).id : s.locations.find((l) => l.id === sh.id).freezer_id);
      data.move_to_freezer_id = tfz;
      if (sh.tloc) data.move_to_location_id = sh.tloc;
    }
    if (!(await this._call(isFz ? "remove_freezer" : "remove_location", data))) { this.sheet = null; this._render(true); return; }
    this.sheet = null;
    if (isFz) { if (this.freezer === sh.id) this.freezer = "all"; this.fzId = null; this._back("manage"); return; }
    this._rendered = null; this._render(true);
  }

  // favoris correspondant à la saisie (mêmes règles que le filtre : sans accents, tolérant aux fautes)
  _favMatches(query) {
    const toks = norm(query).split(/\s+/).filter(Boolean);
    if (!toks.length) return [];
    return this.state.favorites.filter((f) => { const h = norm(`${f.name} ${f.brand || ""}`); return toks.every((t) => fuzzy(t, h)); }).slice(0, 5);
  }

  // favoris d'abord, puis résultats Open Food Facts (sans ceux qui doublonnent un favori)
  _combine(query, off) {
    const favs = this._favMatches(query).map((f) => ({ ...f, fav: true }));
    const k = (x) => `${norm(x.name).trim()}|${norm(x.brand).trim()}`, have = new Set(favs.map(k));
    return [...favs, ...off.filter((r) => !have.has(k(r)))];
  }

  async _suggest(query) {
    let off = [];
    if (query.trim().length >= 2) {
      // indicateur seulement si la réponse tarde (sinon la liste clignote à chaque frappe)
      const slow = setTimeout(() => {
        const box0 = this.shadowRoot.querySelector("#res");
        if (box0 && this.shadowRoot.querySelector("#q")?.value === query) box0.innerHTML = '<div class="s">Recherche…</div>';
      }, 300);
      try { off = await this._hass.callWS({ type: "fridge_manager/search", query }); } catch (e) { off = []; }
      clearTimeout(slow);
      if (this.shadowRoot.querySelector("#q")?.value !== query) return; // réponse périmée
    }
    const res = this._combine(query, off);
    this.results = query.trim().length >= 2 || res.length ? res : null;
    const box = this.shadowRoot.querySelector("#res");
    if (box) { box.innerHTML = this._hits(); this._bind(); }
  }
  _canScan() { return !!navigator.mediaDevices?.getUserMedia; }
  // BarcodeDetector natif (Chrome) sinon zxing-wasm embarqué (Firefox, Safari), chargé à la demande
  async _detector() {
    if ("BarcodeDetector" in window) {
      const det = new BarcodeDetector({ formats: ["ean_13", "ean_8", "upc_a", "upc_e"] });
      return async (video) => (await det.detect(video))[0]?.rawValue;
    }
    const base = new URL("vendor/zxing/", import.meta.url);
    const zx = await import(new URL("es/reader/index.js", base).href);
    zx.setZXingModuleOverrides({ locateFile: (f, prefix) => (f.endsWith(".wasm") ? new URL(f, base).href : prefix + f) });
    const cv = document.createElement("canvas"), ctx = cv.getContext("2d", { willReadFrequently: true });
    return async (video) => {
      if (!video.videoWidth) return undefined;
      cv.width = video.videoWidth; cv.height = video.videoHeight;
      ctx.drawImage(video, 0, 0);
      return (await zx.readBarcodes(ctx.getImageData(0, 0, cv.width, cv.height), { formats: ["EAN-13", "EAN-8", "UPC-A", "UPC-E"], maxNumberOfSymbols: 1 }))[0]?.text;
    };
  }
  _stopScan() {
    this._scanning = false; this._scanBusy = false;
    this._stream?.getTracks().forEach((t) => t.stop()); this._stream = null;
    const ov = this.shadowRoot.querySelector("#scanov");
    if (ov) { ov.remove(); this.shadowRoot.querySelector("[data-a=scan]")?.focus(); }
  }
  async _scan() {
    if (this._scanBusy) return; // double appui pendant la demande de permission
    this._scanBusy = true;
    this.draft = this._readDraft(); this.err = "";
    const fail = (msg) => { this._stopScan(); this.err = msg; this._rendered = null; this._render(true); };
    try { this._stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }); }
    catch (e) { return fail(e.name === "NotAllowedError" ? "Autorisez l'accès à la caméra pour scanner." : e.name === "NotFoundError" ? "Aucune caméra détectée." : "Caméra indisponible."); }
    const ov = document.createElement("div");
    ov.id = "scanov"; ov.setAttribute("role", "dialog"); ov.setAttribute("aria-modal", "true"); ov.setAttribute("aria-label", "Scanner un code-barres");
    ov.innerHTML = '<div class="vw"><video playsinline muted></video><div class="frame"></div></div><div class="s" id="scanmsg" role="status" style="color:#fff">Chargement du lecteur…</div><button data-a="scancancel">Annuler</button>';
    ov.onkeydown = (e) => { if (e.key === "Escape") this._stopScan(); };
    this.shadowRoot.appendChild(ov); this._bind();
    ov.querySelector("button").focus();
    const video = ov.querySelector("video");
    video.srcObject = this._stream; await video.play().catch(() => {});
    let detect;
    try { detect = await this._detector(); }
    catch (e) { console.warn("fridge_manager: lecteur de code-barres", e); if (ov.isConnected) fail("Lecteur de code-barres indisponible."); return; }
    if (!ov.isConnected) return; // annulé pendant le chargement
    ov.querySelector("#scanmsg").textContent = "Visez le code-barres";
    this._scanning = true;
    while (this._scanning) {
      let code;
      try { code = await detect(video); } catch (e) { /* image pas prête */ }
      if (code) { this._stopScan(); await this._barcode(code); return; }
      await new Promise((r) => setTimeout(r, 250));
    }
  }
  async _barcode(code) {
    this.draft = this._readDraft(); this.err = "";
    code = String(code || "").trim();
    let hit = null;
    try { hit = (await this._hass.callWS({ type: "fridge_manager/barcode", code })).hit; } catch (e) { this.err = e.message || String(e); }
    if (hit) this.draft = { ...this.draft, q: "", name: hit.name, brand: hit.brand, category: hit.category, image: hit.image };
    else if (!this.err) { this._flash(this.state.off.state === "ready" ? `Code ${code} introuvable dans Open Food Facts` : `Code ${code} inconnu : base Open Food Facts non installée`); }
    this.results = null; this.nameSug = []; this._rendered = null; this._render(true);
  }
  async _search() {
    this.draft = this._readDraft();
    this.err = "";
    const box = this.shadowRoot.querySelector("#res");
    if (box) box.innerHTML = '<div class="s">Recherche…</div>';
    const q = this.draft.q || "";
    try { this.results = this._combine(q, await this._hass.callWS({ type: "fridge_manager/search", query: q })); }
    catch (e) { this.err = e.message || String(e); this.results = this._combine(q, []); }
    this._rendered = null; this._render(true);
  }
  // autocomplétion du champ Nom (bloc #nsug seul, le focus reste dans le champ) : favoris tout de suite, puis Ciqual seul (pas OFF) après une courte pause
  _suggestName(value) {
    const seq = this._nseq = (this._nseq || 0) + 1;
    clearTimeout(this._ndeb);
    const show = () => { const box = this.shadowRoot.querySelector("#nsug"); if (box) { box.innerHTML = this._nameSug(); this._bind(); } };
    this.nameSug = this._favMatches(value).map((f) => ({ ...f, fav: true }));
    show();
    if (value.trim().length < 2) return;
    this._ndeb = setTimeout(async () => {
      let off = [];
      try { off = await this._hass.callWS({ type: "fridge_manager/search", query: value, ciqual_only: true }); } catch (e) { return; }
      if (seq !== this._nseq) return; // frappe ou sélection plus récente
      const all = this._combine(value, off); // au plus 3 favoris, pour laisser la place à Ciqual
      this.nameSug = [...all.filter((x) => x.fav).slice(0, 3), ...all.filter((x) => !x.fav)].slice(0, 6);
      show();
    }, 250);
  }
  _offProgress(p) {
    if (!p) return "Démarrage…";
    const n = `${(p.kept || 0).toLocaleString("fr-FR")} produits retenus`;
    if (p.phase === "index") return `Indexation de la recherche… ${n}. Encore quelques minutes.`;
    return `Téléchargement${p.fraction != null ? ` ${Math.round(p.fraction * 100)} %` : ""} · ${n} (étape 1/2)`;
  }
  _offBar(p) {
    const f = !p ? 0 : p.phase === "index" ? 1 : p.fraction;
    return `<div class="bar"><i style="width:${f == null ? 100 : Math.round(f * 100)}%"></i></div>`;
  }
  _nameSug() {
    if (!this.nameSug?.length) return "";
    return `<button class="ib sec" data-a="nclose" aria-label="Masquer les suggestions">${svg(I.x, 20)}</button>` + this.nameSug.map((f, i) => `<button class="sec" data-a="npick" data-i="${i}">${f.fav ? '<span class="starm">★</span>' : ""}${f.image ? `<img src="${esc(f.image)}" alt="" loading="lazy">` : ""}${esc(f.name)}${f.brand ? " · " + esc(f.brand) : ""}</button>`).join("");
  }
  _readDraft() {
    const v = (id) => this.shadowRoot.querySelector(id)?.value ?? "";
    return { ...this.draft, q: v("#q") || this.draft.q, name: v("#name"), brand: v("#brand"), category: v("#category"), qty: Number(v("#qty")) || 1, ...(this.draft.left ? { left: Number(v("#left")) || this.draft.left } : {}), unit: v("#unit") || undefined, freezer_id: v("#freezer"), location_id: v("#location"), frozen_on: v("#frozen"), expires_on: v("#expires") };
  }
  async _save() {
    const d = this._readDraft();
    if (d.edit_id) {
      const upd = { item_id: d.edit_id, name: d.name, brand: d.brand, category: d.category, qty: d.qty, unit: d.unit, image: d.image || "" }; // "" efface l'image
      if (d.left) upd.left = d.left;
      if (d.frozen_on) upd.frozen_on = d.frozen_on;
      if (d.expires_on) upd.expires_on = d.expires_on;
      const mv = { item_id: d.edit_id, freezer_id: d.freezer_id };
      if (d.location_id) mv.location_id = d.location_id;
      if ((await this._call("update_item", upd)) && (await this._call("move_item", mv))) { this._flash(`${d.name} : modifié`); this._home(); }
      return;
    }
    const data = { name: d.name, category: d.category, qty: d.qty, unit: d.unit, freezer_id: d.freezer_id, frozen_on: d.frozen_on };
    if (d.brand) data.brand = d.brand;
    if (d.image) data.image = d.image;
    if (d.location_id) data.location_id = d.location_id;
    if (d.expires_on) data.expires_on = d.expires_on;
    if (await this._call("add_item", data)) {
      if (this.shadowRoot.querySelector("#savefav")?.checked) await this._call("add_favorite", { name: d.name, category: d.category, brand: d.brand || undefined, image: d.image || undefined });
      this._flash(`${d.name} : ${d.qty} ajouté${d.qty > 1 ? "s" : ""}`);
      this._home();
    }
  }
}
if (!customElements.get("fridge-manager-panel")) customElements.define("fridge-manager-panel", FridgeManagerPanel); // idempotent : le module peut être rechargé
