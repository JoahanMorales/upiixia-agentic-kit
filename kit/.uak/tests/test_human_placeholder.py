#!/usr/bin/env python3
"""UAK-463: a human decision must not be attributed to a name copied from a hint."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary


def allow(f, name, agent=""):
    return f.r.run([f.r.bash, ".uak/bin/uak", "allow", "HACK-001", "--reason", "fixture decision"],
                   cwd=f.clones[0], allowed=None,
                   env={"UAK_AGENT": agent, "UAK_HUMAN": name, "UAK_NOW": "1000010"})


def placeholders_are_refused(r):
    f = r.fixture("bad-names", count=1)
    before = r.g(f.remote, "show-ref").stdout
    # With a separate agent the human string does not go through the agent-name check.
    names = ("NAME", "human", "Your_Name", "Tu_Nombre", "TUNOMBRE", "nombre", "UsEr",
             "<Ada>", "A<da", "Ada>", "name")
    for index, name in enumerate(names):
        out = allow(f, name, "agent-1" if index >= 7 else "")
        expect(out.returncode != 0 and "UAK_HUMAN is the person's own name, not the placeholder NAME of the hint"
               in out.stderr, "expected the placeholder refusal for %r: %s" % (name, out.stdout + out.stderr))
        expect(r.g(f.remote, "show-ref").stdout == before, "allow wrote a remote ref for %r" % name)
    # The placeholder hint must also precede the generic identity error when no agent is set.
    for name in ("<Ada>", "A<da", "Ada>"):
        out = allow(f, name)
        expect(out.returncode != 0 and "not the placeholder NAME" in out.stderr,
               "missing placeholder hint without an agent for %r: %s" % (name, out.stderr))
    # land has to reject the human before contacting a forge, not in integrate after a merge.
    out = r.run([r.bash, ".uak/bin/uak", "land", "HACK-001", "--reason", "fixture decision"],
                cwd=f.clones[0], allowed=None,
                env={"UAK_AGENT": "", "UAK_HUMAN": "Name", "UAK_NOW": "1000010"})
    expect(out.returncode != 0 and "not the placeholder NAME" in out.stderr,
           "land did not reject the placeholder at preflight: " + out.stdout + out.stderr)
    expect(r.g(f.remote, "show-ref").stdout == before, "a refused human decision changed the remote")
    return "%d spellings, no claims write, land refused at preflight" % len(names)


def a_real_name_passes(r):
    f = r.fixture("own-name", count=1)
    out = allow(f, "Ana.User")
    expect(out.returncode == 0 and "OK allow" in out.stdout, out.stdout + out.stderr)
    expect("| Ana.User | freeze exception: HACK-001" in f.show("DECISIONS.md"),
           "the real name and decision were not recorded")
    return "the person's full name was recorded"


TESTS = [placeholders_are_refused, a_real_name_passes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-human-placeholder-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and args.case != test.__name__:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("HUMAN_PLACEHOLDER_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
