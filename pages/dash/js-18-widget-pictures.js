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
  function nm(id) { return String(id).replace(/^[A-Z]+-/, ""); }
  function wide() { return window.matchMedia && matchMedia("(max-width:640px)").matches ? 296 : 524; }
  function colMark(items, labels) {
    var mx = Math.max.apply(null, [120].concat(items.map(x => x.v))), H = v => (v / mx * 100).toFixed(1);
    var lc = h("div", { class: "lc" }, [h("div", { class: "ln", style: "bottom:" + H(100) + "%" })].concat(items.map(function (x) {
      return h("div", { class: "c" }, [h("i", { style: "height:" + H(Math.min(x.v, 100)) + "%" }), x.v > 100 ? h("i", { class: "o", style: "bottom:" + H(100) + "%;height:" + H(x.v - 100) + "%" }) : null,
        h("em", { class: x.v > 100 ? "bad" : null, style: "bottom:calc(" + H(x.v) + "% + 4px)", text: String(x.v) })]);
    })));
    return h("div", { class: "lcw" }, [lc, labels ? h("div", { class: "lcl" }, items.map(function (x) { return h("span", { text: nm(x.id) }); })) : null]);
  }
  function laneMark(rows) {
    return [h("div", { class: "ln2" }, rows.map(function (r) {
      return h("div", { class: "lane" }, [h("span", { text: r.a }), h("span", { class: "t" }, r.segs.map(function (g) { return h("i", { class: g.k || null, style: "left:" + Math.max(0, 100 - g.s / 1.2).toFixed(1) + "%;width:" + ((Math.min(g.s, 120) - g.e) / 1.2).toFixed(1) + "%" }); })), h("span", { class: "d" + (r.bad ? " bad" : ""), text: r.d })]);
    })), h("div", { class: "axl" }, [h("span"), h("div", {}, [h("span", { text: "-2 h" }), h("span", { text: "-1 h" }), h("span", { text: L('now') })]), h("span")])];
  }
  function fanMark(id, ids, w, rh, short) {
    var more = ids.length > 5 ? ids.length - 4 : 0, sh = more ? ids.slice(0, 4) : ids, n = sh.length + (more ? 1 : 0), ht = Math.max(24, n * rh + 4), m = ht / 2, nw = short ? 36 : 60;
    var kids = [sv("rect", { class: "nb", x: 0, y: m - 8, width: 56, height: 16, rx: 3 }), sx(28, m + 4, nm(id), "nb on", "middle")];
    sh.concat(more ? ["+" + more] : []).forEach(function (x, i) {
      var y = i * rh + (ht - n * rh) / 2 + 1, ym = y + (rh - 2) / 2;
      kids.push(sv("path", { class: "ln", d: "M56 " + m + "H" + (56 + (w - 56 - nw) / 2) + "V" + ym + "H" + (w - nw) }), sv("rect", { class: "nd", x: w - nw, y: y, width: nw, height: rh - 2, rx: 3 }), sx(w - nw / 2, ym + 4, short || x.charAt(0) === "+" ? nm(x) : x, "ink2", "middle"));
    });
    return pic(w, ht, id + ": " + ids.length + " " + L('wait'), kids);
  }
  function lineMark(w, mins, win, gap, labels) {
    var X = m => 8 + (w - 16) * (1 - m / win), ht = labels ? 60 : 36, y = labels ? 32 : 20, kids = [sv("line", { class: "ax", x1: 8, y1: y, x2: w - 8, y2: y })];
    for (var i = 0; i <= 6; i++) kids.push(sv("line", { class: "ax", x1: 8 + (w - 16) * i / 6, y1: y, x2: 8 + (w - 16) * i / 6, y2: y + 4 }));
    if (labels) {
      if (gap) kids.push(sv("path", { class: "gap", d: "M" + (X(gap[0]) + 4) + " 18V12H" + (X(gap[1]) - 4) + "V18" }), sx((X(gap[0]) + X(gap[1])) / 2, 8, span(gap[2] * 60) + " " + L('without one'), "redt", "middle"));
      kids.push(sx(8, ht - 2, "-" + win / 60 + " h"), sx(w - 8, ht - 2, L('now'), null, "end"));
    }
    mins.forEach(function (m, i) { kids.push(sv("circle", { class: "gr", cx: X(m), cy: y, r: i ? 4 : 6 })); });
    return pic(w, ht, L('Last integrations'), kids);
  }
  function plotMark(w, ht, plan, time, lab) {
    var pl = lab ? 28 : 8, pb = lab ? 18 : 4, W = w - pl - 8, Hh = ht - pb - 4, X = v => pl + W * v / 100, Y = v => 4 + Hh * (1 - v / 100), gap = plan - time;
    var kids = [sv("rect", { class: "band", x: pl, y: 4, width: W, height: Hh }), sv("line", { class: "dg", x1: X(0), y1: Y(0), x2: X(100), y2: Y(100) }), sv("line", { class: "fz", x1: X(100), y1: 4, x2: X(100), y2: 4 + Hh }),
      sv("line", { class: "gp", x1: X(time), y1: Y(plan), x2: X(time), y2: Y(time) }), sv("circle", { class: "pt", cx: X(time), cy: Y(plan), r: 5 })];
    if (lab) kids.push(sx(pl - 4, 14, "100", null, "end"), sx(pl - 4, 4 + Hh, "0", null, "end"), sx(pl + 4, 16, L('plan %')), sx(X(100) - 4, 16, L('freeze'), null, "end"), sx(w - 8, ht - 4, L('time gone, %'), null, "end"),
      gap < 0 ? sx(X(time) - 8, (Y(plan) + Y(time)) / 2 + 4, -gap + " " + L('pts'), "redt", "end") : null);
    return pic(w, ht, L('Plan integrated') + " " + plan + " %, " + L('time gone') + " " + time + " %", kids);
  }
  function seqMark(w, who, ms, rh, names) {
    var cw = (w - 24) / who.length, cx = i => 12 + cw * (i + .5), ht = 24 + ms.length * rh + 4, kids = [];
    who.forEach(function (p, i) { kids.push(sx(cx(i), 12, names ? p : p === "you" ? p : p.replace(/^kit-/, "k"), p === "you" ? "acc" : null, "middle"), sv("line", { class: "dg", x1: cx(i), y1: 18, x2: cx(i), y2: ht - 2 })); });
    ms.forEach(function (m, i) {
      var a = who.indexOf(m.f), b = who.indexOf(m.to), y = 24 + i * rh + rh / 2, d = b > a ? -1 : 1, y2 = m.you ? " you" : "";
      kids.push(sv("line", { class: "ar" + y2, x1: cx(a), y1: y, x2: cx(b) + d * 5, y2: y }), sv("path", { class: "ah" + y2, d: "M" + cx(b) + " " + y + "l" + d * 7 + " -4v8z" }), sv("circle", { class: "nb", cx: cx(a), cy: y, r: 3 }));
    });
    return pic(w, ht, L('Recent messages'), kids);
  }
  function popMark(items, gap) {
    var mx = Math.max.apply(null, [150].concat(items.map(x => x.v))) * 1.1, X = v => (v / mx * 100).toFixed(1);
    return h("div", { class: "ll" + (gap ? " big" : "") }, items.map(function (x) {
      var o = !!x.red;
      return h("div", { class: "r" }, [h("span", { text: x.id }), h("span", { class: "t" }, [h("s", { style: "left:" + X(100) + "%" }), h("u", { class: o ? "o" : null, style: "left:" + X(Math.min(x.v, 100)) + "%;width:" + (X(Math.max(x.v, 100)) - X(Math.min(x.v, 100))).toFixed(1) + "%" }), h("b", { class: o ? "o" : null, style: "left:" + X(x.v) + "%" })]), h("span", { class: "v" + (o ? " bad" : ""), text: x.v + " %" })]);
    }));
  }
  function barMark(v) {
    var mx = Math.max(150, v) * 1.1, X = n => (n / mx * 100).toFixed(1);
    return h("div", { class: "bu" }, [h("i", { style: "width:" + X(Math.min(v, 100)) + "%" }), v > 100 ? h("i", { class: "o", style: "left:" + X(100) + "%;width:" + X(v - 100) + "%" }) : null, h("s", { style: "left:" + X(100) + "%" })]);
  }
  /* widgets:end */
