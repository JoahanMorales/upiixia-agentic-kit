        function drawLiveUrl(url) {
          var link = el("live-url-link"),
            valid = typeof url === "string" && url.indexOf("https://") === 0;
          link.hidden = !valid;
          el("live-url-empty").hidden = valid;
          if (valid) {
            link.href = url;
            link.textContent = url;
          } else {
            link.removeAttribute("href");
            link.textContent = "";
          }
        }
        // Guided re-check: when the person comes back to the tab, and every minute while a blocker is shown,
        // in whichever section shows it (Configuration reads the status guidance, the Dashboard its own).
        var lastAutoCheck = 0;
        function autoCheck() {
          if (Date.now() - lastAutoCheck < 120000) return;
          var g =
            (currentSection === "dashboard" &&
              latestDashboard &&
              latestDashboard.guidance) ||
            state.guidance ||
            {};
          if (
            gone ||
            document.hidden ||
            document.body.dataset.profile !== "beginner" ||
            !state.installed ||
            operationBusy() ||
            requestBusy ||
            g.kind !== "todo"
          )
            return;
          lastAutoCheck = Date.now();
          startCheck(false);
          lastButton = currentSection === "dashboard" ? "next-check" : "check";
          api("check", {})
            .then(function () {
              checkRequested = true;
              return refresh();
            })
            .catch(function () {});
        }
        document.addEventListener("visibilitychange", autoCheck);
        // UAK-156: no timer runs the readiness check. It runs when the page loads, after an action and on a button;
        // coming back to the tab asks again at most every two minutes, and only while a blocker is shown.
        function operationBusy() {
          return isBusy(state.phase);
        }
        function isBusy(phase) {
          return ["installing", "checking", "planning", "approving", "publishing", "registering"].indexOf(phase) >= 0;
        }
        // The status heading (UI-012, r3): "ok" only when nothing is left to do; the gate's line in the page's language.
        function statusIcon(data) {
          if (isBusy(data.phase)) return "busy";
          if (data.ready) return "ok";
          var todo = (data.checks || []).some(function (c) { return c.state === "todo"; });
          return data.phase === "error" || todo || !data.installed ? "todo" : "ok";
        }
        function statusTitle(data) {
          var title = isBusy(data.phase)
            ? {
                installing: "Installing your workspace",
                planning: "Creating your plan",
                approving: "Publishing your plan",
                publishing: "Publishing the kit",
                registering: "Registering the reviewer…",
              }[data.phase] || "Checking your next steps"
            : data.ready
              ? "Your workspace is ready"
              : data.phase === "error"
                ? "Let’s resolve this step"
                : data.installed && (data.checks || []).length && data.guidance
                  ? data.guidance.title
                  : data.installed
                    ? data.phase === "installed"
                      ? "The kit is installed. Let’s get ready."
                      : "Kit files found. Let’s check your project."
                    : "Continue setting up your project";
          if (data.guidance && data.guidance.code && !isBusy(data.phase) && !data.ready && data.phase !== "error" &&
              data.installed && (data.checks || []).length)
            return UAKWorkspace.code(data.guidance.code, data.guidance.values);
          return UAKWorkspace.gate(UAKWorkspace.t(title || ""));
        }
        // Planning (UI-004). Plan text comes from files an agent wrote: it is shown with textContent only.
        var planView = null,
          planFor = "",
          plannerNames = { claude: "Claude Code", codex: "Codex", gemini: "Gemini CLI", cursor: "Cursor" };
        function selectedPlanner() {
          var input = document.querySelector("input[name=planner]:checked");
          return input ? input.value : "";
        }
        function setPlanBusy(busy) {
          var phase = busy ? state.phase : "",
            planned = !!(planView && planView.planned);
          // Waiting for an earlier step, or for a running operation, is blocked, not busy: it says why (UI-018,
          // UI-024 D-6.1). The publish-first reason lives only under Create the plan (A-F15: it was said 3 times).
          setWaiting(el("plan-create"), phase);
          if (!busy) setBlocked(el("plan-create"), planBlock(planView, selectedPlanner()));
          if (!busy && !planView) el("plan-create").disabled = true;
          setWaiting(el("plan-recheck"), phase);
          if (!planned) el("plan-recheck").disabled = true;
          el("plan-remote-note").hidden = !planView || !planView.remote_note;
          el("plan-remote-note").textContent = planView && planView.remote_note ? UAKWorkspace.t(planView.remote_note) : "";
          technical(el("plan-remote-note"), (planView && planView.remote_note && planView.remote_technical) || "");
          // The trust note is Claude Code's: shown only when Claude Code drafts the plan (D-1.1).
          el("plan-trust").hidden = !planView || !planView.trust_command || selectedPlanner() !== "claude";
          el("plan-trust-command").textContent = (planView && planView.trust_command) || "";
          trustLine(el("plan-trust-help"), planView && planView.trust_command ? planView.trust : undefined);
          setWaiting(el("plan-change"), phase, !planView || selectedPlanner() ? null : planBlock(planView, ""));
          if (!busy && !planView) el("plan-change").disabled = true;
          // A plan with problems: the click says what to do first (a rule break: undo it; lint: ask for changes).
          var why = !planned
            ? null
            : planView.violations.length
              ? { text: "Undo the planner's changes first, then create the plan again.", target: "plan-violations" }
              : planView.failed || !planView.lint.ok
                ? { text: "Fix the plan's problems first: ask for changes.", target: "plan-note" }
                : null;
          setWaiting(el("plan-approve"), phase, why);
          var blocked = !planned;
          if (!busy) el("plan-approve").disabled = blocked || (!why && !!planView.failed);
          setWaiting(el("idea-save"), phase);
          if (busy) el("approve-confirm").hidden = true;
        }
        async function loadPlan() {
          try {
            drawPlan(await api("plan"));
          } catch (e) {
            if (!e.gone) error(e.message);
          }
        }
        function drawPlan(view) {
          var chosen = selectedPlanner();
          planView = view;
          el("idea-goal-label").textContent = UAKWorkspace.t(
            view.mode === "marathon" ? "Spec goal" : "Judging rubric",
          );
          el("idea-status").textContent = view.idea
            ? UAKWorkspace.t("IDEA.md is saved. To replace it, fill in the form and save again.")
            : "";
          el("idea-saved").hidden = !view.idea;
          el("idea-saved-text").textContent = view.idea;
          el("planner-options").replaceChildren();
          view.planners.forEach(function (offer) {
            var label = document.createElement("label"),
              input = document.createElement("input"),
              text = document.createElement("span"),
              name = document.createElement("strong"),
              why = document.createElement("small");
            label.className = "choice";
            input.type = "radio";
            input.name = "planner";
            input.value = offer.harness;
            input.disabled = !offer.available;
            input.checked = offer.available && (chosen ? chosen === offer.harness : !document.querySelector("input[name=planner]:checked"));
            input.onchange = function () {
              setPlanBusy(operationBusy());
            };
            name.textContent = plannerNames[offer.harness] || offer.harness;
            why.textContent = UAKWorkspace.t(offer.available ? "Ready to draft the plan." : offer.reason);
            text.append(name, why);
            label.append(input, text);
            el("planner-options").append(label);
          });
          // A run that wrote no plan is a failed plan (UI-010): only what it changed is shown, the notice above says why
          // and "Create the plan" is the retry; there is no lint verdict, plan or approve button.
          el("plan-review").hidden = !view.planned && !(view.failed && view.violations.length);
          // UI-024 (D-7.1): after a rule break no green "passes" box and no "Ask for changes": one instruction, undo.
          el("plan-lint").hidden = !!view.failed || !!view.violations.length;
          el("plan-cards").hidden = !!view.failed;
          el("plan-files").parentNode.hidden = !!view.failed;
          el("plan-ask").hidden = !!view.failed || !!view.violations.length;
          el("plan-violations").hidden = !view.violations.length;
          var undo = view.undo || {};
          el("plan-undo-text").textContent = UAKWorkspace.t(undo.text || "");
          el("plan-undo-command").textContent = undo.command || "";
          el("plan-undo-run").hidden = !undo.command;
          el("plan-undo-status").textContent = "";
          el("plan-violation-list").replaceChildren();
          view.violations.forEach(function (line) {
            var li = document.createElement("li");
            li.textContent = line;
            el("plan-violation-list").append(li);
          });
          el("plan-lint").classList.toggle("error", !view.lint.ok);
          el("plan-lint-summary").textContent = UAKWorkspace.t(
            view.lint.ok
              ? "The plan passes the kit's checks (uak lint)."
              : "The kit's checks (uak lint) found problems. Ask for changes:",
          );
          el("plan-lint-lines").replaceChildren();
          view.lint.lines.forEach(function (line) {
            var li = document.createElement("li");
            li.textContent = line;
            el("plan-lint-lines").append(li);
          });
          el("plan-cards").replaceChildren();
          view.cards.forEach(function (card) {
            var li = document.createElement("li"),
              title = document.createElement("strong"),
              meta = document.createElement("span"),
              tests = document.createElement("span");
            title.textContent = card.id + " · " + plainText(card.title);
            title.dataset.noI18n = "";
            meta.className = "pills";
            [card.priority || "?", UAKWorkspace.format("wave {w}", { w: card.wave || "?" }),
              card.depends.length ? UAKWorkspace.format("after {d}", { d: card.depends.join(", ") }) : UAKWorkspace.t("starts first")].forEach(function (text) { meta.append(pill(text)); });
            tests.textContent = card.tests.length
              ? UAKWorkspace.t("Checks it must pass:") + " " + card.tests.join(", ").replace(/_/g, " ")
              : UAKWorkspace.t("Tests first:") + " " + (card.test_first || "-");
            tests.dataset.noI18n = "";
            li.append(title, meta, tests);
            el("plan-cards").append(li);
          });
          el("plan-files").textContent =
            "# .uak/TASKS.md\n\n" + view.tasks + "\n\n# .uak/OWNERS.md\n\n" + view.owners;
          el("approve-project").textContent = view.project;
          el("approve-publish").disabled = el("approve-name").value !== view.project;
          setPlanBusy(operationBusy());
          drawDone(state);
          drawPlanWin(state);
          intakeSync();
        }
        // While the coding tool plans (4 to 8 minutes in the test rounds) the page shows how long and its last output line.
        var planClock = null;
        function drawPlanProgress(data) {
          var progress = data.phase === "planning" ? data.plan_progress || {} : {};
          if (progress.elapsed === undefined) {
            planClock = null;
            el("plan-progress").hidden = true;
            return;
          }
          planClock = { at: Date.now() - progress.elapsed * 1000, last: progress.last || "" };
          tickPlanProgress();
        }
        // UAK-164: start from a document. The coding tool's values go into the real fields, marked as proposed, and wait
        // there: the server holds nothing but the proposal, and nothing is written until the person presses Save the idea.
        var INTAKE_MAX = 20000,
          INTAKE_FIELDS = [
            { key: "idea", input: "idea-text" },
            { key: "audience", input: "idea-audience" },
            { key: "rubric", input: "idea-goal" },
            { key: "event_length", input: "idea-length" },
            { key: "team_size", input: "idea-team" },
          ],
          intake = { phase: "open", poll: null, props: {}, before: {}, tool: "", name: "", started: 0, wait: false };
        function intakeNode(key) {
          return document.querySelector('#idea-form [data-f="' + key + '"]');
        }
        function intakeSay(text) {
          el("in-live").textContent = "";
          setTimeout(function () { el("in-live").textContent = text; }, 30);
        }
        function intakeToolName() {
          var chosen = selectedPlanner();
          if (!chosen && planView) {
            var first = planView.planners.filter(function (o) { return o.available; })[0];
            chosen = first ? first.harness : "";
          }
          return chosen;
        }
        function intakeShow(phase) {
          intake.phase = phase;
          el("in-open").hidden = phase !== "open";
          el("in-reading").hidden = phase !== "reading";
          el("in-done").hidden = phase !== "proposed" && phase !== "applied";
          el("in-fallback").hidden = phase !== "fallback";
          el("in-confirm").hidden = phase !== "proposed";
          el("in-applied").hidden = phase !== "applied";
          var inert = phase === "reading";
          el("idea-form").classList.toggle("inert", inert);
          if ("inert" in el("idea-form")) el("idea-form").inert = inert;
          if (phase !== "reading" && intake.poll) { clearInterval(intake.poll); intake.poll = null; }
        }
        function intakeSync() {
          if (!planView || intake.phase === "reading" || intake.phase === "proposed" || intake.phase === "applied") return;
          var chosen = intakeToolName();
          intake.tool = chosen;
          if (!chosen) {
            intakeShow("fallback");
            return;
          }
          if (intake.phase === "fallback") intakeShow("open");
          var offered = planView.planners.filter(function (o) { return o.harness === chosen; })[0];
          // the sentence comes from the server (planning.INTAKE_NOTICE): an unknown tool gets the cautious one
          var notice = (offered && offered.intake_notice) || "The text goes to {tool}, run read-only: it cannot write, but it can read files on this computer, so a document could make it copy something it read into a proposed field. Look at each proposed value before you use it. The kit does not upload the file: it is read on this machine.";
          el("in-tool").textContent = UAKWorkspace.format(UAKWorkspace.t(notice), { tool: plannerNames[chosen] || chosen });
          el("in-read").disabled = !intakeText();
          if (!intake.checked) {
            intake.checked = true;
            api("intake").then(intakeApply, function () {});
          }
        }
        function intakeText() {
          return el("in-paste").value.trim() || intake.fileText || "";
        }
        function intakeMark(key, kind, item) {
          var w = intakeNode(key), tag = w.querySelector("[data-tag]"), note = w.querySelector("[data-note]");
          w.classList.remove("is-prop", "is-edit", "is-none");
          tag.replaceChildren();
          note.replaceChildren();
          var labels = { prop: ["p-rev", "Proposed"], none: ["", "Not in the document"], clear: ["", "Cleared by you"], edit: ["p-int", "Edited by you"] };
          if (!kind) return;
          var span = document.createElement("span");
          span.className = "pill " + labels[kind][0];
          span.textContent = UAKWorkspace.t(labels[kind][1]);
          tag.append(span);
          if (kind === "none") {
            w.classList.add("is-none");
            var none = document.createElement("p");
            none.className = "none-line";
            none.textContent = UAKWorkspace.t("The document does not say. Left empty, not guessed.");
            note.append(none);
            return;
          }
          w.classList.add(kind === "prop" ? "is-prop" : "is-edit");
          var line = document.createElement("p"), k = document.createElement("span"), q = document.createElement("q");
          line.className = "src";
          k.className = "src-k";
          k.textContent = UAKWorkspace.t("From the document");
          q.textContent = item.source;
          q.dataset.noI18n = "";
          line.append(k, q);
          note.append(line);
          if (kind === "prop") {
            var row = document.createElement("p"), clear = document.createElement("button");
            row.className = "src";
            clear.type = "button";
            clear.className = "link-button";
            clear.textContent = UAKWorkspace.t("Clear this field");
            clear.onclick = function () {
              var input = el(INTAKE_FIELDS.filter(function (f) { return f.key === key; })[0].input);
              input.value = "";
              intakeMark(key, "clear", item);
              input.focus();
            };
            row.append(clear);
            note.append(row);
          }
        }
        function intakeApply(view) {
          if (!view || view.phase === "idle") return;
          if (view.phase === "reading") {
            intake.started = Date.now() - view.elapsed * 1000;
            intakeBegin(view.tool);
            return;
          }
          if (view.phase === "failed") {
            el("in-error").textContent = UAKWorkspace.t(view.error);
            el("in-error").hidden = false;
            intakeShow("open");
            intakeSay(view.error);
            return;
          }
          if (view.phase === "cancelled") {
            el("in-error").hidden = true;
            intakeShow("open");
            return;
          }
          if (view.phase !== "proposed" || intake.phase === "proposed") return;
          el("in-error").hidden = true;
          var count = 0;
          intake.props = {};
          intake.before = {};
          INTAKE_FIELDS.forEach(function (f) {
            var item = view.fields[f.key], input = el(f.input);
            intake.before[f.input] = input.value;
            if (item) {
              count++;
              input.value = String(item.value);
              intake.props[f.key] = { item: item, value: String(item.value) };
              intakeMark(f.key, "prop", item);
            } else {
              intakeMark(f.key, "none");
            }
          });
          var total = INTAKE_FIELDS.length;
          el("in-count").textContent = UAKWorkspace.format("{n} of {total} fields proposed, {m} not in the document", { n: count, total: total, m: total - count });
          el("in-cost").textContent = view.tokens ? UAKWorkspace.format("Reading used {n} tokens.", { n: view.tokens }) : "";
          el("in-done-what").textContent = UAKWorkspace.format("{name} read with {tool}.", { name: intake.name || UAKWorkspace.t("The pasted text"), tool: plannerNames[view.tool] || view.tool });
          intakeShow("proposed");
          intakeSay(UAKWorkspace.format("{n} of {total} fields proposed, {m} not in the document", { n: count, total: total, m: total - count }) + ". " + UAKWorkspace.t("Nothing is saved yet."));
        }
        function intakeBegin(tool) {
          el("in-reading-what").textContent = UAKWorkspace.format("Reading with {tool}", { tool: plannerNames[tool] || tool });
          intakeShow("reading");
          intakeTick();
          intake.poll = setInterval(async function () {
            intakeTick();
            try {
              var view = await api("intake");
              if (view.phase !== "reading") intakeApply(view);
            } catch (e) {
              if (e.gone) { clearInterval(intake.poll); intake.poll = null; }
            }
          }, 1000);
        }
        function intakeTick() {
          var secs = Math.max(0, Math.floor((Date.now() - intake.started) / 1000)),
            fmt = function (n) { return Math.floor(n / 60) + ":" + (n % 60 < 10 ? "0" : "") + (n % 60); };
          el("in-elapsed").textContent = UAKWorkspace.format("{used} of {limit}", { used: fmt(secs), limit: "1:00" });
          el("in-bar").style.width = Math.min(100, (secs / 60) * 100 + 3) + "%";
          el("in-barbox").setAttribute("aria-valuenow", String(Math.min(60, secs)));
        }
        function intakeFile(file) {
          var note = el("in-picked");
          intake.fileText = "";
          intake.name = "";
          if (!file) { note.textContent = ""; el("in-read").disabled = !intakeText(); return; }
          if (!/\.(md|txt)$/i.test(file.name)) {
            note.textContent = UAKWorkspace.format("{name} is not a .md or .txt file, so it is refused. For any other kind of file, paste its text.", { name: file.name });
            el("in-file").value = "";
            return;
          }
          if (file.size > INTAKE_MAX * 4) {
            note.textContent = UAKWorkspace.format("{name} is over 20000 characters, so it is refused.", { name: file.name });
            el("in-file").value = "";
            return;
          }
          file.text().then(function (text) {
            if (text.length > INTAKE_MAX) {
              note.textContent = UAKWorkspace.format("{name} is over 20000 characters, so it is refused.", { name: file.name });
              return;
            }
            intake.fileText = text;
            intake.name = file.name;
            note.textContent = UAKWorkspace.format("Chosen: {name}", { name: file.name });
            note.dataset.noI18n = "";
            el("in-read").disabled = false;
          });
        }
        el("in-drop").onclick = function () { el("in-file").click(); };
        ["dragenter", "dragover"].forEach(function (name) {
          el("in-drop").addEventListener(name, function (ev) { ev.preventDefault(); el("in-drop").classList.add("over"); });
        });
        ["dragleave", "drop"].forEach(function (name) {
          el("in-drop").addEventListener(name, function (ev) {
            ev.preventDefault();
            el("in-drop").classList.remove("over");
            if (name === "drop" && ev.dataTransfer.files.length) intakeFile(ev.dataTransfer.files[0]);
          });
        });
        el("in-file").onchange = function () { intakeFile(el("in-file").files[0]); };
        el("in-paste").addEventListener("input", function () {
          if (el("in-paste").value) { intake.fileText = ""; intake.name = ""; el("in-picked").textContent = ""; }
          el("in-read").disabled = !intakeText();
        });
        el("in-read").onclick = async function () {
          var text = el("in-paste").value.trim() ? el("in-paste").value : intake.fileText,
            name = el("in-paste").value.trim() ? "" : intake.name;
          el("in-error").hidden = true;
          try {
            await api("intake", { kind: "idea", text: text, name: name, harness: intake.tool });
          } catch (e) {
            if (!e.gone) {
              el("in-error").textContent = UAKWorkspace.t(e.message);
              el("in-error").hidden = false;
            }
            return;
          }
          intake.started = Date.now();
          intakeBegin(intake.tool);
          el("in-cancel").focus();
          intakeSay(UAKWorkspace.t("Reading started. It can be cancelled."));
        };
        el("in-cancel").onclick = async function () {
          try { await api("intake/cancel", {}); } catch (e) {}
          intakeShow("open");
          intakeSay(UAKWorkspace.t("Reading cancelled. Nothing was changed."));
          el("in-paste").focus();
        };
        function intakeRestore() {
          INTAKE_FIELDS.forEach(function (f) {
            if (f.input in intake.before) el(f.input).value = intake.before[f.input];
            intakeMark(f.key, "");
          });
          intake.props = {};
          intake.before = {};
        }
        el("in-discard").onclick = async function () {
          try { await api("intake/discard", {}); } catch (e) {}
          intakeRestore();
          intakeShow("open");
          intakeSync();
          el("in-paste").focus();
        };
        el("in-another").onclick = async function () {
          if (intake.phase === "proposed") {
            try { await api("intake/discard", {}); } catch (e) {}
            intakeRestore();
          } else {
            try { await api("intake/discard", {}); } catch (e) {}
          }
          intakeShow("open");
          el("in-paste").focus();
        };
        el("in-use").onclick = function () {
          INTAKE_FIELDS.forEach(function (f) {
            var w = intakeNode(f.key);
            if (w.classList.contains("is-prop")) intakeMark(f.key, "");
          });
          intake.props = {};
          api("intake/discard", {}).catch(function () {});
          intakeShow("applied");
          el("idea-text").focus();
        };
        el("idea-form").addEventListener("input", function (e) {
          var w = e.target.closest ? e.target.closest("[data-f]") : null;
          if (!w || intake.phase !== "proposed") return;
          var key = w.getAttribute("data-f"), p = intake.props[key];
          if (!p) return;
          intakeMark(key, e.target.value === "" ? "clear" : e.target.value === p.value ? "prop" : "edit", p.item);
        });
