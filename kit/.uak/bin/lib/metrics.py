#!/usr/bin/env python3
"""uak metrics: every speed number next to its instability number, from the claims branch (read-only).

    bash .uak/bin/uak metrics [--since DAYS] [--task ID] [--trend] [--json] [--claims DIR]

Reads claims only: the ledger files metrics/<day>-<machine>.tsv (UAK-116), tasks, worklog histories, queue, DECISIONS,
the backlog, the black box. One fetch (dash.snapshot, the reader `uak dash` uses), then passes over local files.
--claims DIR reads an extracted claims checkout instead of fetching (tests, autopsies).
Why (audit of v6.5.0, section 4; the human, 2026-11-20: "que todo sea medible y cuantificable para poder mejorar el kit"):
`stats` counts events but pairs no speed with its cost and has no per-command error rate or duration.
Python 3.8+ standard library only. Every count is "N of M"; a percentage appears only when M >= 20.
"""
import argparse
import bisect
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dash  # noqa: E402  (the shared claims reader: git helpers, fields, rows, snapshot)

MIN_PCT = 20          # fewer events than this: counts only, never a bare percentage
MANUAL_FROM = (6, 7, 0)   # the first kit version whose black box records manual notes (UAK-121)
TASK_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")


def day_of(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d")


def ratio(n, d):
    """'7 of 89', plus ' (8%)' only when the denominator reaches MIN_PCT."""
    s = "%d of %d" % (n, d)
    if d >= MIN_PCT:
        s += " (%d%%)" % round(100.0 * n / d)
    return s


def count(n, d):
    return {"n": n, "of": d}


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2.0


def p95(xs):
    xs = sorted(xs)
    if len(xs) < MIN_PCT:
        return None   # a 95th percentile of fewer than 20 samples is the maximum in disguise
    return xs[min(len(xs) - 1, int(0.95 * len(xs) + 0.999999) - 1)]


def lines_of(path):
    return dash.read(path).replace("\r", "").split("\n")


def history(wl_text):
    """'- epoch | STATE | actor | text | Harness: h | Model: m' → dicts, in time order."""
    out = []
    started = False
    for line in wl_text.replace("\r", "").split("\n"):
        if line.startswith("## History"):
            started = True
            continue
        if not started or not line.startswith("- "):
            continue
        p = line[2:].split(" | ")
        if len(p) < 4 or not p[0].strip().isdigit():
            continue
        text = p[3]
        harness = model = "unknown"
        for extra in p[4:]:
            if extra.startswith("Harness: "):
                harness = extra[9:].strip()
            elif extra.startswith("Model: "):
                model = extra[7:].strip()
        out.append({"epoch": int(p[0]), "state": p[1].strip(), "actor": p[2].strip(), "text": text.strip(),
                    "harness": harness, "model": model})
    out.sort(key=lambda e: e["epoch"])
    return out


def verdict_of(ev):
    m = re.match(r"review; (approve|reject)(?:; SHA ([0-9a-f]+))?(?:; reviewer ([^\s;]+)(?: \(checks (green|red|running|unknown)\))?)?(?:; cause ([^\s;]+))?(?: \(checks (green|red|running|unknown)\))?", ev["text"])
    if ev["state"] == "REVIEW" and m:
        return {"epoch": ev["epoch"], "verdict": m.group(1), "sha": (m.group(2) or "")[:7],
                "reviewer": m.group(3) or ev["actor"], "model": ev["model"], "cause": m.group(5) or "", "checks": m.group(4) or m.group(6) or ""}
    return None


def load(claims):
    """Everything the report needs, as plain structures. Nothing here touches the network."""
    c = Path(claims)
    # UAK-320: text that reaches the report from a person or an agent (a lesson's fields, a reject cause) is read as bytes (a bad
    # byte stays one, never U+FFFD) and passes the one cleaner once, here (lib/untrusted.py: control, hidden and bad bytes are `?`).
    untrusted = dash.ask_module("untrusted", "untrusted.py")

    def raw(path):
        try:
            return Path(path).read_bytes().decode("utf-8", "surrogateescape")
        except OSError:
            return ""

    tasks = {}
    for f in sorted((c / "tasks").glob("*.md")):
        fl = dash.fields(dash.read(f).replace("\r", ""))
        tid = fl.get("ID") or f.stem
        if not TASK_RE.match(tid):
            continue
        tasks[tid] = {"id": tid, "f": fl, "hist": []}
    wl_dir = c / "worklog"
    if wl_dir.is_dir():
        for f in sorted(wl_dir.glob("*.md")):
            text = raw(f).replace("\r", "")
            first = text.split("\n", 1)[0]
            m = re.search(r"[·]\s*([A-Z][A-Z0-9]*-\d+)\s*$", first)
            tid = m.group(1) if m else None
            if tid in tasks:
                evs = history(text)
                for e in evs:   # every word of an event (a verdict's cause is printed): plain printable text is left as it is
                    for k in ("state", "actor", "text", "harness", "model"):
                        if not re.fullmatch(r"[ -~]*", e[k]):
                            e[k] = untrusted.clean(e[k])
                tasks[tid]["hist"] += evs
    for t in tasks.values():
        t["hist"].sort(key=lambda e: e["epoch"])
    # The ledger: rows, and the "#sum" rows that stand for lines older than the per-file cap (counted, undated, no ms).
    ledger, sums = [], []
    for f in sorted((c / "metrics").glob("*.tsv")) if (c / "metrics").is_dir() else []:
        for line in lines_of(f):
            p = line.split("\t")
            if p[0] == "#sum" and len(p) >= 4:
                sums.append((p[1], p[2], dash.num(p[3])))
            elif len(p) >= 8 and not p[0].startswith("#"):
                ledger.append({"epoch": dash.num(p[0], None) if p[0].isdigit() else None, "cmd": p[1], "task": p[2],
                               "rc": p[3], "code": p[4], "ms": int(p[5]) if p[5].isdigit() else None,
                               "agent": p[6], "harness": p[7]})
    humans = set()   # identities with `Role: human` in meta/agents: a human recording under their own name
    for f in sorted((c / "meta" / "agents").glob("*.md")) if (c / "meta" / "agents").is_dir() else []:
        if dash.fields(dash.read(f).replace("\r", "")).get("Role") == "human":
            humans.add(f.stem)
    queue = []
    for f in sorted((c / "queue").glob("*.md")) if (c / "queue").is_dir() else []:
        fl = dash.fields(dash.read(f).replace("\r", ""))
        if fl.get("Reason"):
            queue.append({"task": fl.get("Task") or fl.get("ID") or f.stem, "reason": fl["Reason"],
                          "updated": dash.num(fl.get("Updated"))})
    allows = []
    planned = {}   # task -> when `plan` put it on the board (DECISIONS: "tasks added: A B"); older plans left no such line
    for line in lines_of(c / "DECISIONS.md"):
        p = line[2:].split(" | ") if line.startswith("- ") else []
        if len(p) >= 4 and p[1] == "plan" and p[0].isdigit() and p[3].startswith("tasks added:"):
            for tid in re.findall(r"[A-Z][A-Z0-9]*-\d+", p[3]):
                planned.setdefault(tid, int(p[0]))
        if len(p) >= 4 and p[1] == "allow":
            allows.append({"epoch": dash.num(p[0]), "kind": "tests" if p[3].startswith("test change") else "freeze"})
    followups = {}
    cur = None
    for line in lines_of(c / "backlog" / "TASKS.md"):
        m = re.match(r"^## ([A-Z][A-Z0-9]*-\d+)", line)
        if m:
            cur = m.group(1)
        m = re.match(r"^- \*\*Follow-up of:\*\*\s*([A-Z][A-Z0-9]*-\d+)", line)
        if m and cur:
            followups[cur] = m.group(1)
    manual = []   # black box lines of kind "manual" (UAK-121): "- time | kit | harness | mode | source | kind | ..."
    bb_versions = []   # (day, (major, minor, patch)) of every black box line: which kit versions wrote the box (UAK-136)
    bb = c / "blackbox"
    for f in sorted(bb.glob("*.md")) if bb.is_dir() else []:
        for line in lines_of(f):
            p = line[2:].split(" | ") if line.startswith("- ") else []
            vm = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", p[1].strip()) if len(p) >= 2 else None
            if vm:
                bb_versions.append((f.name[:10], tuple(int(x) for x in vm.groups())))
            if len(p) >= 6 and p[5].strip() == "manual":
                manual.append({"day": f.name[:10], "text": p[7].strip() if len(p) > 7 else ""})
    refusals = []   # refusals/*.md (UAK-208): "Task, Held-By, Holder, On, Refused"; ledgers older than the record have none
    for f in sorted((c / "refusals").glob("*.md")) if (c / "refusals").is_dir() else []:
        fl = dash.fields(dash.read(f).replace("\r", ""))
        if TASK_RE.match(fl.get("Task", "")) and fl.get("On") and fl.get("Refused", "").isdigit():
            refusals.append({"task": fl["Task"], "held_by": fl.get("Held-By", ""), "on": fl["On"], "epoch": int(fl["Refused"])})
    lessons = {}   # memory/LESSONS.md: "- N | epoch | agent | task | paths | text"; "forget #N" lines remove one
    number = re.compile(r"[0-9]{1,18}")   # a number is validated, not cleaned; longer or other digits: not a lesson
    for line in raw(c / "memory" / "LESSONS.md").split("\n"):
        line = line[:-1] if line.endswith("\r") else line   # a CRLF record: the CR is the line's end, not the text's
        p = line[2:].split(" | ") if re.match(r"^- [0-9]", line) else []
        if len(p) < 6:
            continue
        fm = re.match(r"^forget #([0-9]+)$", p[5].strip())
        if fm:
            lessons.pop(int(fm.group(1)), None)
        elif number.fullmatch(p[0].strip()) and number.fullmatch(p[1].strip()):
            clean = lambda v: untrusted.clean(v, 1000)   # every other field: the task, the paths and the text (the agent is not kept)
            lessons[int(p[0])] = {"id": int(p[0]), "epoch": int(p[1]), "task": clean(p[3]).strip(), "paths": clean(p[4]).strip(), "text": clean(p[5])}
    return {"planned": planned, "refusals": refusals, "lessons": lessons, "tasks": tasks, "ledger": ledger, "sums": sums, "queue": queue, "allows": allows, "followups": followups,
            "manual": manual, "humans": humans, "bb_versions": bb_versions}


def integrated_event(t):
    # A review after the merge (UAK-288) writes its event in the INTEGRATED state too: it is not the integration.
    ev = [e for e in t["hist"] if e["state"] == "INTEGRATED" and not e["text"].startswith("review after the merge;")]
    return ev[-1] if ev else None


def first_claim(t):
    ev = [e for e in t["hist"] if e["state"] == "CLAIMED"]
    return ev[0] if ev else None


def base_ref(root, claims_given):
    """The base branch ref to count direct commits on: the one dash.snapshot just fetched, else origin/main, else main."""
    if not root:
        return None
    base = os.environ.get("UAK_BASE", "main")
    remote = os.environ.get("UAK_REMOTE", "origin")
    cands = [] if claims_given else ["refs/uak/dash-base"]
    cands += ["refs/remotes/%s/%s" % (remote, base), "refs/heads/%s" % base]
    for ref in cands:
        if dash.run_git("rev-parse", "-q", "--verify", ref, cwd=root).returncode == 0:
            return ref
    return None


def base_subjects(root, ref):
    """{commit sha: subject} of the base's history, one git call; None when the base is not visible."""
    if not ref:
        return None
    out = dash.run_git("log", "--format=%H|%s", ref, cwd=root)
    if out.returncode != 0:
        return None
    return dict(l.split("|", 1) for l in out.stdout.decode("utf-8", "replace").splitlines() if "|" in l)


def subject_kind(tid, pr, sub):
    """What one base subject says about task `tid` (PR number `pr` or None): engine / forge when it is this task's merge,
    other when it is some other task's or PR's merge, none when it names neither."""
    if sub.startswith("Merge %s reviewed by " % tid):
        return "engine"
    if pr and (sub.startswith("Merge pull request #%s " % pr) or sub.endswith("(#%s)" % pr)):
        return "forge"
    if re.match(r"^Merge [A-Z][A-Z0-9]*-\d+ reviewed by ", sub) or sub.startswith("Merge pull request #") \
            or re.search(r"\(#\d+\)$", sub):
        return "other"
    return "none"


def merge_kind(t, subjects):
    """(kind, by_history): how the task's code reached the base. The Merge-Commit field is used when it names a commit of
    the base that is not another task's merge or another PR's (UAK-132 writes the task's own merge, or `unknown`); a field
    that is missing, `unknown`, not on the base or another task's merge is the one that is not trusted: then the kind is
    read from the base's history by subjects (engine = the gate's "Merge UAK-N reviewed by", forge = the task's PR number
    in a "Merge pull request #N" or squash "(#N)" subject, other = none found), and by_history is True.
    Why (review of UAK-117): on UAK-030 and UAK-013 the field named another task's merge."""
    tid = t["id"]
    pr_m = re.search(r"/pull/(\d+)", t["f"].get("PR", ""))
    pr = pr_m.group(1) if pr_m else None
    field = t["f"].get("Merge-Commit", "").strip()
    sub = subjects.get(field) if re.match(r"^[0-9a-f]{40}$", field) else None
    if sub is not None:
        k = subject_kind(tid, pr, sub)
        if k != "other":
            return (k if k in ("engine", "forge") else "other"), False
    forge = False
    for sub in subjects.values():
        k = subject_kind(tid, pr, sub)
        if k == "engine":
            return "engine", True
        forge = forge or k == "forge"
    return ("forge" if forge else "other"), True


def direct_commits(root, ref, cutoff=None):
    """(direct, all) first-parent commits on the base (those committed at or after `cutoff` when given): a merge, the root,
    or a squash-merged task PR is not direct. None only when the base is not visible (UAK-136: a window with no commit is 0 of 0)."""
    if not ref:
        return None
    out = dash.run_git("log", "--first-parent", "--format=%ct|%P|%s", ref, cwd=root)
    if out.returncode != 0:
        return None
    total = direct = 0
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        when, _, rest = line.partition("|")
        parents, _, subject = rest.partition("|")
        if cutoff is not None and (not when.isdigit() or int(when) < cutoff):
            continue
        total += 1
        if len(parents.split()) == 1 and not re.match(r"^[A-Z][A-Z0-9]*-\d{3,}", subject) \
                and not re.search(r"\(#\d+\)$", subject):
            direct += 1
    return (direct, total)


# ---- UAK-225: how parallel the work really was ------------------------------------------------------------------------
# Everything below is read from the task histories of the claims branch and, for false sharing only, from the merge commits of
# the base. Hours are real hours between two history times, rounded to one decimal at the end only.
LIVE = ("building", "review", "approved", "rework", "blocked", "unjudged")   # a task in one of these holds its paths
IN_REVIEW = ("review", "approved", "rework", "unjudged")                      # the task's State is REVIEW


def phases(t, now):
    """[(label, start, end)] from the history: building (CLAIMED), review (handed in, waiting for a verdict), rework (rejected,
    back with the owner: the state stays REVIEW), approved (waiting for the merge), blocked. A closed task leaves no open phase."""
    out, label, since = [], None, 0

    def close(at, ended=False):
        if label is not None and at > since:
            # handed in and integrated with no verdict: its wait for a review is not a wait for anybody's verdict
            out.append(("unjudged" if ended and label == "review" else label, since, at))

    for e in t["hist"]:
        st, tx = e["state"], e["text"]
        v = verdict_of(e)
        if st == "CLAIMED":
            new = "building"
        elif st == "REVIEW":
            new = "review" if tx.startswith("done") else "approved" if v and v["verdict"] == "approve" else \
                "rework" if v and v["verdict"] == "reject" else (label or "review")
        elif st in ("INTEGRATED", "CANCELLED", "AVAILABLE"):
            new = None
        else:
            new = "blocked"
        if new != label:
            close(e["epoch"], new is None)
            label, since = new, e["epoch"]
    if label is not None and t["f"].get("State") not in ("INTEGRATED", "CANCELLED", "AVAILABLE"):
        close(now)
    return out


def span_len(spans):
    """Total length of disjoint-or-not spans [(a, b)] (their union)."""
    total, end = 0, None
    for a, b in sorted(spans):
        if end is None or a > end:
            total += b - a
            end = b
        elif b > end:
            total += b - end
            end = b
    return total


def clip(spans, lo, hi):
    return [(max(a, lo), min(b, hi)) for a, b in spans if min(b, hi) > max(a, lo)]


# The engine's reserve (backlog.sh normalize_paths + overlaps), in Python, line by line: (path, region) entries; the path is
# folded, cut at its first glob segment, '.' for everything; a region is `NAME`, `block:NAME`, `new:NAME` or `row:KEY`.
# A Paths value the engine refuses (bad) gives no entry for the part it refuses, as the engine prints no line for it.
SHOWN = {}
ACCENTS = {ord(a): b for a, b in zip("ÁÉÍÓÚÜÑÀÈÌÒÙÂÊÎÔÛÇÃÕ", "áéíóúüñàèìòùâêîôûçãõ")}   # the engine's sed list, and no other letter
ASCII_UPPER = {c: c + 32 for c in range(65, 91)}
ROW_BAD = ",#|\\$\"()[]{};&<>*?!~^%'`"
SPEC_OK = (re.compile(r"^(block|new):[A-Za-z0-9_.$-]+$"), re.compile(r"^[A-Za-z_][A-Za-z0-9_]*:"),
           re.compile(r"^[A-Za-z_$][A-Za-z0-9_$-]*(\.[A-Za-z_$][A-Za-z0-9_$-]*)*$"))


def fold(name):
    """The name as the engine compares it: its accent list, then ASCII lower case (awk's tolower leaves other bytes alone)."""
    return name.translate(ACCENTS).translate(ASCII_UPPER)


def norm_path(p):
    """(shown, folded, glob) of one path as normalize_paths' norm(), or None when the engine refuses it."""
    p = p.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = re.sub(r"/+", "/", p)
    while "/./" in p:
        p = p.replace("/./", "/")
    if p.endswith("/."):
        p = p[:-2]
    if p.endswith("/"):
        p = p[:-1]
    if p == "" or p.startswith("/") or re.match(r"^[A-Za-z]:", p) or re.search(r"(^|/)\.\.(/|$)", p):
        return None
    keep, glob = [], False
    for seg in p.split("/"):
        if re.match(r"^\[.*\]$", seg):
            keep.append(seg)
        elif re.search(r"[*?\[]", seg):
            glob = True
            break
        else:
            keep.append(seg)
    shown = "/".join(keep) or "."
    return shown.replace("\x03", "#"), fold(shown).replace("\x03", "#"), glob


def expand_braces(p, emit):
    o = p.find("{")
    c = p[o:].find("}") if o >= 0 else -1
    if o < 0 or c < 0:
        emit(p)
        return
    for alt in p[o + 1:o + c].split("\x01"):
        expand_braces(p[:o] + alt + p[o + c + 1:], emit)


def reserve(paths):
    # The names as normalize_paths reads them (UAK-234, UAK-241): kept as written (only the path folds), a region when the
    # # is followed by a letter (any beyond ASCII), _ or $; a name the engine cannot hold gives no entry. The code points
    # no name or KEY holds are read from normalize_paths itself (UNSEEN, MARKS in backlog.sh), where they are written once.
    lists = getattr(reserve, "lists", None)
    if lists is None:
        try:
            src = (Path(__file__).resolve().parent / "backlog.sh").read_text(encoding="utf-8")
        except OSError:
            src = ""

        def spans(key):
            m = re.search(r"\b%s=\"([0-9A-F -]*)\"" % key, src)
            return [tuple(int(x, 16) for x in (w.split("-") * 2)[:2]) for w in m.group(1).split()] if m else []
        lists = reserve.lists = (spans("UNSEEN"), spans("MARKS"))

    def unseen(n, dot):
        """normalize_paths' unseen(): True when a character beyond ASCII cannot be seen (a byte that is not UTF-8 is a
        surrogate here, or U+FFFD when the text was read with errors="replace", which UNSEEN holds)."""
        start = True
        for ch in n:
            cp = ord(ch)
            if cp >= 0x80:
                if 0xD800 <= cp <= 0xDFFF or any(a <= cp <= b for a, b in lists[0]) or (start and any(a <= cp <= b for a, b in lists[1])):
                    return True
            start = dot and ch == "."
        return False

    def bad_name(n, how):
        """normalize_paths' whyname() is not empty: how is fn (Class.method), new (as written after new:) or block."""
        if how == "block":
            return not re.match(r"^[A-Za-z0-9_$.-]+$", n)
        dot = how == "fn"
        for part in (n.split(".") if dot else [n]):
            if part == "":
                return True
            for k, ch in enumerate(part):
                if ch < "\x80" and (not re.match(r"[A-Za-z0-9_$.-]", ch) or (dot and k == 0 and ch in "0123456789-")):
                    return True
        return unseen(n, dot)

    def bad_key(key):
        return not key or re.search(r"[\s\x00-\x1f\x7f]", key) or any(c in ROW_BAD for c in key) or unseen(key, False)

    out, prev, depth, buf = set(), "", 0, []
    for ch in paths or "":
        depth += ch == "{"
        depth -= ch == "}" and depth > 0
        buf.append("\x01" if ch == "," and depth > 0 else ch)

    def emit(p):
        n = norm_path(p)
        if n:
            SHOWN.setdefault(n[1], n[0])
            out.add((n[1], ""))

    kind = r"^[A-Za-z_][A-Za-z0-9_]*:"
    for s in "".join(buf).split(","):
        s = s.replace("`", "")
        # The engine's check reads bytes (LC_ALL=C): a blank beyond ASCII at the end stays in its name, which it refuses.
        c_read = re.sub(r"[ \t\n\r\f\v]+\([^)]*\)$", "", s.strip(" \t\n\r\f\v"))
        hidden = c_read != c_read.rstrip()
        s = re.sub(r"\s+\([^)]*\)$", "", s.strip()).replace("\\#", "\x03")
        h = s.find("#")
        path, spec = (s[:h], s[h + 1:]) if h >= 0 else (s, "")
        if h >= 0 and path == "":
            path = prev
        c = spec[:1]
        if h < 0 or (path != "" and (c == "" or (c < "\x80" and not re.match(r"[A-Za-z_$]", c))
                                    or (not re.match(kind, spec) and re.search(r"[/\\\x03]", spec)))):
            prev = s
            expand_braces(s, emit)
            continue
        if path == "":
            continue   # `#NAME` with no file before it: the engine refuses the whole value
        if hidden:
            continue
        if re.match(r"^(new:)?block:", spec):
            if bad_name(spec[spec.index("block:") + 6:], "block"):
                continue
        elif spec.startswith("new:") and not re.match(r"^new:(row|block):", spec):
            if bad_name(spec[4:], "new"):
                continue
        elif not re.match(kind, spec) and bad_name(spec, "fn"):
            continue
        item = re.match(r"^[A-Za-z_][A-Za-z0-9_]*:(?:new:)?item:(.*)$", spec)
        if item and not re.match(r"^(block|new|row):", spec):  # UAK-223: an entry of a list, its KEY as a row's
            if bad_key(item.group(1)):
                continue
        elif re.match(kind, spec) and not re.match(r"^(block|new|row):", spec):
            continue
        if re.match(r"^(new:)?row:", spec) and bad_key(spec[spec.index("row:") + 4:]):
            continue
        prev = path
        n = None if "{" in path else norm_path(path)
        if n is None or n[2] or n[1] == ".":
            continue
        SHOWN.setdefault(n[1], n[0])
        out.add((n[1], spec))
    return sorted(out)


def entry_overlap(x, y):
    """backlog.sh region_overlap on two (path, region) entries."""
    (px, sx), (py, sy) = x, y

    def _entry(s):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):(?:new:)?item:(.*)$", s)
        return (m.group(1), m.group(2)) if m and m.group(1) not in ("block", "new", "row") else None
    if px == "." or py == "." or px.startswith(py + "/") or py.startswith(px + "/"):
        return True
    if px != py:
        return False
    if not sx or not sy:
        return True
    ex, ey = _entry(sx), _entry(sy)  # UAK-223: entries by NAME and KEY; against anything else, NAME itself
    if ex and ey:
        return ex == ey
    sx, sy = ex[0] if ex else sx, ey[0] if ey else sy
    kx = ky = ""
    nx, ny = sx, sy
    if re.match(r"^(block|new):", sx):
        kx, nx = sx.split(":", 1)
    if re.match(r"^(block|new):", sy):
        ky, ny = sy.split(":", 1)
    if kx == "block" or ky == "block":
        return nx == ny if kx == ky else True
    if kx == "new" and ky == "new":
        return nx == ny
    if nx.startswith("row:") or ny.startswith("row:"):
        return nx == ny
    return nx == ny or nx.startswith(ny + ".") or ny.startswith(nx + ".")


def overlap_pairs(a, b):
    return [(x, y) for x in a for y in b if entry_overlap(x, y)]


def merge_index(subjects):
    """({task: sha of its engine merge}, {PR number: sha of its forge merge or squash}) from the base's subjects."""
    eng, forge = {}, {}
    for sha, sub in subjects.items():
        m = re.match(r"^Merge ([A-Z][A-Z0-9]*-\d+) reviewed by ", sub)
        if m:
            eng.setdefault(m.group(1), sha)
            continue
        m = re.match(r"^Merge pull request #(\d+) ", sub) or re.search(r"\(#(\d+)\)$", sub)
        if m:
            forge.setdefault(m.group(1), sha)
    return eng, forge


def merge_sha(t, subjects, index):
    """The commit of the base that brought the task's code, or None: its Merge-Commit when that is its own merge, else the
    base's history by subject (the same rule as merge_kind)."""
    tid = t["id"]
    pr_m = re.search(r"/pull/(\d+)", t["f"].get("PR", ""))
    pr = pr_m.group(1) if pr_m else None
    field = t["f"].get("Merge-Commit", "").strip()
    sub = subjects.get(field) if re.match(r"^[0-9a-f]{40}$", field) else None
    if sub is not None and subject_kind(tid, pr, sub) in ("engine", "forge"):
        return field
    return index[0].get(tid) or (index[1].get(pr) if pr else None)


# ---- the lines two merges changed, read from git -----------------------------------------------------------------------------
GIT_PLAIN = ("-c", "core.quotepath=off", "--literal-pathspecs")   # names come out as they are, not as "\303\251.txt"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
EVERYTHING = (1, 1 << 30)


def parse_log(text):
    """{sha: {"bad": bool, "files": {folded name: {"name", "status", "old", "new", "hunks"}}}} from a `git log -p -U0` with the
    format `@@@SHA`. A header it cannot read plainly (a quoted name) makes the commit "bad": nothing is guessed from it, and no
    hunk is ever given to the file before."""
    out, got, cur = {}, None, None
    for line in text.splitlines():
        if line.startswith("@@@"):
            got = out[line[3:]] = {"bad": False, "files": {}}
            cur = None
            continue
        if got is None:
            continue
        if line.startswith("diff --git "):
            cur = None
            rest = line[11:]
            n = (len(rest) - 5) // 2
            name = rest[2:2 + n] if n > 0 and rest[:2] == "a/" else ""
            if name and rest == "a/%s b/%s" % (name, name) and not rest.startswith('"'):
                key = fold(name)
                if key in got["files"]:
                    got["bad"] = True   # two names that fold to one: which is which cannot be told
                cur = got["files"].setdefault(key, {"name": name, "status": "M", "old": [], "new": [], "hunks": []})
            else:
                got["bad"] = True
            continue
        if cur is None:
            continue
        if line.startswith("new file mode"):
            cur["status"] = "A"
        elif line.startswith("deleted file mode"):
            cur["status"] = "D"
        elif line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            cur["old"], cur["new"] = [EVERYTHING], [EVERYTHING]
        else:
            m = HUNK.match(line)
            if m:
                oa, on, na, nn = (int(m.group(1)), 1 if m.group(2) is None else int(m.group(2)),
                                  int(m.group(3)), 1 if m.group(4) is None else int(m.group(4)))
                cur["hunks"].append((oa, on, na, nn))
                # A pure insertion after line n is the range (n, n + 1): it touches the lines around it.
                cur["old"].append((oa, oa + on - 1) if on else (oa, oa + 1))
                cur["new"].append((na, na + nn - 1) if nn else (na, na + 1))
    return out


def git_plain(git, *args, stdin=None):
    try:
        out = dash.run_git(*GIT_PLAIN, *args, cwd=git["root"], input=stdin)
    except RuntimeError:
        return None
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else None


def fetch_ranges(git, shas):
    """Put into the cache, with ONE `git log` for all of `shas`, the files each commit changed against its first parent and
    their old and new line ranges (None for a commit git cannot say, or that is the boundary of a shallow clone)."""
    cache = git["diffs"]
    todo = [s for s in shas if s not in cache]
    if not todo:
        return
    for s in todo:
        cache[s] = None   # until git says otherwise: a number that cannot be told stays "not known"
    text = git_plain(git, "log", "--no-walk=unsorted", "-m", "--first-parent", "-p", "--unified=0", "--no-color", "--no-ext-diff",
                     "--no-renames", "--format=@@@%H", "--stdin", stdin=("\n".join(todo) + "\n").encode())
    if text is None:
        return
    for sha, d in parse_log(text).items():
        if sha in cache and sha not in git["boundary"]:
            cache[sha] = d


def first_parent_order(git):
    """{sha: position} along the base's first parents, oldest first; None when it cannot be read."""
    if "order" not in git:
        text = git_plain(git, "log", "--first-parent", "--format=%H", git["ref"]) if git["ref"] else None
        git["order"] = None if text is None else {s: i for i, s in enumerate(reversed(text.split()))}
    return git["order"]


def file_chain(git, name, lo, hi):
    """The commits of the base's first-parent line from `lo` to `hi` (shas) that changed file `name`, oldest first, with their
    hunks: ONE `git log` per file (cached, and reused for any later range inside it). None when git cannot say."""
    order = git["order"]
    for a, b, chain in git["chains"].get(name, ()):
        if a <= order[lo] and order[hi] <= b:
            return chain
    text = git_plain(git, "log", "--first-parent", "-m", "-p", "--unified=0", "--no-color", "--no-ext-diff", "--no-renames",
                     "--format=@@@%H", "%s^..%s" % (lo, hi) if git["parents"].get(lo) else hi, "--", name)
    # Every commit git lists here changed `name` against its first parent (a merge that kept the first parent's file is not
    # listed), `name` is a plain name (the two merges' own diffs read it without quotes) and the range starts after `lo`, which
    # is no shallow boundary. An entry without the file is still kept as None: "cannot be followed", never a guess.
    chain = None if text is None else [(sha, d["files"].get(fold(name))) for sha, d in reversed(list(parse_log(text).items()))]
    git["chains"].setdefault(name, []).append((order[lo], order[hi], chain))
    return chain


def shift_point(hunks, x):
    """The lines of the later numbering that old line x stands for: (first, last). A line inside a changed block stands for the
    block's new lines (or, when it was only removed, the lines around where it was)."""
    sh = 0
    for oa, on, na, nn in hunks:
        if on:
            if x >= oa + on:
                sh += nn - on
                continue
            if x >= oa:
                return (na, na + nn - 1) if nn else (na, na + 1)
        else:
            if x > oa:
                sh += nn
                continue
        break
    return (x + sh, x + sh)


def map_range(hunks, rng):
    p, q = shift_point(hunks, rng[0]), shift_point(hunks, rng[1])
    return (min(p[0], q[0]), max(p[1], q[1]))


def lines_meet(a, b):
    return any(s1 <= e2 + 1 and s2 <= e1 + 1 for s1, e1 in a for s2, e2 in b)


def present_at(git, probes):
    """{(rev, path): True when the path exists in that commit's tree, False when not, None when git cannot say}, with ONE
    `git cat-file --batch-check` for every probe of the run (cached)."""
    cache = git.setdefault("present", {})
    todo = sorted(p for p in probes if p not in cache)
    if todo:
        text = git_plain(git, "cat-file", "--batch-check", stdin="".join("%s:%s\n" % p for p in todo).encode())
        rows = text.splitlines() if text is not None else []
        for p, row in zip(todo, rows if len(rows) == len(todo) else [None] * len(todo)):
            cache[p] = None if row is None else (False if row.endswith(" missing") else True if len(row.split()) == 3 else None)
    return cache


def judge_pairs(git, pairs, integ):
    """For (earlier-or-later task, other task, overlapping reserve entries) triples: True when the two merged changes touched no
    line and no region in common, False when they did, None when it cannot be told. Regions: both reserved overlapping regions =
    a region in common. Lines: the earlier merge's NEW lines, carried forward through every change the base took between the
    two (git's own hunks of the file), against the later merge's OLD lines: both in the numbering of the later merge's parent.
    A file under the shared reserve that only the earlier merge changed met nothing when it is still there, by that name, at the
    later merge's parent (or the earlier merge deleted it and added no file, so its lines are gone); when it is not (renamed,
    deleted, moved into another directory between the two, or renamed by the earlier merge itself) the later merge may have
    changed its lines under another name: not known. A shared reserve neither merge changed, or only one, is a wait for nothing."""
    res = [None] * len(pairs)
    work = []
    for i, (T, H, ov) in enumerate(pairs):
        if any(x[1] and y[1] for x, y in ov):
            res[i] = False
            continue
        shas = [merge_sha(t, git["subjects"], git["index"]) for t in (T, H)]
        if None in shas or shas[0] == shas[1]:
            continue
        a, b = (0, 1) if integ[T["id"]] <= integ[H["id"]] else (1, 0)
        work.append((i, shas[a], shas[b], ov))
    fetch_ranges(git, sorted({s for _, e, l, _ in work for s in (e, l)}))
    order = first_parent_order(git)
    plan, span = [], {}
    for i, E, L, ov in work:
        dE, dL = git["diffs"].get(E), git["diffs"].get(L)
        if not dE or not dL or dE["bad"] or dL["bad"] or order is None or E not in order or L not in order or order[E] >= order[L]:
            continue
        mine = [f for f in sorted(dE["files"]) if any(entry_overlap((f, ""), x) and entry_overlap((f, ""), y) for x, y in ov)]
        files = [f for f in mine if f in dL["files"]]
        added = any(e["status"] == "A" for e in dE["files"].values())
        alone = [(L + "^1", dE["files"][f]["name"]) for f in mine if f not in dL["files"] and (dE["files"][f]["status"] != "D" or added)]
        plan.append((i, E, L, files, alone))
        for f in files:
            name = dE["files"][f]["name"]
            lo, hi = span.get(name, (E, L))
            span[name] = (E if order[E] < order[lo] else lo, L if order[L] > order[hi] else hi)
    chains = {}
    for name, (lo, hi) in span.items():
        if lo not in git["parents"]:
            text = git_plain(git, "rev-list", "--parents", "-n", "1", lo)
            git["parents"][lo] = text.split()[1:] if text else []
        chains[name] = file_chain(git, name, lo, hi)
    there = present_at(git, {p for *_, alone in plan for p in alone})
    for i, E, L, files, alone in plan:
        dE, dL = git["diffs"][E], git["diffs"][L]
        # A file only the earlier merge changed: still there by its name, and the later merge did not touch it, or not known.
        state = True if all(there.get(p) for p in alone) else None
        for f in files:
            name = dE["files"][f]["name"]
            chain = chains.get(name)
            shas = [s for s, _ in chain] if chain else []
            if dL["files"][f]["name"] != name or not chain or E not in shas or L not in shas:
                state = None
                continue
            between = chain[shas.index(E) + 1:shas.index(L)]
            if any(ent is None or ent["status"] != "M" for _, ent in between):
                state = None   # created, deleted or renamed between: its lines cannot be followed
                continue
            rngs = list(dE["files"][f]["new"])
            for _, ent in between:
                rngs = [map_range(ent["hunks"], r) for r in rngs]
            if lines_meet(rngs, dL["files"][f]["old"]):
                state = False
                break
        res[i] = state
    return res


def show_entry(x, y):
    """The name a pair of overlapping reserve entries goes under: the narrower of the two."""
    e = x if (len(x[0]), bool(x[1])) >= (len(y[0]), bool(y[1])) else y
    return SHOWN.get(e[0], e[0]) + ("#" + e[1] if e[1] else "")


# ---- who held a path: the spans of every task, once per run ----------------------------------------------------------------------
def union(spans):
    """The disjoint, sorted spans that cover `spans` (touching spans become one)."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def touches(spans, ready):
    return any(a < rb and b > ra for a, b in spans for ra, rb in ready)


def make_union(spans):
    """(spans, their starts, their ends, running totals): the union of `spans` ready to be measured inside any window."""
    spans = union(spans)
    cum = [0]
    for a, b in spans:
        cum.append(cum[-1] + b - a)
    return spans, [a for a, _ in spans], [b for _, b in spans], cum


def measure(u, lo, hi):
    """Seconds of the union `u` inside [lo, hi): two bisects, whatever the number of spans."""
    spans, starts, ends, cum = u
    if hi <= lo or not spans:
        return 0
    i, j = bisect.bisect_right(ends, lo), bisect.bisect_left(starts, hi)
    if j <= i:
        return 0
    return cum[j] - cum[i] - max(0, lo - spans[i][0]) - max(0, spans[j - 1][1] - hi)


def par_index(data, now):
    """What every window shares, computed once per run (the trend asks for ten windows): phases, reserves, live spans, the tasks
    grouped by what they reserve and an index from each path to the groups that reserve it, so that only tasks that share a path
    are ever compared."""
    if "_par" in data:
        return data["_par"]
    tasks = data["tasks"]
    ph = data.setdefault("_phases", {})
    for tid, t in tasks.items():
        if tid not in ph:
            ph[tid] = phases(t, now)
    live = {tid: union([(a, b) for lab, a, b in ph[tid] if lab in LIVE]) for tid in tasks}
    sig = {tid: tuple(reserve(t["f"].get("Paths", ""))) for tid, t in tasks.items()}
    groups, index = {}, {}
    for tid in tasks:
        if live[tid]:
            groups.setdefault(sig[tid], []).append(tid)
    for s, tids in groups.items():
        members = sorted((live[t][0][0], live[t][-1][1], t) for t in tids)
        merged = union([x for t in tids for x in live[t]])
        groups[s] = {"members": members, "merged": merged, "multi": {t for t in tids if len(live[t]) > 1},
                     "starts": [m[0] for m in members], "ends": sorted(m[1] for m in members)}
        for p, _ in s:
            index.setdefault(p, set()).add(s)
    par = {"ph": ph, "live": live, "sig": sig, "groups": groups, "index": index, "paths": sorted(index), "near": {}, "union": {},
           "first": {tid: first_claim(t)["epoch"] for tid, t in tasks.items() if first_claim(t)},
           "integ": {tid: integrated_event(t)["epoch"] for tid, t in tasks.items() if integrated_event(t)}}
    data["_par"] = par
    return par


def near_groups(par, s):
    """The groups (by what they reserve) whose reserve overlaps `s`: [(group sig, [(x, y) overlapping entries])]."""
    if s in par["near"]:
        return par["near"][s]
    cand = set()
    if any(p == "." for p, _ in s):
        cand = set(par["groups"])
    else:
        cand |= par["index"].get(".", set())
        for p, _ in s:
            parts = p.split("/")
            for i in range(1, len(parts) + 1):
                cand |= par["index"].get("/".join(parts[:i]), set())
            k = bisect.bisect_left(par["paths"], p + "/")
            while k < len(par["paths"]) and par["paths"][k].startswith(p + "/"):
                cand |= par["index"][par["paths"][k]]
                k += 1
    out = []
    for h in sorted(cand):
        ov = overlap_pairs(list(s), list(h))
        if ov:
            out.append((h, ov))
    par["near"][s] = out
    return out


def reclaims(t, planned, first):
    """The windows [from, to) in which a task was ready and not yet claimed: from its plan line to its first claim, and from each
    release to the claim after it."""
    tid, out = t["id"], []
    if tid in planned and first > planned[tid]:
        out.append((planned[tid], first))
    prev, rel, seen = None, None, False
    for e in t["hist"]:
        if e["state"] == "CLAIMED":
            if seen and prev == "AVAILABLE" and rel is not None and e["epoch"] > rel:
                out.append((rel, e["epoch"]))
            seen = True
        if e["state"] == "AVAILABLE":
            rel = e["epoch"]
        prev = e["state"]
    return out


FS_CAP = 3000   # pairs read from git per run: past that the rest is "not known", so the command stays light


def parallel(data, lo, hi, now, git=None):
    """The width of the work in the period [lo, hi): tasks first claimed in it are the subjects of the waits; the building
    spans of every task, clipped to it, give the width. A number that cannot be told is None, never 0."""
    tasks = data["tasks"]
    par = par_index(data, now)
    ph, first, integ = par["ph"], par["first"], par["integ"]
    subj = [tasks[tid] for tid in sorted(first) if lo <= first[tid] < hi]
    end = min(hi, now)
    # 1. How wide: building spans (CLAIMED, not REVIEW) of every task inside the period.
    build_spans = []
    for tid in tasks:
        build_spans += clip([(a, b) for lab, a, b in ph[tid] if lab == "building"], lo, end)
    built_tasks = sum(1 for tid in tasks if any(lab == "building" and b > lo and a < end for lab, a, b in ph[tid]))
    merges = [e for e in integ.values() if lo <= e < end]
    most = day_med = ratio_v = work_h = clock_h = None
    ndays = 0
    if built_tasks >= 2 and build_spans:
        s0 = min(a for a, _ in build_spans)
        s1 = max(merges) if merges else max(b for _, b in build_spans)

        def peak(a, b):
            ev = []
            for x, y in clip(build_spans, a, b):
                ev += [(x, 1), (y, -1)]
            cur = best = 0
            for _, d in sorted(ev, key=lambda z: (z[0], z[1])):
                cur += d
                best = max(best, cur)
            return best

        if s1 > s0:
            most = peak(s0, s1)
            days = [peak(d, min(d + 86400, s1)) for d in range((s0 // 86400) * 86400, s1, 86400)]
            ndays, day_med = len(days), median(days)
            work_h, clock_h = sum(b - a for a, b in clip(build_spans, s0, s1)) / 3600.0, (s1 - s0) / 3600.0
            ratio_v = work_h / clock_h
    # 2. Where the rest of each subject's time went. A sum is None when no task has the events it is made of.
    queue_human = {q["task"] for q in data["queue"] if q["reason"].split(": ")[0] != "Waiting for queue"}
    review = merge = person = 0
    saw_review = saw_approved = False
    for t in subj:
        for lab, a, b in ph[t["id"]]:
            if lab == "review":
                review += b - a
                saw_review = True
            elif lab == "approved":
                saw_approved = True
                ie = integrated_event(t)
                if t["id"] in queue_human or (ie and ie["actor"] in data["humans"]):
                    person += b - a
                else:
                    merge += b - a
    # 3. Ready and held out, and handed in and waited for.
    path_span = dep_span = 0
    path_tasks = dep_tasks = tried = 0
    known = False
    planned = data.get("planned", {})
    refused = {}
    for r in data.get("refusals", ()):
        refused.setdefault(r["task"], []).append(r["epoch"])
    git_ok = git is not None and git["subjects"] is not None
    npairs, idpairs, dropped, nregion, nopen = 0, [], 0, 0, 0
    for t in subj:
        tid = t["id"]
        wins = reclaims(t, planned, first[tid])
        if tid in planned or wins:
            known = True
        deps = [d for d in re.findall(r"[A-Z][A-Z0-9]*-\d+", t["f"].get("Depends", "")) if d in tasks and d != tid]
        near = near_groups(par, par["sig"][tid])
        seen, hold_any, dep_any = {}, False, False
        need_ids = len(wins) > 1 or (git_ok and tid in integ)
        for a0, claimed in wins:
            # Segments of [a0, claimed) cut at every moment a dependency changes.
            cuts = {a0, claimed}
            for d in deps:
                cuts.add(integ.get(d, claimed))
                for _, a, b in ph[d]:
                    cuts.update((a, b))
            cuts = sorted(c for c in cuts if a0 <= c <= claimed)
            ready, dep_spans = [], []
            for a, b in zip(cuts, cuts[1:]):
                mid = (a + b) / 2.0
                open_ = [d for d in deps if not (d in integ and integ[d] <= mid)]
                if not open_:
                    ready.append((a, b))
                elif all(any(lab in IN_REVIEW and x <= mid < y for lab, x, y in ph[d]) for d in open_):
                    dep_spans.append((a, b))
            if dep_spans:
                dep_span += span_len(dep_spans)
                dep_any = True
            if not ready:
                continue
            rlo, rhi = ready[0][0], ready[-1][1]
            own = touches(par["live"][tid], ready)
            key = tuple(hs for hs, _ in near)
            if own:   # a task's own live span is inside its window (an event before its first claim): leave it out of what held it
                u = make_union([x for hs in key for m in par["groups"][hs]["members"] if m[2] != tid for x in par["live"][m[2]]])
            else:
                u = par["union"].get(key) or par["union"].setdefault(key, make_union([x for hs in key for x in par["groups"][hs]["merged"]]))
            got = sum(measure(u, ra, rb) for ra, rb in ready)
            if got:
                path_span += got
                hold_any = True
                rs = [e for e in refused.get(tid, ()) if a0 <= e < claimed]
                if rs:
                    tried += sum(measure(u, max(ra, min(rs)), rb) for ra, rb in ready)
            for hs, ov in near:
                g = par["groups"][hs]
                ident = need_ids or (tid in integ and any(x[1] and y[1] for x, y in ov))   # two reserved regions are a known wait
                if not ident and not own and len(ready) == 1 and not g["multi"]:
                    # every member is one stretch: it held the path in the window if it began before the window ended and ended after
                    # it began (the members that began after it ended all ended after it began)
                    k = bisect.bisect_left(g["starts"], rhi) - bisect.bisect_right(g["ends"], rlo)
                    npairs += k
                    nopen += k if tid not in integ else 0
                    continue
                for st, en, hid in g["members"]:
                    if st >= rhi:
                        break
                    if en <= rlo or hid == tid:
                        continue
                    if (len(ready) > 1 or hid in g["multi"]) and not touches(par["live"][hid], ready):
                        continue
                    if ident:
                        cut = [z for x, y in ready for z in clip(par["live"][hid], x, y)]
                        seen.setdefault(hid, [[], ov])[0].extend(cut)
                    else:
                        npairs += 1
                        nopen += tid not in integ or hid not in integ
        dep_tasks += dep_any
        path_tasks += hold_any
        for hid, (cut, ov) in seen.items():
            npairs += 1
            nopen += tid not in integ or hid not in integ
            if git_ok and tid in integ and hid in integ and len(idpairs) < FS_CAP:
                idpairs.append((t, tasks[hid], union(cut), ov))
            elif git_ok and tid in integ and hid in integ:
                dropped += 1
            elif tid in integ and hid in integ and any(x[1] and y[1] for x, y in ov):
                nregion += 1
    # 4. False sharing: of the pairs (waiter, holder), those that waited for nothing.
    nfalse = 0
    nknown = nregion
    files = {}
    if idpairs:
        for (t, h, cut, ov), res in zip(idpairs, judge_pairs(git, [(t, h, ov) for t, h, _, ov in idpairs], integ)):
            if res is None:
                continue
            nknown += 1
            if res:
                nfalse += 1
                f = files.setdefault(show_entry(*ov[0]), {})
                f.setdefault(t["id"], []).extend(cut)
                f.setdefault(" pairs", []).append(1)
    nunknown = npairs - nknown
    fhours = {k: (sum(span_len(union(v)) for w, v in d.items() if w != " pairs"), len(d[" pairs"])) for k, d in files.items()}
    top = sorted(fhours.items(), key=lambda kv: (-kv[1][0], kv[0]))[:3]
    hrs = lambda s: round(s / 3600.0, 1)
    nreg = sum(1 for t in subj if any(s for _, s in par["sig"][t["id"]]))
    nsub = len(subj)
    return {
        "tasks": nsub,
        "building": {"most_at_once": most, "median_day_peak": day_med, "days": ndays or None},
        "work_per_clock_hour": {"value": round(ratio_v, 2) if ratio_v is not None else None,
                                "work_hours": round(work_h, 1) if work_h is not None else None,
                                "clock_hours": round(clock_h, 1) if clock_h is not None else None},
        "waits": {"path": {"hours": hrs(path_span), "tried_hours": hrs(tried), "untried_hours": hrs(path_span - tried), "tasks": path_tasks} if known else None,
                  "dependency_in_review": {"hours": hrs(dep_span), "tasks": dep_tasks} if known else None,
                  "review": {"hours": hrs(review)} if saw_review else None,
                  "merge": {"hours": hrs(merge)} if saw_approved else None,
                  "person": {"hours": hrs(person)} if saw_approved else None},
        "false_sharing": {"share": count(nfalse, nknown) if nknown else None, "not_known": nunknown, "not_integrated": nopen,
                          "files": [{"on": k, "hours": hrs(v[0]), "pairs": v[1]} for k, v in top]},
        "regions": count(nreg, nsub) if nsub else None,
    }


def git_context(data, root, claims_given):
    """The base's subjects and merge index, once per run (None fields when the base is not visible), and the diff cache."""
    if "_git" not in data:
        subjects = base_subjects(root, base_ref(root, claims_given)) if root else None
        shallow = set()
        if root:
            sp = dash.run_git("rev-parse", "--git-path", "shallow", cwd=root)
            f = Path(root, sp.stdout.decode("utf-8", "replace").strip()) if sp.returncode == 0 else None
            if f is not None and f.is_file():   # a shallow clone: the commits listed there have no parent here, their diff is the whole tree
                shallow = set(f.read_text().split())
        data["_git"] = {"root": root, "subjects": subjects, "index": merge_index(subjects) if subjects else ({}, {}), "diffs": {},
                        "ref": base_ref(root, claims_given) if root else None, "boundary": shallow, "chains": {}, "parents": {}}
    return data["_git"]


def build(data, since_days, now, git_root, claims_given):
    cutoff = now - since_days * 86400 if since_days else None
    inwin = (lambda e: True) if cutoff is None else (lambda e: e is not None and e >= cutoff)
    tasks = data["tasks"]
    # The tasks in the window: any task whose last move is inside it.
    win = {tid: t for tid, t in tasks.items()
           if inwin(t["hist"][-1]["epoch"] if t["hist"] else dash.num(t["f"].get("Updated")))}
    done = {tid: t for tid, t in win.items() if integrated_event(t)}
    # 1. Throughput next to instability, per day of integration.
    days = {}
    for tid, t in done.items():
        d = days.setdefault(day_of(integrated_event(t)["epoch"]),
                            {"day": None, "integrated": 0, "reopened": 0, "followed_up": 0, "unreviewed": 0})
        d["integrated"] += 1
        ie = integrated_event(t)
        if any(e["state"] == "CLAIMED" and e["epoch"] > ie["epoch"] for e in t["hist"]):
            d["reopened"] += 1
        d["followed_up"] += sum(1 for child, parent in data["followups"].items() if parent == tid)
        if t["f"].get("Unreviewed") == "yes":
            d["unreviewed"] += 1
    day_rows = []
    for k in sorted(days):
        days[k]["day"] = k
        day_rows.append(days[k])
    tot = {k: sum(d[k] for d in day_rows) for k in ("integrated", "reopened", "followed_up", "unreviewed")}
    # 2. Claim to INTEGRATED, rejected share, review rounds.
    hours = []
    for t in done.values():
        c1, i1 = first_claim(t), integrated_event(t)
        if c1 and i1 and i1["epoch"] >= c1["epoch"]:
            hours.append((i1["epoch"] - c1["epoch"]) / 3600.0)
    rounds = {tid: [v for v in (verdict_of(e) for e in t["hist"]) if v] for tid, t in win.items()}
    reviewed = {tid: r for tid, r in rounds.items() if r}
    # Rework with no reject: after an approve the owner pushed a new tip and recorded `done` again (a lead sent it back).
    reworked = 0
    for tid in reviewed:
        seen = False
        for e in win[tid]["hist"]:
            v = verdict_of(e)
            if v and v["verdict"] == "approve":
                seen = True
            elif seen and e["state"] == "REVIEW" and e["text"].startswith("done"):
                reworked += 1
                break
    rejected = sum(1 for r in reviewed.values() if any(v["verdict"] == "reject" for v in r))
    n_rounds = sum(len(r) for r in reviewed.values())
    dist = {}
    for r in reviewed.values():
        k = str(len(r)) if len(r) < 3 else "3+"
        dist[k] = dist.get(k, 0) + 1
    # 3. Per command, from the ledger (+ the "#sum" counts when the window is the whole history).
    per = {}
    for r in data["ledger"]:
        if cutoff is not None and not inwin(r["epoch"]):
            continue
        c = per.setdefault(r["cmd"], {"calls": 0, "known": 0, "errors": 0, "ms": []})
        c["calls"] += 1
        if r["rc"].isdigit():
            c["known"] += 1
            c["errors"] += r["rc"] != "0"
        if r["ms"] is not None:
            c["ms"].append(r["ms"])
    if cutoff is None:
        for cmd, outcome, n in data["sums"]:
            c = per.setdefault(cmd, {"calls": 0, "known": 0, "errors": 0, "ms": []})
            c["calls"] += n
            c["known"] += n
            c["errors"] += n if outcome == "fail" else 0
    cmds = [{"command": k, "calls": v["calls"], "errors": count(v["errors"], v["known"]), "timed": len(v["ms"]),
             "median_ms": median(v["ms"]), "p95_ms": p95(v["ms"])} for k, v in per.items()]
    cmds.sort(key=lambda x: (-x["calls"], x["command"]))
    # 4. Human interventions.
    reasons = {}
    queue_in = [q for q in data["queue"] if inwin(q["updated"])]
    for q in queue_in:
        if True:
            reasons[q["reason"].split(": ")[0]] = reasons.get(q["reason"].split(": ")[0], 0) + 1
    gate_wait = reasons.pop("Waiting for queue", 0)
    allows = [a for a in data["allows"] if inwin(a["epoch"])]
    # How each task reached INTEGRATED. With the base's history: the task's Merge-Commit on the base, by its subject (the
    # gate's "Merge UAK-N reviewed by", a forge "Merge pull request #N" or squash "(#N)", or neither / not found). Without
    # it (--claims runs, no base): the text of the INTEGRATED event, `merge` (the gate) vs `integrate` (recorded after).
    git = git_context(data, git_root, claims_given)
    subjects = git["subjects"]
    paths = {"gate_pushed": 0, "gate_pushed_ci": 0, "gate_built_human_landed": 0, "forge": 0, "recorded_unclassified": 0}
    rec = []
    by_hist = 0
    for t in done.values():
        ev = integrated_event(t)
        if ev["text"].startswith("merge"):
            paths["gate_pushed"] += 1
            if t["f"].get("Merge-Policy") == "ci":  # an engine change the gate landed under Merge-Engine: ci (UAK-131)
                paths["gate_pushed_ci"] += 1
            continue
        if not ev["text"].startswith("integrate"):
            continue
        rec.append(t)
        if subjects is not None:
            kind, hist_used = merge_kind(t, subjects)
            by_hist += 1 if hist_used else 0
        else:
            kind = "unknown"
        paths[{"engine": "gate_built_human_landed", "forge": "forge"}.get(kind, "recorded_unclassified")] += 1
    rec_human = sum(1 for t in rec if integrated_event(t)["actor"] in data["humans"])
    rec_unrev = sum(1 for t in rec if t["f"].get("Unreviewed") == "yes")
    # Work merged without a review (UAK-287), by whether anyone looked at the code since (UAK-288): INTEGRATED, `Unreviewed:
    # yes`, and no `Reviewed-After-Merge` is the debt; the first line of each field counts (status.sh, stats and doctor read it
    # the same way). Not windowed: a debt stays open.
    open_ids, after = [], {"approve": 0, "reject": 0, "rejects": []}
    for tid, t in tasks.items():
        fl = t["f"]
        if fl.get("State") != "INTEGRATED" or fl.get("Unreviewed") != "yes":
            continue
        verdict = fl.get("Reviewed-After-Merge", "")
        if not verdict:
            open_ids.append(tid)
        elif verdict.startswith("approve by "):
            after["approve"] += 1
        elif verdict.startswith("reject by "):
            after["reject"] += 1
            fu = re.search(r"; follow-up ([A-Z][A-Z0-9]*-\d+)$", verdict)
            after["rejects"].append({"id": tid, "follow_up": fu.group(1) if fu else None})
    order = lambda i: (i.split("-")[0], int(i.split("-")[1]), i)
    open_ids.sort(key=order)
    after["rejects"].sort(key=lambda x: order(x["id"]))
    # 5. Work outside the kit.
    outside = sum(1 for t in done.values() if t["f"].get("Integrated-Outside") == "yes")
    direct = direct_commits(git_root, base_ref(git_root, claims_given), cutoff)
    classified = subjects is not None
    manual = [m for m in data["manual"] if cutoff is None or m["day"] >= day_of(cutoff)]
    # `bb note manual` came with 6.7.0 (UAK-121): a box line of that version or later in the window means 0 is a real count.
    records_manual = any(v >= MANUAL_FROM and (cutoff is None or d >= day_of(cutoff)) for d, v in data["bb_versions"])
    return {
        "since_days": since_days or None,
        "tasks": dict(count(len(win), len(tasks)), parallel=parallel(data, cutoff or 0, now + 1, now, git)),
        "throughput": {"days": day_rows, "integrated": count(tot["integrated"], len(win)),
                       "reopened": count(tot["reopened"], tot["integrated"]),
                       "followed_up": count(tot["followed_up"], tot["integrated"]),
                       "unreviewed": count(tot["unreviewed"], tot["integrated"])},
        "flow": {"claim_to_integrated_hours": {"n": len(hours), "median": median(hours), "p95": p95(hours)},
                 "rejected_tasks": count(rejected, len(reviewed)),
                 "new_tip_after_approval": count(reworked, len(reviewed)),
                 "review_rounds": {"rounds": n_rounds, "rejects": sum(1 for r in reviewed.values() for v in r if v["verdict"] == "reject"), "tasks": len(reviewed),
                                   "per_task": round(n_rounds / float(len(reviewed)), 2) if reviewed else None,
                                   "distribution": dist}},
        "commands": cmds,
        "human": {"queue_reasons": dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))),
                  "queue_total": sum(reasons.values()), "waiting_for_gate": gate_wait,
                  "allow": {"freeze": sum(1 for a in allows if a["kind"] == "freeze"),
                            "tests": sum(1 for a in allows if a["kind"] == "tests")},
                  "queue_tasks": count(sum(reasons.values()), len(queue_in))},
        "merge_paths": {"basis": "base history" if classified else "event text",
                        "gate_pushed": count(paths["gate_pushed"], len(done)),
                        "gate_pushed_ci": count(paths["gate_pushed_ci"], len(done)),
                        "gate_built_human_landed": count(paths["gate_built_human_landed"], len(done)),
                        "forge": count(paths["forge"], len(done)),
                        "recorded_unclassified": count(paths["recorded_unclassified"], len(done)),
                        "recorded_with_integrate": count(len(rec), len(done)),
                        "classified_by_history": count(by_hist, len(rec)) if classified else None,
                        "recorded_with_agent_identity": count(len(rec) - rec_human, len(rec)),
                        "recorded_by_human": count(rec_human, len(rec)),
                        "recorded_unreviewed": count(rec_unrev, len(rec))},
        "outside": {"unreviewed_open": {"n": len(open_ids), "ids": open_ids}, "reviewed_after": after,
                    "direct_to_main": count(*direct) if direct else None,
                    "integrated_outside_field": count(outside, len(done)),
                    "manual_notes": {"recorded": bool(manual) or records_manual, "count": len(manual)}},
    }


TREND_MIN = 5          # a window with fewer tasks than this gives counts, never a percentage or a median (UAK-201)
NO_CAUSE = "no cause recorded"
TREND_WEEKS = 8


def week_start(epoch):
    """Monday 00:00 UTC of the week of `epoch`, in integers (1970-01-01 was a Thursday): no locale, no date library."""
    d = int(epoch) // 86400
    return (d - (d + 3) % 7) * 86400


def share(n, d):
    """'3 of 8 (38%)', or '3 of 3 (fewer than 5 tasks: no percentage)'."""
    return "%d of %d" % (n, d) + (" (%d%%)" % round(100.0 * n / d) if d >= TREND_MIN else " (fewer than %d tasks: no percentage)" % TREND_MIN if d else "")


def lessons_shown(ev):
    m = re.search(r"; lessons shown ((?:#\d+,?)+)$", ev["text"]) if ev["state"] == "CLAIMED" else None
    return [int(x) for x in re.findall(r"#(\d+)", m.group(1))] if m else []


def path_overlap(a, b):
    """The engine's rule (memory.sh mem_select): paths overlap when one is a prefix of the other up to a glob; '*' or '' = all."""
    for x in a.replace(" ", "").split(","):
        for y in b.replace(" ", "").split(","):
            x1, y1 = x.split("*")[0], y.split("*")[0]
            if x1 == "" or y1 == "" or x1.startswith(y1) or y1.startswith(x1):
                return True
    return False


def waits(data):
    """Per task that was refused for another task's claim and then claimed: (claim epoch, hours from the first refusal to that
    claim, {file or region: hours from its first refusal}). A task refused and never claimed waits still, and counts nowhere."""
    if "_waits" in data:
        return data["_waits"]
    by_task = {}
    for r in data.get("refusals", ()):
        by_task.setdefault(r["task"], []).append(r)
    out = []
    for tid, rs in sorted(by_task.items()):
        t = data["tasks"].get(tid)
        first = min(r["epoch"] for r in rs)
        got = [e["epoch"] for e in (t["hist"] if t else ()) if e["state"] == "CLAIMED" and e["epoch"] >= first
               and e["text"].startswith("claim") and "resumed" not in e["text"]]
        if not got:
            continue
        on = {}
        for r in rs:
            on[r["on"]] = min(on.get(r["on"], r["epoch"]), r["epoch"])
        out.append({"task": tid, "claimed": got[0], "hours": (got[0] - first) / 3600.0,
                    "on": {k: (got[0] - v) / 3600.0 for k, v in on.items()}})
    data["_waits"] = out
    return out


def waiting(data, lo, hi):
    ws = [w for w in waits(data) if lo <= w["claimed"] < hi]
    files = {}
    for w in ws:
        for k, h in w["on"].items():
            files.setdefault(k, []).append(h)
    top = sorted(files.items(), key=lambda kv: (-sum(kv[1]), kv[0]))[:3]
    return {"tasks": len(ws), "hours": round(sum(w["hours"] for w in ws), 1) if ws else None,
            "files": [{"on": k, "hours": round(sum(v), 1), "tasks": len(v)} for k, v in top]}


def window(data, lo, hi, label):
    done = [t for t in data["tasks"].values() if integrated_event(t) and lo <= integrated_event(t)["epoch"] < hi]
    verdicts = {t["id"]: [v for v in (verdict_of(e) for e in t["hist"]) if v] for t in done}
    reviewed = [t for t in done if verdicts[t["id"]]]
    rejected = sum(1 for t in reviewed if any(v["verdict"] == "reject" for v in verdicts[t["id"]]))
    rounds = sum(len(verdicts[t["id"]]) for t in reviewed)
    hours = []
    for t in done:
        c1, i1 = first_claim(t), integrated_event(t)
        if c1 and i1["epoch"] >= c1["epoch"]:
            hours.append((i1["epoch"] - c1["epoch"]) / 3600.0)
    human = sum(1 for t in done if not integrated_event(t)["text"].startswith("merge"))
    causes, shown, claims = {}, {}, 0
    cause_tasks, shown_tasks, green, green_tasks, rej_total, rej_unknown = {}, set(), 0, set(), 0, 0
    for t in data["tasks"].values():
        for e in t["hist"]:
            v = verdict_of(e)
            if v and v["verdict"] == "reject" and lo <= e["epoch"] < hi:
                k = v["cause"] or NO_CAUSE
                causes[k] = causes.get(k, 0) + 1
                cause_tasks.setdefault(k, set()).add(t["id"])
                rej_total += 1
                if v["checks"] == "green":
                    green += 1
                    green_tasks.add(t["id"])
                elif v["checks"] in ("", "unknown"):
                    rej_unknown += 1
            ls = lessons_shown(e)
            if ls and lo <= e["epoch"] < hi:
                claims += 1
                shown_tasks.add(t["id"])
                for n in ls:
                    shown[n] = shown.get(n, 0) + 1
    few = len(done) < TREND_MIN
    wt = waiting(data, lo, hi)
    return {"parallel": parallel(data, lo, hi, data.get("_now", hi), data.get("_git")), "waiting": wt, "rejects_on_green": {"n": green, "of": rej_total, "tasks": len(green_tasks), "unknown": rej_unknown},
            "tasks_behind": {"integrated": len(done), "reviewed": len(reviewed), "rejected": rejected,
                             "reject_causes": {k: len(v) for k, v in sorted(cause_tasks.items(), key=lambda kv: (-len(kv[1]), kv[0]))},
                             "claim_to_integrated": len(hours), "lessons_shown": len(shown_tasks), "waiting": wt["tasks"],
                             "rejects_on_green": len(green_tasks)},
            "label": label, "from": day_of(lo), "to": day_of(hi - 1), "tasks": len(done), "few": few,
            "rejected": count(rejected, len(reviewed)),
            "review_rounds": {"rounds": rounds, "tasks": len(reviewed), "per_task": round(rounds / float(len(reviewed)), 2) if reviewed and not few else None},
            "claim_to_integrated_hours": {"n": len(hours), "median": None if few else median(hours)},
            "needed_a_human": count(human, len(done)),
            "reject_causes": dict(sorted(causes.items(), key=lambda kv: (-kv[1], kv[0]))),
            "lessons_shown": {"claims": claims, "by_lesson": {"#%d" % k: v for k, v in sorted(shown.items(), key=lambda kv: (-kv[1], kv[0]))}}}


def lesson_effect(data):
    """Per lesson: tasks that saw it (the claim's record names it) and how many were later rejected with the lesson's cause,
    next to tasks claimed before it existed on overlapping paths. The lesson's cause is the one its own task was rejected for."""
    tasks = data["tasks"].values()
    rej = {t["id"]: [v for v in (verdict_of(e) for e in t["hist"]) if v and v["verdict"] == "reject"] for t in tasks}
    saw = {}
    for t in tasks:
        for e in t["hist"]:
            for n in lessons_shown(e):
                saw.setdefault(n, set()).add(t["id"])
    out = []
    for n, ls in sorted(data["lessons"].items()):
        causes = [v["cause"] for v in rej.get(ls["task"], []) if v["cause"]]
        cause = causes[-1] if causes else None
        seen = sorted(i for i in saw.get(n, ()) if i != ls["task"])
        before = sorted(t["id"] for t in tasks if t["id"] != ls["task"] and first_claim(t) and first_claim(t)["epoch"] < ls["epoch"]
                        and path_overlap(ls["paths"], t["f"].get("Paths", "")))
        hit = lambda ids: sum(1 for i in ids if any(v["cause"] == cause for v in rej.get(i, [])))
        e = {"lesson": n, "task": ls["task"], "cause": cause, "saw": count(hit(seen), len(seen)) if cause else {"n": None, "of": len(seen)},
             "before": count(hit(before), len(before)) if cause else {"n": None, "of": len(before)}}
        e["verdict"] = ("its task has no recorded reject cause: cannot be judged" if not cause else
                        "too few to tell" if len(seen) < TREND_MIN or len(before) < TREND_MIN else "counted")
        out.append(e)
    return out


def trend(data, now):
    data["_now"] = now
    this = week_start(now)
    first = min([integrated_event(t)["epoch"] for t in data["tasks"].values() if integrated_event(t)] or [now])
    start = max(week_start(first), this - (TREND_WEEKS - 1) * 7 * 86400)
    weeks = [window(data, w, w + 7 * 86400, "week of %s" % day_of(w)) for w in range(start, this + 1, 7 * 86400)]
    last7 = window(data, now - 7 * 86400, now + 1, "last 7 days")
    prev7 = window(data, now - 14 * 86400, now - 7 * 86400, "the 7 days before")
    return {"min_tasks": TREND_MIN, "weeks": weeks, "last_7_days": last7, "before_that": prev7, "lessons": lesson_effect(data)}


def render_trend(t):
    o = ["UAK TREND · weeks start on Monday (UTC) · a window with fewer than %d tasks says so and gives counts, no percentage or median" % t["min_tasks"]]

    def block(w):
        o.append("%s (%s .. %s): %d task(s) integrated%s" % (w["label"], w["from"], w["to"], w["tasks"],
                 " · fewer than %d tasks" % t["min_tasks"] if w["few"] else ""))
        if not w["tasks"] and not w["reject_causes"] and not w["lessons_shown"]["claims"] and not w["waiting"]["tasks"] and not w["parallel"]["tasks"]:
            return
        r = w["rejected"]
        o.append("  rejected at least once: %s reviewed tasks" % share(r["n"], r["of"]))
        rr = w["review_rounds"]
        o.append("  review rounds per task: %s (%d rounds, %d reviewed tasks)" % (
            "%.2f" % rr["per_task"] if rr["per_task"] is not None else "n/a: fewer than %d tasks" % t["min_tasks"], rr["rounds"], rr["tasks"]))
        h = w["claim_to_integrated_hours"]
        o.append("  claim to INTEGRATED: median %s (%d tasks)" % ("%.1f h" % h["median"] if h["median"] is not None else "n/a: fewer than %d tasks" % t["min_tasks"], h["n"]))
        nh = w["needed_a_human"]
        o.append("  needed a human at merge (integrated after the gate did not merge): %s tasks" % share(nh["n"], nh["of"]))
        nrej = sum(w["reject_causes"].values())
        o.append("  reject causes (%d reject%s): %s" % (nrej, "" if nrej == 1 else "s", " · ".join("%s %d" % kv for kv in w["reject_causes"].items()) or "none"))
        wt = w["waiting"]
        o.append("  waited for another task's claim: %s" % ("%.1f h in %d task(s) (from the first refused claim to the claim that succeeded)" % (wt["hours"], wt["tasks"])
                 if wt["tasks"] else "no data (no refused claim recorded)"))
        if wt["tasks"]:
            o.append("  most waited for: %s" % " · ".join("%s %.1f h (%d task%s)" % (f["on"], f["hours"], f["tasks"], "" if f["tasks"] == 1 else "s") for f in wt["files"]))
        o.extend("  " + x for x in parallel_lines(w["parallel"], short=True))
        g = w["rejects_on_green"]
        o.append("  rejects given on a green commit: %d of %d rejects%s" % (g["n"], g["of"], " (%d with the checks unknown or not recorded)" % g["unknown"] if g["unknown"] else ""))
        ls = w["lessons_shown"]
        o.append("  lessons shown at claim (%d claim%s): %s" % (ls["claims"], "" if ls["claims"] == 1 else "s",
                 " · ".join("%s x%d" % kv for kv in ls["by_lesson"].items()) or "none"))

    for w in t["weeks"]:
        block(w)
    o.append("last 7 days against the 7 before:")
    block(t["last_7_days"])
    block(t["before_that"])
    o.append("what each lesson changed (tasks that saw it vs tasks before it on its paths, rejected with its cause; needs %d tasks per side):" % t["min_tasks"])
    for e in t["lessons"][-20:]:
        if e["verdict"] == "counted":
            o.append("  lesson #%d (cause %s, from %s): saw it %s · before it %s" % (e["lesson"], e["cause"], e["task"],
                     "%d of %d tasks rejected with it" % (e["saw"]["n"], e["saw"]["of"]), "%d of %d" % (e["before"]["n"], e["before"]["of"])))
        elif e["verdict"] == "too few to tell":
            o.append("  lesson #%d (cause %s, from %s): too few to tell (%d tasks saw it, %d before it)" % (e["lesson"], e["cause"], e["task"], e["saw"]["of"], e["before"]["of"]))
        else:
            o.append("  lesson #%d (from %s): %s (%d tasks saw it)" % (e["lesson"], e["task"], e["verdict"], e["saw"]["of"]))
    if not t["lessons"]:
        o.append("  no lessons recorded")
    return "\n".join(o)


def hhmm(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    return "%.1fh" % (seconds / 3600.0)


def fmt_ms(v):
    return "-" if v is None else ("%d ms" % v if v < 10000 else "%.1f s" % (v / 1000.0))


def parallel_lines(p, short=False):
    """The block "How parallel the work was" (a week of the trend gets the two lines `short`). Each line: a number next to
    what it means; a number that cannot be told says "not known", never 0."""
    nk = "not known"
    b, k, w, f = p["building"], p["work_per_clock_hour"], p["waits"], p["false_sharing"]
    pa, dp = w["path"], w["dependency_in_review"]
    hours = lambda x: "%.1f h" % x["hours"] if x else nk
    path = nk if not pa else "%.1f h in %d task(s)" % (pa["hours"], pa["tasks"])
    tried = "" if not pa else "%.1f h after a refused claim, %.1f h nobody tried (parts of the line above, not more hours)" % (
        pa["tried_hours"], pa["untried_hours"])
    dep = nk if not dp else "%.1f h in %d task(s)" % (dp["hours"], dp["tasks"])
    if f["share"]:
        fs = "%s waited pair(s)" % ratio(f["share"]["n"], f["share"]["of"])
    else:
        fs = nk
    why = ("a merge not found, a file renamed, deleted or created between the two merges, a diff git cannot give plainly, "
           "or more pairs than are read")
    n_open = f.get("not_integrated", 0)
    if f["not_known"] and n_open == f["not_known"]:
        fs += " (%d pair(s) not known: a task of the pair is not integrated yet)" % n_open
    elif f["not_known"] and n_open:
        fs += " (%d pair(s) not known: %d with a task of the pair not integrated yet; the others: %s)" % (f["not_known"], n_open, why)
    elif f["not_known"]:
        fs += " (%d pair(s) not known: %s)" % (f["not_known"], why)
    wide = "most tasks being built at once: %s · on a middle day: %s" % (
        b["most_at_once"] if b["most_at_once"] is not None else nk, "%g" % b["median_day_peak"] if b["median_day_peak"] is not None else nk)
    work = "%.2f h of work per hour of the clock (%.1f h of work in %.1f h from the first claim to the last merge)" % (
        k["value"], k["work_hours"], k["clock_hours"]) if k["value"] is not None else nk
    if short:
        return ["work in parallel: %s · %s h of work per hour of the clock" % (wide, "%.2f" % k["value"] if k["value"] is not None else nk),
                "waited for a path %s · for a dependency in review %s · false sharing: %s" % (hours(pa), hours(dp), fs)]
    o = ["How parallel the work was (tasks claimed in the period; tasks never claimed are not in this block):",
         "  " + wide,
         "  work done per hour of the clock: " + work,
         "  waited for a path held by another task: " + path] + (["    (hours in which a claim was not possible because another task held a path, whether or not an agent was free)",
                                                                  "    of those: " + tried] if tried else []) + [
         "  waited for a dependency that was handed in and not yet integrated: " + dep,
         "  waited for the review (hand-in to verdict): %s · for the merge (approval to INTEGRATED): %s · for a person: %s"
         % (hours(w["review"]), hours(w["merge"]), hours(w["person"])),
         "  waits over a file where the merged changes touched no line in common, by the merged lines: " + fs]
    if f["files"]:
        o.append("    most hours of it, per file (a task can wait over several files in the same hours, so these do not add up): " + " · ".join("%s %.1f h (%d pair(s))" % (x["on"], x["hours"], x["pairs"]) for x in f["files"]))
    rg = p["regions"]
    o.append("  tasks whose Paths hold a region and not only whole files: %s" % (ratio(rg["n"], rg["of"]) if rg else nk))
    return o


def render(m):
    o = []
    w = " (last %d days)" % m["since_days"] if m["since_days"] else ""
    o.append("UAK METRICS%s · %d of %d tasks in the window" % (w, m["tasks"]["n"], m["tasks"]["of"]))
    t = m["throughput"]
    o.append("tasks integrated per day, next to what came back (reopened, followed up, Unreviewed):")
    for d in t["days"]:
        o.append("  %s  integrated %d · reopened %d · followed up %d · Unreviewed %d"
                 % (d["day"], d["integrated"], d["reopened"], d["followed_up"], d["unreviewed"]))
    if not t["days"]:
        o.append("  no integrated task yet")
    o.append("  total: %d integrated · reopened %s · followed up %s · Unreviewed %s"
             % (t["integrated"]["n"], ratio(t["reopened"]["n"], t["reopened"]["of"]),
                ratio(t["followed_up"]["n"], t["followed_up"]["of"]), ratio(t["unreviewed"]["n"], t["unreviewed"]["of"])))
    f = m["flow"]
    h = f["claim_to_integrated_hours"]
    o.append("speed and its cost:")
    o.append("  claim to INTEGRATED: median %s (%d tasks)" % ("%.1f h" % h["median"] if h["median"] is not None else "n/a", h["n"]))
    r = f["rejected_tasks"]
    o.append("  rejected at least once: %s reviewed tasks" % ratio(r["n"], r["of"]))
    nt = f["new_tip_after_approval"]
    o.append("  tasks with a new tip after an approval (rework without a reject): %s reviewed tasks" % ratio(nt["n"], nt["of"]))
    rr = f["review_rounds"]
    if rr["tasks"]:
        o.append("  review rounds per task: %.2f (%d rounds in %d tasks, %s; %s)" % (
            rr["per_task"], rr["rounds"], rr["tasks"], ratio(rr["rejects"], rr["rounds"]) + " rounds rejected",
            " · ".join("%s round%s %d" % (k, "" if k == "1" else "s", v) for k, v in sorted(rr["distribution"].items()))))
    else:
        o.append("  review rounds per task: no review yet")
    o += parallel_lines(m["tasks"]["parallel"])
    o.append("per command (calls · errors of known outcomes · median · p95; p95 needs %d timed calls):" % MIN_PCT)
    for c in m["commands"]:
        e = c["errors"]
        # Lines written before every command was timed carry no exit code: counted apart, not as successes (UAK-136).
        unk = c["calls"] - e["of"]
        o.append("  %-18s %5d call(s) · errors %s%s · median %s · p95 %s" % (
            c["command"], c["calls"], ratio(e["n"], e["of"]), " (outcome not recorded: %d)" % unk if unk > 0 else "",
            fmt_ms(c["median_ms"]), fmt_ms(c["p95_ms"])))
    if not m["commands"]:
        o.append("  no ledger lines yet (UAK-116 publishes them with `bb flush`)")
    hu = m["human"]
    o.append("human interventions:")
    qs = " · ".join("%s %d" % (k, v) for k, v in hu["queue_reasons"].items())
    qt = hu["queue_tasks"]
    o.append("  tasks the merge gate sent to a human: %s queued tasks%s" % (ratio(hu["queue_total"], qt["of"]), " (%s)" % qs if qs else ""))
    o.append("  tasks held in the queue only waiting their turn (no human): %d" % hu["waiting_for_gate"])
    o.append("  allow: %d freeze exceptions · %d test changes (human decisions)" % (hu["allow"]["freeze"], hu["allow"]["tests"]))
    mp = m["merge_paths"]
    n_of = lambda k: ratio(mp[k]["n"], mp[k]["of"])
    o.append("how tasks reached INTEGRATED (classified by %s):" % ("the base's own history" if mp["basis"] == "base history"
             else "the INTEGRATED event only: the base history is not available here"))
    o.append("  merged and pushed by the gate, no human (event `merge`): %s integrated tasks" % n_of("gate_pushed"))
    o.append("    of them, engine changes released by Merge-Engine: ci (Merge-Policy: ci), apart from the rest: %s" % n_of("gate_pushed_ci"))
    if mp["basis"] == "base history":
        o.append("  built by the gate, landed by a human after the queue asked (engine merge commit, then integrate): %s" % n_of("gate_built_human_landed"))
        o.append("  merged on the forge (PR merge commit or squash), then recorded with integrate: %s" % n_of("forge"))
        o.append("  recorded with integrate, merge commit not found or of another kind: %s" % n_of("recorded_unclassified"))
    else:
        o.append("  recorded with integrate (forge merge, or gate merge a human landed; not told apart): %s" % n_of("recorded_with_integrate"))
    if mp["classified_by_history"]:
        bh = mp["classified_by_history"]
        o.append("  %d of %d recorded tasks had a wrong, missing or unknown Merge-Commit and were classified by the base's history" % (bh["n"], bh["of"]))
    rr = mp["recorded_with_integrate"]
    o.append("  of the %d recorded with integrate: with an agent identity %s · by a human (Role: human) %s · Unreviewed: yes %s"
             % (rr["n"], n_of("recorded_with_agent_identity"), n_of("recorded_by_human"), n_of("recorded_unreviewed")))
    o.append("  (names like joahanmorales-11 are agent identities a person may drive: `Role: human` only marks a person's own name)")
    ou = m["outside"]
    o.append("work outside the kit:")
    dm = ou["direct_to_main"]
    o.append("  commits on the base with no task: %s first-parent commits" % ratio(dm["n"], dm["of"]) if dm
             else "  commits on the base with no task: n/a (no base branch visible here)")
    ig = ou["integrated_outside_field"]
    o.append("  recorded as Integrated-Outside (work that reached the base outside the gate: no task of its own, or a forge merge with no approval): %s integrated tasks"
             % ratio(ig["n"], ig["of"]))
    mn = ou["manual_notes"]
    o.append("  manual notes: %d" % mn["count"] if mn["recorded"] else "  manual notes: not recorded yet")
    import untrusted  # the shared cleaner: ids are checked when read, and cleaned again where shown
    clean = untrusted.clean
    uo, ra = ou["unreviewed_open"], ou["reviewed_after"]
    if uo["n"] or ra["approve"] or ra["reject"]:
        o.append("merged without a review (Unreviewed: yes), and whether anyone looked at the code since:")
        o.append("  not yet reviewed after the merge: %d%s" % (uo["n"], " (%s)" % ", ".join(clean(i) for i in uo["ids"]) if uo["n"] else ""))
        rj = "; ".join("%s, %s" % (clean(x["id"]), "follow-up " + clean(x["follow_up"]) if x["follow_up"] else "no follow-up") for x in ra["rejects"])
        o.append("  reviewed after the merge: approve %d · reject %d%s" % (ra["approve"], ra["reject"], " (%s)" % rj if rj else ""))
    return "\n".join(o)


def task_view(data, tid, now):
    t = data["tasks"].get(tid)
    if not t:
        return None
    hist = t["hist"]
    # Time in each state: a gap belongs to the state the previous move put the task in. REVIEW splits into who has the
    # ball: the reviewer (after done), the owner (after a reject) and the merge (after an approve).
    spans, prev, label = {}, None, None
    for e in hist:
        if prev is not None:
            spans[label] = spans.get(label, 0) + max(0, e["epoch"] - prev)
        v = verdict_of(e)
        if e["state"] == "INTEGRATED":
            label, prev = None, None
            continue
        label = {"approve": "APPROVED (waiting for the merge)", "reject": "REJECTED (rework)"}[v["verdict"]] if v else \
            ("REVIEW (waiting for a reviewer)" if e["state"] == "REVIEW" else e["state"])
        prev = e["epoch"]
    if prev is not None and t["f"].get("State") not in ("INTEGRATED", "CANCELLED"):
        spans[label] = spans.get(label, 0) + max(0, now - prev)
    rounds = [v for v in (verdict_of(e) for e in hist) if v]
    ie = integrated_event(t)
    integ = None
    if ie:
        how = "gate merge" if ie["text"].startswith("merge") else ("integrate" if ie["text"].startswith("integrate") else ie["text"][:30])
        integ = {"by": ie["actor"], "how": how, "epoch": ie["epoch"], "unreviewed": t["f"].get("Unreviewed") == "yes",
                 "outside_gate": t["f"].get("Integrated-Outside") == "yes"}
    cmds, errs = {}, []
    for r in data["ledger"]:
        if r["task"] != tid:
            continue
        c = cmds.setdefault(r["cmd"], {"command": r["cmd"], "calls": 0, "errors": 0})
        c["calls"] += 1
        if r["rc"].isdigit() and r["rc"] != "0":
            c["errors"] += 1
            errs.append({"epoch": r["epoch"], "command": r["cmd"], "exit": int(r["rc"]), "code": r["code"], "agent": r["agent"]})
    return {"task": tid, "state": t["f"].get("State", "?"), "owner": t["f"].get("Owner", "?"),
            "states": [{"state": k, "seconds": v} for k, v in spans.items()],
            "rounds": rounds, "integrated": integ,
            "commands": sorted(cmds.values(), key=lambda c: (-c["calls"], c["command"])), "errors": errs}


def render_task(v):
    o = ["UAK METRICS · %s · %s · owner %s" % (v["task"], v["state"], v["owner"]), "time in each state:"]
    o += ["  %-34s %s" % (s["state"], hhmm(s["seconds"])) for s in v["states"]] or ["  no history yet"]
    o.append("review rounds: %d" % len(v["rounds"]))
    for i, r in enumerate(v["rounds"], 1):
        o.append("  %d. %s by %s%s%s" % (i, r["verdict"], r["reviewer"], " on " + r["sha"] if r["sha"] else "",
                                         " (%s)" % r["model"] if r["model"] != "unknown" else ""))
    g = v["integrated"]
    o.append("integrated: by %s (%s)%s%s" % (g["by"], g["how"], ", recorded Unreviewed" if g["unreviewed"] else "",
                                            ", outside the gate" if g["outside_gate"] else "") if g else "integrated: not yet")
    o.append("commands: " + (" · ".join("%s %d%s" % (c["command"], c["calls"], " (%d failed)" % c["errors"] if c["errors"] else "")
                                       for c in v["commands"]) or "none in the ledger"))
    for e in v["errors"]:
        o.append("  error: %s exit %d%s by %s" % (e["command"], e["exit"], "" if e["code"] == "-" else " " + e["code"], e["agent"]))
    return "\n".join(o)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="uak metrics")
    ap.add_argument("--since", type=int, metavar="DAYS")
    ap.add_argument("--task", metavar="ID")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--trend", action="store_true", help="per week and last 7 days against the 7 before, reject causes, lessons")
    ap.add_argument("--claims", metavar="DIR")
    ap.add_argument("--fresh", action="store_true", help="accepted; metrics always fetches")
    a = ap.parse_args(argv)
    if a.since is not None and a.since < 1:
        print("metrics: --since needs a number of days of 1 or more", file=sys.stderr)
        return 2
    if a.trend and (a.task or a.since is not None):
        print("metrics: --trend takes no --task or --since (it has its own windows)", file=sys.stderr)
        return 2
    if a.task and not TASK_RE.match(a.task):
        print("metrics: %s is not a task ID" % a.task, file=sys.stderr)
        return 2
    now = int(os.environ.get("UAK_METRICS_NOW") or time.time())
    top = dash.run_git("rev-parse", "--show-toplevel")
    root = top.stdout.decode("utf-8", "replace").strip() if top.returncode == 0 else None
    if not root and not a.claims:
        print("metrics: not a Git repository", file=sys.stderr)
        return 2
    tmp = None
    try:
        if not a.claims and dash.run_git("ls-remote", "--exit-code", "--heads", os.environ.get("UAK_REMOTE", "origin"),
                                         "claims", cwd=root).returncode != 0:
            print("metrics: no remote claims branch yet", file=sys.stderr)
            return 2
        claims, _ = dash.snapshot(root or ".", a.claims)
        tmp = None if a.claims else claims
        data = load(claims)
        if a.task:
            v = task_view(data, a.task, now)
            if v is None:
                print("metrics: %s is not on the claims branch" % a.task, file=sys.stderr)
                return 1
            print(json.dumps(v, ensure_ascii=False, indent=1) if a.json else render_task(v))
            return 0
        if a.trend:
            data["_git"] = git_context(data, root, bool(a.claims))
            tr = trend(data, now)
            print(json.dumps(tr, ensure_ascii=False, indent=1) if a.json else render_trend(tr))
            return 0
        m = build(data, a.since, now, root, bool(a.claims))
        print(json.dumps(m, ensure_ascii=False, indent=1) if a.json else render(m))
        return 0
    except RuntimeError as exc:
        print("metrics: %s" % exc, file=sys.stderr)
        return 1
    finally:
        if tmp:
            shutil.rmtree(str(tmp), ignore_errors=True)


if __name__ == "__main__":
    import ledger_py  # UAK-136: closes this command's ledger line
    sys.exit(ledger_py.run(main))
