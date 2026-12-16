// Panneau Fridge Manager : JS natif, sans build. Lecture via WebSocket (subscribe), écriture via services.
const CAT_LABELS = {
  viande: "Viande", volaille: "Volaille", poisson: "Poisson", legumes: "Légumes", fruits: "Fruits",
  plats_cuisines: "Plats cuisinés", pain: "Pain", produits_laitiers: "Produits laitiers", glaces: "Glaces", autre: "Autre",
};
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const days = (iso, today) => Math.round((new Date(iso + "T00:00") - new Date(today + "T00:00")) / 864e5);

const STYLE = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,sans-serif);min-height:100%}
*{box-sizing:border-box}
header{display:flex;align-items:center;gap:8px;padding:12px 16px;background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);position:sticky;top:0;z-index:2}
header h1{font-size:20px;margin:0;flex:1}
main{max-width:720px;margin:0 auto;padding:12px 16px 80px}
button{font:inherit;border:0;border-radius:8px;padding:8px 12px;background:var(--primary-color);color:var(--text-primary-color,#fff);cursor:pointer}
button.sec{background:var(--secondary-background-color);color:var(--primary-text-color)}
button.danger{background:var(--error-color,#c00)}
button.ico{padding:6px 10px}
header button{background:rgba(255,255,255,.2)}
.tabs{display:flex;gap:6px;overflow-x:auto;padding-bottom:8px}
.tabs button{white-space:nowrap}.tabs button.on{outline:2px solid var(--primary-color)}
.card{background:var(--card-background-color);border-radius:12px;padding:12px;margin:8px 0;box-shadow:var(--ha-card-box-shadow,0 1px 3px rgba(0,0,0,.2))}
.item{display:flex;align-items:center;gap:10px}.item img{width:44px;height:44px;object-fit:cover;border-radius:6px}
.item .t{flex:1;min-width:0}.item .n{font-weight:600}.item .s{font-size:13px;color:var(--secondary-text-color)}
.exp{color:var(--success-color,#2a2)}.soon{color:var(--warning-color,#e80)}.over{color:var(--error-color,#c00);font-weight:600}
label{display:block;margin:10px 0 2px;font-size:13px;color:var(--secondary-text-color)}
input,select{width:100%;padding:10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color);color:var(--primary-text-color);font:inherit}
.row{display:flex;gap:8px;align-items:center}.row>*{flex:1}.row>button{flex:0 0 auto}
.photo{display:block;max-width:100%;max-height:40vh;margin:0 auto 12px;border-radius:8px;object-fit:contain}.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chips button{padding:4px 10px;border-radius:16px}.chips button:has(img){display:inline-flex;align-items:center;gap:8px;text-align:left}.chips button img{width:32px;height:32px;object-fit:cover;border-radius:4px;flex:none}
.err{background:var(--error-color,#c00);color:#fff;padding:10px;border-radius:8px;margin:8px 0}
.empty{text-align:center;color:var(--secondary-text-color);padding:32px 0}
h2{font-size:16px;margin:16px 0 4px}
`;

class FridgeManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.state = null; this.view = "list"; this.freezer = "all"; this.err = ""; this.draft = {}; this.results = null;
    this._unsub = null;
  }
  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    if (first) this._subscribe();
  }
  set narrow(v) { if (this._narrow !== v) { this._narrow = v; if (this.state) { this._rendered = null; this._render(true); } } }
  set route(_) {}
  set panel(_) {}
  disconnectedCallback() { if (this._unsub) { this._unsub(); this._unsub = null; this._hass = null; } }

  async _subscribe() {
    this._unsub = await this._hass.connection.subscribeMessage((s) => { this.state = s; this._render(); }, { type: "fridge_manager/subscribe" });
  }
  async _call(service, data) {
    this.err = "";
    try { return await this._hass.callService("fridge_manager", service, data); }
    catch (e) { this.err = e.message || String(e); this._render(true); return null; }
  }

  _render(force) {
    const s = this.state;
    if (!s) { this.shadowRoot.innerHTML = `<style>${STYLE}</style><main class="empty">Chargement…</main>`; return; }
    if (this.view === "add" && !force && this._rendered === "add") return; // ne pas écraser la saisie en cours
    this._rendered = this.view;
    const title = this.view === "add" && this.draft.edit_id ? "Modifier le produit" : { list: "Congélateurs", add: "Ajouter un produit", manage: "Gérer" }[this.view];
    const back = this.view !== "list" ? `<button data-a="go" data-v="list">←</button>` : this._narrow ? `<button data-a="menu">☰</button>` : "";
    const acts = this.view === "list" ? `<button data-a="go" data-v="manage">⚙</button><button data-a="go" data-v="add">＋</button>` : "";
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><header>${back}<h1>${title}</h1>${acts}</header><main>${this.err ? `<div class="err">${esc(this.err)}</div>` : ""}${this["_" + this.view](s)}</main>`;
    this._bind();
  }

  _list(s) {
    const tabs = [{ id: "all", name: "Tous" }, ...s.freezers].map((f) => `<button class="sec ${this.freezer === f.id ? "on" : ""}" data-a="fz" data-id="${f.id}">${esc(f.name)}</button>`).join("");
    const fzName = Object.fromEntries(s.freezers.map((f) => [f.id, f.name]));
    const locName = Object.fromEntries(s.locations.map((l) => [l.id, l.name]));
    const items = s.items.filter((i) => this.freezer === "all" || i.freezer_id === this.freezer).sort((a, b) => a.expires_on.localeCompare(b.expires_on));
    const rows = items.map((i) => {
      const d = days(i.expires_on, s.today);
      const cls = d < 0 ? "over" : d <= s.threshold_days ? "soon" : "exp";
      const when = d < 0 ? `périmé depuis ${-d} j` : d === 0 ? "expire aujourd'hui" : `dans ${d} j`;
      const place = [this.freezer === "all" ? fzName[i.freezer_id] : "", i.location_id ? locName[i.location_id] : ""].filter(Boolean).join(" · ");
      return `<div class="card item">${i.image ? `<img src="${esc(i.image)}" alt="">` : ""}<div class="t"><div class="n">${esc(i.name)} ×${i.qty}</div>
        <div class="s">${esc([i.brand, CAT_LABELS[i.category], place].filter(Boolean).join(" · "))}</div>
        <div class="s ${cls}">${esc(i.expires_on)} — ${when}</div></div>
        <button class="ico" data-a="use" data-id="${i.id}" title="Consommer 1">−1</button>
        <button class="ico sec" data-a="edit" data-id="${i.id}" title="Modifier">✎</button>
        <button class="ico sec" data-a="dup" data-id="${i.id}" title="Dupliquer">⧉</button>
        <button class="ico danger" data-a="del" data-id="${i.id}" title="Supprimer">✕</button></div>`;
    }).join("");
    return `<div class="tabs">${tabs}</div>${rows || '<div class="empty">Aucun produit.</div>'}`;
  }

  _add(s) {
    const d = this.draft;
    const fz = d.freezer_id || (this.freezer !== "all" ? this.freezer : s.freezers[0].id);
    const favs = s.favorites.map((f) => `<button class="sec" data-a="fav" data-id="${f.id}">${esc(f.name)}</button>`).join("");
    const fzOpts = s.freezers.map((f) => `<option value="${f.id}" ${f.id === fz ? "selected" : ""}>${esc(f.name)}</option>`).join("");
    const locOpts = `<option value="">—</option>` + s.locations.filter((l) => l.freezer_id === fz).map((l) => `<option value="${l.id}" ${l.id === d.location_id ? "selected" : ""}>${esc(l.name)}</option>`).join("");
    const catOpts = Object.entries(CAT_LABELS).map(([k, v]) => `<option value="${k}" ${k === (d.category || "autre") ? "selected" : ""}>${v} (${s.durations[k]} j)</option>`).join("");
    const today = new Date().toLocaleDateString("sv-SE");
    const off = s.off;
    const editing = !!d.edit_id;
    const search = editing ? "" : off.state === "ready"
      ? `<div class="row"><input id="q" placeholder="Rechercher dans Open Food Facts" value="${esc(d.q)}"><button data-a="search">Chercher</button></div><div id="res">${this._hits()}</div>`
      : `<div class="s">Recherche Open Food Facts indisponible : base non installée (⚙ Gérer pour la télécharger).</div>`;
    const photo = d.image ? `<img class="photo" src="${esc(d.image.replace(/\.100\.jpg$/, ".400.jpg"))}" onerror="this.onerror=null;this.src='${esc(d.image)}'" alt="">` : "";
    return `${photo}${search}${favs && !editing ? `<h2>Favoris</h2><div class="chips">${favs}</div>` : ""}
      <label>Nom</label><input id="name" value="${esc(d.name)}">
      <label>Marque</label><input id="brand" value="${esc(d.brand)}">
      <div class="row"><div><label>Catégorie</label><select id="category">${catOpts}</select></div><div><label>Quantité</label><input id="qty" type="number" min="1" value="${d.qty || 1}"></div></div>
      <div class="row"><div><label>Congélateur</label><select id="freezer">${fzOpts}</select></div><div><label>Tiroir</label><select id="location">${locOpts}</select></div></div>
      <div class="row"><div><label>Congelé le</label><input id="frozen" type="date" value="${d.frozen_on || today}"></div><div><label>Expire le ${editing ? "" : "(vide = auto)"}</label><input id="expires" type="date" value="${d.expires_on || ""}"></div></div>
      ${editing ? "" : '<label><input id="savefav" type="checkbox" style="width:auto"> Ajouter aux favoris</label>'}
      <p><button data-a="save">${editing ? "Enregistrer" : "Ajouter"}</button></p>`;
  }

  _manage(s) {
    const fz = s.freezers.map((f) => {
      const locs = s.locations.filter((l) => l.freezer_id === f.id).map((l) => `<div class="row"><input data-loc="${l.id}" value="${esc(l.name)}"><button class="ico sec" data-a="renloc" data-id="${l.id}">OK</button><button class="ico danger" data-a="delloc" data-id="${l.id}">✕</button></div>`).join("");
      return `<div class="card"><div class="row"><input data-fz="${f.id}" value="${esc(f.name)}"><button class="ico sec" data-a="renfz" data-id="${f.id}">OK</button><button class="ico danger" data-a="delfz" data-id="${f.id}">✕</button></div>
        ${locs}<div class="row"><input data-newloc="${f.id}" placeholder="Nouveau tiroir"><button class="ico sec" data-a="addloc" data-id="${f.id}">＋</button></div></div>`;
    }).join("");
    const dur = Object.entries(CAT_LABELS).map(([k, v]) => `<div class="row"><span>${v}</span><input data-dur="${k}" type="number" min="1" value="${s.durations[k]}"><button class="ico sec" data-a="setdur" data-id="${k}">OK</button></div>`).join("");
    const o = s.off;
    const offTxt = { missing: "Base non installée.", building: "Construction en cours (plusieurs minutes, ~1,6 Go téléchargés)…", ready: `${o.count.toLocaleString("fr-FR")} produits, mise à jour le ${esc((o.updated || "").slice(0, 10))}.` }[o.state];
    const offBlock = `<h2>Base Open Food Facts (France)</h2><div class="card"><div class="s">${offTxt}${o.error ? ` <span class="over">Erreur : ${esc(o.error)}</span>` : ""}</div><p><button data-a="refreshoff" ${o.state === "building" ? "disabled" : ""}>${o.state === "missing" ? "Télécharger" : "Mettre à jour"}</button></p><div class="s">Données © contributeurs Open Food Facts, licence ODbL. Mise à jour automatique toutes les 7 jours une fois installée.</div></div>`;
    return `${offBlock}<h2>Congélateurs et tiroirs</h2>${fz}<div class="row"><input id="newfz" placeholder="Nouveau congélateur"><button data-a="addfz">＋</button></div>
      <h2>Durées de conservation (jours)</h2><div class="card">${dur}</div><p class="s">Une durée modifiée ne s'applique qu'aux futurs produits. Seuil d'alerte : ${s.threshold_days} j (Paramètres de l'intégration).</p>`;
  }

  _hits() {
    if (!this.results) return "";
    const h = this.results.map((r, i) => `<button class="sec" data-a="pick" data-i="${i}">${r.image ? `<img src="${esc(r.image)}" alt="" loading="lazy">` : ""}${esc(r.name)}${r.brand ? " · " + esc(r.brand) : ""}${r.quantity ? " · " + esc(r.quantity) : ""}</button>`).join("");
    return h ? `<div class="chips">${h}</div>` : '<div class="s">Aucun résultat.</div>';
  }

  _bind() {
    const $ = (sel) => this.shadowRoot.querySelector(sel);
    const val = (sel) => $(sel)?.value ?? "";
    const s = this.state;
    const fzSel = $("#freezer");
    if (fzSel) fzSel.onchange = () => { this.draft = this._readDraft(); this.draft.freezer_id = fzSel.value; this.draft.location_id = ""; this._rendered = null; this._render(true); };
    const q = $("#q");
    if (q) {
      q.onkeydown = (e) => { if (e.key === "Enter") { clearTimeout(this._deb); this._search(); } };
      // autocomplétion : recherche différée, mise à jour du seul bloc résultats (le focus de #q est conservé)
      q.oninput = () => {
        clearTimeout(this._deb);
        this._deb = setTimeout(() => this._suggest(q.value), 250);
      };
    }
    this.shadowRoot.querySelectorAll("[data-a]").forEach((el) => {
      el.onclick = async () => {
        const a = el.dataset.a, id = el.dataset.id;
        if (a === "menu") this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
        else if (a === "go") { this.view = el.dataset.v; this.err = ""; if (this.view === "add" && !this._keepDraft) { this.draft = {}; this.results = null; } this._keepDraft = false; this._rendered = null; this._render(true); }
        else if (a === "fz") { this.freezer = id; this._render(true); }
        else if (a === "use") await this._call("consume_item", { item_id: id });
        else if (a === "del") await this._call("remove_item", { item_id: id });
        else if (a === "edit") { const i = s.items.find((x) => x.id === id); this.draft = { edit_id: id, image: i.image, name: i.name, brand: i.brand, category: i.category, qty: i.qty, freezer_id: i.freezer_id, location_id: i.location_id || "", frozen_on: i.frozen_on, expires_on: i.expires_on }; this.results = null; this.view = "add"; this._rendered = null; this._render(true); }
        else if (a === "dup") { const i = s.items.find((x) => x.id === id); this.draft = { image: i.image, name: i.name, brand: i.brand, category: i.category, qty: i.qty, freezer_id: i.freezer_id, location_id: i.location_id || "" }; this.view = "add"; this._rendered = null; this._render(true); }
        else if (a === "fav") { const f = s.favorites.find((x) => x.id === id); this.draft = { ...this._readDraft(), name: f.name, brand: f.brand, category: f.category, image: f.image }; this._rendered = null; this._render(true); }
        else if (a === "search") await this._search();
        else if (a === "pick") { const r = this.results[Number(el.dataset.i)]; this.draft = { ...this._readDraft(), name: r.name, brand: r.brand, category: r.category, image: r.image }; this._rendered = null; this._render(true); }
        else if (a === "refreshoff") await this._call("refresh_off_db", {});
        else if (a === "save") await this._save();
        else if (a === "addfz") { if (val("#newfz").trim()) await this._call("add_freezer", { name: val("#newfz") }); }
        else if (a === "renfz") await this._call("update_freezer", { freezer_id: id, name: val(`[data-fz="${id}"]`) });
        else if (a === "delfz") { if (await this._call("remove_freezer", { freezer_id: id }) && this.freezer === id) this.freezer = "all"; }
        else if (a === "addloc") { const n = val(`[data-newloc="${id}"]`).trim(); if (n) await this._call("add_location", { freezer_id: id, name: n }); }
        else if (a === "renloc") await this._call("update_location", { location_id: id, name: val(`[data-loc="${id}"]`) });
        else if (a === "delloc") await this._call("remove_location", { location_id: id });
        else if (a === "setdur") await this._call("set_category_duration", { category: id, days: Number(val(`[data-dur="${id}"]`)) });
      };
    });
  }
  async _suggest(query) {
    if (query.trim().length < 2) { this.results = null; }
    else {
      const box0 = this.shadowRoot.querySelector("#res");
      if (box0) box0.innerHTML = '<div class="s">Recherche…</div>';
      try { var r = await this._hass.callWS({ type: "fridge_manager/search", query }); } catch (e) { r = []; }
      if (this.shadowRoot.querySelector("#q")?.value !== query) return; // réponse périmée
      this.results = r;
    }
    const box = this.shadowRoot.querySelector("#res");
    if (box) { box.innerHTML = this._hits(); this._bind(); }
  }
  async _search() {
    this.draft = this._readDraft();
    this.err = "";
    try { this.results = await this._hass.callWS({ type: "fridge_manager/search", query: this.draft.q }); }
    catch (e) { this.err = e.message || String(e); this.results = []; }
    this._rendered = null; this._render(true);
  }
  _readDraft() {
    const v = (id) => this.shadowRoot.querySelector(id)?.value ?? "";
    return { ...this.draft, q: v("#q") || this.draft.q, name: v("#name"), brand: v("#brand"), category: v("#category"), qty: Number(v("#qty")) || 1, freezer_id: v("#freezer"), location_id: v("#location"), frozen_on: v("#frozen"), expires_on: v("#expires") };
  }
  async _save() {
    const d = this._readDraft();
    if (d.edit_id) {
      const upd = { item_id: d.edit_id, name: d.name, brand: d.brand, category: d.category, qty: d.qty };
      if (d.frozen_on) upd.frozen_on = d.frozen_on;
      if (d.expires_on) upd.expires_on = d.expires_on;
      const mv = { item_id: d.edit_id, freezer_id: d.freezer_id };
      if (d.location_id) mv.location_id = d.location_id;
      if ((await this._call("update_item", upd)) && (await this._call("move_item", mv))) { this.view = "list"; this.draft = {}; this._rendered = null; this._render(true); }
      return;
    }
    const data = { name: d.name, category: d.category, qty: d.qty, freezer_id: d.freezer_id, frozen_on: d.frozen_on };
    if (d.brand) data.brand = d.brand;
    if (d.image) data.image = d.image;
    if (d.location_id) data.location_id = d.location_id;
    if (d.expires_on) data.expires_on = d.expires_on;
    if (await this._call("add_item", data)) {
      if (this.shadowRoot.querySelector("#savefav")?.checked) await this._call("add_favorite", { name: d.name, category: d.category, brand: d.brand || undefined, image: d.image || undefined });
      this.view = "list"; this.draft = {}; this._rendered = null; this._render(true);
    }
  }
}
if (!customElements.get("fridge-manager-panel")) customElements.define("fridge-manager-panel", FridgeManagerPanel); // idempotent : le module peut être rechargé
