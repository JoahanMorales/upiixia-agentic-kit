  /* live:begin */
  // Checks and Deployment (UAK-212): what the forge says about the open pull requests of the tasks, and whether the Live-URL answers. Both draw the
  // data dash.py sends (data.checks, data.deploy) and nothing else: the page asks nobody. Names and titles come raw from the forge: text nodes only.
  var CK = { pass: ["M3 6.5l2.2 2.2L9 3.5", "passed"], fail: ["M3 3l6 6M9 3l-6 6", "failed"], run: ["", "running"], missing: ["M3 6h6", "not reported"] };   // a mark drawn as SVG per state, never colour alone
  function ckKind(c) { return c === "running" ? "run" : c; }
  function ckMark(k) { var s = CK[k] || CK.missing; return h("i", { class: "ck " + k }, [k === "run" ? h("u") : sv("svg", { viewBox: "0 0 12 12", width: 12, height: 12, "aria-hidden": "true" }, [sv("path", { d: s[0] })])]); }
  function ckCell(name, c) {
    var k = ckKind(c), s = CK[k] || CK.missing, m = ckMark(k);
    m.setAttribute("role", "img"); m.setAttribute("aria-label", name + ": " + L(s[1])); m.setAttribute("title", name + ": " + L(s[1]));
    return m;
  }
  function ckMatrix(c, np, nn, sm, rh) {   // pull requests across, checks down; the failing ones come first, as dash.py sorts them
    var prs = c.prs.slice(0, np), names = c.names.slice(0, nn), kids = [h("span")], gr = Math.floor(GX / Math.max(1, names.length));
    var key = !sm && prs.some(p => String("#" + p.pr).length > 5);   // headers too long for their column go in a key under the matrix, whole, and the column says its number
    prs.forEach(function (p, i) { kids.push(h("span", { class: "ph2", text: sm ? "" : key ? String(i + 1) : "#" + p.pr })); });
    names.forEach(function (n, i) {
      kids.push(h("span", { class: "rl2", text: sm ? "" : n, title: n }));
      prs.forEach(function (p) { kids.push(ckCell(n, p.c[i])); });
    });
    var rows = sm ? (gr ? ";grid-template-rows:auto repeat(" + names.length + ",minmax(" + (12 + gr) + "px,auto))" : "") : ";grid-template-rows:auto repeat(" + names.length + ",minmax(" + Math.max(24, rh + gr) + "px,auto))";
    var cm = h("div", { class: "cm" + (sm ? " sm" : ""), style: "grid-template-columns:" + (sm ? "0" : "minmax(0,auto)") + " repeat(" + prs.length + ",minmax(0,1fr))" + rows }, kids);
    return key ? [cm, h("p", { class: "lck" }, prs.map((p, i) => h("span", { text: (i + 1) + " " + p.pr })))] : cm;
  }
  function ckSay(p) { return p.state === "fail" ? L('fails') + " " + p.failed.join(", ") : p.state === "running" ? L('running') : p.state === "missing" ? L('not reported') : L('all passed'); }
  // Each state from checks_refresh and ask_forge in dash.py. Only not_asked (build() alone, as setup's page has it) is fixed by a command: every
  // `uak dash` asks. The others are the forge's or the network's, or the project's choice of forge: the second line says what is true, no pill.
  var CHECKS_WHY = {
    not_asked: () => L('Checks have not been read yet. The dashboard reads them:'), no_prs: () => L('No task has an open pull request in this repository.'),
    no_tool: () => L('The forge tool, gh, is not found on this computer. Install it from:'), no_network: () => L('No network: the forge could not be reached.')
  };
  var CK_AGAIN = () => L('The dashboard asks again when it is rebuilt, a minute after the last ask at the earliest.');
  // A pull request is an address: a value of the PR field that CONTAINS a URL (scheme:// then a character that is not a space, anywhere, any case),
  // the only kind done.sh takes as one (--pr https://..., spaces and all). The rule is task_prs's in dash.py: two URLs, a URL and a note, a URL with a
  // space hold an address. Every other value means the task has none: `-` (claim.sh, and done.sh outside the gate), `none` (done --pr none, NONE or
  // None: Review-Mode: claims or a remote not on GitHub), the task's branch (done --pr BRANCH; git refuses ":" in a branch name), or nothing.
  function ckIsPr(v) { return /[A-Za-z][A-Za-z0-9+.-]*:\/\/[^ \t\n\r\f\v\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/.test(String(v || "")); }   // the blanks written out are those of dash.py's task_prs (what Python's strip() removes): \S and trim() take U+FEFF and not U+0085 or U+001C..1F
  function ckElse(t) { return t.state !== "INTEGRATED" && t.state !== "CANCELLED" && ckIsPr(t.pr) && !/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/[1-9]\d{0,8}$/.test(String(t.pr).replace(/^[ \t\n\r\f\v\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[ \t\n\r\f\v\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/g, "")); }   // an address that is not PR_URL in dash.py: elsewhere, or GitHub in another form
  var CK_AUTH = /\bHTTP 401\b|bad credentials|gh auth login|not logged in|authenticat/i;   // the first line of gh's stderr, kept by ask_forge: a token refused, or no sign-in
  function ckEmpty(c, d) {
    var st = c.state === "ok" ? "no_prs" : c.state, why = c.why || "";
    // no_forge in checks_refresh: with a count, remote_slug read no GitHub repository from the remote (none set, one elsewhere, or a form it does
    // not read); with none, no open task's PR value is PR_URL and dash.py read some value as a pull request: an address that is not PR_URL
    // (ckElse: elsewhere, or GitHub in another form), or only values that mean no pull request at all (then it is no_prs). Each sentence says
    // what the engine checked, never what the address or the remote is, so it holds for every value that reaches it
    if (st === "no_forge" && !c.count && !(d.tasks || []).some(ckElse)) st = "no_prs";
    if (st === "not_asked") return { why: CHECKS_WHY.not_asked(), fix: pill('uak dash') };
    var more = c.count && st !== "no_prs" ? " " + c.count + " " + (c.count === 1 ? L('open pull request not shown.') : L('open pull requests not shown.')) : "";
    var say = st === "timeout" ? L('The forge did not answer in') + " " + (c.seconds || 5) + " s." : st === "error" ? L('The forge failed:') + " " + why :
      st === "unparsable" ? L('The forge answered something that could not be read:') + " " + why : st === "no_forge" ? (c.count ? L('Checks are read from GitHub, and no GitHub repository is read from the remote of this project.') :
      L('Checks are read from GitHub pull requests, and no open task links one in this form:')) : (CHECKS_WHY[st] || CHECKS_WHY.no_prs)();
    var hint = st === "no_prs" ? L('Checks show here when a task has an open pull request in this repository.') : st === "no_tool" ? "https://cli.github.com" :
      st === "no_forge" ? (c.count ? L('They show here when the remote is https://github.com/OWNER/REPO.') : "https://github.com/OWNER/REPO/pull/N") :
      st === "error" && CK_AUTH.test(why) ? L('gh auth status, run in a terminal, says whether gh is signed in and as whom.') : CK_AGAIN();
    return { why: say + more, hint: hint };
  }
  function checksModel(d) {
    var c = d.checks || { state: "not_asked", prs: [], names: [], count: 0 };
    if (c.state !== "ok" || !c.prs.length) return ckEmpty(c, d);
    var prs = c.prs, fail = prs.filter(p => p.state === "fail").length, run = prs.filter(p => p.state === "running").length, miss = prs.filter(p => p.state === "missing").length, f = prs[0];
    var k = fail ? [fail, L('pull requests failing')] : run ? [run, L('pull requests running')] : miss ? [miss, L('pull requests not reported')] : [prs.length, L('pull requests passing')];
    var rows = prs.map(function (p) { var say = ckSay(p); return row(h("span", { class: "tid", text: "#" + p.pr }), p.title || p.task, say, say + " · " + p.task + (p.unread ? " · " + p.unread + " " + L('unread') : ""), p.task, p.state === "fail"); });
    var legend = [["pass", L('passed')], ["fail", L('failed')], ["run", L('running')], ["missing", L('not reported')]].map(x => h("span", { class: "kk" }, [ckMark(x[0]), h("span", { text: x[1] })]));
    return { n: prs.length + (fail ? " · " + fail + " " + L('failing') : ""), k: String(k[0]), kc: fail ? "bad" : "", cap: k[1],
      pic: { S: () => ckMatrix(c, 4, 4, 1), M: () => ckMatrix(c, 3, 4, 0, 32), L: () => ckMatrix(c, 6, 6, 0, 56) }, mr: 3, lr: 6,
      side: { M: () => h("ul", { class: "rl" }, rows.slice(0, 3).map(r => rowNode(r, "M"))), L: () => h("ul", { class: "rl" }, rows.slice(0, 5).map(r => rowNode(r, "L"))) },
      foot: { L: () => h("p", { class: "fn key" }, legend) },
      fn: { S: [f.state === "pass" ? h("span", { text: prs.length + " " + L('pull requests passing') }) : h("span", { class: f.state === "fail" ? "bad" : null, text: "#" + f.pr + " " + ckSay(f) })] } };
  }
  // ---- Deployment
  function dpW() { return wide() < 400 ? wide() : 236; }
  function dpHost(u) { return String(u || "").replace(/^https:\/\//, "").split("/")[0]; }
  function dpMiss(a) { return a.miss === "timeout" ? L('timed out') : a.miss === "refused" ? L('refused') : a.miss === "tls" ? L('TLS failed') : a.miss === "dns" ? L('no such name') : L('failed'); }
  function dpMisses(n) { return n + " " + (n === 1 ? L('miss') : L('misses')); }
  function dpCurve(ans, w, ht, lab, now) {
    ht += GX;   // the time of each answer in ms; a miss breaks the line and is marked with a cross on the base line
    var pl = lab ? 32 : 4, pb = lab ? 16 : 4, pt = 4, W = w - pl - 4, Hh = ht - pt - pb, ms = ans.map(a => a.ms || 0), mx = Math.max(500, Math.ceil(Math.max.apply(null, ms) / 100) * 100);
    var X = i => pl + (ans.length > 1 ? W * i / (ans.length - 1) : W), Y = v => pt + Hh * (1 - v / mx), path = "", pen = false, kids = [sv("rect", { class: "band", x: pl, y: Y(300), width: W, height: Y(0) - Y(300) })];
    ans.forEach(function (a, i) { if (a.code === null) { pen = false; return; } path += (pen ? "L" : "M") + X(i).toFixed(1) + " " + Y(a.ms).toFixed(1); pen = true; });
    kids.push(sv("path", { class: "lat", d: path || "M0 0" }));
    var misses = ans.map((a, i) => a.code === null ? i : -1).filter(i => i >= 0);
    misses.forEach(function (i) { kids.push(sv("line", { class: "miss", x1: X(i), y1: pt, x2: X(i), y2: pt + Hh }), sv("path", { class: "miss x", d: "M" + (X(i) - 4) + " " + (Y(0) - 8) + "l8 8m0 -8l-8 8" })); });
    var last = ans[ans.length - 1];
    if (last.code !== null) kids.push(sv("circle", { class: "pt", cx: X(ans.length - 1), cy: Y(last.ms), r: 4 }));
    if (lab) {
      kids.push(sx(pl - 4, Y(300) + 4, "300", null, "end"), sx(pl - 4, Y(0) + 4, "0", null, "end"), sx(pl, ht - 2, "-" + ago(ans[0].t, now)), sx(w - 4, ht - 2, L('now'), null, "end"));
      if (misses.length) kids.push(sx(X(misses[0]) + (X(misses[0]) > pl + 56 ? -4 : 4), pt + 10, dpMisses(misses.length), "redt", X(misses[0]) > pl + 56 ? "end" : null));
    }
    return pic(w, ht, L('Response time of the last') + " " + ans.length + " " + L('answers') + ", " + misses.length + " " + L('missed'), kids);
  }
  function deployModel(d) {
    var p = d.deploy || { state: "none" }, st = p.state, url = p.url || "";
    // From deploy_data and deploy_refresh in dash.py: the address and the switch are read from the base's PROJECT.md (so a line is committed and
    // pushed), and the address is asked only under --watch, which asks at once: waiting is a run without it. error is not the app's answer (a miss
    // or a 500 is an answer, drawn): the answers could not be kept beside the page, or the check itself threw; no command of the kit fixes either.
    // YOUR-HTTPS-ADDRESS has no colon: pasted as it is, the kit reads no address and asks nothing.
    if (st === "error") return { why: L('The live check ran into a problem:') + " " + (p.why || ""), hint: L('The dashboard tries again each time it is rebuilt.') };
    if (st === "waiting") return { why: L('No answer yet from') + " " + dpHost(url) + L(': the live check asks only while this runs:'), fix: pill('uak dash --watch') };
    if (st === "invalid") return { why: L('The Live-URL is not an https address without a password:') + " " + url + ". " + L('Change the line, then commit and push:'), fix: pill('Live-URL: YOUR-HTTPS-ADDRESS') };
    if (st === "off") return { why: L('The live check is off in .uak/PROJECT.md. Change that line to this, then commit and push:'), fix: pill('Live-Check: on') };
    if (st !== "ok") return { why: L('No Live-URL is set in .uak/PROJECT.md. Add this line with the address of your app, then commit and push:'), fix: pill('Live-URL: YOUR-HTTPS-ADDRESS') };
    var ans = p.answers, last = ans[ans.length - 1], now = d.generated, up = last.code !== null, misses = ans.filter(a => a.code === null).length, bad = !up || last.code >= 400;
    var tail = (misses ? dpMisses(misses) + " " + L('in the last') + " " + ans.length + " " + L('answers') : L('no miss in the last') + " " + ans.length + " " + L('answers')), when = L('last answer') + ", " + ago(last.t, now) + " " + L('ago');
    var rows = ans.slice(-5).reverse().map(a => row(h("span", { class: "tid", text: ago(a.t, now) + " " + L('ago') }), a.code === null ? dpMiss(a) : String(a.code), null, null, a.code === null ? "" : a.ms + " ms", a.code === null || a.code >= 400));
    var side = big => h("div", { class: "big2" }, [h("div", { class: "hd" }, [h("b", { class: "k" + (bad ? " bad" : ""), text: up ? String(last.code) : dpMiss(last) }), h("span", { class: "cap", text: up ? L('answered') : L('did not answer') })]),
      h("p", { class: "fn dpu", text: url }), h("p", { class: "fn" }, [h("span", { text: up ? last.ms + " ms, " + ago(last.t, now) + " " + L('ago') : ago(last.t, now) + " " + L('ago') })])].concat(big ? [h("p", { class: "fn", text: tail })] : []));
    return { n: dpHost(url), k: up ? last.ms + " ms" : dpMiss(last), kc: bad ? "bad" : "", cap: up ? when : L('last try') + ", " + ago(last.t, now) + " " + L('ago'),
      pic: { S: () => dpCurve(ans, 240, 72, 0, now), M: () => dpCurve(ans, dpW(), 148, 1, now), L: () => dpCurve(ans, GX && wide() > 400 ? wide() : dpW(), wide() < 400 ? 200 : 330, 1, now) },
      side: { M: () => side(0), L: () => h("ul", { class: "rl" }, rows.map(r => rowNode(r, "M"))) }, foot: { L: () => fnNode([h("span", { text: url + " · " + tail })]) },
      fn: { S: [h("span", { class: bad ? "bad" : null, text: String(last.code === null ? dpMiss(last) : last.code) }), h("span", { text: " · " + tail })] } };
  }
  // The same row shape as the others (name, title, tab, tab name, model, category), after the countdown: dash.py's LAYOUT_TILES lists the same order.
  [["checks", () => L('Checks'), "board", 'Board', checksModel, 3], ["deploy", () => L('Deployment'), "board", 'Board', deployModel, 3]].forEach(function (x) { TILES.push({ n: x[0], title: x[1], tab: x[2], tabName: x[3], model: x[4], cat: x[5] }); });
  TILE_NAMES.push("checks", "deploy");
  ASK.checks = () => L('Which pull request is failing, and why?');
  ASK.deploy = () => L('Does the app answer, and how fast?');
  /* live:end */
