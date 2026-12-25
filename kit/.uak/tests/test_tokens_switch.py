#!/usr/bin/env python3
"""UAK-492: with the black box off, no hook publishes this machine's token counts either.
Seen on 2026-12-23 (review of UAK-472): an install with `--no-blackbox` still pushed tokens/<machine>.md at the first Stop,
with the project's absolute path, in a commit with the person's Git name and email. `tokens_publish` of the hook now asks
the switch by the rule of `enabled` in bin/bb. Real install.sh, the installed hooks, real Git with a local bare remote,
made-up transcripts, HOME inside the scratch folder; nothing leaves the machine."""
import argparse
import json
import os
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_install_light import install
from test_skills_windows_clone import repo
from test_tokens_coverage import (enc, env, machine_tokens, publish_baseline, publish_landed, released, remove_tree, spend,
                                  tokens, transcript, with_claims)

GRACE = 3  # seconds a publish that must not start is given to show itself; the stamp, written before it, needs no wait
PROJECT = ".uak/PROJECT.md"


class Installed:
    """A repository of its own with a local remote and the kit put there by install.sh; the fields the helpers read."""

    def __init__(self, r, name, *args):
        d = repo(r, name)
        self.remote = r.scratch / (name + "-remote.git")
        r.g(r.scratch, "init", "-q", "--bare", self.remote)
        r.g(d, "config", "user.name", "Made Up Person")
        r.g(d, "config", "user.email", "made-up@example.invalid")
        install(r, d, "--mode", "sprint", "--harness", "claude", *args)
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "--no-verify", "-m", "kit")
        r.g(d, "remote", "add", "origin", self.remote)
        r.g(d, "push", "-q", "--no-verify", "origin", "HEAD:refs/heads/main")
        self.clones = [d]
        settings = json.loads((d / ".claude/settings.json").read_text(encoding="utf-8"))
        self.stop = settings["hooks"]["Stop"][0]["hooks"][0]["command"]
        expect(self.stop.endswith('/.uak/bin/hook" stop'), "the installed Stop hook: " + self.stop)


def common_of(r, d):
    return Path(r.g(d, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())


def set_box(d, line):
    """The checkout's PROJECT.md with `line` (bytes or text) as its only Blackbox line; None: no such line."""
    path = d / PROJECT
    kept = [l for l in path.read_bytes().split(b"\n") if b"Blackbox:" not in l]
    if line is not None:
        kept.insert(0, line if isinstance(line, bytes) else line.encode("utf-8"))
    path.write_bytes(b"\n".join(kept))


def run_hook(r, d, e, *event, payload="{}"):
    """The hook with its payload on stdin, as a harness runs it."""
    (r.scratch / "payload.json").write_text(payload, encoding="utf-8")
    return r.run([r.bash, "-c", 'p=$1; shift; bash .uak/bin/hook "$@" < "$p"', "_", (r.scratch / "payload.json").as_posix(), *event],
                 cwd=d, env=e, allowed=None)


def stop_as_wired(r, f, e):
    """The Stop hook by the command of the installed .claude/settings.json."""
    (r.scratch / "payload.json").write_text('{"session_id":"s1"}', encoding="utf-8")
    d = f.clones[0]
    return r.run([r.bash, "-c", f.stop + ' < "$UAK_T_PAYLOAD"'], cwd=d, allowed=None,
                 env=dict(e, CLAUDE_PROJECT_DIR=d.as_posix(), UAK_T_PAYLOAD=(r.scratch / "payload.json").as_posix()))


def refs(r, f):
    return r.g(f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout


def claims_files(r, f):
    """Every file of the remote's claims branch with its text; {} while the branch does not exist."""
    out = {}
    for branch in ("claims", "claims-box"):
        listed = r.g(f.remote, "ls-tree", "-r", "--name-only", branch, allowed=None)
        names = listed.stdout.splitlines() if listed.returncode == 0 else []
        out.update({n: r.g(f.remote, "show", branch + ":" + n).stdout for n in names})
    return out


def token_commits(r, f):
    log = r.g(f.remote, "log", "--format=%H", "claims-box", "--", "tokens", allowed=None)
    return len(log.stdout.split()) if log.returncode == 0 else 0


def pending(common):
    path = common / "uak-blackbox.pending"
    return path.read_bytes() if path.exists() else b""


def nothing_published(r, f, common, what, before):
    """No stamp (it is written before the publish starts), then no trace of token counts in any file of claims."""
    expect(not (common / "uak-tokens.published").exists(), what + ": the 30 min stamp is not set, so nothing was started")
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline:
        expect(machine_tokens(r, f) is None, what + ": this machine's token counts reached claims")
        time.sleep(0.5)
    for name, text in claims_files(r, f).items():
        if before.get(name) == text:
            continue
        expect(not name.startswith(("tokens/", "blackbox/")), "%s: %s was published" % (what, name))
        expect("Root:" not in text and "cache_read" not in text, "%s: %s holds token counts: %s" % (what, name, text[:300]))


def off_in_the_file_publishes_nothing(r):
    f = Installed(r, "sw-file", "--no-blackbox")
    d = f.clones[0]
    cfg = spend(r, f, "sw-file", 800000, 100000)
    e = env(f, cfg, UAK_AGENT="")
    common = common_of(r, d)
    expect(b"\nBlackbox: off" in (d / PROJECT).read_bytes(), "--no-blackbox writes the switch")
    before = refs(r, f)
    out = stop_as_wired(r, f, e)
    expect(out.returncode == 0 and out.stdout + out.stderr == "", "Stop says nothing: %r" % (out.stdout + out.stderr))
    nothing_published(r, f, common, "Stop, Blackbox: off", {})
    expect(refs(r, f) == before, "no branch of the remote moved: " + refs(r, f))
    expect(pending(common) == b"", "no black box line about it: %r" % pending(common))
    run_hook(r, d, e, "session-start", payload='{"session_id":"s1"}')
    nothing_published(r, f, common, "session-start, Blackbox: off", {})
    # On again: the very next Stop publishes, and it is the first token commit claims ever had (nothing came late).
    set_box(d, "Blackbox: on")
    seen = publish_baseline(r, f, common)
    stop_as_wired(r, f, e)
    expect((common / "uak-tokens.published").exists(), "the box turned on: the next Stop publishes")
    publish_landed(r, f, common, seen)
    expect(token_commits(r, f) == 1, "one publish in all: %d" % token_commits(r, f))
    released(d)
    return "installed Stop and session-start"


def off_by_the_variable_publishes_nothing(r):
    f = with_claims(r, "sw-var")
    cfg = spend(r, f, "sw-var", 800000, 100000)
    w = f.worktrees[0]
    common = common_of(r, w)
    gd = Path(r.g(w, "rev-parse", "--absolute-git-dir").stdout.strip())
    before = claims_files(r, f)
    expect(any(n.startswith("tasks/") for n in before), "the fixture has a claims branch")
    set_box(w, "Blackbox: on")  # the variable wins over the file
    for value in ("off", "0", "no", "false"):
        out = run_hook(r, w, env(f, cfg, UAK_BLACKBOX=value), "stop")
        expect(out.returncode == 0 and out.stderr == "", "Stop prints no error: %r" % out.stderr)
        expect(not (common / "uak-tokens.published").exists(), "UAK_BLACKBOX=%s: Stop starts nothing" % value)
    e = env(f, cfg, UAK_BLACKBOX="off")
    nothing_published(r, f, common, "Stop, UAK_BLACKBOX=off", before)
    run_hook(r, w, e, "session-start", payload='{"session_id":"s1"}')
    nothing_published(r, f, common, "session-start, UAK_BLACKBOX=off", before)
    (gd / "uak-harness").write_text("codex\n", encoding="utf-8")
    run_hook(r, w, e, "tick")
    nothing_published(r, f, common, "Codex tick, UAK_BLACKBOX=off", before)
    expect(pending(common) == b"", "no black box line about it: %r" % pending(common))
    released(w)
    return "stop, session-start, codex tick"


def a_person_can_still_publish(r):
    f = with_claims(r, "sw-person")
    cfg = spend(r, f, "sw-person", 800000, 100000)
    d = f.clones[0]
    reading = tokens(r, f, cfg).stdout
    set_box(d, "Blackbox: off")
    off = tokens(r, f, cfg, UAK_BLACKBOX="off")
    expect(off.returncode == 0 and off.stdout == reading and "800" in reading, "reading does not change: " + off.stdout + off.stderr)
    out = tokens(r, f, cfg, "--publish", UAK_BLACKBOX="off")
    expect(out.returncode == 0 and "published to claims" in out.stdout, "typed by a person it publishes: " + out.stdout + out.stderr)
    expect(machine_tokens(r, f) is not None, "and it reached claims")
    return "box off in the file and by the variable"


def untimed(text):
    """The published file but for the time in its first line."""
    head, rest = text.split("\n", 1)
    expect(" · updated " in head, "the first line holds the time: " + head)
    return head.split(" · updated ")[0] + head[head.index(" · last "):] + "\n" + rest


def on_publishes_as_before(r):
    f = with_claims(r, "sw-on")
    cfg = spend(r, f, "sw-on", 800000, 100000)
    w = f.worktrees[0]
    common = common_of(r, w)
    stamp = common / "uak-tokens.published"
    e = env(f, cfg)
    tip = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    seen = publish_baseline(r, f, common)
    run_hook(r, w, e, "stop")
    publish_landed(r, f, common, seen)
    released(w)
    by_hook = machine_tokens(r, f)
    expect("Root: " in by_hook, "the file keeps its Root: line, which --team reads")
    # The same file, byte for byte but its time, as the command writes it when a person runs it on the same claims.
    r.g(f.remote, "update-ref", "refs/heads/claims", tip)
    expect(tokens(r, f, cfg, "--publish").returncode == 0, "a person's publish")
    expect(untimed(machine_tokens(r, f)) == untimed(by_hook), "the published file is the command's: %s" % by_hook)
    # Inside the 30 min no hook tries again; after them it does.
    transcript(cfg, enc(Path(f.clones[0]).resolve()), "m2", 5000)
    recent = "%d\n" % (int(time.time()) - 25 * 60)
    stamp.write_text(recent, encoding="utf-8")
    run_hook(r, w, e, "stop")
    expect(stamp.read_text(encoding="utf-8") == recent, "25 min after a publish Stop starts none")
    seen = publish_baseline(r, f, common)
    stamp.write_text("%d\n" % (int(time.time()) - 31 * 60), encoding="utf-8")
    run_hook(r, w, e, "stop")
    expect(int(stamp.read_text(encoding="utf-8")) > time.time() - 300, "31 min after a publish Stop starts one")
    publish_landed(r, f, common, seen)
    released(w)
    return "same file, 30 min wait"


# One Blackbox line and the variable; what bin/bb does with them is asked of bin/bb itself, never written here.
RULE = [("Blackbox: off", ""), ("Blackbox: OFF", ""), ("Blackbox: No", ""), ("Blackbox: False", ""), ("Blackbox: 0", ""),
        ("- **Blackbox:** `off`", ""), (b"Blackbox: off  \r", ""), ("Blackbox: on", ""), ("Blackbox:", ""), (None, ""),
        ("Blackbox: offline", ""), ("Blackbox: off", "on"), ("Blackbox: on", "OFF"), ("Blackbox: on", "no")]


def the_rule_is_the_black_boxes_own(r):
    f = with_claims(r, "sw-rule")
    w = f.worktrees[0]
    common = common_of(r, w)
    stamp = common / "uak-tokens.published"
    # Only whether the hook starts it matters here, and the stamp says so: the publish itself is left out.
    (w / ".uak/bin/tokens").write_text("exit 0\n", encoding="utf-8")

    def ask(what, variable=""):
        e = env(f, r.scratch / "sw-rule-none", UAK_BLACKBOX=variable, UAK_AGENT="")
        said = r.run([r.bash, ".uak/bin/bb", "status"], cwd=w, env=e, allowed=None).stdout
        if stamp.exists():
            stamp.unlink()
        out = run_hook(r, w, e, "stop")
        expect(out.returncode == 0 and out.stdout + out.stderr == "", "%s: Stop prints nothing: %r" % (what, out.stdout + out.stderr))
        on = said.startswith("BB: on")
        expect(stamp.exists() == on, "%s: bb says %r, and the hook %s" % (what, said[:12], "publishes" if stamp.exists() else "does not"))
        return on

    answers = []
    for line, variable in RULE:
        set_box(w, line)
        answers.append(ask("%r with UAK_BLACKBOX=%r" % (line, variable), variable))
    expect(answers == [False] * 7 + [True] * 4 + [False, True, False], "bb's own answers: %r" % answers)
    # A value that cannot be read: a PROJECT.md that is closed or absent leaves the box on, for both; without the
    # reader itself (lib/config.sh) bb stops with an error and publishes nothing, and so does the hook.
    if os.name != "nt" and os.geteuid() != 0:  # Windows and root read a closed file
        (w / PROJECT).chmod(0)
        expect(ask("a PROJECT.md that cannot be opened") is True, "bb is on when the file cannot be opened")
        (w / PROJECT).chmod(0o644)
    os.rename(str(w / PROJECT), str(w / (PROJECT + ".away")))
    expect(ask("no PROJECT.md") is True, "bb is on without the file")
    os.rename(str(w / (PROJECT + ".away")), str(w / PROJECT))
    os.rename(str(w / ".uak/bin/lib/config.sh"), str(w / ".uak/bin/lib/config.away"))
    expect(ask("no lib/config.sh") is False, "bb does nothing without its reader")
    released(w)
    return "%d values" % (len(RULE) + 3)


def utf8_locale(r):
    """A UTF-8 locale this machine has: C.UTF-8 on Linux and Git Bash, en_US.UTF-8 on macOS."""
    for name in ("C.UTF-8", "en_US.UTF-8", "C.utf8", "en_US.utf8"):
        probe = r.run([r.bash, "-c", "x=$(printf '\\303\\251'); printf %s ${#x}"], env={"LC_ALL": name}, allowed=None)
        if probe.stdout == "1" and not probe.stderr:
            return name
    raise AssertionError("no UTF-8 locale here, so the case would prove nothing")


# PROJECT.md as octal bytes for printf (never as text: the file of an editor that writes Latin-1), and bb's answer (on?).
# \\363 is an accented o in Latin-1 and the first byte of a four-byte character in UTF-8, which these lines never complete.
LATIN = [("at the end of the line above", r"Notas: revisi\363\nBlackbox: off\n", False),
         ("at the end of the line above, CRLF", r"Notas: revisi\363\r\nBlackbox: off\r\n", False),
         ("a two-byte start above", r"Notas: \303\nBlackbox: off\n", False),
         ("three of four bytes above", r"Notas: \360\237\230\nBlackbox: off\n", False),
         ("on each of three lines above", r"a\363\nb\351\nc\361\nBlackbox: off\n", False),
         ("above, and no newline at the end of the file", r"Notas: revisi\363\nBlackbox: off", False),
         ("earlier in the file", r"# Decisi\363\n\ntexto\nMode: sprint\nBlackbox: off\n", False),
         ("inside an earlier line", r"# Decisi\363n de dise\361o\nBlackbox: off\n", False),
         ("on the line, after the value", r"Mode: sprint\nBlackbox: off \363\nPace: auto\n", True),
         ("on the line, before the value", r"Mode: sprint\nBlackbox: \363off\nPace: auto\n", True),
         ("on the line, before the key", r"Mode: sprint\n\363Blackbox: off\nPace: auto\n", True),
         ("a file that is wholly Latin-1", r"# Aplicaci\363n\n\nDise\361o: \341rbol\nRevisi\363\n- **Blackbox:** `off`\nSesi\363\nPace: auto\n", False),
         ("above a box that is on", r"Notas: revisi\363\nBlackbox: on\n", True)]


def a_latin1_byte_does_not_hide_the_switch(r):
    """Review of UAK-472: in a UTF-8 shell `read` took the newline after an unfinished character, so the line
    `Blackbox: off` was not seen; bin/bb reads under LC_ALL=C and said off, and Stop pushed the token counts."""
    f = with_claims(r, "sw-latin")
    w = f.worktrees[0]
    stamp = common_of(r, w) / "uak-tokens.published"
    (w / ".uak/bin/tokens").write_text("exit 0\n", encoding="utf-8")
    name = utf8_locale(r)
    wrong = []
    for shape, octal, on in LATIN:
        r.run([r.bash, "-c", 'printf "$1" > .uak/PROJECT.md', "_", octal], cwd=w)
        for how in ({"LC_ALL": "", "LC_CTYPE": "", "LANG": name}, {"LC_ALL": name}):
            e = env(f, r.scratch / "sw-latin-none", UAK_AGENT="", **how)
            said = r.run([r.bash, ".uak/bin/bb", "status"], cwd=w, env=e, allowed=None).stdout
            expect(said.startswith("BB: on" if on else "BB: off"), "%s: bb's own answer: %s" % (shape, said[:20]))
            if stamp.exists():
                stamp.unlink()
            out = run_hook(r, w, e, "stop")
            expect(out.stdout + out.stderr == "", "%s: Stop prints nothing: %r" % (shape, out.stdout + out.stderr))
            if stamp.exists() != on:
                wrong.append("%s (%s)" % (shape, "LANG" if how["LC_ALL"] == "" else "LC_ALL"))
    expect(not wrong, "bb and the hook disagree with the byte " + "; ".join(wrong))
    released(w)
    return "%d files, by LANG and by LC_ALL" % len(LATIN)


# tokens_publish as it stands in the hook, alone: what the reader sees, what the publish is started with, what is left.
LOCALE = r"""
set -u
e=$(printf '\303\251')
state() { local x=$e; printf '%s %s %s %s\n' "$1" "${#x}" "${LC_ALL-unset}" "$(env | grep '^LC_ALL=' || echo not-exported)"; }
. "$1/bin/lib/config.sh"
eval "read_it() $(declare -f uak_cfg_var | tail -n +2)"
common_dir() { COMMON=.; }; fresh() { return 1; }; stamp() { :; }; start_detached() { state starts >&3; }
eval "$(awk '/^tokens_publish\(\) \{/,/^\}/' "$1/bin/hook")"
uak_cfg_var() { state reads >&3; read_it "$@"; }
state before; exec 3>&1; tokens_publish; state after
"""


def the_locale_comes_back(r):
    name = utf8_locale(r)
    d = r.scratch / "sw-locale"
    (d / ".uak").mkdir(parents=True)
    script = d / "locale.sh"
    script.write_bytes(LOCALE.encode("utf-8"))
    for box in ("on", "off"):
        (d / PROJECT).write_text("Blackbox: %s\n" % box, encoding="utf-8")
        for unset, how in ((True, {"LANG": name}), (False, {"LC_ALL": name}), (False, {"LC_ALL": "", "LANG": name})):
            cmd = ("unset LC_ALL LC_CTYPE; " if unset else "unset LC_CTYPE; ") + 'exec "$0" "$@"'
            out = r.run([r.bash, "-c", cmd, r.bash, script.as_posix(), (r.package / ".uak").as_posix()], cwd=d,
                        env=dict(how, UAK_BLACKBOX=""), allowed=None)
            got = dict(l.split(" ", 1) for l in out.stdout.splitlines())
            what = "box %s, %r: %s%s" % (box, how, out.stdout, out.stderr)
            expect(got.get("before", "").startswith("1 "), "the shell reads UTF-8 before: " + what)
            expect(got.get("reads", "").startswith("2 C"), "the value is read byte by byte: " + what)
            expect(got.get("after") == got["before"], "the rest of the hook has its locale back: " + what)
            expect(got.get("starts") == (got["before"] if box == "on" else None), "the publish starts with it too: " + what)
    return "read in C, the caller's locale before, after and for the publish"


TESTS = [off_in_the_file_publishes_nothing, off_by_the_variable_publishes_nothing, a_person_can_still_publish,
         on_publishes_as_before, the_rule_is_the_black_boxes_own, a_latin1_byte_does_not_hide_the_switch, the_locale_comes_back]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-tokens-switch-")
    results = []
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, "%s: %s" % (type(exc).__name__, str(exc)[:2500])))
    finally:
        remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("TOKENS_SWITCH_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
