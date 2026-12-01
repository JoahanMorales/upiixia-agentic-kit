  /* spec:begin */
  // Components written as specs, and the look of every component (UAK-167). A spec is a small JSON file (.uak/dash/widgets/NAME.json, or the person's own
  // directory) that dash.py sends in data.specs; the page validates it again with the same table and the same sentences as dash.py (spec_check), works the
  // rows out from the dashboard's own data and draws them with the marks of js-18 in the chrome of js-17. Nothing here runs text from a spec: no markup, no
  // style string, no attribute value, no request, no timer. A name from a closed list is mapped through a table of this part; the raw name never reaches the DOM.
  var SP_SRC = { tasks: "id:t title:t state:t owner:t priority:t age:n", agents: "name:t status:t human:t tasks:n events:n messages:n age:n", reviews: "task:t verdict:t reviewer:t",
    moves: "task:t kind:t agent:t age:n", messages: "from:t to:t kind:t text:t age:n", tokens: "name:t tokens:n", merges: "id:t title:t owner:t age:n", checks: "pr:n task:t state:t title:t", deploy: "code:n ms:n age:n" };
  var SP_TAB = { tasks: "board", agents: "agents", reviews: "board", moves: "board", messages: "messages", tokens: "tokens", merges: "board", checks: "board", deploy: "board" };
  var SP_TABNAME = { board: 'Board', agents: 'Agents', messages: 'Messages', tokens: 'Tokens' };
  var SP_MARKS = ["number", "rows", "column", "lane", "fan", "line", "lollipop", "bars", "matrix", "curve"], SP_VALUE = ["column", "lane", "line", "lollipop", "bars", "curve"];
  var SP_ACCENTS = ARR_ACCENTS.slice(), SP_PARTS = ARR_PARTS.slice(), SP_OPS = ["is", "not", "has", "gt", "lt"];
  var SP_KEYS = ["v", "name", "title", "source", "mark", "where", "group", "order", "desc", "max", "fields", "value", "accent", "hide"];
  var SP_BUILTIN = TILE_NAMES.slice(), SP_SPECS = [], SP_SEEN;
  var SP_EN = { obj: "is not a JSON object", key: "is not a key a spec may have", v: "must be 1", miss: "is missing", name: "must be 1 to 32 characters: a-z, 0-9 and dashes, starting with a letter",
    built: "is the name of a built-in component", title: "must be short text, 1 to 40 characters, and never an address", source: "is not a source of the dashboard's data", mark: "is not one of the page's marks",
    where: "must be a list of at most 3 clauses", wlist: "must be a list of clauses", wkey: "is not a key a clause may have", fsrc: "is not a field of ", op: "is not one of is, not, has, gt, lt",
    wval: "must be short text or a number in range (a number for gt and lt)", frow: "is not a field of the rows", desc: "must be true or false", max: "must be a whole number from 1 to 12",
    flist: "must be a list of 1 to 3 fields", vnum: "is not a number field of the rows", vneed: "is needed by the mark ", accent: "is not one of the accents: ", hide: "must be a list of parts", part: "is not one of the parts: " };
  function spSay(k) {   // the same sentences in the viewer's language (the English ones above are what dash.py says)
    return { obj: L('is not a JSON object'), key: L('is not a key a spec may have'), v: L('must be 1'), miss: L('is missing'), name: L('must be 1 to 32 characters: a-z, 0-9 and dashes, starting with a letter'),
      built: L('is the name of a built-in component'), title: L('must be short text, 1 to 40 characters, and never an address'), source: L('is not a source of the dashboard\'s data'), mark: L('is not one of the page\'s marks'),
      where: L('must be a list of at most 3 clauses'), wlist: L('must be a list of clauses'), wkey: L('is not a key a clause may have'), fsrc: L('is not a field of') + " ", op: L('is not one of is, not, has, gt, lt'),
      wval: L('must be short text or a number in range (a number for gt and lt)'), frow: L('is not a field of the rows'), desc: L('must be true or false'), max: L('must be a whole number from 1 to 12'),
      flist: L('must be a list of 1 to 3 fields'), vnum: L('is not a number field of the rows'), vneed: L('is needed by the mark') + " ", accent: L('is not one of the accents') + ": ", hide: L('must be a list of parts'), part: L('is not one of the parts') + ": " }[k];
  }
  function spFields(src, group) {
    var o = {}; SP_SRC[src].split(" ").forEach(function (f) { o[f.split(":")[0]] = f.split(":")[1]; });
    if (!group) return o;
    var g = {}; g[group] = o[group]; g.count = "n"; return g;
  }
  function spHas(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function spIn(v, table) { return typeof v === "string" && (Array.isArray(table) ? table.indexOf(v) >= 0 : spHas(table, v)); }
  function spCheck(o) {
    function no(subj, k, x) { return { ok: false, why: "spec: " + subj + " " + SP_EN[k] + (x || ""), show: "spec: " + subj + " " + spSay(k) + (x || "") }; }
    function sub(key, v) { return typeof v === "string" && /^[A-Za-z0-9_.:-]{1,24}$/.test(v) ? key + ' "' + v + '"' : key; }
    function text(v, n) { return typeof v === "string" && v.length >= 1 && v.length <= n && !/[\x00-\x1f\x7f]/.test(v); }
    function url(v) { return v.indexOf("://") >= 0 || /^\s*(javascript|data|vbscript|file):/i.test(v); }
    function num(v, lo, hi) { return typeof v === "number" && isFinite(v) && v >= lo && v <= hi; }
    if (!o || typeof o !== "object" || Array.isArray(o)) return no("it", "obj");
    for (var k in o) if (spHas(o, k) && SP_KEYS.indexOf(k) < 0) return no(sub("key", k), "key");
    if (spHas(o, "v") && o.v !== 1) return no("v", "v");
    var req = ["name", "title", "source", "mark"];
    for (var i = 0; i < 4; i++) if (!spHas(o, req[i])) return no(req[i], "miss");
    if (typeof o.name !== "string" || !/^[a-z][a-z0-9-]{0,31}$/.test(o.name)) return no(sub("name", o.name), "name");
    if (SP_BUILTIN.indexOf(o.name) >= 0) return no(sub("name", o.name), "built");
    if (!text(o.title, 40) || url(o.title)) return no("title", "title");
    if (!spIn(o.source, SP_SRC)) return no(sub("source", o.source), "source");
    if (!spIn(o.mark, SP_MARKS)) return no(sub("mark", o.mark), "mark");
    var src = o.source, own = spFields(src), w = spHas(o, "where") ? o.where : [];
    if (!Array.isArray(w) || w.length > 3) return no("where", "where");
    for (i = 0; i < w.length; i++) {
      var c = w[i];
      if (!c || typeof c !== "object" || Array.isArray(c)) return no("where", "wlist");
      for (k in c) if (spHas(c, k) && ["field", "op", "value"].indexOf(k) < 0) return no(sub("where key", k), "wkey");
      if (!spIn(c.field, own)) return no(sub("field", c.field), "fsrc", src);
      if (!spIn(c.op, SP_OPS)) return no(sub("op", c.op), "op");
      var okv = typeof c.value === "string" ? text(c.value, 64) && !url(c.value) : num(c.value, -1e9, 1e9);
      if (!okv || ((c.op === "gt" || c.op === "lt") && (own[c.field] !== "n" || typeof c.value === "string"))) return no("where value", "wval");
    }
    var grp = o.group === undefined || o.group === null ? null : o.group;
    if (grp !== null && !spIn(grp, own)) return no(sub("group", grp), "fsrc", src);
    var have = spFields(src, grp);
    if (o.order !== undefined && o.order !== null && !spIn(o.order, have)) return no(sub("order", o.order), "frow");
    if (spHas(o, "desc") && typeof o.desc !== "boolean") return no("desc", "desc");
    if (spHas(o, "max") && !(typeof o.max === "number" && Math.floor(o.max) === o.max && o.max >= 1 && o.max <= 12)) return no("max", "max");
    if (o.fields !== undefined && o.fields !== null) {
      if (!Array.isArray(o.fields) || o.fields.length < 1 || o.fields.length > 3) return no("fields", "flist");
      for (i = 0; i < o.fields.length; i++) if (!spIn(o.fields[i], have)) return no(sub("field", o.fields[i]), "frow");
    }
    var val = spHas(o, "value") ? o.value : grp && SP_VALUE.indexOf(o.mark) >= 0 ? "count" : null;
    if (spHas(o, "value") && (typeof o.value !== "string" || have[o.value] !== "n")) return no(sub("value", o.value), "vnum");
    if (SP_VALUE.indexOf(o.mark) >= 0 && val === null) return no("value", "vneed", o.mark + " (a number field)");
    if (spHas(o, "accent") && !spIn(o.accent, SP_ACCENTS)) return no(sub("accent", o.accent), "accent", SP_ACCENTS.join(", "));
    if (o.hide !== undefined && o.hide !== null) {
      if (!Array.isArray(o.hide) || o.hide.length > SP_PARTS.length) return no("hide", "hide");
      for (i = 0; i < o.hide.length; i++) if (!spIn(o.hide[i], SP_PARTS)) return no(sub("hide", o.hide[i]), "part", SP_PARTS.join(", "));
    }
    var clean = { v: 1 };
    SP_KEYS.forEach(function (key) { if (key !== "v" && spHas(o, key)) clean[key] = JSON.parse(JSON.stringify(o[key])); });
    return { ok: true, spec: clean };
  }
  // The rows of one source: text, whole numbers or null (a key the data lacks is null, never an error). The same projection as dash.py's spec_source_rows.
  function spSource(src, d) {
    var g = d.generated || 0, isN = v => typeof v === "number" && isFinite(v);
    var age = t => isN(t) && t ? Math.max(0, Math.floor(g - t)) : null, n = v => isN(v) ? Math.round(v) : null, t = v => v === null || v === undefined || typeof v === "object" ? null : String(v).slice(0, 120);
    var objs = l => (Array.isArray(l) ? l : []).filter(x => x && typeof x === "object" && !Array.isArray(x)), tasks = objs(d.tasks);
    if (src === "tasks") return tasks.map(x => ({ id: t(x.id), title: t(x.title), state: t(x.state), owner: t(x.owner), priority: t(x.priority), age: age(x.updated) }));
    if (src === "merges") return tasks.filter(x => x.state === "INTEGRATED").sort((a, c) => (c.updated || 0) - (a.updated || 0) || (String(a.id) < String(c.id) ? -1 : String(a.id) > String(c.id) ? 1 : 0)).map(x => ({ id: t(x.id), title: t(x.title), owner: t(x.owner), age: age(x.updated) }));
    if (src === "agents") return objs(d.agents).filter(a => !a.is_human).map(a => ({ name: t(a.name), status: t(a.status), human: t(a.human), tasks: Array.isArray(a.tasks) ? a.tasks.length : null, events: n(a.events), messages: n(a.messages), age: age(a.last_seen) }));
    if (src === "reviews") return objs(d.reviews).map(r => ({ task: t(r.task), verdict: t(r.verdict), reviewer: t(r.reviewer) }));
    if (src === "moves") {
      var out = [], tl = d.timelines && typeof d.timelines === "object" ? d.timelines : {};
      Object.keys(tl).forEach(function (id) { (tl[id] && Array.isArray(tl[id].lines) ? tl[id].lines : []).forEach(function (l) { if (Array.isArray(l) && l.length > 2) out.push({ task: t(id), kind: t(l[1]), agent: t(l[2]), age: age(l[0]) }); }); });
      return out;
    }
    if (src === "messages") return objs(d.messages).reverse().map(m => ({ from: t(m.from), to: t(Array.isArray(m.to) ? m.to.map(String).join(",") : null), kind: t(m.kind), text: t(m.text), age: age(m.t) }));
    if (src === "tokens") { var by = d.tokens && d.tokens.by_task && typeof d.tokens.by_task === "object" ? d.tokens.by_task : {}; return Object.keys(by).map(k => ({ name: t(k), tokens: n(by[k]) })); }
    if (src === "checks") return objs(d.checks && d.checks.prs).map(p => ({ pr: n(p.pr), task: t(p.task), state: t(p.state), title: t(p.title) }));
    return objs(d.deploy && d.deploy.answers).map(a => ({ code: n(a.code), ms: n(a.ms), age: age(a.t) }));
  }
  function spNames(sp) { return sp.fields || (sp.group ? [sp.group, "count"] : Object.keys(spFields(sp.source)).slice(0, 3)); }
  function spRun(sp, d) {   // the records a valid spec shows: {count, recs (at most max), names}
    var rows = spSource(sp.source, d);
    (sp.where || []).forEach(function (w) {
      rows = rows.filter(function (r) {
        var v = r[w.field];
        if (w.op === "is") return v !== null && String(v) === String(w.value);
        if (w.op === "not") return v === null || String(v) !== String(w.value);
        if (w.op === "has") return v !== null && String(v).toLowerCase().indexOf(String(w.value).toLowerCase()) >= 0;
        return typeof v === "number" && (w.op === "gt" ? v > w.value : v < w.value);
      });
    });
    if (sp.group) {
      var cnt = {}, seen = [];
      rows.forEach(function (r) { var k = r[sp.group], key = k === null ? "\u0000null" : "s" + k; if (!spHas(cnt, key)) { cnt[key] = [k, 0]; seen.push(key); } cnt[key][1]++; });
      rows = seen.map(function (key) { var o = { count: cnt[key][1] }; o[sp.group] = cnt[key][0]; return o; });
    }
    if (sp.order) {
      var has = rows.filter(r => r[sp.order] !== null && r[sp.order] !== undefined), lack = rows.filter(r => r[sp.order] === null || r[sp.order] === undefined), sign = sp.desc ? -1 : 1;
      has.sort((a, c) => a[sp.order] < c[sp.order] ? -sign : a[sp.order] > c[sp.order] ? sign : 0);
      rows = has.concat(lack);
    }
    return { count: rows.length, recs: rows.slice(0, sp.max || 6), names: spNames(sp) };
  }
  function spRows(sp, d) {
    var r = spRun(sp, d);
    return { count: r.count, rows: r.recs.map(x => r.names.map(f => x[f] === null || x[f] === undefined ? "" : String(x[f]))) };
  }
  // What each mark draws, from the records: a label (the first field), a number (the value field) as a share of the largest, up to the spec's maximum.
  function spDraw(sp, r, sz) {
    var lab = x => String(x[r.names[0]] === null || x[r.names[0]] === undefined ? "" : x[r.names[0]]), vf = sp.value || (sp.group ? "count" : r.names[0]);
    var raw = r.recs.map(x => typeof x[vf] === "number" ? x[vf] : null), mx = Math.max.apply(null, [1].concat(raw.map(v => v || 0))), items = r.recs.map((x, i) => ({ id: lab(x), v: Math.round(100 * (raw[i] || 0) / mx), raw: raw[i] }));
    var now = D ? D.generated : 0, mins = raw.map(v => (v || 0) / 60), win = [180, 360, 720, 1440, 10080].filter(w => w >= Math.max.apply(null, [0].concat(mins)))[0] || 10080;
    var lng = items.some(x => String(x.id).length > 8), key = c => h("p", { class: "fn key", text: c });   // a long label makes rows of two lines: fewer of them in M
    var hd = () => h("div", { class: "hd" }, [h("b", { class: "k", text: String(r.count) }), h("span", { class: "cap", text: r.count === 1 ? L('row') : L('rows') })]);
    function withKey(node, s) { return sz === "S" ? node : [].concat(node, key(s)); }
    switch (sp.mark) {
      case "number": case "rows": return sz === "S" ? null : hd();
      case "column": return withKey(colMark(items.slice(0, sz === "S" ? 6 : 12), sz !== "S"), L('Columns: share of the largest value.'));
      case "lollipop": return withKey(popMark(items.slice(0, sz === "S" || (sz === "M" && lng) ? 3 : sz === "M" ? 4 : 6), sz === "L"), L('Dot: share of the largest value.'));
      case "bars": return withKey(h("div", { class: "ll" + (sz === "L" ? " big" : "") }, items.slice(0, sz === "S" || (sz === "M" && lng) ? 3 : 6).map(x => h("div", { class: "r" + (String(x.id).length > 8 ? " wl" : "") }, [h("span", { text: x.id }), barMark(x.v), h("span", { class: "v", text: String(x.raw === null ? "" : x.raw) })]))), L('Bars: share of the largest value.'));
      case "lane": return withKey(laneMark(r.recs.slice(0, sz === "S" ? 2 : sz === "M" && lng ? 3 : 5).map((x, i) => ({ a: lab(x), segs: [{ s: Math.min(mins[i], 120), e: 0, k: "" }], k: "", bad: false, d: span(raw[i] || 0) }))), L('Each lane is as long as its value, in minutes ago.'));
      case "fan": return withKey(fanMark(String(r.count), r.recs.map(lab).slice(0, 6), sz === "S" ? 240 : 236, sz === "S" ? 17 : sz === "M" ? 19 : 24, 1), L('The number of rows on the left, the rows on the right.'));
      case "line": return withKey(lineMark(sz === "S" ? 240 : wide(), mins, win, null, sz !== "S"), L('Dot: how long ago, in the rows shown.'));
      case "matrix":
        var cols = r.names.length > 1 ? r.names.slice(1) : r.names, cells = { state: "ok", names: cols, prs: r.recs.slice(0, 6).map(x => ({ pr: lab(x), c: cols.map(f => x[f] !== null && x[f] !== undefined && x[f] !== "" && x[f] !== 0 ? "pass" : "missing") })) };
        return withKey(sz === "S" ? ckMatrix(cells, 4, 4, 1) : sz === "M" ? ckMatrix(cells, 3, 4, 0, 32) : ckMatrix(cells, 6, 6, 0, 56), L('Filled: the field has a value. Dashed: it is empty.'));
      default:
        var ans = items.map((x, i) => ({ code: raw[i] === null ? null : 200, ms: x.v * 5, t: now - (items.length - 1 - i) * 60 }));
        return withKey(dpCurve(ans, sz === "S" ? 240 : dpW(), sz === "S" ? 72 : sz === "M" ? 148 : wide() < 400 ? 200 : 330, sz !== "S", now), L('The line follows the rows in order; a cross is an empty value.'));
    }
  }
  function spWord(w) {   // the page's own names for the sources and fields, in the viewer's language (the spec's title and the data stay as written)
    return { tasks: L('tasks'), agents: L('agents'), reviews: L('reviews'), moves: L('moves'), messages: L('messages'), merges: L('merges'), checks: L('checks'), deploy: L('deploy'), state: L('state'), owner: L('owner'),
      priority: L('priority'), status: L('status'), verdict: L('verdict'), reviewer: L('reviewer'), kind: L('kind'), agent: L('agent'), name: L('name'), human: L('human'), from: L('from'), to: L('to') }[w] || w;
  }
  function spModel(sp, d) {
    var r = spRun(sp, d);
    if (!r.count) return { why: L('Nothing matches this spec.'), hint: L('A row shows here when the data has one that matches it.') };
    var nm0 = r.names, say = x => nm0.map((f, i) => cell(x, i)).filter(Boolean).join(" · "), cell = (x, i) => nm0[i] === undefined || x[nm0[i]] === null || x[nm0[i]] === undefined ? "" : String(x[nm0[i]]);
    var from = L('From') + " " + spWord(sp.source) + (sp.group ? " · " + L('grouped by') + " " + spWord(sp.group) : "");
    var rows = r.recs.map(function (x) { var two = nm0.length > 1; return row(two ? h("span", { class: "tid", text: cell(x, 0) }) : null, two ? cell(x, 1) : cell(x, 0), null, null, cell(x, 2), false); });
    var o = { n: r.count + " " + (r.count === 1 ? L('row') : L('rows')), k: String(r.count), cap: r.count === 1 ? L('row') : L('rows'), rows: rows, mr: sp.mark === "number" ? 0 : 3, lr: sp.max || 6,
      pic: { S: () => spDraw(sp, r, "S"), M: () => spDraw(sp, r, "M"), L: () => spDraw(sp, r, "L") }, fn: { S: [say(r.recs[0])], M: [from], L: [from] } };
    return o;
  }
  // A card with parts hidden is filled (UAK-216): what the hidden rows, sentence and legend left free is measured once the card is in the page and given to the
  // picture (js-18 reads GX), a few steps at most; a card that is as tall as its content (a phone) has nothing left over and is not touched.
  function cardSlack(card) {   // the height the first picture's own box has over what it holds: its parent's height less its children and their gaps
    var pic = Array.prototype.filter.call(card.querySelectorAll("svg.pic, .cm"), e => !e.closest(".rl") && e.getBoundingClientRect().height > 0)[0], par = pic && pic.parentElement;
    if (!par) return 0;
    var kids = Array.prototype.filter.call(par.children, e => e.getBoundingClientRect().height > 0), cs = getComputedStyle(par), gap = parseFloat(cs.rowGap) || 0;
    return par.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - kids.reduce((q, e) => q + e.getBoundingClientRect().height, 0) - gap * Math.max(0, kids.length - 1);
  }
  function growPic(sec) {
    var card = sec.querySelector(".card"), o = sec.__o, sz = sec.getAttribute("data-sz");
    if (!card || !o || o.why || !sz || wide() < 400 || sec.__busy) return;
    sec.__busy = 1;
    try {
      for (var i = 0; i < 3; i++) {
        var slack = cardSlack(card), gx = Math.max(0, (sec.__gx || 0) + Math.round(slack));
        if (Math.abs(slack) <= 2 || gx === (sec.__gx || 0)) break;
        sec.__gx = gx; GX = gx;
        try { card.textContent = ""; card.appendChild(tileBody(o, sz)); } finally { GX = 0; }
      }
    } catch (e) { /* the card keeps what it has */ }
    sec.__busy = 0;
  }
  // The viewer's copy of the specs: registered as components after the built-in ones (tiles, names, the category 'Specs'); an invalid one is a component that says why.
  function specSync(d) {
    SP_SEEN = d;
    var list = d && Array.isArray(d.specs) ? d.specs.slice(0, 24) : [], seen = {};
    for (var i = TILES.length - 1; i >= 0; i--) if (TILES[i].spec) TILES.splice(i, 1);
    TILE_NAMES.length = SP_BUILTIN.length; SP_SPECS = [];
    list.forEach(function (e) {
      if (!e || typeof e.name !== "string" || !/^[a-z][a-z0-9-]{0,31}$/.test(e.name) || SP_BUILTIN.indexOf(e.name) >= 0 || seen[e.name]) return;
      seen[e.name] = 1;
      var r = e.spec !== undefined ? spCheck(e.spec) : { ok: false, show: typeof e.error === "string" ? e.error.slice(0, 300) : "" }, sp = r.ok ? r.spec : null, name = e.name;
      var def = { n: name, title: () => sp ? sp.title : name, tab: sp ? SP_TAB[sp.source] : "board", tabName: sp ? SP_TABNAME[SP_TAB[sp.source]] : 'Board', cat: 4, spec: 1, look: sp ? { accent: sp.accent, hide: sp.hide } : {},
        model: dd => sp ? spModel(sp, dd) : { why: r.show || L('This spec could not be read.'), hint: (e.scope === "person" ? L('Correct') + " " + name + ".json " + L('in your own folder of specs') : L('Correct') + " .uak/dash/widgets/" + name + ".json") + "; " + L('the card reads it again when the dashboard is rebuilt.') } };   // what is wrong is said above; the file is the fix (dash.py spec_dirs)
      TILES.push(def); TILE_NAMES.push(name); SP_SPECS.push(name);
      ASK[name] = () => sp ? L('From') + " " + spWord(sp.source) + " · " + L('a spec') : L('A spec that cannot be drawn');
    });
  }
  // The look of a component (the person's own arrangement, else the team's layout.look[NAME], else the spec's own): an accent and parts hidden, both from closed lists. The attribute value is always an
  // element of SP_ACCENTS or SP_PARTS (this part's own strings), never the text that was asked for.
  var GROW_RO = null;
  function lookApply(sec, def, d, arranging) {
    var all = arrangement(d).look || (d && d.layout && typeof d.layout.look === "object" && d.layout.look) || {}, lk = spHas(all, def.n) ? all[def.n] : {}, base = def.look || {};
    var a = spHas(lk, "accent") ? lk.accent : base.accent, hide = spHas(lk, "hide") ? lk.hide : base.hide, ai = SP_ACCENTS.indexOf(a);
    var parts = SP_PARTS.filter(p => Array.isArray(hide) && hide.indexOf(p) >= 0);
    if (def.spec) sec.setAttribute("data-sp", "1");
    if (ai >= 0) sec.setAttribute("data-ac", SP_ACCENTS[ai]);
    if (parts.length) sec.setAttribute("data-hide", parts.join(" "));
    if (parts.indexOf("title") >= 0 && !arranging) { sec.classList.add("nobh"); sec.setAttribute("aria-label", def.spec ? def.n : def.title()); }   // a title hidden takes its chip with it (UAK-216); the card keeps its name

    var card = sec.querySelector(".card");   // never an empty card: rows or sentence hidden from a card that has nothing else keep showing
    if (card && parts.length && !Array.prototype.some.call(card.querySelectorAll("svg.pic, .lcw, .ln2, .ll, .bu, .cm, .seg4, .hd, .big2, .why"), e => !e.closest(".rl"))) {
      var keep = parts.filter(p => p !== "rows" && p !== "sentence");
      if (keep.length) sec.setAttribute("data-hide", keep.join(" ")); else sec.removeAttribute("data-hide");
    }
    if (parts.length && card && typeof ResizeObserver === "function") {   // the room the hidden parts left goes to the picture: ONE observer for every card, and a card that left the page is let go
      if (!GROW_RO) GROW_RO = new ResizeObserver(function (es) { es.forEach(function (e) { if (!e.target.isConnected) GROW_RO.unobserve(e.target); else if (e.target.__sec) growPic(e.target.__sec); }); });
      card.__sec = sec; GROW_RO.observe(card);
    }
  }
  // The names are registered in TILE_NAMES with the built-in ones whenever the arrangement is read (js-02 calls ARR_SYNC) for data this part has not seen yet.
  ARR_SYNC = function () { if (window.UAK_DATA !== SP_SEEN) specSync(window.UAK_DATA); };
  try { ARR_SYNC(); } catch (e) { /* the page then has no specs */ }
  window.UAKSpec = Object.freeze({ check: spCheck, rows: spRows, ACCENTS: SP_ACCENTS.slice(), PARTS: SP_PARTS.slice(), MARKS: SP_MARKS.slice() });
  /* spec:end */
