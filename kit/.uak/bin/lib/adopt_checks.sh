#!/usr/bin/env bash
# adopt_checks.sh ROOT READER.json [PILOT]: the project's own test command becomes the product smoke. Bash 3.2+.
# Why (v7.1, UAK-337): a project the kit is adopted into has its own tests, but nothing on the install path wrote
# .uak/bin/smoke-project, so the merge gate sent every pull request to the human ("has no .uak/bin/smoke-project") and
# `init-smoke` asked for a web app's boot command. The team's test command is the check; the kit's `init-smoke --command`
# makes it the adapter (the provenance file, the run, the hash) exactly as a person would.
#
# READER.json is UAK-334's reader (adopt_read.py): `tests` (each `command`, `where`, `source`: ci, script or config, in the
# order the reader found them), `modules` (each `path` ending in `/`, `test`) and `tools_missing` (the first word of every
# test command not on PATH) are the keys read here. PILOT is a module folder (`server/`); empty or `-` means no pilot.
#
# The command: with a pilot, the test of the module of that folder (else the `tests` entry whose `where` is that folder,
# else none: a pilot never runs the whole project's test); without one, the first of `tests`, the CI's before the script's
# before the config's. The command runs from ROOT, as the reader gives it.
#
# One JSON line on stdout, for UAK-336's facts (every other word goes to stderr):
#   {"command":"npm test","result":"pass"}                     adapter written, provenance Product-Result: PASS
#   {"command":"…","result":"red","exit":1}                    the command fails on HEAD: adapter written, provenance UNVERIFIED
#   {"command":"…","result":"missing-tool","tool":"pytest"}    the tool was not found where the command looks for it on this
#                                                              machine (by the reader, or by ac_probe below): not run, no adapter. A Python module has
#                                                              "for":"python3" too, the interpreter that does not have it
#   {"command":null,"result":"none","note":"…"}                no test command was recognised: no adapter; the gate checks secrets and syntax only
#   {"command":null,"result":"kept","note":"…"}                a manual .uak/bin/smoke-project exists: left as it is, not run
# Exit 0 when the line is printed; 2 for a wrong call or a file that cannot be read. Nothing is written but the adapter and
# its provenance file, and only through `uak init-smoke`.
# A library when sourced (test_libraries_set_u loads every lib/*.sh): the work runs only when the file is executed.
adopt_checks_main() {
set -u
ac_py=python3
"$ac_py" -c 'import sys' >/dev/null 2>&1 || ac_py=python
ac_usage() { printf '%s\n' 'Usage: adopt_checks.sh ROOT READER.json [PILOT]' >&2; return 2; }
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || { ac_usage; return 2; }
ac_root=$1 ac_reader=$2 ac_pilot=${3:-}
[ -d "$ac_root" ] || { printf 'adopt_checks: %s is not a folder.\n' "$ac_root" >&2; return 2; }
[ -f "$ac_reader" ] || { printf 'adopt_checks: %s is not a file.\n' "$ac_reader" >&2; return 2; }
ac_root=$(CDPATH= cd -- "$ac_root" && pwd) || return 2

# pick: prints the command, then the missing tool (or nothing), one per line; "-" when there is no command.
ac_pick='import json, re, sys
reader, pilot = sys.argv[1], sys.argv[2].strip()
try:
    with open(reader, encoding="utf-8") as f:
        data = json.load(f)
    assert isinstance(data, dict)
except Exception:
    sys.exit(3)
def norm(p):
    return str(p or "").strip().strip("/")
def ok(c):
    return isinstance(c, str) and c.strip() != "" and not any(ord(ch) < 32 or ord(ch) == 127 for ch in c)
dropped = []
def usable(c, origin):
    # A listed command with a line break or control character is never put into a shell string: said, not hidden.
    if ok(c):
        return True
    if isinstance(c, str) and c.strip() != "":
        dropped.append(origin)
    return False
def first_word(seg):
    # The reader'"'"'s own rule (adopt_read.py _first_word): a leading `cd X &&` and `VAR=val ` prefixes do not count.
    bare = seg.strip()
    while True:
        moved = re.sub(r"^cd\s+\S+\s*&&\s*", "", bare)
        moved = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", moved)
        if moved == bare:
            break
        bare = moved
    words = bare.split()
    return words[0] if words else ""
cmd = ""
if pilot not in ("", "-"):
    for m in data.get("modules") or []:
        if isinstance(m, dict) and norm(m.get("path")) == norm(pilot) and usable(m.get("test"), "the module %s" % m.get("path")):
            cmd = m["test"]
            break
    if not cmd:
        for t in data.get("tests") or []:
            if isinstance(t, dict) and norm(t.get("where")) == norm(pilot) and usable(t.get("command"), "%s in %s" % (t.get("source"), t.get("where") or "the root")):
                cmd = t["command"]
                break
else:
    rank = {"ci": 0, "script": 1, "config": 2}
    tests = [t for t in data.get("tests") or [] if isinstance(t, dict) and usable(t.get("command"), "%s in %s" % (t.get("source"), t.get("where") or "the root"))]
    tests.sort(key=lambda t: rank.get(t.get("source"), 3))   # stable: the reader'"'"'s order inside a source
    if tests:
        cmd = tests[0]["command"]
tool = ""
if cmd:
    gone = [x for x in data.get("tools_missing") or [] if isinstance(x, str)]
    for seg in re.split(r"&&|\|\||;|\|", cmd):   # every segment'"'"'s command word, not only the first
        w = first_word(seg)
        if w and w in gone:
            tool = w
            break
print(cmd or "-")
print(tool)
print(dropped[0] if dropped and not cmd else "")'
# probe ROOT COMMAND: what the command needs and this machine does not have, before it runs (UAK-496: `python3 -m pytest`
# with no pytest was called red, for only the first word was looked up). It reads the command, and the package.json script an
# npm, pnpm or yarn command names, and looks each program up; for `python3 -m X` it asks that interpreter whether it finds X.
# It runs nothing of the project, so what make would run is not known (`make -n` runs the lines marked + and $(shell)). It
# prints the name and, for a module, the interpreter, one per line; nothing when all is there OR when it cannot tell (a $,
# an ||, an if, an option it does not know, a step before that may install the rest): the command then runs, as before.
ac_probe='import glob, json, os, re, shlex, shutil, subprocess, sys, tempfile
ROOT = os.path.realpath(sys.argv[1])
class Unknown(Exception):
    pass
BUILTINS = set("echo printf true false test [ exit pwd umask ulimit type command wait".split())
KEYWORDS = set("if then else elif fi for while until do done case esac function select time ! { } [[ . source eval exec export set unset alias "
               "trap read shift return local declare typeset readonly let hash jobs bg fg kill pushd popd dirs shopt enable builtin getopts caller : #".split())
MAKES = set("install i ci add sync setup build bootstrap deps prepare update venv ensurepip make gmake sh bash zsh bundle docker".split())
QUIET = ("-s", "--silent", "-q", "--quiet", "--if-present")
def above(cwd):
    out, at = [], os.path.abspath(cwd)
    while True:
        out.append(os.path.join(at, "node_modules"))
        if os.path.dirname(at) == at:
            return out
        at = os.path.dirname(at)
def look(word, env, bins):
    return shutil.which(word, path=os.pathsep.join(bins + [env.get("PATH", "")]))
def segments(command):
    if "$" in command or "`" in command:
        raise Unknown
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split, lex.commenters = True, ""
    try:
        words = list(lex)
    except ValueError:
        raise Unknown
    out = [[]]
    for w in words:
        if w in ("&&", ";", "|"):
            out.append([])
        elif w and all(c in "();<>&|" for c in w) and not ("<" in w or ">" in w):
            raise Unknown
        else:
            out[-1].append(w)
    return [s for s in out if s]
def assignments(words, env):
    while words and re.match(r"[A-Za-z_][A-Za-z0-9_]*=", words[0]):
        name, _, value = words[0].partition("=")
        if name.upper() in ("PATH", "HOME", "PYTHONHOME", "PYTHONUSERBASE", "PYTHONPLATLIBDIR"):   # they move what is looked up
            raise Unknown
        env[name] = value
        words = words[1:]
    return words
def module(words):
    # (the options before -m, the module), or None when Python is given a file or -c.
    before = []
    while words:
        w = words[0]
        if w in ("-W", "-X"):
            before, words = before + words[:2], words[2:]
        elif re.match(r"-[A-Za-z0-9]", w) and w[1] not in "WX" and "c" not in w.split("m")[0] and "m" in w:
            flags, _, name = w.partition("m")
            name = name or (words[1] if len(words) > 1 else "")
            return before + ([flags] if flags != "-" else []), name
        elif w.startswith("-") and w != "-" and w != "-c":
            before, words = before + [w], words[1:]
        else:
            return None
    return None
def inside(path):
    full = os.path.abspath(path)
    return any(os.path.normcase(p).startswith(os.path.normcase(ROOT) + os.sep) for p in (full, os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full))))
def has_module(python, options, name, cwd, env):
    # Nothing of the project runs: the interpreter is one of the machine, it gets a file of ours (so the folder it is started
    # in is not on its path) and no PYTHONPATH (a sitecustomize.py there would run); the folders the command adds are looked at.
    top = name.split(".")[0]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", top) or not os.path.isabs(python) or inside(os.path.realpath(python)):
        raise Unknown
    places = [cwd] + [os.path.join(cwd, p) for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
    if inside(python):   # a virtual environment in the project: its folder of modules is looked at, and no .pth file of it runs (-S)
        venv = os.path.dirname(os.path.dirname(os.path.abspath(python)))
        with open(os.path.join(venv, "pyvenv.cfg"), encoding="utf-8") as f:
            alone = re.search(r"(?mi)^include-system-site-packages\s*=\s*false\s*$", f.read())
        held = glob.glob(os.path.join(glob.escape(venv), "lib", "python*", "site-packages"))
        if not alone or not held or any(os.path.basename(p) != "distutils-precedence.pth" for h in held for p in glob.glob(os.path.join(glob.escape(h), "*.pth"))):
            raise Unknown
        places, options = places + held, options + ["-S"]
    clean = dict((k, v) for k, v in os.environ.items() if k.upper() != "PYTHONPATH")
    with tempfile.TemporaryDirectory() as t:
        ask = os.path.join(t, "uak_ask_module.py")
        with open(ask, "w") as f:
            f.write("import importlib.machinery as m, importlib.util as u, sys\ntop = sys.argv[1]\n"
                    "sys.exit(None if u.find_spec(top) or m.PathFinder.find_spec(top, sys.argv[2:]) else \"No module named \" + top)\n")
        p = subprocess.run([python] + options + [ask, top] + places, cwd=cwd, env=clean, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, timeout=30)
    return not (p.returncode == 1 and ("No module named " + top) in p.stderr.decode("utf-8", "replace")), top
def package(folder):
    if any(os.path.isfile(os.path.join(os.path.dirname(p), n)) for p in above(folder) for n in (".pnp.cjs", ".pnp.js")):
        raise Unknown   # Yarn without node_modules: it finds the tools by itself
    try:
        with open(os.path.join(folder, "package.json"), encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise Unknown
    if not isinstance(data, dict):
        raise Unknown
    return data
def npx(words, cwd, env):
    while words and words[0] in QUIET + ("-y", "--yes", "--no", "--no-install", "--prefer-offline"):
        words = words[1:]
    m = re.fullmatch(r"((?:@[\w.-]+/)?[\w.-]+)(?:@[^/:]*)?", words[0]) if words else None
    if not m or words[0].startswith("-"):
        raise Unknown
    name, places = m.group(1), above(cwd)
    if look(name, env, [os.path.join(p, ".bin") for p in places]):
        return None
    caches = [env.get("npm_config_cache") or "", os.path.join(os.path.expanduser("~"), ".npm"), os.path.join(env.get("LOCALAPPDATA") or "", "npm-cache")]
    for c in caches:   # what an earlier npx fetched is on this machine
        places += glob.glob(os.path.join(glob.escape(c), "_npx", "*", "node_modules")) if c else []
    if any(os.path.exists(os.path.join(p, *name.split("/"))) or os.path.exists(os.path.join(p, ".bin", name)) for p in places):
        return None
    return name, ""
def scripts(tool, words, cwd, env, depth):
    verb, name, spaces, every = "", "", [], False
    while words:
        w, words = words[0], words[1:]
        option, joined, value = w.partition("=")
        if w == "--":
            break
        if option in ("--prefix", "-C", "--dir", "--cwd", "-w", "--workspace"):
            if not joined:
                if not words:
                    raise Unknown
                value, words = words[0], words[1:]
            if option in ("-w", "--workspace"):
                if tool != "npm":
                    raise Unknown
                spaces.append(value)
            else:
                cwd = os.path.join(cwd, value)
        elif w in ("-ws", "--workspaces"):
            every = True
        elif w in QUIET:
            continue
        elif w.startswith("-"):
            if not verb:
                raise Unknown
        elif not verb:
            verb = w
            if w in ("test", "t", "tst"):
                name = "test"
            elif w not in ("run", "run-script"):
                raise Unknown
        elif not name:
            name = w
    if not name:
        raise Unknown
    folders = [cwd]
    if every or spaces:
        listed = package(cwd).get("workspaces")
        listed = listed.get("packages") if isinstance(listed, dict) else listed
        if not isinstance(listed, list) or not all(isinstance(x, str) for x in listed):
            raise Unknown
        found = [f for x in listed for f in sorted(glob.glob(os.path.join(glob.escape(cwd), x))) if os.path.isfile(os.path.join(f, "package.json"))]
        same = lambda f, s: os.path.normpath(f) == os.path.normpath(os.path.join(cwd, s)) or package(f).get("name") == s
        folders = found if every else [f for f in found if any(same(f, s) for s in spaces)]
        if not folders:
            raise Unknown
    for folder in folders:
        table = package(folder).get("scripts")
        if not isinstance(table, dict) or not isinstance(table.get(name), str):
            raise Unknown
        for key in (["pre" + name] if tool == "npm" else []) + [name]:
            if isinstance(table.get(key), str):
                gone = judge(table[key], folder, dict(env), [os.path.join(p, ".bin") for p in above(folder)], depth + 1)
                if gone:
                    return gone
    return None
def judge(command, cwd, env, bins, depth):
    if depth > 5:
        raise Unknown
    for words in segments(command):
        here = dict(env)
        words = assignments(words, here)
        if not words:
            env = here
            continue
        while words and words[0] in ("env", "cross-env"):
            if not look(words[0], here, bins):
                return words[0], ""
            words = assignments(words[1:], here)
        if not words or words[0] in KEYWORDS or words[0].startswith("-"):
            raise Unknown
        w = words[0]
        if w == "cd":
            cwd = os.path.join(cwd, words[1]) if len(words) == 2 else ""
            if not os.path.isdir(cwd):
                raise Unknown
            continue
        if w in BUILTINS:
            continue
        if "/" in w or os.sep in w:   # a file of the project, not a tool of the machine
            found = os.path.join(cwd, w)
            if not os.path.isfile(found):
                raise Unknown
        else:
            found = look(w, here, bins)
            if not found and re.search(r"[*?\[{~#]", w):   # the shell makes another word of it
                raise Unknown
            if not found:
                return w, ""
        kind = re.split(r"[\\/]", w)[-1]
        gone = None
        if re.fullmatch(r"(python|pypy)[0-9.]*|py", kind):
            asked = module(words[1:])
            if asked:
                there, top = has_module(found, asked[0], asked[1], cwd, here)
                gone = None if there else (top, w)
        elif kind == "npx":
            gone = npx(words[1:], cwd, here)
        elif kind in ("npm", "pnpm", "yarn"):
            gone = scripts(kind, words[1:], cwd, here, depth)
        if gone:
            return gone
        if MAKES & set(words[:4]):
            raise Unknown
    return None
try:
    gone = judge(sys.argv[2], sys.argv[1], dict(os.environ), [], 0)
except (Unknown, OSError, ValueError, subprocess.SubprocessError):
    gone = None
if gone and not any(ord(c) < 32 or ord(c) == 127 for c in gone[0] + gone[1]):
    print(gone[0])
    print(gone[1])'
# emit RESULT COMMAND EXIT_OR_TOOL_OR_NOTE [INTERPRETER]: the one JSON line (escaped by json, never by hand).
ac_emit='import json, sys
result, cmd, extra = sys.argv[1], sys.argv[2], sys.argv[3]
o = {"command": cmd or None, "result": result}
if result == "red":
    o["exit"] = int(extra)
elif result == "missing-tool":
    o["tool"] = extra
    if len(sys.argv) > 4:
        o["for"] = sys.argv[4]
elif extra:
    o["note"] = extra
print(json.dumps(o, ensure_ascii=False))'

ac_out=$("$ac_py" -c "$ac_pick" "$ac_reader" "$ac_pilot") || { printf 'adopt_checks: %s is not a reader answer (a JSON object).\n' "$ac_reader" >&2; return 2; }
ac_cmd=$(printf '%s\n' "$ac_out" | sed -n '1p' | tr -d '\r')
ac_tool=$(printf '%s\n' "$ac_out" | sed -n '2p' | tr -d '\r')
ac_drop=$(printf '%s\n' "$ac_out" | sed -n '3p' | tr -d '\r')
[ "$ac_cmd" != - ] || ac_cmd=

if [ -z "$ac_cmd" ]; then
  if [ -n "$ac_drop" ]; then
    ac_note="the reader listed a test command ($ac_drop) that cannot be used as it is written (a line break or a control character in it), so no product check was made: the gate checks secrets and syntax only until a person runs init-smoke with a real check"
  elif [ -n "$ac_pilot" ] && [ "$ac_pilot" != - ]; then
    ac_note="the reader recognised no test command that the kit can run for the pilot $ac_pilot, so no product check was made: the gate checks secrets and syntax only until a person runs init-smoke with a real check"
  else
    ac_note="the reader recognised no test command that the kit can run, so no product check was made: the gate checks secrets and syntax only until a person runs init-smoke with a real check"
  fi
  printf '%s\n' "$ac_note" >&2
  "$ac_py" -c "$ac_emit" none '' "$ac_note"
  return 0
fi
if [ -n "$ac_tool" ]; then
  printf 'adopt_checks: %s is not on PATH, so %s was not run and no adapter was written.\n' "$ac_tool" "$ac_cmd" >&2
  "$ac_py" -c "$ac_emit" missing-tool "$ac_cmd" "$ac_tool"
  return 0
fi
ac_adapter="$ac_root/.uak/bin/smoke-project"
if [ -e "$ac_adapter" ] && ! grep -Fqx '# UAK_PRODUCT_ADAPTER: generated-v2.1' "$ac_adapter" 2>/dev/null; then
  ac_note="a manual .uak/bin/smoke-project already exists: it is left as it is and not run; review it and remove it to regenerate"
  printf '%s\n' "$ac_note" >&2
  "$ac_py" -c "$ac_emit" kept '' "$ac_note"
  return 0
fi
ac_out=$("$ac_py" -I -c "$ac_probe" "$ac_root" "$ac_cmd" 2>/dev/null) || ac_out=
ac_tool=$(printf '%s\n' "$ac_out" | sed -n '1p' | tr -d '\r')
ac_for=$(printf '%s\n' "$ac_out" | sed -n '2p' | tr -d '\r')
if [ -n "$ac_tool" ]; then
  printf 'adopt_checks: %s was not found on this machine%s, so %s was not run and no adapter was written.\n' "$ac_tool" "${ac_for:+ by $ac_for}" "$ac_cmd" >&2
  "$ac_py" -c "$ac_emit" missing-tool "$ac_cmd" "$ac_tool" ${ac_for:+"$ac_for"}
  return 0
fi
printf "adopt_checks: running the project's own test command, it ends when it ends (no time bound here): %s\n" "$ac_cmd" >&2
# The kit's own init-smoke, from the root, as a person would run it: it writes the adapter and the provenance, runs the
# command once, and leaves `Product-Result: UNVERIFIED` when the command fails.
(cd "$ac_root" && bash .uak/bin/uak init-smoke --command "$ac_cmd") >&2 < /dev/null
ac_rc=$?
if [ "$ac_rc" -eq 0 ] && grep -Fqx 'Product-Result: PASS' "$ac_root/.uak/bin/.smoke-project.provenance" 2>/dev/null; then
  "$ac_py" -c "$ac_emit" pass "$ac_cmd" ''
elif [ -f "$ac_adapter" ] && [ "$ac_rc" -ne 0 ]; then
  "$ac_py" -c "$ac_emit" red "$ac_cmd" "$ac_rc"
else
  printf 'adopt_checks: init-smoke ended with exit %s and no adapter.\n' "$ac_rc" >&2
  return 2
fi
return 0
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then adopt_checks_main "$@"; exit "$?"; fi
