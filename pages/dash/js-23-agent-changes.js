  /* agent:begin */
  // What an agent did to the person's arrangement (UAK-217). `uak dash ui` writes one file in the git directory; data.js carries it as agent_ui. This part
  // only reads it: it makes no request and grants nothing. Every field is checked again here, and every text goes into the page as text, never as markup.
  var AG_WHO = /^[a-z0-9][a-z0-9_-]{0,31}$/, AG_NAME = /^[a-z][a-z0-9-]{0,31}$/, AG_ACTS = ["place", "remove", "size", "move", "accent", "hide", "show", "title"], AG_TITLES = {};
  var AG_UNDO = "bash .uak/bin/uak dash ui --undo";
  function agTitleOk(v) { return typeof v === "string" && v.length >= 1 && v.length <= 40 && !/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(v) && v === v.trim() && !/:\/\/|^\s*(javascript|data|vbscript|file):/i.test(v); }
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
  // The viewer's arrangement becomes the file's when the file changed since this browser last took it (its revision is kept here): the agent worked on what the file says.
  function agentAdopt(d) {
    var a = agData(d), key = "uak-agent-rev:" + d.repo, seen = "";
    AG_TITLES = a ? a.titles : {};
    if (!a) return;
    try { seen = store.getItem(key) || ""; } catch (e) {}
    if (seen === a.rev) return;
    keepLay(a.layout ? arrRead(arrDef(), a.layout, TILE_NAMES).lay : null); LAYNOTE = "";
    try { store.setItem(key, a.rev); } catch (e) {}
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
  function agentLine(d) {
    var a = agData(d), e = a && a.log[a.log.length - 1];
    if (!e) return null;
    var verb = e.act === "place" ? L('placed') : e.act === "remove" ? L('removed') : e.act === "size" ? L('resized') : e.act === "move" ? L('moved') : e.act === "title" ? L('renamed') : L('changed the look of');
    var said = (e.who || L('an agent')) + " " + verb + " " + agName(e.name) + (e.size ? " " + L('to') + " " + e.size : "") + ", " + ago(e.at, d.generated) + " " + L('ago');
    return h("div", { "class": "agent-line", role: "status" }, [h("span", { "class": "said", text: said }), copyBox(AG_UNDO)]);
  }
  /* agent:end */
