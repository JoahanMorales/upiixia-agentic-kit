#!/usr/bin/env python3
"""UAK-268: `uak lint` did not finish in 25 min on Git Bash with a 134-task backlog (v6.9.0, 2026-12-01): its checks
ran one process per task PAIR, and a process costs about six times more on Windows than on Linux. The assertions count
the programs lint starts (PATH shims that tick a file), never seconds: a clock bound fails on a busy machine.
Real Git, a local bare remote, one fixture whose backlog is rewritten for each size."""
import argparse
import difflib
import os
import re
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

PROGRAMS = ("git sed awk grep tr head tail cat date find touch mv rm mkdir cut sort wc dirname basename cksum od "
            "uname cygpath ls sleep base64 tee xargs uniq stat readlink")
RATIO = 10  # 8 times the tasks may start at most 10 times the programs


def backlog(n):
    """n tasks, deterministic: own directories, a few shared ones (overlaps), chains of dependencies, project files that
    a late task creates (the scaffold check scans for them), some that nobody creates, a Verify that does not parse and
    one that negates rg, tasks without Tests."""
    lines = ["# TASKS", ""]
    for i in range(1, n + 1):
        tid = "HACK-%03d" % i
        paths = ["src/m%03d/a.py" % i, "src/m%03d/b.py" % i]
        if i % 7 == 0:
            paths.append("src/shared/")
        if i % 11 == 0:
            paths.append("src/m%03d/" % max(1, i - 3))
        if i == n:
            paths += ["pyproject.toml", "package.json", "web/package.json"]
        if i == n // 2:  # a creator whose own Verify needs the file: the next creator answers
            paths.append("package.json")
        kind = i % 4
        verify = {0: "`npm test`", 1: "`cd web && npm run build`", 2: "`python3 src/m%03d/a.py`" % i,
                  3: "`uv run pytest -q`" if i % 8 == 3 else "`go test ./...`"}[kind]
        if i == n // 2:
            verify = "`npm test`"
        if i % 17 == 5:
            verify = "`echo 'unbalanced`"
        if i % 19 == 6:
            verify = "`! rg -n TODO src`"
        lines += ["## " + tid + " — Task %d" % i, "",
                  "- **Type:** " + ("feature" if i % 3 == 0 else "bug" if i % 3 == 1 else "chore"),
                  "- **Priority:** P1", "- **Estimate:** 1 h",
                  "- **Paths:** " + ", ".join(paths),
                  "- **Depends on:** " + ("None" if i % 5 == 1 else "HACK-%03d" % (i - 1) + (", HACK-%03d" % n if i % 13 == 0 and i < n else "")),
                  "- **Test-First:** " + ("no (docs)" if i % 9 == 0 else "yes"),
                  "- **Acceptance:** works",
                  "- **Tests:** " + ("t_%03d" % i if i % 2 == 0 else "")]
        if i % 6 == 0:
            lines.append("- **Reads:** src/m%03d/a.py" % max(1, i - 1))
        if i % 23 == 0:
            lines.append("- **Reads:** src/m%03d/a.py#new:thing" % i)
        lines += ["- **Verify:** " + verify, ""]
    return "\n".join(lines)


def shims(r):
    d = r.scratch / "lint-large-shims"
    if not d.exists():
        d.mkdir()
        r.run([r.bash, "-c", 'for p in ' + PROGRAMS + '; do real=$(type -P "$p") || continue; '
               'printf "#!/usr/bin/env bash\\nprintf . >> \\"\\$UAK_COUNT\\"\\nexec \\"%s\\" \\"\\$@\\"\\n" "$real" > "$1/$p"; '
               'chmod +x "$1/$p"; done', "_", d.as_posix()], cwd=r.scratch)
    return d


def project(r, name):
    f = r.fixture(name, count=1)
    c = f.clones[0]
    with open(c / ".uak/PROJECT.md", "a", encoding="utf-8", newline="\n") as fh:
        fh.write("Test-First: yes\n")  # lint names the tasks that list no Tests only under this policy
    return f, c


def lint(r, c, text, count=False):
    """(exit code, stdout + stderr, programs started) of `uak lint` over this backlog."""
    (c / ".uak/TASKS.md").write_text(text, encoding="utf-8", newline="\n")
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    mark = r.scratch / "lint-count"
    if not count:
        out = r.run([r.bash, ".uak/bin/uak", "lint"], cwd=c, env=env, allowed=None)
        return out.returncode, out.stdout + out.stderr, 0
    mark.write_bytes(b"")
    env["UAK_COUNT"] = mark.as_posix()
    # The shim directory goes on PATH from inside bash, as an MSYS path: on Windows the runner's PATH is not the one bash
    # builds, and C:/dir would be split at its drive colon (the counter saw nothing there, tip e9e33d5).
    out = r.run([r.bash, "-c", 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash .uak/bin/uak "$@"',
                 "_", shims(r).as_posix(), "lint"], cwd=c, env=env, allowed=None)
    return out.returncode, out.stdout + out.stderr, mark.stat().st_size


def lint_processes_grow_linearly(r):
    """Twice the tasks, at most 2.5 times the programs (a linear count with a fixed start-up is at most 2); then 8 times
    the tasks (20 -> 160), at most 10 times. The first bound is the quick one: a quadratic lint fails it in minutes, not in
    the hour the second one would take. UAK_LINT_ALL=1 also prints 60, 134 and 300 tasks."""
    f, c = project(r, "ll-count")
    counts = {}
    plan = (20, 40, 160) if not os.environ.get("UAK_LINT_ALL") else (20, 40, 60, 134, 160, 300)
    for n in plan:
        if n == 160 and counts[40] > 2.5 * counts[20]:
            break
        code, out, started = lint(r, c, backlog(n), count=True)
        expect(code in (0, 1) and "LINT_" in out, "lint ran over %d tasks: %s" % (n, out[-400:]))
        counts[n] = started
    expect(counts[20] > 0, "the counter saw nothing")
    expect(counts[40] <= 2.5 * counts[20], "lint over 40 tasks started %d programs, over 20 tasks %d: expected at most 2.5 times, "
           "got %.1f (the count grows with the square of the tasks)" % (counts[40], counts[20], counts[40] / counts[20]))
    ratio = counts[160] / counts[20]
    expect(ratio <= RATIO, "lint over 160 tasks started %d programs, over 20 tasks %d: ratio %.1f, expected at most %d"
           % (counts[160], counts[20], ratio, RATIO))
    return "programs %s, ratio 20 to 160 %.1f" % (dict(sorted(counts.items())), ratio)


# Edge cases of how a field is read (task_field's rules): keys without bold, a repeated ID, a nested bullet before the real
# field, a CRLF section, backticks, ./ and spaces in Paths, a creator whose own Verify needs the file, a cd form, an empty field.
EDGE = 'Verify: cd web && npm test\n# Edge cases\n\n## EDGE-001 — plain keys without bold\nType: feature\nPaths: ./web/package.json, `src/a.py`\nDepends on: None\nVerify: python3 -c \'print(1)\'\nTests:\n\n## EDGE-002 — first section of a repeated ID has no Verify\n- **Type:** `bug`\n- **Paths:** pyproject.toml\n- **Depends on:** None\n- **Tests:** t_a\n\n## EDGE-002 — second section of the same ID\n- **Type:** chore\n- **Paths:** go.mod\n- **Verify:** `uv run pytest -q`\n\n## EDGE-003 — nested bullet before the real field\n- **Type:** feature\n  - Verify: npm test\n- **Paths:** `Cargo.toml`  ,  ./x/go.mod\n- **Depends on:** EDGE-001 (needs it), EDGE-002\n- **Verify:** `cargo test`\n- **Tests:**\n\n## EDGE-004 — cd form, dependency covered, trailing spaces\n- **Type:** Feature\n- **Paths:** web/package.json\n- **Depends on:** EDGE-001, EDGE-005 (web)\n- **Verify:** `cd web/ && npm run build`   \n- **Reads:** web/package.json, ../outside\n\n## EDGE-005 — creates what EDGE-004 verifies; own verify needs a file it creates itself\n- **Type:** bug (urgent)\n- **Test-First:** No (docs)\n- **Paths:** web/package.json, package.json\n- **Verify:** `npm test`\n- **Reads:** src/a.py#new:thing\n\n## EDGE-006 — second creator answers\n- **Type:** bug\n- **Paths:** package.json\n- **Verify:** `pnpm test && ! rg -n x .`\n- **Tests:** x\n- **Reads:** src/\n\n## EDGE-007 — bash backslash and quote\n- **Type:** feature\n- **Paths:** src/b.py\n- **Verify:** `echo "a\\\n- **Tests:** two words here\n## EDGE-008 — crlf\r\n- **Type:** feature\r\n- **Paths:** package.json\r\n- **Verify:** `npm test`\r\n- **Tests:**\r\n\r\n## EDGE-009 — mvn and maven wrapper\n- **Type:** feature\n- **Paths:** pom.xml\n- **Verify:** `./mvnw test`\n- **Test-First:** yes\n\n## EDGE-010 — no fields at all\n\n## EDGE-011 — empty verify\n- **Verify:**\n- **Type:** bug\n'

# What `uak lint` printed for these backlogs BEFORE the one-pass rewrite (main, 2026-12-03): the lines of the four checks
# only (the graph's CYCLE/MISSING/DUPLICATE lines and the budgets are other code, and a word more in AGENTS.md is no defect).
GOLDEN_40 = "LINT WARNING: HACK-001's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-003's Verify needs pyproject.toml, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-004's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-008's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-009's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-011's Verify needs pyproject.toml, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-012's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-016's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-017's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-019's Verify needs pyproject.toml, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-020's Verify needs package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-021's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-024's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-027's Verify needs pyproject.toml, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-028's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-029's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-032's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-033's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-035's Verify needs pyproject.toml, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-036's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT WARNING: HACK-037's Verify needs web/package.json, which HACK-040 creates; add Depends on: HACK-040 (or its Verify runs on someone's local merge of HACK-040).\nLINT WARNING: HACK-040's Verify needs package.json, which HACK-020 creates; add Depends on: HACK-020 (or its Verify runs on someone's local merge of HACK-020).\nLINT: HACK-005's Verify does not parse (line 1: unexpected EOF while looking for matching `''): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT WARNING: HACK-006's Verify negates rg: where rg is missing (Git Bash on Windows), `! rg …` passes for any code. Use `! grep -rniE …`.\nLINT: HACK-022's Verify does not parse (line 1: unexpected EOF while looking for matching `''): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT WARNING: HACK-025's Verify negates rg: where rg is missing (Git Bash on Windows), `! rg …` passes for any code. Use `! grep -rniE …`.\nLINT: HACK-039's Verify does not parse (line 1: unexpected EOF while looking for matching `''): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT: HACK-023's Reads names a new: region: a task reads what exists; what it creates goes in its Paths.\nLINT WARNING: HACK-001 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-002 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-003 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-004 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-006 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-007 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-008 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-010 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-012 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-013 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-015 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-016 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-019 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-020 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-021 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-024 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-025 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-026 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-030 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-031 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-032 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-033 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-034 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-037 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-038 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: HACK-039 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: HACK-040 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\n"
GOLDEN_EDGE = 'LINT WARNING: EDGE-003\'s Verify needs package.json, which EDGE-005 creates; add Depends on: EDGE-005 (or its Verify runs on someone\'s local merge of EDGE-005).\nLINT WARNING: EDGE-005\'s Verify needs package.json, which EDGE-006 creates; add Depends on: EDGE-006 (or its Verify runs on someone\'s local merge of EDGE-006).\nLINT WARNING: EDGE-006\'s Verify needs package.json, which EDGE-005 creates; add Depends on: EDGE-005 (or its Verify runs on someone\'s local merge of EDGE-005).\nLINT WARNING: EDGE-008\'s Verify needs package.json, which EDGE-005 creates; add Depends on: EDGE-005 (or its Verify runs on someone\'s local merge of EDGE-005).\nLINT: EDGE-004\'s Verify does not parse (line 1: unexpected EOF while looking for matching ``\'): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT WARNING: EDGE-006\'s Verify negates rg: where rg is missing (Git Bash on Windows), `! rg …` passes for any code. Use `! grep -rniE …`.\nLINT: EDGE-007\'s Verify does not parse (line 1: unexpected EOF while looking for matching `"\'): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT: EDGE-008\'s Verify does not parse (line 1: unexpected EOF while looking for matching ``\'): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend).\nLINT: EDGE-004\'s Reads does not parse: a read is a file, a directory or PATH#NAME inside the repository.\nLINT: EDGE-005\'s Reads names a new: region: a task reads what exists; what it creates goes in its Paths.\nLINT WARNING: EDGE-001 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: EDGE-002 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: EDGE-002 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: EDGE-003 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: EDGE-006 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: EDGE-007 names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths\nLINT WARNING: EDGE-008 (feature\nLINT WARNING: EDGE-009 (feature) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\nLINT WARNING: EDGE-011 (bug) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why).\n'


def checks(out, without=""):
    return "".join(l + "\n" for l in out.splitlines()
                   if (l.startswith("LINT WARNING") or l.startswith("LINT: ")) and not re.match(r"LINT: (CYCLE|MISSING|DUPLICATE)", l) and not (without and without in l))


# The four checks as they were on main before the one-pass rewrite: appended to the lint.sh of a second clone, where a later
# definition replaces the earlier one. The golden lines above were made on Linux; this old code runs on THIS system, with its
# awk and its line ends, so that "as before" holds everywhere (a CRLF section reads differently under each awk).
OLD_CHECKS = r'''
lint_verify_syntax() {
  [ -s "$BACKLOG" ] || return 0
  local id v e
  for id in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
    v=$(ID=$id task_field Verify); [ -n "$v" ] || continue
    if e=$(verify_parse_error "$v"); then
      say "LINT: $id's Verify does not parse ($e): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend)." >&2
      LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    ! verify_negates_rg "$v" ||
      say "LINT WARNING: $id's Verify negates rg: where rg is missing (Git Bash on Windows), \`! rg …\` passes for any code. Use \`! grep -rniE …\`." >&2
  done
}
lint_tests_named() {
  [ -s "$BACKLOG" ] || return 0
  local id t policy
  policy=$(uak_cfg "$ROOT/.uak/PROJECT.md" Test-First)
  [ "$policy" = yes ] || return 0
  for id in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
    t=$(ID=$id task_field Type | tr -d '`'); case "$t" in feature*|bug*) ;; *) continue;; esac
    case "$(ID=$id task_field Test-First)" in no*|No*) continue;; esac
    [ -n "$(ID=$id task_field Tests)" ] ||
      say "LINT WARNING: $id ($t) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why)." >&2
  done
}
lint_reads() {
  [ -s "$BACKLOG" ] || return 0
  local id rd
  for id in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
    rd=$(ID=$id task_field Reads); [ -n "$rd" ] || continue
    if ! normalize_paths "$rd" > "$TXROOT/lint-reads" 2>/dev/null; then
      say "LINT: $id's Reads does not parse: a read is a file, a directory or PATH#NAME inside the repository." >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    elif grep -q "$(printf '\t')new:" "$TXROOT/lint-reads"; then
      say "LINT: $id's Reads names a new: region: a task reads what exists; what it creates goes in its Paths." >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
  done
}
lint_verify_scaffold() {
  [ -s "$BACKLOG" ] || return 0
  local id v dir need f t tp dep
  for id in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
    v=$(ID=$id task_field Verify | tr -d '`'); dir=
    case "$v" in "cd "*" && "*) dir=${v#cd }; dir=${dir%% &&*}; dir=${dir%/}/; v=${v#*&& };; esac
    case "$v" in "uv run"*|pytest*|"python -m pytest"*|"python3 -m pytest"*|"poetry run"*) need=pyproject.toml;;
      npm\ *|pnpm\ *|yarn\ *|npx\ *|bun\ *) need=package.json;; "go test"*|"go run"*|"go build"*) need=go.mod;;
      mvn*|./mvnw*) need=pom.xml;; cargo\ *) need=Cargo.toml;; *) continue;; esac
    f="$dir$need"
    git -C "$ROOT" cat-file -e "refs/remotes/$REMOTE/$BASE:$f" 2>/dev/null || [ -f "$ROOT/$f" ] && continue
    dep=" $(ID=$id task_field 'Depends on' | tr ',()' '   ') "
    for t in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
      [ "$t" != "$id" ] || continue
      tp=$(ID=$t task_field Paths | tr -d '`' | tr ',' '\n' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//;s#^\./##')
      printf '%s\n' "$tp" | grep -qxF -- "$f" || continue
      case "$dep" in *" $t "*) ;; *) say "LINT WARNING: $id's Verify needs $f, which $t creates; add Depends on: $t (or its Verify runs on someone's local merge of $t)." >&2;; esac
      break
    done
  done
}
'''


def awk_version(r):
    out = r.run([r.bash, "-c", 'v=$(awk --version 2>/dev/null) || v=$(awk -W version 2>/dev/null) || v=$(awk -version 2>/dev/null); printf "%s\\n" "$v" | head -n 1'], allowed=None, cwd=r.scratch)
    return " / ".join(l.strip() for l in out.stdout.splitlines() if l.strip())[:120] or "unknown"


def unified(a, b, na, nb):
    return "".join(l if l.endswith("\n") else l + "\n" for l in list(difflib.unified_diff(
        a.splitlines(True), b.splitlines(True), na, nb))[:40])


def lint_output_is_unchanged(r):
    f, c = project(r, "ll-same")
    g, old = project(r, "ll-old")
    with open(old / ".uak/bin/lib/lint.sh", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(OLD_CHECKS)
    version = awk_version(r)
    for name, text, golden in (("the 40-task backlog", backlog(40), GOLDEN_40), ("the edge-case backlog", EDGE, GOLDEN_EDGE)):
        code, out, _ = lint(r, c, text)
        expect("LINT_FAILED" in out and code != 0, "lint over %s must fail (it holds parse errors): exit %d: %s" % (name, code, out[-300:]))
        ocode, oout, _ = lint(r, old, text)
        # The old copy predates UAK-448 (tests without a place in Paths): its new lines are left out here; the golden below holds them.
        new = checks(out, "can hold a test file")
        expect(ocode == code and checks(oout) == new,
               "awk: %s\nlint over %s printed other lines than the old code (exit %d, was %d); diff old to new, 40 lines:\n%s"
               % (version, name, code, ocode, unified(checks(oout), new, "old code", "now")))
        if golden is GOLDEN_40 or os.name != "nt":  # the edge backlog holds a CRLF section: read differently under each awk
            # bash words its own parse error by version: "line 1" on bash 5, "line 0" on macOS's bash 3.2 (the old code too,
            # which the exact comparison above already proves), so the golden is compared with that number set aside.
            now, was = (re.sub(r"\(line \d+:", "(line N:", s) for s in (checks(out), golden))
            expect(now == was, "awk: %s\nlint over %s printed other lines than the Linux golden; diff golden to now:\n%s"
                   % (version, name, unified(was, now, "golden", "now")))
    return "40 tasks: %d lines, edge cases: %d lines, as the old code; awk %s" % (len(GOLDEN_40.splitlines()), len(GOLDEN_EDGE.splitlines()), version)


TESTS = [lint_processes_grow_linearly, lint_output_is_unchanged]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-lint-large-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:12000]))
    print("LINT_LARGE_BACKLOG_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
