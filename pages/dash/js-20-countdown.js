  /* countdown:begin */
  // The Countdown component (UAK-211): the time to the deadline `uak clock --write` records, counted by the page's own clock between two refreshes;
  // two bars on one scale (time gone, plan integrated) with the gap drawn, the freeze and the deadline marked; one sentence of pace from the
  // tasks the engine recorded. It joins the catalogue of UAK-166 through the same list as the other seven. Data is text nodes only.
  var CD = { gen: 0, at: 0 };
  function cntNow(d) {   // the build's clock plus what this page has counted since that data arrived
    if (CD.gen !== d.generated) { CD.gen = d.generated; CD.at = Date.now(); }
    return d.generated + Math.max(0, Math.floor((Date.now() - CD.at) / 1000));
  }
  function cdPad(n) { return (n < 10 ? "0" : "") + n; }
  function cdParts(s) { s = Math.max(0, Math.floor(s)); return { d: Math.floor(s / 86400), h: Math.floor(s % 86400 / 3600), m: Math.floor(s % 3600 / 60), s: s % 60 }; }
  function cdBig(t, last) { return last ? cdPad(t.m) + ":" + cdPad(t.s) : (t.d ? t.d + " d " + cdPad(t.h) : String(t.h)) + ":" + cdPad(t.m) + ":" + cdPad(t.s); }
  function cdFill(tpl, vals) {   // a sentence with %x holes: text between them, a node (or text) in each hole
    var out = [];
    String(tpl).split(/(%[a-z])/).forEach(function (p) { if (!p) return; var v = /^%[a-z]$/.test(p) ? vals[p.charAt(1)] : p; if (v !== undefined && v !== null) out.push(typeof v === "string" ? h("span", { text: v }) : v); });
    return out;
  }
  function cdWhen(e, lang) { try { return new Date(e * 1000).toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false }); } catch (x) { return ""; } }
  function countdownModel(d) {
    var ev = d.event || {}, dl = ev.deadline || 0, st = ev.start || d.started || 0, p = d.progress || {};
    if (!dl) return { why: L('No deadline is set. Run this with START and DEADLINE quoted, each as YYYY-MM-DD HH:MM, then commit and push .uak/PROJECT.md:'), fix: pill('uak clock START DEADLINE --write') };   // read from the base's PROJECT.md (dash.py event_times)
    var now = cntNow(d), rem = dl - now, past = rem <= 0, last = !past && rem < 3600, fz = d.freeze || 0, frozen = !!fz && now >= fz, t = cdParts(rem);
    var span0 = dl - st, bars = st > 0 && span0 > 0, pct = v => Math.max(0, Math.min(100, Math.round(100 * v)));
    var gone = bars ? pct((now - st) / span0) : 0, plan = p.done || 0, fzAt = bars && fz > st && fz < dl ? 100 * (fz - st) / span0 : -1;
    var done = (p.states && p.states.INTEGRATED) || 0, left = Math.max(0, (p.total || 0) - done), known = bars && done >= 2 && left > 0 && !past;
    var perDone = known ? (now - st) / 60 / done : 0, over = known ? now + left * perDone * 60 - dl : 0, target = fz > now ? fz : dl, need = known && target > now ? (target - now) / 60 / left : 0;
    var late = known && over > 60, ahead = known && over < -60, tasks = () => B(left + " " + (left === 1 ? L('task left') : L('tasks left')));
    var ends = () => !known ? null : late ? h("span", { class: "bad", text: span(over) + " " + L('after the deadline') }) : ahead ? h("span", { text: span(-over) + " " + L('before the deadline') }) : h("span", { text: L('right on the deadline') });
    var sentence = past ? (left ? cdFill(L('%n, not integrated.'), { n: tasks() }) : [h("span", { text: L('Every task is integrated.') })]) :
      !left ? [h("span", { text: L('Every task is integrated.') })] : !known ? [h("span", { text: L('Not enough integrated tasks to tell the pace.') })] :
      cdFill(need ? L('%n: it takes 1 every %a min to finish before %g, the team has done 1 every %b min since the start, and that pace ends %c.') : L('%n: the team has done 1 every %b min since the start, and that pace ends %c.'),
        { n: tasks(), a: B(String(Math.max(1, Math.round(need)))), g: fz > now ? L('the freeze') : L('the deadline'), b: B(String(Math.max(1, Math.round(perDone)))), c: ends() });
    var chip = (frozen ? [L('Frozen')] : []).concat(past ? [L('Past the deadline')] : last ? [L('Last hour')] : frozen ? [] : [L('On the clock')]).join(" · ");
    var boxes = last ? [["m", t.m, L('minutes')], ["s", t.s, L('seconds')]] : [["d", t.d, L('days')], ["h", t.h, L('hours')], ["m", t.m, L('minutes')], ["s", t.s, L('seconds')]];
    var seg = () => h("div", { class: "seg4" + (last ? " two last" : "") + (past ? " bad" : "") }, boxes.map(function (x) { return h("div", {}, [h("b", { class: x[1] || x[0] === "s" || x[0] === "m" ? null : "z", text: cdPad(x[1]) }), h("span", { text: x[2] })]); }));
    var pace = () => h("div", { class: "pace" }, [h("span", { class: "stt" + (past ? "" : last ? " acc" : ""), text: chip }), h("p", {}, sentence)]);
    var bar = lab => bars ? bars2(lab) : null;
    function bars2(lab) {
      var w = lab || wide() < 400 ? wide() : 240, lim = over > 0 ? 100 + 100 * over / span0 : 100, X = v => 4 + (w - 8) * v / lim, y0 = lab ? 22 : 6, ht = lab ? 76 : 44, tr = X(100) - X(0);
      var kids = [sv("rect", { class: "tr", x: X(0), y: y0, width: tr, height: 12, rx: 3 }), sv("rect", { class: "tb", x: X(0), y: y0, width: X(gone) - X(0), height: 12, rx: 3 }),
        sv("rect", { class: "tr", x: X(0), y: y0 + 18, width: tr, height: 12, rx: 3 }), sv("rect", { class: "pb", x: X(0), y: y0 + 18, width: X(plan) - X(0), height: 12, rx: 3 })];
      if (gone > plan) kids.push(sv("rect", { class: "gapb" + (late || past ? " late" : ""), x: X(plan), y: y0 + 18, width: X(gone) - X(plan), height: 12 }));
      if (fzAt >= 0) kids.push(sv("line", { class: "mk", x1: X(fzAt), y1: y0 - 4, x2: X(fzAt), y2: y0 + 34 }));
      kids.push(sv("line", { class: "mk dl", x1: X(100), y1: y0 - 4, x2: X(100), y2: y0 + 34 }));
      if (lab) {
        if (fzAt >= 0 && w >= 400 && X(100) - X(fzAt) > 96) kids.push(sx(X(fzAt) - 4, 10, L('freeze'), null, "end"));
        kids.push(over > 0 ? sx(X(100) + 4, 10, L('deadline')) : sx(X(100) - 4, 10, L('deadline'), null, "end"), sx(4, ht - 4, L('time') + " " + gone + " % · " + L('plan') + " " + plan + " %", "ink2"));
      }
      if (lab && over > 0) kids.push(sv("line", { class: "gp", x1: X(100), y1: y0 + 4, x2: X(lim) - 2, y2: y0 + 4 }), sv("path", { class: "ah late", d: "M" + X(lim) + " " + (y0 + 4) + "l-6 -4v8z" }),
        sx(X(lim), ht - 4, w < 400 ? "+" + span(over) + " " + L('late') : L('at this pace') + ": +" + span(over) + " " + L('past the deadline'), "redt", "end"));
      return pic(w, ht, L('Time gone') + " " + gone + " %, " + L('Plan integrated') + " " + plan + " %", kids);
    }
    function stateBar() {
      var states = [["INTEGRATED", "--integrated"], ["REVIEW", "--review"], ["CLAIMED", "--claimed"], ["BLOCKED", "--blocked"], ["AVAILABLE", "--available"]], cnt = {};
      d.tasks.forEach(function (x) { cnt[x.state] = (cnt[x.state] || 0) + 1; });
      var segs = states.filter(x => cnt[x[0]]);
      return h("div", { class: "sb" }, [h("div", { class: "sbar" }, segs.map(x => h("i", { style: "flex:" + cnt[x[0]] + ";background:var(" + x[1] + ")" }))),
        h("div", { class: "sleg" }, segs.map(x => h("span", {}, [h("i", { style: "background:var(" + x[1] + ")" }), h("span", { text: rowLabel(x[0]) + " " + cnt[x[0]] })])))]);
    }
    var lang = window.UAKWorkspace && UAKWorkspace.language ? UAKWorkspace.language() : "en";
    var fnS = past ? [left ? tasks() : h("span", { text: L('Every task is integrated.') }), left ? h("span", { text: " " + L('at the deadline') }) : null] :
      frozen ? [B(L('Frozen'))].concat(known ? [h("span", { text: " · " }), ends()] : []) : (fz > now ? [h("span", { text: L('Freeze in') + " " }), B(span(fz - now))] : [h("span", { text: L('Deadline') + " " + cdWhen(dl, lang) })]).concat(known ? [h("span", { text: " · " }), late ? h("span", { class: "bad", text: "+" + span(over) + " " + L('late') }) : h("span", { text: L('on pace') })] : []);
    var rank = { REVIEW: 0, CLAIMED: 1, BLOCKED: 2, AVAILABLE: 3 };
    function leftList() {   // the next three tasks that are not integrated, the ones nearest to done first
      var open = d.tasks.filter(x => x.state in rank).sort((x, y) => rank[x.state] - rank[y.state]).slice(0, 3);
      return open.length ? h("ul", { class: "rl" }, open.map(x => rowNode({ lead: tid(x.id), t: x.title || x.id, w: rowLabel(x.state) }, "L"))) : null;
    }
    var foot = () => h("div", { class: "sb cdfoot" }, [bar(2), leftList(), stateBar()]);
    var o = { k: cdBig(t, last), kc: past ? "bad cdv" : "cdv", cap: past ? L('past the deadline') : frozen ? L('frozen: only reviews land') : last ? L('last hour') : L('to the deadline'),
      pic: { S: () => bar(0), M: () => [seg(), bar(0)], L: () => [seg()] }, side: { M: pace, L: pace }, foot: { L: foot }, fn: { S: fnS } };
    if (!bars) { o.pic.S = () => null; }
    return o;
  }
  // The same row shape as the seven of UAK-166 (name, title, tab, tab name, model, category), after them: dash.py's LAYOUT_TILES lists the same order.
  TILES.push([["countdown", () => L('Countdown'), "board", 'Board', countdownModel, 2]].map(function (x) { return { n: x[0], title: x[1], tab: x[2], tabName: x[3], model: x[4], cat: x[5] }; })[0]);
  TILE_NAMES.push("countdown");
  ASK.countdown = () => L('How long is left, and what pace does it take?');
  // The page's own clock: once a second (a chain of timeouts) the countdown tiles on screen are drawn again from the data they already hold, and only the
  // text of their numbers is set in the card that is there (UAK-216): nothing is emptied or drawn again, so a focus or a hover inside it stays. A card whose
  // shape changed (the last hour begins, the deadline passes) is replaced once.
  function cdSame(a, b) {   // the same nodes in the same order: kinds, names and classes (what a person or a screen reader added to an element, a focus or an id, is not looked at)
    if (a.nodeType !== b.nodeType) return false;
    if (a.nodeType !== 1) return true;
    if (a.nodeName !== b.nodeName || a.childNodes.length !== b.childNodes.length || a.getAttribute("class") !== b.getAttribute("class")) return false;
    for (var i = 0; i < a.childNodes.length; i++) if (!cdSame(a.childNodes[i], b.childNodes[i])) return false;
    return true;
  }
  function cdSync(a, b) {   // the characters of a number; in a picture the few attributes that move (a bar's end when a whole percent passes)
    if (a.nodeType !== 1) { if (a.nodeValue !== b.nodeValue) a.nodeValue = b.nodeValue; return; }
    if (a.namespaceURI === NS) for (var j = 0; j < b.attributes.length; j++) if (a.getAttribute(b.attributes[j].name) !== b.attributes[j].value) a.setAttribute(b.attributes[j].name, b.attributes[j].value);
    for (var i = 0; i < a.childNodes.length; i++) cdSync(a.childNodes[i], b.childNodes[i]);
  }
  function cntTick() {
    setTimeout(cntTick, 1000);
    if (!D || typeof document === "undefined" || document.hidden || !document.querySelectorAll) return;
    Array.prototype.slice.call(document.querySelectorAll(".deck > .tile[data-c=countdown], .opt .tile[data-c=countdown]")).forEach(function (tl) {
      var card = tl.querySelector(".card"), def = TILES.filter(x => x.n === "countdown")[0], sz = tl.getAttribute("data-sz"), g0 = GX;
      if (!card || !def || !sz) return;
      GX = tl.__gx || 0;   // the room a hidden part left (js-18) is drawn again as it was
      try {
        var fresh = tileBody(def.model(D), sz);
        if (card.firstChild && cdSame(card.firstChild, fresh)) cdSync(card.firstChild, fresh); else { card.textContent = ""; card.appendChild(fresh); }
      } catch (e) { /* the next refresh draws it */ } finally { GX = g0; }
    });
  }
  setTimeout(cntTick, 1000);   // a chain of timeouts, not a third interval: the page keeps its two timers (test_dashboard_truth)
  /* countdown:end */
