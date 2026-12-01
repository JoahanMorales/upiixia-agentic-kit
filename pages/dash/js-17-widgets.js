  /* widgets:begin */
  // The components under the two columns (UAK-166): one model of the claims each ({why} when empty), drawn at S, M or L; data is text nodes only.
  function B(s) { return h("b", { text: s }); }
  function row(lead, t, s, l, w, bad) { return { lead: lead, t: t, s: s, l: l, w: w, bad: bad }; }
  function openTask(t) { return t.state !== "INTEGRATED" && t.state !== "CANCELLED"; }
  function idx(l, k) { var o = {}; l.forEach(x => { o[x[k]] = x; }); return o; }
  function queueModel(d) {
    var g = d.generated, lease = d.review_lease || 0, who = {};
    (d.reviews || []).forEach(function (r) { who[r.task] = r.reviewer; }); (d.locks || []).forEach(function (l) { who[l.task] = l.reviewer; });
    var list = d.tasks.filter(t => t.state === "REVIEW" && t.sub).map(function (t) { return { t: t, late: !!t.sub.late, v: lease ? Math.round(100 * (g - t.sub.since) / lease) : 0, who: who[t.id] || "", open: g - t.sub.since }; });
    if (!list.length) return { why: L('No review is waiting.'), hint: L('A task shows here when its agent hands it in.') };
    list.sort((a, c) => (c.late ? 1 : 0) - (a.late ? 1 : 0) || c.v - a.v || (a.t.id < c.t.id ? -1 : 1));
    var late = list.filter(x => x.late).length, f = list[0], items = list.slice(0, 6).map(function (x) { return { id: x.t.id, v: x.v }; });
    return { n: list.length + (late ? " · " + late + " " + L('over the lease') : ""), k: String(late || list.length), kc: late ? "bad" : "", cap: late ? L('over the lease') : L('in review'),
      pic: { S: () => colMark(items), M: () => colMark(items, 1) },
      fn: { S: [f.t.id + " · ", B(f.who ? L('reviewer') + " " + f.who : L('no reviewer'))], L: [L('Columns: share of the lease used. Dashed line: 100 %.')] },
      rows: list.map(x => row(tid(x.t.id), x.t.title || trSub(x.t.sub.text), trSub(x.t.sub.text) + " · " + (x.who ? L('reviewer') + " " + x.who : L('no reviewer yet')), trSub(x.t.sub.text) + " · " + (x.who ? L('reviewer') + " " + x.who : L('no reviewer')) + " · " + (L('open') + " " + span(x.open)).replace(/ /g, "\u00a0"), lease ? x.v + " %" : span(x.open), x.late)) };
  }
  function mineModel(d) {
    var me = viewer(), g = d.generated, order = { online: 0, recent: 1, away: 2, offline: 3, retired: 4 };
    if (!me) return { why: L('No agent of yours is known on the board yet.'), hint: L('Your agents show here once you and an agent named after you are seen on the board.') };   // a person is known when their bare name and NAME-x are both seen (dash.py human_names)
    var ags = d.agents.filter(a => !a.is_human && mine(a.name, me)).sort((a, c) => order[a.status] - order[c.status] || c.last_seen - a.last_seen || (a.name < c.name ? -1 : 1));
    if (!ags.length) return { why: L('No agent of yours is on the board.'), hint: L('An agent shows here once one named after you is seen on the board.') };   // an agent with no task still has its row
    var rows = ags.map(function (a) {
      var live = a.tasks[0], t = live && d.tasks.filter(x => x.id === live.id)[0], since = 0, tl = live && d.timelines && d.timelines[live.id];
      if (tl) tl.lines.forEach(function (l) { if (l[1] === "claim" && l[2] === a.name) since = l[0]; });
      since = since || (t && (t.progress_changed || t.updated)) || 0;
      var k = !t || stalledMin(t, g) ? "quiet" : t.state === "CLAIMED" && !waitingOn(t).length ? "" : "wait", mins = since ? (g - since) / 60 : 0;
      return { a: a.name, k: k, t: t, segs: t ? [{ s: mins, e: 0, k: k }] : [], d: t && since ? span(g - since) : L('no task'), bad: k === "quiet" && !!t, a2: t ? (t.progress || "") : L('no live task') };
    });
    var on = rows.filter(r => !r.k).length;
    return { n: String(rows.length), k: String(on), cap: L('of') + " " + rows.length + " " + L('agents building'),
      pic: { S: () => laneMark(rows.slice(0, 2)), M: () => laneMark(rows) }, mr: 0, ls: 1,
      fn: { M: [[["", "building"], ["wait", "waiting"], ["quiet", "quiet"]].map(x => rows.filter(r => r.k === x[0]).length + " " + L(x[1])).join(" · ")] },
      rows: rows.map(function (r) { return { lead: h("span", { class: "tid", text: r.a }), t: (r.k === "" ? L('building') : r.k === "wait" ? L('waiting') : L('quiet')) + (r.t ? " " + r.t.id + " " + r.t.title : ""), l: r.a2, w: r.d, bad: r.bad }; }) };
  }
  function blockersModel(d) {
    var dg = depGraph(d.tasks), open = {}, by = idx(d.tasks, "id"); d.tasks.forEach(function (t) { if (openTask(t)) open[t.id] = t; });
    function behind(id) { var seen = {}, todo = [id], out = []; while (todo.length) (dg.unb[todo.shift()] || []).forEach(function (x) { if (open[x] && !seen[x] && x !== id) { seen[x] = 1; out.push(x); todo.push(x); } }); return out; }
    var list = Object.keys(open).map(function (id) { return { t: open[id], ids: behind(id) }; }).filter(x => x.ids.length);
    if (!list.length) return { why: L('Nothing waits for another task.'), hint: L('A task shows here when another open task lists it under Depends on in .uak/TASKS.md.') };
    list.sort((a, c) => c.ids.length - a.ids.length || (a.t.id < c.t.id ? -1 : 1));
    var f = list[0], st = t => rowLabel(t.state) + (t.owner ? ", " + t.owner : "");
    return { n: list.length + " " + L('blockers'), k: String(f.ids.length), cap: L('tasks wait behind') + " " + f.t.id,
      pic: { S: () => fanMark(f.t.id, f.ids, 240, 17, 1), M: () => fanMark(f.t.id, f.ids, 236, 19, 1) }, ls: 2,
      fn: { M: [B(f.t.id), " " + f.t.title + ", " + st(f.t)] },
      rows: list.map(function (x) {
        var r = row(tid(x.t.id), x.t.title || x.t.paths || "", st(x.t), st(x.t), x.ids.length + " " + L('wait'));
        r.fan = () => fanMark(x.t.id, x.ids, 200, 24); r.more = L('Behind it') + ": " + x.ids.map(i => nm(i) + " " + (by[i] ? by[i].title : "")).join(", "); return r;
      }) };
  }
  function clockModel(d) {
    var g = d.generated, p = d.progress || {};
    // The mode is the team's choice and changes the project's rules: nothing to paste. The freeze reaches the board from the base's PROJECT.md
    // through the claims (meta/config.md), which the next command of an agent rewrites; the start is the first agent or message seen.
    if (d.mode !== "sprint") return { why: L('Only in Hackathon mode.'), hint: L('This project is not in Hackathon mode, so there is no event to time.') };
    if (!d.freeze) return { why: L('No freeze is set. Run this with START and DEADLINE quoted, each as YYYY-MM-DD HH:MM, commit and push .uak/PROJECT.md; the next command of an agent takes it to the board:'), fix: pill('uak clock START DEADLINE --write') };
    if (!d.started) return { why: L('Nothing to time yet.'), hint: L('The clock starts when the first agent or message is seen on the board.') };
    if (d.freeze <= d.started) return { why: L('The freeze is before the work began. Run this with the times of the event quoted, as YYYY-MM-DD HH:MM, commit and push .uak/PROJECT.md; the next command of an agent takes it to the board:'), fix: pill('uak clock START DEADLINE --write') };
    var t = Math.max(0, Math.min(100, Math.round(100 * (g - d.started) / (d.freeze - d.started)))), diff = p.done - t, left = d.freeze - g;
    var states = [["INTEGRATED", "--integrated"], ["REVIEW", "--review"], ["CLAIMED", "--warning"], ["BLOCKED", "--blocked"], ["AVAILABLE", "--available"]], cnt = {};
    d.tasks.forEach(function (x) { cnt[x.state] = (cnt[x.state] || 0) + 1; });
    var segs = states.filter(x => cnt[x[0]]), plot = z => () => plotMark(236, z, p.done, t, 1);
    var side = function (big) {
      return h("div", { class: "big2" }, [h("b", { class: "k", text: p.done + " %" }), h("span", { class: "cap", text: L('of the plan integrated') }), h("b", { class: "k", text: t + " %" }), h("span", { class: "cap", text: L('of the time gone') }),
        h("p", { class: "fn" }, [h("span", { text: left > 0 ? L('Freeze in') + " " : L('Frozen') }), left > 0 ? B(span(left)) : null]), big ? h("p", { class: "fn" }, [h("span", { text: L('The red line is the gap: work that should be done by now.') })]) : null]);
    };
    return { n: "hackathon", k: (diff > 0 ? "+" : "") + diff, kc: diff < 0 ? "bad" : "", cap: diff < 0 ? L('points behind the clock') : L('points on or ahead of the clock'),
      pic: { S: () => plotMark(240, 96, p.done, t), M: plot(148), L: plot(272) }, side: { M: () => side(0), L: () => side(1) },
      foot: { L: () => h("div", { class: "sb" }, [h("div", { class: "sbar" }, segs.map(x => h("i", { style: "flex:" + cnt[x[0]] + ";background:var(" + x[1] + ")" }))), h("div", { class: "sleg" }, segs.map(x => h("span", {}, [h("i", { style: "background:var(" + x[1] + ")" }), h("span", { text: rowLabel(x[0]) + " " + cnt[x[0]] })])))]) } };
  }
  function mergesModel(d) {
    var g = d.generated, r = idx(d.reviews || [], "task"), done = d.tasks.filter(t => t.state === "INTEGRATED").sort((a, c) => (c.updated || 0) - (a.updated || 0) || (a.id < c.id ? -1 : 1));
    if (!done.length) return { why: L('Nothing has been integrated yet.'), hint: L('A task shows here when it is integrated.') };
    var mins = done.filter(t => t.updated).map(t => (g - t.updated) / 60), gap = null, win = 360;
    mins.forEach(function (m, i) { var w = i ? m - mins[i - 1] : 0; if (w && (!gap || w > gap[2])) gap = [m, mins[i - 1], w]; });
    [180, 360, 720, 1440, 10080].some(function (w) { win = w; return !mins.length || mins[mins.length - 1] <= w; });
    var hours = Math.round(win / 60), lt = t => (t.owner || "?") + (r[t.id] && r[t.id].reviewer ? ", rev " + r[t.id].reviewer + (r[t.id].sha ? " · " + r[t.id].sha.slice(0, 7) : "") : "");
    return { n: String(done.length), k: span(g - (done[0].updated || g)), cap: L('since the last integration'),
      pic: { S: () => lineMark(240, mins, win, null), M: () => lineMark(wide(), mins, win, gap, 1) }, mr: 2, st: 1,
      fn: { S: [done.length + " " + L('integrated') + (gap ? " · " + L('longest gap') + " " : ""), gap ? B(span(gap[2] * 60)) : null] },
      rows: done.map((t, i) => row(tid(t.id), t.title || t.paths || "", t.owner || "?", lt(t) + (i < done.length - 1 && t.updated && done[i + 1].updated ? " · " + L('gap') + " " + span(t.updated - done[i + 1].updated) : ""), t.updated ? ago(t.updated, g) : "")) };
  }
  function talkModel(d) {
    var g = d.generated, me = viewer(), all = (d.messages || []).slice().sort((a, c) => (c.t || 0) - (a.t || 0) || (c.n || 0) - (a.n || 0));
    if (!all.length) return { why: L('No messages yet.'), hint: L('A message shows here when someone sends one.') };
    var tos = m => (m.to || []).map(x => String(x).replace(/^(agent|task):/, "")), you = m => tos(m).some(x => x === "human" || (me && x === me));
    var n = all.filter(you).length, nameOf = x => x === "human" || x === me ? "you" : x, ms = function (c) { return all.slice(0, c).map(function (m) { return { f: nameOf(m.from), to: nameOf(tos(m)[0] || "all"), you: you(m), m: m }; }); };
    function seq(c, w, rh, names) { var l = ms(c), who = []; l.forEach(function (x) { [x.f, x.to].forEach(function (p) { if (who.indexOf(p) < 0) who.push(p); }); }); who.sort((a, b) => (b === "you") - (a === "you")); return seqMark(w, who.slice(0, 6), l.filter(x => who.indexOf(x.f) < 6 && who.indexOf(x.to) < 6), rh, names); }
    var f = all[0];
    return { n: all.length + (n ? " · " + n + " " + L('for you') : ""), k: String(n), kc: n ? "hot" : "", cap: L('messages for you'),
      pic: { S: () => seq(3, 240, 24), M: () => seq(4, 236, 28), L: () => seq(5, 228, 64, 1) }, mr: 3, lr: 5,
      fn: { S: [B(f.from), " " + ago(f.t || g, g) + ": " + (f.text || "")] },
      rows: all.map(function (m) { var to = tos(m).join(", ") || L('all'); var r = row(m.task ? tid(m.task) : null, m.text || "", m.from + " " + L('to') + " " + to, m.from + " " + L('to') + " " + to + " · " + m.kind, ago(m.t || g, g)); r.hot = you(m); return r; }) };
  }
  var EST_UNIT = { h: 1, hr: 1, hrs: 1, hour: 1, hours: 1, m: 1 / 60, min: 1 / 60, mins: 1 / 60, minute: 1 / 60, minutes: 1 / 60, d: 8, day: 8, days: 8 };   // a day is a working day of 8 hours
  function estHours(est) {   // "2 h", "90 min", "0.5 d", "1 h 30 min": the hours it says, or null when it cannot be read (nothing, a zero, a sign, a unit it does not know)
    var t = String(est || "").trim().toLowerCase(), m, tot = 0, n = 0;
    while ((m = /^(\d+(?:[.,]\d+)?)\s*([a-z]+)\s*/.exec(t))) {
      var u = EST_UNIT.hasOwnProperty(m[2]) ? EST_UNIT[m[2]] : null;
      if (u === null) return null;
      tot += parseFloat(m[1].replace(",", ".")) * u; n++; t = t.slice(m[0].length);
    }
    return n && tot > 0 && (!t || t === ".") ? tot : null;   // "2 h, 3 d" and "2h/3d" are two estimates: not read as the first
  }
  function costModel(d) {
    var bt = (d.tokens && d.tokens.by_task) || {}, by = idx(d.tasks, "id"), tok = 0, hrs = 0, items = [], bad = [];
    Object.keys(bt).forEach(function (k) {
      var est = by[k] && by[k].estimate || "", hh = estHours(est);
      if (!by[k] || !(bt[k] > 0)) return;
      if (hh) { tok += bt[k]; hrs += hh; items.push({ id: k, tok: bt[k], est: est, rate: bt[k] / hh }); } else if (String(est).trim()) bad.push({ id: k, tok: bt[k], est: est });   // written, but not readable: never a zero
    });
    bad.sort((a, c) => a.id < c.id ? -1 : 1);
    var unread = bad.length ? bad.length + " " + L('not readable') : "";
    if (!items.length) {   // the estimates are read from the base's .uak/TASKS.md, the spend from what each machine published to the claims
      var none = Object.keys(bt).filter(k => by[k] && bt[k] > 0).sort();
      return bad.length ? { why: L('Estimates that are not readable:') + " " + ids3(bad.map(x => x.id)) + ". " + L('Write each like this under its task in .uak/TASKS.md, then commit and push:'), fix: pill('Estimate: 2 h') } :
        none.length ? { why: L('Token spend without an estimate:') + " " + ids3(none) + ". " + L('Add this line under each in .uak/TASKS.md, then commit and push:'), fix: pill('Estimate: 2 h') } :
        Object.keys(bt).some(k => bt[k] > 0) ? { why: L('Tokens were spent, but on no task of the plan.'), hint: L('A task shows here once tokens are spent in its worktree.') } :
        { why: L('No token spend is on the board yet. This publishes the spend of this computer:'), fix: pill('uak tokens --publish') };
    }
    var avg = tok / hrs; items.forEach(function (x) { x.v = Math.round(100 * x.rate / avg); });
    items.sort((a, c) => c.v - a.v || (a.id < c.id ? -1 : 1));
    var f = items[0], over = items.filter(x => x.v > 100).length, top = items.slice(0, 6); top.forEach(function (x, i) { x.red = x.v >= 120 || (i === 0 && x.v > 100); });
    return { n: items.length + (over ? " · " + over + " " + L('over') : "") + (unread ? " · " + unread : ""), k: f.v + " %", kc: f.red ? "bad" : "", cap: f.id + " " + L('· tokens per hour against the average'),
      pic: { S: () => barMark(f.v), M: () => popMark(top.slice(0, 4)), L: () => popMark(top.slice(0, 6), 1) }, mr: 0, lr: 6,
      fn: { S: [tokFmt(Math.round(f.rate)) + "/h " + L('against') + " " + tokFmt(Math.round(avg)) + "/h" + (unread ? " · " + unread : "")], M: [L('Dot: tokens per hour. Dashed line: the average.') + (unread ? " " + unread + "." : "")],
        L: [B(tokFmt(tok)), " " + L('in') + " " + Number(hrs.toFixed(1)) + " h " + L('of estimates') + " (" + L('1 d is 8 h') + ")"] },
      rows: top.map(x => row(tid(x.id), tokFmt(x.tok) + " " + L('in') + " " + x.est, null, null, tokFmt(Math.round(x.rate)) + "/h", false)).concat(bad.map(x => row(tid(x.id), tokFmt(x.tok) + " " + L('in') + " " + x.est, null, null, L('not readable'), true))) };
  }
  function ids3(l) { return l.length > 3 ? l.slice(0, 3).join(", ") + " " + L('and') + " " + (l.length - 3) + " " + L('more') : l.length > 1 ? l.slice(0, -1).join(", ") + " " + L('and') + " " + l[l.length - 1] : l.join(""); }   // T-1, T-2, T-3 and 2 more
  function tokFmt(n) { return n >= 1e3 ? M(n) : String(n); }
  var TILES = [["queue", () => L('Review queue'), "board", 'Board', queueModel, 0], ["blockers", () => L('What unblocks what'), "board", 'Board', blockersModel, 0],
    ["talk", () => L('Recent messages'), "messages", 'Messages', talkModel, 0], ["mine", () => L('My agents'), "agents", 'Agents', mineModel, 1],
    ["merges", () => L('Last integrations'), "board", 'Board', mergesModel, 1], ["clock", () => L('Event clock'), "board", 'Board', clockModel, 2],
    ["cost", () => L('Cost per task'), "tokens", 'Tokens', costModel, 2]].map(function (x) { return { n: x[0], title: x[1], tab: x[2], tabName: x[3], model: x[4], cat: x[5] }; });
  var TILE_NAMES = TILES.map(t => t.n);
  var CATS = ['Decide', 'The team', 'Time and cost', 'Verify', 'Specs'];   // the fifth is offered only when the project has specs (js-22)
  var ASK = { queue: () => L('Which reviews are about to expire?'), blockers: () => L('What holds the rest back?'), talk: () => L('Who is talking to whom, and what do they want from me?'), mine: () => L('What are my agents doing right now?'), merges: () => L('What landed, and at what rhythm?'), clock: () => L('Is the plan keeping up with the clock?'), cost: () => L('Which task is over its estimate?') };
  var CATSUB = [() => L('What needs a decision from you.'), () => L('Who is doing what, and who is talking to whom.'), () => L('The clock, the plan and the tokens.'), () => L('What fails and what is live.'), () => L('Components written as a small JSON file.')];
  function rowNode(r, sz) {
    var big = sz === "L", sm = big ? r.l : r.s, txt = h("div", { style: "min-width:0" }, [h("span", { class: "t", text: r.t }), sm ? h("small", { text: sm }) : null, big && r.more ? h("small", { text: r.more }) : null]);
    if (big && r.fan) return h("li", { class: "fl" + (r.bad ? " bad" : "") }, [r.fan(), txt]);
    return h("li", { class: "r" + (r.lead ? "" : " nl") + (r.bad ? " bad" : "") + (r.hot ? " you" : "") }, [r.lead, txt, h("span", { class: "w", text: r.w || "" })]);
  }
  // A pill: what the person runs or writes to fix an empty state. Every pill of the page is a call of this with its literal, one per state it fixes,
  // and the card draws nothing else as a pill: every_fix_moves_its_state reads these calls from the page and matches them with its table (UAK-216).
  function pill(s) { return { pill: s }; }
  function fnNode(a) { return a ? h("p", { class: "fn" }, a.map(function (x) { return typeof x === "string" ? h("span", { text: x }) : x; })) : null; }
  function tileBody(o, sz) {
    var p = o.pic && (o.pic[sz] || o.pic.M) ? (o.pic[sz] || o.pic.M)() : null, kids = Array.isArray(p) ? p : p ? [p] : [], fn = o.fn || {};
    if (o.why) return h("ul", { class: "rl" }, [h("li", { class: "why" }, [h("span", { class: "wh", text: o.why }), o.fix ? h("code", { class: "fx", text: o.fix.pill }) : o.hint ? h("span", { class: "hn", text: o.hint }) : null])]);   // what is missing, then what fixes it: a command or a line (o.fix), or, when nothing is wrong, what will fill it (o.hint, words; UAK-216)
    var rows = function (c) { return h("ul", { class: "rl" }, o.rows.slice(0, c).map(r => rowNode(r, sz))); };
    if (sz === "S") return h("div", { class: "ti" }, [h("div", { class: "hd" }, [h("b", { class: "k" + (o.kc ? " " + o.kc : ""), text: o.k }), h("span", { class: "cap", text: o.cap })]), h("div", { class: "fill" }, kids), fnNode(fn.S)]);
    if (o.side) return sz === "M" ? h("div", { class: "ti m" }, [h("div", { class: "ti" }, kids), o.side.M()]) : h("div", { class: "ti l" }, [h("div", { class: "top" }, [h("div", { class: "ti" }, kids), o.side.L()]), o.foot.L()]);
    var main = h("div", { class: "ti", style: "gap:4px" }, kids.concat([sz === "M" && fnNode(fn.M)]));
    if (sz === "M") return o.st ? h("div", { class: "ti" }, kids.concat([rows(o.mr === undefined ? 3 : o.mr)])) : o.mr === 0 ? h("div", { class: "ti" }, kids.concat([fnNode(fn.M)])) : h("div", { class: "ti m" }, [main, rows(o.mr || 3)]);
    if (o.ls === 2) return h("div", { class: "ti l" }, [rows(3)]);
    if (o.ls === 1 || o.st) return h("div", { class: "ti l" }, kids.concat([rows(6), fnNode(fn.L)]));
    return h("div", { class: "ti l" }, [h("div", { class: "top" }, [main, rows(o.lr || 7)]), fnNode(fn.L)]);
  }
  function tileNode(def, d, sz, x) {
    var o = def.model(d);
    var sec = h("section", { class: "blk tile sz-" + sz + (o.why ? " nil" : ""), "data-c": def.n, "data-sz": sz, "aria-label": def.spec ? null : def.title() }, [h("div", { class: "bh" }, [h("h2", { text: def.title() }), !o.why && o.n ? h("span", { class: "n", text: o.n }) : null,
      h("div", { class: "x" }, [x || h("button", { class: "chip lk", type: "button", text: T(def.tabName), on: function () { go(def.tab); } })])]), h("div", { class: "card" }, [tileBody(o, sz)])]);
    sec.__o = o;   // what growPic (js-22) draws again when the card has room left over
    lookApply(sec, def, d, !!x && x.className === "x");   // the look from the layout (js-22): an accent and parts hidden, from closed lists
    return sec;
  }
  /* widgets:end */
