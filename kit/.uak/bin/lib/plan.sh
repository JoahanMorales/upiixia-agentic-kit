# plan: publish tasks on claims without a PR, or amend published ones before their review.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# The regions a plan names (UAK-204) exist in the base branch as the remote has it: every PATH#NAME is a function, class,
# method or marked block of that file there; PATH#new:NAME is not; a file with no parser takes only marked blocks. One
# sentence per problem, with the names the file does have. A Paths with no # starts nothing (no fetch, no Python).
plan_regions_check() { # $1 ID, $2 its Paths (or its Reads), $3 the field name (default Paths)
  case "$2" in *'#'*) ;; *) return 0;; esac
  local out what="$1 names" field=${3:-Paths}
  [ "$field" = Paths ] || what="$1's $field names"
  normalize_paths "$2" > "$TXROOT/plan-regions-all" || { die "Invalid $field for $1."; return 0; }
  grep "$(printf '\t')" "$TXROOT/plan-regions-all" > "$TXROOT/plan-regions" || return 0
  git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/plan-base" 2>/dev/null || { conflict "Could not read the base branch $BASE to check the regions of $1."; return 0; }
  out=$(regions_py plan --repo "$TX" --rev refs/uak/plan-base --rev-name "$BASE" --specs "$TXROOT/plan-regions") ||
    conflict "$what regions that cannot be found in the base ($BASE): $(printf '%s\n' "$out" | head -n 8 | tr '\n' ' ')Regions are names in the base, never line numbers; a new one is PATH#new:NAME."
}
# The read footprint (UAK-207): `Reads:` (optional) is checked like Paths, region by region in the base, and a read names
# what exists: PATH#new:NAME is refused there (what a task creates goes in its Paths). Reads never take part in a claim.
plan_reads_check() { # $1 ID, $2 its Reads
  [ -n "$2" ] || return 0
  local err
  err=$(normalize_paths "$2" 2>&1 >/dev/null) || { die "Invalid Reads for $1: $(printf '%s' "$err" | head -n 2 | tr '\n' ' ')A read is a file, a directory or PATH#NAME inside the repository."; return 0; }
  err=$(normalize_paths "$2" 2>/dev/null | awk -F'\t' '$2 ~ /^new:/ { printf "%s%s#%s", (n++ ? ", " : ""), $1, $2 }')
  if [ -n "$err" ]; then
    die "$1's Reads names a new region ($err): a task reads what exists in the base; what it creates goes in its Paths (PATH#new:NAME)."; return 0
  fi
  plan_regions_check "$1" "$2" Reads
}
# `plan FILE --amend`: new Paths, Verify or criteria for tasks already published, before their review.
# The amended section replaces the old one wherever the backlog is read (claims backlog/AMEND.md, last one wins);
# a claimed task's record and claim take the new Paths and Verify, so the merge gate checks the new scope.
# Why (MLB hackathon, v5 week): a fix had to touch fixtures and tests the plan missed, `uak plan` refused to
# republish the task, and the only way out was a new task or edits outside Paths.
plan_amend_mutate() {
  # A plan written on Windows is CRLF: "## PB-030\r" was an invalid ID and a list-form Verify kept a \r that broke
  # the gate's bash -c (portability audit, Oct 2026). Read an LF copy.
  [ "$PLAN_FILE" = "$TXROOT/plan-lf.md" ] || { tr -d '\r' < "$PLAN_FILE" > "$TXROOT/plan-lf.md" && coord_fold_backlog "$TXROOT/plan-lf.md" && PLAN_FILE="$TXROOT/plan-lf.md"; }
  local id st c e old_p new_p old_v new_v changes=
  for id in $plan_ids; do
    valid_id "$id" || die "Invalid ID in plan: $id"
    [ "$(awk -v id="$id" '/^## / && $2==id {n++} END {print n+0}' "$BACKLOG")" -eq 1 ] || conflict "$id is not in the backlog: publish it with uak plan FILE (no --amend)."
    [ "$(awk -v id="$id" '/^## / && $2==id {n++} END {print n+0}' "$PLAN_FILE")" -eq 1 ] || die "$id appears more than once in $PLAN_FILE."
    for key in Priority "Paths" "Depends on" "Verify"; do
      [ -n "$(ID=$id BACKLOG=$PLAN_FILE task_field "$key")" ] || die "$id needs $key."
    done
    ! e=$(verify_parse_error "$(ID=$id BACKLOG=$PLAN_FILE task_field Verify)") ||
      die "$id's Verify does not parse ($e): check its quotes. The merge gate runs it with bash -c."
    plan_reads_check "$id" "$(ID=$id BACKLOG=$PLAN_FILE task_field Reads)"
    st=$(field "$TX/tasks/$id.md" State); st=${st:-AVAILABLE}
    case "$st" in
      AVAILABLE|CLAIMED|BLOCKED) ;;
      # A REVIEW task whose current SHA was rejected may be amended: it goes back to CLAIMED and its owner runs done
      # again. Why (Hacktoberfest): "a reviewer rejects it first" never made amend possible (a reject kept REVIEW),
      # so the human merged on GitHub over the reject instead.
      REVIEW) [ "$(field "$TX/reviews/$id.md" Verdict)" = reject ] && [ -n "$(field "$TX/tasks/$id.md" Task-Tip)" ] &&
                [ "$(field "$TX/reviews/$id.md" SHA)" = "$(field "$TX/tasks/$id.md" Task-Tip)" ] ||
                conflict "$id is in REVIEW: its review covers the old criteria. Once a reviewer rejects its current SHA, amend moves it back to CLAIMED; more work after INTEGRATED is uak followup $id."
              put "$TX/tasks/$id.md" State CLAIMED; [ ! -f "$TX/claims/$id.md" ] || put "$TX/claims/$id.md" State CLAIMED;;
      *) conflict "$id is $st: more work on it is uak followup $id --title TEXT.";;
    esac
    new_p=$(ID=$id BACKLOG=$PLAN_FILE task_field Paths); new_v=$(ID=$id BACKLOG=$PLAN_FILE task_field Verify)
    plan_regions_check "$id" "$new_p"
    old_p=$(ID=$id task_field Paths); old_v=$(ID=$id task_field Verify)
    # New Paths must not take files of other live claims or of OWNERS rows (same checks as a claim). Only the Paths
    # the amend adds are checked against the claims: an amend that keeps them (Depends, criteria) passes a claim under
    # them. Why (UAK-019): UAK-006's new Depends waited for UAK-008, claimed under the same Paths, to integrate.
    ( ID=$id; normalize_paths "$new_p" > "$TXROOT/paths-request" || die "Invalid Paths for $id."
      check_owners
      normalize_paths "$old_p" > "$TXROOT/paths-old" 2>/dev/null || : > "$TXROOT/paths-old"
      grep -vxF -f "$TXROOT/paths-old" "$TXROOT/paths-request" > "$TXROOT/paths-added" || :
      [ ! -s "$TXROOT/paths-old" ] || [ -s "$TXROOT/paths-added" ] || exit 0
      [ -s "$TXROOT/paths-old" ] || cp "$TXROOT/paths-request" "$TXROOT/paths-added"
      for c in "$TX"/claims/*.md; do
        [ -f "$c" ] && [ "$(field "$c" ID)" != "$id" ] || continue
        # A task amended in the same file counts with its NEW Paths, so an amend that drops a file frees it for another
        # in the file whatever their order. Why (v6.1.0 session): four amends had to run in a fixed order.
        other=$(field "$c" ID); other_p=$(field "$c" Paths)
        if printf '%s\n' "$plan_ids" | grep -qx "$other"; then other_p=$(ID=$other BACKLOG=$PLAN_FILE task_field Paths); fi
        normalize_paths "$other_p" > "$TXROOT/other-paths" || continue
        ! overlaps "$TXROOT/paths-added" "$TXROOT/other-paths" || {
          # An AVAILABLE task holds no reservation: its amend publishes and its claim waits (the claim gate decides).
          # Why (v6.1.0 session): UAK-038 (AVAILABLE) was refused twice for tasks only waiting for review.
          [ "$st" != AVAILABLE ] || { say "$id's new Paths overlap $other (CLAIMED/REVIEW): its claim will wait for it"; continue; }
          conflict "The new Paths of $id overlap $other (claimed by $(field "$c" Owner)): split the work or ask them."; }
      done ) || exit $?
    [ "$PLAN_CHECKING" != yes ] || continue
    if [ -f "$TX/tasks/$id.md" ] && [ "$st" != AVAILABLE ]; then
      put "$TX/tasks/$id.md" Paths "$(one_line "$new_p")"; put "$TX/tasks/$id.md" Verify "$(one_line "$new_v")"
      [ ! -f "$TX/claims/$id.md" ] || { put "$TX/claims/$id.md" Paths "$(one_line "$new_p")"; put "$TX/claims/$id.md" Verify "$(one_line "$new_v")"; }
    fi
    changes="$changes $id"
    [ "$old_p" = "$new_p" ] || changes="$changes Paths: $old_p → $new_p;"
    [ "$old_v" = "$new_v" ] || changes="$changes Verify changed;"
    msg_append "task:$id" info "$id" "$id amended by $HUMAN: Paths $(one_line "$new_p") · Verify $(one_line "$new_v"). uak status --task $id; the merge gate checks the new Paths."
  done
  [ "$PLAN_CHECKING" != yes ] || return 0
  # Why (UAK-050): a first amend of tasks that live only in main's TASKS.md found no backlog/ directory and wrote nothing.
  mkdir -p "$TX/backlog"
  [ -f "$TX/backlog/AMEND.md" ] || printf '%s\n' '# Amended tasks (uak plan --amend)' '' \
    'Append-only; the last section of an ID replaces its section in the backlog. Why: Paths can grow before review.' '' > "$TX/backlog/AMEND.md"
  awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {on=1} /^# / {on=0} on {print}' "$PLAN_FILE" >> "$TX/backlog/AMEND.md"
  if grep -Eq '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; then
    [ -f "$TX/backlog/OWNERS.md" ] || printf '%s\n' '# Owners published on claims' '' '| Pattern | Owner task |' '|---|---|' > "$TX/backlog/OWNERS.md"
    grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE" >> "$TX/backlog/OWNERS.md"
  fi
  ID=
  [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n\nCoordination decisions on the claims branch.\n" > "$TX/DECISIONS.md"
  printf '%s\n' "- $NOW | plan --amend | $HUMAN/$AGENT | amended:$(one_line "$changes" | tr '|' '/') | Why: scope or criteria fixed before review" >> "$TX/DECISIONS.md"
}
# `plan FILE --check` (UAK-125): the publish's own validations, run to the end with die/conflict recording their
# message instead of exiting, and nothing written: the writes after them return early while PLAN_CHECKING is yes.
# Why (2026-11-20 and 21): a plan failed at publish twice for one error each, and publishing is the human's step.
plan_check_run() {
  local n problems="$TXROOT/plan-problems"
  : > "$problems"; rm -f "$TXROOT/plan-waits.out"
  die() { printf 'ERROR: %s\n' "$*" >> "$problems"; }
  conflict() { printf 'CONFLICT: %s\n' "$*" >> "$problems"; }
  PLAN_CHECKING=yes
  plan_mutate
  plan_ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$PLAN_FILE")
  for ID in $plan_ids; do
    for dep in $(BACKLOG=$PLAN_FILE task_field "Depends on" | grep -Eo '[A-Z][A-Z0-9]*-[0-9]+'); do
      awk -v id="$dep" '/^## / && $2==id {f=1} END {exit !f}' "$BACKLOG" "$PLAN_FILE" ||
        printf "ERROR: %s's Depends on names %s, which is neither in the backlog nor in this file.\n" "$ID" "$dep" >> "$problems"
    done
  done
  [ -z "${DONE_HINT:-}" ] || say "$DONE_HINT"
  n=$(wc -l < "$problems" | tr -d ' ')
  [ "$n" -gt 0 ] || [ ! -s "$TXROOT/plan-waits.out" ] || cat "$TXROOT/plan-waits.out"
  if [ "$n" -gt 0 ]; then
    cat "$problems" >&2
    say "PLAN CHECK FAILED: $n problem(s); nothing was written. The publish stops at its first one." >&2
    exit 2
  fi
  say "OK plan --check | $(printf '%s\n' $plan_ids | wc -l | tr -d ' ') tasks would be published"
  say "Not promised: the board can change between this check and the publish (a claim, another plan); nothing was written."
  exit 0
}
# UAK-224: which tasks of the plan will wait for which, what to write instead, how long the plan takes. The reader is the
# agent that has just written the plan: every line says what will happen and what to write, ready to paste. Notices only:
# the plan is still published and the exit code does not change. Two of the plan, or one of the plan and one live on the
# board (CLAIMED, BLOCKED, REVIEW), that hold the same file or region and are not ordered by `Depends on`. The paths are
# normalized by the shell like every claim, the graph and the regions are one Python run (each shared file read once from
# the base, never once per pair). UAK_PLAN_AGENTS=N adds the hours with N agents; `uak --json plan FILE --check` (or
# UAK_PLAN_JSON=1) adds one line PLAN_JSON {...} with the same as fields.
plan_waits_notice() {
  local d="$TXROOT/plan-waits" id c st live=0 want=0 py
  case "${UAK_JSON_META:-}${UAK_PLAN_JSON:-}" in '') ;; *) want=1;; esac
  rm -rf "$d"; mkdir -p "$d"; : > "$d/live.tsv"
  for id in $plan_ids; do
    normalize_paths "$(ID=$id BACKLOG=$PLAN_FILE task_field Paths)" > "$d/p.$id" 2>/dev/null || rm -f "$d/p.$id"
  done
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    id=$(field "$c" ID); st=$(field "$c" State)
    case "$st" in CLAIMED|BLOCKED|REVIEW) ;; *) continue;; esac
    printf '%s\n' "$plan_ids" | grep -qx "$id" && continue
    normalize_paths "$(field "$c" Paths)" > "$d/l.$id" 2>/dev/null || continue
    printf '%s\t%s\t%s\n' "$id" "$(field "$c" Owner)" "$st" >> "$d/live.tsv"; live=$((live + 1))
  done
  # A task already INTEGRATED is satisfied: whoever depends on it is not waiting for it, and what it depends on is no order.
  : > "$d/integrated"
  for c in "$TX"/tasks/*.md; do
    [ -f "$c" ] || continue
    [ "$(field "$c" State)" = INTEGRATED ] || continue
    c=${c##*/}; printf '%s\n' "${c%.md}" >> "$d/integrated"
  done
  [ "$(printf '%s\n' $plan_ids | wc -l | tr -d ' ')" -gt 1 ] || [ "$live" -gt 0 ] || [ "$want" = 1 ] || return 0
  # The interpreter is found here, not by regions_py, and regions.py is named in the environment and not in the command
  # line: a plan of bare paths never starts regions.py (test_region_claims), and this run only needs it for a shared file.
  if [ -z "${UAK_REGIONS_PY:-}" ]; then
    for py in python3 python py; do
      "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 && { UAK_REGIONS_PY=$py; break; }
    done
  fi
  [ -n "${UAK_REGIONS_PY:-}" ] || { say "PLAN: no Python 3.8+ found, so the waits and the hours of this plan were not computed."; return 0; }
  # A check with problems says only the problems (a plan that stops at its first one has no waits worth reading yet).
  [ "${PLAN_CHECKING:-no}" != yes ] || exec 3>&1 1>"$TXROOT/plan-waits.out"
  UAK_WAITS_REGIONS="$UAK_BIN/lib/regions.py" "$UAK_REGIONS_PY" - "$PLAN_FILE" "$BACKLOG" "$d" "$TX" "$BASE" "$UAK_REGIONS_PY" "${UAK_PLAN_AGENTS:-}" "$want" <<'PY' || say "PLAN: the waits and the hours of this plan could not be computed."
import json, os, re, subprocess, sys, tempfile
plan_file, backlog_file, d, tx, base_ref, regions_py, agents, want_json = sys.argv[1:9]
regions_script = os.environ.get("UAK_WAITS_REGIONS", "")
try:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
except (AttributeError, ValueError):
    pass
KEYS = ("Priority", "Paths", "Reads", "Depends on", "Verify", "Next step", "Estimate", "Acceptance", "Tests", "Type")


def parse(path):
    out, cur, key = {}, None, None
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().replace("\r", "").split("\n")
    except OSError:
        return out
    for ln in lines:
        m = re.match(r"^## ([A-Z][A-Z0-9]*-\d+)", ln)
        if m:
            cur, key = m.group(1), None
            out[cur] = {}
            continue
        if re.match(r"^#{1,2} ", ln):
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r"^ {0,1}-\s+([A-Za-z][A-Za-z -]*?):\s*(.*)$", ln.replace("**", ""))
        if m and m.group(1) in KEYS:
            key = m.group(1)
            out[cur][key] = m.group(2)
        elif key:
            out[cur][key] += "\n" + ln
    return out


plan, board = parse(plan_file), parse(backlog_file)
order = list(plan)
live = {}
for ln in open(os.path.join(d, "live.tsv"), encoding="utf-8", errors="replace").read().splitlines():
    f = ln.split("\t")
    if len(f) >= 3 and f[0] not in plan:
        live[f[0]] = {"owner": f[1], "state": f[2]}


def entries(tid, kind):
    p = os.path.join(d, kind + "." + tid)
    if not os.path.exists(p):
        return []
    out = []
    for ln in open(p, encoding="utf-8", errors="replace").read().splitlines():
        if ln:
            out.append(tuple(ln.split("\t", 1)) if "\t" in ln else (ln, ""))
    return out


held = {t: entries(t, "p") for t in order}
held.update({t: entries(t, "l") for t in live})
sect = lambda t: plan.get(t) or board.get(t) or {}
integrated = set(open(os.path.join(d, "integrated"), encoding="utf-8", errors="replace").read().split())
dep_cache = {}


def deps_of(t):
    """What t depends on, whoever t is: a task of the plan, a live one or any other task of the board; an integrated one depends on nothing now."""
    if t not in dep_cache:
        dep_cache[t] = set() if t in integrated else set(re.findall(r"[A-Z][A-Z0-9]*-\d+", re.sub(r"\([^)]*\)", "", sect(t).get("Depends on", ""))))
    return dep_cache[t]


def ov(x, y):
    (px, sx), (py, sy) = x, y
    if px == "." or py == "." or px.startswith(py + "/") or py.startswith(px + "/"):
        return True
    if px != py:
        return False
    if sx == "" or sy == "":
        return True
    kx = ky = ""
    nx, ny = sx, sy
    if re.match(r"(block|new):", sx):
        kx, nx = sx.split(":", 1)
    if re.match(r"(block|new):", sy):
        ky, ny = sy.split(":", 1)
    if kx == "block" or ky == "block":
        return nx == ny if kx == ky else True
    if kx == "new" and ky == "new":
        return nx == ny
    if nx.startswith("row:") or ny.startswith("row:"):
        return nx == ny
    return nx == ny or nx.startswith(ny + ".") or ny.startswith(nx + ".")


def where(x, y):
    (px, _), (py, _) = x, y
    if px == py or py == ".":
        return px
    if px == ".":
        return py
    return px if px.startswith(py + "/") else py


closure = {}


def above(t):
    """Every task t waits for, through tasks of the plan, live ones and any other of the board; an integrated task is neither waited for nor a way through."""
    if t not in closure:
        out, stack = set(), list(deps_of(t))
        while stack:
            u = stack.pop()
            if u in out or u in integrated:
                continue
            out.add(u)
            stack.extend(deps_of(u))
        closure[t] = out
    return closure[t]


def ordered(a, b):
    return a in above(b) or b in above(a)


groups, pair_rows = {}, []
every = order + list(live)
for i, a in enumerate(every):
    for b in every[i + 1:]:
        if a in live and b in live or ordered(a, b):
            continue
        files = {}
        for x in held[a]:
            for y in held[b]:
                if ov(x, y):
                    files.setdefault(where(x, y), []).append((x, y))
        for fl, hits in files.items():
            g = groups.setdefault(fl, {"tasks": [], "pairs": [], "hits": []})
            g["pairs"].append((a, b))
            g["hits"].extend((a, b, x, y) for x, y in hits)
            for t in (a, b):
                if t not in g["tasks"]:
                    g["tasks"].append(t)
            pair_rows.append((a, b, fl))


# ---- the base: real names, the regions of each shared file (read once per file)
tree = None


def base_tree():
    global tree
    if tree is None:
        tree = {}
        try:
            subprocess.run(["git", "-C", tx, "fetch", "-q", "origin", "refs/heads/%s:refs/uak/plan-base" % base_ref], check=True, capture_output=True, timeout=120)
            r = subprocess.run(["git", "-C", tx, "ls-tree", "-r", "--name-only", "-z", "refs/uak/plan-base"], check=True, capture_output=True, timeout=120)
            for n in r.stdout.decode("utf-8", "surrogateescape").split("\0"):
                if n:
                    tree[n.lower()] = n
        except Exception:
            tree = {}
    return tree


def real_of(fl):
    t = base_tree()
    if fl in t:
        return t[fl], "file"
    if any(k.startswith(fl.rstrip("/") + "/") for k in t):
        return fl, "dir"
    return fl, ("new" if t else "unread")


def regions_of(fl):
    """(real, regions[(name)], why) : why is empty when the file can be held by region."""
    real, kind = real_of(fl)
    if kind == "dir":
        return real, [], "it is a directory"
    if kind == "new":
        return real, [], "it does not exist in %s yet" % base_ref
    if kind == "unread":
        return real, [], "the base branch %s could not be read" % base_ref
    try:
        data = subprocess.run(["git", "-C", tx, "show", "refs/uak/plan-base:" + real], check=True, capture_output=True, timeout=60).stdout
    except Exception:
        return real, [], "it could not be read from %s" % base_ref
    if b"\0" in data:
        return real, [], "it is not text"
    with tempfile.TemporaryDirectory(prefix="uak-waits-") as tmp:
        p = os.path.join(tmp, "f")
        open(p, "wb").write(data)
        r = subprocess.run([regions_py, regions_script, "list", p, "--as", real],
                           capture_output=True, timeout=120)
    if r.returncode != 0:
        why = r.stdout.decode("utf-8", "replace").strip().splitlines()
        return real, [], "it does not parse" + (": %s" % clip(why[0].replace(p, real).rstrip(".")) if why else "")
    names = [l.split("\t")[0] for l in r.stdout.decode("utf-8", "replace").splitlines() if l]
    if not names:
        return real, [], "it has no function, class, block or table row to hold"
    return real, names, ""


def show(spec):
    return "#" + spec


def pathw(name):
    """A file name as Paths must have it: the # of a name is written \\#."""
    return name.replace("#", "\\#")


def writable(name):
    """Paths splits at a comma, expands braces, drops backticks and reads a backslash as a slash: no entry can spell such a name."""
    return not re.search(r"[,{}`\\]|\s\([^)]*\)$", name)


def clip(text, n=160):
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0] if " " in text[:n] else text[:n]
    return cut.rstrip(" ,;:(") + "\u2026"


def entry(real, names):
    return pathw(real) + ",".join(show(n) for n in names)


def named(tid, names):
    text = "\n".join(sect(tid).get(k, "") for k in ("Acceptance", "Next step"))
    have, out = set(names), []
    for tok in re.findall(r"`([^`\n]+)`", text):
        t = tok.strip().lstrip("#")
        t = re.sub(r"\(\)$", "", t)
        if not t or " " in t:
            continue
        for c in (t, "row:" + t, "block:" + t):
            if c in have and c not in out:
                out.append(c)
                break
    return out


def raw_entry(tid, fl):
    """The entry of the task's own Paths that holds fl, as the plan has it (None when it is a pattern or a list in braces), and whether it is broader than the file."""
    raw = sect(tid).get("Paths", "")
    parts, depth, cur = [], 0, ""
    for ch in raw.split("\n")[0]:
        if ch == "{":
            depth += 1
        if ch == "}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    for p in parts:
        q = re.sub(r"\s+\([^)]*\)$", "", p.strip().strip("`"))
        if "#" in q.replace("\\#", ""):
            continue
        n = q.replace("\\#", "\x03").replace("\\", "/")
        n = re.sub(r"^(\./)+", "", n).rstrip("/").lower().replace("\x03", "#")
        if n == fl or fl.startswith(n + "/") or n == ".":
            return p.strip(), n != fl
    return None, False


def own_entry(tid, fl):
    """(the entry the task holds fl through, as written; whether it is broader than the file)."""
    if tid in plan:
        raw, broad = raw_entry(tid, fl)
        if raw:
            return raw, broad
    for x in held[tid]:
        if ov(x, (fl, "")) and x[0] != fl:
            return pathw(real_of(x[0])[0]) + "/", True
    return pathw(real_of(fl)[0]), False


def holds_text(tid, fl):
    whole = [x for x in held[tid] if ov(x, (fl, "")) and x[1] == ""]
    if whole:
        return "whole"
    return ",".join(show(x[1]) for x in held[tid] if x[0] == fl and x[1]) or "whole"


def say(s):
    print(s)


try:
    listing = "%s %s" % (os.path.basename(regions_py), os.path.relpath(regions_script).replace("\\", "/"))
except ValueError:
    listing = "%s %s" % (os.path.basename(regions_py), regions_script)
fixes = []
CAVEAT = "check these are what it edits"
ORDER = "one of them must wait, or order them with `Depends on`"
for fl, g in groups.items():
    tasks = sorted(g["tasks"], key=lambda t: every.index(t))
    real, names, why = regions_of(fl)
    if not why and not writable(real):
        names, why = [], "its name has a comma, a brace, a backtick or a backslash, which no entry of Paths can spell"
    wr = pathw(real)
    mine = [t for t in tasks if t not in live]
    hold = {t: holds_text(t, fl) for t in tasks}
    ent = {t: own_entry(t, fl) for t in tasks}
    broad = any(ent[t][1] for t in tasks)
    if broad:  # a task holds a directory of the file: each one is named by what it wrote
        for t in tasks:
            if hold[t] == "whole":
                hold[t] = "`%s`" % ent[t][0]
    pp = [p for p in g["pairs"] if p[0] not in live and p[1] not in live]
    side = [t for t in mine if any(t in p for p in pp)]

    def phrase(h, plural=False):
        return "%s %s" % ("hold" if plural else "holds", h if h.startswith("`") else "it " + h)
    parts = []
    if pp:
        kinds = []
        for h in [hold[t] for t in side]:
            if h not in kinds:
                kinds.append(h)
        said_ = []
        for h in kinds:
            ts = [t for t in side if hold[t] == h]
            said_.append("%s %s" % (", ".join(ts) if len(ts) <= 4 else "%s, ... (%d tasks)" % (", ".join(ts[:3]), len(ts)), phrase(h, len(ts) != 1)))
        parts.append("; ".join(said_) + "; none depends on another, so they are built one after the other, in the order of the plan (%d pair%s)" % (len(pp), "" if len(pp) == 1 else "s"))
    on_board = []
    for l in [t for t in tasks if t in live]:
        who = [t for t in mine if any(l in p and t in p for p in g["pairs"])]
        on_board.append("%s (live, %s, %s) %s, so %s will wait for it" % (l, live[l]["owner"], live[l]["state"], phrase(hold[l]), ", ".join(who)))
    say("WAIT %s: %s" % (wr, "; ".join(parts + on_board)))
    taken = set(x[1] for t in tasks for x in held[t] if x[0] == fl and x[1] and not x[1].startswith("new:"))
    wholes = [t for t in tasks if hold[t] == "whole" or hold[t].startswith("`")]
    # two tasks that hold the same region: there is nothing to narrow, one of them has to move
    said = set()
    for a_, b_, x, y in g["hits"]:
        if x[1] and y[1] and (a_, b_, x[1], y[1]) not in said:
            said.add((a_, b_, x[1], y[1]))
            spec = x[1] if x[1] == y[1] else "%s and #%s" % (show(x[1]), y[1])
            say("  FIX %s and %s%s both hold `%s%s`: one of them takes a function or block of its own (`%s#new:NAME` for what a task adds), or make one of them `Depends on` the other." % (a_, b_, " (live)" if b_ in live or a_ in live else "", wr, show(x[1]) if x[1] == y[1] else show(x[1]) + "` and `" + wr + show(y[1]), wr))
            fixes.append({"task": a_, "with_task": b_, "file": real, "replace": None, "with": None, "how": "same-region", "region": spec, "live": a_ in live or b_ in live})
    if not wholes:
        continue
    if why:
        say("  FIX %s: `%s` cannot be held by region (%s): give each task its own new file, or make one of them `Depends on` the other." % (", ".join(wholes), wr, why))
        for t in wholes:
            fixes.append({"task": t, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "not-holdable", "why": why, "live": t in live,
                          "other_ways": ["a new file per task", "Depends on"]})
        continue
    dirs = [t for t in wholes if ent[t][1]]
    if dirs:
        # the directory's task wrote no entry on this file: it is told about the directory it wrote, never about a path of its own
        for t in dirs:
            others = [u for u in tasks if u != t and any(t in p and u in p for p in g["pairs"])]
            say("  FIX %s%s holds the directory `%s`, which covers `%s` of %s: list the files of it that the task edits one by one in its Paths instead of `%s`%s, or order the tasks with `Depends on`." % (
                t, " (live, %s)" % live[t]["owner"] if t in live else "", ent[t][0], wr, ", ".join(others), ent[t][0], " (the human runs `uak plan FILE --amend` for a live task)" if t in live else ""))
            fixes.append({"task": t, "with_task": others, "file": real, "replace": ent[t][0], "with": None, "how": "directory", "why": "it holds the directory %s" % ent[t][0], "live": t in live})
        continue
    # what each task's own words name: a region named by two tasks (or held by another) is offered to none, so the entries offered never overlap
    want = {t: named(t, names) for t in wholes}
    picks, clash = {t: [] for t in wholes}, {t: [] for t in wholes}
    for t in wholes:
        for n in want[t]:
            b_ = None
            for u in tasks:
                if u == t:
                    continue
                theirs = want[u] if u in want else [x[1] for x in held[u] if x[0] == fl and x[1] and not x[1].startswith("new:")]
                if any(ov((fl, n), (fl, s_)) for s_ in theirs):
                    b_ = u
                    break
            if b_ is None:
                picks[t].append(n)
            else:
                clash[t].append((n, b_))
    told = set()
    unnamed, shown = [], 0
    for t in wholes:
        mine_n = picks[t]
        if not mine_n and clash[t]:
            for b_ in sorted({b for _, b in clash[t]}, key=tasks.index):
                ns = ", ".join("`%s`" % show(n) for n, bb in clash[t] if bb == b_)
                key = (frozenset((t, b_)), ns)
                if b_ in want and key not in told:
                    say("  FIX %s and %s: both name %s of `%s`: %s." % (tuple(sorted((t, b_), key=tasks.index)) + (ns, wr, ORDER)))
                elif b_ not in want:
                    say("  FIX %s: %s of `%s` %s held by %s: %s." % (t, ns, wr, "is" if ns.count("`") == 2 else "are", b_, ORDER))
                told.add(key)
                fixes.append({"task": t, "with_task": b_, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "same-named", "regions": [show(n) for n, bb in clash[t] if bb == b_], "live": t in live})
            continue
        if not mine_n:
            unnamed.append(t)
            continue
        rep, _ = raw_entry(t, fl)
        new = entry(real, mine_n)
        shown += t not in live
        loud = shown <= 3 or t in live
        if shown == 4 and t not in live:
            rest = [u for u in wholes if u not in live and picks[u]][3:]
            say("  FIX %s (%d more): each as above, from the regions its own text names (`%s list %s` lists them)." % (", ".join(rest[:3]) + (", ..." if len(rest) > 3 else ""), len(rest), listing, real))
        also = "".join(" `%s` is also %s %s: if both edit it, %s." % (show(n), "named by" if b_ in want else "held by", b_, ORDER) for n, b_ in clash[t])
        instead = "instead of `%s`" % rep if rep else "in place of the entry that holds `%s` (a pattern)" % wr
        if not loud:
            pass
        elif t in live:
            say("  FIX %s (live, %s): its Paths can be narrowed by an amend (the human runs `uak plan FILE --amend`): write `%s` %s (named in backticks in its text: ask %s whether these are what it edits).%s" % (t, live[t]["owner"], new, instead, live[t]["owner"], also))
        else:
            say("  FIX %s: in its Paths write `%s` %s (named in backticks in its text: %s).%s" % (t, new, instead, CAVEAT, also))
        fixes.append({"task": t, "file": real, "replace": rep, "with": new, "how": "regions", "regions": [show(n) for n in mine_n], "live": t in live, "amend": t in live})
    if unnamed:
        free = [n for n in names if not any(ov((fl, n), (fl, s)) for s in taken) and not any(ov((fl, n), (fl, s)) for u in picks for s in picks[u])]
        examples = sorted(free, key=lambda n: "." in n)[:5]
        who = [("%s (live, %s)" % (t, live[t]["owner"])) if t in live else t for t in unnamed]
        say("  FIX %s: %s text names no region of `%s`, so there is no entry to paste. `%s` can be held by region (%d regions; `%s list %s` lists them): each task must name only the regions IT edits (in backticks in its Acceptance or Next step, or in its Paths), and %s must name different ones%s. Syntax examples, NOT an answer for any task: %s." % (
            ", ".join(who) if len(who) <= 4 else "%s, ... (%d tasks)" % (", ".join(who[:3]), len(who)), "its" if len(who) == 1 else "their", wr, wr, len(names), listing, real,
            "it and the others on this file" if len(who) == 1 else "the tasks of this file",
            "; a live task is narrowed by an amend (the human runs `uak plan FILE --amend`)" if any(t in live for t in unnamed) else "", ", ".join(show(n) for n in examples)))
        for t in unnamed:
            fixes.append({"task": t, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "none-named", "why": "its text names no region of the file; the file has %d" % len(names),
                          "regions_count": len(names), "live": t in live})

# ---- the time
def pair_doc(a, b, fl):
    r = real_of(fl)[0]
    first, second = (b, a) if (b in live or (a not in live and every.index(b) < every.index(a))) else (a, b)
    return {"file": r, "tasks": [a, b], "live": a in live or b in live, "waits": second, "for": first,
            "fix": [x for x in fixes if x["file"] == r and x["task"] in (a, b)]}


def hours(s):
    s = (s or "").strip().lower()
    m = re.match(r"^~?\s*([0-9]+(?:[.,][0-9]+)?)\s*(.*)$", s)
    if not m:
        return None
    n, u = float(m.group(1).replace(",", ".")), m.group(2).strip()
    if re.match(r"^(h|hr|hrs|hour|hours|hora|horas)\b", u):
        return n
    if re.match(r"^(d|day|days|dia|dias|día|días)\b", u):
        return n * 8
    if u == "" or re.match(r"^(m|min|mins|minute|minutes|minuto|minutos)\b", u):
        return n / 60.0
    return None


def fmt(x):
    return str(int(round(x))) if abs(x - round(x)) < 1e-9 else ("%.1f" % x).rstrip("0").rstrip(".")


n = len(order)
est, unknown = {}, []
for t in order:
    raw = (plan[t].get("Estimate") or "").strip()
    h = hours(raw) if raw else None
    est[t] = h
    if h is None:
        unknown.append((t, raw))
pairs_plan = [(a, b, fl) for a, b, fl in pair_rows if a in plan and b in plan]
want = want_json == "1"
ag = int(agents) if agents.isdigit() and int(agents) > 0 else 0
if n < 2 or not (pairs_plan or any(plan[t].get("Estimate") for t in order) or ag or want):
    if want:
        print("PLAN_JSON " + json.dumps({"v": 1, "tasks": n, "pairs": [pair_doc(a, b, fl) for a, b, fl in pair_rows], "fixes": fixes, "chain": None, "hours": None, "width": None}))
    sys.exit(0)

idx = {t: i for i, t in enumerate(order)}
preds = {t: {u for u in above(t) if u in plan} for t in order}
rank, left = [], set(order)
while left:
    ready = [t for t in order if t in left and not (preds[t] & left)]
    if not ready:
        break
    rank.append(ready[0])
    left.discard(ready[0])
cyc = bool(left)
doc = {"v": 1, "tasks": n}
if not cyc:
    pos = {t: i for i, t in enumerate(rank)}
    kind = {}
    for t in order:
        for u in preds[t]:
            kind[(u, t)] = ("dependency", None)
    for a, b, fl in pairs_plan:
        u, v = (a, b) if pos[a] < pos[b] else (b, a)
        if (u, v) not in kind:
            kind[(u, v)] = ("wait", real_of(fl)[0])
    into = {t: [u for (u, v) in kind if v == t] for t in order}
    best = {}
    for t in rank:
        h = est[t] or 0.0
        cand = [(best[u][0], best[u][1], u) for u in into[t]]
        top = max(cand, key=lambda c: (c[0], c[1])) if cand else (0.0, 0, None)
        best[t] = (top[0] + h, top[1] + 1, top[2])
    end = max(rank, key=lambda t: (best[t][0], best[t][1]))
    chain = []
    while end:
        chain.append(end)
        end = best[end][2]
    chain.reverse()
    hops = [(chain[i], chain[i + 1], kind[(chain[i], chain[i + 1])]) for i in range(len(chain) - 1)]
    known = not unknown
    work = sum(est[t] for t in order) if known else None
    atbest = sum(est[t] for t in chain) if known else None
    waitfiles = sorted({k[1] for _, _, k in hops if k[0] == "wait"})
    waith = sum(est[a] or 0 for a, _, k in hops if k[0] == "wait") if known else None
    only = bool(hops) and all(k[0] == "wait" for _, _, k in hops)
    # width: the most tasks no one of which has to wait for another (Dilworth: tasks minus the best matching)
    succ = {t: set() for t in order}
    for (u, v) in kind:
        succ[u].add(v)
    reach = {}
    for t in reversed(rank):
        s = set()
        for v in succ[t]:
            s |= {v} | reach[v]
        reach[t] = s
    match = {}

    def aug(u, seen):
        for v in reach[u]:
            if v in seen:
                continue
            seen.add(v)
            if v not in match or aug(match[v], seen):
                match[v] = u
                return True
        return False
    width = n - sum(1 for u in order if aug(u, set()))
    sim = None
    if ag and known:
        done, started, running, t_now = {}, set(), [], 0.0
        while len(done) < n:
            for fin, t in [r for r in running if r[0] <= t_now + 1e-9]:
                done[t] = fin
            running = [r for r in running if r[1] not in done]
            ready = [t for t in order if t not in started and all(p in done for p in {u for (u, v) in kind if v == t})]
            ready.sort(key=lambda t: (-est[t], idx[t]))  # the longest of the ready tasks first, then the order of the plan
            for t in ready[:max(0, ag - len(running))]:
                started.add(t)
                running.append((t_now + est[t], t))
            if running:
                t_now = min(r[0] for r in running)
        sim = max(done.values())
    why = "; ".join("%s has %s" % (t, ("'%s', which is not hours (h, hour, d, min)" % raw) if raw else "no Estimate") for t, raw in unknown)
    if known:
        s = "%s h of work, %s h at best with any number of agents; the chain is %s" % (fmt(work), fmt(atbest), (", ".join(chain) if len(chain) <= 8 else ", ".join(chain[:4]) + ", ... (%d tasks), " % len(chain) + ", ".join(chain[-2:])))
        if waith:
            s += "; %s h of it is the wait for %s" % (fmt(waith), waitfiles[0] if len(waitfiles) == 1 else "%d files" % len(waitfiles))
    else:
        s = "no hours can be told: %s. The longest chain by order is %s" % (why, ", ".join(chain) if len(chain) <= 8 else ", ".join(chain[:4]) + ", ... (%d tasks), " % len(chain) + ", ".join(chain[-2:]))
    say("PLAN: " + s)
    say("PLAN: at most %d task%s can be built at the same time (the widest point of the plan)." % (width, "" if width == 1 else "s"))
    if only:
        say("PLAN: that chain is made only of shared paths (a wait, not a dependency: no `Depends on` joins them): holding regions instead of whole files would cut it; see the FIX lines above.")
    elif waitfiles and hops:
        say("PLAN: %d hop%s of that chain %s a wait for a shared path, not a dependency." % (sum(1 for _, _, k in hops if k[0] == "wait"), "" if sum(1 for _, _, k in hops if k[0] == "wait") == 1 else "s", "is" if sum(1 for _, _, k in hops if k[0] == "wait") == 1 else "are"))
    if ag:
        if known:
            say("PLAN: with %d agent%s: %s h (an estimate: when more tasks are ready than agents, the longest start first; no task is ever late)." % (ag, "" if ag == 1 else "s", fmt(sim)))
        else:
            say("PLAN: with %d agent%s: not told, the hours above are not known." % (ag, "" if ag == 1 else "s"))
    doc.update({"chain": {"tasks": chain, "hours": atbest, "wait_hours": waith, "wait_files": waitfiles, "only_shared_paths": only,
                          "hops": [{"from": a, "to": b, "kind": k[0], "file": k[1]} for a, b, k in hops]},
                "hours": {"work": work, "at_best": atbest, "agents": ag or None, "with_agents": sim,
                          "unknown": [{"task": t, "estimate": raw or None} for t, raw in unknown]},
                "width": width})
else:
    say("PLAN: the Depends on of this plan make a cycle among %s: no hours can be told." % ", ".join(sorted(left)))
    doc.update({"chain": None, "hours": None, "width": None})
doc["pairs"] = [pair_doc(a, b, fl) for a, b, fl in pair_rows]
doc["fixes"] = fixes
if want:
    print("PLAN_JSON " + json.dumps(doc))
PY
  [ "${PLAN_CHECKING:-no}" != yes ] || exec 1>&3 3>&-
}
plan_mutate() {
  # A plan written on Windows is CRLF: "## PB-030\r" was an invalid ID and a list-form Verify kept a \r that broke
  # the gate's bash -c (portability audit, Oct 2026). Read an LF copy.
  [ "$PLAN_FILE" = "$TXROOT/plan-lf.md" ] || { tr -d '\r' < "$PLAN_FILE" > "$TXROOT/plan-lf.md" && coord_fold_backlog "$TXROOT/plan-lf.md" && PLAN_FILE="$TXROOT/plan-lf.md"; }
  [ "$PLAN_CHECK" != yes ] || [ "${PLAN_CHECKING:-no}" = yes ] || plan_check_run
  [ "$(coord_source_field Plan-Channel main)" = claims ] ||
    conflict "Plan-Channel is not claims in .uak/PROJECT.md: publish the backlog by PR to $BASE."
  plan_ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$PLAN_FILE")
  [ -n "$plan_ids" ] || die "The file has no task sections: each starts with a line \"## PB-030 · Title\" (the ID as in TASKS.md, uppercase), then - **Priority:**, - **Paths:**, - **Verify:**."
  # Advisory hints (UAK-051): a task's own words that point outside its Paths. Never fails; absent until lint.sh has it.
  if type lint_paths_hint >/dev/null 2>&1; then lint_paths_hint "$PLAN_FILE" || true; fi
  # UAK-206: what the tasks' own words name that their Paths do not hold, and the tasks that are too wide. Advisory.
  if type plan_scope_hints >/dev/null 2>&1; then plan_scope_hints "$PLAN_FILE" || true; fi
  if [ "$PLAN_AMEND" = yes ]; then plan_amend_mutate; return; fi
  local e
  for ID in $plan_ids; do
    valid_id "$ID" || die "Invalid ID in plan: $ID"
    [ "$(awk -v id="$ID" '/^## / && $2==id {n++} END {print n+0}' "$BACKLOG" "$PLAN_FILE")" -eq 1 ] ||
      conflict "$ID already exists in the backlog or is duplicated. To change its Paths, Verify or criteria before review: uak plan FILE --amend."
    for key in Priority "Paths" "Depends on" "Verify"; do
      [ -n "$(BACKLOG=$PLAN_FILE task_field "$key")" ] || die "$ID needs $key."
    done
    ! e=$(verify_parse_error "$(BACKLOG=$PLAN_FILE task_field Verify)") ||
      die "$ID's Verify does not parse ($e): check its quotes. The merge gate runs it with bash -c."
    plan_regions_check "$ID" "$(BACKLOG=$PLAN_FILE task_field Paths)"
    plan_reads_check "$ID" "$(BACKLOG=$PLAN_FILE task_field Reads)"
  done
  # A task the claim would refuse for good (its Paths under another task's OWNERS row): said now, not at claim time.
  { cat "$BACKLOG"; printf '\n'; cat "$PLAN_FILE"; } > "$TXROOT/plan-backlog"
  { cat "$OWNERS" 2>/dev/null; grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; } > "$TXROOT/plan-owners"
  DONE_HINT=$(BACKLOG="$TXROOT/plan-backlog" OWNERS="$TXROOT/plan-owners" owner_conflicts $plan_ids | while IFS='|' read -r id pat owner; do
    printf 'PLAN WARNING: %s can never be claimed: its Paths fall under %s, owned by %s. Drop the path (uak plan FILE --amend), give the OWNERS row to %s, or make %s depend on %s.\n' "$id" "$pat" "$owner" "$id" "$owner" "$id"
  done)
  plan_waits_notice
  [ "$PLAN_CHECKING" != yes ] || return 0
  mkdir -p "$TX/backlog"
  [ -f "$TX/backlog/TASKS.md" ] || printf '%s\n' '# Backlog published on claims (uak plan)' '' \
    'Append-only; added to .uak/TASKS.md from main. Why: adding tasks never waits for a PR.' > "$TX/backlog/TASKS.md"
  awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {on=1} /^# / {on=0} on {print}' "$PLAN_FILE" >> "$TX/backlog/TASKS.md"
  if grep -Eq '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; then
    [ -f "$TX/backlog/OWNERS.md" ] || printf '%s\n' '# Owners published on claims' '' '| Pattern | Owner task |' '|---|---|' > "$TX/backlog/OWNERS.md"
    grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE" >> "$TX/backlog/OWNERS.md"
  fi
  ID=
  [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n\nCoordination decisions on the claims branch.\n" > "$TX/DECISIONS.md"
  printf '%s\n' "- $NOW | plan | $HUMAN/$AGENT | tasks added: $(printf '%s ' $plan_ids)| Why: backlog without PR (Plan-Channel: claims)" >> "$TX/DECISIONS.md"
  msg_append all info - "Backlog: new tasks $(printf '%s ' $plan_ids)published by $HUMAN. uak next shows them."
}
