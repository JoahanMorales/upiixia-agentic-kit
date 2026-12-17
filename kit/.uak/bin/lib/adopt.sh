#!/usr/bin/env bash
# adopt.sh (UAK-335): `bash install.sh --adopt [--pilot PATHS] [--harness …] [--no-mcp] [--check-timeout S|--no-check]
# [--update] TARGET` installs marathon into a project that already exists and changes no file that was there. Bash 3.2+,
# Git, POSIX tools, Python 3.8+.
# install.sh's block `adopt` hands its arguments here; `install.sh --update TARGET` of a project with .uak/ADOPTED too.
#
# Why (2026-12-15, main 0349420e1): the plain installer, run on a team's repository, appended 13 lines to its .gitignore,
# edited its .claude/settings.json (attribution) and left the guard out of it with no word, and wrote AGENTS.md.uak-new and
# .claude/CLAUDE.md.uak-new, which no agent reads.
#
# How. Nothing of the project is written before every refusal is passed: the project is read by adopt_read.py (UAK-334: it
# runs no program of the project; what the project's Git holds is read in the target, what its files hold in the clone
# below, so no file an earlier, stopped adoption placed is ever taken for the project's), and a folder that is not a
# repository's top folder, a linked worktree, a submodule, a repository with no commit, uncommitted changes to tracked
# files, a .uak that is a link, a folder this user cannot write, an existing .uak/bin (or another folder or file of the
# kit's: the project's own .uak/notes.md is fine) are refused with one line, exit 2. Then HEAD is cloned into a temporary
# folder (`git clone --local`, no template, no hook, no user or
# system configuration: no filter, fsmonitor or hook of anyone's can run there), the project's own versions of the files
# the installer edits are copied in, and the plain installer runs there with the same options. What it created or changed
# is compared with the project:
#   - a path the project does not have (no file, no link, nothing) is copied back, as a new file opened with O_EXCL
#     (noclobber: a link planted there is never written through), into folders that are real folders all the way down
#     (a link on the way: not written, said once);
#   - a path the project has as a regular file with other bytes becomes a proposal: .uak/adopt/proposed.patch, one section
#     per file, checked with `git apply --check` on a copy of the project's files (never in the project: Git there would run
#     its clean filters). Never a silent merge, never an edit of the team's file; each case is said in one sentence;
#   - a path the project has as a link, a folder, a pipe or a device is not read, not written, and said.
# The kit's AGENTS.md text goes to .uak/AGENTS.kit.md; .claude/CLAUDE.md (when the project has none) imports it; the one
# line that points the team's AGENTS.md at it is a proposal. The kit's hooks are merged into the team's
# .claude/settings.json only as a proposal, and the sentence says the guard is NOT active until it is applied.
# Then the CI step (adopt_ci.sh: the workflow without the product checks, the secret scan of tracked files), the own check
# (adopt_checks.sh: the project's test command, never one whose value the reader hid, UAK_HIDDEN; bounded by
# --check-timeout, 300 s by default, its process tree ended past it; with a reduced environment, an allow-list below; skipped
# by --no-check; cut or skipped, the output and ADOPTION.md say UNVERIFIED, never passed), and the writer
# (adopt_write.py: PROJECT.md, MAP.md, OWNERS.md, ADOPTION.md). Git config: only uak.* keys, and core.hooksPath=.uak/githooks
# only when the project has no hook of any kind.
# Interrupted: .uak/ADOPTING (written first, removed last) lists every file placed; a second run takes them as the kit's
# when their bytes are the kit's (for every decision a listed file is not the project's: it is left out of the clone and
# its reading), writes the four files again from its own reading, and finishes, so they are byte for byte those of an
# adoption never stopped of the same commit. A run stopped after .uak/ADOPTED is finished the same way. A third run is
# refused (already adopted) and changes nothing.
# --update (a project with .uak/ADOPTED): the engine folders are replaced as the plain update does (local patches saved,
# UAK-259); a file adoption placed is replaced only when its bytes are still the ones it placed (.uak/adopt/installed.sha),
# else the new version is a proposal; the proposals are written again; no team file is touched.
# UAK_ADOPT_FAIL_AT=copy:N stops the run after N copied files, =patch|config|check|write|adopted after that step (the
# tests' interruption).
# A library when sourced (test_libraries_set_u loads every lib/*.sh): the work runs only when the file is executed.

adopt_main() {
set -u
ad_lib=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 2
ad_kit=$(cd "$ad_lib/../../.." && pwd -P) || exit 2
ad_installer=$ad_kit/../install.sh
ad_refuse() { printf 'adopt: %s\n' "$*" >&2; exit 2; }
# The plain installer runs inside a clone with UAK_ADOPT_INNER set: an adoption never starts another one there (an update
# of the clone, whose .uak holds ADOPTED, would come back here for ever).
[ -z "${UAK_ADOPT_INNER:-}" ] || ad_refuse "called from inside an adoption (UAK_ADOPT_INNER): refused, nothing was written"
ad_say() { printf '%s\n' "$*"; }
ad_shq() { _q=$(printf '%sx' "$1" | sed "s/'/'\\\\''/g"); printf "'%s'" "${_q%x}"; }
ad_clean() { printf '%s' "$1" | tr '\001-\037\177' '?'; }
ad_nl=$(printf '\nx'); ad_nl=${ad_nl%x}
# The caller's Git environment never reaches a Git process of this run: GIT_DIR or GIT_WORK_TREE would point it at
# another repository, GIT_CONFIG_* would add configuration.
for ad_v in $(env | sed -n 's/^\(GIT_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$ad_v" 2>/dev/null || true; done
# Git with no user or system configuration and no fsmonitor: only the repository's own configuration, which these
# commands read but never run from (rev-parse, clone --local, config, diff --no-index and apply outside any repository).
ad_git() { GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0 \
  git -c core.fsmonitor= -c core.autocrlf=false "$@"; }
# The project's own check runs under a bound with no `timeout` program (macOS has none): in the background, polled, and
# past the bound it and every process under it are ended, as the hook's start_kill_tree ends its jobs (bin/hook: the
# tree is listed before the first signal, as a killed parent hides its children; on Git Bash each listed process is
# stopped first and the listing repeated, UAK-221; never a process group nor PID 0).
ad_children() { # PID: its direct children (Git Bash's ps may put a flag letter before the PID)
  { ps -A -o pid= -o ppid= 2>/dev/null || ps -e 2>/dev/null; } |
    awk -v p="$1" '{ a = $1; b = $2; if (a !~ /^[0-9]+$/) { a = $2; b = $3 } } a ~ /^[0-9]+$/ && b == p { print a }'
}
ad_tree() { _t=$1; printf '%s\n' "$1"; for _c in $(ad_children "$_t"); do ad_tree "$_c"; done; }
ad_kill_tree() {
  _pids=$(ad_tree "$1") _win= _n=0
  case "${OSTYPE:-}" in msys*|cygwin*) _win=1;; esac
  if [ -n "$_win" ]; then
    for _p in $_pids; do kill -STOP "$_p" 2>/dev/null; done
    while [ "$_n" -lt 10 ]; do
      _more=
      for _p in $_pids; do for _c in $(ad_children "$_p"); do
        case " $(printf '%s ' $_pids)" in *" $_c "*) ;; *) _more="$_more $_c";; esac; done; done
      [ -n "$_more" ] || break
      for _p in $_more; do kill -STOP "$_p" 2>/dev/null; done
      _pids="$_pids $_more" _n=$((_n + 1))
    done
    # A Windows program a listed one started (npm's cmd.exe and node.exe) is not in Git Bash's ps: taskkill /T ends the
    # Windows tree under each listed process, as smoke-init.sh's smoke_stop does.
    for _p in $_pids; do
      _w=$(cat "/proc/$_p/winpid" 2>/dev/null) || _w=
      [ -z "$_w" ] || MSYS_NO_PATHCONV=1 taskkill /F /T /PID "$_w" >/dev/null 2>&1 || :
    done
  fi
  for _p in $_pids; do kill -TERM "$_p" 2>/dev/null; done
  [ -z "$_win" ] || for _p in $_pids; do kill -CONT "$_p" 2>/dev/null; done
  sleep 1
  for _p in $_pids; do ! kill -0 "$_p" 2>/dev/null || kill -KILL "$_p" 2>/dev/null; done
  return 0
}
ad_job=
ad_bounded() { # SECONDS OUT ERR CMD...: its exit code, or 124 when the bound ended it. Its output goes to OUT and ERR
  # (never by a redirection of this function: an interruption's sentence goes to this run's own standard error)
  _lim=$1 _out=$2 _err=$3 _began=$SECONDS _polls=0; shift 3
  "$@" > "$_out" 2> "$_err" < /dev/null &
  ad_job=$!
  while kill -0 "$ad_job" 2>/dev/null; do
    if [ $((SECONDS - _began)) -ge "$_lim" ]; then ad_kill_tree "$ad_job"; wait "$ad_job" 2>/dev/null; ad_job=; return 124; fi
    if [ "$_polls" -lt 10 ]; then sleep 0.2 2>/dev/null || sleep 1; else sleep 1; fi
    _polls=$((_polls + 1))
  done
  wait "$ad_job"; _rc=$?; ad_job=; return "$_rc"
}

USAGE='Usage: bash install.sh --adopt [--pilot PATHS] [--harness claude,codex,cursor,gemini] [--no-mcp|--mcp] [--check-timeout SECONDS|--no-check] [--update] TARGET'
ad_update=no ad_target= ad_pilot= ad_harness=claude,codex,cursor,gemini ad_bound=300 ad_nocheck=no
ad_opts=()
while [ "$#" -gt 0 ]; do
  case "$1" in --mode|--stack|--skills|--harness|--pilot|--check-timeout)
    [ "$#" -ge 2 ] && [ -n "$2" ] || ad_refuse "$1 needs a value ($USAGE)";; esac
  case "$1" in
    --adopt|--terminal) shift;;
    --update) ad_update=yes; shift;;
    --no-check) ad_nocheck=yes; shift;;
    --check-timeout) case "$2" in *[!0-9]*|0*) ad_refuse "--check-timeout takes whole seconds from 1 to 86400: $(ad_clean "$2")";; esac
      [ "${#2}" -le 5 ] && [ "$2" -le 86400 ] || ad_refuse "--check-timeout takes whole seconds from 1 to 86400: $(ad_clean "$2")"
      ad_bound=$2; shift 2;;
    --mode) case "$2" in
              marathon) ;;
              sprint) ad_refuse "adoption installs marathon; a hackathon starts a new repository with --mode sprint";;
              *) ad_refuse "adoption installs marathon (--mode $(ad_clean "$2") is not a mode)";;
            esac; shift 2;;
    --pilot) ad_pilot=$2; shift 2;;
    --harness) ad_harness=$2; ad_opts+=(--harness "$2"); shift 2;;
    --stack|--skills) ad_opts+=("$1" "$2"); shift 2;;
    --no-mcp|--mcp|--no-blackbox|--solo) ad_opts+=("$1"); shift;;
    -h|--help) ad_say "$USAGE"; exit 0;;
    --) shift; [ "$#" -eq 1 ] || ad_refuse "one TARGET after -- ($USAGE)"; ad_target=$1; shift;;
    -*) ad_refuse "$(ad_clean "$1") is not an option of adoption ($USAGE)";;
    *) [ -z "$ad_target" ] || ad_refuse "one TARGET only ($USAGE)"; ad_target=$1; shift;;
  esac
done
[ -n "$ad_target" ] || ad_refuse "Missing TARGET, the top folder of the project's repository ($USAGE)"
ad_py=
for ad_c in python3 python py; do
  if "$ad_c" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then ad_py=$ad_c; break; fi
done
[ -n "$ad_py" ] || ad_refuse "adoption needs Python 3.8+ (its reader and writer are Python): install it, or use install.sh --mode marathon"
[ -f "$ad_installer" ] || ad_refuse "run adoption from a clone of the kit: bash install.sh --adopt TARGET"
[ -d "$ad_target" ] || ad_refuse "$(ad_clean "$ad_target") is not a folder"
# The physical path: every step below works on it, so a target reached through a link (or under a linked folder,
# as /var on macOS) is one place, and a link inside it is never taken for the project.
tp=$(cd -P -- "$ad_target" && pwd -P) || ad_refuse "$(ad_clean "$ad_target") cannot be entered"
qt=$(ad_shq "$tp")
if [ -L "$tp/.uak" ]; then ad_refuse "$(ad_clean "$tp")/.uak is a link: adoption never writes through a link; nothing was written"; fi
if [ -e "$tp/.uak" ] && [ ! -d "$tp/.uak" ]; then ad_refuse "$(ad_clean "$tp")/.uak is not a folder: nothing was written"; fi
[ -w "$tp" ] && { [ ! -d "$tp/.uak" ] || [ -w "$tp/.uak" ]; } ||
  ad_refuse "the folder $(ad_clean "$tp") cannot be written by this user: nothing was written"

ad_work=$(mktemp -d "${TMPDIR:-/tmp}/uak-adopt.XXXXXX") || ad_refuse "no temporary folder could be made: nothing was written"
ad_work=$(cd -P "$ad_work" && pwd -P) || exit 2
trap 'rm -rf "$ad_work"' EXIT
# Interrupted while the project's own check runs: the check and every process it started go too (none is left behind).
trap '[ -z "$ad_job" ] || ad_kill_tree "$ad_job"; printf "adopt: interrupted; the project is as it was, or the next run of the same command finishes it\n" >&2; exit 130' INT TERM
mkdir -p "$ad_work/tpl" "$ad_work/gen" "$ad_work/wf" || exit 2
: > "$ad_work/props"; : > "$ad_work/said"; : > "$ad_work/placed"; : > "$ad_work/blocked"
cat > "$ad_work/ad.py" <<'PYEOF'
import hashlib, json, os, re, stat, sys
sys.stdout.reconfigure(newline="\n")   # Windows: the shell reads these lines; a CR would end up in every value

def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def word(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(s))[:40]

def safe_rel(rel):
    return rel and not rel.startswith("/") and "\\" not in rel and not any(c in ("", ".", "..") for c in rel.split("/")) \
        and not any(ord(ch) < 32 for ch in rel)

def regular(root, rel):
    """REL is a regular file of ROOT reached with no link on the way."""
    p = root
    parts = rel.split("/")
    for i, c in enumerate(parts):
        p = os.path.join(p, c)
        try:
            st = os.lstat(p)
        except OSError:
            return False
        if stat.S_ISLNK(st.st_mode):
            return False
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return False
    return stat.S_ISREG(st.st_mode)

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()

def listed(path):
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if line and not line.startswith("#") and safe_rel(line) and line not in out:
                    out.append(line)
    except OSError:
        pass
    return out

GIT_PARTS = ("repository", "hooks", "remote")
ORDER = ("repository", "files", "ci", "modules", "hooks", "agent_files", "pr_template", "remote", "reader")
cmd = sys.argv[1]
if cmd == "merge":   # TP.json CLONE.json OUT: what the project holds is the clone's reading, what its Git holds the target's
    tp, cl = load(sys.argv[2]), load(sys.argv[3])
    tp = tp if isinstance(tp, dict) else {}
    cl = cl if isinstance(cl, dict) else {}
    r = dict(tp)
    for k in ("modules", "tests", "ci", "agent_files", "pr_template", "shared", "left_alone", "tools_missing", "cut"):
        if k in cl:
            r[k] = cl[k]
    inc = [x for x in tp.get("incomplete") or [] if x in GIT_PARTS]
    inc += [x for x in cl.get("incomplete") or [] if isinstance(x, str) and x not in GIT_PARTS]
    r["incomplete"] = [x for x in ORDER if x in inc]
    with open(sys.argv[4], "w", encoding="utf-8") as f:
        json.dump(r, f)
elif cmd == "decide":   # READER.json RUN.json RESUME
    r = load(sys.argv[2])
    r = r if isinstance(r, dict) else {}
    g = r.get("git") if isinstance(r.get("git"), dict) else {}
    hooks = r.get("hooks") if isinstance(r.get("hooks"), dict) else {}
    cut = r.get("cut") if isinstance(r.get("cut"), dict) else {}
    hidden = lambda c: isinstance(c, str) and "UAK_HIDDEN" in c
    tests = [t for t in (r.get("tests") or []) if isinstance(t, dict)]
    keep = [t for t in tests if not (t.get("hidden") is True or hidden(t.get("command")))]
    mods = []
    for m in r.get("modules") or []:
        if isinstance(m, dict):
            m = dict(m)
            if hidden(m.get("test")):
                m["test"] = None
            mods.append(m)
    run = dict(r, tests=keep, modules=mods)
    with open(sys.argv[3], "w", encoding="utf-8") as f:
        json.dump(run, f)
    own = [word(x) for x in hooks.get("own") or [] if isinstance(x, str)]
    manager = word(hooks.get("manager") or "")
    hp = hooks.get("hooks_path")
    # A resumed adoption: .uak/githooks as the hooks path is the one the stopped run set (it sets it only where the
    # project had no hook of any kind), and the hooks listed are the kit's own in that folder.
    if len(sys.argv) > 4 and sys.argv[4] == "yes" and hp == ".uak/githooks":
        hp, own = None, []
    none = not manager and hp in (None, "") and not own and hooks.get("folder") == "inside"
    commits = r.get("commits") if isinstance(r.get("commits"), int) and not isinstance(r.get("commits"), bool) else 0
    print("layout=" + word(g.get("layout") or "none"))
    print("commits=%d" % commits)
    print("dirty=" + ("yes" if r.get("dirty") is True else "no"))
    print("unseen=" + ",".join(word(x) for x in r.get("dirty_unseen") or [] if isinstance(x, str)))
    print("incomplete=" + ",".join(word(x) for x in r.get("incomplete") or [] if isinstance(x, str)))
    print("cut=" + ", ".join("%s %d" % (word(k), v) for k, v in cut.items() if isinstance(v, int) and not isinstance(v, bool)))
    print("hooks=" + ("none" if none else "own"))
    print("manager=" + manager)
    print("hookspath=" + ("set" if hp not in (None, "") else ""))
    # The folder named whole, or not at all: a value the reader hid (UAK_HIDDEN, in all or in part) is not its name, and a
    # line end would break these lines.
    print("hpname=" + (hp if isinstance(hp, str) and "UAK_HIDDEN" not in hp
                       and not any(ord(ch) < 32 or ord(ch) == 127 for ch in hp) else ""))
    print("ownhooks=" + ",".join(own))
    print("hidden=%d" % (len(tests) - len(keep)))
    print("runnable=%d" % len(keep))
elif cmd == "settings":
    team, kitp, out = sys.argv[2:5]
    try:
        with open(team, "rb") as f:
            raw = f.read(1048577)
        assert len(raw) <= 1048576
        data = json.loads(raw.decode("utf-8-sig"))
        with open(kitp, encoding="utf-8") as f:
            kit = json.load(f)
        assert isinstance(data, dict)
        merged = dict(data)
        hooks = dict(merged.get("hooks") or {})
        for ev, groups in (kit.get("hooks") or {}).items():
            cur = hooks.get(ev) or []
            assert isinstance(cur, list)
            cur = list(cur) + [x for x in groups if x not in cur]
            hooks[ev] = cur
        merged["hooks"] = hooks
        if "attribution" not in merged and "attribution" in kit:
            merged["attribution"] = kit["attribution"]
        perms = merged.get("permissions") or {}
        assert isinstance(perms, dict)
        perms = dict(perms)
        for k in ("deny", "ask"):
            cur = perms.get(k) or []
            assert isinstance(cur, list)
            perms[k] = list(cur) + [x for x in (kit.get("permissions") or {}).get(k, []) if x not in cur]
        merged["permissions"] = perms
    except Exception:
        sys.exit(3)
    text = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(text)
elif cmd == "facts":
    pilot, props, checkp, cip, out = sys.argv[2:7]
    proposals = []
    with open(props, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            proposals.append({"file": p[0], "what": p[2]})
    check = load(checkp)
    if not isinstance(check, dict) or check.get("result") not in ("pass", "red", "missing-tool", "none"):
        check = None
    ci = load(cip)
    ci = ci if isinstance(ci, dict) else {}
    found = [s for s in ci.get("secrets") or [] if isinstance(s, dict)]
    secrets = [{"path": s.get("path"), "line": s.get("line"), "rule": s.get("rule")} for s in found]
    ex = next((s.get("exception") for s in found if isinstance(s.get("exception"), str) and s.get("exception").strip()), None)
    ci = {k: v for k, v in ci.items() if k != "exception"}
    if ex:
        ci["exception"] = ex
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"pilot": pilot if pilot not in ("", "-") else None, "proposals": proposals, "check": check, "ci": ci,
                   "secrets": secrets}, f)
elif cmd == "ours":   # ROOT LIST SHAFILE: the listed files whose bytes are still the ones adoption placed
    root = sys.argv[2]
    rec = {}
    try:
        with open(sys.argv[4], encoding="utf-8") as f:
            for line in f:
                h, _, rel = line.rstrip("\n").partition("  ")
                rec[rel] = h
    except OSError:
        pass
    for rel in listed(sys.argv[3]):
        if rel in rec and regular(root, rel) and sha(os.path.join(root, rel)) == rec[rel]:
            print(rel)
elif cmd == "swap":   # FILE OLD NEW: the one line OLD of FILE becomes NEW (exit 3 unless OLD is there exactly once)
    with open(sys.argv[2], encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    if lines.count(sys.argv[3]) != 1:
        sys.exit(3)
    lines[lines.index(sys.argv[3])] = sys.argv[4]
    with open(sys.argv[2], "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))
elif cmd == "safe":   # LIST: its paths that are plainly relative (a journal read back)
    for rel in listed(sys.argv[2]):
        print(rel)
elif cmd == "listed":   # ROOT LIST: the listed paths that are regular files now
    for rel in listed(sys.argv[3]):
        if regular(sys.argv[2], rel):
            print(rel)
elif cmd == "hashes":   # ROOT LIST OUT
    root = sys.argv[2]
    with open(sys.argv[4], "w", encoding="utf-8", newline="\n") as f:
        for rel in listed(sys.argv[3]):
            if regular(root, rel) and rel != ".uak/adopt/installed.sha":
                f.write("%s  %s\n" % (sha(os.path.join(root, rel)), rel))
PYEOF
ad_pyrun() { "$ad_py" -I "$ad_work/ad.py" "$@"; }

# 1. What the project is, read by the reader that runs nothing of it; every refusal before anything is written. This
# reading of the target gives what its Git holds (layout, commits, uncommitted changes, hooks, remote); what its files
# hold is read in the clone of HEAD below, where no file of an earlier, stopped adoption can be (step 2).
"$ad_py" -I "$ad_lib/adopt_read.py" "$tp" > "$ad_work/reader.tp.json" 2>/dev/null || ad_refuse "the reader could not read $(ad_clean "$tp"): nothing was written"
ad_pyrun decide "$ad_work/reader.tp.json" "$ad_work/reader.run.json" no > "$ad_work/facts.txt" || ad_refuse "the reader's answer could not be read: nothing was written"
ad_f() { tr -d '\r' < "$ad_work/facts.txt" | sed -n "s/^$1=//p"; }
ad_layout=$(ad_f layout)
case "$ad_layout" in
  folder|gitfile) ;;
  none) ad_refuse "$(ad_clean "$tp") is not the top folder of a Git repository (no .git here): adopt the repository's top folder";;
  worktree) ad_refuse "$(ad_clean "$tp") is a linked worktree: adopt the repository from its main checkout";;
  submodule) ad_refuse "$(ad_clean "$tp") is a submodule: adopt it from a clone of its own";;
  bare) ad_refuse "$(ad_clean "$tp") is a bare repository: adoption needs a work tree";;
  *) ad_refuse "the Git folder of $(ad_clean "$tp") is not one adoption reads safely ($ad_layout): nothing was written";;
esac
case ",$(ad_f incomplete)," in *,repository,*|*,reader,*)
  ad_refuse "the history of $(ad_clean "$tp") could not be read whole (a Git call failed or ran out of time): nothing was written; run it again";; esac
[ "$(ad_f commits)" != 0 ] || ad_refuse "nothing to adopt: install with --mode ($(ad_clean "$tp") has no commit yet)"
[ "$(ad_f dirty)" = no ] || ad_refuse "commit or stash first: adoption compares with HEAD (a tracked file of $(ad_clean "$tp") has uncommitted changes)"
case ",$(ad_f unseen)," in *,index,*|*,head,*)
  ad_refuse "the index of $(ad_clean "$tp") could not be compared with HEAD, so uncommitted changes cannot be ruled out: nothing was written";; esac
ad_resume=no
if [ "$ad_update" = yes ]; then
  [ -f "$tp/.uak/ADOPTED" ] && [ ! -L "$tp/.uak/ADOPTED" ] ||
    ad_refuse "$(ad_clean "$tp") was not adopted (no .uak/ADOPTED): --adopt --update refreshes an adopted project; a plain install updates with install.sh --update --mode MODE TARGET"
  ad_odd=$(cd "$tp" && find .uak ! -type f ! -type d -print 2>/dev/null | sed -n 1p)
  [ -z "$ad_odd" ] || ad_refuse "$(ad_clean "$ad_odd") is a link or a special file: adoption never reads or writes through one; nothing was written"
  [ ! -e "$tp/.uak/ADOPTING" ] || ad_refuse "an adoption of $(ad_clean "$tp") was interrupted (.uak/ADOPTING): finish it with install.sh --adopt TARGET first"
else
  # .uak/ADOPTING first: a run stopped after it wrote .uak/ADOPTED and before it removed ADOPTING is finished too.
  if [ -f "$tp/.uak/ADOPTING" ] && [ ! -L "$tp/.uak/ADOPTING" ]; then ad_resume=yes
  elif [ -e "$tp/.uak/ADOPTED" ] || [ -L "$tp/.uak/ADOPTED" ]; then
    ad_refuse "$(ad_clean "$tp") is already adopted (.uak/ADOPTED): install.sh --update $qt refreshes the kit"
  else
    for ad_n in bin docs modes templates settings stacks githooks skills tests; do
      if [ -e "$tp/.uak/$ad_n" ] || [ -L "$tp/.uak/$ad_n" ]; then
        ad_refuse "$(ad_clean "$tp") already has .uak/$ad_n: adoption never writes over it (a plain install of the kit updates with install.sh --update; a folder of your own: move it aside)"
      fi
    done
    for ad_n in PROJECT.md MAP.md OWNERS.md ADOPTION.md AGENTS.kit.md installed-files.txt VERSION MANIFEST adopt ADOPTING; do
      if [ -e "$tp/.uak/$ad_n" ] || [ -L "$tp/.uak/$ad_n" ]; then
        ad_refuse "$(ad_clean "$tp") already has .uak/$ad_n, a name adoption writes: move it aside; nothing was written"
      fi
    done
  fi
fi
# --pilot: comma-separated paths of the project, folders ending in / (UAK-340's Pilot-Paths), or - for the whole repository.
ad_pilot1=
if [ -n "$ad_pilot" ] && [ "$ad_pilot" != - ]; then
  ad_rest=$ad_pilot ad_n=0
  while :; do
    ad_e=${ad_rest%%,*}; ad_e=${ad_e# }; ad_e=${ad_e% }
    case "$ad_e" in ''|/*|*..*|*//*|*[!A-Za-z0-9._/-]*)
      ad_refuse "--pilot takes paths of letters, digits, . _ - and /, comma-separated (server/,web/): $(ad_clean "$ad_pilot")";; esac
    if [ -L "$tp/${ad_e%/}" ] || [ ! -e "$tp/$ad_e" ]; then ad_refuse "--pilot names $(ad_clean "$ad_e"), which is not in the project (or is a link)"; fi
    if [ -d "$tp/$ad_e" ]; then case "$ad_e" in */) ;; *) ad_refuse "--pilot: a folder ends in / ($(ad_clean "$ad_e")/)";; esac; fi
    ad_n=$((ad_n + 1)); ad_pilot1=$ad_e
    case "$ad_rest" in *,*) ad_rest=${ad_rest#*,};; *) break;; esac
  done
  [ "$ad_n" = 1 ] || ad_pilot1=
fi

# 2. HEAD in a temporary clone, the plain installer there.
ad_sha=$(ad_git -C "$tp" rev-parse --verify -q 'HEAD^{commit}' 2>/dev/null) || ad_refuse "HEAD of $(ad_clean "$tp") cannot be read: nothing was written"
ad_c=$ad_work/clone
if ! ad_git clone -q --local --no-checkout --template="$ad_work/tpl" -- "$tp" "$ad_c" > "$ad_work/git.err" 2>&1 ||
   ! ad_git -C "$ad_c" -c advice.detachedHead=false checkout -q --detach "$ad_sha" >> "$ad_work/git.err" 2>&1; then
  ad_say "adopt: HEAD of $(ad_clean "$tp") could not be cloned into a temporary folder ($(tr '\n' ' ' < "$ad_work/git.err" | cut -c1-200)): nothing was written" >&2
  exit 1
fi
# A link the repository tracks is not kept in the clone: the plain installer follows links, and one there (.claude -> a
# folder of the user's) would take its writes out of the clone. The project's own link at that path is said below.
(cd "$ad_c" && find . -path ./.git -prune -o -type l -exec rm -f {} +) || exit 1
# A resumed adoption: what the stopped run placed (.uak/ADOPTING) is not the project's, even once committed.
: > "$ad_work/journal"
[ "$ad_resume" = no ] || ad_pyrun safe "$tp/.uak/ADOPTING" > "$ad_work/journal"
while IFS= read -r ad_n; do rm -f "$ad_c/$ad_n"; done < "$ad_work/journal"   # paths below the clone only (safe)
LC_ALL=C sort -u "$ad_work/journal" > "$ad_work/journal.s"
# A file of the project where the kit makes a folder (.claude, .codex, .github/workflows as files): not in the clone,
# so the plain installer can make the folder there; the project's own file at that path is said below.
(cd "$ad_kit" && find . -type d ! -name "*$ad_nl*" -print) | sed 's|^\./||' | while IFS= read -r ad_n; do
  case "$ad_n" in .|.uak|.uak/*) continue;; esac
  if [ -e "$ad_c/$ad_n" ] && [ ! -d "$ad_c/$ad_n" ]; then rm -f "$ad_c/$ad_n"; fi
done
# The project's own versions of the files the installer edits or checks (an untracked .claude/settings.json, a CRLF
# checkout): the installer then judges what the project has, not what HEAD has.
for ad_n in .gitignore .gitattributes AGENTS.md CLAUDE.md .claude/CLAUDE.md .claude/settings.json .mcp.json .codex/config.toml \
    .codex/hooks.json .cursor/hooks.json .cursor/mcp.json .cursor/rules/uak.mdc .gemini/settings.json \
    .github/pull_request_template.md .github/workflows/uak.yml .githooks/pre-commit; do
  printf '%s\n' "$ad_n"
done > "$ad_work/copyin"
if [ "$ad_update" = yes ]; then
  ad_pyrun listed "$tp" "$tp/.uak/installed-files.txt" >> "$ad_work/copyin"
  ad_pyrun ours "$tp" "$tp/.uak/installed-files.txt" "$tp/.uak/adopt/installed.sha" > "$ad_work/ours"
  # The project's .uak whole (no link or special file in it: refused above), so the plain update judges its own files.
  { (cd "$tp" && tar -cf "$ad_work/uak.tar" .uak) && (cd "$ad_c" && tar -xf "$ad_work/uak.tar"); } ||
    ad_refuse "the project's .uak could not be copied into the temporary clone: nothing was written"
else : > "$ad_work/ours"; fi
LC_ALL=C sort -u "$ad_work/copyin" | LC_ALL=C comm -23 - "$ad_work/journal.s" > "$ad_work/copyin.s"
ad_pyrun listed "$tp" "$ad_work/copyin.s" > "$ad_work/copyin.ok"
while IFS= read -r ad_n; do
  if [ -d "$ad_c/$ad_n" ] || [ -L "$ad_c/$ad_n" ]; then continue; fi
  mkdir -p "$ad_c/$(dirname "$ad_n")" 2>/dev/null && cp "$tp/$ad_n" "$ad_c/$ad_n" 2>/dev/null || true
done < "$ad_work/copyin.ok"
# What the project's files hold, read in the clone (HEAD, and the project's own versions of the files above): the
# same reading for a first run and for a resumed one, whatever the stopped run placed in the target.
"$ad_py" -I "$ad_lib/adopt_read.py" "$ad_c" > "$ad_work/reader.clone.json" 2>/dev/null ||
  ad_refuse "the reader could not read the temporary clone of $(ad_clean "$tp"): nothing was written"
ad_pyrun merge "$ad_work/reader.tp.json" "$ad_work/reader.clone.json" "$ad_work/reader.json" &&
  ad_pyrun decide "$ad_work/reader.json" "$ad_work/reader.run.json" "$ad_resume" > "$ad_work/facts.txt" ||
  ad_refuse "the reader's answer could not be read: nothing was written"
ad_snap() { # ad_snap DIR: "F crc size path" per file, "L path" per link, .git left out
  (cd "$1" && { find . -path ./.git -prune -o -type f ! -name "*$ad_nl*" -exec cksum {} + | sed 's/^/F /'
                find . -path ./.git -prune -o -type l ! -name "*$ad_nl*" -print | sed 's/^/L /'; } | LC_ALL=C sort)
}
ad_snap "$ad_c" > "$ad_work/snap.before"
ad_mode=; [ "$ad_update" = no ] || ad_mode=--update
if ! (cd "$ad_work" && UAK_ADOPT_INNER=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_TERMINAL_PROMPT=0 \
      bash "$ad_installer" --mode marathon $ad_mode ${ad_opts[@]+"${ad_opts[@]}"} "$ad_c") < /dev/null > "$ad_work/install.out" 2>&1; then
  ad_say "adopt: the installer failed in the temporary clone, so nothing was written to $(ad_clean "$tp"). Its last lines:" >&2
  tail -n 5 "$ad_work/install.out" | tr '\001-\011\013-\037\177' '?' >&2
  exit 1
fi
ad_snap "$ad_c" > "$ad_work/snap.after"
ad_path() { sed -e 's/^F [0-9]* [0-9]* \.\///' -e 's/^L \.\///'; }
LC_ALL=C comm -13 "$ad_work/snap.before" "$ad_work/snap.after" | grep '^F ' | ad_path | LC_ALL=C sort -u > "$ad_work/changed"
ad_path < "$ad_work/snap.before" | LC_ALL=C sort -u > "$ad_work/names.before"
ad_path < "$ad_work/snap.after" | LC_ALL=C sort -u > "$ad_work/names.after"
LC_ALL=C comm -23 "$ad_work/names.before" "$ad_work/names.after" > "$ad_work/deleted"

# 3. The CI step: the kit's workflow without the product checks (the team's CI runs those) and the secret scan. Every
# GIT_* variable is already gone; the output is a physical path of this run's own folder.
ad_ci=0
bash "$ad_lib/adopt_ci.sh" "$tp" "$ad_work/wf/uak.yml" > "$ad_work/ci.json" 2> "$ad_work/ci.err" < /dev/null || ad_ci=$?

# 4. What the project should get: PATH<TAB>SOURCE (the kit's bytes) per line.
ad_has() { case ",$ad_harness," in *",$1,"*) return 0;; *) return 1;; esac; }
: > "$ad_work/want"
ad_want() { printf '%s\t%s\n' "$1" "$2" >> "$ad_work/want"; }
ad_reg() { [ -f "$tp/$1" ] && [ ! -L "$tp/$1" ] && ! grep -qxF -- "$1" "$ad_work/journal"; }   # the project's own file
ad_ours() { grep -qxF -- "$1" "$ad_work/ours"; }
while IFS= read -r ad_p; do
  case "$ad_p" in
    .uak/INSTALLING|.uak/installed-files.txt|.uak/PROJECT.md|.uak/OWNERS.md) continue;;
    AGENTS.md|AGENTS.md.uak-new|.claude/CLAUDE.md|.claude/CLAUDE.md.uak-new|.claude/settings.json|.claude/settings.json.uak-new) continue;;
    .github/workflows/uak.yml|.github/workflows/uak.yml.uak-new) continue;;
  esac
  if [ "$ad_update" = yes ]; then
    case "$ad_p" in .uak/bin/*|.uak/docs/*|.uak/modes/*|.uak/templates/*|.uak/settings/*|.uak/stacks/*) continue;; esac
  fi
  case "$ad_p" in
    *.uak-new) ad_want "${ad_p%.uak-new}" "$ad_c/$ad_p";;
    *) ad_want "$ad_p" "$ad_c/$ad_p";;
  esac
done < "$ad_work/changed"
ad_want .uak/AGENTS.kit.md "$ad_kit/AGENTS.md"
if ad_reg AGENTS.md && ! ad_ours AGENTS.md; then
  if ! grep -qF '.uak/AGENTS.kit.md' "$tp/AGENTS.md"; then
    cat "$tp/AGENTS.md" > "$ad_work/gen/AGENTS.md"
    [ ! -s "$ad_work/gen/AGENTS.md" ] || [ -z "$(tail -c 1 "$ad_work/gen/AGENTS.md")" ] || printf '\n' >> "$ad_work/gen/AGENTS.md"
    printf '\n%s\n' 'The UPIIXIA Agentic Kit is installed here: read and follow .uak/AGENTS.kit.md (its rules for every agent).' >> "$ad_work/gen/AGENTS.md"
    ad_want AGENTS.md "$ad_work/gen/AGENTS.md"
  fi
else ad_want AGENTS.md "$ad_kit/AGENTS.md"; fi
if ad_has claude; then
  if ad_reg .claude/CLAUDE.md && ! ad_ours .claude/CLAUDE.md; then
    if ! grep -qxF '@../.uak/AGENTS.kit.md' "$tp/.claude/CLAUDE.md"; then
      mkdir -p "$ad_work/gen/claude"; cat "$tp/.claude/CLAUDE.md" > "$ad_work/gen/claude/CLAUDE.md"
      [ ! -s "$ad_work/gen/claude/CLAUDE.md" ] || [ -z "$(tail -c 1 "$ad_work/gen/claude/CLAUDE.md")" ] || printf '\n' >> "$ad_work/gen/claude/CLAUDE.md"
      printf '\n%s\n' '@../.uak/AGENTS.kit.md' >> "$ad_work/gen/claude/CLAUDE.md"
      ad_want .claude/CLAUDE.md "$ad_work/gen/claude/CLAUDE.md"
    fi
  else
    tr -d '\r' < "$ad_kit/CLAUDE.md" | sed 's|^@AGENTS.md$|@../.uak/AGENTS.kit.md|' > "$ad_work/gen/CLAUDE.md"
    ad_want .claude/CLAUDE.md "$ad_work/gen/CLAUDE.md"
  fi
fi
tr -d '\r' < "$ad_kit/.uak/settings/settings.marathon.json" > "$ad_work/gen/settings.json"
ad_settings=
if ad_reg .claude/settings.json && ! ad_ours .claude/settings.json && ! cmp -s "$ad_work/gen/settings.json" "$tp/.claude/settings.json"; then
  if ad_pyrun settings "$tp/.claude/settings.json" "$ad_work/gen/settings.json" "$ad_work/gen/settings.merged.json"; then
    cmp -s "$ad_work/gen/settings.merged.json" "$tp/.claude/settings.json" || ad_want .claude/settings.json "$ad_work/gen/settings.merged.json"
  else ad_settings=unmergeable; fi
else ad_want .claude/settings.json "$ad_work/gen/settings.json"; fi
if [ -f "$ad_work/wf/uak.yml" ]; then ad_want .github/workflows/uak.yml "$ad_work/wf/uak.yml"
else ad_say "  ! the kit's workflow was not written: the CI step could not make it ($(head -n 1 "$ad_work/ci.err" | tr '\001-\037\177' '?' | cut -c1-200))"; fi
LC_ALL=C sort -t "$(printf '\t')" -k1,1 -u "$ad_work/want" > "$ad_work/want.s"

# 5. The project is written from here on. .uak/ADOPTING first: it says an adoption is under way and lists what it placed.
ad_stop() { ad_say "adopt: stopped: $1. Nothing of the team's was changed; run the same command again to finish the adoption." >&2; exit 1; }
ad_failat() { [ "${UAK_ADOPT_FAIL_AT:-}" != "$1" ] || ad_stop "UAK_ADOPT_FAIL_AT=$1"; }   # the tests' interruption after a step
if [ "$ad_update" = no ] && [ "$ad_resume" = no ]; then
  [ -d "$tp/.uak" ] || mkdir -p "$tp/.uak" || ad_stop "the folder .uak could not be made"
  (set -C; printf '# adoption under way (UAK-335); run the same install.sh --adopt again to finish. Files placed:\n' > "$tp/.uak/ADOPTING") 2>/dev/null ||
    ad_stop ".uak/ADOPTING could not be written"
fi
ad_journal() { [ "$ad_update" = yes ] || printf '%s\n' "$1" >> "$tp/.uak/ADOPTING"; printf '%s\n' "$1" >> "$ad_work/placed"; }
ad_kind() { if [ -L "$1" ]; then printf 'a link'; elif [ -d "$1" ]; then printf 'a folder'; elif [ -p "$1" ]; then printf 'a pipe'
  elif [ -f "$1" ]; then printf 'a file'; else printf 'a special file'; fi; }
ad_guard_of() { case "$1" in .claude/settings.json|.claude) printf 'Claude Code';; .codex/hooks.json|.codex) printf 'Codex';;
  .cursor/hooks.json|.cursor) printf 'Cursor';; .gemini/settings.json|.gemini) printf 'Gemini CLI';; esac; }
# The folders of PATH must be real folders of the project all the way down: prints the first that is not.
ad_blocker() {
  _r=$(dirname "$1"); _cur=
  [ "$_r" != . ] || return 1
  while [ -n "$_r" ]; do
    _seg=${_r%%/*}; _cur=${_cur:+$_cur/}$_seg
    if [ -L "$tp/$_cur" ] || { [ -e "$tp/$_cur" ] && [ ! -d "$tp/$_cur" ]; }; then printf '%s' "$_cur"; return 0; fi
    case "$_r" in */*) _r=${_r#*/};; *) _r=;; esac
  done
  return 1
}
ad_new() { # ad_new SRC PATH: a new file, never through a link or over anything (O_EXCL)
  mkdir -p "$tp/$(dirname "$2")" 2>/dev/null || return 1
  (set -C; cat "$1" > "$tp/$2") 2>/dev/null || return 1
  if [ -x "$1" ]; then chmod +x "$tp/$2" 2>/dev/null || true; fi
}
ad_replace() { # ad_replace SRC PATH: a file of the kit's own, its bytes the ones adoption placed
  _t="$tp/$2.uak-adopt.$$"
  (set -C; cat "$1" > "$_t") 2>/dev/null || { rm -f "$_t"; return 1; }
  if [ -x "$1" ]; then chmod +x "$_t" 2>/dev/null || true; fi
  if [ -f "$tp/$2" ] && [ ! -L "$tp/$2" ]; then mv -f "$_t" "$tp/$2" || { rm -f "$_t"; return 1; }; else rm -f "$_t"; return 1; fi
}
# --update: the engine folders are the kit's whole (the plain update saved the project's changes under .uak/local-patches).
if [ "$ad_update" = yes ]; then
  for ad_n in bin docs modes templates settings stacks; do
    [ -d "$ad_c/.uak/$ad_n" ] || continue
    (cd "$ad_c/.uak" && tar -cf "$ad_work/part.tar" "$ad_n") || ad_stop "the kit's .uak/$ad_n could not be read"
    rm -rf "$tp/.uak/$ad_n"
    (cd "$tp/.uak" && tar -xf "$ad_work/part.tar") || ad_stop ".uak/$ad_n could not be written"
  done
fi
ad_count=0
ad_tab=$(printf '\t')
while IFS="$ad_tab" read -r ad_p ad_s; do
  if ad_b=$(ad_blocker "$ad_p"); then
    if ! grep -qxF -- "$ad_b" "$ad_work/blocked"; then
      printf '%s\n' "$ad_b" >> "$ad_work/blocked"
      ad_g=$(ad_guard_of "$ad_b")
      ad_say "  ! $(ad_clean "$ad_b") is $(ad_kind "$tp/$ad_b"), not a folder: nothing of the kit's was written under it, and adoption never writes through a link${ad_g:+, so the guard of the kit is NOT active in $ad_g}"
    fi
    continue
  fi
  if [ ! -e "$tp/$ad_p" ] && [ ! -L "$tp/$ad_p" ]; then
    ad_new "$ad_s" "$ad_p" || ad_stop "$(ad_clean "$ad_p") could not be written (disk full, or no right to write there?)"
    ad_journal "$ad_p"
    ad_count=$((ad_count + 1))
    [ "${UAK_ADOPT_FAIL_AT:-}" != "copy:$ad_count" ] || ad_stop "UAK_ADOPT_FAIL_AT=copy:$ad_count"
  elif [ -f "$tp/$ad_p" ] && [ ! -L "$tp/$ad_p" ]; then
    if cmp -s "$ad_s" "$tp/$ad_p"; then
      if grep -qxF -- "$ad_p" "$ad_work/journal" || ad_ours "$ad_p"; then printf '%s\n' "$ad_p" >> "$ad_work/placed"; fi
    elif ad_ours "$ad_p"; then
      ad_replace "$ad_s" "$ad_p" || ad_stop "$(ad_clean "$ad_p") could not be replaced"
      printf '%s\n' "$ad_p" >> "$ad_work/placed"
    else
      printf '%s\t%s\n' "$ad_p" "$ad_s" >> "$ad_work/props"
    fi
  else
    ad_g=$(ad_guard_of "$ad_p")
    ad_say "  ! $(ad_clean "$ad_p") is not a regular file ($(ad_kind "$tp/$ad_p")): it was not read or changed, and the kit's version of it was not written${ad_g:+, so the guard of the kit is NOT active in $ad_g}"
  fi
done < "$ad_work/want.s"
if [ "$ad_settings" = unmergeable ]; then
  ad_say "  ! .claude/settings.json is yours and is not a JSON object the kit can merge into, so nothing was proposed for it and the kit's guard is NOT active in Claude Code: add the hooks of .uak/settings/settings.marathon.json to it by hand"
fi

# 6. The proposals: one section per file, checked on a copy of the project's files.
mkdir -p "$ad_work/pt/a" "$ad_work/pt/b" "$ad_work/pt/chk"
: > "$ad_work/patch"; : > "$ad_work/props.facts"
while IFS="$ad_tab" read -r ad_p ad_s; do
  mkdir -p "$ad_work/pt/a/$(dirname "$ad_p")" "$ad_work/pt/b/$(dirname "$ad_p")" "$ad_work/pt/chk/$(dirname "$ad_p")"
  cat "$tp/$ad_p" > "$ad_work/pt/a/$ad_p" && cp "$ad_work/pt/a/$ad_p" "$ad_work/pt/chk/$ad_p" && cat "$ad_s" > "$ad_work/pt/b/$ad_p" || continue
  ad_rc=0
  (cd "$ad_work/pt" && GIT_CEILING_DIRECTORIES=$ad_work ad_git diff --no-index --no-prefix --no-color --no-ext-diff --no-textconv \
     --inter-hunk-context=1000000 -- "a/$ad_p" "b/$ad_p") >> "$ad_work/patch" 2>/dev/null || ad_rc=$?
  [ "$ad_rc" -le 1 ] || continue
  ad_g=$(ad_guard_of "$ad_p")
  if grep -qxF -- "$ad_p" "$ad_work/changed" && [ "$ad_p" != .claude/settings.json ]; then ad_what="the kit's change to it"
  else ad_what="the kit's version of it"; fi
  case "$ad_p" in
    AGENTS.md) ad_w="one line that points agents to .uak/AGENTS.kit.md"
      ad_say "  ~ AGENTS.md is yours: kept; the kit's rules are in .uak/AGENTS.kit.md, and the line that points agents to them is a proposal in .uak/adopt/proposed.patch (until it is applied, Codex, Cursor and Gemini CLI do not read them)";;
    .claude/CLAUDE.md) ad_w="one line that imports .uak/AGENTS.kit.md"
      ad_say "  ~ .claude/CLAUDE.md is yours: kept; the line that imports the kit's rules (@../.uak/AGENTS.kit.md) is a proposal in .uak/adopt/proposed.patch (until it is applied, Claude Code does not read them)";;
    .claude/settings.json) ad_w="the kit's hooks (the guard), attribution and deny and ask rules, merged into yours"
      ad_say "  ! .claude/settings.json is yours: kept, so the kit's guard is NOT active in Claude Code until its hooks are added: the merge (your keys kept) is a proposal in .uak/adopt/proposed.patch";;
    *) if [ -n "$ad_g" ]; then ad_w="the kit's version of it (it replaces yours: merge by hand to keep yours)"
         ad_say "  ! $(ad_clean "$ad_p") is yours: kept, so the kit's guard is NOT active in $ad_g until you merge the kit's hooks: its version is a proposal in .uak/adopt/proposed.patch (applied, it replaces yours)"
       elif [ "$ad_what" = "the kit's change to it" ]; then ad_w="the kit's lines added to yours"
         ad_say "  ~ $(ad_clean "$ad_p") is yours: kept; the kit's change to it is a proposal in .uak/adopt/proposed.patch"
       else ad_w="the kit's version of it (it replaces yours)"
         ad_say "  ~ $(ad_clean "$ad_p") is yours: kept; the kit's version of it is a proposal in .uak/adopt/proposed.patch (applied, it replaces yours)"; fi;;
  esac
  printf '%s\t%s\t%s\n' "$ad_p" "$ad_s" "$ad_w" >> "$ad_work/props.facts"
done < "$ad_work/props"
if [ -s "$ad_work/patch" ]; then
  if ! (cd "$ad_work/pt/chk" && GIT_CEILING_DIRECTORIES=$ad_work ad_git apply --check --whitespace=nowarn "$ad_work/patch") > /dev/null 2>&1; then
    ad_say "  ! the proposals could not be checked to apply on your files as they are: read .uak/adopt/proposed.patch before applying it"
  fi
  if [ -L "$tp/.uak/adopt" ] || { [ -e "$tp/.uak/adopt" ] && [ ! -d "$tp/.uak/adopt" ]; }; then ad_stop ".uak/adopt is not a folder"; fi
  mkdir -p "$tp/.uak/adopt" || ad_stop ".uak/adopt could not be made"
  if [ -e "$tp/.uak/adopt/proposed.patch" ] || [ -L "$tp/.uak/adopt/proposed.patch" ]; then
    cmp -s "$ad_work/patch" "$tp/.uak/adopt/proposed.patch" || ad_replace "$ad_work/patch" .uak/adopt/proposed.patch ||
      ad_stop ".uak/adopt/proposed.patch could not be written"
  else ad_new "$ad_work/patch" .uak/adopt/proposed.patch || ad_stop ".uak/adopt/proposed.patch could not be written"; fi
  ad_journal .uak/adopt/proposed.patch
fi
ad_failat patch
while IFS= read -r ad_p; do
  case "$ad_p" in .uak/bin/*|.uak/docs/*|.uak/modes/*|.uak/templates/*|.uak/settings/*|.uak/stacks/*|.uak/local-patches/*) continue;; esac
  if [ -e "$tp/$ad_p" ] || [ -L "$tp/$ad_p" ]; then
    ad_say "  ~ $(ad_clean "$ad_p"): the plain installer would remove it (an earlier copy of the kit's); adoption leaves it"
  fi
done < "$ad_work/deleted"

# 7. Git configuration: uak.* keys, and the kit's hooks path only where the project has no hook of any kind.
ad_git config --file "$ad_c/.git/config" --get-regexp '^uak\.' 2>/dev/null | while IFS=' ' read -r ad_k ad_v; do
  [ "$(ad_git -C "$tp" config --local --get "$ad_k" 2>/dev/null)" = "$ad_v" ] || ad_git -C "$tp" config --local "$ad_k" "$ad_v" ||
    ad_say "  ! the setting $ad_k could not be written to the project's Git configuration"
done
if [ "$ad_update" = no ]; then
  if [ "$(ad_f hooks)" = none ]; then
    ad_hpnow=$(ad_git -C "$tp" config --local --get core.hooksPath 2>/dev/null)
    if [ -z "$ad_hpnow" ]; then
      ad_git -C "$tp" config --local core.hooksPath .uak/githooks && ad_hpnow=.uak/githooks ||
        ad_say "  ! core.hooksPath could not be set: run bash .uak/bin/doctor --fix"
    fi
    # set now, or by the stopped run this one finishes
    [ "$ad_hpnow" != .uak/githooks ] || ad_say "  + core.hooksPath=.uak/githooks (the project had no git hook of its own: the kit's secret scan, AI-line check and push refusal run)"
  else
    # Where the team's hooks are: the folder its core.hooksPath names (the reader names one outside the project only so).
    ad_hp=$(ad_f hpname) ad_where="the git hooks folder" ad_not=
    if [ -n "$(ad_f hookspath)" ]; then
      case "$ad_hp" in
        "(outside the project)") ad_where="the folder core.hooksPath names (outside the project)";;
        '') ad_where="the folder core.hooksPath names";;
        *) ad_where=$ad_hp;;
      esac
      ad_not="; the kit's hooks are NOT installed in $ad_where"
    fi
    ad_why=$(ad_f manager); [ -z "$ad_why" ] || ad_why="$ad_why manages them"
    [ -z "$(ad_f hookspath)" ] || ad_why="${ad_why:+$ad_why; }core.hooksPath is set to $ad_where"
    [ -z "$(ad_f ownhooks)" ] || ad_why="${ad_why:+$ad_why; }$(ad_f ownhooks | sed 's/,/, /g') in $ad_where"
    ad_say "  ~ the project has git hooks of its own (${ad_why:-a hooks folder outside the project}): kept, core.hooksPath unchanged$ad_not, so the kit's hooks in .uak/githooks run only when called: call 'bash .uak/githooks/pre-commit' from your pre-commit, 'bash .uak/githooks/commit-msg \"\$1\"' from your commit-msg and 'bash .uak/githooks/pre-push \"\$@\"' from your pre-push (it reads git's standard input)"
  fi
fi
ad_failat config
case "$ad_ci" in
  0) ;;
  3) ad_say "  ! the secret scan of tracked files did not give a list: run bash .uak/bin/secret-scan --tracked";;
  *) ad_say "  ! the CI step failed: $(head -n 1 "$ad_work/ci.err" | tr '\001-\037\177' '?' | cut -c1-200)";;
esac
[ -z "$(ad_f incomplete)" ] || ad_say "  ! the reader could not read: $(ad_f incomplete | sed 's/,/, /g'); what .uak/MAP.md and .uak/ADOPTION.md say of them is a default, not a finding"
[ -z "$(ad_f cut)" ] || ad_say "  ! the reader left out (bounds: files read, long text, long lists, modules whose path is not plainly safe): $(ad_f cut); .uak/MAP.md does not show them"

if [ "$ad_update" = no ]; then
  # 8. The own check (UAK-337), never with a command whose value the reader hid; then the writer (UAK-336).
  : > "$ad_work/check.json"
  ad_hidden=$(ad_f hidden)
  if [ "$ad_hidden" != 0 ]; then
    ad_say "  ! $ad_hidden test command(s) of the project hold a hidden value (one the reader does not print: UAK_HIDDEN in .uak/MAP.md), so none was run and no product check was made from them: to make one, run bash .uak/bin/uak init-smoke --command 'THE COMMAND' with the real value in its environment"
  fi
  # The check is bounded (--check-timeout, default 300 s) and gets a reduced environment: a token of the caller's shell
  # never reaches the project's script. Cut or skipped, it is UNVERIFIED, here and in .uak/ADOPTION.md, never "passed".
  ad_unv=
  if [ "$(ad_f runnable)" != 0 ] && [ "$ad_nocheck" = yes ]; then
    ad_unv="UNVERIFIED: not run (\`--no-check\`)"
    ad_say "  ! the project's own check was not run (--no-check): UNVERIFIED, not passed; the gate has no product check until a person runs bash .uak/bin/uak init-smoke --command 'THE COMMAND'"
  elif [ "$(ad_f runnable)" != 0 ]; then
    # The adapter and its provenance are init-smoke's to write: journaled first, so a run cut in the check lists them too.
    if [ ! -e "$tp/.uak/bin/smoke-project" ]; then
      for ad_n in .uak/bin/smoke-project .uak/bin/.smoke-project.provenance; do ad_journal "$ad_n"; done
    fi
    ad_env=() ad_names=
    for ad_n in $(env | sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' | LC_ALL=C sort -u); do
      case "$(printf '%s' "$ad_n" | tr '[:lower:]' '[:upper:]')" in
        PATH|HOME|USER|LOGNAME|SHELL|LANG|LANGUAGE|LC_*|TERM|TZ|TMPDIR|TMP|TEMP|SYSTEMROOT|WINDIR|COMSPEC|PATHEXT|SYSTEMDRIVE|\
        USERPROFILE|APPDATA|LOCALAPPDATA|PROGRAMDATA|JAVA_HOME|GOROOT|GOPATH|CARGO_HOME|RUSTUP_HOME|VIRTUAL_ENV)
          [ -n "${!ad_n+x}" ] || continue
          ad_env+=("$ad_n=${!ad_n}"); ad_names="${ad_names:+$ad_names, }$ad_n";;
      esac
    done
    ad_say "  ~ the project's own test command runs now, for at most $ad_bound s (--check-timeout), with a reduced environment: $ad_names and CI=1"
    ad_rc=0
    ad_bounded "$ad_bound" "$ad_work/check.json" "$ad_work/check.err" \
      env -i ${ad_env[@]+"${ad_env[@]}"} CI=1 "$BASH" "$ad_lib/adopt_checks.sh" "$tp" "$ad_work/reader.run.json" $ad_pilot1 || ad_rc=$?
    sed "s|^adopt_checks: running the project's own test command, it ends when it ends (no time bound here): |adopt_checks: the project's own test command (at most $ad_bound s): |" "$ad_work/check.err" >&2
    if [ "$ad_rc" = 124 ]; then
      : > "$ad_work/check.json"
      ad_unv="UNVERIFIED: its test command did not end within $ad_bound s (\`--check-timeout $ad_bound\`) and was stopped"
      ad_say "  ! the project's own check did not end within $ad_bound s (--check-timeout): it was stopped with every process it started; UNVERIFIED, not passed: run the test by hand, then bash .uak/bin/uak init-smoke --command 'THE COMMAND'"
    elif [ "$ad_rc" != 0 ]; then
      ad_say "  ! the project's own check could not be set up (see the line above)"
    fi
    case "$ad_rc:$(sed -n 's/.*"result": *"\([a-z-]*\)".*/\1/p' "$ad_work/check.json")" in
      *:kept) ad_say "  ~ .uak/bin/smoke-project was already there: kept, not run";;
      124:*|*:pass|*:red) ad_say "  ~ your project's test ran with a reduced environment ($ad_names and CI=1): no other variable of this shell reached it";;
    esac
  fi
  ad_failat check
  ad_pyrun facts "$ad_pilot" "$ad_work/props.facts" "$ad_work/check.json" "$ad_work/ci.json" "$ad_work/facts.json" ||
    ad_stop "the facts for the report could not be written"
  # The four files are written in this run's folder, then placed one by one: a new file, or one this adoption placed
  # (a resumed run writes them again from its own reading); a file of that name that is not adoption's is kept.
  mkdir -p "$ad_work/w4" || exit 1
  "$ad_py" -I "$ad_lib/adopt_write.py" "$ad_work/w4" "$ad_work/reader.json" "$ad_work/facts.json" > /dev/null 2> "$ad_work/write.err" ||
    ad_stop "the writer refused: $(head -n 1 "$ad_work/write.err" | tr '\001-\037\177' '?' | cut -c1-300)"
  if [ -n "$ad_unv" ]; then
    ad_pyrun swap "$ad_work/w4/.uak/ADOPTION.md" "- The project's own check: not run." \
      "- The project's own check: $ad_unv; the gate has no product check until a person runs \`bash .uak/bin/uak init-smoke --command 'THE COMMAND'\`." ||
      ad_stop "the report could not say that the project's own check is UNVERIFIED"
  fi
  for ad_n in PROJECT.md MAP.md OWNERS.md ADOPTION.md; do
    if [ ! -e "$tp/.uak/$ad_n" ] && [ ! -L "$tp/.uak/$ad_n" ]; then
      ad_new "$ad_work/w4/.uak/$ad_n" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
      ad_journal ".uak/$ad_n"
    elif grep -qxF -- ".uak/$ad_n" "$ad_work/journal" && [ -f "$tp/.uak/$ad_n" ] && [ ! -L "$tp/.uak/$ad_n" ]; then
      cmp -s "$ad_work/w4/.uak/$ad_n" "$tp/.uak/$ad_n" || ad_replace "$ad_work/w4/.uak/$ad_n" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
      printf '%s\n' ".uak/$ad_n" >> "$ad_work/placed"
    else
      ad_say "  ! .uak/$ad_n is there and this adoption did not place it: kept, not written (move it aside and run again for the full report)"
    fi
  done
  ad_failat write
  if [ ! -e "$tp/.uak/ADOPTED" ]; then
    (set -C; printf 'Adopted: %s\nKit-Version: %s\n' "$(date +%Y-%m-%d)" "$(tr -d '\r\n ' < "$ad_kit/.uak/VERSION")" > "$tp/.uak/ADOPTED") 2>/dev/null ||
      ad_stop ".uak/ADOPTED could not be written"
  fi
  ad_journal .uak/ADOPTED
  ad_failat adopted
fi

# 9. What adoption placed (setup publishes only these), with the bytes it placed for the next update.
{ cat "$ad_work/journal" "$ad_work/placed"
  [ "$ad_update" = no ] || ad_pyrun listed "$tp" "$tp/.uak/installed-files.txt"
  printf '%s\n' .uak/installed-files.txt .uak/adopt/installed.sha
} | LC_ALL=C sort -u > "$ad_work/list"
{ printf '%s\n' '# Files the kit adoption placed (none of them existed before it). Generated by lib/adopt.sh.'
  while IFS= read -r ad_p; do
    case "$ad_p" in .uak/installed-files.txt|.uak/adopt/installed.sha) printf '%s\n' "$ad_p";;
      *) if [ -f "$tp/$ad_p" ] && [ ! -L "$tp/$ad_p" ]; then printf '%s\n' "$ad_p"; fi;; esac
  done < "$ad_work/list"
} > "$ad_work/installed-files.txt"
mkdir -p "$tp/.uak/adopt" || ad_stop ".uak/adopt could not be made"
for ad_n in installed-files.txt adopt/installed.sha; do
  if [ "$ad_n" = adopt/installed.sha ]; then ad_pyrun hashes "$tp" "$ad_work/installed-files.txt" "$ad_work/installed.sha"; ad_src=$ad_work/installed.sha
  else ad_src=$ad_work/installed-files.txt; fi
  if [ -e "$tp/.uak/$ad_n" ] || [ -L "$tp/.uak/$ad_n" ]; then
    cmp -s "$ad_src" "$tp/.uak/$ad_n" || ad_replace "$ad_src" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
  else ad_new "$ad_src" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"; fi
done
rm -f "$tp/.uak/ADOPTING"

ad_np=$(wc -l < "$ad_work/props.facts" | tr -d ' ')
ad_say ""
if [ "$ad_update" = yes ]; then
  ad_say "Updated the kit in $qt: no file of the team was changed; $ad_np proposal(s) in .uak/adopt/proposed.patch."
else
  ad_say "Adopted $qt: no file that was there was changed ($(sed -n '/^[^#]/p' "$ad_work/installed-files.txt" | wc -l | tr -d ' ') new files, $ad_np proposal(s))."
  [ ! -f "$tp/.uak/ADOPTION.md" ] || sed -n '1,8p' "$tp/.uak/ADOPTION.md" | sed '/^$/d'
fi
ad_say "Next: cd $qt && bash .uak/bin/uak start"
exit 0
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then adopt_main "$@"; exit "$?"; fi
