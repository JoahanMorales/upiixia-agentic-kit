#!/usr/bin/env python3
"""UAK-391: UI-Widths as shown by claim and done, the six-width limit and the design instructions.
Use the disposable Git projects of test_ui_widths and the real ui_gate in lib/done.sh."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, resolve_binary
from test_ui_widths import done, project, setup
from test_v57 import set_project


def a_long_value_is_cut_and_cleaned(r):
    # The 80th character takes four bytes. ESC, a tab, a bidi control and DEL must be safe even before the cut.
    first = "2\x1b\t\u202e\x7f" + "é" * 74 + "\U0001f30d"
    clean = "2? ??" + "é" * 74 + "\U0001f30d"
    value = first + "z" * 4920
    f, _ = setup(r, "long", "UI-Widths: %s\n" % value)
    refused = done(f)
    assert refused.returncode == 3, "a 5000-character value must be refused"
    for command, output in (("done", refused), ("claim", f.claim_out)):
        text = output.stdout + output.stderr
        assert '"%s… (cut: 4920 characters)"' % clean in text, "%s must show 80 clean characters and the omitted count" % command
        assert not any(x in text for x in ("\x1b", "\u202e", "\x7f", "zzzz")), "%s leaked the raw value" % command
    set_project(f, project("UI-Widths: %s\n" % first))
    exact = done(f)
    assert exact.returncode == 3 and '"%s"' % clean in exact.stdout + exact.stderr, "exactly 80 characters are cleaned without a cut"
    return "claim and done show 80 characters, including a complete UTF-8 character at the boundary"


def seven_widths_are_refused(r):
    widths = ["200", "300", "400", "500", "600", "4000", "700"]
    f, shots = setup(r, "seven", "UI-Widths: %s\n" % ", ".join(widths))
    for width in widths:
        (shots / (width + ".png")).write_bytes(b"\x89PNG fake")
    seven = done(f)
    assert seven.returncode == 3 and "1 to 6 widths" in seven.stdout + seven.stderr, "seven widths must fail even with all seven shots"
    set_project(f, project("UI-Widths: %s\n" % ", ".join(widths[:6])))
    six = done(f)
    assert six.returncode == 0 and "REVIEW" in six.stdout, "six widths with their screenshots and SHIP must pass"
    return "seven refused, six accepted"


def the_widths_read_as_a_list(r):
    f, _ = setup(r, "list", "UI-Widths: 200, 300, 400\n")
    for value, words in ((None, "200, 300 and 400"), ("390, 1280", "390 and 1280"),
                         ("600, 200, 0300, 400, 200, 500, 700", "600, 200, 300, 400, 500 and 700")):
        if value is not None:
            set_project(f, project("UI-Widths: %s\n" % value))
        refused = done(f)
        assert refused.returncode == 3 and "at %s px wide" % words in refused.stdout + refused.stderr, "done must ask for " + words
    return "two, three and six distinct widths in configured order"


def the_docs_name_ui_widths(r):
    phrase = "the widths of UI-Widths in .uak/PROJECT.md (by default 1280 and 390)"
    for path in (".uak/skills/product-ui/SKILL.md", ".uak/modes/marathon.md"):
        text = (r.package / path).read_text(encoding="utf-8").replace("`", "")
        assert phrase in " ".join(text.split()), path + " must give the project setting and its defaults"
    return "product-ui and marathon"


TESTS = [a_long_value_is_cut_and_cleaned, seven_widths_are_refused, the_widths_read_as_a_list, the_docs_name_ui_widths]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-widths-value-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1200]), flush=True)
    print("UI_WIDTHS_VALUE_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
