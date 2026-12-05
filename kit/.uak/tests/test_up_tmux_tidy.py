#!/usr/bin/env python3
"""UAK-312: `uak up` closes the tmux windows of finished tasks that it opened, and says how many are alive.

What was seen (2026-12-04, a teammate's machine): `up --tmux` opened one window per task in the session `uak-<repo>`, nothing ever
closed one, and 27 agent sessions stayed alive for weeks (about 3 GB). Now every window `up` opens carries the tmux user option
`@uak-task ID`, `up --tidy` (and every `up N --tmux`) closes the marked windows of INTEGRATED or CANCELLED tasks after one read of the
board, and everything else is left alone: windows without the mark are counted and named, never closed; no session is ever killed.

tmux is not installed on every machine this runs on, so nearly every case runs against a stand-in `tmux` on PATH (put there from
INSIDE bash: Git Bash puts /usr/bin first) that records every call with its exact arguments and plays back windows listed in a state
directory. The board is a stub `uak` next to a copy of `bin/up`, and one case runs the real `uak` against a real fixture. One case
runs a real tmux (on a private socket) where it is installed and prints a counted SKIP where it is not."""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, resolve_binary  # noqa: E402

FINISHED = ("INTEGRATED", "CANCELLED")
KEPT = ("AVAILABLE", "CLAIMED", "BLOCKED", "REVIEW")
ENTER = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash "$@"'

TMUX = r'''#!/usr/bin/env bash
# A stand-in tmux: records every call (arguments separated by 0x1f) and plays back the windows of $TMUXSTUB. A window's
# @uak-task is the file mark, its @uak-project the file project (absent = the option is not set).
shopt -u patsub_replacement 2>/dev/null
S=$TMUXSTUB
a=; for x in "$@"; do a="$a$x"$'\037'; done; printf '%s\n' "$a" >> "$S/calls"
sub=${1:-}
if [ -e "$S/fail/$sub" ]; then cat "$S/fail/$sub" >&2; exit 1; fi
sess() { # TARGET -> the session's name; "=x" is exact, "x" is exact or a prefix, like tmux; a trailing ":" is dropped
  local t=${1%:} d
  case $t in =*) t=${t#=}; [ -d "$S/sessions/$t" ] || return 1; printf '%s' "$t"; return 0;; esac
  [ -d "$S/sessions/$t" ] && { printf '%s' "$t"; return 0; }
  for d in "$S/sessions/$t"*; do [ -d "$d" ] && { printf '%s' "${d##*/}"; return 0; }; done
  return 1
}
winof() { # @N or %P -> N
  case $1 in
    @[0-9]*) [ -d "$S/win/${1#@}" ] && printf '%s' "${1#@}";;
    %[0-9]*) [ -f "$S/panes/${1#%}" ] && cat "$S/panes/${1#%}";;
  esac
}
expand() { # FORMAT WINDOW
  local f=$1 w=$2 rest m n sid pj
  rest=$f
  for m in '#{window_id}' '#{@uak-task}' '#{@uak-project}' '#{window_name}' '#{session_id}'; do rest=${rest//"$m"/}; done
  case $rest in *'#{'*) echo "stand-in tmux: unknown format $f" >&2; return 1;; esac
  m=$(cat "$S/win/$w/mark" 2>/dev/null; printf x); m=${m%x}
  pj=$(cat "$S/win/$w/project" 2>/dev/null; printf x); pj=${pj%x}
  n=$(cat "$S/win/$w/name"; printf x); n=${n%x}
  sid=$(cat "$S/sessions/$(cat "$S/win/$w/session")/id")
  f=${f//'#{window_id}'/@$w}; f=${f//'#{@uak-task}'/$m}; f=${f//'#{@uak-project}'/$pj}; f=${f//'#{session_id}'/$sid}; f=${f//'#{window_name}'/$n}
  printf '%s' "$f"
}
newwin() { # SESSION NAME PATH CMD
  local n=$(( $(cat "$S/next" 2>/dev/null || echo 0) + 1 ))
  echo "$n" > "$S/next"; mkdir -p "$S/win/$n"
  printf '%s' "$1" > "$S/win/$n/session"; printf '%s' "$2" > "$S/win/$n/name"; : > "$S/win/$n/mark"
  printf '%s' "$3" > "$S/win/$n/path"; printf '%s' "$4" > "$S/win/$n/cmd"
  WIN=$n
}
P= F= T= N= C= D=
case $sub in
  -V) cat "$S/version" 2>/dev/null || echo "tmux 3.4";;
  has-session) shift; [ "$1" = -t ] && sess "$2" >/dev/null || exit 1;;
  list-windows)
    shift; while [ $# -gt 0 ]; do case $1 in -t) T=$2; shift 2;; -F) F=$2; shift 2;; *) echo "stand-in tmux: list-windows $1" >&2; exit 1;; esac; done
    s=$(sess "$T") || { echo "can't find session: $T" >&2; exit 1; }
    for d in $(ls "$S/win" 2>/dev/null | sort -n); do
      [ "$(cat "$S/win/$d/session")" = "$s" ] || continue
      expand "$F" "$d" || exit 1; printf '\n'
    done;;
  display-message)
    shift; while [ $# -gt 0 ]; do case $1 in -p) P=1; shift;; -t) T=$2; shift 2;; *) F=$1; shift;; esac; done
    w=$(winof "$T"); [ -n "$w" ] || { echo "can't find window: $T" >&2; exit 1; }
    expand "$F" "$w" || exit 1; printf '\n';;
  kill-window)
    shift; [ "$1" = -t ] || exit 1
    w=$(winof "$2"); [ -n "$w" ] || { echo "can't find window: $2" >&2; exit 1; }
    s=$(cat "$S/win/$w/session"); rm -rf "$S/win/$w"; echo "$w" >> "$S/killed"
    left=0; for d in "$S"/win/*; do [ -d "$d" ] && [ "$(cat "$d/session")" = "$s" ] && left=1; done
    if [ "$left" = 0 ]; then rm -rf "$S/sessions/$s"; echo "$s" >> "$S/ended"; fi;;
  kill-session)
    shift; s=$(sess "${2:-}") || exit 1; echo "$s" >> "$S/killsession"; rm -rf "$S/sessions/$s";;
  new-session)
    shift; while [ $# -gt 0 ]; do case $1 in -d) shift;; -P) P=1; shift;; -F) F=$2; shift 2;; -s) N=$2; shift 2;; -n) W=$2; shift 2;; -c) C=$2; shift 2;; *) break;; esac; done
    [ ! -d "$S/sessions/$N" ] || { echo "duplicate session: $N" >&2; exit 1; }
    mkdir -p "$S/sessions/$N"; echo "\$$(( $(ls "$S/sessions" | wc -l) + 100 ))" > "$S/sessions/$N/id"
    newwin "$N" "$W" "$C" "$*"
    [ -z "$P" ] || { expand "$F" "$WIN"; printf '\n'; };;
  new-window)
    shift; while [ $# -gt 0 ]; do case $1 in -P) P=1; shift;; -F) F=$2; shift 2;; -t) T=$2; shift 2;; -n) W=$2; shift 2;; -c) C=$2; shift 2;; *) break;; esac; done
    s=$(sess "$T") || { echo "can't find session: $T" >&2; exit 1; }
    newwin "$s" "$W" "$C" "$*"
    [ -z "$P" ] || { expand "$F" "$WIN"; printf '\n'; };;
  set-option)
    shift; K=; while [ $# -gt 0 ]; do case $1 in -w) K=w; shift;; -t) T=$2; shift 2;; *) break;; esac; done
    if [ "$K" = w ]; then
      w=$(winof "$T"); [ -n "$w" ] || { echo "can't find window: $T" >&2; exit 1; }
      case $1 in @uak-task) o=mark;; @uak-project) o=project;; *) echo "stand-in tmux: window option $1" >&2; exit 1;; esac
      printf '%s' "$2" > "$S/win/$w/$o"
    else
      for d in "$S"/sessions/*; do [ "$(cat "$d/id")" = "$T" ] && s=${d##*/}; done
      [ -n "${s:-}" ] || { echo "can't find session: $T" >&2; exit 1; }
      [ "$1" = @uak-up ] || { echo "stand-in tmux: session option $1" >&2; exit 1; }
      printf '%s' "$2" > "$S/sessions/$s/up"
    fi;;
  *) echo "stand-in tmux: unknown command $sub" >&2; exit 1;;
esac
'''

UAK = r'''#!/usr/bin/env bash
# A stand-in uak next to a copy of bin/up: the board is a file, `next` hands out the tasks listed in $UAK_STUB/avail.
here=${0%/*}
printf '%s\n' "$*" >> "$UAK_STUB/uak-calls"
case "${1:-}" in
  --json)
    [ "${2:-}" = status ] || exit 2
    [ ! -e "$UAK_STUB/board-down" ] || { echo "GIT_ERROR: the remote is not reachable" >&2; exit 1; }
    cat "$UAK_STUB/board.json";;
  next)
    id=$(head -n 1 "$UAK_STUB/avail" 2>/dev/null)
    [ -z "$id" ] || { printf '%s | AVAILABLE | P0\n' "$id"; sed '1d' "$UAK_STUB/avail" > "$UAK_STUB/avail.new"; mv "$UAK_STUB/avail.new" "$UAK_STUB/avail"; };;
  up) shift; exec bash "$here/up" "$@";;
  *) exit 2;;
esac
'''

WT = r'''#!/usr/bin/env bash
printf '%s\n' "wt $*" >> "$UAK_STUB/uak-calls"
[ "${1:-}" = new ] || exit 2
printf 'WT_READY: %s · branch feat/x · worktree %s/wt/%s\n' "$2" "$UAK_STUB" "$2"
'''


def board_json(states):
    tasks = [{"id": k, "state": v, "owner": None, "lease_until": 0, "expired": False} for k, v in states.items()]
    return json.dumps({"v": 1, "cmd": "status", "id": None, "ok": True, "exit": 0, "result": "OK", "code": "ok", "message": None,
                       "state": None, "next": None, "stdout": ["{\"id\":\"UAK-999\",\"state\":\"INTEGRATED\"} is only text"],
                       "stderr": [], "tasks": tasks}, separators=(",", ":"))


class Scene:
    """A project folder named `repo` (so the session is `uak-repo`), a copy of bin/up with a stub uak and wt, a stand-in tmux."""

    def __init__(self, root, package, name="repo", tmux=True, share=None):
        """share=SCENE: another project on the same machine: its own folder, git and board, the same tmux server (and PATH)."""
        self.root, self.package = Path(root), Path(package)
        self.bash = resolve_binary("bash")
        self.top = self.root / name
        self.stub = self.root / "stub"
        self.bin = share.bin if share else self.root / "bin"
        self.tmuxdir = share.tmuxdir if share else self.root / "tmux-state"
        self._identity = None
        for d in (self.top, self.stub) + (() if share else (self.bin, self.tmuxdir)):
            d.mkdir(parents=True)
        if not share:
            for sub in ("win", "sessions", "fail", "panes"):
                (self.tmuxdir / sub).mkdir()
            (self.tmuxdir / "calls").write_text("", encoding="utf-8")
        subprocess.run([resolve_binary("git"), "init", "-q", str(self.top)], check=True, capture_output=True)
        kit = self.top / ".uak/bin"
        (kit / "lib").mkdir(parents=True)
        shutil.copy2(self.package / ".uak/bin/up", kit / "up")
        for lib in ("config.sh", "ledger.sh"):
            if (self.package / ".uak/bin/lib" / lib).is_file():
                shutil.copy2(self.package / ".uak/bin/lib" / lib, kit / "lib" / lib)
        for name_, text in (("uak", UAK), ("wt", WT)):
            (kit / name_).write_text(text, encoding="utf-8", newline="\n")
        (self.top / ".uak/PROJECT.md").write_text("Mode: sprint\nMax-Worktree-Agents: 4\n", encoding="utf-8")
        if tmux and not share:
            (self.bin / "tmux").write_text(TMUX, encoding="utf-8", newline="\n")
            (self.bin / "tmux").chmod(0o755)
        self.states = {}
        self.board({})

    def board(self, states):
        self.states = dict(states)
        (self.stub / "board.json").write_text(board_json(states), encoding="utf-8")

    def session(self, name, up=False):
        d = self.tmuxdir / "sessions" / name
        d.mkdir(parents=True)
        (d / "id").write_text("$%d" % (len(list((self.tmuxdir / "sessions").iterdir())) + 100), encoding="utf-8")
        if up:
            (d / "up").write_text("1", encoding="utf-8")

    def identity(self):
        """This project's mark as `up` makes it: the SHA-256 of the physical path of the common git folder, as bash prints it
        (macOS /private/var, Git Bash /c/...): the bytes are bash's, never a path built here."""
        if self._identity is None:
            out = subprocess.run([self.bash, "-c", 'LC_ALL=C; cd "$(git rev-parse --git-common-dir)" && pwd -P'], cwd=str(self.top),
                                 env=self.env(), capture_output=True, check=True).stdout
            assert out.endswith(b"\n"), out
            self._identity = hashlib.sha256(out[:-1]).hexdigest()
        return self._identity

    def window(self, session, name, mark=None, project=True):
        """A window of `session`: its name and its @uak-task mark are raw bytes. Returns its tmux id, as `@N`.
        project: True = this project's mark when the window has a task mark; None = no @uak-project; bytes or str = that value."""
        if not (self.tmuxdir / "sessions" / session).is_dir():
            self.session(session)
        n = int((self.tmuxdir / "next").read_text() or 0) + 1 if (self.tmuxdir / "next").exists() else 1
        (self.tmuxdir / "next").write_text(str(n), encoding="utf-8")
        d = self.tmuxdir / "win" / str(n)
        d.mkdir()
        (d / "session").write_text(session, encoding="utf-8")
        (d / "name").write_bytes(name if isinstance(name, bytes) else name.encode("utf-8"))
        (d / "mark").write_bytes(b"" if mark is None else (mark if isinstance(mark, bytes) else mark.encode("utf-8")))
        if project is True:
            project = self.identity() if mark is not None else None
        if project is not None:
            (d / "project").write_bytes(project if isinstance(project, bytes) else project.encode("utf-8"))
        return "@%d" % n

    def project_of(self, wid):
        p = self.tmuxdir / "win" / wid[1:] / "project"
        return p.read_bytes() if p.exists() else None

    def alive(self):
        """{window id: (session, name bytes, mark bytes)} in the stand-in's state now."""
        out = {}
        for d in (self.tmuxdir / "win").iterdir():
            out["@" + d.name] = ((d / "session").read_text(), (d / "name").read_bytes(), (d / "mark").read_bytes())
        return out

    def sessions(self):
        return sorted(p.name for p in (self.tmuxdir / "sessions").iterdir())

    def calls(self):
        text = (self.tmuxdir / "calls").read_bytes().decode("utf-8", "replace")
        return [[a for a in line.split("\x1f")[:-1]] for line in text.split("\n") if line]

    def reset_calls(self):
        (self.tmuxdir / "calls").write_text("", encoding="utf-8")
        (self.stub / "uak-calls").write_text("", encoding="utf-8") if (self.stub / "uak-calls").exists() else None

    def uak_calls(self):
        p = self.stub / "uak-calls"
        return p.read_text(encoding="utf-8").splitlines() if p.exists() else []

    def killed(self):
        p = self.tmuxdir / "killed"
        return ["@" + x for x in p.read_text().split()] if p.exists() else []

    def env(self, extra=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "TMUX"))}
        env.update({"TMUXSTUB": self.tmuxdir.as_posix(), "UAK_STUB": self.stub.as_posix(), "HOME": self.root.as_posix(),
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"})
        env.update(extra or {})
        return env

    def run(self, *args, extra=None, with_tmux=True, script=None, timeout=120, cwd=None):
        """`bash .uak/bin/up ARGS` in the project, with the stand-in on PATH (set from inside bash), or a PATH with no tmux."""
        env = self.env(extra)
        if with_tmux:
            cmd = [self.bash, "-c", ENTER, "_", self.bin.as_posix(), *(["-c", script] if script else [".uak/bin/up", *args])]
        else:
            env["PATH"] = without_tmux(self.root / "no-tmux")
            cmd = [self.bash, *(["-c", script] if script else [".uak/bin/up", *args])]
        return subprocess.run(cmd, cwd=str(cwd or self.top), env=env, capture_output=True, timeout=timeout)

    def paste(self, command):
        """Run a command the kit printed, as a person would paste it, with the stand-in on PATH."""
        return self.run(script=command)


def without_tmux(where):
    """A PATH with no `tmux`: every directory that has one is mirrored by symlinks of everything else in it."""
    if where.exists():
        return os.pathsep.join(where.read_text().split("\n"))
    parts, mirrors = [], []
    for i, d in enumerate(os.environ.get("PATH", "").split(os.pathsep)):
        if d and any(os.path.exists(os.path.join(d, n)) for n in ("tmux", "tmux.exe")):
            m = where.parent / ("mirror-%s-%d" % (where.name, i))
            m.mkdir(parents=True, exist_ok=True)
            for n in os.listdir(d):
                if n not in ("tmux", "tmux.exe"):
                    try:
                        os.symlink(os.path.join(d, n), str(m / n))
                    except OSError:
                        pass
            d = str(m)
        parts.append(d)
    where.write_text("\n".join(parts), encoding="utf-8")
    return os.pathsep.join(parts)


def out_of(done):
    """(stdout text, stderr text, exit code); the bytes are checked to be printable first."""
    for stream in (done.stdout, done.stderr):
        # the arrow and the middle dot are the kit's own words in the lines `up` always printed; nothing else may be non-ASCII
        # and the lines that print a worktree path (CI's temp folder has accents on purpose) are up's old lines, not ours
        keep = [l for l in stream.split(b"\n") if not re.match(rb"^(UP: \S+ +\xe2\x86\x92 |  cd \"|UP: \d+ agent\(s\) )", l)]
        plain = b"\n".join(keep)
        bad = [b for b in plain if (b < 0x20 and b != 0x0A) or b > 0x7E]
        assert not bad, "raw bytes reached the terminal: %r in %r" % (bad[:5], stream[:300])
    return done.stdout.decode("utf-8"), done.stderr.decode("utf-8"), done.returncode


def subs(scene, name):
    return [c for c in scene.calls() if c[0] == name]


def no_session_killed(scene):
    assert not subs(scene, "kill-session"), "kill-session was called: %r" % subs(scene, "kill-session")
    assert not (scene.tmuxdir / "killsession").exists() and not (scene.tmuxdir / "ended").exists(), "a session ended"


SUMMARY = re.compile(r"^UP: (\d+) windows? alive: (\d+) working, (\d+) in review, (\d+) released(.*)$", re.M)


# ---------------------------------------------------------------------------------------------------------------------------
def tidy_closes_only_finished_marked_windows(root, package):
    """Every board state x marked and unmarked, one window each; a session that is not up's and a repo whose name starts like ours."""
    s = Scene(root, package)
    states = {"T-001": "AVAILABLE", "T-002": "CLAIMED", "T-003": "BLOCKED", "T-004": "REVIEW", "T-005": "INTEGRATED",
              "T-006": "CANCELLED", "T-007": "STALLED", "T-008": "INTEGRATED", "T-009": "CANCELLED"}
    s.board(states)
    marked, unmarked = {}, {}
    for task in states:
        marked[task] = s.window("uak-repo", task, mark=task)
    for task in ("T-001", "T-002", "T-003", "T-004", "T-005", "T-006", "T-007"):
        unmarked[task] = s.window("uak-repo", task)          # opened by a person or an older kit: same names, no mark
    s.window("uak-repo", "T-0xx", mark="T-404")              # marked, and the board has never heard of that task
    other = s.window("uak-repo2", "T-005", mark="T-005")     # another repo's session, marked and finished
    third = s.window("elsewhere", "T-006", mark="T-006")
    before = s.alive()
    done = s.run("--tidy")
    text, err, code = out_of(done)
    assert code == 0, (code, text, err)
    want = [marked["T-005"], marked["T-006"], marked["T-008"], marked["T-009"]]
    assert s.killed() == want, "killed %r, only %r may go" % (s.killed(), want)
    for task, st in (("T-005", "INTEGRATED"), ("T-006", "CANCELLED"), ("T-008", "INTEGRATED"), ("T-009", "CANCELLED")):
        assert "UP: closed %s (%s)\n" % (task, st) in text, text
    assert text.count("UP: closed ") == 4, text
    left = s.alive()
    assert set(before) - set(left) == set(want), "the windows gone: %r" % (set(before) - set(left))
    assert other in left and third in left, "a window of another session was touched"
    # the exact record: one read of the board, kill-window by id only, nothing else that changes tmux
    names = [c[0] for c in s.calls()]
    assert set(names) <= {"-V", "has-session", "list-windows", "display-message", "kill-window"}, names
    assert [c for c in s.calls() if c[0] == "kill-window"] == [["kill-window", "-t", w] for w in want], s.calls()
    assert s.calls()[0] == ["-V"] and s.calls()[1] == ["has-session", "-t", "=uak-repo"], s.calls()[:3]
    assert s.calls()[2] == ["list-windows", "-t", "=uak-repo", "-F", "#{window_id}"], s.calls()[2]
    assert sum(1 for l in s.uak_calls() if l == "--json status") == 1 and len(s.uak_calls()) == 1, s.uak_calls()
    no_session_killed(s)
    m = SUMMARY.search(text)
    # alive and marked: T-001 released, T-002 and T-003 working, T-004 review, T-007 and T-404 unclear
    assert m and m.groups() == ("6", "2", "1", "1", ", 2 unclear"), text
    return "closed %d of %d" % (len(want), len(before))


def a_window_in_review_is_kept(root, package):
    s = Scene(root, package)
    s.board({"T-001": "CLAIMED", "T-002": "REVIEW", "T-003": "AVAILABLE", "T-004": "BLOCKED"})
    for t in ("T-001", "T-002", "T-003", "T-004"):
        s.window("uak-repo", t, mark=t)
    text, err, code = out_of(s.run("--tidy"))
    assert code == 0 and not s.killed() and "closed" not in text, (code, text, err)
    assert text == "UP: 4 windows alive: 2 working, 1 in review, 1 released\n", repr(text)
    assert not subs(s, "kill-window")
    # one window: the sentence says so in the singular
    s2 = Scene(root / "one", package)
    s2.board({"T-002": "REVIEW"})
    s2.window("uak-repo", "T-002", mark="T-002")
    text, err, code = out_of(s2.run("--tidy"))
    assert text == "UP: 1 window alive: 0 working, 1 in review, 0 released\n", repr(text)
    return "kept"


def an_unmarked_window_is_named_not_closed(root, package):
    s = Scene(root, package)
    s.board({"T-001": "INTEGRATED", "T-002": "CANCELLED", "T-003": "CLAIMED", "T-004": "INTEGRATED"})
    w1 = s.window("uak-repo", "T-001")
    w2 = s.window("uak-repo", "T-002")
    w3 = s.window("uak-repo", "T-003")
    w4 = s.window("uak-repo", "notes")
    w5 = s.window("uak-repo", "T-004", mark="T-004")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 0, (code, text, err)
    assert s.killed() == [w5], s.killed()
    for task, st, w in (("T-001", "INTEGRATED", w1), ("T-002", "CANCELLED", w2)):
        line = "UP: not closed %s (%s): window %s does not carry this project's two marks. Close it yourself: tmux kill-window -t %s\n" % (task, st, w, w)
        assert line in text, (line, text)
    assert "T-003" not in text and "notes" not in text and w3 not in text and w4 not in text, text      # unfinished or unrelated: not named
    assert "UP: 4 other windows in session uak-repo do not carry this project's two marks (@uak-task, @uak-project) and are never closed by up\n" in text, text
    return "named 2"


def the_pasted_kill_command_closes_that_window(root, package):
    s = Scene(root, package)
    s.board({"T-001": "INTEGRATED", "T-002": "CANCELLED", "T-003": "CLAIMED"})
    w1 = s.window("uak-repo", "T-001")
    w2 = s.window("uak-repo", "T-002")
    w3 = s.window("uak-repo", "T-003", mark="T-003")
    text, err, code = out_of(s.run("--tidy"))
    cmds = re.findall(r"Close it yourself: (tmux kill-window -t @\d+)$", text, re.M)
    assert cmds == ["tmux kill-window -t " + w1, "tmux kill-window -t " + w2], (cmds, text)
    assert set(s.alive()) == {w1, w2, w3}
    s.reset_calls()
    text2, err2, code2 = out_of(s.paste(cmds[0]))
    assert code2 == 0, (code2, text2, err2)
    assert s.calls() == [["kill-window", "-t", w1]], s.calls()
    assert set(s.alive()) == {w2, w3}, "the pasted command closed %r" % sorted(s.alive())
    # the other command, then the window of the unfinished task is still there
    out_of(s.paste(cmds[1]))
    assert set(s.alive()) == {w3}
    return "pasted"


def up_says_how_many_are_alive(root, package):
    # nothing alive: --tidy says 0; a plain `up 1` prints what it printed before (no summary, no tidy command)
    s = Scene(root / "a", package)
    s.board({"T-001": "INTEGRATED"})
    text, err, code = out_of(s.run("--tidy"))
    assert (text, code) == ("UP: 0 windows alive: 0 working, 0 in review, 0 released\n", 0), (text, err, code)
    s.session("uak-repo")                      # a session with no windows is not a window alive either
    text, err, code = out_of(s.run("--tidy"))
    assert text == "UP: 0 windows alive: 0 working, 0 in review, 0 released\n", text
    (s.stub / "avail").write_text("T-050\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--prefix", "zed"))
    wt = (s.stub / "wt/T-050").as_posix()
    assert text == "UP: zed-1      → T-050     %s\nUP: 1 agent(s) ready. In one terminal each:\n  cd \"%s\" && claude\n" % (wt, wt), repr(text)
    assert not s.calls() or all(c[0] in ("-V", "has-session", "list-windows") for c in s.calls()), s.calls()
    # a plain `up` with windows alive says how many, and the one command that closes the finished ones; it closes nothing itself
    s = Scene(root / "b", package)
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED", "T-003": "REVIEW", "T-004": "CANCELLED"})
    for t in ("T-001", "T-002", "T-003", "T-004"):
        s.window("uak-repo", t, mark=t)
    (s.stub / "avail").write_text("T-051\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--prefix", "zed"))
    assert code == 0 and not s.killed(), (code, text, err)
    assert "UP: 4 windows alive: 1 working, 1 in review, 0 released, 2 finished\n" in text, text
    # the path is the physical one bash prints (macOS: /private/var for /var; Git Bash: /c/...), so it is read, not rebuilt
    assert re.search(r"^UP: 2 of them are finished; close them with: bash \S.*uak up --tidy$", text, re.M), text
    assert text.index("windows alive") < text.index("UP: zed-1"), "the count comes before the claims: " + text
    s.reset_calls()
    pasted = re.search(r"close them with: (bash .*)$", text, re.M).group(1)
    text2, err2, code2 = out_of(s.paste(pasted))
    assert code2 == 0 and "UP: closed T-001 (INTEGRATED)\n" in text2 and "UP: closed T-004 (CANCELLED)\n" in text2, (text2, err2)
    assert "UP: 2 windows alive: 1 working, 1 in review, 0 released\n" in text2, text2
    assert set(s.alive()) == {"@2", "@3"}, s.alive().keys()
    # one window alive: the singular
    s = Scene(root / "c", package)
    s.board({"T-002": "CLAIMED"})
    s.window("uak-repo", "T-002", mark="T-002")
    text, err, code = out_of(s.run("--tidy"))
    assert text == "UP: 1 window alive: 1 working, 0 in review, 0 released\n", text
    # up N --tmux closes the finished ones before it opens new windows, and marks the windows it opens
    s = Scene(root / "d", package)
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED"})
    w1 = s.window("uak-repo", "T-001", mark="T-001")
    w2 = s.window("uak-repo", "T-002", mark="T-002")
    (s.stub / "avail").write_text("T-060\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--tmux", "--prefix", "zed", "--tool", "sleep 5"))
    assert code == 0, (text, err)
    names = [c[0] for c in s.calls()]
    assert names.index("kill-window") < names.index("new-window"), names
    path = (s.stub / "wt/T-060").as_posix()
    new = [c for c in s.calls() if c[0] == "new-window"]
    assert new == [["new-window", "-P", "-F", "#{window_id}", "-t", "=uak-repo:", "-n", "T-060", "-c", path, "sleep 5"]], new
    fresh = sorted(set(s.alive()) - {w2})
    assert len(fresh) == 1 and s.alive()[fresh[0]][2] == b"T-060", s.alive()
    assert ["set-option", "-w", "-t", fresh[0], "@uak-task", "T-060"] in s.calls(), s.calls()
    assert ["set-option", "-w", "-t", fresh[0], "@uak-project", s.identity()] in s.calls(), s.calls()
    assert s.project_of(fresh[0]) == s.identity().encode() and re.fullmatch(r"[0-9a-f]{64}", s.identity()), s.project_of(fresh[0])
    assert "UP: closed T-001 (INTEGRATED)\n" in text and "UP: 1 agent(s) running in tmux · attach: tmux attach -t uak-repo\n" in text, text
    # a session that up creates is marked, and so is its first window
    s = Scene(root / "e", package)
    s.board({})
    (s.stub / "avail").write_text("T-070\nT-071\n", encoding="utf-8")
    text, err, code = out_of(s.run("2", "--tmux", "--prefix", "zed"))
    assert code == 0 and text.count("UP: zed-") == 2, (text, err)
    assert (s.tmuxdir / "sessions/uak-repo/up").read_text() == "1", "the session up created is not marked"
    assert sorted(v[2] for v in s.alive().values()) == [b"T-070", b"T-071"], s.alive()
    new_session = [c for c in s.calls() if c[0] == "new-session"]
    assert len(new_session) == 1 and new_session[0][:9] == ["new-session", "-d", "-P", "-F", "#{session_id} #{window_id}", "-s", "uak-repo", "-n", "T-070"], new_session
    assert "UP: 0 windows alive" not in text and "UP: closed" not in text, "nothing alive: nothing new printed: " + text
    return "0, 1, many"


def tidy_without_tmux_says_so(root, package):
    s = Scene(root, package, tmux=False)
    s.board({"T-001": "INTEGRATED"})
    text, err, code = out_of(s.run("--tidy", with_tmux=False))
    assert code == 0, (code, text, err)
    assert text == "UP: tmux is not here (not installed, or not on PATH): there is no window to close\n", repr(text)
    assert not s.uak_calls(), "the board is not read when there is nothing to close"
    # up N --tmux with no tmux: what it printed before
    (s.stub / "avail").write_text("T-080\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--tmux", "--prefix", "zed", with_tmux=False))
    assert code == 0 and "agent(s) ready. In one terminal each:" in text and "tmux is not here" not in text, (text, err)
    return "said so"


def no_session_is_ever_killed(root, package):
    # the last window of a session: closing it would end the session, so it stays and the line says why
    s = Scene(root / "a", package)
    s.board({"T-001": "INTEGRATED", "T-002": "CANCELLED"})
    w1 = s.window("uak-repo", "T-001", mark="T-001")
    w2 = s.window("uak-repo", "T-002", mark="T-002")
    text, err, code = out_of(s.run("--tidy"))
    assert s.killed() == [w1], s.killed()
    assert "UP: closed T-001 (INTEGRATED)\n" in text, text
    line = ("UP: kept T-002 (CANCELLED): it is the last window of session uak-repo, and closing it would end the session. "
            "Close it yourself: tmux kill-window -t %s\n" % w2)
    assert line in text, text
    assert "UP: 1 window alive: 0 working, 0 in review, 0 released, 1 finished\n" in text, text
    assert s.sessions() == ["uak-repo"]
    no_session_killed(s)
    # the window this command runs in is not closed under its own feet
    s = Scene(root / "b", package)
    s.board({"T-001": "INTEGRATED", "T-002": "INTEGRATED", "T-003": "CLAIMED"})
    w1 = s.window("uak-repo", "T-001", mark="T-001")
    w2 = s.window("uak-repo", "T-002", mark="T-002")
    s.window("uak-repo", "T-003", mark="T-003")
    (s.tmuxdir / "panes/7").write_text(w1[1:], encoding="utf-8")
    text, err, code = out_of(s.run("--tidy", extra={"TMUX_PANE": "%7"}))
    assert s.killed() == [w2], s.killed()
    assert "UP: kept T-001 (INTEGRATED): it is the window this command runs in\n" in text, text
    # another repo's session: a project `app` has no session, `app2` has one: nothing of app2 is read, named or closed
    s = Scene(root / "c", package, name="app")
    s.board({"T-001": "INTEGRATED"})
    s.window("uak-app2", "T-001", mark="T-001")
    s.window("uak-app2", "T-009", mark="T-009")
    text, err, code = out_of(s.run("--tidy"))
    assert text == "UP: 0 windows alive: 0 working, 0 in review, 0 released\n", text
    assert not s.killed() and all(c[0] in ("-V", "has-session") for c in s.calls()), s.calls()
    assert ["has-session", "-t", "=uak-app"] in s.calls()
    # app has a session and app2 too: only the exact one is listed, and every target is exact or an id
    s.window("uak-app", "T-001", mark="T-001")
    s.window("uak-app", "T-002", mark="T-002")
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED"})
    s.reset_calls()
    text, err, code = out_of(s.run("--tidy"))
    for c in s.calls():
        targets = [c[i + 1] for i, a in enumerate(c[:-1]) if a == "-t"]
        assert all(t == "=uak-app" or re.fullmatch(r"@\d+", t) for t in targets), c
    assert [w for w in s.killed()] == ["@3"] and s.alive().get("@1") and s.alive().get("@2"), (s.killed(), s.alive().keys())
    no_session_killed(s)
    # the project folder has characters tmux turns into `_` in a session name: the kit asks for the name tmux would give
    s = Scene(root / "d", package, name="my.app:x y" if os.name != "nt" else "my.app x y")   # a colon cannot be in a folder name on Windows
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED"})
    s.window("uak-my_app_x_y", "T-001", mark="T-001")
    s.window("uak-my_app_x_y", "T-002", mark="T-002")
    text, err, code = out_of(s.run("--tidy"))
    assert s.killed() == ["@1"] and ["has-session", "-t", "=uak-my_app_x_y"] in s.calls(), (text, s.calls())
    return "no kill-session"


def hostile_text_never_reaches_the_terminal_or_the_target(root, package):
    s = Scene(root, package)
    s.board({"UAK-31": "INTEGRATED", "UAK-312": "CLAIMED", "UAK-3": "CLAIMED", "UAK-001": "INTEGRATED", "UAK-002": "CANCELLED"})
    ids = {}
    ids["31"] = s.window("uak-repo", "UAK-31", mark="UAK-31")                 # the prefix of a live task's id: only itself
    ids["312"] = s.window("uak-repo", "UAK-312", mark="UAK-312")
    ids["3"] = s.window("uak-repo", "UAK-3", mark="UAK-3")
    hostile = [b"UAK-001 extra words", b"UAK-001:2.1", b"UAK-001;touch pwned", b"$(touch pwned)", b"`touch pwned`", b"UAK-001\n@99 UAK-001",
               b"UAK-001\x1b[31mred\x1b[0m", b"\x1b]0;title\x07", b"UAK-001\xc3\xa9", b"\xff\xfe", b"UAK-001\n", b"-t @1", b"UAK-001\r", b"x" * 400]
    wins = [s.window("uak-repo", n) for n in hostile]
    forged = [s.window("uak-repo", "UAK-002", mark=m) for m in (b"UAK-002 x", b"UAK-002\x1b[2J", b"$(touch pwned)", b"UAK-002;x", b"@5 UAK-002")]
    s.window("uak-repo", "UAK-002 ")                                          # name with a trailing space: not the id
    s.window("uak-repo", "UAK-002\n")                                         # name with a trailing newline: not the id
    keep = s.window("uak-repo", "keeper", mark="UAK-3")
    done = s.run("--tidy")
    text, err, code = out_of(done)                                            # raw bytes fail here
    assert code == 0, (code, text, err)
    assert s.killed() == [ids["31"]], "only the window marked UAK-31 goes: %r" % s.killed()
    assert not (s.top / "pwned").exists() and not (s.bin / "pwned").exists(), "text became a command"
    named = re.findall(r"^UP: not closed (\S+) \((\w+)\): window (@\d+) ", text, re.M)
    # a window whose own name is exactly a finished id is named, with its own window id: the five whose mark is not a plain id
    assert sorted(n[2] for n in named) == sorted(forged) and all(n[0] == "UAK-002" for n in named), (named, forged)
    for w in wins + forged:
        assert w in s.alive(), "hostile window %s was closed" % w
    assert ids["312"] in s.alive() and ids["3"] in s.alive() and keep in s.alive()
    for c in subs(s, "kill-window"):
        assert c == ["kill-window", "-t", ids["31"]], c
    assert max(len(l) for l in text.splitlines()) < 200, "a 400 character name was printed whole"
    no_session_killed(s)
    # a name that IS an id (and nothing else) is named, with its own window id
    s.window("uak-repo", "UAK-001")
    text, err, code = out_of(s.run("--tidy"))
    assert re.search(r"^UP: not closed UAK-001 \(INTEGRATED\): window @\d+ does not carry this project's two marks\. Close it yourself: tmux kill-window -t @\d+$", text, re.M), text
    return "bytes clean"


def an_unreadable_board_closes_nothing(root, package):
    s = Scene(root, package)
    s.board({"T-001": "INTEGRATED", "T-002": "CANCELLED"})
    s.window("uak-repo", "T-001", mark="T-001")
    s.window("uak-repo", "T-002", mark="T-002")
    s.window("uak-repo", "T-003", mark="T-003")
    (s.stub / "board-down").write_text("", encoding="utf-8")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 1 and not s.killed() and not subs(s, "kill-window"), (code, text, err, s.calls())
    assert text == "UP: the board could not be read (uak status failed (exit 1)), so no window was closed\n", repr(text)
    # exit 0 but no list of tasks (a short answer): the same
    (s.stub / "board-down").unlink()
    (s.stub / "board.json").write_text('{"v":1,"ok":true,"exit":0,"tasks":', encoding="utf-8")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 1 and not s.killed() and "so no window was closed" in text, (code, text)
    (s.stub / "board.json").write_text('{"v":1,"ok":false,"exit":3,"tasks":[{"id":"T-001","state":"INTEGRATED"}]}', encoding="utf-8")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 1 and not s.killed(), (code, text)
    # up N --tmux with the board down: says so, closes nothing, and still opens the windows it was asked for
    (s.stub / "board-down").write_text("", encoding="utf-8")
    (s.stub / "avail").write_text("T-090\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--tmux", "--prefix", "zed"))
    assert code == 0 and not s.killed() and "so no window was closed\n" in text and "1 agent(s) running in tmux" in text, (text, err)
    # a plain up with windows alive and the board down says how many are alive and that their state is unknown
    (s.stub / "avail").write_text("T-091\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--prefix", "zed"))
    assert "windows opened by up are alive; the board could not be read, so their state is unknown" in text and not s.killed(), text
    return "nothing closed"


def an_old_tmux_closes_nothing(root, package):
    s = Scene(root, package)
    s.board({"T-001": "INTEGRATED"})
    s.window("uak-repo", "T-001", mark="T-001")
    s.window("uak-repo", "T-002", mark="T-002")
    for version in ("tmux 2.9a", "tmux 1.8"):
        (s.tmuxdir / "version").write_text(version + "\n", encoding="utf-8")
        s.reset_calls()
        text, err, code = out_of(s.run("--tidy"))
        assert code == 1 and not s.killed(), (code, text)
        assert text == "UP: %s is older than tmux 3.0, which marks windows with user options: no window was closed\n" % version, repr(text)
        assert not subs(s, "list-windows") and not subs(s, "kill-window"), s.calls()
    # versions that are not numbers (a build from the source tree) are asked, not refused: the windows say whether marks work
    for version in ("tmux next-3.5", "tmux master", "tmux 3.0", "tmux 3.3a"):
        (s.tmuxdir / "version").write_text(version + "\n", encoding="utf-8")
        text, err, code = out_of(s.run("--tidy"))
        assert code == 0, (version, text, err)
        for w in list(s.alive()):
            pass
        (s.tmuxdir / "killed").unlink(missing_ok=True) if sys.version_info >= (3, 8) else None
        s.window("uak-repo", "T-001", mark="T-001")
    # a tmux that cannot list the windows
    (s.tmuxdir / "fail").mkdir(exist_ok=True)
    (s.tmuxdir / "fail/list-windows").write_text("unknown format\n", encoding="utf-8")
    before = set(s.alive())
    text, err, code = out_of(s.run("--tidy"))
    assert code == 1 and text == "UP: tmux could not list the windows of uak-repo, so no window was closed\n", (code, text)
    assert set(s.alive()) == before
    (s.tmuxdir / "fail/list-windows").unlink()
    # a tmux that cannot mark: up opens the window and says its mark was not set, so a later --tidy leaves it alone
    (s.tmuxdir / "fail/set-option").write_text("unknown option\n", encoding="utf-8")
    (s.stub / "avail").write_text("T-095\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--tmux", "--prefix", "zed"))
    assert code == 0 and "UP: could not mark the window of T-095 (tmux refused the option @uak-project): uak up --tidy will leave it alone\n" in text, text
    assert [v[2] for v in s.alive().values() if v[1] == b"T-095"] == [b""]
    (s.tmuxdir / "fail/set-option").unlink()
    return "refused"


def open_with_up(scene, *tasks, cwd=None):
    """`up N --tmux` opens one window per task (the stub hands them out in order); returns the new window ids in that order."""
    before = set(scene.alive())
    (scene.stub / "avail").write_text("".join(t + "\n" for t in tasks), encoding="utf-8")
    text, err, code = out_of(scene.run(str(len(tasks)), "--tmux", "--prefix", "zed", "--tool", "sleep 5", cwd=cwd))
    assert code == 0 and "%d agent(s) running in tmux" % len(tasks) in text, (code, text, err)
    fresh = {w: v[2].decode() for w, v in scene.alive().items() if w not in before}
    assert sorted(fresh.values()) == sorted(tasks), (fresh, tasks)
    return [w for t in tasks for w, m in fresh.items() if m == t], text


def two_projects_sharing_a_session_never_close_each_others_windows(root, package):
    """Two kit projects whose folders give the same session name (`~/a/app` and `~/b/app`; `my.app` and `my_app`), the same task
    IDs, one tmux: T-001 is INTEGRATED in A and live in B. Tidy in A closes A's window only; B's window is never killed."""
    for label, na, nb, session in (("same", "app", "app", "uak-app"), ("dots", "my.app", "my_app", "uak-my_app")):
        a = Scene(root / label / "a", package, name=na)
        b = Scene(root / label / "b", package, name=nb, share=a)
        a.board({"T-001": "CLAIMED"})
        b.board({"T-001": "CLAIMED", "T-002": "CLAIMED"})
        (wa,), _ = open_with_up(a, "T-001")
        (wb1, wb2), _ = open_with_up(b, "T-001", "T-002")
        assert {v[0] for v in a.alive().values()} == {session}, a.alive()
        a.board({"T-001": "INTEGRATED"})
        a.reset_calls()
        text, err, code = out_of(a.run("--tidy"))
        assert code == 0, (code, text, err)
        assert a.killed() == [wa], "%s: killed %r, only A's %s may go" % (label, a.killed(), wa)
        kills = [c for c in a.calls() if c[0] == "kill-window"]
        assert kills == [["kill-window", "-t", wa]], kills
        assert wb1 in a.alive() and wb2 in a.alive()
        assert "UP: closed T-001 (INTEGRATED)\n" in text, text
        assert "UP: 2 windows in session %s carry another project's mark (@uak-project) and are never closed by up here\n" % session in text, text
        assert "Close it yourself" not in text, "a window of another project was offered for closing: " + text
        assert "UP: 0 windows alive: 0 working, 0 in review, 0 released\n" in text, text
        no_session_killed(a)
        # and from B: its own two windows are alive and working; nothing is closed
        text, err, code = out_of(b.run("--tidy"))
        assert a.killed() == [wa] and "UP: 2 windows alive: 2 working, 0 in review, 0 released\n" in text, text
        # each window carried its own project's mark: 64 lowercase hex, A's differs from B's
        assert b.project_of(wb1) == b.project_of(wb2) == b.identity().encode(), (b.project_of(wb1), b.identity())
        assert a.identity() != b.identity() and re.fullmatch(r"[0-9a-f]{64}", a.identity()), (a.identity(), b.identity())
    return "A closed its own, B kept"


def a_window_without_both_marks_is_never_closed(root, package):
    """A finished task mark with no project mark, or a project mark that is not exactly this project's (shorter, longer, upper
    case, a trailing newline, a tmux format that would run a command): never closed, named with the command a person runs."""
    s = Scene(root, package)
    ours = s.identity()
    s.board({"T-001": "INTEGRATED", "T-002": "INTEGRATED", "T-003": "CANCELLED", "T-004": "INTEGRATED", "T-005": "INTEGRATED",
             "T-006": "INTEGRATED", "T-008": "CANCELLED", "T-009": "INTEGRATED", "T-007": "CLAIMED"})
    ok = s.window("uak-repo", "T-001", mark="T-001")
    bad = {"T-002": s.window("uak-repo", "w2", mark="T-002", project=None),       # opened by hand, another tool, or with no digest
           "T-003": s.window("uak-repo", "w3", mark="T-003", project=ours[:40]),  # a prefix of ours (40 hex)
           "T-004": s.window("uak-repo", "w4", mark="T-004", project=ours.upper()),
           "T-005": s.window("uak-repo", "w5", mark="T-005", project="#(touch PWN)"),
           "T-006": s.window("uak-repo", "w6", mark="T-006", project=ours + "\n"),
           "T-008": s.window("uak-repo", "w8", mark="T-008", project=ours + "0"),  # ours is a prefix of it
           "T-009": s.window("uak-repo", "w9", mark="T-009", project="")}
    live = s.window("uak-repo", "T-007", mark="T-007")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 0, (code, text, err)
    assert s.killed() == [ok], "killed %r, only %s carries both marks" % (s.killed(), ok)
    assert [c for c in s.calls() if c[0] == "kill-window"] == [["kill-window", "-t", ok]], s.calls()
    for d in (s.top, s.bin, s.root):
        assert not (d / "PWN").exists(), "a mark became a command"
    for task, w in bad.items():
        st = s.states[task]
        line = "UP: not closed %s (%s): window %s does not carry this project's two marks. Close it yourself: tmux kill-window -t %s\n" % (task, st, w, w)
        assert line in text and w in s.alive(), (line, text)
    assert "UP: 7 other windows in session uak-repo do not carry this project's two marks (@uak-task, @uak-project) and are never closed by up\n" in text, text
    assert "UP: 1 window alive: 1 working, 0 in review, 0 released\n" in text and live in s.alive(), text
    assert "another project" not in text, "a malformed mark is not a project's: " + text
    no_session_killed(s)
    return "1 of 8 closed"


def two_worktrees_of_one_project_share_its_mark(root, package):
    """The main checkout and a task worktree (`git worktree add`) of one clone share the board and the common git folder, so the
    same mark: tidy from either closes the finished window opened from the other."""
    s = Scene(root, package)
    git = resolve_binary("git")
    g = lambda *a: subprocess.run([git, "-C", str(s.top), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                                  env=s.env(), check=True, capture_output=True)
    g("config", "core.autocrlf", "false")
    g("add", "-A")
    g("commit", "-q", "-m", "fixture")
    wt = root / "wts" / "repo"        # the same folder name, so the same session: what differs is only where `up` runs
    g("worktree", "add", "-q", "-b", "feat/x", str(wt))
    assert (wt / ".uak/bin/up").is_file()
    s.board({"T-001": "CLAIMED", "T-002": "CLAIMED", "T-003": "CLAIMED"})
    (wm, w3), _ = open_with_up(s, "T-001", "T-003")
    (ww,), _ = open_with_up(s, "T-002", cwd=wt)
    assert s.project_of(wm) == s.project_of(ww) == s.project_of(w3) == s.identity().encode(), (s.project_of(wm), s.project_of(ww))
    # opened from the worktree, finished, closed from the main checkout
    s.board({"T-001": "CLAIMED", "T-002": "INTEGRATED", "T-003": "CLAIMED"})
    text, err, code = out_of(s.run("--tidy"))
    assert s.killed() == [ww] and "UP: closed T-002 (INTEGRATED)\n" in text, (s.killed(), text, err)
    # opened from the main checkout, finished, closed from the worktree
    s.board({"T-001": "INTEGRATED", "T-002": "INTEGRATED", "T-003": "CLAIMED"})
    text, err, code = out_of(s.run("--tidy", cwd=wt))
    assert s.killed() == [ww, wm] and "UP: closed T-001 (INTEGRATED)\n" in text, (s.killed(), text, err)
    assert "UP: 1 window alive: 1 working, 0 in review, 0 released\n" in text and w3 in s.alive(), text
    return "one mark for both"


FAILING_DIGESTS = {
    "sha256sum": 'printf "%s  -\\n" "' + "a" * 63 + '"',       # one character short
    "shasum": "exit 1",
    "openssl": 'echo "SHA2-256(stdin)= not-hex"',
    "python3": "exit 1",
    "python": 'echo "Python was not found"; exit 9009',
}


def no_digest_tool_marks_no_project_and_closes_none(root, package):
    """No working sha256sum, shasum, openssl, python3 or python: up still opens the windows (task mark only), says once why they
    carry no project mark, and tidy closes none of them: it never falls back to the task ID alone."""
    s = Scene(root, package)
    for name, body in FAILING_DIGESTS.items():
        (s.bin / name).write_text("#!/usr/bin/env bash\n" + body + "\n", encoding="utf-8", newline="\n")
        (s.bin / name).chmod(0o755)
    why = "none of sha256sum, shasum, openssl, python3 or python made a SHA-256 digest"
    s.board({})
    (s.stub / "avail").write_text("T-001\nT-002\n", encoding="utf-8")
    text, err, code = out_of(s.run("2", "--tmux", "--prefix", "zed"))
    assert code == 0 and "2 agent(s) running in tmux" in text, (code, text, err)
    line = "UP: the windows opened now carry no project mark (%s), so uak up --tidy will never close them\n" % why
    assert text.count(line) == 1, text
    assert sorted(v[2] for v in s.alive().values()) == [b"T-001", b"T-002"], s.alive()
    assert all(s.project_of(w) is None for w in s.alive()), "a project mark was set with no digest"
    assert not [c for c in s.calls() if "@uak-project" in c], s.calls()
    s.board({"T-001": "INTEGRATED", "T-002": "CANCELLED"})
    s.reset_calls()
    text, err, code = out_of(s.run("--tidy"))
    assert code == 1 and text == "UP: this project has no mark (%s), so no window was closed\n" % why, (code, text, err)
    assert not s.killed() and not subs(s, "kill-window") and len(s.alive()) == 2, s.calls()
    # up N --tmux again: the tidy before it closes nothing, and the one line says why once more
    (s.stub / "avail").write_text("T-003\n", encoding="utf-8")
    text, err, code = out_of(s.run("1", "--tmux", "--prefix", "zed"))
    assert code == 0 and not s.killed() and text.count(line) == 1 and len(s.alive()) == 3, (text, err)
    return "said why, closed none"


def a_forged_newline_in_a_mark_is_one_window(root, package):
    """A mark holding a newline and a fake window line (`x\\n@N T-001`) is one window's value, never a second record."""
    s = Scene(root, package)
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED"})
    victim = s.window("uak-repo", "shell")                                       # a window nobody marked
    live = s.window("uak-repo", "T-002", mark="T-002")
    s.window("uak-repo", "x", mark=b"x\n" + victim.encode() + b" T-001")
    s.window("uak-repo", "y", mark=b"T-001", project=(s.identity() + "\n" + live + " " + s.identity()).encode())
    s.window("uak-repo", "z", mark=b"T-002\n" + victim.encode() + b" T-001")
    ok = s.window("uak-repo", "T-001", mark="T-001")
    text, err, code = out_of(s.run("--tidy"))
    assert code == 0, (code, text, err)
    assert s.killed() == [ok], "killed %r: a forged line was read as a window" % s.killed()
    assert victim in s.alive() and live in s.alive()
    assert re.findall(r"^UP: closed .*$", text, re.M) == ["UP: closed T-001 (INTEGRATED)"], text
    return "one record per window"


def the_real_board_closes_a_cancelled_task_window(root, package):
    """The real `uak`, a real fixture and the real board JSON: up opens two windows, one task is cancelled, --tidy closes that one."""
    runner = Runner(package, root, resolve_binary("bash"), resolve_binary("git"))
    f = runner.fixture("tidy-real", count=1)
    s = Scene(root / "scene", package)
    shim = s.bin
    env = {"UAK_HUMAN": "human-fixture", "UAK_REMOTE": "origin", "TMUXSTUB": s.tmuxdir.as_posix(), "UAK_UP_TEST": ""}
    base = f.clones[0]

    def uak(*args, allowed=(0,)):
        cmd = [runner.bash, "-c", ENTER, "_", shim.as_posix(), ".uak/bin/uak", *args]
        return runner.run(cmd, cwd=base, env=env, allowed=allowed)

    # the session is named after the clone's folder
    session = "uak-" + base.name
    up = uak("up", "2", "--tmux", "--prefix", "zed", "--tool", "true")
    assert up.stdout.count("UP: zed-") == 2, up.stdout + up.stderr
    marks = sorted(v[2].decode() for v in s.alive().values())
    assert len(marks) == 2 and all(re.fullmatch(r"HACK-00\d", m) for m in marks), marks
    state = {v[2].decode(): w for w, v in s.alive().items()}
    # up has claimed both: working
    tidy = uak("up", "--tidy")
    assert "UP: 2 windows alive: 2 working, 0 in review, 0 released" in tidy.stdout and not s.killed(), tidy.stdout + tidy.stderr
    gone, kept = marks
    owner = "zed-" + ("1" if gone == sorted(marks)[0] else "2")
    for cand in ("zed-1", "zed-2"):
        r = runner.run([runner.bash, ".uak/bin/uak", "release", gone, "--cancel", "test"], cwd=base,
                       env=dict(env, UAK_AGENT=cand), allowed=None)
        if r.returncode == 0:
            break
    else:
        raise AssertionError("could not cancel %s: %s %s" % (gone, r.stdout, r.stderr))
    tidy = uak("up", "--tidy")
    assert "UP: closed %s (CANCELLED)\n" % gone in tidy.stdout, tidy.stdout + tidy.stderr
    assert s.killed() == [state[gone]], s.killed()
    assert "UP: 1 window alive: 1 working, 0 in review, 0 released" in tidy.stdout, tidy.stdout
    return "real board"


def a_real_tmux_closes_the_window(root, package):
    real = None
    for d in os.environ.get("PATH", "").split(os.pathsep):
        for n in ("tmux", "tmux.exe"):
            if d and os.path.isfile(os.path.join(d, n)):
                real = os.path.join(d, n)
                break
        if real:
            break
    if not real:
        return "SKIP"
    s = Scene(root, package, tmux=False)
    s.board({"T-001": "INTEGRATED", "T-002": "CLAIMED", "T-003": "CLAIMED"})
    # a short folder for the socket: macOS limits a socket path to about 100 bytes and its temp folders are long
    sockdir = Path(tempfile.mkdtemp(prefix="uakt", dir="/tmp" if os.path.isdir("/tmp") else None))
    for task in ("T-001", "T-002", "T-003"):
        (s.stub / "wt" / task).mkdir(parents=True)
    env = {"TMUX_TMPDIR": sockdir.as_posix()}
    (s.stub / "avail").write_text("T-001\nT-002\nT-003\n", encoding="utf-8")
    try:
        done = subprocess.run([s.bash, ".uak/bin/up", "3", "--tmux", "--prefix", "zed", "--tool", "sleep 600"], cwd=str(s.top), env=s.env(env),
                              capture_output=True, timeout=120)
        text, err, code = out_of(done)
        assert code == 0 and "3 agent(s) running in tmux" in text, (text, err)
        rows = lambda: [x.split(" ") for x in subprocess.run(
            [real, "list-windows", "-t", "=uak-repo", "-F", "#{window_id} #{@uak-task} #{@uak-project}"], env=s.env(env),
            capture_output=True, text=True).stdout.split("\n") if x]
        # real tmux keeps both user options: the task, and this project's mark (64 hex, the same on every window up opened)
        assert sorted(r[1] for r in rows()) == ["T-001", "T-002", "T-003"], rows()
        assert {r[2] for r in rows()} == {s.identity()} and re.fullmatch(r"[0-9a-f]{64}", s.identity()), rows()
        tidy = lambda extra=None: out_of(subprocess.run([s.bash, ".uak/bin/up", "--tidy"], cwd=str(s.top), env=s.env(dict(env, **(extra or {}))),
                                                        capture_output=True, timeout=120))
        # the window this command runs in (its pane, as tmux gives it to the shell inside) is kept
        w1 = [r[0] for r in rows() if r[1] == "T-001"][0]
        pane = subprocess.run([real, "display-message", "-p", "-t", w1, "#{pane_id}"], env=s.env(env), capture_output=True, text=True).stdout.strip()
        assert re.fullmatch(r"%\d+", pane), pane
        text, err, code = tidy({"TMUX_PANE": pane})
        assert "UP: kept T-001 (INTEGRATED): it is the window this command runs in\n" in text and "closed" not in text, (text, err)
        assert len(rows()) == 3, rows()
        text, err, code = tidy()
        assert "UP: closed T-001 (INTEGRATED)\n" in text and "UP: 2 windows alive: 2 working, 0 in review, 0 released\n" in text, (text, err)
        assert sorted(r[1] for r in rows()) == ["T-002", "T-003"], rows()
        # both left are finished: one is closed, the last is kept, and the session lives on
        s.board({"T-001": "INTEGRATED", "T-002": "INTEGRATED", "T-003": "CANCELLED"})
        text, err, code = tidy()
        assert "UP: closed T-002 (INTEGRATED)\n" in text, (text, err)
        assert "UP: kept T-003 (CANCELLED): it is the last window of session uak-repo, and closing it" in text, text
        assert [r[1] for r in rows()] == ["T-003"], rows()
        assert subprocess.run([real, "has-session", "-t", "=uak-repo"], env=s.env(env), capture_output=True).returncode == 0
    finally:
        subprocess.run([real, "kill-server"], env=s.env(env), capture_output=True)
        shutil.rmtree(str(sockdir), ignore_errors=True)
    return "real tmux"


TESTS = [tidy_closes_only_finished_marked_windows, a_window_in_review_is_kept, an_unmarked_window_is_named_not_closed,
         the_pasted_kill_command_closes_that_window, up_says_how_many_are_alive, tidy_without_tmux_says_so, no_session_is_ever_killed,
         hostile_text_never_reaches_the_terminal_or_the_target, an_unreadable_board_closes_nothing, an_old_tmux_closes_nothing,
         the_real_board_closes_a_cancelled_task_window, a_real_tmux_closes_the_window,
         two_projects_sharing_a_session_never_close_each_others_windows, a_window_without_both_marks_is_never_closed,
         two_worktrees_of_one_project_share_its_mark, no_digest_tool_marks_no_project_and_closes_none,
         a_forged_newline_in_a_mark_is_one_window]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    package = args.package.resolve()
    failed = skipped = ran = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-uptidy-"))
        started = time.monotonic()
        try:
            note = test(tmp, package)
            if note == "SKIP":
                skipped += 1
                print("SKIP %s (no tmux)" % test.__name__, flush=True)
            else:
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1800]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_UP_TMUX_TIDY_RESULT %s failed=%d skipped=%d os=%s" % ("PASS" if not failed else "FAIL", failed, skipped, os.name), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
