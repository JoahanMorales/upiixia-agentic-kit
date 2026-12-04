#!/usr/bin/env python3
"""UAK-257: the screenshots `done` asks for come from UI-Widths in PROJECT.md (default 1280, 390). An iPhone-only app
has no 1280 view and wrote UI-Paths: - to get past the gate. Real git, a local bare remote."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_v57 import set_project

PROJECT = ("Backlog-Approved: yes\nAutonomy: yes\nAuto-Merge: yes\nReview-Mode: claims\nEvents-Per-Session: 100\n"
           "Checkpoint-Percent: 60\nUI-Paths: src/\n")


def project(extra):
    return PROJECT + extra


def setup(r, name, extra):
    f = r.fixture(name, count=1)
    set_project(f, project(extra))
    f.claim_out = f.claim(0, "HACK-001")
    wt = f.worktrees[0]
    (wt / "src").mkdir(exist_ok=True)
    (wt / "src/one.txt").write_text("ui\n", encoding="utf-8")
    r.g(wt, "add", "src/one.txt")
    r.g(wt, "commit", "-q", "-m", "ui")
    r.g(wt, "push", "-q", "origin", f.branches[0])
    sha = r.g(wt, "rev-parse", "--short=7", "HEAD").stdout.strip()
    shots = wt / ".uak-shots/HACK-001"
    shots.mkdir(parents=True)
    (shots / "critic.txt").write_text("VERDICT: SHIP %s\n" % sha, encoding="utf-8")
    return f, shots


def done(f):
    return f.hack(0, "done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "ok", now=1000010, allowed=None)


def ui_widths_390_asks_only_for_390(r):
    f, shots = setup(r, "w390", "UI-Widths: 390\n")
    out = done(f)
    text = out.stdout + out.stderr
    expect(out.returncode == 3 and "Missing in .uak-shots/HACK-001/: 390.png" in text, "asks for 390.png: " + text[-500:])
    expect("1280" not in text, "a 390-only project is never told about 1280: " + text[-500:])
    expect("390 px wide" in text and "UI-Widths" in text, "the refusal names the widths and where they are set: " + text[-500:])
    (shots / "main-390.png").write_bytes(b"\x89PNG fake")
    ok = done(f)
    expect(ok.returncode == 0 and "REVIEW" in ok.stdout, "one *-390.png and the critic pass: rc %d %s" % (ok.returncode, ok.stderr[-300:]))
    f2, shots2 = setup(r, "w1280-only", "UI-Widths: 1280\n")
    (shots2 / "390.png").write_bytes(b"\x89PNG fake")
    bad = done(f2)
    expect(bad.returncode == 3 and "1280.png" in bad.stdout + bad.stderr, "a desktop project asks for 1280.png, not 390")
    (shots2 / "critic.txt").unlink()
    (shots2 / "1280.png").write_bytes(b"\x89PNG fake")
    nc = done(f2)
    expect(nc.returncode == 3 and "critic.txt" in nc.stdout + nc.stderr, "the critic's verdict is still required")
    return "390 only"


def a_bad_ui_widths_is_refused(r):
    f, shots = setup(r, "bad", "")
    for name in ("1280.png", "390.png"):
        (shots / name).write_bytes(b"\x89PNG fake")
    for value in ["", "0", "abc", "199", "4001", "390;touch x", "390,,1280", "*", ",".join(str(200 + n) for n in range(100)), "1280.5"]:
        set_project(f, project("UI-Widths: %s\n" % value))
        out = done(f)
        text = out.stdout + out.stderr
        expect(out.returncode == 3, "value %r must be refused, rc %d" % (value, out.returncode))
        expect("UI-Widths" in text and "whole numbers from 200 to 4000" in text and "default: 1280, 390" in text,
               "the refusal says what a valid value is for %r: %s" % (value, text[-400:]))
    return "refused"


def no_key_asks_for_1280_and_390(r):
    f, shots = setup(r, "nokey", "")
    out = done(f)
    text = out.stdout + out.stderr
    expect(out.returncode == 3 and "Missing in .uak-shots/HACK-001/: 1280.png 390.png critic.txt" not in text
           and "Missing in .uak-shots/HACK-001/: 1280.png 390.png." in text, "asks for both, as before: " + text[-500:])
    expect("Capture the screens it changed at 1280x720 and 390x844 there (skill webapp-testing)" in text, "same words as before: " + text[-500:])
    expect("UI-Widths" not in text, "no key, no mention: " + text[-500:])
    for name in ("1280.png", "390.png"):
        (shots / name).write_bytes(b"\x89PNG fake")
    ok = done(f)
    expect(ok.returncode == 0, "both shots pass: rc %d" % ok.returncode)
    return "default"


def the_brief_and_the_cli_row_name_the_widths(r):
    f, _ = setup(r, "brief", "UI-Widths: 390\n")
    text = f.claim_out.stdout + f.claim_out.stderr
    expect("UI TASK" in text, "the claim shows the UI brief: " + text[-600:])
    expect("capture 390 into .uak-shots/HACK-001/" in text and "1280" not in text, "the brief names the project's widths: " + text[-600:])
    g, _ = setup(r, "brief-bad", "UI-Widths: 5\n")
    bad = g.claim_out.stdout + g.claim_out.stderr
    expect("whole numbers from 200 to 4000" in bad, "a bad value is said at claim too: " + bad[-600:])
    d, _ = setup(r, "brief-default", "")
    dt = d.claim_out.stdout + d.claim_out.stderr
    expect("capture 1280 and 390 into .uak-shots/HACK-001/ and run the design-critic subagent; done checks its SHIP verdict." in dt, "default brief unchanged: " + dt[-600:])
    cli = (r.package / ".uak/docs/CLI.md").read_text(encoding="utf-8")
    rows = [ln for ln in cli.splitlines() if ln.startswith("| `done ID") and "[--to NAME]" in ln]
    expect(rows and all("UI-Widths" in ln for ln in rows), "the done row of CLI.md names the key")
    return "named"


TESTS = [ui_widths_390_asks_only_for_390, a_bad_ui_widths_is_refused, no_key_asks_for_1280_and_390, the_brief_and_the_cli_row_name_the_widths]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-ui-widths-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("UI_WIDTHS_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
