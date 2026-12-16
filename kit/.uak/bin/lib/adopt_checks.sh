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
#   {"command":"…","result":"missing-tool","tool":"pytest"}    the reader listed the tool as missing: not run, no adapter
#   {"command":null,"result":"none","note":"…"}                no test command: no adapter; the gate checks secrets and syntax only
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
# emit RESULT COMMAND EXIT_OR_TOOL_OR_NOTE: the one JSON line (escaped by json, never by hand).
ac_emit='import json, sys
result, cmd, extra = sys.argv[1], sys.argv[2], sys.argv[3]
o = {"command": cmd or None, "result": result}
if result == "red":
    o["exit"] = int(extra)
elif result == "missing-tool":
    o["tool"] = extra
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
    ac_note="the reader found no test command for the pilot $ac_pilot, so no product check was made: the gate checks secrets and syntax only until a person runs init-smoke with a real check"
  else
    ac_note="the project has no test command, so no product check was made: the gate checks secrets and syntax only until a person runs init-smoke with a real check"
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
