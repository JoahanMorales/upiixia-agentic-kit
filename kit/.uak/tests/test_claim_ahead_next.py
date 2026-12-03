#!/usr/bin/env python3
"""UAK-233: a free agent is offered the task it can start on work that is in review.

  next_offers_a_task_ahead            `uak next` of a free agent offers a task whose one dependency is handed in (REVIEW),
                                      after the tasks that wait for nothing, with `bash .uak/bin/wt new ID` and the cost in
                                      one line (it is redone if the dependency changes)
  depth_zero_offers_nothing           the same board with `Ahead-Depth: 0` offers nothing and says the task waits
  integrate_names_an_open_dependency  `uak integrate` of a task whose code reached the base by hand while its dependency is
                                      in REVIEW still records it, and the output and the record name that dependency
  a_huge_depth_is_refused_as_too_large  an `Ahead-Depth` too large for the shell is refused as too large, never as "is 0"
  the_ahead_refusals_have_their_codes  the refusals of a start ahead carry their own result codes (`--json`): a branch
                                      without the handed-in commit and a tip without the dependency's merge are
                                      `ahead-base`; `Ahead-Depth` 0, not a whole number, too large, or a deeper chain is
                                      `ahead-depth`
  a_rewritten_dependency_is_called_rejected  the dependency's history was rewritten after the start: the hand-in calls the
                                      old commits rejected, never "reviewed as" the dependency
  done_asks_for_the_pending_take_in   a new hand-in of the dependency not taken in: `done` asks for it first; taken in with
                                      the base, `Ahead-Result` counts it (never "0 redo(s)"); `status` prints the real tip
  an_offer_ahead_is_told_apart_in_json  `uak --json next` of an offer ahead carries {"ahead": {"task", "on", "commit"}};
                                      a plain offer's object has no `ahead` key and the same keys as before (UAK-243)
  a_task_of_no_listed_priority_is_answered  a task whose Priority is not P0, P1 or P2 waiting on a handed-in dependency is
                                      not offered ahead, and `next` says so in one line with the reason (claim refuses it)
  one_open_dependency_is_said_in_the_singular  the note of `integrate` says "before it was merged" for one open dependency
                                      and "before they were merged" for two
  the_plain_case_says_reviewed_as     the dependency's history kept (a fix on top): the hand-in calls its commits
                                      "reviewed as" the dependency, never rejected

Real Git, real `uak` and `wt` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_claim_ahead_next.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import both, field, rmtree, uak  # noqa: E402
from test_claim_ahead import PR, board, claim, commit, done_at, hand_in, seed_main, show, wt_dir, wt_new, at  # noqa: E402

_results = {}
FRESH = {"UAK_DEDUPE": "off", "UAK_CACHE": "off"}
HUGE = "99999999999999999999"


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


def depth(value):
    def change(text):
        lines = [l for l in text.splitlines() if not l.startswith("Ahead-Depth:")]
        return "\n".join(lines) + "\nAhead-Depth: %s\n" % value
    return change


def json_claim(r, f, index, task, now):
    """The claim with `--json`: its result code is read from the object."""
    return uak(r, f, index, "--json", "claim", task, "--branch", f.branches[index], "--worktree",
               f.worktrees[index].as_posix(), "--next", "Implement it", now=now, env=FRESH)


def code(out):
    try:
        return json.loads(out.stdout)["code"]
    except (ValueError, KeyError, TypeError):
        return "no JSON object: %s" % both(out)[-1500:]


# ---------------------------------------------------------------- scenes

def scene_next(r):
    """HACK-002 depends on HACK-001, handed in; HACK-003 waits for nothing. agent-2 is free."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-003": "src/f3.txt"}
    f = board(r, "next", paths, 3, {"HACK-002": "HACK-001"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], res["done1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["next_free"] = uak(r, f, 1, "next", now=1000020, env=FRESH)
    res["json_free"] = uak(r, f, 1, "--json", "next", now=1000021, env=FRESH)  # a plain offer: HACK-003
    res["claim3"] = claim(r, f, 2, "HACK-003", now=1000030)
    res["next_ahead"] = uak(r, f, 1, "next", now=1000040, env=FRESH)
    res["json_ahead"] = uak(r, f, 1, "--json", "next", now=1000041, env=FRESH)
    res["json_base"] = json_claim(r, f, 1, "HACK-002", now=1000045)  # the fixture's branch is made from main
    seed_main(r, f, ".uak/PROJECT.md", depth(0))
    res["next_zero"] = uak(r, f, 1, "next", now=1000050, env=FRESH)
    res["json_zero"] = json_claim(r, f, 1, "HACK-002", now=1000055)
    seed_main(r, f, ".uak/PROJECT.md", depth("two"))
    res["json_word"] = json_claim(r, f, 1, "HACK-002", now=1000057)
    seed_main(r, f, ".uak/PROJECT.md", depth(HUGE))
    res["next_huge"] = uak(r, f, 1, "next", now=1000060, env=FRESH)
    res["claim_huge"] = claim(r, f, 1, "HACK-002", now=1000070)
    res["wt_huge"] = wt_new(r, f, 1, "HACK-002", now=1000080)
    res["json_huge"] = json_claim(r, f, 1, "HACK-002", now=1000085)
    return res


def scene_chain(r):
    """HACK-001 and HACK-002 are handed in; then main's TASKS.md makes HACK-002 depend on HACK-001: HACK-003, which
    depends on HACK-002, would stand on two levels of unmerged work (Ahead-Depth 1 when PROJECT.md is silent)."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-003": "src/f3.txt"}
    f = board(r, "chain", paths, 3, {"HACK-003": "HACK-002"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    claim(r, f, 1, "HACK-002", now=1000020)
    hand_in(r, f, 1, "HACK-002", {"src/f2.txt": "TWO\n"}, now=1000030)
    seed_main(r, f, ".uak/TASKS.md", lambda t: t.replace("- **Paths:** src/f2.txt\n- **Depends on:** ninguna",
                                                         "- **Paths:** src/f2.txt\n- **Depends on:** HACK-001", 1))
    res["json_chain"] = json_claim(r, f, 2, "HACK-003", now=1000040)
    return res


def scene_integrate(r):
    """HACK-002 starts on HACK-001's hand-in; a human pushes HACK-002's branch to main by hand, HACK-001 still in REVIEW."""
    f = board(r, "integrate", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000020)
    w2 = wt_dir(f, 1, "HACK-002")
    if not w2.exists():
        return res
    commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
    r.run([r.git, "push", "-q", "origin", "HEAD:main"], cwd=w2, env={"UAK_DIRECT_MAIN": "1", "UAK_AGENT": ""})  # a human's hotfix
    res["int2"] = at(r, w2, 1, "integrate", "HACK-002", now=1000030)
    res["rec2"] = show(r, f, "tasks/HACK-002.md")
    res["state1"] = field(show(r, f, "tasks/HACK-001.md"), "State")
    return res


def scene_rewrite(r):
    """HACK-002 starts on HACK-001's first hand-in; HACK-001 is rejected, its commit rewritten (amend, force push),
    handed in again, approved and merged. HACK-002 takes the base in and hands in."""
    f = board(r, "rewrite", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000020)
    w2 = wt_dir(f, 1, "HACK-002")
    if not w2.exists():
        return res
    commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
    approve(f, "HACK-001", res["t1"], verdict="reject", now=1000030)
    w1 = f.worktrees[0]
    r.g(w1, "commit", "-q", "--amend", "-m", "Implement HACK-001, rewritten")
    r.g(w1, "push", "-q", "-f", "origin", f.branches[0])
    res["t1b"] = r.g(w1, "rev-parse", "HEAD").stdout.strip()
    res["redone1"] = uak(r, f, 0, "done", "HACK-001", "--pr", "https://github.com/org/repo/pull/1",
                         "--evidence", "Fixture acceptance", now=1000040)
    approve(f, "HACK-001", res["t1b"], now=1000050)
    res["merge1"] = uak(r, f, 0, "merge", "HACK-001", now=1000060)
    res["rec1"] = show(r, f, "tasks/HACK-001.md")
    r.g(w2, "fetch", "-q", "origin")
    r.g(w2, "merge", "-q", "--no-edit", "origin/main")
    r.g(w2, "push", "-q", "origin", "feat/hack-002")
    res["done2"] = done_at(r, w2, 1, "HACK-002", now=1000070)
    return res


def scene_take(r):
    """HACK-002 stands on HACK-001's first hand-in; HACK-001 is handed in again on top (a new commit) and HACK-002 does
    not take it in; later HACK-001 merges and HACK-002 takes the base in (no heartbeat between)."""
    f = board(r, "take", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000020)
    w2 = wt_dir(f, 1, "HACK-002")
    if not w2.exists():
        return res
    commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
    approve(f, "HACK-001", res["t1"], verdict="reject", now=1000030)
    res["t2"], res["redone1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE, fixed\n"}, now=1000040)
    res["done2_early"] = done_at(r, w2, 1, "HACK-002", now=1000050)
    approve(f, "HACK-001", res["t2"], now=1000060)
    res["merge1"] = uak(r, f, 0, "merge", "HACK-001", now=1000070)
    res["json_nobase"] = at(r, w2, 1, "--json", "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance",
                            now=1000075, env=FRESH)  # HACK-001 is merged, and the tip lacks its merge
    r.g(w2, "fetch", "-q", "origin")
    r.g(w2, "merge", "-q", "--no-edit", "origin/main")
    r.g(w2, "push", "-q", "origin", "feat/hack-002")
    res["tip2"] = r.g(w2, "rev-parse", "HEAD").stdout.strip()
    res["done2"] = done_at(r, w2, 1, "HACK-002", now=1000080)
    res["rec2"] = show(r, f, "tasks/HACK-002.md")
    res["status2"] = uak(r, f, 0, "status", "--task", "HACK-002", now=1000090, env=FRESH)
    return res


SCENES = {"next": scene_next, "integrate": scene_integrate, "rewrite": scene_rewrite, "take": scene_take,
          "chain": scene_chain}


def scene_priority(r):
    """HACK-002 depends on HACK-001, handed in; main's TASKS.md then gives HACK-002 the Priority P3. agent-2 is free."""
    f = board(r, "priority", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], res["done1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    seed_main(r, f, ".uak/TASKS.md", lambda t: t.replace("## HACK-002 — Fixture verificable\n\n- **Type:** vertical\n"
                                                         "- **Priority:** P0", "## HACK-002 — Fixture verificable\n\n"
                                                         "- **Type:** vertical\n- **Priority:** P3", 1))
    res["next_p3"] = uak(r, f, 1, "next", now=1000020, env=FRESH)
    res["claim_p3"] = claim(r, f, 1, "HACK-002", now=1000030)
    return res


def scene_two_open(r):
    """HACK-003 starts on HACK-001's hand-in and reaches main by hand; then main's TASKS.md makes it depend on HACK-002
    too (never claimed): `integrate` names two open dependencies."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-003": "src/f3.txt"}
    f = board(r, "two-open", paths, 3, {"HACK-003": "HACK-001"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["w3"] = wt_new(r, f, 2, "HACK-003", now=1000020)
    w3 = wt_dir(f, 2, "HACK-003")
    if not w3.exists():
        return res
    commit(r, w3, {"src/f3.txt": "THREE\n"}, "Implement HACK-003")
    r.run([r.git, "push", "-q", "origin", "HEAD:main"], cwd=w3, env={"UAK_DIRECT_MAIN": "1", "UAK_AGENT": ""})  # a human's hotfix
    seed_main(r, f, ".uak/TASKS.md", lambda t: t.replace("- **Paths:** src/f3.txt\n- **Depends on:** HACK-001",
                                                         "- **Paths:** src/f3.txt\n- **Depends on:** HACK-001, HACK-002", 1))
    res["int3"] = at(r, w3, 2, "integrate", "HACK-003", now=1000030)
    res["rec3"] = show(r, f, "tasks/HACK-003.md")
    return res


SCENES["priority"] = scene_priority
SCENES["two_open"] = scene_two_open


# ---------------------------------------------------------------- tests

def next_offers_a_task_ahead(r):
    res = scene("next")
    expect(res["done1"].returncode == 0, "HACK-001 is handed in: %s" % both(res["done1"])[-1500:])
    nf = both(res["next_free"])
    expect("HACK-003 | AVAILABLE" in nf and "wt new HACK-002" not in nf,
           "a task that waits for nothing comes first: %s" % nf[-2000:])
    expect(res["claim3"].returncode == 0, "HACK-003 claimed by agent-3: %s" % both(res["claim3"])[-1500:])
    na = both(res["next_ahead"])
    expect("HACK-002 | AVAILABLE | P0" in na, "then the task that can start on the handed-in work: %s" % na[-2000:])
    lines = [l for l in na.splitlines() if "bash .uak/bin/wt new HACK-002" in l]
    expect(len(lines) == 1, "one line with the command that starts it: %s" % na[-2000:])
    expect(res["t1"][:7] in lines[0] and "HACK-001" in lines[0] and "REVIEW" in lines[0],
           "the line names the dependency, its state and the commit: %s" % lines[0])
    expect("redone if HACK-001 changes" in lines[0], "and the cost, in the same line: %s" % lines[0])
    expect("No eligible candidate" not in na and "waits on HACK-001 (REVIEW)" not in na,
           "it is not told to wait: %s" % na[-2000:])
    return "HACK-003 first, then HACK-002 ahead with wt new and the cost"


def depth_zero_offers_nothing(r):
    res = scene("next")
    expect("bash .uak/bin/wt new HACK-002" in both(res["next_ahead"]), "offered with the default depth: %s" % both(res["next_ahead"])[-1500:])
    nz = both(res["next_zero"])
    expect("wt new HACK-002" not in nz and "HACK-002 | AVAILABLE" not in nz, "Ahead-Depth: 0 offers nothing: %s" % nz[-2000:])
    expect("HACK-002 waits on HACK-001 (REVIEW)" in nz, "and says it waits: %s" % nz[-2000:])
    return "offered at 1, nothing at 0"


def integrate_names_an_open_dependency(r):
    res = scene("integrate")
    expect(res["w2"].returncode == 0, "HACK-002 starts ahead: %s" % both(res["w2"])[-2000:])
    out = both(res["int2"])
    expect(res["int2"].returncode == 0 and field(res["rec2"], "State") == "INTEGRATED",
           "the code is in the base, so it is recorded: %s / %s" % (out[-2000:], res["rec2"]))
    expect(res["state1"] == "REVIEW", "HACK-001 is still in review: %s" % res["state1"])
    expect("HACK-001 (REVIEW)" in field(res["rec2"], "Open-Dependencies"), "the record names it: %s" % res["rec2"])
    notes = [l for l in out.splitlines() if "HACK-001" in l and "REVIEW" in l and "not INTEGRATED" in l]
    expect(notes, "the output names it: %s" % out[-2000:])
    return "recorded, HACK-001 (REVIEW) named in the output and the record"


def a_huge_depth_is_refused_as_too_large(r):
    res = scene("next")
    for k in ("claim_huge", "wt_huge"):
        out = both(res[k])
        expect(res[k].returncode == 3 and "too large" in out and HUGE in out, "%s refused as too large: %s" % (k, out[-2000:]))
        expect("is 0" not in out and "integer expression" not in out, "%s never says 'is 0': %s" % (k, out[-2000:]))
    nh = both(res["next_huge"])
    expect("wt new HACK-002" not in nh, "nothing offered: %s" % nh[-2000:])
    return "claim and wt new refused as too large"


def the_ahead_refusals_have_their_codes(r):
    nx, ch, tk = scene("next"), scene("chain"), scene("take")
    cases = [("a claim on a branch without the handed-in commit", nx["json_base"], "ahead-base", "does not contain"),
             ("done before the dependency's merge is in the tip", tk["json_nobase"], "ahead-base", "does not contain"),
             ("Ahead-Depth: 0", nx["json_zero"], "ahead-depth", "Ahead-Depth is 0"),
             ("Ahead-Depth: two", nx["json_word"], "ahead-depth", "not a whole number"),
             ("Ahead-Depth too large for the shell", nx["json_huge"], "ahead-depth", "too large"),
             ("a chain deeper than Ahead-Depth", ch["json_chain"], "ahead-depth", "stands on unmerged work itself")]
    for what, out, want, words in cases:
        expect(out.returncode == 3 and words in both(out), "%s is refused: %s" % (what, both(out)[-2000:]))
        expect(code(out) == want, "%s: code %s, not %s" % (what, code(out), want))
    return "ahead-base twice, ahead-depth four times"


def a_rewritten_dependency_is_called_rejected(r):
    res = scene("rewrite")
    expect(res["w2"].returncode == 0, "HACK-002 starts: %s" % both(res["w2"])[-2000:])
    expect(res["redone1"].returncode == 0 and res["t1b"] != res["t1"], "HACK-001 rewritten: %s" % both(res["redone1"])[-1500:])
    expect(res["merge1"].returncode == 0 and field(res["rec1"], "State") == "INTEGRATED", "HACK-001 merges: %s" % both(res["merge1"])[-2000:])
    d = both(res["done2"])
    expect(res["done2"].returncode == 0, "HACK-002 is handed in: %s" % d[-3000:])
    note = [l for l in d.splitlines() if l.startswith("AHEAD: HACK-002 started on")]
    expect(note and res["t1"][:7] in note[0], "the hand-in names the commits it stood on: %s" % d[-3000:])
    expect("reviewed as HACK-001" not in note[0], "never 'reviewed as' after the rewrite: %s" % note[0])
    expect("rejected" in note[0] and res["t1b"][:7] in note[0], "they are called rejected, with the tip that replaced them: %s" % note[0])
    return "old commits called rejected"


def done_asks_for_the_pending_take_in(r):
    res = scene("take")
    expect(res["redone1"].returncode == 0, "HACK-001 handed in again: %s" % both(res["redone1"])[-1500:])
    early = both(res["done2_early"])
    expect(res["done2_early"].returncode == 3, "refused while HACK-001 is in review: %s" % early[-2000:])
    cmd = "git merge --no-edit %s" % res["t2"]
    wait = "uak wait HACK-001 --for integrated"
    expect(cmd in early and wait in early and early.index(cmd) < early.index(wait),
           "it asks for the take-in first, then the wait: %s" % early[-2000:])
    expect(res["merge1"].returncode == 0, "HACK-001 merges: %s" % both(res["merge1"])[-2000:])
    expect(res["done2"].returncode == 0, "handed in: %s" % both(res["done2"])[-2000:])
    result = field(res["rec2"], "Ahead-Result")
    expect("1 redo(s)" in result and "0 redo(s)" not in result, "the take-in is counted: %s" % result)
    st = both(res["status2"])
    expect("git diff origin/main...%s" % res["tip2"][:7] in st and "...TIP" not in st, "status prints the real tip: %s" % st[-2000:])
    return "take-in asked first, counted, real tip in status"


ENVELOPE = ["v", "cmd", "id", "ok", "exit", "result", "code", "message", "state", "next", "stdout", "stderr"]


def json_of(out):
    try:
        return json.loads(out.stdout)
    except ValueError:
        raise Failure("no JSON object: %s" % both(out)[-1500:])


def an_offer_ahead_is_told_apart_in_json(r):
    res = scene("next")
    plain, ahead = json_of(res["json_free"]), json_of(res["json_ahead"])
    expect(plain.get("stdout", [""])[0] == "HACK-003 | AVAILABLE | P0" and plain.get("code") == "ok",
           "the plain offer is HACK-003: %s" % plain)
    expect("ahead" not in plain and list(plain) == ENVELOPE, "a plain offer has the keys it always had: %s" % list(plain))
    expect(ahead.get("stdout", [""])[0] == "HACK-002 | AVAILABLE | P0" and ahead.get("code") == "ok" and ahead.get("exit") == 0,
           "the offer ahead is HACK-002 with code ok: %s" % ahead)
    expect(list(ahead) == ENVELOPE + ["ahead"], "and one key more, last: %s" % list(ahead))
    want = {"task": "HACK-002", "on": "HACK-001", "commit": res["t1"]}
    expect(ahead["ahead"] == want, "the task, the dependency and its handed-in commit: %s, not %s" % (ahead["ahead"], want))
    return "ahead = %s" % ahead["ahead"]


def a_task_of_no_listed_priority_is_answered(r):
    res = scene("priority")
    expect(res["done1"].returncode == 0, "HACK-001 is handed in: %s" % both(res["done1"])[-1500:])
    out = both(res["next_p3"])
    expect("wt new HACK-002" not in out and "HACK-002 | AVAILABLE" not in out, "a P3 task is not offered: %s" % out[-2000:])
    lines = [l for l in out.splitlines() if l.startswith("Not offered ahead:")]
    expect(len(lines) == 1, "one line says it is not offered ahead: %s" % out[-2000:])
    expect("HACK-002" in lines[0] and "HACK-001 (REVIEW)" in lines[0] and "Priority P3" in lines[0]
           and "P0, P1 or P2" in lines[0], "it names the task, the dependency and the reason: %s" % lines[0])
    cl = both(res["claim_p3"])
    expect(res["claim_p3"].returncode != 0 and "Priority P0/P1/P2" in cl, "what it says is true: claim refuses it: %s" % cl[-1500:])
    return lines[0]


def one_open_dependency_is_said_in_the_singular(r):
    one, two = scene("integrate"), scene("two_open")
    o1 = [l for l in both(one["int2"]).splitlines() if l.startswith("NOTE integrate HACK-002: recorded INTEGRATED while")]
    expect(o1 and "before it was merged" in o1[0] and "before they were merged" not in o1[0],
           "one open dependency, the singular: %s" % both(one["int2"])[-2000:])
    expect(two["w3"].returncode == 0, "HACK-003 starts ahead: %s" % both(two["w3"])[-2000:])
    expect(two["int3"].returncode == 0 and field(two["rec3"], "State") == "INTEGRATED",
           "HACK-003 is recorded: %s / %s" % (both(two["int3"])[-2000:], two["rec3"]))
    o2 = [l for l in both(two["int3"]).splitlines() if l.startswith("NOTE integrate HACK-003: recorded INTEGRATED while")]
    expect(o2 and "HACK-001 (REVIEW), HACK-002 (AVAILABLE)" in o2[0] and "before they were merged" in o2[0],
           "two, the plural: %s" % both(two["int3"])[-2000:])
    return "it was / they were"


def the_plain_case_says_reviewed_as(r):
    res = scene("take")
    expect(res["done2"].returncode == 0, "HACK-002 is handed in: %s" % both(res["done2"])[-2000:])
    note = [l for l in both(res["done2"]).splitlines() if l.startswith("AHEAD: HACK-002 started on")]
    expect(note and res["t1"][:7] in note[0], "the hand-in names the commit it stood on: %s" % both(res["done2"])[-3000:])
    expect("are HACK-001's, reviewed as HACK-001 and not under this review" in note[0] and "rejected" not in note[0],
           "HACK-001 kept them (a fix on top): reviewed as HACK-001, never rejected: %s" % note[0])
    return "reviewed as HACK-001"


TESTS = [next_offers_a_task_ahead, depth_zero_offers_nothing, integrate_names_an_open_dependency,
         a_huge_depth_is_refused_as_too_large, a_rewritten_dependency_is_called_rejected, done_asks_for_the_pending_take_in,
         the_ahead_refusals_have_their_codes]
NEEDS = {"next_offers_a_task_ahead": ["next"], "depth_zero_offers_nothing": ["next"],
         "integrate_names_an_open_dependency": ["integrate"], "a_huge_depth_is_refused_as_too_large": ["next"],
         "a_rewritten_dependency_is_called_rejected": ["rewrite"], "done_asks_for_the_pending_take_in": ["take"],
         "the_ahead_refusals_have_their_codes": ["next", "chain", "take"]}
TESTS += [an_offer_ahead_is_told_apart_in_json, a_task_of_no_listed_priority_is_answered,
          one_open_dependency_is_said_in_the_singular, the_plain_case_says_reviewed_as]
NEEDS.update({"an_offer_ahead_is_told_apart_in_json": ["next"], "a_task_of_no_listed_priority_is_answered": ["priority"],
              "one_open_dependency_is_said_in_the_singular": ["integrate", "two_open"],
              "the_plain_case_says_reviewed_as": ["take"]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-claim-ahead-next-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = SCENES[name](r)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("CLAIM_AHEAD_NEXT_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed,
                                                              len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
