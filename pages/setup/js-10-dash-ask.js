        // UAK-218: say what you want to see. The server validates the person's own tool's whole answer; the page polls the wait once a second
        // (never past ASK_BOUND s), previews plain sentences, applies nothing until Apply. Server and model strings go in with textContent.
        var ASK_LIMIT = 60, ASK_BOUND = 75, ASK_EXAMPLE = "the agents of mine that are reviewing, with how long, in green",
          ask = { seq: 0, phase: "open", poll: null, watch: null, started: 0, view: null, checked: false, id: "", busy: false, changed: null },
          ASK_STEPS = { remove: "Take {name} off your dashboard.", size: "Make {name} size {size}.", accent: "Give {name} the accent {part}.",
            hide: "Hide the part \u201c{part}\u201d of {name}.", show: "Show the part \u201c{part}\u201d of {name}.", title: "Call {name} \u201c{part}\u201d." },
          // What the server names by a closed word is said in the person's language here (each one has its Spanish in the catalogue); a name it does
          // not know (a component the person wrote) is theirs and goes in as it is.
          ASK_NAMES = { queue: "Review queue", blockers: "What unblocks what", talk: "Recent messages", mine: "My agents", merges: "Last integrations",
            clock: "Event clock", cost: "Cost per task", countdown: "Countdown", checks: "Checks of open pull requests", deploy: "Deployment",
            needs: "What waits for you", map: "Map of tasks", tasks: "Tasks", lanes: "Lanes", progress: "Progress", agents: "Agents", pace: "Pace", tokens: "Tokens" },
          ASK_WORDS = { ink: "ink", violet: "violet", S: "small", M: "medium", L: "large", title: "title", sentence: "sentence", legend: "legend", rows: "rows", link: "link" },
          ASK_LISTS = { tasks: "the tasks", agents: "the agents", reviews: "the reviews", moves: "the moves of the tasks", messages: "the messages",
            tokens: "the tokens spent", merges: "the integrations", checks: "the checks", deploy: "the answers of the deployed app" },
          ASK_MARKS = { number: "one number", rows: "rows", column: "columns", lane: "lanes", fan: "a fan", line: "a line", lollipop: "lollipops", bars: "bars", matrix: "a matrix", curve: "a curve" },
          ASK_COLUMNS = { id: "id", title: "title", state: "state", owner: "owner", priority: "priority", age: "age", name: "name", status: "status", human: "person",
            events: "events", messages: "messages", task: "task", verdict: "verdict", reviewer: "reviewer", kind: "kind", agent: "agent", from: "from", to: "to",
            text: "text", tokens: "tokens", pr: "pull request", code: "code", ms: "milliseconds", count: "count" };
        function askWord(table, key) { return Object.prototype.hasOwnProperty.call(table, key) ? UAKWorkspace.t(table[key]) : key; }
        function askSay(text) { el("dash-ask-live").textContent = ""; setTimeout(function () { el("dash-ask-live").textContent = text; }, 30); }
        function askShow(phase) {
          ask.phase = phase;
          ["wait:asking", "preview:preview", "applied:applied", "error:refused", "notool:notool"].forEach(function (p) {
            el("dash-ask-" + p.split(":")[0]).hidden = phase !== p.split(":")[1]; });
          var busy = phase === "asking" || phase === "preview";
          el("dash-ask-send").hidden = busy;
          el("dash-ask-sentence").disabled = busy; el("dash-ask-go").disabled = busy || !el("dash-ask-sentence").value.trim();
          if (phase !== "asking" && ask.poll) { clearInterval(ask.poll); ask.poll = null; }
          if (phase === "preview" && !ask.watch) ask.watch = setInterval(askWatch, 2000);
          if (phase !== "preview" && ask.watch) { clearInterval(ask.watch); ask.watch = null; }
        }
        // A preview is applied only by its id (the server refuses any other). While this page shows one, it looks every 2 s whether it is still
        // the one waiting: another page may have applied or discarded it and asked again. Then this page redraws what waits now and says so.
        async function askWatch() {
          if (ask.busy) return;
          var view;
          try { view = await api("dash/ask"); } catch (e) { if (e.gone && ask.watch) { clearInterval(ask.watch); ask.watch = null; } return; }
          if (!ask.busy && ask.phase === "preview" && (view.id !== ask.id || view.phase !== "preview")) askChanged(view);
        }
        function askChanged(view, lead) {
          ask.changed = { lead: lead || "The change on this page was decided or replaced in another page, so nothing was applied from here.",
            tail: view.phase === "preview" ? "This is the one waiting now." : view.phase === "asking" ? "Another one is being prepared." :
              view.phase === "applying" ? "" : "No change is waiting now." };   // while it is applied the lead already says so: "none waiting" would be false
          ask.id = view.id || "";
          el("dash-ask-sentence").value = view.phase === "preview" || view.phase === "asking" ? view.sentence || "" : "";
          if (view.phase === "preview") { askDraw(view); askShow("preview"); }
          else if (view.phase === "asking") { ask.started = Date.now() - (view.elapsed || 0) * 1000; askBegin(); }
          else askShow("open");
          askNote(); askSay(el("dash-ask-changed").textContent);
        }
        function askNote() {
          el("dash-ask-changed").hidden = !ask.changed;
          el("dash-ask-changed").textContent = ask.changed ? UAKWorkspace.t(ask.changed.lead) + (ask.changed.tail ? " " + UAKWorkspace.t(ask.changed.tail) : "") : "";
        }
        function askQuiet() { ask.changed = null; askNote(); }
        // A refusal that says this page's change is not the one waiting: read what waits now and show it (never apply it).
        async function askStale(lead) {
          try { askChanged(await api("dash/ask"), lead); } catch (e) { if (!e.gone) askFail(e.message); }
        }
        // The new card of this answer is said by its title, in quotes (the person never wrote its id); any other name the person wrote goes in as it is.
        // In Spanish an existing card is quoted too («Costo por tarea»): a bare name there reads as part of the sentence.
        function askName(key) {
          var spec = ask.view && ask.view.spec, name = askWord(ASK_NAMES, key);
          if (!Object.prototype.hasOwnProperty.call(ASK_NAMES, key) && spec && spec.name === key && spec.title) return UAKWorkspace.format("\u201c{text}\u201d", { text: spec.title });
          return UAKWorkspace.language() === "es" ? UAKWorkspace.format("\u201c{text}\u201d", { text: name }) : name;
        }
        function askStep(w) {
          var v = { name: askName(w[1]), size: askWord(ASK_WORDS, w[2]), part: w[0] === "title" ? w[2] : askWord(ASK_WORDS, w[2]), other: askName(w[3]) },
            text = ASK_STEPS[w[0]];
          if (w[0] === "place") text = w[2] ? "Show {name} on your dashboard, size {size}." : "Show {name} on your dashboard.";
          if (w[0] === "move") text = w[2] === "before" ? "Move {name} before {other}." : "Move {name} after {other}.";
          return text ? UAKWorkspace.format(text, v) : UAKWorkspace.format("Change: {words}", { words: w.join(" ") });
        }
        // What a new component would draw, as a sentence about its card: what it lists, as what, its columns by name, how many rows the project has today.
        function askCard(spec) {
          var cols = (spec.columns || []).map(function (c) { return UAKWorkspace.format("\u201c{text}\u201d", { text: askWord(ASK_COLUMNS, c) }); }).join(", "), n = spec.count || 0,
            what = UAKWorkspace.format("It lists {list}, as {mark}, with the columns {columns}.", { list: askWord(ASK_LISTS, spec.source), mark: askWord(ASK_MARKS, spec.mark), columns: cols });
          if (!spec.data) return what + " " + UAKWorkspace.t("Your project's data could not be read now, so it cannot be counted here.");
          return what + " " + UAKWorkspace.format(n === 0 ? "Today your project has no rows for it." : n === 1 ? "Today your project has 1 row for it." : "Today your project has {n} rows for it.", { n: n });
        }
        function askDraw(view) {
          ask.view = view;
          el("dash-ask-steps").replaceChildren.apply(el("dash-ask-steps"), (view.steps || []).map(function (s) {
            var li = document.createElement("li"); li.textContent = askStep(s.words || []); return li;
          }));
          // What else is under the columns, said plainly (each one with its size); said nowhere when nothing is.
          var under = (view.after || []).map(function (t) { var p = String(t).split(" "); return askWord(ASK_NAMES, p[0]) + " (" + askWord(ASK_WORDS, p[1]) + ")"; });
          el("dash-ask-layout").hidden = !under.length;
          el("dash-ask-layout").textContent = under.length ? UAKWorkspace.format("Under the columns your dashboard will show: {list}.", { list: under.join(", ") }) : "";
          var spec = view.spec;
          el("dash-ask-spec").hidden = !spec;
          if (spec) {
            el("dash-ask-spec-title").textContent = UAKWorkspace.format("A new card: “{title}”", spec);
            el("dash-ask-spec-what").textContent = askCard(spec); el("dash-ask-spec-note").hidden = false;
            el("dash-ask-spec-lines").parentElement.hidden = !(spec.data && (spec.rows || []).length);
            el("dash-ask-spec-lines").textContent = (spec.rows || []).map(function (r) { return r.join("  |  "); }).join("\n");
          }
          el("dash-ask-cost").textContent = view.tokens ? UAKWorkspace.format("Reading used {n} tokens.", { n: view.tokens }) : "";
        }
        function askFail(message) {
          el("dash-ask-error").textContent = UAKWorkspace.t(message || "Nothing changed: the request could not run.");
          askShow("refused"); askSay(el("dash-ask-error").textContent);
        }
        function askTick() {
          var secs = Math.max(0, Math.floor((Date.now() - ask.started) / 1000)), clock = Math.floor(secs / 60) + ":" + (secs % 60 < 10 ? "0" : "") + (secs % 60);
          el("dash-ask-elapsed").textContent = UAKWorkspace.format("{used} of {limit}", { used: clock, limit: "1:00" }); el("dash-ask-bar").style.width = Math.min(100, (secs / ASK_LIMIT) * 100 + 3) + "%";
          el("dash-ask-barbox").setAttribute("aria-valuenow", String(Math.min(ASK_LIMIT, secs)));
          return secs;
        }
        function askBegin() {
          askShow("asking");
          askTick();
          if (ask.poll) clearInterval(ask.poll);
          ask.poll = setInterval(async function () {
            if (askTick() > ASK_BOUND) return askFail("Nothing changed: no answer came back in time.");
            try { askApply(await api("dash/ask")); } catch (e) { if (e.gone) { clearInterval(ask.poll); ask.poll = null; } }
          }, 1000);
        }
        function askApply(view) {
          if (!view || ask.busy) return;
          if (ask.phase === "asking" && view.id !== ask.id) return askChanged(view);   // another page ended this request and asked its own
          if (ask.phase === "preview" && view.phase === "preview") return;
          if (view.phase === "asking") {
            if (ask.phase !== "asking") { ask.started = Date.now() - (view.elapsed || 0) * 1000; askBegin(); }
          } else if (view.phase === "preview") {
            askDraw(view); askShow("preview");
            askSay(UAKWorkspace.format("The change is ready to look at: {n} steps. Nothing has changed yet.", { n: (view.steps || []).length }));
            el("dash-ask-apply").focus();
          } else if (view.phase === "refused" || view.phase === "failed") {
            if (ask.phase === "asking") askFail(view.error);
          } else if (ask.phase === "asking") { askShow("open"); el("dash-ask-sentence").focus(); }
        }
        // Once, when the screen first shows: a request that was running or waiting for a decision comes back.
        async function askLoad() {
          if (ask.checked) return;
          ask.checked = true; try {
            var view = await api("dash/ask");
            if (view.phase === "asking" || view.phase === "preview") { el("dash-ask-sentence").value = view.sentence || ""; ask.id = view.id || ""; askApply(view); }
          } catch (e) {}
        }
        // A check the page started may still be running (409): ask again every second, at most 30 times, with the wait already shown.
        async function askSend() {
          var sentence = el("dash-ask-sentence").value.trim();
          if (!sentence || el("dash-ask-go").disabled) return;
          askQuiet(); ask.started = Date.now(); askShow("asking"); askTick(); el("dash-ask-cancel").focus();
          // Cancel before the server named the request: there is no id to send yet. The page leaves at once (seq moves on) and, when the id
          // arrives, discards that request quietly: it is not "another page's" change.
          var mine = ++ask.seq;
          for (var tries = 0; tries < 30 && mine === ask.seq && ask.phase === "asking"; tries++) {
            try {
              var sent = (await api("dash/ask", { sentence: sentence })).id || "";
              if (mine !== ask.seq) {
                ask.busy = true;
                try { if (sent) await api("dash/ask/discard", { id: sent }); } catch (e) {} finally { ask.busy = false; }
                return;
              }
              ask.id = sent;
              ask.started = Date.now();
              askBegin();
              return askSay(UAKWorkspace.t("Your coding tool is reading the sentence. It can be cancelled."));
            } catch (e) {
              if (e.gone || mine !== ask.seq) return;
              if (e.body && e.body.stale) return askStale(e.message);   // a change waits for a decision (maybe from another page): show it
              if (e.status !== 409) {
                if (!/^No coding tool here/.test(e.message)) return askFail(e.message);
                el("dash-ask-notool-why").textContent = UAKWorkspace.t(e.message);
                askShow("notool");
                return askSay(el("dash-ask-notool-why").textContent);
              }
              askTick();
              await new Promise(function (done) { setTimeout(done, 1000); });
            }
          }
          if (ask.phase === "asking") askFail("Nothing changed: no answer came back in time.");
        }
        async function askLeave() {
          askQuiet();
          if (this.id === "dash-ask-cancel" && ask.phase === "asking" && !ask.id) ask.seq++;   // still starting: nothing to name yet (see askSend)
          else if (this.id !== "dash-ask-again") {
            ask.busy = true;
            // A Discard that lost to an Apply of another page is refused with the truth (it was applied, and how to take it back): show that sentence.
            try { await api("dash/ask/discard", { id: ask.id }); } catch (e) { if (e.gone) return; if (e.body && e.body.stale) return askStale(e.message); }
            finally { ask.busy = false; }
          }
          askShow("open"); el("dash-ask-sentence").focus();
        }
        el("dash-ask-go").onclick = askSend;
        ["cancel", "discard", "again"].forEach(function (n) { el("dash-ask-" + n).onclick = askLeave; });
        el("dash-ask-sentence").addEventListener("keydown", function (ev) {
          if (ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); askSend(); }
        });
        el("dash-ask-sentence").addEventListener("input", function () {
          el("dash-ask-go").disabled = !el("dash-ask-sentence").value.trim();
          if (ask.phase === "refused" || ask.phase === "notool") askShow("open");
        });
        el("dash-ask-apply").onclick = async function () {
          el("dash-ask-apply").disabled = true; el("dash-ask-discard").disabled = true; ask.busy = true; askQuiet();   // its own Discard waits for the Apply to end
          try {
            var n = (await api("dash/ask/apply", { id: ask.id })).applied || 0, what = el("dash-ask-applied-what");
            what.textContent = UAKWorkspace.format(n === 1 ? "Applied 1 change to your dashboard." : "Applied {n} changes to your dashboard.", { n: n });
            el("dash-ask-sentence").value = "";
            askShow("applied"); askSay(what.textContent); what.tabIndex = -1; what.focus();
            if (!dashboardLoading) loadDashboard();
          } catch (e) {
            if (e.gone) return;
            if (e.body && e.body.stale) await askStale(); else askFail(e.message);   // a replaced or used change: nothing applied, the current one shown
          } finally { ask.busy = false; el("dash-ask-apply").disabled = false; el("dash-ask-discard").disabled = false; }
        };
        function askPlaceholder() {
          el("dash-ask-sentence").placeholder = UAKWorkspace.format("For example: {example}", { example: UAKWorkspace.t(ASK_EXAMPLE) });
          if (ask.phase === "preview" && ask.view) askDraw(ask.view);
          askNote();
        }
        window.addEventListener("uak:language", askPlaceholder);
        askPlaceholder();
