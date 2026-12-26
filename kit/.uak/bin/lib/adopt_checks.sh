#!/usr/bin/env bash
# adopt_checks.sh ROOT READER.json [PILOT [ERR]]: the project's own test command becomes the product smoke. Bash 3.2+.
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
#   {"command":"…","result":"missing-tool","tool":"pytest"}    the reader listed the tool as missing: not run, no adapter
#   {"command":"…","result":"missing-tool","tool":"pytest","exit":1}
#                                                              it ran, did not pass, and its last lines say that this was not found (ac_why below):
#                                                              as with red, adapter written, provenance UNVERIFIED. Only for a check with one part
#   {"command":"…","result":"red","exit":127,"tool":"jest"}    the same for one with more parts (A && B, npm workspaces, a pre script): another
#                                                              part may have failed too, so it is red, with the name as a hint
#   {"command":null,"result":"none","note":"…"}                no test command was recognised: no adapter; the gate checks secrets and syntax only
#   {"command":null,"result":"kept","note":"…"}                a manual .uak/bin/smoke-project exists: left as it is, not run
# ERR is the file this run's stderr goes to, which holds what the check said; without it a failed check is only red.
# Exit 0 when the line is printed; 2 for a wrong call or a file that cannot be read. Nothing is written but the adapter and
# its provenance file, and only through `uak init-smoke`.
# A library when sourced (test_libraries_set_u loads every lib/*.sh): the work runs only when the file is executed.
adopt_checks_main() {
set -u
ac_py=python3
"$ac_py" -c 'import sys' >/dev/null 2>&1 || ac_py=python
ac_usage() { printf '%s\n' 'Usage: adopt_checks.sh ROOT READER.json [PILOT [ERR]]' >&2; return 2; }
[ "$#" -ge 2 ] && [ "$#" -le 4 ] || { ac_usage; return 2; }
ac_root=$1 ac_reader=$2 ac_pilot=${3:-} ac_err=${4:-}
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
# why ROOT COMMAND ERR FROM EXIT: the program or module that the last lines of a FAILED check say was not found, then `one` or
# `many` (the parts of the check), one per line; nothing when they do not say it for certain, and the check is then red
# (UAK-496: `python3 -m pytest` with no pytest was called red; three versions that looked for the program before the run each
# called one missing that was there). It is no more than what was said: a test of another part may have failed before (npm goes
# on after a workspace that fails), and which interpreter or folder lacks it is not known. ERR holds, from byte FROM, what the
# check said; its last 16 KB are read, by expressions that do not go back over them. It runs nothing. The words count only as the last ones
# said (what npm, pnpm or yarn adds after them aside), from the shell, Python or npm itself, about a program or module that the
# command, or a package.json script it names, starts by that name in a chain of && alone.
ac_why='import glob, json, os, re, shlex, shutil, sys
root, command, err, start, rc = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
NPM, PLAIN = {"npm", "npx", "pnpm", "yarn"}, r"[A-Za-z0-9@_][A-Za-z0-9@._+/-]{0,99}"
def steps(text):
    # The words of each step of A && B. With any other operator the last words said may not be of the step that failed.
    text = re.sub(r"\d?>&\d", " ", text)
    if re.search(r"[|;&\n`]|\$\(", text.replace("&&", " ")):
        return []
    out = []
    for part in text.split("&&"):
        try:
            words = shlex.split(part)
        except ValueError:
            return []
        while words and re.match(r"[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            words = words[1:]
        out += [words] if words else []
    return out
def packages():
    for depth in ("", "*", os.path.join("*", "*")):
        for path in sorted(glob.glob(os.path.join(glob.escape(root), depth, "package.json"))):
            if "node_modules" in os.path.relpath(path, root).split(os.sep):
                continue
            try:
                with open(path, encoding="utf-8-sig") as f:
                    table = json.load(f)["scripts"]
                yield os.path.dirname(path), dict((k, v) for k, v in table.items() if isinstance(v, str))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
def started():
    # (folder, words) of each step of the command and of the scripts it names, their pre and post scripts too.
    texts, tables = [(root, command)], None
    for folder, text in texts:   # it grows
        for words in steps(text):
            if words[0] == "cd" and len(words) == 2:
                folder = os.path.join(folder, words[1])
            yield folder, words
            if NPM & set(words):
                tables = list(packages()) if tables is None else tables
                named = set(words) | ({"test"} if {"t", "tst"} & set(words) else set())
                named |= set(pre + n for n in named for pre in ("pre", "post"))
                texts += [(at, table[k]) for at, table in tables for k in sorted(named & set(table)) if (at, table[k]) not in texts]
def only(folder, text, depth=0):
    # (folder, words) of the one part the check has, or None: it has more, or that cannot be told.
    parts = []
    for words in steps(text):
        if words[0] == "cd" and len(words) == 2:
            folder = os.path.join(folder, words[1])
        else:
            parts.append(words)
    if len(parts) != 1 or depth > 9:
        return None
    words = parts[0]
    if words[0] == "npx" or words[0] not in NPM:
        return folder, words
    rest = [w for w in words[1:words.index("--") if "--" in words else None] if w not in ("-s", "--silent")]
    if words[0] == "npm" and rest[:1] == ["--prefix"] and len(rest) > 1:
        folder, rest = os.path.join(folder, rest[1]), rest[2:]
    rest = rest[1:] if rest[:1] in (["run"], ["run-script"]) else rest
    if words[0] != "npm":
        rest = rest[:1]   # pnpm and yarn give the script what follows its name
    name = "test" if rest in (["t"], ["tst"]) else rest[0] if len(rest) == 1 else ""
    folder = os.path.normpath(folder)
    table = dict((os.path.normpath(at), t) for at, t in packages()).get(folder, {})
    try:
        with open(os.path.join(folder, ".npmrc"), "rb") as f:
            several = b"workspace" in f.read(65536)
    except OSError:
        several = False
    if several or name not in table or "pre" + name in table or "post" + name in table:
        return None
    return only(folder, table[name], depth + 1)
def there(name, folder):
    places = [os.environ.get("PATH", "")]
    while True:
        places.insert(0, os.path.join(folder, "node_modules", ".bin"))
        if os.path.dirname(folder) == folder:
            return shutil.which(name, path=os.pathsep.join(places))
        folder = os.path.dirname(folder)
def shell_lacks(name):
    # 127 is the exit code of a program not found, in every language of the shell; pnpm gives 1 for it, and so does cmd.
    n, last = re.escape(name), said[-1]
    cut = [x.strip() for x in re.split("[:\uff1a]", last)]   # sh: [line 1:] NAME: not found
    if len(cut) > 3 and cut[1] != name and re.search(r"\d", cut[1]):
        del cut[1]
    if len(cut) > 2 and re.fullmatch(r"(\S*/)?(ba|da)?sh", cut[0]) and cut[1] == name and cut[2]:
        return rc == 127 or ("ELIFECYCLE" in added and last.endswith("not found"))
    if re.fullmatch(r"(zsh:\d+: )?command not found: " + n, last):
        return rc == 127
    return re.fullmatch("[\x22\x27]" + n + "[\x22\x27] (is not recognized as an internal or external command,\noperable program or batch file[.]"
                        "|no se reconoce como un comando interno o externo,\nprograma o archivo por lotes ejecutable[.])", "\n".join(said[-2:])) is not None
def python_lacks(module, folder):
    if any(os.path.exists(os.path.join(folder, *module.split(".")) + end) for end in ("", ".py")):
        return None   # it is in the project: the words are of a run of it elsewhere
    m = re.fullmatch(r"(.*[\\/])?(python|pypy)[\w.-]*: (No module named (?P<a>[\w.]+)|Error while finding module specification for \x27(?P<b>[\w.]+)\x27 "
                     r"\(ModuleNotFoundError: No module named \x27(?P<c>[\w.]+)\x27\))", said[-1], re.I)
    if m and rc == 1 and module in (m.group("a"), m.group("b")) and (module + ".").startswith((m.group("a") or m.group("c")) + "."):
        return m.group("a") or m.group("c")
def module_of(words):
    # The module of a step that starts Python with -m, or None.
    for k, word in enumerate(words):
        if re.fullmatch(r"(python|pypy)[\d.]*([.]exe)?|py", re.split(r"[\\/]", word)[-1]):
            rest = words[k + 1:]
            while rest and rest[0].startswith("-"):
                m = re.fullmatch(r"-[A-Zabd-ln-z]*?m(.*)", rest[0]) if rest[0][1:2] not in ("W", "X") else None
                if m:
                    return m.group(1) or (rest[1] if len(rest) > 1 else None)
                if re.match(r"-[A-Zabd-z]*c", rest[0]):
                    return None
                rest = rest[2 if rest[0] in ("-W", "-X") else 1:]
            return None
def npx_lacks(name):
    n = re.escape(name) + r"@[^\x22\x27]*"
    return ("code E404" in added and re.search(r"(?m)^npm (ERR!|error) 404 +\x27" + n + r"\x27 is not in ", added)) or \
        re.search(r"(?m)^npm (ERR!|error) (npx )?canceled due to missing packages and no YES option: \[(.*, ?)?\x22" + n + r"\x22", added)
with open(err, "rb") as f:
    at = max(start, f.seek(0, 2) - 16384)
    f.seek(at)
    said = [x.rstrip() for x in f.read(16384).decode("utf-8", "replace").split("\n")][1 if at > start else 0:]   # a first line that is cut is no line
end = "PRODUCT_UNVERIFIED: supplied command exited %d." % rc   # init-smoke says it after the check ends
said = said[:len(said) - 1 - said[::-1].index(end)] if end in said else []
all_steps, added = list(started()), []
ours = r"npm (ERR!|error|WARN|warn|notice)( .*)?|error Command failed .*|info Visit https://yarnpkg.*|\s*(ELIFECYCLE|WARN)\s.*" if any(NPM & set(w) for _, w in all_steps) else ""
while said and (not said[-1] or re.fullmatch(ours, said[-1])):
    added.insert(0, said.pop())
said, added = said or [""], "\n".join(added)
one = only(root, command)
def lacked(folder, words):
    if re.fullmatch(PLAIN, words[0]) and "/" not in words[0] and shell_lacks(words[0]) and not there(words[0], folder):
        return words[0]
    module = module_of(words)
    lacks = python_lacks(module, folder) if module else None
    if lacks:
        return lacks
    if "npx" in words:
        rest = words[words.index("npx") + 1:]
        while rest and rest[0] in ("-y", "--yes", "--no", "--no-install", "-q", "--quiet", "-s", "--silent"):
            rest = rest[1:]
        m = re.fullmatch(r"((?:@[\w.-]+/)?[\w.-]+)(?:@[^/:]*)?", rest[0], re.A) if rest and rest[0][0] != "-" else None
        if m and npx_lacks(m.group(1)):
            return m.group(1)
for folder, words in [one] if one else all_steps:
    name = lacked(folder, words)
    if name and re.fullmatch(PLAIN, name):
        print(name + "\n" + ("one" if one else "many"))
        break'
# emit RESULT COMMAND EXIT_OR_TOOL_OR_NOTE [TOOL_OF_A_RED_OR_EXIT_OF_A_MISSING_ONE]: the one JSON line (escaped by json, never by hand).
ac_emit='import json, sys
result, cmd, extra = sys.argv[1], sys.argv[2], sys.argv[3]
o = {"command": cmd or None, "result": result}
if result == "red":
    o["exit"] = int(extra)
    if len(sys.argv) > 4:
        o["tool"] = sys.argv[4]
elif result == "missing-tool":
    o["tool"] = extra
    if len(sys.argv) > 4:
        o["exit"] = int(sys.argv[4])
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
printf "adopt_checks: running the project's own test command, it ends when it ends (no time bound here): %s\n" "$ac_cmd" >&2
ac_from=0
[ ! -f "$ac_err" ] || ac_from=$(wc -c < "$ac_err" | tr -d ' ')
# The kit's own init-smoke, from the root, as a person would run it: it writes the adapter and the provenance, runs the
# command once, and leaves `Product-Result: UNVERIFIED` when the command fails.
(cd "$ac_root" && bash .uak/bin/uak init-smoke --command "$ac_cmd") >&2 < /dev/null
ac_rc=$?
if [ "$ac_rc" -eq 0 ] && grep -Fqx 'Product-Result: PASS' "$ac_root/.uak/bin/.smoke-project.provenance" 2>/dev/null; then
  "$ac_py" -c "$ac_emit" pass "$ac_cmd" ''
elif [ -f "$ac_adapter" ] && [ "$ac_rc" -ne 0 ]; then
  ac_out=
  [ ! -f "$ac_err" ] || ac_out=$("$ac_py" -I -c "$ac_why" "$ac_root" "$ac_cmd" "$ac_err" "$ac_from" "$ac_rc" 2>/dev/null) || ac_out=
  ac_tool=$(printf '%s\n' "$ac_out" | sed -n '1p' | tr -d '\r')
  ac_parts=$(printf '%s\n' "$ac_out" | sed -n '2p' | tr -d '\r')
  if [ -n "$ac_tool" ]; then
    printf 'adopt_checks: the check did not pass (exit %s), and its last lines say that %s was not found; something else may have failed too.\n' "$ac_rc" "$ac_tool" >&2
    if [ "$ac_parts" = one ]; then "$ac_py" -c "$ac_emit" missing-tool "$ac_cmd" "$ac_tool" "$ac_rc"
    else "$ac_py" -c "$ac_emit" red "$ac_cmd" "$ac_rc" "$ac_tool"; fi
  else
    "$ac_py" -c "$ac_emit" red "$ac_cmd" "$ac_rc"
  fi
else
  printf 'adopt_checks: init-smoke ended with exit %s and no adapter.\n' "$ac_rc" >&2
  return 2
fi
return 0
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then adopt_checks_main "$@"; exit "$?"; fi
