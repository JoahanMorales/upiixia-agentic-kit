  /* widgets:begin */
  // The shared marks (UAK-166): one function per kind of mark, DOM and text nodes only.
  function sv(tag, a, kids) {
    var e = document.createElementNS(NS, tag);
    for (var k in a) if (a[k] !== null && a[k] !== undefined) e.setAttribute(k, a[k]);
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }
  function sx(x, y, s, cls, end) { var e = sv("text", { x: x, y: y, class: cls || null, "text-anchor": end || null }); e.textContent = s; return e; }
  function pic(w, ht, label, kids) { return sv("svg", { class: "pic", width: w, height: ht, viewBox: "0 0 " + w + " " + ht, role: "img", "aria-label": label }, kids); }
  var GX = 0;   // the height a hidden part left free (UAK-216): the marks drawn as a picture add it to their own, so a card with parts hidden is filled (js-22 sets it, measured)
  function wrapLabel(s, n) {   // a label on as many lines as it needs, broken at a space or a dash, a word longer than a line broken where it must: nothing is cut, nothing ends in an ellipsis
    var out = [], line = "";
    (String(s).match(/[^ -]+[ -]?|[ -]/g) || [""]).forEach(function (w) {
      while (w.length > n) { if (line) { out.push(line); line = ""; } out.push(w.slice(0, n)); w = w.slice(n); }
      if (line.length + w.length > n && line) { out.push(line); line = ""; }
      line += w;
    });
    if (line) out.push(line);
    return out.map(x => x.replace(/ $/, ""));
  }
  function sxl(x, y, lines, cls, end) {   // the lines of a label under one another, the first at y
    var e = sv("text", { x: x, y: y, class: cls || null, "text-anchor": end || null });
    lines.forEach(function (l, i) { var t = sv("tspan", { x: x, dy: i ? 12 : 0 }); t.textContent = l; e.appendChild(t); });
    return e;
  }
  function nm(id) { return String(id).replace(/^[A-Z]+-/, ""); }
  function wide() { return window.matchMedia && matchMedia("(max-width:640px)").matches ? 296 : 524; }
  function colMark(items, labels) {
    var mx = Math.max.apply(null, [120].concat(items.map(x => x.v))), H = v => (v / mx * 100).toFixed(1);
    var lc = h("div", { class: "lc" }, [h("div", { class: "ln", style: "bottom:" + H(100) + "%" })].concat(items.map(function (x) {
      return h("div", { class: "c" }, [h("i", { style: "height:" + H(Math.min(x.v, 100)) + "%" }), x.v > 100 ? h("i", { class: "o", style: "bottom:" + H(100) + "%;height:" + H(x.v - 100) + "%" }) : null,
        h("em", { class: x.v > 100 ? "bad" : null, style: "bottom:calc(" + H(x.v) + "% + 4px)", text: String(x.v) })]);
    })));
    var key = labels && items.some(x => nm(x.id).length > 5);   // labels that do not fit under a column go in a key under the columns, whole
    return h("div", { class: "lcw" }, [lc, labels ? h("div", { class: "lcl" }, items.map(function (x, i) { return h("span", { text: key ? String(i + 1) : nm(x.id) }); })) : null,
      key ? h("p", { class: "lck" }, items.map(function (x, i) { return h("span", { text: (i + 1) + " " + nm(x.id) }); })) : null]);
  }
  function laneMark(rows) {
    var key = rows.some(r => String(r.a).length > 8);   // names too long for the first column go in a key under the lanes, whole
    return [h("div", { class: "ln2" }, rows.map(function (r, i) {
      return h("div", { class: "lane" }, [h("span", { text: key ? String(i + 1) : r.a }), h("span", { class: "t" }, r.segs.map(function (g) { return h("i", { class: g.k || null, style: "left:" + Math.max(0, 100 - g.s / 1.2).toFixed(1) + "%;width:" + ((Math.min(g.s, 120) - g.e) / 1.2).toFixed(1) + "%" }); })), h("span", { class: "d" + (r.bad ? " bad" : ""), text: r.d })]);
    })), h("div", { class: "axl" }, [h("span"), h("div", {}, [h("span", { text: "-2 h" }), h("span", { text: "-1 h" }), h("span", { text: L('now') })]), h("span")]), key ? h("p", { class: "lck" }, rows.map((r, i) => h("span", { text: (i + 1) + " " + r.a }))) : null];
  }
  function fanMark(id, ids, w, rh, short) {
    var more = ids.length > 5 ? ids.length - 4 : 0, sh = (more ? ids.slice(0, 4) : ids).concat(more ? ["+" + more] : []), n = sh.length, nw0 = short ? 36 : 60;
    var tx = sh.map(x => short || x.charAt(0) === "+" ? nm(x) : x), nw = Math.max(nw0, Math.min(w - 56 - 24, Math.max.apply(null, tx.map(x => Math.min(x.length, 22))) * 7 + 12)), per = Math.max(4, Math.floor((nw - 12) / 7));
    var ls = tx.map(x => wrapLabel(x, per)), hs = ls.map(l => Math.max(rh, l.length * 12 + 8) + Math.floor(GX / n)), ht = Math.max(24, hs.reduce((q, v) => q + v, 0) + 4), m = ht / 2, y = 2;
    var kids = [sv("rect", { class: "nb", x: 0, y: m - 8, width: 56, height: 16, rx: 3 }), sx(28, m + 4, nm(id), "nb on", "middle")];
    sh.forEach(function (x, i) {
      var top = y, hh = Math.min(hs[i] - 2, ls[i].length * 12 + 12), ym = top + (hs[i] - 2) / 2;
      kids.push(sv("path", { class: "ln", d: "M56 " + m + "H" + (56 + (w - 56 - nw) / 2) + "V" + ym + "H" + (w - nw) }), sv("rect", { class: "nd", x: w - nw, y: ym - hh / 2, width: nw, height: hh, rx: 3 }), sxl(w - nw / 2, ym + 4 - (ls[i].length - 1) * 6, ls[i], "ink2", "middle"));
      y += hs[i];
    });
    return pic(w, ht, id + ": " + ids.length + " " + L('wait'), kids);
  }
  function lineMark(w, mins, win, gap, labels) {
    var X = m => 8 + (w - 16) * (1 - m / win), ht = (labels ? 60 : 36) + GX, y = (labels ? 32 : 20) + GX, kids = [];
    if (GX > 0) for (var g = 0; g <= 6; g++) kids.push(sv("line", { class: "dg", x1: 8 + (w - 16) * g / 6, y1: labels ? 20 : 4, x2: 8 + (w - 16) * g / 6, y2: y }));   // the room is a time grid: the integrations that came close stack upward
    kids.push(sv("line", { class: "ax", x1: 8, y1: y, x2: w - 8, y2: y }));
    for (var i = 0; i <= 6; i++) kids.push(sv("line", { class: "ax", x1: 8 + (w - 16) * i / 6, y1: y, x2: 8 + (w - 16) * i / 6, y2: y + 4 }));
    if (labels) {
      var gl = gap ? span(gap[2] * 60) + " " + L('without one') : "";   // the label stays inside the picture whatever side the gap is on
      if (gap) kids.push(sv("path", { class: "gap", d: "M" + (X(gap[0]) + 4) + " 18V12H" + (X(gap[1]) - 4) + "V18" }), sx(Math.max(8 + gl.length * 3.4, Math.min(w - 8 - gl.length * 3.4, (X(gap[0]) + X(gap[1])) / 2)), 10, gl, "redt", "middle"));
      kids.push(sx(8, ht - 2, "-" + win / 60 + " h"), sx(w - 8, ht - 2, L('now'), null, "end"));
    }
    var xs = [];
    mins.forEach(function (m, i) {
      var r = i ? 4 : 6, cx = X(m), lvl = 0;
      if (GX > 0) while (xs.some(q => q[2] === lvl && Math.abs(q[0] - cx) < r + q[1] + 1) && lvl < 12) lvl++;
      xs.push([cx, r, lvl]);
      kids.push(sv("circle", { class: "gr", cx: cx, cy: y - lvl * 10, r: r }));
    });
    return pic(w, ht, L('Last integrations'), kids);
  }
  function plotMark(w, ht, plan, time, lab) {
    ht += GX;
    var pl = lab ? 28 : 8, pb = lab ? 18 : 4, W = w - pl - 8, Hh = ht - pb - 4, X = v => pl + W * v / 100, Y = v => 4 + Hh * (1 - v / 100), gap = plan - time;
    var kids = [sv("rect", { class: "band", x: pl, y: 4, width: W, height: Hh }), sv("line", { class: "dg", x1: X(0), y1: Y(0), x2: X(100), y2: Y(100) }), sv("line", { class: "fz", x1: X(100), y1: 4, x2: X(100), y2: 4 + Hh }),
      sv("line", { class: "gp", x1: X(time), y1: Y(plan), x2: X(time), y2: Y(time) }), sv("circle", { class: "pt", cx: X(time), cy: Y(plan), r: 5 })];
    if (lab) kids.push(sx(pl - 4, 14, "100", null, "end"), sx(pl - 4, 4 + Hh, "0", null, "end"), sx(pl + 4, 16, L('plan %')), sx(X(100) - 4, 16, L('freeze'), null, "end"), sx(w - 8, ht - 4, L('time gone, %'), null, "end"),
      gap < 0 ? sx(X(time) - 8, (Y(plan) + Y(time)) / 2 + 4, -gap + " " + L('pts'), "redt", "end") : null);
    return pic(w, ht, L('Plan integrated') + " " + plan + " %, " + L('time gone') + " " + time + " %", kids);
  }
  function seqMark(w, who, ms, rh, names) {
    var cw = (w - 24) / who.length, cx = i => 12 + cw * (i + .5), kids = [], per = Math.max(3, Math.floor((cw - 4) / 7));
    var ns = who.map(p => wrapLabel(names ? p : p === "you" ? p : p.replace(/^kit-/, "k"), per)), top = 12 * Math.max.apply(null, ns.map(l => l.length)) + 12, rh2 = rh + Math.floor(GX / Math.max(1, ms.length)), ht = top + ms.length * rh2 + 4;
    rh = rh2;
    who.forEach(function (p, i) { kids.push(sxl(cx(i), 12, ns[i], p === "you" ? "acc" : null, "middle"), sv("line", { class: "dg", x1: cx(i), y1: top - 6, x2: cx(i), y2: ht - 2 })); });
    ms.forEach(function (m, i) {
      var a = who.indexOf(m.f), b = who.indexOf(m.to), y = top + i * rh + rh / 2, d = b > a ? -1 : 1, y2 = m.you ? " you" : "";
      kids.push(sv("line", { class: "ar" + y2, x1: cx(a), y1: y, x2: cx(b) + d * 5, y2: y }), sv("path", { class: "ah" + y2, d: "M" + cx(b) + " " + y + "l" + d * 7 + " -4v8z" }), sv("circle", { class: "nb", cx: cx(a), cy: y, r: 3 }));
    });
    return pic(w, ht, L('Recent messages'), kids);
  }
  function popMark(items, gap) {
    var mx = Math.max.apply(null, [150].concat(items.map(x => x.v))) * 1.1, X = v => (v / mx * 100).toFixed(1);
    return h("div", { class: "ll" + (gap ? " big" : "") }, items.map(function (x) {
      var o = !!x.red;
      return h("div", { class: "r" + (String(x.id).length > 8 ? " wl" : "") }, [h("span", { text: x.id }), h("span", { class: "t" }, [h("s", { style: "left:" + X(100) + "%" }), h("u", { class: o ? "o" : null, style: "left:" + X(Math.min(x.v, 100)) + "%;width:" + (X(Math.max(x.v, 100)) - X(Math.min(x.v, 100))).toFixed(1) + "%" }), h("b", { class: o ? "o" : null, style: "left:" + X(x.v) + "%" })]), h("span", { class: "v" + (o ? " bad" : ""), text: x.v + " %" })]);
    }));
  }
  function barMark(v) {
    var mx = Math.max(150, v) * 1.1, X = n => (n / mx * 100).toFixed(1);
    return h("div", { class: "bu" }, [h("i", { style: "width:" + X(Math.min(v, 100)) + "%" }), v > 100 ? h("i", { class: "o", style: "left:" + X(100) + "%;width:" + X(v - 100) + "%" }) : null, h("s", { style: "left:" + X(100) + "%" })]);
  }
  /* widgets:end */
