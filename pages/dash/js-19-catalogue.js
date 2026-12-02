  /* widgets:begin */
  // The area under the two columns and the tray that fills it (UAK-166); nothing is placed until it is chosen.
  var TRAY = { open: false, cat: "Decide" };
  function trayToggle() {
    TRAY.open = !TRAY.open; TRAY.cat = CATS[0]; FOCUS = TRAY.open ? "" : "tray:open"; render();
    var f = TRAY.open && document.querySelector(".tray [data-cat]"); if (f) f.focus();
  }
  function tilePlace(name, def) {
    TRAY.open = false; arrGo(arrTile(arrangement(D), name, "S", TILE_NAMES), name, "placed", def.title() + " · " + L('Added'), null);
    var el = document.querySelector('.deck > [data-c="' + name + '"]'); if (el) { el.setAttribute("tabindex", "-1"); el.focus(); }
  }
  // This page has no server, so it has no field for a sentence (UAK-218): the tray of a new component says the command that takes one, with a
  // placeholder a person reads as theirs to replace, in their language.
  function agAsk() { return 'bash .uak/bin/uak dash ask "' + L('what you want to see') + '"'; }
  function trayNode(d, lay) {
    var have = {}, names = TILES.filter(t => CATS[t.cat] === TRAY.cat && (!t.offer || have[t.n] || t.offer(d))), cl = [L('Decide'), L('The team'), L('Time and cost'), L('Verify'), L('Specs')], cats = CATS.filter((c, i) => i < 4 || SP_SPECS.length);
    (lay.tiles || []).forEach(function (t) { have[t.n] = 1; });
    return h("div", { class: "tray", role: "region", "aria-label": L('Add a component') }, [
      h("div", { class: "th2" }, [h("h2", { text: L('Add a component') }), h("div", { class: "seg", role: "group", "aria-label": L('Category') }, cats.map(function (c, i) {
        return h("button", { type: "button", "data-cat": c, "data-f": "cat:" + c, "aria-pressed": String(c === TRAY.cat), text: cl[i], on: function () { TRAY.cat = c; FOCUS = "cat:" + c; render(); } });
      }))]),
      h("p", { class: "sub", text: CATSUB[CATS.indexOf(TRAY.cat)]() + " " + L('Each one is shown as it will look, at its small size.') }),
      names.length ? h("div", { class: "opts" }, names.map(function (def) {
        return h("button", { type: "button", class: "opt", "data-c": def.n, disabled: have[def.n] ? "" : null, on: function () { tilePlace(def.n, def); } }, [guard(def.n, function () { return tileNode(def, d, "S", h("span", { class: "chip", text: have[def.n] ? L('Placed') : L('Add') })); }), h("span", { class: "oq", text: ASK[def.n]() })]);
      })) : h("p", { class: "empty1", text: L('Checks and Deployment are coming.') }),
      h("div", { class: "dh" }, [h("div", { class: "th2" }, [h("span", { class: "sub", text: L('Or say what you want to see: run this in your project\'s folder') }), copyBox(agAsk())])])]);
  }
  function sizeControls(def, lay, sz) {
    var title = def.spec ? def.n : def.title();   // an attribute never carries the text of a spec
    return [h("span", { class: "seg", role: "group", "aria-label": L('Size') }, ["S", "M", "L"].map(function (z) {
      return h("button", { type: "button", "data-f": def.n + ":size-" + z, "aria-pressed": String(sz === z), title: title + " · " + z, text: z, on: function (e) { arrGo(arrSize(lay, def.n, z), def.n, "size-" + z, title + " · " + z, this, e); } });
    })), h("button", { class: "chip", type: "button", "data-f": def.n + ":remove", "aria-label": L('Remove') + " · " + title, title: L('Remove'), on: function (e) { arrGo(arrUntile(lay, def.n), def.n, "remove", title + " · " + L('Removed'), this, e); } }, [icon(I.x)])];
  }
  function widgetsArea(d, lay, arr) {
    var tiles = lay.tiles || [], kids = [];
    if (!tiles.length && !TRAY.open) return null;
    if (TRAY.open) kids.push(trayNode(d, lay));
    if (tiles.length) kids.push(h("div", { class: "dh" }, [h("h2", { text: L('Components') }), h("span", { class: "n", text: tiles.length + " · " + L('added by you') })]));
    if (tiles.length) kids.push(h("div", { class: "deck" }, tiles.map(function (t) {
      var def = TILES.filter(x => x.n === t.n)[0];
      return guard(t.n, function () { return tileNode(def, d, t.s, arr ? h("span", { class: "x" }, sizeControls(def, lay, t.s)) : null); });
    })));
    return h("div", { class: "wgs" }, kids);
  }
  /* widgets:end */
