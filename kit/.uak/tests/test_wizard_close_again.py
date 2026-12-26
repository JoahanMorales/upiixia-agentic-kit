#!/usr/bin/env python3
"""UAK-499: a 409 during a check must not leave Close the wizard disabled forever."""
import argparse
import importlib.util
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

import test_setup_feedback as feedback
import test_setup_guide as guide
import test_setup_planning as planning
import test_setup_team as team
import test_setup_wizard as wizard
from test_setup_first_run import CheckTeam


def a_refused_close_can_be_pressed_again(root, browser, locale):
    with tempfile.TemporaryDirectory(prefix="uak-close-") as folder:
        target, _ = team.ready_project(root, Path(folder))
        runner = CheckTeam()
        with planning.live(target, runner) as srv, browser.new_context(locale=locale) as context:
            runner.srv = srv
            team.ready(srv, target)
            runner.check_gate = threading.Event()
            runner.check_entered.clear()
            page = context.new_page()
            page.set_default_timeout(12000)
            # Finishing a check starts team and dashboard requests. A single request can run several
            # Git commands, with gaps where working() is false but the next command has yet to start.
            pending = set()
            page.on("request", lambda req: pending.add(req) if "/api/" in req.url else None)
            page.on("requestfinished", lambda req: pending.discard(req))
            page.on("requestfailed", lambda req: pending.discard(req))
            try:
                # Hold the real check until the browser has received the refusal, independent of machine speed.
                assert planning.post(srv, "/api/check", {})[0] == 202
                assert runner.check_entered.wait(10), "the background check started"
                page.goto("http://127.0.0.1:%d/?step=dashboard#code=%s" % (srv.server_port, srv.new_code()))
                page.wait_for_selector('#check[aria-busy="true"]', state="attached")
                close = page.locator("#close-wizard")
                with page.expect_response("**/api/close") as refusal:
                    close.click()
                assert refusal.value.status == 409 and not srv.close_asked, "the server refused to close"
                message = page.locator("#close-wizard + #close-wizard-result.error")
                message.wait_for()
                text = message.inner_text()
                assert close.is_disabled(), "wait for the action before another close"
                if locale == "es-MX":
                    assert "acción" in text and "asistente" in text and "still running" not in text, text
                else:
                    assert refusal.value.json()["error"] in text, text
            finally:
                runner.check_gate.set()
            planning.wait_idle(srv)
            page.wait_for_selector("#check:not([aria-busy])", state="attached")
            assert close.is_enabled(), "Close the wizard is still disabled after the check ended"
            deadline = time.monotonic() + 30
            while pending or srv.working():
                assert time.monotonic() < deadline, "the wizard still has requests or background work after 30 s"
                page.evaluate("() => new Promise(requestAnimationFrame)")
            with page.expect_response("**/api/close") as accepted:
                close.click()
            assert accepted.value.status == 200 and srv.close_asked, "second close returned %d" % accepted.value.status
            page.wait_for_selector('.screen[data-on][data-screen="closed"]')


def other_buttons_keep_their_state():
    # Use the real page functions, including the alternate owner of the checking phase.
    close = feedback.page_function(feedback.script(feedback.page()), "closeWizard")
    result = feedback.run_page(close + """
        async function api() { throw Object.assign(Error("Busy"), {status: 409}); }
        var next = el("next-check"), plan = el("plan-create"), exit = el("close-wizard");
        await action(next, async function () { state.phase = "checking"; return false; });
        setBlocked(plan, {text: "Save the idea first.", target: "idea-text"});
        await closeWizard(exit);
        drawPhaseButtons(state, "checking");
        var during = [next.disabled, next.getAttribute("aria-busy"), el("check").getAttribute("aria-busy"), exit.disabled];
        state.phase = "ready";
        setWaiting(next, state.phase);
        drawPhaseButtons(state, "checking");
        return [during, next.disabled, next.getAttribute("aria-busy"), exit.disabled,
                plan.getAttribute("aria-disabled"), plan.dataset.blockedTarget,
                el("plan-create-why").textContent, el("plan-create-why").hidden];
    """)
    assert result[0] == [True, "true", None, True], "the running check keeps its own button: %r" % result
    assert result[1:4] == [False, None, False], "the finished check and close button are available: %r" % result
    assert result[4:] == ["true", "idea-text", "Save the idea first.", False], result

    # A 409 on a different action must not let the close recovery enable that action.
    refused = feedback.run_page("""
        state.phase = "checking";
        var approve = el("approve-publish");
        await action(approve, async function () { throw Object.assign(Error("Busy"), {status: 409}); });
        var during = approve.disabled;
        state.phase = "ready";
        drawPhaseButtons(state, "checking");
        return [during, approve.disabled];
    """)
    assert refused == [True, True], "a refused publish still needs its own approval: %r" % refused


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=["a_refused_close_can_be_pressed_again", "other_buttons_keep_their_state"])
    args = parser.parse_args()
    root = feedback.ROOT = args.package.resolve()
    for name in list(os.environ):
        if name.startswith(("GIT_", "UAK_")):  # keep the disposable repositories independent of the caller
            del os.environ[name]
    spec = importlib.util.spec_from_file_location("close_setup", root / ".uak/bin/lib/setup.py")
    team.MODULE = wizard.MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wizard.MODULE)
    failed = skipped = 0
    if args.case != "other_buttons_keep_their_state":
        case = a_refused_close_can_be_pressed_again.__name__
        available = guide.chromium()
        if not available:
            print("SKIP %s (no browser)" % case)
            skipped += 1
        else:
            playwright, options = available
            with playwright() as driver:
                browser = driver.chromium.launch(args=["--no-sandbox"], **options)
                for locale in ("en-US", "es-MX"):
                    try:
                        a_refused_close_can_be_pressed_again(root, browser, locale)
                        print("PASS %s (browser, %s)" % (case, locale))
                    except Exception as exc:
                        failed += 1
                        print("FAIL %s (%s) %s: %s" % (case, locale, type(exc).__name__, exc))
                browser.close()
    if args.case != "a_refused_close_can_be_pressed_again":
        if not shutil.which("node"):
            skipped += 1
            print("SKIP other_buttons_keep_their_state (no node)")
        else:
            try:
                other_buttons_keep_their_state()
                print("PASS other_buttons_keep_their_state (node)")
            except Exception as exc:
                failed += 1
                print("FAIL other_buttons_keep_their_state %s: %s" % (type(exc).__name__, exc))
    print("WIZARD_CLOSE_AGAIN_RESULT %s failed=%d skipped=%d" % ("FAIL" if failed else "PASS", failed, skipped))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
