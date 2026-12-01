  /* agent:begin */
  // What an agent did to the person's arrangement (UAK-217). `uak dash ui` writes one file in the git directory; data.js carries it as agent_ui. This part
  // only reads it: it makes no request and grants nothing. Every field is checked again here, and every text goes into the page as text, never as markup.
  var AG_WHO = /^[a-z0-9][a-z0-9_-]{0,31}$/, AG_NAME = /^[a-z][a-z0-9-]{0,31}$/, AG_ACTS = ["place", "remove", "size", "move", "accent", "hide", "show", "title"], AG_TITLES = {};
  var AG_UNDO = "bash .uak/bin/uak dash ui --undo";
  function agTitleOk(v) { return typeof v === "string" && v.length >= 1 && v.length <= 40 && !/[\u0000-\u001f\u007f-\u009f\u2028\u2029\ud800-\udfff]/.test(v) && v === v.trim() && !/:\/\/|^\s*(javascript|data|vbscript|file):/i.test(v); }
  function agData(d) {
    var a = d && d.agent_ui;
    if (!a || typeof a !== "object" || typeof a.rev !== "number" || a.rev < 0 || Math.floor(a.rev) !== a.rev) return null;
    var titles = {}, log = [];
    if (a.titles && typeof a.titles === "object") Object.keys(a.titles).forEach(function (k) { if (AG_NAME.test(k) && agTitleOk(a.titles[k])) titles[k] = a.titles[k]; });
    (Array.isArray(a.log) ? a.log.slice(-20) : []).forEach(function (e) {
      if (!e || typeof e !== "object" || AG_ACTS.indexOf(e.act) < 0 || typeof e.name !== "string" || !AG_NAME.test(e.name) || typeof e.at !== "number" || e.at < 0) return;
      log.push({ who: typeof e.who === "string" && AG_WHO.test(e.who) ? e.who : "", act: e.act, name: e.name, at: e.at, size: e.act === "size" && (e.detail === "S" || e.detail === "M" || e.detail === "L") ? e.detail : "" });
    });
    return { rev: String(a.rev), layout: a.layout && typeof a.layout === "object" ? a.layout : null, titles: titles, log: log };
  }
  // The agent's arrangement is kept apart: it is drawn over the person's own at draw time and never saved into the person's key (uak-layout:<repo>), so undoing
  // every change shows the person's arrangement exactly as it was. If the person rearranges by hand while it is shown, keepLay marks this revision as overridden
  // (kept in uak-agent-own:<repo>): their arrangement then shows again, until an agent changes the file again.
  var AGLAY = null, AGREV = "", AGOWN = null;
  function agentAdopt(d) {
    var a = agData(d), key = "uak-agent-rev:" + d.repo;
    AG_TITLES = a ? a.titles : {};
    AGLAY = a && a.layout ? arrRead(arrDef(), a.layout, TILE_NAMES).lay : null; AGREV = a ? a.rev : "";
    if (!a) return;
    try { if (AGOWN === null) AGOWN = store.getItem("uak-agent-own:" + d.repo) || ""; if (store.getItem(key) !== a.rev) store.setItem(key, a.rev); } catch (e) { AGOWN = AGOWN || ""; }
  }
  function agentLayer() { return AGLAY && AGOWN !== AGREV ? AGLAY : null; }
  function agentOverride() {
    if (!AGLAY || !AGREV || AGOWN === AGREV) return;
    AGOWN = AGREV; try { store.setItem("uak-agent-own:" + LAYKEY.slice(11), AGREV); } catch (e) {}
  }
  // A spec shows the title an agent gave it: its title function answers with the stored text (a string, drawn as text) or its own.
  function agentTitles() {
    TILES.forEach(function (def) {
      if (!def.spec || def.agTitle) return;
      def.agTitle = def.title; def.title = function () { return Object.prototype.hasOwnProperty.call(AG_TITLES, def.n) ? AG_TITLES[def.n] : def.agTitle(); };
    });
  }
  function agName(n) {
    var b = blockOf(n), t = TILES.filter(function (x) { return x.n === n; })[0];
    return b ? b.title() : t ? t.title() : n;
  }
  // This page has no server, so it has no field for a sentence (UAK-218): it says the command that takes one. It is shown with or without changes of an agent.
  var AG_ASK = 'bash .uak/bin/uak dash ask "…"';
  var AG_ASK_STYLE = "grid-column:1/-1;display:flex;align-items:center;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--muted)";   // the look of .agent-line, in the part
  function agentLine(d) {
    var a = agData(d), e = a && a.log[a.log.length - 1];
    var ask = h("div", { "class": "agent-ask", role: "note", style: AG_ASK_STYLE }, [h("span", { style: "min-width:0;overflow-wrap:anywhere", text: L('To change this page by saying what you want to see, run this in your project folder:') }), copyBox(AG_ASK)]);
    if (!e) return ask;
    var verb = e.act === "place" ? L('placed') : e.act === "remove" ? L('removed') : e.act === "size" ? L('resized') : e.act === "move" ? L('moved') : e.act === "title" ? L('renamed') : L('changed the look of');
    var said = (e.who || L('an agent')) + " " + verb + " " + agName(e.name) + (e.size ? " " + L('to') + " " + e.size : "") + ", " + ago(e.at, d.generated) + " " + L('ago');
    return h("div", { "class": "agent-lines", style: "grid-column:1/-1;display:grid;gap:6px" }, [h("div", { "class": "agent-line", role: "status" }, [h("span", { "class": "said", text: said }), copyBox(AG_UNDO)]), ask]);
  }
  /* agent:end */
