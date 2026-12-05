#!/usr/bin/env python3
"""UAK-304: the "Not offered ahead" line of `uak next` has a bound.

  not_offered_ahead_names_five_and_counts_the_rest  seven tasks of an invalid Priority wait on one dependency in REVIEW:
                                      the line names the first five and ends "and 2 more"; with exactly five it names all
                                      five and has no "more"

One scene of real Git, real `uak` and `wt` (claims review mode) on a local bare remote. Standard library only.
Run: python3 kit/.uak/tests/test_next_not_offered_cap.py [--package DIR]."""
import argparse
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_region_claims import both, rmtree, uak  # noqa: E402
from test_claim_ahead import board, claim, hand_in, seed_main  # noqa: E402

FRESH = {"UAK_DEDUPE": "off", "UAK_CACHE": "off"}
IDS = ["HACK-%03d" % n for n in range(2, 9)]


def line_of(out):
    lines = [l for l in out.splitlines() if l.startswith("Not offered ahead:")]
    expect(len(lines) == 1, "one line says it is not offered ahead: %s" % out[-2500:])
    return lines[0]


def not_offered_ahead_names_five_and_counts_the_rest(r):
    paths = {"HACK-001": "src/f1.txt"}
    paths.update({t: "src/f%d.txt" % (n + 2) for n, t in enumerate(IDS)})
    f = board(r, "cap", paths, 2, {t: "HACK-001" for t in IDS})
    claim(r, f, 0, "HACK-001", now=1000000)
    _, done = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    expect(done.returncode == 0, "HACK-001 is handed in: %s" % both(done)[-1500:])
    seed_main(r, f, ".uak/TASKS.md", lambda t: t.replace("- **Priority:** P0", "- **Priority:** P3").replace(
        "## HACK-001 — Fixture verificable\n\n- **Type:** vertical\n- **Priority:** P3", "## HACK-001 — Fixture verificable\n\n"
        "- **Type:** vertical\n- **Priority:** P0", 1))
    out = both(uak(r, f, 1, "next", now=1000020, env=FRESH))
    line = line_of(out)
    named = re.findall(r"HACK-\d{3} \(Priority P3\) waits on HACK-001 \(REVIEW\)", line)
    expect(len(named) == 5 and [n[:8] for n in named] == IDS[:5], "it names the first five, in order: %s" % line)
    expect("HACK-007" not in line and "HACK-008" not in line, "the sixth and seventh are not named: %s" % line)
    expect(" and 2 more; only a task of Priority P0, P1 or P2" in line, "it counts the rest and keeps its reason: %s" % line)
    # Five tasks left: all named, the line as it always was.
    seed_main(r, f, ".uak/TASKS.md", lambda t: t[:t.index("## HACK-007")])
    line = line_of(both(uak(r, f, 1, "next", now=1000030, env=FRESH)))
    expect(len(re.findall(r"\(Priority P3\)", line)) == 5 and "more" not in line.split(";")[0] and "HACK-006" in line,
           "five or fewer are all named, no count: %s" % line)
    return "five named + 2 more; five printed as before"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-not-offered-cap-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        try:
            info, ok = not_offered_ahead_names_five_and_counts_the_rest(r), True
        except Exception as exc:  # noqa: BLE001
            info, ok = str(exc)[:3000], False
    finally:
        rmtree(tmp)
    print(("PASS " if ok else "FAIL ") + "not_offered_ahead_names_five_and_counts_the_rest (" + info + ")")
    print("NOT_OFFERED_CAP_RESULT %s passed=%d failed=%d" % ("PASS" if ok else "FAIL", int(ok), int(not ok)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
