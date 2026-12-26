#!/usr/bin/env bash
# adopt.sh (UAK-335): `bash install.sh --adopt [--pilot PATHS] [--harness …] [--stack NAME] [--skills …] [--no-mcp|--mcp]
# [--no-blackbox] [--solo] [--check-timeout S|--no-check] [--update] TARGET` installs marathon into a project that already
# exists and changes no file that was there. Bash 3.2+, Git, POSIX tools, Python 3.8+.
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
#   - a conflicting file identical to its HEAD blob (CRLF read as LF) gets a proposal in .uak/adopt/proposed.patch, checked on a copy
#     outside the project (no clean filters). A private file gets a manual merge notice with only the kit's source;
#   - a path the project has as a link, a folder, a pipe or a device is not read, not written, and said.
# The kit's AGENTS.md text goes to .uak/AGENTS.kit.md; .claude/CLAUDE.md (when the project has none) imports it; the one
# line that points the team's AGENTS.md at it is a proposal. The kit's hooks are merged into the team's
# .claude/settings.json only as a proposal, and the sentence says the guard is NOT active until it is applied.
# Then the CI step (adopt_ci.sh: the workflow without the product checks, the secret scan of tracked files), the own check
# (adopt_checks.sh: the project's test command, never one whose value the reader hid, UAK_HIDDEN; bounded by
# --check-timeout, 300 s by default; run in a process group of its own, which is ended past the bound, at the end of the
# check and on INT or TERM; with a reduced environment, an allow-list below; skipped by --no-check; cut or skipped, the
# output and ADOPTION.md say UNVERIFIED, never passed), and the writer (adopt_write.py: PROJECT.md, MAP.md, OWNERS.md,
# ADOPTION.md). Git config: only uak.* keys, and core.hooksPath=.uak/githooks only when the project has no hook of any kind.
# Interrupted: .uak/ADOPTING (written first, removed last) holds one line per file placed, "SHA256  PATH", the sha of the
# bytes written, added after the file. It is evidence, never truth: a second run takes a listed file for the kit's only
# when its bytes are still exactly those, its path plainly relative, inside the project, out of .git and reached with no
# link, and this run places that path with those very bytes (or writes it from its own reading); every other line is
# ignored, and said. Such files are left out of the clone and its reading; the run writes the four files again from its
# own reading and finishes, so they are byte for byte those of an adoption never stopped of the same commit. A run
# stopped after .uak/ADOPTED is finished the same way. A third run is refused (already adopted) and changes nothing.
# --update (a project with .uak/ADOPTED): the engine folders are replaced as the plain update does (local patches saved,
# UAK-259, and said); a file adoption placed is replaced only when its bytes are still the sha recorded in
# .uak/adopt/installed.sha, else it is the team's and the new version is a proposal; the proposals are written again.
# --no-blackbox and --solo each change one value of .uak/PROJECT.md. The plain installer changes it in the clone, and the
# clone's PROJECT.md is not the project's: an adoption writes its own (adopt_write.py) and an update keeps the team's. So
# the value is changed in the file the writer made, and an update takes the clone's file, which is the team's own with
# those values changed by the plain update. What is said at the end is read from the project, not from the option (UAK-502:
# both options were accepted and lost, and the project published its black box).
# installed-files.txt and installed.sha list a path only while its file has the bytes the kit wrote there.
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
# The project's own check runs through ad.py's launcher (below): bounded with no `timeout` program (macOS has none), in a
# process group of its own (Windows: a job), ended whole past the bound, at the end of the check (a server the test left
# running) and on INT or TERM. A walk by parent links missed a loop behind a double fork (review of UAK-335, round 2).
# The launcher runs in the background so that this shell's trap runs at once: `wait` returns on a trapped signal.
ad_job=
ad_bounded() { # SECONDS OUT ERR STATUS NAMES CMD...: its exit code, or 124 when the bound ended it
  "$ad_py" -I "$ad_work/ad.py" launch "$@" < /dev/null &
  ad_job=$!
  wait "$ad_job"; _rc=$?; ad_job=; return "$_rc"
}
ad_end_job() { # INT or TERM while the check runs: the launcher ends the group and exits (KILL after 15 s, never more)
  _n=0
  kill -TERM "$ad_job" 2>/dev/null
  while kill -0 "$ad_job" 2>/dev/null && [ "$_n" -lt 75 ]; do sleep 0.2 2>/dev/null || sleep 1; _n=$((_n + 1)); done
  kill -KILL "$ad_job" 2>/dev/null; wait "$ad_job" 2>/dev/null; ad_job=
}

USAGE='Usage: bash install.sh --adopt [--pilot PATHS] [--harness claude,codex,cursor,gemini] [--stack NAME] [--skills ai,tdd,taste] [--no-mcp|--mcp] [--no-blackbox] [--solo] [--check-timeout SECONDS|--no-check] [--update] TARGET'
ad_update=no ad_target= ad_pilot= ad_harness=claude,codex,cursor,gemini ad_bound=300 ad_nocheck=no ad_box= ad_solo= ad_but=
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
    --no-mcp|--mcp) ad_opts+=("$1"); shift;;
    --no-blackbox) ad_box=off; ad_opts+=("$1"); shift;;
    --solo) ad_solo=yes; ad_opts+=("$1"); shift;;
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
# Interrupted while the project's own check runs: its process group goes too (ad_end_job).
ad_interrupted() {
  _how=
  if [ -n "$ad_job" ]; then ad_end_job; ad_smoke_rec; _how="the project's own check was stopped with its process group; "; fi
  printf 'adopt: interrupted; %sthe project is as it was, or the next run of the same command finishes it\n' "$_how" >&2; exit 130
}
trap ad_interrupted INT TERM
mkdir -p "$ad_work/tpl" "$ad_work/gen" "$ad_work/wf" || exit 2
: > "$ad_work/props"
cat > "$ad_work/ad.py" <<'PYEOF'
import hashlib, json, os, re, stat, sys
# Windows: the shell reads these lines; a CR would end up in every value. A name the console cannot show is replaced.
sys.stdout.reconfigure(newline="\n", errors="replace")

def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def word(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(s))[:40]

def safe_rel(rel):
    """A plainly relative path: not absolute (no /, no drive letter), no empty, . or .. part, no backslash, no control
    character, not .git nor under it (any case: Windows and macOS folders ignore it)."""
    return bool(rel) and not rel.startswith("/") and "\\" not in rel and ":" not in rel \
        and not any(c in ("", ".", "..") for c in rel.split("/")) and not any(ord(ch) < 32 or ord(ch) == 127 for ch in rel) \
        and rel.split("/")[0].lower() != ".git"

def kind(root, rel):
    """reg: REL is a regular file of ROOT reached with no link on the way; missing; link (a link at REL or on the way);
    other (a folder, a pipe, a file where a folder is on the way)."""
    p = root
    parts = rel.split("/")
    for i, c in enumerate(parts):
        p = os.path.join(p, c)
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            return "missing"
        except OSError:
            return "other"
        if stat.S_ISLNK(st.st_mode):
            return "link"
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return "other"
    return "reg" if stat.S_ISREG(st.st_mode) else "other"

def regular(root, rel):
    """REL is a regular file of ROOT reached with no link on the way."""
    return kind(root, rel) == "reg"

def inside(root, rel):
    """ROOT/REL, every link resolved, is still under ROOT."""
    top = os.path.realpath(root)
    return os.path.realpath(os.path.join(root, rel)).startswith(top.rstrip(os.sep) + os.sep)

def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()

def clean(s):
    return re.sub(r"[\x00-\x1f\x7f]", "?", s)

def records(path):
    """SHA<TAB>PATH lines, the last one of a path wins."""
    out = {}
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                h, _, rel = line.rstrip("\n").partition("\t")
                if re.fullmatch(r"[0-9a-f]{64}", h) and rel:
                    out.pop(rel, None)
                    out[rel] = h
    except OSError:
        pass
    return out

EDIT, MADE, MADE_IN, GEN = set(), set(), (), set()
DRIFT = {".uak/PROJECT.md", ".uak/TASKS.md", ".uak/OWNERS.md", ".uak/VERSION"}
RECEIPTS = {".uak/installed-files.txt", ".uak/adopt/installed.sha", ".uak/adopt/placed.txt"}

def setkit(kitdir, edits, gen):
    """The closed set of paths the kit makes as files of its own (MADE, and the folders of the external skills, MADE_IN),
    from the kit package itself; EDIT: the files the kit only edits or proposes (adopt.sh's ad_edits, the list it also
    copies into the clone), never the kit's own whoever wrote them. Every line of a record outside MADE, or in EDIT, is
    not the kit's: the target's records are the team's files and can say anything."""
    global EDIT, MADE, MADE_IN, GEN
    EDIT = set(e for e in edits.split(",") if e)
    GEN = set(e for e in gen.split(",") if e)
    made = GEN | {".uak/MANIFEST"}
    for d, dirs, files in os.walk(kitdir):
        dirs[:] = [n for n in dirs if n != ".git" and not os.path.islink(os.path.join(d, n))]
        for n in files:
            r = os.path.relpath(os.path.join(d, n), kitdir).replace(os.sep, "/")
            if r.startswith(".uak/skills/"):          # each skill goes to both skill folders
                made.update((".claude/skills/" + r[12:], ".agents/skills/" + r[12:]))
            elif r.startswith(".githooks/"):          # the hooks live in .uak/githooks
                made.add(".uak/githooks/" + r[10:])
            elif r == "AGENTS.md":                     # the kit's rules, beside the team's AGENTS.md
                made.add(".uak/AGENTS.kit.md")
            elif not r.startswith(".uak/tests/"):
                made.add(r)
    pre = []
    try:
        with open(os.environ.get("UAK_EXTERNAL_SKILLS_TSV") or os.path.join(kitdir, ".uak/settings/external-skills.tsv"),
                  encoding="utf-8", errors="replace") as f:
            for line in f:
                name = line.split("\t")[0].strip()
                if re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", name):
                    pre += [".claude/skills/%s/" % name, ".agents/skills/%s/" % name]
    except OSError:
        pass
    MADE, MADE_IN = made, tuple(pre)

def made(rel):
    """REL is a path the kit makes as a file of its own."""
    return rel not in EDIT and (rel in MADE or rel.startswith(MADE_IN))

def kit_file(root, rel, h):
    """A record's claim that REL is the kit's, checked: a path the kit makes as its own file (never one it only edits or
    proposes), plainly relative, inside ROOT, a regular file reached with no link, whose bytes now have exactly the
    sha256 H the kit recorded when it wrote them."""
    return made(rel) and safe_rel(rel) and kind(root, rel) == "reg" and inside(root, rel) and sha(os.path.join(root, rel)) == h

def secret_name(path):
    """Never copy the team's credential files into a patch that setup publishes."""
    name = path.rsplit(b"/", 1)[-1].lower()
    return (name in (b".env", b"auth.json", b"settings.local.json", b".mcp.json", b"mcp.json")
            or name.startswith(b".env.") or name.endswith(b".pem")
            or (name.startswith(b"oauth") and name.endswith(b".json")))

def repo_inside(root, index, rel):
    """The first folder on the way to REL that is another Git repository: a submodule of the project (INDEX: `git ls-files -s
    -z`; it may have nothing checked out) or a folder with a .git of its own. Git takes no file in it for the project's."""
    parts = rel.split("/")[:-1]
    for i in range(len(parts)):
        d = "/".join(parts[:i + 1])
        dot = os.path.join(root, d, ".git")
        if d in index or os.path.isfile(dot) or os.path.isfile(os.path.join(dot, "HEAD")):
            return d
    return None

def submodules(path):
    with open(path, "rb") as f:
        rows = [row.partition(b"\t") for row in f.read().split(b"\0")]
    return {os.fsdecode(name) for meta, _, name in rows if meta.startswith(b"160000 ")}

def plain_name(rel):   # what the report may print
    return len(os.fsencode(rel)) <= 200 and ".." not in rel and re.fullmatch(r"[A-Za-z0-9_.][A-Za-z0-9_./ -]*", rel)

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
    # Each proposal's command applies its file alone (UAK-496): --include takes a pattern, so what git reads as one in a
    # name is escaped, and the whole word is quoted for the shell. It is run in the project's top folder.
    import shlex
    pilot, props, checkp, cip, out = sys.argv[2:7]
    proposals, patch = [], ".uak/adopt/proposed.patch"
    with open(props, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            alone = shlex.quote("--include=" + re.sub(r"([\\*?\[])", r"\\\1", p[0]))
            proposals.append({"file": p[0], "what": p[2], "command": "git apply %s %s" % (alone, patch)})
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
        json.dump({"pilot": pilot or None, "proposals": proposals, "all": "git apply " + patch if proposals else None,
                   "check": check, "ci": ci, "secrets": secrets,
                   "unjudged": load(sys.argv[7]) if len(sys.argv) > 7 else None}, f)
elif cmd == "ours":   # ROOT LIST SHAFILE KIT EDITS GENERATED: each line of .uak/installed-files.txt, judged
    # ok<TAB>SHA<TAB>PATH: the kit's (kit_file); gone<TAB>-<TAB>PATH: a recorded file removed since; bad<TAB>-<TAB>PATH:
    # a line not taken (a file the kit only edits or never makes, out of the project, in .git, through a link, no sha).
    # A file with other bytes is the team's now, not said here (it becomes a proposal, or is saved in .uak/local-patches).
    root = sys.argv[2]
    setkit(*sys.argv[5:8])
    rec = {}
    try:
        with open(sys.argv[4], encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                h, _, rel = line.rstrip("\r\n").partition("  ")
                if re.fullmatch(r"[0-9a-f]{64}", h):
                    rec[rel] = h
    except OSError:
        pass
    lines = []
    try:
        with open(sys.argv[3], encoding="utf-8", errors="surrogateescape") as f:
            lines = [l.rstrip("\r\n") for l in f]
    except OSError:
        pass
    # Only a verified receipt can carry publication forward. Never trust pathspecs from placed.txt.
    # The four files start checks for drift are meant to be edited. Keep the original hash as evidence
    # of placement, never take ownership of the edit. Root configuration still requires unchanged bytes.
    if lines and rec.get(".uak/installed-files.txt") == sha(sys.argv[3]):
        for line in lines:
            m = re.fullmatch(r"# publish-only ([0-9a-f]{64})  (.+)", line)
            if m and m[2] in EDIT | DRIFT:
                h, rel = m.groups()
            elif line in DRIFT and line in rec:
                h, rel = rec[line], line
            else:
                continue
            if regular(root, rel) and inside(root, rel) and (rel in DRIFT or sha(os.path.join(root, rel)) == h):
                print("publish\t%s\t%s" % (h, rel))
    for rel in dict.fromkeys(l for l in lines if l.strip() and not l.startswith("#")):
        if rel in (".uak/installed-files.txt", ".uak/adopt/installed.sha", ".uak/adopt/placed.txt"):
            continue
        if rel in rec and kit_file(root, rel, rec[rel]):
            print("ok\t%s\t%s" % (rec[rel], rel))
        elif rel in rec and safe_rel(rel) and kind(root, rel) == "missing":
            if rel not in GEN:   # written again by every run: never "removed"
                print("gone\t-\t%s" % rel)   # said only if this run puts it back (a kit may stop shipping it)
        elif not (rel in rec and made(rel) and safe_rel(rel) and kind(root, rel) == "reg" and inside(root, rel)):
            print("bad\t-\t%s" % rel)
elif cmd == "journal":   # ROOT ADOPTING KIT EDITS GENERATED: each line of the journal, judged (the last line of a path wins)
    # ok<TAB>SHA<TAB>PATH: the file is there with the bytes the kit recorded; changed<TAB>SHA<TAB>PATH: other bytes now (the
    # team's); bad<TAB>-<TAB>-: a line this run does not trust (no sha, a path out of the project, in .git, through a link).
    # A path with no file is not said: the kit never placed it, or it was removed. A file the kit only edits (EDIT) that
    # the stopped run created is never the kit's: edit<TAB>SHA<TAB>PATH when its bytes are still those, else changed.
    root, last, bad = sys.argv[2], {}, 0
    setkit(*sys.argv[4:7])
    try:
        with open(sys.argv[3], encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if not line.strip() or line.startswith("#"):
                    continue
                m = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
                if not m or not safe_rel(m.group(2)):
                    bad += 1
                    continue
                last.pop(m.group(2), None)
                last[m.group(2)] = m.group(1)
    except OSError:
        pass
    for rel, h in last.items():
        k = kind(root, rel)
        if k == "missing":
            continue
        if rel in EDIT and k == "reg" and inside(root, rel):
            print("%s\t%s\t%s" % ("edit" if sha(os.path.join(root, rel)) == h else "changed", h, rel))
        elif rel in EDIT:
            continue
        elif k != "reg" or not inside(root, rel):
            bad += 1
        elif sha(os.path.join(root, rel)) == h:
            print("ok\t%s\t%s" % (h, rel))
        else:
            print("changed\t%s\t%s" % (h, rel))
    for _ in range(bad):
        print("bad\t-\t-")
elif cmd == "trust":   # JOURNAL.ok WANT GENERATED...: a journal line stays the kit's only for a path this run places with
    # those very bytes (WANT: PATH<US>SOURCE), or for a file adoption writes from its own reading (GENERATED)
    want = {}
    with open(sys.argv[3], encoding="utf-8", errors="surrogateescape") as f:
        for line in f:
            rel, _, src = line.rstrip("\n").partition("\x1f")
            want[rel] = src
    gen = set(sys.argv[4:])
    for rel, h in records(sys.argv[2]).items():
        ok = rel in gen or (rel in want and os.path.isfile(want[rel]) and sha(want[rel]) == h)
        print("%s\t%s\t%s" % ("ok" if ok else "bad", h, rel))
elif cmd == "place":   # ROOT WANT MINE JOURNAL|- RECORD PROPS STOP QUIET: every file the project should get, placed or proposed
    # QUIET: paths whose kit bytes there are expected (on an update, the files the kit only edits: never listed).
    root, wantf, minef, jpath, recf, propf, stopf, quietf = sys.argv[2:10]
    mine = set(records(minef))
    receipts = records(recf)  # already verified, including unchanged root files a previous run placed
    try:
        with open(quietf, encoding="utf-8", errors="surrogateescape") as f:
            quiet = set(l.rstrip("\n") for l in f)
    except OSError:
        quiet = set()
    fail = os.environ.get("UAK_ADOPT_FAIL_AT", "")
    umask = os.umask(0)
    os.umask(umask)
    blocked, same, count = set(), [], 0
    GUARD = {".claude/settings.json": "Claude Code", ".claude": "Claude Code", ".codex/hooks.json": "Codex", ".codex": "Codex",
             ".cursor/hooks.json": "Cursor", ".cursor": "Cursor", ".gemini/settings.json": "Gemini CLI", ".gemini": "Gemini CLI"}
    guard = lambda rel: (", so the guard of the kit is NOT active in " + GUARD[rel]) if rel in GUARD else ""

    def what(p):
        try:
            st = os.lstat(p)
        except OSError:
            return "a special file"
        m = st.st_mode
        return "a link" if stat.S_ISLNK(m) else "a folder" if stat.S_ISDIR(m) else "a pipe" if stat.S_ISFIFO(m) \
            else "a file" if stat.S_ISREG(m) else "a special file"

    def stop(msg):
        sys.stdout.flush()
        with open(stopf, "w", encoding="utf-8") as s:
            s.write(msg)
        sys.exit(4)

    def blocker(rel):   # the first folder on the way that is a link or not a folder
        cur = root
        parts = rel.split("/")[:-1]
        for i, c in enumerate(parts):
            cur = os.path.join(cur, c)
            try:
                st = os.lstat(cur)
            except FileNotFoundError:
                return None
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
                return "/".join(parts[:i + 1])
        return None

    def put(src, path):   # a new file (O_EXCL: never through a link, never over anything), the source's bytes
        with open(src, "rb") as f:
            data = f.read()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o666)
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
        finally:
            os.close(fd)
        if os.access(src, os.X_OK) and os.name != "nt":
            os.chmod(path, os.stat(path).st_mode | (0o111 & ~umask))
        return hashlib.sha256(data).hexdigest()

    with open(recf, "a", encoding="utf-8", newline="\n", errors="surrogateescape") as rec, \
            open(propf, "a", encoding="utf-8", newline="\n", errors="surrogateescape") as props, \
            open(wantf, encoding="utf-8", errors="surrogateescape") as wf:
        for line in wf:
            rel, _, src = line.rstrip("\n").partition("\x1f")
            b = blocker(rel)
            if b is not None:
                if b not in blocked:
                    blocked.add(b)
                    print("  ! %s is %s, not a folder: nothing of the kit's was written under it, and adoption never writes "
                          "through a link%s" % (clean(b), what(os.path.join(root, b)), guard(b)))
                continue
            p = os.path.join(root, rel)
            try:
                st = os.lstat(p)
            except FileNotFoundError:
                st = None
            if st is None:
                try:
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    h = put(src, p)
                except OSError:
                    stop("%s could not be written (disk full, or no right to write there?)" % clean(rel))
                # The file first, then its line: a cut between the two only makes the kit forget a file it placed (the
                # next run takes it for the team's), never claim one it did not.
                if jpath != "-":
                    with open(jpath, "a", encoding="utf-8", newline="\n", errors="surrogateescape") as j:
                        j.write("%s  %s\n" % (h, rel))
                rec.write("%s\t%s\n" % (h, rel))
                rec.flush()
                count += 1
                if fail == "copy:%d" % count:
                    stop("UAK_ADOPT_FAIL_AT=copy:%d" % count)
            elif stat.S_ISREG(st.st_mode):
                # Never read credential files to make a proposal. An empty source tells step 6 to name only the kit's copy.
                if rel not in mine and secret_name(os.fsencode(rel)):
                    if rel not in receipts or receipts[rel] != sha(src):
                        props.write("%s\t\n" % clean(rel))
                    continue
                h = sha(src)
                if sha(p) == h:
                    if rel in mine:
                        rec.write("%s\t%s\n" % (h, rel))
                    elif rel not in quiet:
                        same.append(rel)
                elif rel in mine:   # the kit's own file, its bytes still the ones it recorded: the new version
                    tmp = "%s.uak-adopt.%d" % (p, os.getpid())
                    try:
                        put(src, tmp)
                        if kind(root, rel) != "reg":
                            raise OSError("not a regular file any more")
                        os.replace(tmp, p)
                    except OSError:
                        try:
                            os.unlink(tmp)
                        except OSError:
                            pass
                        stop("%s could not be replaced" % clean(rel))
                    rec.write("%s\t%s\n" % (h, rel))
                else:
                    props.write("%s\t%s\n" % (rel, src))
            else:
                print("  ! %s is not a regular file (%s): it was not read or changed, and the kit's version of it was not "
                      "written%s" % (clean(rel), what(p), guard(rel)))
    if same:
        print("  ~ %d file(s) the kit places are here already with the kit's exact bytes, and no record of this adoption says "
              "it placed them (a .uak/ADOPTING removed, or copied by hand): kept as yours and not listed in "
              ".uak/installed-files.txt, so no update of the kit replaces them; this is safe: nothing was changed" % len(same))
elif cmd == "jadd":   # JOURNAL|- RECORD PATH SOURCE: the line of a file this run just wrote, with the sha of its bytes
    h = sha(sys.argv[5])
    if sys.argv[2] != "-":
        with open(sys.argv[2], "a", encoding="utf-8", newline="\n", errors="surrogateescape") as j:
            j.write("%s  %s\n" % (h, sys.argv[4]))
    with open(sys.argv[3], "a", encoding="utf-8", newline="\n", errors="surrogateescape") as r:
        r.write("%s\t%s\n" % (h, sys.argv[4]))
elif cmd == "hashdir":   # ROOT PREFIX...: SHA<TAB>PATH of the regular files under ROOT/PREFIX (no link followed)
    root = sys.argv[2]
    for pre in sys.argv[3:]:
        for d, dirs, files in os.walk(os.path.join(root, pre)):
            dirs[:] = sorted(n for n in dirs if not os.path.islink(os.path.join(d, n)))
            for n in sorted(files):
                p = os.path.join(d, n)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                if rel not in (".uak/bin/smoke-project", ".uak/bin/.smoke-project.provenance") and regular(root, rel):
                    print("%s\t%s" % (sha(p), rel))
elif cmd == "warnings":   # UNTRACKED MINE HOOKS: names from Git before installation, never the files' contents
    mine = set(records(sys.argv[3]))
    # UAK-470: the scan of tracked files says nothing about a team's untracked credentials.
    # Read NUL-delimited bytes. Only short, printable names enter either the terminal or Markdown.
    with open(sys.argv[2], "rb") as f:
        paths = f.read().split(b"\0")
    count = 0
    for path in paths:
        if not secret_name(path):
            continue
        rel = os.fsdecode(path)
        if rel in mine:
            continue
        count += 1
        if count == 1:
            print("- Untracked files with possible secret names (names only). Review these separately before committing.")
        if count <= 20:
            if len(path) > 200 or b".." in path or not re.fullmatch(rb"[A-Za-z0-9_.][A-Za-z0-9_./ -]*", path):
                print("  - [unusual file name withheld]")
            else:
                print("  - " + chr(96) + rel + chr(96))
    if count > 20:
        print("  - and %d more untracked names" % (count - 20))
    if sys.argv[4] == "own":
        print("- Your Git hooks were kept. The kit's secret scan does not run on your commits until your hooks call it.")
elif cmd == "candidates":   # RECORD ROOT INDEX: ask Git about raw file names, before pathspec quoting
    # check-ignore fails for all of them when one lies in a submodule.
    index = submodules(sys.argv[4])
    for rel in set(records(sys.argv[2])) | RECEIPTS:
        if safe_rel(rel.replace("\t", "_")) and not repo_inside(sys.argv[3], index, rel):
            sys.stdout.buffer.write(os.fsencode(rel) + b"\0")
elif cmd == "final":   # ROOT RECORD LIST SHAS KIT EDITS GENERATED PLACED IGNORED WARNINGS REPORT INDEX
    root = sys.argv[2]
    setkit(*sys.argv[6:9])
    keep, publish_only = {}, []
    # Only keep authorizes replacement. Publishing also includes root files created by adoption,
    # and the team's edits to the kit's own setup files, but never backups or whole folders.
    placed = RECEIPTS.copy()
    for rel, h in records(sys.argv[3]).items():
        if rel.startswith(".uak/local-patches/") or rel in placed or rel == ".uak/ADOPTING":
            continue
        if kit_file(root, rel, h):
            keep[rel] = h
            placed.add(rel)
        elif (rel in EDIT | DRIFT or ("\t" in rel and made(rel))) and safe_rel(rel.replace("\t", "_")) \
                and regular(root, rel) and inside(root, rel) and (rel in DRIFT or sha(os.path.join(root, rel)) == h):
            placed.add(rel)
            if rel in EDIT | DRIFT:
                publish_only.append((rel, h))
    # So does a path in a submodule: those files are that repository's to publish.
    index = submodules(sys.argv[13])
    inner = {rel: repo_inside(root, index, rel) for rel in placed}
    placed = {rel for rel in placed if not inner[rel]}
    folders = sorted(set(filter(None, inner.values())))
    if folders:
        with open(sys.argv[11], "a", encoding="utf-8", newline="\n") as f:
            f.write("- The files installed in %s will not be published by the setup commit: they lie in another Git repository (a submodule).\n"
                    % ", ".join(chr(96) + d + chr(96) if plain_name(d) else "[unusual file name withheld]" for d in folders))
    # A single ignored path makes git add reject the whole command after staging other paths.
    # Leave its installation receipt intact so future updates can still account for it.
    with open(sys.argv[10], "rb") as f:
        ignored = placed.intersection(os.fsdecode(p) for p in f.read().split(b"\0") if p)
    if ignored:
        placed.difference_update(ignored)
        with open(sys.argv[11], "a", encoding="utf-8", newline="\n") as f:
            f.write("- Git ignores these installed files. They will not be published by the setup commit.\n")
            for rel in sorted(ignored):
                if not plain_name(rel):
                    f.write("  - [unusual file name withheld]\n")
                else:
                    f.write("  - " + chr(96) + rel + chr(96) + "\n")
    # Refresh only our own report and only the warnings we maintain. A user's edited report stays theirs.
    report = ".uak/ADOPTION.md"
    if report in keep:
        with open(os.path.join(root, report), encoding="utf-8") as f:
            old = f.read()
        with open(sys.argv[11], encoding="utf-8") as f:
            warnings = f.read()
        begin, end = "<!-- uak:publication -->\n", "<!-- /uak:publication -->\n"
        head, section, rest = old.partition("\n## Only you decide\n\n")
        if rest.startswith(begin) and end in rest:
            rest = rest.partition(end)[2]
        new = head + section + (begin + warnings + end if warnings else "") + rest
        if section and old != new:
            with open(sys.argv[12], "w", encoding="utf-8", newline="\n") as f:
                f.write(new)
            keep[report] = sha(sys.argv[12])
    # Git reads one C-quoted path per line. Preserve bytes that are not UTF-8 and
    # keep wildcard characters literal, so they cannot select a neighbouring file.
    with open(sys.argv[9], "wb") as f:
        for rel in sorted(placed):
            raw = os.fsencode(rel)
            if any(c in raw for c in b"*?[\\:"):
                raw = b":(literal)" + raw
            if raw.startswith(b'"') or any(c < 32 or c >= 127 or c in b'"\\' for c in raw):
                raw = b'"' + b"".join((b"\\%03o" % c if c < 32 or c >= 127 or c in b'"\\' else bytes([c]))
                                      for c in raw) + b'"'
            f.write(raw + b"\n")
    keep[".uak/adopt/placed.txt"] = sha(sys.argv[9])
    with open(sys.argv[4], "w", encoding="utf-8", newline="\n", errors="surrogateescape") as f:
        f.write("# Files the kit adoption placed (none of them existed before it). Generated by lib/adopt.sh.\n")
        for rel, h in sorted(publish_only):
            f.write("# publish-only %s  %s\n" % (h, rel))
        for rel in sorted(set(keep) | RECEIPTS):
            f.write(rel + "\n")
    keep[".uak/installed-files.txt"] = sha(sys.argv[4])
    with open(sys.argv[5], "w", encoding="utf-8", newline="\n", errors="surrogateescape") as f:
        for rel, h in sorted(keep.items()):
            f.write("%s  %s\n" % (h, rel))
elif cmd == "launch":   # LIMIT OUT ERR STATUS NAMES CMD...: the project's check, bounded, in a process group of its own
    # POSIX: a session of its own (start_new_session); past the bound, at its end and on INT/TERM/HUP the whole group gets
    # TERM, 2 s, then KILL, and is confirmed empty (killpg 0: ProcessLookupError). A process that calls setsid itself
    # leaves the group: no one can find it, and nothing claims it was stopped. Windows: a new process group and a job
    # object every process it starts joins (one started in the instant before the assignment does not); the job is
    # terminated and its process count read back; with no job, taskkill /T, which cannot find a process whose parent
    # already ended: then nothing is claimed ("unknown"). STATUS gets how=done|bound|signal and group=none|ended|left|unknown.
    import signal, subprocess, time
    limit, outp, errp, statp, names = int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]
    env = {n: os.environ[n] for n in names.split(",") if n and n in os.environ}
    env["CI"] = "1"
    nt = os.name == "nt"

    class Stop(Exception):
        pass

    got, armed = [], []

    def on_signal(signum, frame):   # before the child exists, only noted (it is ended as soon as it does)
        if not got:
            got.append(signum)
            if armed:
                raise Stop()

    for s in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), on_signal)
    extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if nt else {"start_new_session": True}
    with open(outp, "wb") as fo, open(errp, "wb") as fe:
        proc = subprocess.Popen(sys.argv[7:], stdin=subprocess.DEVNULL, stdout=fo, stderr=fe, env=env, **extra)
    armed.append(1)
    job = kernel = None
    if nt:
        try:
            import ctypes
            from ctypes import wintypes

            class Basic(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

            class Counters(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                         "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

            class Extended(ctypes.Structure):
                _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Counters), ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]

            class Account(ctypes.Structure):
                _fields_ = [("TotalUserTime", ctypes.c_int64), ("TotalKernelTime", ctypes.c_int64),
                            ("ThisPeriodTotalUserTime", ctypes.c_int64), ("ThisPeriodTotalKernelTime", ctypes.c_int64),
                            ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
                            ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD)]

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateJobObjectW.restype = wintypes.HANDLE
            kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
            kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
            kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID]
            kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            job = kernel.CreateJobObjectW(None, None)
            info = Extended()
            info.BasicLimitInformation.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: this launcher's end ends it
            if not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) \
                    or not kernel.AssignProcessToJobObject(job, int(proc._handle)):
                job = None
        except Exception:
            job = None

    def active():   # processes in the job, or None when it cannot be read
        try:
            acc = Account()
            if kernel.QueryInformationJobObject(job, 1, ctypes.byref(acc), ctypes.sizeof(acc), None):
                return acc.ActiveProcesses
        except Exception:
            pass
        return None

    def there(pg):
        try:
            os.killpg(pg, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True

    def end_group():
        if nt:
            if job is not None:
                n = active()
                if n == 0:
                    return "none"
                kernel.TerminateJobObject(job, 1)
                for _ in range(50):
                    if active() == 0:
                        return "ended" if n else "unknown"
                    time.sleep(0.1)
                return "left" if active() else "unknown"
            if proc.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=60)
            return "unknown"
        pg = proc.pid
        proc.poll()   # a leader that ended and was not reaped still counts as one of the group
        if not there(pg):
            return "none"
        for sig, wait in ((signal.SIGTERM, 2.0), (signal.SIGKILL, 3.0)):
            try:
                os.killpg(pg, sig)
            except ProcessLookupError:
                return "ended"
            end = time.time() + wait
            while time.time() < end:
                proc.poll()
                if not there(pg):
                    return "ended"
                time.sleep(0.05)
        return "left"

    how, rc = "done", 0
    try:
        try:
            if got:
                raise Stop()
            rc = proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            how, rc = "bound", 124
    except Stop:
        how, rc = "signal", 128 + got[0]
    for s in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), signal.SIG_IGN)   # the group is ended whatever comes next
    group = end_group()
    if how == "done":
        proc.wait()
        rc = proc.returncode if proc.returncode >= 0 else 128 - proc.returncode
    with open(statp, "w", encoding="utf-8") as f:
        f.write("how=%s\ngroup=%s\n" % (how, group))
    sys.exit(rc)
elif cmd == "swap":   # FILE OLD NEW: the one line OLD of FILE becomes NEW (exit 3 unless OLD is there exactly once)
    with open(sys.argv[2], encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    if lines.count(sys.argv[3]) != 1:
        sys.exit(3)
    lines[lines.index(sys.argv[3])] = sys.argv[4]
    with open(sys.argv[2], "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))
elif cmd == "sametext":   # BLOB FILE: when they differ only in CRLF for LF, BLOB becomes the bytes of FILE (exit 3 otherwise)
    with open(sys.argv[2], "rb") as f:
        blob = f.read()
    with open(sys.argv[3], "rb") as f:
        checkout = f.read()
    if blob.replace(b"\r\n", b"\n") != checkout.replace(b"\r\n", b"\n"):
        sys.exit(3)
    with open(sys.argv[2], "wb") as f:
        f.write(checkout)
elif cmd == "lacks":   # FILE KIT: exit 0 when FILE has all of the kit's KIT, 3 when something is missing, 4 when a guard hook is
    # The file on disk is read for this question only: nothing of it is printed or written.
    def entries(data):
        for event, groups in (data.get("hooks") or {}).items():
            for g in groups:
                for h in g.get("hooks", [g]):
                    yield event, g.get("matcher") or "*", h.get("command") or ""
    def covers(mine, kits):
        return mine in ("*", ".*") or set(kits.split("|")) <= set(mine.split("|"))
    def has(mine, kits):
        if isinstance(kits, dict):
            return isinstance(mine, dict) and all(k in mine and has(mine[k], v) for k, v in kits.items())
        return all(x in mine for x in kits) if isinstance(kits, list) and isinstance(mine, list) else mine == kits
    try:
        with open(sys.argv[2], encoding="utf-8-sig") as f:
            mine = json.loads(f.read(1048577))
        with open(sys.argv[3], encoding="utf-8") as f:
            kits = json.load(f)
        there = list(entries(mine))
        guards = [e for e in entries(kits) if "/.uak/bin/guard" in e[2] or " .uak/bin/guard" in e[2]]
        if not all(any(e == g[0] and c == g[2] and covers(m, g[1]) for e, m, c in there) for g in guards):
            sys.exit(4)
        if "permissions" in kits:   # Claude Code's settings: only what the merge above adds
            kits = {"hooks": kits["hooks"], "permissions": {k: kits["permissions"].get(k, []) for k in ("deny", "ask")}}
            if "attribution" not in mine:
                sys.exit(3)
        sys.exit(0 if has(mine, kits) else 3)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        sys.exit(4)   # not a file the harness reads hooks from
elif cmd == "listed":   # ROOT LIST: the listed paths that are regular files now
    for rel in listed(sys.argv[3]):
        if not secret_name(os.fsencode(rel)) and regular(sys.argv[2], rel):
            print(rel)
PYEOF
ad_pyrun() { "$ad_py" -I "$ad_work/ad.py" "$@"; }

# 1. What the project is, read by the reader that runs nothing of it; every refusal before anything is written. This
# reading of the target gives what its Git holds (layout, commits, uncommitted changes, hooks, remote); what its files
# hold is read in the clone of HEAD below, where no file of an earlier, stopped adoption can be (step 2).
"$ad_py" -I "$ad_lib/adopt_read.py" "$tp" > "$ad_work/reader.tp.json" 2>/dev/null || ad_refuse "the reader could not read $(ad_clean "$tp"): nothing was written"
# What looks like a test and is no command the kit runs (UAK-496), read before a file of the kit is there.
"$ad_py" -I "$ad_lib/adopt_read.py" --unjudged "$tp" > "$ad_work/unjudged.json" 2>/dev/null || printf '{"found":null}\n' > "$ad_work/unjudged.json"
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

# 2. The journal of a stopped adoption is evidence, never truth (review of UAK-335, round 2: the team's own file at a
# path the kit wanted, or a line written by hand, became "the kit's" and the next update replaced it). A line counts
# only when it holds the sha256 of the bytes the kit wrote, the file there now has exactly those bytes, the path is
# plainly relative, inside the project, in no .git and reached with no link; and (step 4) only when this run places
# that path with those very bytes, or writes the file from its own reading (GENERATED). Anything else at a listed path
# is the team's file: never listed, never hashed as the kit's, never replaced; the kit's version of it is a proposal.
# .uak/adopt/installed.sha and .uak/installed-files.txt (an update's "ours") are read the same way, and are the team's
# files too (review of UAK-335, round 3: a line added by hand for .gitignore and AGENTS.md made an update replace both).
# So a record's line is the kit's only for a path in the closed set the kit makes as files of its own (from the kit
# package: ad.py setkit), never one of ad_edits, the files the kit only edits or proposes (the same list is copied into
# the clone below, so the two cannot drift); with the path checks and the sha above. A team that writes the kit's own
# path and its own sha into both records (a skill of the kit's replaced, then claimed as the kit's) is taken at its
# word: that file is the kit's and an update replaces it. "mine" below: SHA<TAB>PATH of the kit's own files.
GENERATED=".uak/PROJECT.md .uak/MAP.md .uak/OWNERS.md .uak/ADOPTION.md .uak/adopt/proposed.patch .uak/ADOPTED .uak/bin/smoke-project .uak/bin/.smoke-project.provenance"
ad_edits=".gitignore .gitattributes AGENTS.md CLAUDE.md GEMINI.md .claude/CLAUDE.md .claude/settings.json .mcp.json .codex/config.toml
  .codex/hooks.json .cursor/hooks.json .cursor/mcp.json .cursor/rules/uak.mdc .gemini/settings.json .github/pull_request_template.md
  .github/workflows/uak.yml .githooks/pre-commit"
# shellcheck disable=SC2086
ad_editcsv=$(printf '%s,' $ad_edits) ad_gen=$(printf '%s,' $GENERATED)
: > "$ad_work/mine"; : > "$ad_work/record"; : > "$ad_work/quiet"; : > "$ad_work/ours"; ad_jbad=0 ad_jchanged=0
if [ "$ad_resume" = yes ]; then
  ad_pyrun journal "$tp" "$tp/.uak/ADOPTING" "$ad_kit" "$ad_editcsv" "$ad_gen" > "$ad_work/journal.all" ||
    ad_refuse "the journal .uak/ADOPTING could not be read: nothing was written"
  # The stopped run's files, the edited ones included: what the reading leaves out and step 4 checks, and what this run
  # may write again with the same bytes. An edited file is never listed as the kit's (step 9).
  sed -n 's/^ok\t//p; s/^edit\t//p' "$ad_work/journal.all" > "$ad_work/mine"
  ad_jbad=$(grep -c '^bad' "$ad_work/journal.all"); ad_jchanged=$(grep -c '^changed' "$ad_work/journal.all")
elif [ "$ad_update" = yes ]; then
  ad_pyrun ours "$tp" "$tp/.uak/installed-files.txt" "$tp/.uak/adopt/installed.sha" "$ad_kit" "$ad_editcsv" "$ad_gen" > "$ad_work/ours" ||
    ad_refuse ".uak/installed-files.txt could not be read: nothing was written"
  sed -n 's/^ok\t//p' "$ad_work/ours" > "$ad_work/mine"
  # shellcheck disable=SC2086
  printf '%s\n' $ad_edits > "$ad_work/quiet"
fi
ad_mine() { cut -f2- "$ad_work/mine" | grep -qxF -- "$1"; }
# UAK-470: neither an index entry nor the dirty check proves what HEAD contains (assume-unchanged, skip-worktree).
# Read the pinned blob without filters. Both the diff and any merge that copies team lines use this snapshot.
# core.autocrlf (on by default in Git for Windows) checks a text file out with CRLF. The bytes are compared here, no
# filter runs, and the snapshot keeps the checkout's line endings: the patch has to apply to that file.
ad_original() {
  ad_git -C "$ad_c" cat-file blob "$ad_sha:$1" > "$2" 2>/dev/null || return 1
  cmp -s "$2" "$tp/$1" || ad_pyrun sametext "$2" "$tp/$1" 2>/dev/null
}
ad_reg() { [ -f "$tp/$1" ] && [ ! -L "$tp/$1" ] && ! ad_mine "$1" && ad_original "$1" "$ad_work/gen/team"; }

# 3. The CI step: the kit's workflow without the product checks (the team's CI runs those) and the secret scan. Every
# GIT_* variable is already gone; the output is a physical path of this run's own folder. It reads the project only.
ad_ci=0
bash "$ad_lib/adopt_ci.sh" "$tp" "$ad_work/wf/uak.yml" > "$ad_work/ci.json" 2> "$ad_work/ci.err" < /dev/null || ad_ci=$?

ad_sha=$(ad_git -C "$tp" rev-parse --verify -q 'HEAD^{commit}' 2>/dev/null) || ad_refuse "HEAD of $(ad_clean "$tp") cannot be read: nothing was written"
ad_c=$ad_work/clone
ad_snap() { # ad_snap DIR: "F crc size path" per file, "L path" per link, .git left out
  (cd "$1" && { find . -path ./.git -prune -o -type f ! -name "*$ad_nl*" -exec cksum {} + | sed 's/^/F /'
                find . -path ./.git -prune -o -type l ! -name "*$ad_nl*" -print | sed 's/^/L /'; } | LC_ALL=C sort)
}
ad_path() { sed -e 's/^F [0-9]* [0-9]* \.\///' -e 's/^L \.\///'; }
ad_has() { case ",$ad_harness," in *",$1,"*) return 0;; *) return 1;; esac; }
# Tabs are legal in package names. Separate the two internal fields with US instead.
ad_sep=$(printf '\037')
ad_want() { printf '%s%s%s\n' "$1" "$ad_sep" "$2" >> "$ad_work/want"; }
# A pass: HEAD cloned, the plain installer there, what the project should get. A resumed run whose journal names a file
# step 4 does not trust makes the pass again with that file left to the project, so the reader and the installer see it
# (it matters for the files the installer merges with the project's: a hand-written .gitignore line, review round 2).
ad_pass=0
while :; do
ad_pass=$((ad_pass + 1))
rm -rf "${ad_c:?}" "${ad_work:?}/gen"; mkdir -p "$ad_work/gen" || exit 2
# HEAD in a temporary clone, the plain installer there.
if ! ad_git clone -q --local --no-checkout --template="$ad_work/tpl" -- "$tp" "$ad_c" > "$ad_work/git.err" 2>&1 ||
   ! ad_git -C "$ad_c" -c advice.detachedHead=false checkout -q --detach "$ad_sha" >> "$ad_work/git.err" 2>&1; then
  ad_say "adopt: HEAD of $(ad_clean "$tp") could not be cloned into a temporary folder ($(tr '\n' ' ' < "$ad_work/git.err" | cut -c1-200)): nothing was written" >&2
  exit 1
fi
# A link the repository tracks is not kept in the clone: the plain installer follows links, and one there (.claude -> a
# folder of the user's) would take its writes out of the clone. The project's own link at that path is said below.
(cd "$ad_c" && find . -path ./.git -prune -o -type l -exec rm -f {} +) || exit 1
# A resumed adoption: what the stopped run placed, with its bytes still the kit's, is not the project's, even once
# committed (paths checked plainly relative above: they stay inside the clone).
cut -f2- "$ad_work/mine" | LC_ALL=C sort -u > "$ad_work/journal.s"
[ "$ad_resume" = no ] || while IFS= read -r ad_n; do rm -f "${ad_c:?}/${ad_n:?}"; done < "$ad_work/journal.s"
# A file of the project where the kit makes a folder (.claude, .codex, .github/workflows as files): not in the clone,
# so the plain installer can make the folder there; the project's own file at that path is said below.
(cd "$ad_kit" && find . -type d ! -name "*$ad_nl*" -print) | sed 's|^\./||' | while IFS= read -r ad_n; do
  case "$ad_n" in .|.uak|.uak/*) continue;; esac
  if [ -e "$ad_c/$ad_n" ] && [ ! -d "$ad_c/$ad_n" ]; then rm -f "${ad_c:?}/${ad_n:?}"; fi
done
# The project's own versions of the files the installer edits or checks (an untracked .claude/settings.json, a CRLF
# checkout): the installer then judges what the project has, not what HEAD has.
# shellcheck disable=SC2086
printf '%s\n' $ad_edits > "$ad_work/copyin"
if [ "$ad_update" = yes ]; then
  ad_pyrun listed "$tp" "$tp/.uak/installed-files.txt" >> "$ad_work/copyin"
  # The project's .uak whole (no link or special file in it: refused above), so the plain update judges its own files.
  { (cd "$tp" && tar -cf "$ad_work/uak.tar" .uak) && (cd "$ad_c" && tar -xf "$ad_work/uak.tar"); } ||
    ad_refuse "the project's .uak could not be copied into the temporary clone: nothing was written"
fi
LC_ALL=C sort -u "$ad_work/copyin" | LC_ALL=C comm -23 - "$ad_work/journal.s" > "$ad_work/copyin.s"
ad_pyrun listed "$tp" "$ad_work/copyin.s" > "$ad_work/copyin.ok"
while IFS= read -r ad_n; do
  if [ -d "$ad_c/$ad_n" ] || [ -L "$ad_c/$ad_n" ]; then continue; fi
  case "$ad_n" in
    .gitignore|.gitattributes)
      # The installer appends its rules. Start with an empty file for a private target, so we can show only kit lines.
      if ! ad_original "$ad_n" "$ad_c/$ad_n"; then
        : > "$ad_c/$ad_n" && : > "$ad_work/gen/$ad_n.empty" || ad_refuse "could not prepare the kit's rules"
      fi;;
    *) mkdir -p "$ad_c/$(dirname "$ad_n")" 2>/dev/null && cp "$tp/$ad_n" "$ad_c/$ad_n" 2>/dev/null || true;;
  esac
done < "$ad_work/copyin.ok"
# What the project's files hold, read in the clone (HEAD, and the project's own versions of the files above): the
# same reading for a first run and for a resumed one, whatever the stopped run placed in the target.
"$ad_py" -I "$ad_lib/adopt_read.py" "$ad_c" > "$ad_work/reader.clone.json" 2>/dev/null ||
  ad_refuse "the reader could not read the temporary clone of $(ad_clean "$tp"): nothing was written"
ad_pyrun merge "$ad_work/reader.tp.json" "$ad_work/reader.clone.json" "$ad_work/reader.json" &&
  ad_pyrun decide "$ad_work/reader.json" "$ad_work/reader.run.json" "$ad_resume" > "$ad_work/facts.txt" ||
  ad_refuse "the reader's answer could not be read: nothing was written"
ad_snap "$ad_c" > "$ad_work/snap.before"
ad_mode=; [ "$ad_update" = no ] || ad_mode=--update
if ! (cd "$ad_work" && UAK_ADOPT_INNER=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_TERMINAL_PROMPT=0 \
      bash "$ad_installer" --mode marathon $ad_mode ${ad_opts[@]+"${ad_opts[@]}"} "$ad_c") < /dev/null > "$ad_work/install.out" 2>&1; then
  ad_say "adopt: the installer failed in the temporary clone, so nothing was written to $(ad_clean "$tp"). Its last lines:" >&2
  tail -n 5 "$ad_work/install.out" | tr '\001-\011\013-\037\177' '?' >&2
  exit 1
fi
ad_snap "$ad_c" > "$ad_work/snap.after"
LC_ALL=C comm -13 "$ad_work/snap.before" "$ad_work/snap.after" | grep '^F ' | ad_path | LC_ALL=C sort -u > "$ad_work/changed"
ad_path < "$ad_work/snap.before" | LC_ALL=C sort -u > "$ad_work/names.before"
ad_path < "$ad_work/snap.after" | LC_ALL=C sort -u > "$ad_work/names.after"
LC_ALL=C comm -23 "$ad_work/names.before" "$ad_work/names.after" > "$ad_work/deleted"

# 4. What the project should get: PATH<TAB>SOURCE (the kit's bytes) per line.
: > "$ad_work/want"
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
# The kit's own rules there (an AGENTS.md adoption made where there was none: never the kit's file after it) are offered
# as the kit's version, a proposal when the kit's rules change; any other AGENTS.md gets the pointer line proposed.
if ad_reg AGENTS.md && ! cmp -s "$ad_kit/AGENTS.md" "$ad_work/gen/team" && ! cmp -s "$tp/.uak/AGENTS.kit.md" "$ad_work/gen/team"; then
  if ! grep -qF '.uak/AGENTS.kit.md' "$ad_work/gen/team"; then
    cat "$ad_work/gen/team" > "$ad_work/gen/AGENTS.md"
    [ ! -s "$ad_work/gen/AGENTS.md" ] || [ -z "$(tail -c 1 "$ad_work/gen/AGENTS.md")" ] || printf '\n' >> "$ad_work/gen/AGENTS.md"
    printf '\n%s\n' 'The UPIIXIA Agentic Kit is installed here: read and follow .uak/AGENTS.kit.md (its rules for every agent).' >> "$ad_work/gen/AGENTS.md"
    ad_want AGENTS.md "$ad_work/gen/AGENTS.md"
  fi
else ad_want AGENTS.md "$ad_kit/AGENTS.md"; fi
if ad_has claude; then
  tr -d '\r' < "$ad_kit/CLAUDE.md" | sed 's|^@AGENTS.md$|@../.uak/AGENTS.kit.md|' > "$ad_work/gen/CLAUDE.md"
  # The kit's very bytes there (a stopped adoption's, its journal removed): offered as the kit's file, so step 5 says it
  # is kept and not listed.
  if ad_reg .claude/CLAUDE.md && ! cmp -s "$ad_work/gen/CLAUDE.md" "$ad_work/gen/team"; then
    if ! grep -qxF '@../.uak/AGENTS.kit.md' "$ad_work/gen/team"; then
      mkdir -p "$ad_work/gen/claude"; cat "$ad_work/gen/team" > "$ad_work/gen/claude/CLAUDE.md"
      [ ! -s "$ad_work/gen/claude/CLAUDE.md" ] || [ -z "$(tail -c 1 "$ad_work/gen/claude/CLAUDE.md")" ] || printf '\n' >> "$ad_work/gen/claude/CLAUDE.md"
      printf '\n%s\n' '@../.uak/AGENTS.kit.md' >> "$ad_work/gen/claude/CLAUDE.md"
      ad_want .claude/CLAUDE.md "$ad_work/gen/claude/CLAUDE.md"
    fi
  else
    ad_want .claude/CLAUDE.md "$ad_work/gen/CLAUDE.md"
  fi
fi
tr -d '\r' < "$ad_kit/.uak/settings/settings.marathon.json" > "$ad_work/gen/settings.json"
ad_settings=
if ad_reg .claude/settings.json && ! cmp -s "$ad_work/gen/settings.json" "$ad_work/gen/team"; then
  if ad_pyrun settings "$ad_work/gen/team" "$ad_work/gen/settings.json" "$ad_work/gen/settings.merged.json"; then
    cmp -s "$ad_work/gen/settings.merged.json" "$ad_work/gen/team" || ad_want .claude/settings.json "$ad_work/gen/settings.merged.json"
  else ad_settings=unmergeable; fi
else ad_want .claude/settings.json "$ad_work/gen/settings.json"; fi
[ ! -f "$ad_work/wf/uak.yml" ] || ad_want .github/workflows/uak.yml "$ad_work/wf/uak.yml"
LC_ALL=C sort -t "$ad_sep" -k1,1 -u "$ad_work/want" > "$ad_work/want.s"
# The same list for Python, which reads the sources' paths from the file: on Windows a native python.exe does not know
# Git Bash's /tmp/... (Git Bash converts the paths it hands a program as arguments, never those in a file).
if command -v cygpath > /dev/null 2>&1 && [ -s "$ad_work/want.s" ]; then
  cut -d "$ad_sep" -f1 "$ad_work/want.s" > "$ad_work/want.rel"
  cut -d "$ad_sep" -f2- "$ad_work/want.s" | cygpath -m -f - > "$ad_work/want.src" || ad_refuse "the kit's file list could not be read: nothing was written"
  paste -d "$ad_sep" "$ad_work/want.rel" "$ad_work/want.src" > "$ad_work/want.py"
else cp "$ad_work/want.s" "$ad_work/want.py"; fi
[ "$ad_resume" = yes ] || break
# The journal's lines checked against what this pass places: a path it does not place with those bytes is not the kit's.
# shellcheck disable=SC2086
ad_pyrun trust "$ad_work/mine" "$ad_work/want.py" $GENERATED > "$ad_work/trust" || ad_refuse "the journal could not be checked: nothing was written"
sed -n 's/^ok\t//p' "$ad_work/trust" > "$ad_work/mine.next"
ad_jbad=$((ad_jbad + $(grep -c '^bad' "$ad_work/trust")))
if cmp -s "$ad_work/mine.next" "$ad_work/mine" || [ "$ad_pass" -ge 3 ]; then mv "$ad_work/mine.next" "$ad_work/mine"; break; fi
mv "$ad_work/mine.next" "$ad_work/mine"
done
[ -f "$ad_work/wf/uak.yml" ] ||
  ad_say "  ! the kit's workflow was not written: the CI step could not make it ($(head -n 1 "$ad_work/ci.err" | tr '\001-\037\177' '?' | cut -c1-200))"
[ "$ad_jbad" = 0 ] || ad_say "  ! $ad_jbad line(s) of .uak/ADOPTING were ignored: they record no sha256, or name a path that is absolute, has a .. part, is in .git, goes through a link or out of the project, or a file this kit does not place with those bytes (the journal is evidence, never proof): no file they name was taken for the kit's or changed"
[ "$ad_jchanged" = 0 ] || ad_say "  ~ $ad_jchanged file(s) the stopped adoption placed hold other bytes now: they are yours (kept and not listed as the kit's; where the kit has a version of its own, it is a proposal)"

# Read the original ignore rules before the installer can place a .gitignore.
ad_git -C "$tp" ls-files --others --exclude-standard -z > "$ad_work/untracked" 2>/dev/null ||
  ad_refuse "untracked names could not be listed: nothing was written"
# Keep publication evidence out of mine: it must never permit overwriting the team's files.
sed -n 's/^publish	//p' "$ad_work/ours" >> "$ad_work/record"
cat "$ad_work/mine" "$ad_work/record" > "$ad_work/placed.before"
ad_hooks=$(ad_f hooks)
if [ "$ad_update" = yes ] && [ "$(ad_f hpname)" = .uak/githooks ]; then ad_hooks=none; fi
ad_pyrun warnings "$ad_work/untracked" "$ad_work/placed.before" "$ad_hooks" > "$ad_work/warnings" ||
  ad_refuse "untracked names could not be checked: nothing was written"

# 5. The project is written from here on. .uak/ADOPTING first: it says an adoption is under way and lists what it placed.
ad_stop() { ad_say "adopt: stopped: $1. Nothing of the team's was changed$ad_but; run the same command again to finish the adoption." >&2; exit 1; }
ad_failat() { [ "${UAK_ADOPT_FAIL_AT:-}" != "$1" ] || ad_stop "UAK_ADOPT_FAIL_AT=$1"; }   # the tests' interruption after a step
if [ "$ad_update" = no ] && [ "$ad_resume" = no ]; then
  [ -d "$tp/.uak" ] || mkdir -p "$tp/.uak" || ad_stop "the folder .uak could not be made"
  (set -C; printf '# adoption under way (UAK-335); run the same install.sh --adopt again to finish. Files placed:\n' > "$tp/.uak/ADOPTING") 2>/dev/null ||
    ad_stop ".uak/ADOPTING could not be written"
fi
# The journal line of a file this run just wrote (after the file: a cut between the two only makes the kit forget it).
ad_jadd() { _j=-; [ "$ad_update" = yes ] || _j=$tp/.uak/ADOPTING; ad_pyrun jadd "$_j" "$ad_work/record" "$1" "$2"; }
ad_guard_of() { case "$1" in .claude/settings.json|.claude) printf 'Claude Code';; .codex/hooks.json|.codex) printf 'Codex';;
  .cursor/hooks.json|.cursor) printf 'Cursor';; .gemini/settings.json|.gemini) printf 'Gemini CLI';; esac; }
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
# What is the kit's so far: the journal's trusted lines (a resumed run) or installed.sha's (an update), each with the sha
# the kit recorded; every file written below adds its own line, and step 9 keeps only those whose bytes are still those.
cat "$ad_work/mine" >> "$ad_work/record"
# --update: the engine folders are the kit's whole (the plain update saved the project's changes under .uak/local-patches).
if [ "$ad_update" = yes ]; then
  for ad_n in bin docs modes templates settings stacks; do
    [ -d "$ad_c/.uak/$ad_n" ] || continue
    (cd "$ad_c/.uak" && tar -cf "$ad_work/part.tar" "$ad_n") || ad_stop "the kit's .uak/$ad_n could not be read"
    rm -rf "${tp:?}/.uak/${ad_n:?}"
    (cd "$tp/.uak" && tar -xf "$ad_work/part.tar") || ad_stop ".uak/$ad_n could not be written"
  done
  ad_pyrun hashdir "$ad_c" .uak/bin .uak/docs .uak/modes .uak/templates .uak/settings .uak/stacks >> "$ad_work/record"
fi
# Every file the project should get: a new one is written (O_EXCL, never through a link or into a folder that is a link or
# a file: said once), then its journal line with the sha256 of its bytes; one of the kit's own (its bytes still the ones
# recorded) is replaced; any other file there is the team's: its kit version becomes a proposal. Python, one process.
: > "$ad_work/stop"; ad_tab=$(printf '\t')
ad_j=-; [ "$ad_update" = yes ] || ad_j=$tp/.uak/ADOPTING
ad_pyrun place "$tp" "$ad_work/want.py" "$ad_work/mine" "$ad_j" "$ad_work/record" "$ad_work/props" "$ad_work/stop" "$ad_work/quiet" ||
  ad_stop "$(if [ -s "$ad_work/stop" ]; then cat "$ad_work/stop"; else printf 'the files could not be placed'; fi)"
if [ "$ad_settings" = unmergeable ]; then
  ad_say "  ! .claude/settings.json is yours and is not a JSON object the kit can merge into, so nothing was proposed for it and the kit's guard is NOT active in Claude Code: add the hooks of .uak/settings/settings.marathon.json to it by hand"
fi

# 6. Only published bytes may supply diff context or removed lines. Name a private conflict in the report and on
# the terminal, never in props.facts: every entry there promises that git apply can merge the proposed change.
ad_manual() {
  local name="$1" version= guard= rule= missing= lacks=0 kitfile="$ad_kit/$1"
  case "$name" in -*|*..*|*[!a-zA-Z0-9._/\ -]*) name='[unusual file name withheld]';; esac
  [ "${#name}" -le 200 ] || name='[unusual file name withheld]'
  case "$name" in
    .gitignore|.gitattributes)
      if [ -f "$ad_work/gen/$name.empty" ]; then
        while IFS= read -r rule; do
          case "$rule" in ''|'#'*) continue;; esac
          tr -d '\r' < "$tp/$name" 2>/dev/null | grep -xF -- "$rule" > /dev/null || missing="$missing      $rule$ad_nl"
        done < "$ad_c/$name"
        [ -n "$missing" ] || return 0
      fi
      printf -- '- %s is yours. Merge the missing rules from install.sh by hand.\n%s' "$name" "$missing"
      return;;
    AGENTS.md) version=.uak/AGENTS.kit.md
      if grep -qF "$version" "$tp/$name" 2>/dev/null; then return 0; fi;;
    .claude/CLAUDE.md) version='@../.uak/AGENTS.kit.md'
      if tr -d '\r' < "$tp/$name" 2>/dev/null | grep -xF "$version" > /dev/null; then return 0; fi;;
    .claude/settings.json) version=.uak/settings/settings.marathon.json; kitfile=$ad_work/gen/settings.json;;
    .codex/config.toml) version=.uak/settings/codex.marathon.toml;;
    .claude/skills/*|.agents/skills/*) version="kit/.uak/skills/${name#*/skills/}";;
    *) version="kit/$name";;
  esac
  guard=$(ad_guard_of "$name")
  if [ -n "$guard" ]; then
    ad_pyrun lacks "$tp/$name" "$kitfile" 2>/dev/null || lacks=$?
    case "$lacks" in 0) return 0;; 3) guard=;; esac
  fi
  printf -- "- %s is yours. Merge the kit's version from %s by hand.%s\n" "$name" "$version" \
    "${guard:+ The guard is NOT active in $guard until you merge its hooks.}"
}
mkdir -p "$ad_work/pt/a" "$ad_work/pt/b" "$ad_work/pt/chk"
: > "$ad_work/patch"; : > "$ad_work/props.facts"
while IFS="$ad_tab" read -r ad_p ad_s; do
  mkdir -p "$ad_work/pt/a/$(dirname "$ad_p")" "$ad_work/pt/b/$(dirname "$ad_p")" "$ad_work/pt/chk/$(dirname "$ad_p")"
  if [ -z "$ad_s" ] || ! ad_original "$ad_p" "$ad_work/pt/a/$ad_p"; then
    ad_manual "$ad_p" >> "$ad_work/warnings" || ad_stop "a manual merge could not be recorded"
    continue
  fi
  cp "$ad_work/pt/a/$ad_p" "$ad_work/pt/chk/$ad_p" && cat "$ad_s" > "$ad_work/pt/b/$ad_p" || continue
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
# An update with no proposals must also retire an obsolete patch the kit still owns, including a pre-470 patch.
if [ -s "$ad_work/patch" ] || ad_mine .uak/adopt/proposed.patch; then
  if [ -s "$ad_work/patch" ] && ! (cd "$ad_work/pt/chk" && GIT_CEILING_DIRECTORIES=$ad_work ad_git apply --check --whitespace=nowarn "$ad_work/patch") > /dev/null 2>&1; then
    ad_say "  ! the proposals could not be checked to apply on your files as they are: read .uak/adopt/proposed.patch before applying it"
  fi
  if [ -L "$tp/.uak/adopt" ] || { [ -e "$tp/.uak/adopt" ] && [ ! -d "$tp/.uak/adopt" ]; }; then ad_stop ".uak/adopt is not a folder"; fi
  mkdir -p "$tp/.uak/adopt" || ad_stop ".uak/adopt could not be made"
  if [ ! -e "$tp/.uak/adopt/proposed.patch" ] && [ ! -L "$tp/.uak/adopt/proposed.patch" ]; then
    ad_new "$ad_work/patch" .uak/adopt/proposed.patch || ad_stop ".uak/adopt/proposed.patch could not be written"
    ad_jadd .uak/adopt/proposed.patch "$ad_work/patch"
  elif ad_mine .uak/adopt/proposed.patch; then
    if ! cmp -s "$ad_work/patch" "$tp/.uak/adopt/proposed.patch"; then
      ad_replace "$ad_work/patch" .uak/adopt/proposed.patch || ad_stop ".uak/adopt/proposed.patch could not be written"
      ad_jadd .uak/adopt/proposed.patch "$ad_work/patch"
    fi
  else
    ad_say "  ! .uak/adopt/proposed.patch is there and this adoption did not place it (or it was changed since): kept, not written; move it aside and run again for the proposals"
  fi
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
    # Where the team's hooks are: the folder its core.hooksPath names (the reader names one outside the project only so,
    # and gives no name for a value it hides).
    ad_hp=$(ad_f hpname) ad_where="the git hooks folder" ad_not= ad_set=
    if [ -n "$(ad_f hookspath)" ]; then
      case "$ad_hp" in
        "(outside the project)") ad_set="core.hooksPath is set to a folder outside the project"; ad_where="that folder";;
        '') ad_set="core.hooksPath is set (its value is one the reader does not show)"; ad_where="the folder it names";;
        *) ad_set="core.hooksPath is set to $ad_hp"; ad_where=$ad_hp;;
      esac
      ad_not="; the kit's hooks are NOT installed in $ad_where"
    fi
    ad_why=$(ad_f manager); [ -z "$ad_why" ] || ad_why="$ad_why manages them"
    [ -z "$ad_set" ] || ad_why="${ad_why:+$ad_why; }$ad_set"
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

# The adapter and its provenance (init-smoke writes them during the check) are recorded once the check's process group is
# gone, with the sha of the bytes it wrote; at the end of the check or in the trap of an interruption.
ad_smoke_mine=no
ad_smoke_rec() {
  [ "$ad_smoke_mine" = yes ] || return 0
  for _s in .uak/bin/smoke-project .uak/bin/.smoke-project.provenance; do
    if [ -f "$tp/$_s" ] && [ ! -L "$tp/$_s" ]; then ad_jadd "$_s" "$tp/$_s"; fi
  done
  ad_smoke_mine=no
}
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
  ad_smoke_ok=yes
  for ad_n in .uak/bin/smoke-project .uak/bin/.smoke-project.provenance; do
    if { [ -e "$tp/$ad_n" ] || [ -L "$tp/$ad_n" ]; } && ! ad_mine "$ad_n"; then ad_smoke_ok=no; fi
  done
  if [ "$(ad_f runnable)" = 0 ] && [ "$ad_hidden" = 0 ] && [ ! -e "$tp/.uak/bin/smoke-project" ] && [ ! -L "$tp/.uak/bin/smoke-project" ]; then
    # No test command was recognised (UAK-496). The writer says that, and what it saw and did not judge: never that there is none.
    printf '{"command":null,"result":"none"}\n' > "$ad_work/check.json"
  elif [ "$(ad_f runnable)" != 0 ] && [ "$ad_nocheck" = yes ]; then
    ad_unv="UNVERIFIED: not run (\`--no-check\`)"
    ad_say "  ! the project's own check was not run (--no-check): UNVERIFIED, not passed; the gate has no product check until a person runs bash .uak/bin/uak init-smoke --command 'THE COMMAND'"
  elif [ "$(ad_f runnable)" != 0 ] && [ "$ad_smoke_ok" = no ]; then
    # init-smoke would write over them: a file adoption did not place (or one changed since) is never written.
    ad_unv="UNVERIFIED: not run (\`.uak/bin/smoke-project\` is there and adoption did not place it)"
    ad_say "  ! .uak/bin/smoke-project (or its provenance) is there and this adoption did not place it (or it was changed since): kept, and the project's own check was not run: UNVERIFIED, not passed"
  elif [ "$(ad_f runnable)" != 0 ]; then
    ad_smoke_mine=yes
    # The standard names only: LC_* by prefix let any variable named LC_SOMETHING through (review of UAK-335, round 2).
    ad_names=
    for ad_n in $(env | sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' | LC_ALL=C sort -u); do
      case "$(printf '%s' "$ad_n" | tr '[:lower:]' '[:upper:]')" in
        PATH|HOME|USER|LOGNAME|SHELL|LANG|LANGUAGE|LC_ALL|LC_CTYPE|LC_COLLATE|LC_MESSAGES|LC_NUMERIC|LC_TIME|LC_MONETARY|\
        TERM|TZ|TMPDIR|TMP|TEMP|SYSTEMROOT|WINDIR|COMSPEC|PATHEXT|SYSTEMDRIVE|\
        USERPROFILE|APPDATA|LOCALAPPDATA|PROGRAMDATA|JAVA_HOME|GOROOT|GOPATH|CARGO_HOME|RUSTUP_HOME|VIRTUAL_ENV)
          [ -n "${!ad_n+x}" ] || continue
          ad_names="${ad_names:+$ad_names, }$ad_n";;
      esac
    done
    ad_say "  ~ the project's own check: if a test command was recognised for it and its program is on PATH, that command runs now, for at most $ad_bound s (--check-timeout), with a reduced environment: $ad_names and CI=1"
    ad_rc=0
    # The launcher builds the environment itself from these names (env -i with VAR=value words would have Git Bash
    # rewrite every value that looks like a path list when it starts a Windows program).
    ad_bounded "$ad_bound" "$ad_work/check.json" "$ad_work/check.err" "$ad_work/check.status" "$(printf '%s' "$ad_names" | sed 's/, /,/g')" \
      "$BASH" "$ad_lib/adopt_checks.sh" "$tp" "$ad_work/reader.run.json" "${ad_pilot1:--}" "$ad_work/check.err" || ad_rc=$?
    ad_smoke_rec
    sed "s|^adopt_checks: running the project's own test command, it ends when it ends (no time bound here): |adopt_checks: the project's own test command (at most $ad_bound s): |" "$ad_work/check.err" >&2
    ad_how=$(sed -n 's/^how=//p' "$ad_work/check.status" 2>/dev/null | tr -d '\r')
    ad_group=$(sed -n 's/^group=//p' "$ad_work/check.status" 2>/dev/null | tr -d '\r')
    case "$ad_group" in
      left) ad_gs="its process group, but a process of that group was still running after KILL (end it by hand: ps)";;
      unknown) ad_gs="its process group (on Windows its job, or the tree of processes under it when no job could be made: whether one is left could not be checked)";;
      *) ad_gs="its process group (a process that left that group on its own, with setsid, is out of reach and is not claimed)";;
    esac
    if [ "$ad_rc" = 124 ] && [ "$ad_how" = bound ]; then
      : > "$ad_work/check.json"
      ad_unv="UNVERIFIED: its test command did not end within $ad_bound s (\`--check-timeout $ad_bound\`) and was stopped"
      ad_say "  ! the project's own check did not end within $ad_bound s (--check-timeout): it was stopped with $ad_gs; UNVERIFIED, not passed: run the test by hand, then bash .uak/bin/uak init-smoke --command 'THE COMMAND'"
    elif [ "$ad_rc" != 0 ]; then
      ad_say "  ! the project's own check could not be set up (see the line above)"
    fi
    if [ "$ad_how" = done ]; then
      case "$ad_group" in
        ended) ad_say "  ~ the project's test left processes running after it ended (a server, a loop): they were ended with its process group";;
        left) ad_say "  ! the project's test left processes running after it ended: they were ended with $ad_gs";;
        unknown) ad_say "  ~ anything the project's test left running after it ended was ended with its process group, as far as Windows lets it be found (no job: a process whose parent had ended is out of reach; nothing could be checked)";;
      esac
    fi
    ad_n=$(sed -n 's/.*"result": *"\([a-z-]*\)".*/\1/p' "$ad_work/check.json")
    ad_ran="your project's test ran"
    if [ "$ad_n" = missing-tool ] && grep -q '"exit": ' "$ad_work/check.json"; then
      ad_n=red ad_ran="the project's test command was started"   # and its last lines say what was not found (UAK-496)
    fi
    case "$ad_rc:$ad_n" in
      *:kept) ad_say "  ~ .uak/bin/smoke-project was already there: kept, not run";;
      124:*|*:pass|*:red) ad_say "  ~ $ad_ran with a reduced environment ($ad_names and CI=1): no other variable of this shell reached it; it still ran as you, in your home, so the files under your home were readable by it";;
    esac
  fi
  ad_failat check
  ad_pyrun facts "$ad_pilot" "$ad_work/props.facts" "$ad_work/check.json" "$ad_work/ci.json" "$ad_work/facts.json" "$ad_work/unjudged.json" ||
    ad_stop "the facts for the report could not be written"
  # The four files are written in this run's folder, then placed one by one: a new file, or one this adoption placed
  # with its bytes unchanged since (a resumed run writes them again from its own reading); any other file is kept.
  mkdir -p "$ad_work/w4" || exit 1
  "$ad_py" -I "$ad_lib/adopt_write.py" "$ad_work/w4" "$ad_work/reader.json" "$ad_work/facts.json" > /dev/null 2> "$ad_work/write.err" ||
    ad_stop "the writer refused: $(head -n 1 "$ad_work/write.err" | tr '\001-\037\177' '?' | cut -c1-300)"
  if [ -n "$ad_unv" ]; then
    ad_pyrun swap "$ad_work/w4/.uak/ADOPTION.md" "- The project's own check: not run." \
      "- The project's own check: $ad_unv; the gate has no product check until a person runs \`bash .uak/bin/uak init-smoke --command 'THE COMMAND'\`." ||
      ad_stop "the report could not say that the project's own check is UNVERIFIED"
  fi
  # --no-blackbox and --solo, in the PROJECT.md just written (its lines are those of the kit's own template).
  ad_value() { sed "s/^$1\$/$2/" "$ad_work/w4/.uak/PROJECT.md" > "$ad_work/project.new" && cp "$ad_work/project.new" "$ad_work/w4/.uak/PROJECT.md"; }
  [ -z "$ad_box" ] || ad_value 'Blackbox: on' 'Blackbox: off' || ad_stop "--no-blackbox could not be written to .uak/PROJECT.md"
  [ -z "$ad_solo" ] || ad_value 'Review-Mode: gh' 'Review-Mode: claims' || ad_stop "--solo could not be written to .uak/PROJECT.md"
  for ad_n in PROJECT.md MAP.md OWNERS.md ADOPTION.md; do
    if [ ! -e "$tp/.uak/$ad_n" ] && [ ! -L "$tp/.uak/$ad_n" ]; then
      ad_new "$ad_work/w4/.uak/$ad_n" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
      ad_jadd ".uak/$ad_n" "$ad_work/w4/.uak/$ad_n"
    elif ad_mine ".uak/$ad_n"; then
      if ! cmp -s "$ad_work/w4/.uak/$ad_n" "$tp/.uak/$ad_n"; then
        ad_replace "$ad_work/w4/.uak/$ad_n" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
        ad_jadd ".uak/$ad_n" "$ad_work/w4/.uak/$ad_n"
      fi
    else
      ad_say "  ! .uak/$ad_n is there and this adoption did not place it: kept, not written (move it aside and run again for the full report)"
    fi
  done
  ad_failat write
  if [ ! -e "$tp/.uak/ADOPTED" ] && [ ! -L "$tp/.uak/ADOPTED" ]; then
    printf 'Adopted: %s\nKit-Version: %s\n' "$(date +%Y-%m-%d)" "$(tr -d '\r\n ' < "$ad_kit/.uak/VERSION")" > "$ad_work/ADOPTED" &&
      ad_new "$ad_work/ADOPTED" .uak/ADOPTED || ad_stop ".uak/ADOPTED could not be written"
    ad_jadd .uak/ADOPTED "$ad_work/ADOPTED"
  fi
  ad_failat adopted
elif [ -n "$ad_box$ad_solo" ] && [ -f "$tp/.uak/PROJECT.md" ] && ! cmp -s "$ad_c/.uak/PROJECT.md" "$tp/.uak/PROJECT.md"; then
  # The clone's file: the team's, with the values the plain update changed for these options. Written beside it and moved
  # over it, so a full disk leaves the team's file whole. Its mode is kept, but for a read-only file, which its
  # owner can write after --solo (as after a plain update).
  ad_t=$tp/.uak/PROJECT.md.uak-adopt.$$
  if { cp -p "$tp/.uak/PROJECT.md" "$ad_t" && chmod u+w "$ad_t" && cat "$ad_c/.uak/PROJECT.md" > "$ad_t" && mv -f "$ad_t" "$tp/.uak/PROJECT.md"; } 2>/dev/null; then
    ad_but=" but .uak/PROJECT.md (the options given)"
  else rm -f "$ad_t"; fi
fi

# 9. Git decides which of the installed files it ignores. Use its real rules, including nested .gitignore files.
ad_git -C "$tp" ls-files -s -z > "$ad_work/index" 2>/dev/null || ad_stop "Git could not list the project's submodules"
ad_pyrun candidates "$ad_work/record" "$tp" "$ad_work/index" > "$ad_work/candidates" || ad_stop "the installation record could not be read"
# Consult only the effective excludes file setting. Keep filters, hooks and fsmonitor out of the
# isolated Git commands. With the real index, tracked files stay publishable after a new ignore rule.
ad_ignore_opts=()
if IFS= read -r -d '' ad_excludes < <(git -C "$tp" -c core.fsmonitor= config -z --path --get core.excludesFile 2>/dev/null); then
  ad_ignore_opts=(-c "core.excludesFile=$ad_excludes")
fi
ad_rc=0
ad_git -C "$tp" ${ad_ignore_opts[@]+"${ad_ignore_opts[@]}"} check-ignore -z --stdin \
  < "$ad_work/candidates" > "$ad_work/ignored" 2>/dev/null || ad_rc=$?
[ "$ad_rc" -le 1 ] || ad_stop "Git could not check which installed files it ignores"
ad_pyrun final "$tp" "$ad_work/record" "$ad_work/installed-files.txt" "$ad_work/installed.sha" "$ad_kit" "$ad_editcsv" "$ad_gen" \
  "$ad_work/placed.txt" "$ad_work/ignored" "$ad_work/warnings" "$ad_work/ADOPTION.md" "$ad_work/index" ||
  ad_stop "the list of the kit's files could not be made"
if [ -f "$ad_work/ADOPTION.md" ]; then
  ad_replace "$ad_work/ADOPTION.md" .uak/ADOPTION.md || ad_stop ".uak/ADOPTION.md could not be updated"
  ad_jadd .uak/ADOPTION.md "$ad_work/ADOPTION.md"
fi
mkdir -p "$tp/.uak/adopt" || ad_stop ".uak/adopt could not be made"
for ad_n in installed-files.txt adopt/installed.sha adopt/placed.txt; do
  ad_src=$ad_work/${ad_n#adopt/}
  if [ -e "$tp/.uak/$ad_n" ] || [ -L "$tp/.uak/$ad_n" ]; then
    cmp -s "$ad_src" "$tp/.uak/$ad_n" || ad_replace "$ad_src" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"
  else ad_new "$ad_src" ".uak/$ad_n" || ad_stop ".uak/$ad_n could not be written"; fi
done
rm -f "$tp/.uak/ADOPTING"

ad_np=$(wc -l < "$ad_work/props.facts" | tr -d ' ')
ad_say ""
if [ "$ad_update" = yes ]; then
  ad_names() { sed -n '1,10p' "$1" | tr '\001-\011\013-\037\177' '?' | tr '\n' ',' | sed 's/,$//; s/,/, /g'; }
  # Lines of the records not taken (ad.py ours): the files they name were not replaced or listed.
  sed -n 's/^bad\t-\t//p' "$ad_work/ours" > "$ad_work/ours.bad"
  ad_nb=$(wc -l < "$ad_work/ours.bad" | tr -d ' ')
  if [ "$ad_nb" -gt 0 ]; then
    ad_list=$(ad_names "$ad_work/ours.bad"); [ "$ad_nb" -le 10 ] || ad_list="$ad_list and $((ad_nb - 10)) more"
    ad_say "  ! $ad_nb line(s) of .uak/installed-files.txt were not taken as the kit's files: they name a file the kit only edits or proposes, or never makes, a path out of the project or in .git, one reached through a link, or one with no line in .uak/adopt/installed.sha; those files were left as they are (where the kit has a version, it is a proposal): $ad_list"
  fi
  # A file of the kit the team removed since: the update puts it back, as the plain --update does for any project.
  sed -n 's/^gone\t-\t//p' "$ad_work/ours" | while IFS= read -r ad_n; do [ ! -f "$tp/$ad_n" ] || printf '%s\n' "$ad_n"; done > "$ad_work/back"
  ad_nk=$(wc -l < "$ad_work/back" | tr -d ' ')
  if [ "$ad_nk" -gt 0 ]; then
    ad_list=$(ad_names "$ad_work/back"); [ "$ad_nk" -le 10 ] || ad_list="$ad_list and $((ad_nk - 10)) more"
    ad_say "  ~ $ad_nk file(s) of the kit that were removed here are back, as every --update puts the kit's files back (remove them again after it if you do not want them): $ad_list"
  fi
  # "No file of the team was changed" rests on construction: a file is replaced only when "mine" names it, and "mine" holds
  # only lines that passed kit_file (a path the kit makes, plainly inside, no link, the recorded sha). A line the team
  # wrote by hand with the kit's own path and its own sha cannot be told apart from the kit's (see step 2).
  # What the plain update saved under .uak/local-patches (UAK-259) before it put the kit's engine folders back.
  ad_none="file of the team was changed$ad_but"
  ad_lp=$(cut -d "$ad_sep" -f1 "$ad_work/want.s" | sed -n 's|^\.uak/local-patches/\([^/]*\)/.*|\1|p' | LC_ALL=C sort -u | sed -n 1p)
  if [ -n "$ad_lp" ]; then
    ad_lpq=$(ad_clean "$ad_lp")
    if grep -q 'saved them whole in' "$ad_work/install.out"; then
      ad_say "  ! the update could not tell which files of the kit's engine folders (.uak/bin, docs, modes, templates, settings, stacks) you changed, so it saved them whole in .uak/local-patches/$ad_lpq/ before it put the kit's in their place"
    else
      cut -d "$ad_sep" -f1 "$ad_work/want.s" | sed -n "s|^\\.uak/local-patches/$ad_lp/|.uak/|p" > "$ad_work/saved"
      ad_lpn=$(wc -l < "$ad_work/saved" | tr -d ' ')
      ad_list=$(ad_names "$ad_work/saved")
      [ "$ad_lpn" -le 10 ] || ad_list="$ad_list and $((ad_lpn - 10)) more (all in that folder)"
      ad_say "  ! $ad_lpn file(s) of the kit's engine folders (.uak/bin, docs, modes, templates, settings, stacks) were changed or added here: the update put the kit's version in their place and saved yours first in .uak/local-patches/$ad_lpq/: $ad_list"
    fi
    ad_say "Updated the kit in $qt: the files of the kit's engine folders you had changed or added were replaced by the kit's (yours are saved in .uak/local-patches/$ad_lpq/); no other $ad_none; $ad_np proposal(s) in .uak/adopt/proposed.patch."
  else
    ad_say "Updated the kit in $qt: no $ad_none; $ad_np proposal(s) in .uak/adopt/proposed.patch."
  fi
else
  ad_say "Adopted $qt: no file that was there was changed ($(sed -n '/^[^#]/p' "$ad_work/installed-files.txt" | wc -l | tr -d ' ') new files, $ad_np proposal(s))."
  [ ! -f "$tp/.uak/ADOPTION.md" ] || sed -n '1,8p' "$tp/.uak/ADOPTION.md" | sed '/^$/d'
fi
if [ -s "$ad_work/warnings" ]; then
  ad_say "Only you decide"
  cat "$ad_work/warnings"
fi
# The two options, by what the project's file says now. --solo: the plain installer's own line, when it changed the value.
if [ -n "$ad_solo" ]; then
  ad_n=$(. "$ad_kit/.uak/bin/lib/config.sh"; uak_cfg "$tp/.uak/PROJECT.md" Review-Mode)
  if [ "$ad_n" = claims ]; then grep -F ' (--solo: ' "$ad_work/install.out"
  else ad_say "  ! --solo could not change .uak/PROJECT.md: Review-Mode is $(ad_clean "${ad_n:-not set}")"; fi
fi
if [ -n "$ad_box" ]; then
  # Asked of the kit's bin/bb, as the plain installer does; UAK_BLACKBOX is one person's own switch and is left out.
  case "$(cd "$tp" && UAK_BLACKBOX= bash "$ad_kit/.uak/bin/bb" status 2>/dev/null < /dev/null)" in
    "BB: off "*) ad_say "Black box: off.";;
    *) ad_say "Black box: on (what it publishes: .uak/docs/BLACKBOX.md). Turn off: commit 'Blackbox: off' in .uak/PROJECT.md."
      ad_say "--no-blackbox could not change .uak/PROJECT.md, so the black box is still on.";;
  esac
fi
ad_say "Next: cd $qt && bash .uak/bin/uak start"
exit 0
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then adopt_main "$@"; exit "$?"; fi
