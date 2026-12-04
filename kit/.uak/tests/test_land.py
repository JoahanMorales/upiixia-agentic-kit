#!/usr/bin/env python3
"""UAK-276: `uak land ID --reason TEXT`, the human's merge in one command.

When the gate answers MERGE_HUMAN the person checked that the pull request was mergeable and its checks green, merged it
on the forge, updated the main checkout and ran `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason TEXT`
from memory: ten times in three days (2026-12-01 to 03) in the maintainer's session. `land` does those steps, one line
each (checked, merged, fetched, recorded), only for a human, and only when the task is approved at the pull request's
current head by a reviewer who is not the author (the gate's approval_check), the forge says the pull request is open and
mergeable, and every required check of that head is green (rm_ci_commit). It merges with a merge commit whose message it
writes itself, naming the head it checked (`gh pr merge --match-head-commit`), then records through integrate.

  land_merges_and_records_an_approved_green_pr   checked, merged (a merge commit of the base and the tip, the kit's own
                                                 message, never the PR's body), fetched (the main checkout moves), recorded
  land_is_refused_to_an_agent                    an agent, an agent that sets UAK_HUMAN to its own name, a task worktree
                                                 (its .uak-env), UAK_HUMAN from a file, a human name that is an agent of
                                                 claims; the guard asks as for integrate --reason; MCP refuses it
  land_is_refused_without_an_approval_of_the_head an approval of an older SHA does not land the current head
  land_is_refused_for_an_unmergeable_pr          a conflict, mergeability not computed, a PR closed without a merge
  land_is_refused_when_a_required_check_is_not_green   a red check, a check still running
  an_unread_forge_refuses_land                   a failed read, an answer cut short, an unknown word, no answer within
                                                 UAK_FORGE_READ_SECONDS, a checks read that failed: forge-unread
  land_names_the_head_it_checked                 a push between the check and the merge: the forge refuses, nothing lands
  a_second_land_finishes_after_the_forge_merged  merged on the forge, then the connection dropped: the next land only
                                                 records (no second merge, no checks); a third says INTEGRATED
  a_squash_on_the_forge_is_recorded_as_the_reviewers   squashed on the forge and main moved on: recorded with the forge's
                                                 merge commit, Reviewer judge, never "outside the gate"
  land_refuses_a_secret_and_cleans_control_characters   a key-shaped reason or title, a reason over 300 characters:
                                                 refused before the forge (kind named, value never); ESC, tab cleaned
  the_cleaner_is_byte_exact_and_counts_characters   land's one cleaner, byte for byte (every C0, DEL, each C1, bytes
                                                 that are not UTF-8, zero-width and bidi characters: `?` or a space;
                                                 letters kept); a cut at a character; the reason counted in characters
                                                 (200 x "é" is 200); keys glued to a word refused before any forge call
  a_landing_carries_no_control_character         a C1 CSI in the title, 200 x "é" and C1 in the reason: landed; the
                                                 title cut at 256 characters; stdout, stderr, the commit and the
                                                 forge's merge call are valid UTF-8 with no C0 (but newline), DEL or C1
  a_split_key_is_refused_in_the_title_and_the_reason   a key split by U+200B, U+0085 or a tab, in the reason or the
                                                 title: refused before the merge (the scan reads the raw, the cleaned
                                                 and the stripped text)
  a_failing_cleaner_stops_land_in_a_sentence     an awk that fails: land says so, nothing merged, no forge call
  land_bounds_every_forge_read_in_gh_review_mode Review-Mode gh: approval_check's reads bounded too; then it lands
  land_without_gh_prints_the_manual_steps        no gh on PATH, or a remote not on GitHub: the two steps, nothing changed
  land_refuses_a_dirty_main_checkout             a tracked change in the main checkout: refused before the forge is asked

Real Git, real `uak` (claims review mode, as this repository) on local bare remotes; the forge is the `gh` stand-in of
test_merge_train.py for the checks, wrapped by one that answers the pull request read (GH_Q_PR) and `gh pr merge` the
way GitHub does (a merge commit pushed to the bare remote; refused when the head is not --match-head-commit).
Windows runs six cases (WINDOWS_SET; the result line counts the others as skipped); Linux and macOS run them all.
Standard library only. Run: python3 kit/.uak/tests/test_land.py [--case NAME] [--package KIT]."""
import argparse
import importlib.machinery
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_merge_train as tmt  # noqa: E402
from test_hack import Failure, expect  # noqa: E402
from test_region_claims import both, field, rmtree  # noqa: E402

PACKAGE = Path(__file__).resolve().parents[2]
LAND_PROJECT = tmt.TRAIN_PROJECT + "Merge-Engine-Checks: build\n"
TITLE = "HACK-001: Fixture verificable"
REASON = "the gate sent it to me; I read the diff"
AI_LINE = "Co-" + "Authored-By: Some Model <model@example.invalid>"
# GH_Q_PR as the real gh 2.102.0 answered it on 2026-12-03 (GET only, a public repository): a merged pull request and an
# open one (mergeable null on the first read, then true/blocked). The stand-in's rows must have their shape.
REAL_PR_ROWS = [
    "b129b4dfe92c032a129d44010e2706958f98c55e|main|feat/uak-251|closed|true|null|unknown|"
    "d166a598e4b5e0751dda408185499fef6fbdf43d|188|UAK-251: the prompt scan stops calling code and placeholders a password",
    "1532cb2a01c53bd71eef3c2bcaaba8eaf96c28b1|main|feat/uak-260|open|false|null|unknown|"
    "cd1afefb22b17fef526e68167c000e82760f07b2|198|UAK-260: `integrate` and PROTOCOL.md say the same about work merged outside the gate",
    "1532cb2a01c53bd71eef3c2bcaaba8eaf96c28b1|main|feat/uak-260|open|false|true|blocked|"
    "cd1afefb22b17fef526e68167c000e82760f07b2|198|UAK-260: `integrate` and PROTOCOL.md say the same about work merged outside the gate",
]
ROW_SHAPE = re.compile(r"^[0-9a-f]{40}\|[^|]+\|[^|]+\|(open|closed)\|(true|false)\|(true|false|null)\|[a-z_]+\|([0-9a-f]{40})?\|[0-9]+\|.+$")

# The pull request (`gh api repos/O/R/pulls/N --jq GH_Q_PR`, answered only for that query) and `gh pr merge`; every other
# call goes to the train's stand-in (gh-train). The head is the branch's tip on the bare remote, read at each call.
LAND_STUB = r"""#!/usr/bin/env bash
M=$MOCK_DIR
R=$(cat "$M/remote")
B=$(cat "$M/pr-branch")
if [ "$1 $2" = "pr merge" ]; then
  printf '%s\n' "$*" >> "$M/calls"
  [ ! -f "$M/merge-fail" ] || { cat "$M/merge-fail" >&2; exit 1; }
  [ ! -f "$M/before-merge" ] || bash "$M/before-merge"
  shift 2; head=; subj=; body=; method=
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --match-head-commit) head=$2; shift;;
      -t|--subject) subj=$2; shift;;
      -b|--body) body=$2; shift;;
      -m|--merge) method=merge;;
      -s|--squash|-r|--rebase) method=other;;
      -R|--repo) shift;;
    esac
    shift
  done
  [ ! -f "$M/pr-merged" ] || { echo "GraphQL: Pull Request is not mergeable (mergePullRequest)" >&2; exit 1; }
  cur=$(git --git-dir="$R" rev-parse "refs/heads/$B")
  # As GitHub: with --match-head-commit the merge happens only while the head is that commit.
  [ -z "$head" ] || [ "$head" = "$cur" ] || { echo "GraphQL: Head branch was modified. Review and try the merge again. (mergePullRequest)" >&2; exit 1; }
  [ "$method" = merge ] || { echo "this stand-in merges with a merge commit only" >&2; exit 1; }
  # GitHub's default message carries the pull request's body (the repository setting "title and description").
  [ -n "$subj" ] || subj="Merge pull request #1 from org/$B"
  [ -n "$body" ] || body=$(cat "$M/pr-body")
  w="$M/forge-work"; rm -rf "$w"
  git clone -q "$R" "$w" || exit 1
  git -C "$w" -c user.name=forge -c user.email=forge@example.invalid merge -q --no-ff -m "$subj" -m "$body" "origin/$B" || exit 1
  git -C "$w" push -q origin HEAD:main || exit 1
  git -C "$w" rev-parse HEAD > "$M/pr-merged"
  # Merged on the forge, and then the answer never came back (the network dropped).
  [ ! -f "$M/after-merge-fail" ] || { cat "$M/after-merge-fail" >&2; exit 1; }
  echo "Merged pull request #1"
  exit 0
fi
case "$1 $2" in
  "api repos/org/repo/pulls/1/reviews")
    # Review-Mode gh: approval_check reads the reviews (--template): judge approved the head.
    printf '%s\n' "$*" >> "$M/calls"
    [ ! -f "$M/gh-hang" ] || exec sleep 30
    printf 'judge|APPROVED|%s\n' "$(git --git-dir="$R" rev-parse "refs/heads/$B")"
    exit 0;;
  "api repos/org/repo/pulls/1")
    case " $* " in *" --template "*)
      # Review-Mode gh: approval_check reads the pull request (--template), merged once the stand-in merged it.
      printf '%s\n' "$*" >> "$M/calls"
      [ ! -f "$M/gh-hang" ] || exec sleep 30
      if [ -f "$M/pr-merged" ]; then st=closed; merged=true; mc=$(cat "$M/pr-merged"); else st=open; merged=false; mc=; fi
      printf '%s|agent-one|main|%s|org/repo|%s|%s|%s' "$(git --git-dir="$R" rev-parse "refs/heads/$B")" "$B" "$st" "$merged" "$mc"
      exit 0;;
    esac
    q=; prev=; for a in "$@"; do [ "$prev" != --jq ] || q=$a; prev=$a; done
    [ "$q" = "$(cat "$M/q-pr")" ] || { echo "the stand-in answers the pull request only when asked with GH_Q_PR" >&2; exit 1; }
    printf '%s\n' "$*" >> "$M/calls"
    [ ! -f "$M/pr-fail" ] || { cat "$M/pr-fail" >&2; exit 1; }
    [ ! -f "$M/pr-hang" ] || exec sleep 30
    [ ! -f "$M/pr-answer" ] || { cat "$M/pr-answer"; exit 0; }
    head=$(git --git-dir="$R" rev-parse "refs/heads/$B")
    if [ -f "$M/pr-merged" ]; then st=closed; merged=true; mg=null; ms=unknown; mc=$(cat "$M/pr-merged")
    elif [ -f "$M/pr-closed" ]; then st=closed; merged=false; mg=null; ms=unknown; mc=1111111111111111111111111111111111111111
    else st=open; merged=false; mg=$(cat "$M/pr-mergeable" 2>/dev/null || echo true); ms=$(cat "$M/pr-mstate" 2>/dev/null || echo clean)
         mc=2222222222222222222222222222222222222222; fi
    printf '%s|main|%s|%s|%s|%s|%s|%s|1|%s\n' "$head" "$B" "$st" "$merged" "$mg" "$ms" "$mc" "$(cat "$M/pr-title")"
    echo 'uak-end 1 -'
    exit 0;;
esac
exec bash "$(dirname "$0")/gh-train" "$@"
"""


def kit_pr_query(package):
    m = re.search(r"^GH_Q_PR='([^']*)'", (package / ".uak/bin/lib/github.sh").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "(the kit has no query GH_Q_PR)"


def runner(scratch):
    r = tmt.runner(scratch)
    stub, mock = scratch / "stub", scratch / "mock"
    (stub / "gh").rename(stub / "gh-train")
    (stub / "gh").write_text(LAND_STUB, encoding="utf-8", newline="\n")
    os.chmod(str(stub / "gh"), 0o755)
    with open(str(mock / "q-pr"), "w", encoding="utf-8", newline="") as fh:
        fh.write(kit_pr_query(PACKAGE))
    r.mock, r.stub = mock, stub
    return r


def scene(r, name, forge=True, project=LAND_PROJECT):
    """One task, HACK-001, handed in on a github.com pull request and approved at its tip by judge; its check is green."""
    f = tmt.board(r, name, 1, project=project, forge=forge)
    f.pr = tmt.GH_PR
    f.tip = tmt.ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    m = r.mock
    (m / "remote").write_text((r.scratch / name / "remote.git").as_posix(), encoding="utf-8")
    (m / "pr-branch").write_text(f.branches[0], encoding="utf-8")
    (m / "pr-title").write_text(TITLE, encoding="utf-8")
    (m / "pr-body").write_text("The work of HACK-001.\n\n" + AI_LINE + "\n", encoding="utf-8")
    (m / ("checks-" + f.tip)).write_text("build|completed|success\n", encoding="utf-8")
    for n in ("calls", "pr-merged"):
        if (m / n).exists():
            (m / n).unlink()
    return f


def land(r, f, now=1003000, human="boss", agent="", cwd=None, env=None, args=None):
    e = {"UAK_AGENT": agent, "UAK_HUMAN": human, "UAK_NOW": str(now), "UAK_REMOTE": "origin"}
    e.update(env or {})
    return r.run([r.bash, ".uak/bin/uak", "land", "HACK-001", *(args if args is not None else ["--reason", REASON])],
                 cwd=cwd or f.clones[0], env=e, allowed=None, timeout=400)


def calls(r):
    p = r.mock / "calls"
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


def merge_calls(r):
    return [c for c in calls(r) if c.startswith("pr merge")]


def claims_tip(r, f):
    return r.g(f.remote, "rev-parse", "claims").stdout.strip()


def nothing_changed(r, f, label, main_before=None, claims_before=None):
    expect(not merge_calls(r), "%s: no merge asked of the forge: %s" % (label, merge_calls(r)))
    expect(tmt.main_of(r, f) == (main_before or f.main_head), "%s: the base did not move" % label)
    expect(tmt.state(r, f, "HACK-001") == "REVIEW", "%s: still REVIEW" % label)
    if claims_before:
        expect(claims_tip(r, f) == claims_before, "%s: nothing written to claims" % label)


def step_lines(out):
    return [l for l in out.stdout.splitlines() if l.startswith("LAND HACK-001 | ")]


def reviewed_record(rec, f, merge, proof):
    """The whole record of work a reviewer approved at the head that landed: the reviewer is named, the merge commit is the
    forge's, and nothing in it says the work reached the base outside the gate, unreviewed, or as a human's approval."""
    want = {"State": "INTEGRATED", "Reviewer": "judge", "Merge-Commit": merge, "Integration-Proof": proof, "Task-Tip": f.tip,
            "Next": "Integrated in main: %s; claim next P0" % merge}
    got = {k: field(rec, k) for k in want}
    expect(got == want, "the record names the reviewer and the forge's merge: %s != %s\n%s" % (got, want, rec[-1200:]))
    for k in ("Integrated-Outside", "Approval", "Recorded-By", "Unreviewed", "Open-Dependencies"):
        expect(not re.search(r"^%s:" % k, rec, re.M), "no %s field for reviewed work: %s" % (k, rec[-1200:]))
    expect("human:" not in rec and "nreviewed" not in rec and "outside" not in rec,
           "nothing says human:, unreviewed or outside: %s" % rec[-1200:])


# ------------------------------------------------------------------------------------------------------------- tests
def land_merges_and_records_an_approved_green_pr(r):
    f = scene(r, "land-ok")
    for row in REAL_PR_ROWS:
        expect(ROW_SHAPE.match(row), "a real gh answer has the shape the stand-in prints: %s" % row)
    out = land(r, f)
    text = both(out)
    expect(out.returncode == 0, "land: rc %d %s" % (out.returncode, text[-3000:]))
    m = tmt.main_of(r, f)
    steps = [l.split(" | ", 1)[1].split(":", 1)[0] for l in step_lines(out)]
    expect(steps == ["checked", "merged", "fetched", "recorded"], "one line a step, in order: %s" % text)
    checked = step_lines(out)[0]
    expect(f.tip[:7] in checked and "judge" in checked and "build" in checked, "checked names the head, the approver, the checks: " + checked)
    expect(m[:7] in step_lines(out)[1] and f.tip[:7] in step_lines(out)[1], "merged names the merge commit and the head: " + text)
    parents = r.g(f.remote, "rev-list", "--parents", "-n", "1", m).stdout.split()[1:]
    expect(parents == [f.main_head, f.tip], "a merge commit of the base and the head: %s" % parents)
    msg = r.g(f.remote, "log", "-1", "--format=%B", m).stdout
    expect(msg.splitlines()[0] == "Merge pull request #1: " + TITLE, "its own subject: %r" % msg)
    expect("Landed HACK-001 by boss: " + REASON in msg, "its own body: %r" % msg)
    expect("Authored-By" not in msg and "The work of HACK-001" not in msg, "never the pull request's body: %r" % msg)
    mc = merge_calls(r)
    expect(len(mc) == 1 and " --merge" in mc[0] and ("--match-head-commit " + f.tip) in mc[0], "one merge, at the head: %s" % mc)
    rec = tmt.show(r, f, "tasks/HACK-001.md")
    expect(field(rec, "State") == "INTEGRATED" and field(rec, "Merge-Commit") == m and field(rec, "Reviewer") == "judge",
           "recorded by integrate: " + rec[-800:])
    reviewed_record(rec, f, m, "ancestry")
    expect(r.g(f.clones[0], "rev-parse", "HEAD").stdout.strip() == m, "the main checkout moved to the merge")
    expect(ROW_SHAPE.match(r.run([r.bash, (r.stub / "gh").as_posix(), "api", "repos/org/repo/pulls/1", "--jq",
                                  kit_pr_query(PACKAGE)]).stdout.splitlines()[0]), "the stand-in prints the real shape")
    return "checked, merged %s, fetched, recorded" % m[:7]


def land_is_refused_to_an_agent(r):
    f = scene(r, "land-agent")
    before = claims_tip(r, f)
    w = f.worktrees[0]
    # A task worktree, even one with no .uak-env: land runs from the main checkout.
    out = land(r, f, cwd=w)
    expect(out.returncode == 3 and "never a task worktree" in both(out), "a worktree with no .uak-env: rc %d %s" % (out.returncode, both(out)[-1500:]))
    nothing_changed(r, f, "a worktree with no .uak-env", claims_before=before)
    (w / ".uak-env").write_text("UAK_TASK=HACK-001\nUAK_AGENT=agent-1\n", encoding="utf-8")
    cases = [
        ("an agent", dict(human="", agent="agent-1"), None, ""),
        ("an agent naming itself the human", dict(human="agent-1", agent="agent-1"), None, "human"),
        ("an agent's human name with another agent", dict(human="boss", agent="agent-1"), None, "human"),
        ("a task worktree", dict(human="boss", agent=""), w, "never a task worktree"),
        ("a name that works on claims as an agent", dict(human="judge", agent=""), None, "human"),
    ]
    for label, who, cwd, said in cases:
        out = land(r, f, cwd=cwd, **who)
        expect(out.returncode != 0 and (not said or said in both(out)), "%s is refused%s: rc %d %s" % (
            label, " saying " + repr(said) if said else "", out.returncode, both(out)[-1500:]))
        nothing_changed(r, f, label, claims_before=before)
    # UAK_HUMAN from a file grants nothing: a .uak-env of the main checkout only names the agent's human.
    env_file = f.clones[0] / ".uak-env"
    env_file.write_text("UAK_HUMAN=boss\n", encoding="utf-8")
    out = land(r, f, human="", agent="")
    env_file.unlink()
    expect(out.returncode != 0, "UAK_HUMAN from a file is refused: " + both(out))
    nothing_changed(r, f, "UAK_HUMAN from a file", claims_before=before)
    # The guard asks the person before an agent's shell runs it, exactly as for integrate --reason.
    g = {}
    for cmd in ("land HACK-001 --reason ok", "integrate HACK-001 --reason ok"):
        o = r.run([r.bash, ".uak/bin/guard", "check", "UAK_HUMAN=boss UAK_AGENT= bash .uak/bin/uak " + cmd], cwd=f.clones[0], allowed=None)
        g[cmd.split()[0]] = (o.returncode, both(o).strip())
    expect(g["land"][0] == 3 and "ask" in g["land"][1] and g["land"] == g["integrate"], "the guard asks for both: %s" % g)
    # Through MCP (no guard there) it is refused: a human's command runs in the shell.
    loader = importlib.machinery.SourceFileLoader("uak_mcp_land", str(PACKAGE / ".uak/bin/uak-mcp"))
    spec = importlib.util.spec_from_loader("uak_mcp_land", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    try:
        mod.cli_args({"args": ["land", "HACK-001", "--reason", "x"]})
        refused = None
    except ValueError as exc:
        refused = str(exc)
    expect(refused and "shell" in refused, "uak_cli refuses land: %r" % refused)
    return "agents, worktree, file, agent name refused; guard asks; MCP refuses"


def land_is_refused_without_an_approval_of_the_head(r):
    f = scene(r, "land-stale")
    w = f.worktrees[0]
    (w / tmt.FILES["HACK-001"]).write_text("ready-HACK-001 and more\n", encoding="utf-8")
    r.g(w, "commit", "-q", "-am", "HACK-001: a commit after the approval")
    r.g(w, "push", "-q", "origin", f.branches[0])
    head = r.g(w, "rev-parse", "HEAD").stdout.strip()
    (r.mock / ("checks-" + head)).write_text("build|completed|success\n", encoding="utf-8")
    before = claims_tip(r, f)
    out = land(r, f)
    text = both(out)
    expect(out.returncode == 3 and head[:7] in text and "pprov" in text,
           "an approval of an older SHA is no approval of the head %s: rc %d %s" % (head[:7], out.returncode, text[-1500:]))
    nothing_changed(r, f, "stale approval", claims_before=before)
    return "approval of %s does not land %s" % (f.tip[:7], head[:7])


def land_is_refused_for_an_unmergeable_pr(r):
    f = scene(r, "land-unmergeable")
    before = claims_tip(r, f)
    m = r.mock
    for label, files, said in (("a conflict", {"pr-mergeable": "false", "pr-mstate": "dirty"}, "conflict"),
                               ("mergeability not computed", {"pr-mergeable": "null", "pr-mstate": "unknown"}, "not computed"),
                               ("a draft", {"pr-mstate": "draft"}, "draft"),
                               ("closed without a merge", {"pr-closed": ""}, "closed without a merge")):
        for k, v in files.items():
            (m / k).write_text(v, encoding="utf-8")
        out = land(r, f)
        for k in files:
            (m / k).unlink()
        expect(out.returncode == 3 and said in both(out), "%s is refused saying %r: rc %d %s" % (label, said, out.returncode, both(out)[-1500:]))
        nothing_changed(r, f, label, claims_before=before)
    return "conflict, not computed, draft, closed: refused"


def land_is_refused_when_a_required_check_is_not_green(r):
    f = scene(r, "land-red")
    before = claims_tip(r, f)
    for label, row, said in (("red", "build|completed|failure\n", "build (failure)"), ("running", "build|in_progress|\n", "waiting")):
        (r.mock / ("checks-" + f.tip)).write_text(row, encoding="utf-8")
        out = land(r, f)
        expect(out.returncode == 3 and said in both(out), "a %s check is refused saying %r: rc %d %s" % (label, said, out.returncode, both(out)[-1500:]))
        nothing_changed(r, f, label, claims_before=before)
    return "red and running checks refused"


def an_unread_forge_refuses_land(r):
    f = scene(r, "land-unread")
    before = claims_tip(r, f)
    m = r.mock
    good = "%s|main|%s|open|false|true|clean|%s|1|%s\n" % (f.tip, f.branches[0], "2" * 40, TITLE)
    for label, name, text, said, env in (
            ("a failed read", "pr-fail", "gh: Server Error (HTTP 502)\n", "HTTP 502", None),
            ("an answer cut short", "pr-answer", good, "cut short", None),
            ("no final newline", "pr-answer", good + "uak-end 1 -", "no final newline", None),
            ("an unknown word", "pr-answer", good.replace("|true|clean|", "|maybe|clean|") + "uak-end 1 -\n", "maybe", None),
            ("another pull request", "pr-answer", good.replace("|1|" + TITLE, "|2|" + TITLE) + "uak-end 1 -\n", "2", None),
            ("no answer in time", "pr-hang", "", "no answer in 1 s", {"UAK_FORGE_READ_SECONDS": "1"}),
            ("the checks unread", "checks-fail", "gh: Server Error (HTTP 503)\n", "HTTP 503", None)):
        (m / name).write_text(text, encoding="utf-8")
        t0 = time.monotonic()
        out = land(r, f, env=env)
        took = time.monotonic() - t0
        (m / name).unlink()
        expect(out.returncode == 3 and "could not be read" in both(out) and said in both(out),
               "%s is unread, saying %r: rc %d %s" % (label, said, out.returncode, both(out)[-1500:]))
        nothing_changed(r, f, label, claims_before=before)
        if env:
            expect(took < 120, "the bound holds: %.0fs" % took)
    return "failed, cut short, unknown word, another PR, timeout, checks: forge-unread"


def land_names_the_head_it_checked(r):
    f = scene(r, "land-moved")
    before = claims_tip(r, f)
    remote = (r.scratch / "land-moved" / "remote.git").as_posix()
    (r.mock / "before-merge").write_text(
        "export GIT_AUTHOR_NAME=x GIT_AUTHOR_EMAIL=x@example.invalid GIT_COMMITTER_NAME=x GIT_COMMITTER_EMAIL=x@example.invalid\n"
        "c=$(git --git-dir='%s' commit-tree '%s^{tree}' -p '%s' -m 'pushed between the check and the merge')\n"
        "git --git-dir='%s' update-ref refs/heads/%s \"$c\"\nrm -f \"$MOCK_DIR/before-merge\"\n"
        % (remote, f.tip, f.tip, remote, f.branches[0]), encoding="utf-8")
    out = land(r, f)
    text = both(out)
    mc = merge_calls(r)
    expect(len(mc) == 1 and ("--match-head-commit " + f.tip) in mc[0], "the merge names the head checked: %s" % mc)
    expect(out.returncode == 3 and "Head branch was modified" in text and f.tip[:7] in text,
           "the forge refused; land says so and names the head: rc %d %s" % (out.returncode, text[-1500:]))
    expect(tmt.main_of(r, f) == f.main_head and tmt.state(r, f, "HACK-001") == "REVIEW" and claims_tip(r, f) == before,
           "nothing landed")
    return "--match-head-commit %s; the push between was not merged" % f.tip[:7]


def a_second_land_finishes_after_the_forge_merged(r):
    f = scene(r, "land-again")
    before = claims_tip(r, f)
    (r.mock / "after-merge-fail").write_text("error connecting to api.github.com: connection reset by peer\n", encoding="utf-8")
    out = land(r, f)
    (r.mock / "after-merge-fail").unlink()
    expect((r.mock / "pr-merged").exists(), "the forge merged it: rc %d %s" % (out.returncode, both(out)[-1500:]))
    merged = (r.mock / "pr-merged").read_text(encoding="utf-8").strip()
    expect(out.returncode != 0 and "land HACK-001" in both(out) and "again" in both(out),
           "the first land stops and says to run it again: rc %d %s" % (out.returncode, both(out)[-1500:]))
    expect(tmt.main_of(r, f) == merged and tmt.state(r, f, "HACK-001") == "REVIEW" and claims_tip(r, f) == before,
           "merged on the forge, not recorded")
    # The checks went red since: a landing that only records reads none of them.
    (r.mock / ("checks-" + f.tip)).write_text("build|completed|failure\n", encoding="utf-8")
    out = land(r, f, now=1003100)
    text = both(out)
    steps = [l.split(" | ", 1)[1].split(":", 1)[0] for l in step_lines(out)]
    expect(out.returncode == 0 and steps == ["merged already", "fetched", "recorded"] and merged[:7] in text,
           "the second land only records: rc %d %s" % (out.returncode, text[-2000:]))
    expect(len(merge_calls(r)) == 1, "no second merge: %s" % merge_calls(r))
    rec = tmt.show(r, f, "tasks/HACK-001.md")
    expect(field(rec, "State") == "INTEGRATED" and field(rec, "Merge-Commit") == merged, "recorded with that merge: " + rec[-600:])
    reviewed_record(rec, f, merged, "ancestry")
    after = claims_tip(r, f)
    out = land(r, f, now=1003200)
    expect(out.returncode == 0 and "already INTEGRATED" in both(out) and claims_tip(r, f) == after and len(merge_calls(r)) == 1,
           "a third land changes nothing: rc %d %s" % (out.returncode, both(out)[-800:]))
    return "stopped after the merge; the second land recorded %s; the third did nothing" % merged[:7]


def a_squash_on_the_forge_is_recorded_as_the_reviewers(r):
    """Someone squashed the approved head on the forge and main moved on before land ran: land records it with the forge's
    merge commit (integrate --integrated), so the record names the reviewer. Without that commit integrate reads the base's
    tip, proves nothing by ancestry or by rebuilding it, and records the work as outside the gate (Integrated-Outside,
    Approval judge@..., no Reviewer) although judge approved exactly what landed."""
    f = scene(r, "land-squash")
    remote = r.scratch / "land-squash" / "remote.git"
    who = ["-c", "user.name=forge", "-c", "user.email=forge@example.invalid"]
    sq = r.g(remote, *who, "commit-tree", f.tip + "^{tree}", "-p", f.main_head, "-m", TITLE + " (#1)").stdout.strip()
    later = r.g(remote, *who, "commit-tree", sq + "^{tree}", "-p", sq, "-m", "another task merged after it").stdout.strip()
    r.g(remote, "update-ref", "refs/heads/main", later)
    (r.mock / "pr-merged").write_text(sq + "\n", encoding="utf-8")
    out = land(r, f)
    text = both(out)
    steps = [l.split(" | ", 1)[1].split(":", 1)[0] for l in step_lines(out)]
    expect(out.returncode == 0 and steps == ["merged already", "fetched", "recorded"] and sq[:7] in text,
           "land records the squash the forge names: rc %d %s" % (out.returncode, text[-2000:]))
    expect(not merge_calls(r), "no merge asked: %s" % merge_calls(r))
    rec = tmt.show(r, f, "tasks/HACK-001.md")
    reviewed_record(rec, f, sq, "tree:" + r.g(remote, "rev-parse", f.tip + "^{tree}").stdout.strip())
    return "squash %s under %s: Reviewer judge, Merge-Commit %s" % (sq[:7], later[:7], sq[:7])


def land_refuses_a_secret_and_cleans_control_characters(r):
    """The reason and the title go into the merge commit on the base, which is pushed and public. A key-shaped reason, a
    key-shaped title or a reason over 300 characters merges nothing and records nothing, and the refusal names the kind
    of secret, never its value; tab, CR and LF become a space and any other control character `?`, in the commit and
    in what land prints."""
    f = scene(r, "land-secret")
    before = claims_tip(r, f)
    aws = "AK" + "IA" + "Z7Q2X9K4M1P8R3T6"
    api = "sk-" + "ant-" + "api03-" + "a1B2" * 6
    for label, reason, kind in (("an AWS-style key", "the key is " + aws + " ok", "an AWS key"),
                                ("an API key", "used " + api, "an API key")):
        out = land(r, f, args=["--reason", reason])
        text = both(out)
        expect(out.returncode == 3 and kind in text and "secret" in text, "%s in the reason is refused, naming %r: rc %d %s"
               % (label, kind, out.returncode, text[-1500:]))
        expect(aws not in text and api not in text, "the refusal never prints the value: " + text[-1500:])
        expect(not calls(r), "nothing asked of the forge, no merge call: %s" % calls(r))
        nothing_changed(r, f, label, claims_before=before)
    out = land(r, f, args=["--reason", "x" * 301])
    expect(out.returncode == 2 and "300" in both(out) and not calls(r), "a reason over 300 characters: rc %d %s" % (out.returncode, both(out)[-800:]))
    nothing_changed(r, f, "a long reason", claims_before=before)
    (r.mock / "pr-title").write_text("HACK-001: token " + aws, encoding="utf-8")
    out = land(r, f)
    text = both(out)
    expect(out.returncode == 3 and "an AWS key" in text and "title" in text and aws not in text,
           "a key-shaped title is refused before the merge: rc %d %s" % (out.returncode, text[-1500:]))
    nothing_changed(r, f, "a secret title", claims_before=before)
    (r.mock / "pr-title").write_text("HACK-001:\tFixture \x1b[31mred\x07", encoding="utf-8")
    out = land(r, f, args=["--reason", "read\tit\x1b[2Jall"])
    text = both(out)
    expect(out.returncode == 0 and "\x1b" not in text and "\x07" not in text, "landed, with no control character printed: rc %d %r"
           % (out.returncode, text[-1500:]))
    msg = r.g(f.remote, "log", "-1", "--format=%B", tmt.main_of(r, f)).stdout
    expect(msg.splitlines()[0] == "Merge pull request #1: HACK-001: Fixture ?[31mred?" and
           "Landed HACK-001 by boss: read it?[2Jall" in msg and "\x1b" not in msg and "\t" not in msg,
           "the subject and body are cleaned: %r" % msg)
    return "AWS and API keys refused unnamed, long reason refused, secret title refused; ESC and tab cleaned"


# land_clean, the cleaner inside land_run, driven alone: the engine's libraries sourced, land_run --args run once to define
# it. Each input line is the octal escapes of one row's bytes (a file, never argv: Windows passes argv as UTF-16, so bytes
# that are not UTF-8 could not reach bash). "clean MAX": LAND_NCH TAB LAND_CLEAN per row; "reason": land_run --args with
# that reason: its exit code TAB what it printed or LAND_REASON. ("clean" rows: LAND_NCH TAB LAND_CLEAN TAB LAND_STRIP.)
CLEAN_HARNESS = r"""UAK_BIN=$1; LC_ALL=C; export LC_ALL UAK_BIN
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/review-merge.sh" || exit 9
land_run --args HACK-001 --reason define || exit 8
while IFS= read -r line; do
  x=$(printf "${line}x"); x=${x%x}
  if [ "$2" = reason ]; then
    out=$( (land_run --args HACK-001 --reason "$x" && printf 'REASON %s' "$LAND_REASON") 2>&1 ); rc=$?
    printf '%s\t%s\n' "$rc" "$(one_line "$out")"
  else land_clean "$3" "$x"; printf '%s\t%s\t%s\n' "$LAND_NCH" "$LAND_CLEAN" "$LAND_STRIP"; fi
done < "$4" > "$5"
"""


def clean_rows(r, mode, rows, cut=0):
    """Each row (bytes) through land_clean (mode clean, cut at CUT characters) or land_run --args (mode reason): the
    output rows, as bytes."""
    inp, outp = r.scratch / ("clean-%s.in" % mode), r.scratch / ("clean-%s.out" % mode)
    inp.write_bytes(b"".join(b"".join(b"\\%03o" % c for c in row) + b"\n" for row in rows))
    out = r.run([r.bash, "-c", CLEAN_HARNESS, "_", (PACKAGE / ".uak/bin").as_posix(), mode, str(cut), inp.as_posix(),
                 outp.as_posix()], cwd=r.scratch, env={"UAK_BLACKBOX": "off"}, allowed=None, timeout=120)
    got = outp.read_bytes().split(b"\n")[:-1] if outp.exists() else []
    expect(out.returncode == 0 and len(got) == len(rows), "the cleaner ran on %d rows: rc %d, %d rows %s"
           % (len(rows), out.returncode, len(got), both(out)[-1500:]))
    return [g.split(b"\t", 2 if mode == "clean" else 1) for g in got]


def control_bytes(label, data):
    """Fails unless DATA is strict UTF-8 holding no C0 control but newline, no DEL and no C1 control."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Failure("%s: not valid UTF-8 (%s): %r" % (label, e, data[-600:]))
    bad = sorted({"U+%04X" % ord(c) for c in text if (ord(c) < 0x20 and c != "\n") or 0x7F <= ord(c) <= 0x9F})
    expect(not bad, "%s: control characters %s in %r" % (label, bad, data[-600:]))
    return text


def the_cleaner_is_byte_exact_and_counts_characters(r):
    """land_clean, byte for byte: tab, CR and LF a space; every other C0, DEL, each C1 (C2 80 to C2 9F), a lone
    continuation, a lead cut short or at the end, an overlong lead (C0 80, E0 80 80), a surrogate (ED A0 80), F4 90 and
    F5 to FF: `?` per character or bad byte, never deleted (so the `<` and `>` around it stay apart by one); zero-width
    and bidi characters `?` too; printable ASCII and 2-, 3- and 4-byte letters kept. The count is of characters and a cut
    falls between two. Through land_run --args (the shell and tools of this platform): 200 and 300 x "é" accepted,
    301 refused saying 301; a key glued after a word (the old secret_like let both through) refused, value unprinted.
    A key split by a character that becomes `?` or a space, or by a variation selector, refused (the scan reads the raw,
    the cleaned and the stripped text); one split by a plain space is the person's own text and passes. Through uak land:
    a key-shaped reason, and one split by a zero-width space, refused before the forge is asked anything."""
    table = []
    for b in range(1, 32):
        table.append((bytes([b]), b" " if b in (9, 10, 13) else b"?"))
    table.append((b"\x7f", b"?"))
    for cp in range(0x80, 0xA0):
        table.append((chr(cp).encode("utf-8"), b"?"))
    for bad, want in ((b"\x9b", b"?"), (b"\xc0\x80", b"??"), (b"\xc1\xbf", b"??"), (b"\xe0\x80\x80", b"???"),
                      (b"\xed\xa0\x80", b"???"), (b"\xf4\x90\x80\x80", b"????"), (b"\xf5", b"?"), (b"\xfe", b"?"),
                      (b"\xff", b"?"), (b"\xe2\x82", b"??"), (b"\xc3", b"?"), (b"\xf0\x9f\x98", b"???")):
        table.append((bad, want))
    for cp in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2028, 0x2029, 0x202A, 0x202E, 0x2060, 0x2066, 0x2069, 0xFEFF,
               0x00AD, 0x034F, 0x061C, 0x115F, 0x180E, 0x206F, 0x3164, 0xFFA0, 0xFFF9, 0x1D173, 0xE0001, 0xE0041):
        table.append((chr(cp).encode("utf-8"), b"?"))
    for ok in ("é", "€", "中", "😀", "ñandú", bytes(range(0x20, 0x7F)).decode("ascii")):
        table.append((ok.encode("utf-8"), ok.encode("utf-8")))
    # LAND_STRIP: what became `?` or a space is deleted; a variation selector is kept in LAND_CLEAN and deleted there.
    rows = [b"<" + i + b">" for i, _ in table] + [b"a\xc3", b"a\xc3\xa9", b"", "\u2764\ufe0f".encode("utf-8"), b"a\n"]
    want = [(b"%d" % (len(w.decode("utf-8")) + 2), b"<" + w + b">", b"<>" if w.strip(b"? ") == b"" else b"<" + w + b">") for _, w in table]
    want += [(b"2", b"a?", b"a"), (b"2", b"a\xc3\xa9", b"a\xc3\xa9"), (b"0", b"", b""),
             (b"2", "\u2764\ufe0f".encode("utf-8"), "\u2764".encode("utf-8")), (b"2", b"a ", b"a")]
    got = clean_rows(r, "clean", rows)
    wrong = [(rows[i], tuple(got[i]), want[i]) for i in range(len(rows)) if tuple(got[i]) != want[i]]
    expect(not wrong, "byte for byte (input, got, want): %r" % wrong[:8])
    long_title = ("a" + "é" * 300).encode("utf-8")
    got = clean_rows(r, "clean", [long_title, "aé€😀".encode("utf-8")], cut=256) + clean_rows(r, "clean", ["aé€😀".encode("utf-8")], cut=3)
    expect(tuple(got[0][:2]) == (b"301", ("a" + "é" * 255).encode("utf-8")), "a + 300 x é cut at 256 characters: %r" % got[0][:1])
    control_bytes("the cut title", got[0][1])
    expect(tuple(got[1][:2]) == (b"4", "aé€😀".encode("utf-8")) and tuple(got[2][:2]) == (b"4", "aé€".encode("utf-8")),
           "counted and cut by characters: %r" % got[1:])
    aws = "AK" + "IA" + "Z7Q2X9K4M1P8R3T6"
    api = "sk-" + "ant-" + "api03-" + "a1B2" * 6
    reasons = ["é" * 200, "é" * 300, "é" * 301, "token" + aws, "used" + api, "read\tit \u009b[2J" + "ü" * 3]
    got = clean_rows(r, "reason", [x.encode("utf-8") for x in reasons])
    expect(tuple(got[0]) == (b"0", ("REASON " + "é" * 200).encode("utf-8")) and tuple(got[1]) == (b"0", ("REASON " + "é" * 300).encode("utf-8")),
           "200 and 300 x é are reasons of 200 and 300 characters: %r" % [g[0] + g[1][:40] for g in got[:2]])
    expect(got[2][0] == b"2" and b"the reason has 301 characters; say it in 300 at most" in got[2][1],
           "301 x é is refused saying 301: %r" % got[2])
    for i, kind in ((3, b"an AWS key"), (4, b"an API key")):
        expect(got[i][0] == b"3" and kind in got[i][1] and b"secret" in got[i][1] and aws.encode() not in got[i][1]
               and api.encode() not in got[i][1], "a key glued after a word is refused, unnamed: %r" % got[i])
    expect(tuple(got[5]) == (b"0", ("REASON read it ?[2J" + "ü" * 3).encode("utf-8")), "the reason is cleaned: %r" % got[5])
    # A key split by a character the cleaner turns into `?` or a space, or by a variation selector, is still a key: the
    # scan also reads the raw text and the text with those characters deleted (round 3: AKIAZ7 U+200B Q2X9... landed).
    # A key split by a plain space is the person's own text: it is not joined, and lands.
    splits = ["\u200b", "\u200d", "\ufeff", "\u00ad", "\u2066", "\ufe0f", "\u009b", "\u0085", "\x01", "\x7f", "\t", "\r", "\n"]
    rows = [("key " + aws[:6] + c + aws[6:] + " ok").encode("utf-8") for c in splits]
    rows += [b"key " + aws[:6].encode() + b"\xff" + aws[6:].encode() + b" ok", ("used " + api[:12] + "\u200b" + api[12:]).encode("utf-8"),
             ("key " + aws[:6] + " " + aws[6:] + " ok").encode("utf-8")]
    got = clean_rows(r, "reason", rows)
    for i, g in enumerate(got[:-1]):
        expect(g[0] == b"3" and (b"an AWS key" in g[1] or b"an API key" in g[1]) and aws[6:].encode() not in g[1]
               and api[12:].encode() not in g[1], "a key split by %r is refused, unnamed: %r" % (rows[i], g))
    expect(got[-1][0] == b"0", "a key split by a plain space is the person's text, not joined: %r" % got[-1])
    repo = r.scratch / "repo"
    repo.mkdir()
    r.g(repo, "init", "-q")
    out = r.run([r.bash, (PACKAGE / ".uak/bin/uak").as_posix(), "land", "HACK-001", "--reason", "the key is " + aws], cwd=repo,
                env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_BLACKBOX": "off"}, allowed=None, timeout=120)
    expect(out.returncode == 3 and "an AWS key" in both(out) and aws not in both(out) and not calls(r),
           "uak land refuses a key-shaped reason before any forge call: rc %d %s %s" % (out.returncode, both(out)[-800:], calls(r)))
    out = r.run([r.bash, (PACKAGE / ".uak/bin/uak").as_posix(), "land", "HACK-001", "--reason", "key " + aws[:6] + "\u200b" + aws[6:]],
                cwd=repo, env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_BLACKBOX": "off"}, allowed=None, timeout=120)
    expect(out.returncode == 3 and "an AWS key" in both(out) and aws[6:] not in both(out) and not calls(r),
           "uak land refuses a key split by a zero-width space before any forge call: rc %d %s" % (out.returncode, both(out)[-800:]))
    return "%d rows byte for byte; cut and counted by characters; 301 x é refused saying 301; glued and split keys refused" % len(table)


def a_landing_carries_no_control_character(r):
    """The round-2 reproductions in one landing: a title with U+009B (CSI) and 300 x "é", a reason of 200 x "é" with
    U+0085 and U+009B. It lands; the title is cut at 256 characters; what land prints (stdout and stderr, as bytes), the
    merge commit and the merge call the forge received are valid UTF-8 with no C0 control but newline, no DEL, no C1."""
    f = scene(r, "land-c1")
    (r.mock / "pr-title").write_text("a\u009b[2J" + "é" * 300, encoding="utf-8")
    o, e = r.scratch / "land.out", r.scratch / "land.err"
    env = {"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1003000", "UAK_REMOTE": "origin"}
    out = r.run([r.bash, "-c", '"$1" .uak/bin/uak land HACK-001 --reason "$2" > "$3" 2> "$4"', "_", r.bash,
                 "é" * 200 + "\u0085\u009b", o.as_posix(), e.as_posix()], cwd=f.clones[0], env=env, allowed=None, timeout=400)
    stdout, stderr = control_bytes("land's stdout", o.read_bytes()), control_bytes("land's stderr", e.read_bytes())
    expect(out.returncode == 0, "landed: rc %d %s" % (out.returncode, (stdout + stderr)[-2000:]))
    title = "a?[2J" + "é" * 251
    expect("merged: #1 at head %s, merge commit %s (Merge pull request #1: %s)" % (f.tip[:7], tmt.main_of(r, f)[:7], title) in stdout,
           "the merged line holds the cleaned title, cut at 256 characters: %s" % stdout[-1500:])
    m = r.scratch / "msg"
    r.run([r.bash, "-c", 'git --git-dir="$1" log -1 --format=%B "$2" > "$3"', "_", (r.scratch / "land-c1" / "remote.git").as_posix(),
           tmt.main_of(r, f), m.as_posix()])
    msg = control_bytes("the merge commit", m.read_bytes())
    expect(msg.splitlines()[0] == "Merge pull request #1: " + title and "Landed HACK-001 by boss: " + "é" * 200 + "??" in msg,
           "the commit's subject and body: %r" % msg[:600])
    call = control_bytes("the merge call", b"".join(l for l in (r.mock / "calls").read_bytes().splitlines(True) if l.startswith(b"pr merge")))
    expect("Merge pull request #1: " + title in call, "the forge was asked for that subject: %r" % call[:400])
    return "landed; title cut at 256 characters; stdout, stderr, commit and merge call clean UTF-8"


def a_split_key_is_refused_in_the_title_and_the_reason(r):
    """Round 3: a key split by a zero-width space was clean, became `AKIAZ7?Q2X9...` in the merge commit and landed. Split
    by U+200B, U+0085 or a tab, in the reason or in the title: refused, nothing asked of the forge's merge, the base and
    claims unchanged."""
    f = scene(r, "land-split")
    before = claims_tip(r, f)
    aws = "AK" + "IA" + "Z7Q2X9K4M1P8R3T6"
    for c in ("\u200b", "\u0085", "\t"):
        out = land(r, f, args=["--reason", "key " + aws[:6] + c + aws[6:] + " ok"])
        expect(out.returncode == 3 and "an AWS key" in both(out) and "reason" in both(out) and aws[6:] not in both(out),
               "a key split by %r in the reason is refused: rc %d %s" % (c, out.returncode, both(out)[-1200:]))
        nothing_changed(r, f, "a split key in the reason", claims_before=before)
        (r.mock / "pr-title").write_text("HACK-001: " + aws[:6] + c + aws[6:], encoding="utf-8")
        out = land(r, f)
        expect(out.returncode == 3 and "an AWS key" in both(out) and "title" in both(out) and aws[6:] not in both(out),
               "a key split by %r in the title is refused: rc %d %s" % (c, out.returncode, both(out)[-1200:]))
        nothing_changed(r, f, "a split key in the title", claims_before=before)
    return "split by U+200B, U+0085 and a tab: refused in the reason and in the title, no merge asked"


# An awk that fails, for land_clean's program only (its first line names it); every other awk call is the real one.
FAILING_AWK = r"""#!/usr/bin/env bash
case "$*" in *"# land_clean (review-merge.sh)"*) echo "awk: stand-in failure" >&2; exit 2;; esac
exec "$REAL_AWK" "$@"
"""


def a_failing_cleaner_stops_land_in_a_sentence(r):
    """Round 3: with an awk that failed, land said "land ID: . Nothing changed." and "integer expression expected". Now it
    says that its cleaner failed (with awk's words) and that nothing was merged or recorded, before any forge call."""
    bin_dir = r.scratch / "failing-awk"
    bin_dir.mkdir()
    (bin_dir / "awk").write_text(FAILING_AWK, encoding="utf-8", newline="\n")
    os.chmod(str(bin_dir / "awk"), 0o755)
    repo = r.scratch / "repo"
    repo.mkdir()
    r.g(repo, "init", "-q")
    env = {"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_BLACKBOX": "off", "REAL_AWK": shutil.which("awk", path=r.env["PATH"]),
           "PATH": bin_dir.as_posix() + os.pathsep + r.env["PATH"]}
    out = r.run([r.bash, (PACKAGE / ".uak/bin/uak").as_posix(), "land", "HACK-001", "--reason", REASON], cwd=repo, env=env,
                allowed=None, timeout=120)
    text = both(out)
    expect(out.returncode == 3 and "land HACK-001: its text cleaner (awk) failed (awk: stand-in failure)" in text and
           "Nothing was merged or recorded." in text and "integer expression" not in text and ": . " not in text and not calls(r),
           "a failing cleaner stops land in a sentence: rc %d %s" % (out.returncode, text[-1500:]))
    return "refused in a sentence naming awk's failure"


def land_bounds_every_forge_read_in_gh_review_mode(r):
    """Review-Mode gh (the marathon template): approval_check reads the pull request and its reviews from the forge.
    Each of those reads is bounded by UAK_FORGE_READ_SECONDS as land's own; a forge that hangs is forge-unread in about
    the bound, never 30 s a call. The same stand-in answering, land merges and records in gh mode."""
    f = scene(r, "land-gh", project=LAND_PROJECT.replace("Review-Mode: claims", "Review-Mode: gh"))
    before = claims_tip(r, f)
    (r.mock / "gh-hang").write_text("", encoding="utf-8")
    t0 = time.monotonic()
    out = land(r, f, env={"UAK_FORGE_READ_SECONDS": "1"})
    took = time.monotonic() - t0
    (r.mock / "gh-hang").unlink()
    text = both(out)
    expect(out.returncode == 3 and "could not be read" in text and "no answer in 1 s" in text,
           "a hanging approval read is forge-unread: rc %d %s" % (out.returncode, text[-1500:]))
    expect(any("--template" in c for c in calls(r)), "the gh-mode read was asked: %s" % calls(r))
    expect(took < 20, "bounded: %.0f s with a forge that hangs 30 s a call" % took)
    nothing_changed(r, f, "a hanging gh-mode read", claims_before=before)
    out = land(r, f)
    text = both(out)
    expect(out.returncode == 0 and [l.split(" | ", 1)[1].split(":", 1)[0] for l in step_lines(out)] == ["checked", "merged", "fetched", "recorded"],
           "gh mode lands through the bounded reads: rc %d %s" % (out.returncode, text[-2000:]))
    rec = tmt.show(r, f, "tasks/HACK-001.md")
    expect(field(rec, "Reviewer") == "judge" and field(rec, "Merge-Commit") == tmt.main_of(r, f), "recorded: " + rec[-800:])
    return "a hang refused in %.0f s; then landed in gh mode" % took


def path_without_gh(r):
    """PATH with no gh: a folder that holds one is replaced by a folder of links to everything else in it."""
    out = []
    for i, d in enumerate(r.env["PATH"].split(os.pathsep)):
        p = Path(d) if d else None
        if not p or not any((p / n).exists() for n in ("gh", "gh.exe")):
            if d:
                out.append(d)
            continue
        if p.resolve() == r.stub.resolve():
            continue
        shadow = r.scratch / "no-gh" / str(i)
        shadow.mkdir(parents=True)
        try:
            for e in p.iterdir():
                if e.name not in ("gh", "gh.exe"):
                    os.symlink(str(e), str(shadow / e.name))
        except OSError:
            shutil.rmtree(str(shadow), ignore_errors=True)
            continue
        out.append(str(shadow))
    path = os.pathsep.join(out)
    expect(shutil.which("gh", path=path) is None and shutil.which("git", path=path), "a PATH with git and no gh: %s" % path)
    return path


def land_without_gh_prints_the_manual_steps(r):
    f = scene(r, "land-no-gh")
    before = claims_tip(r, f)
    out = land(r, f, env={"PATH": path_without_gh(r)})
    text = both(out)
    integrate = 'UAK_HUMAN=boss UAK_AGENT= bash .uak/bin/uak integrate HACK-001 --integrated '
    expect(out.returncode == 3 and tmt.GH_PR in text and "merge commit" in text and integrate in text and REASON in text,
           "no gh: the two steps by hand, filled in: rc %d %s" % (out.returncode, text[-1500:]))
    nothing_changed(r, f, "no gh", claims_before=before)
    expect(not calls(r), "the forge was not asked anything: %s" % calls(r))
    g = scene(r, "land-not-github", forge=False)
    before = claims_tip(r, g)
    out = land(r, g)
    text = both(out)
    expect(out.returncode == 3 and "GitHub" in text and integrate in text and "merge commit" in text,
           "a remote not on GitHub: the two steps by hand: rc %d %s" % (out.returncode, text[-1500:]))
    nothing_changed(r, g, "not GitHub", claims_before=before)
    expect(not [c for c in calls(r) if "pulls" in c or c.startswith("pr ")], "the forge was not asked: %s" % calls(r))
    return "no gh and a remote off GitHub: the manual steps, nothing changed"


def land_refuses_a_dirty_main_checkout(r):
    """It fast-forwards the main checkout after the merge, so a tracked change there is a refusal before anything."""
    f = scene(r, "land-dirty")
    before = claims_tip(r, f)
    (f.clones[0] / ".uak/PROJECT.md").write_text("an edit nobody committed\n", encoding="utf-8")
    out = land(r, f)
    expect(out.returncode == 3 and "changes to tracked files (.uak/PROJECT.md)" in both(out) and "Nothing changed" in both(out),
           "a dirty main checkout is refused, saying why: rc %d %s" % (out.returncode, both(out)[-1500:]))
    nothing_changed(r, f, "dirty", claims_before=before)
    expect(not calls(r), "the forge was not asked: %s" % calls(r))
    return "refused before the forge"


CASES = [land_merges_and_records_an_approved_green_pr, land_is_refused_to_an_agent,
         land_is_refused_without_an_approval_of_the_head, land_is_refused_for_an_unmergeable_pr,
         land_is_refused_when_a_required_check_is_not_green, an_unread_forge_refuses_land, land_names_the_head_it_checked,
         a_second_land_finishes_after_the_forge_merged, a_squash_on_the_forge_is_recorded_as_the_reviewers,
         land_refuses_a_secret_and_cleans_control_characters, the_cleaner_is_byte_exact_and_counts_characters,
         a_landing_carries_no_control_character, a_split_key_is_refused_in_the_title_and_the_reason,
         a_failing_cleaner_stops_land_in_a_sentence, land_bounds_every_forge_read_in_gh_review_mode,
         land_without_gh_prints_the_manual_steps, land_refuses_a_dirty_main_checkout]
# Windows spawns git and bash about six times slower than Linux (about 37 s a case on run 47258574028): the landing, the
# refusal of an agent, the refusals of an unapproved head and of a red check (land never merges unapproved or red work
# there either), the second landing (183 s for those five on run 47271310648) and the cleaner's byte table with the secret
# refusal before the forge (no board: one bash and one uak; the cleaning and the scan are shell and tool code that can
# differ there) keep the file under 300 s there; every case runs on Linux and macOS.
WINDOWS = os.name == "nt"
WINDOWS_SET = ("land_merges_and_records_an_approved_green_pr", "land_is_refused_to_an_agent",
               "land_is_refused_without_an_approval_of_the_head", "land_is_refused_when_a_required_check_is_not_green",
               "a_second_land_finishes_after_the_forge_merged", "the_cleaner_is_byte_exact_and_counts_characters")


def main():
    global PACKAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", action="append")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    PACKAGE = tmt.PACKAGE = args.package.resolve()
    failed = skipped = 0
    for case in CASES:
        if args.case and case.__name__ not in args.case:
            continue
        if WINDOWS and not args.case and case.__name__ not in WINDOWS_SET:
            skipped += 1
            continue
        scratch = Path(tempfile.mkdtemp(prefix="uak-land-"))
        t0 = time.monotonic()
        try:
            said = case(runner(scratch))
            print("PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said), flush=True)
        except Failure as e:
            failed += 1
            print("FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000]), flush=True)
        finally:
            rmtree(scratch)
    print("LAND_RESULT %s failed=%d skipped=%d%s" % ("PASS" if failed == 0 else "FAIL", failed, skipped,
                                                    " (on Windows only %s run: the others run on Linux and macOS)"
                                                    % ", ".join(WINDOWS_SET) if skipped else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
