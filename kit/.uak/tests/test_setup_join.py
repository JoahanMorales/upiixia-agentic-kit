#!/usr/bin/env python3
"""The join path (UAK-163): a person who clones a project whose base branch already has the kit gets three screens (The
team, Your machine, Start), in the browser and in the terminal, not the ten setup screens. Real Git (a bare origin and
real clones), the real setup server, the real `uak start`; the dashboard's per-person list runs the page's own script
under node. The page never grants anything: the server reads the repository and the Git identity.
Why (2026-11-23): the wizard was designed for the one person who sets a project up; most people arrive after that."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import resolve_binary
import test_dashboard_truth as td
import test_setup_planning as tp
import test_setup_team as team
import test_setup_wizard as wizard

MODULE = wizard.MODULE
NAMES = ("The team", "Your machine", "Start")


def clone(origin, tmp, name, who="Bea Joiner", hooks=False):
    """A person's own clone: the kit is tracked on main, their hooks are not set, their Git name is theirs."""
    dest = tmp / name
    tp.git(tmp, "clone", "-q", str(origin), str(dest))
    tp.git(dest, "config", "user.name", who)
    tp.git(dest, "config", "user.email", who.split()[0].lower() + "@example.invalid")
    if hooks:
        tp.git(dest, "config", "core.hooksPath", ".uak/githooks")
    return dest


def project_and_origin(root, tmp):
    target, remote = team.ready_project(root, tmp)
    tp.git(target, "config", "--unset", "core.hooksPath")
    shutil.copytree(str(root / ".githooks"), str(target / ".uak/githooks"))  # what the installer puts in a project
    tp.git(target, "add", "-A")
    tp.git(target, "commit", "-q", "-m", "chore: kit hooks")
    tp.git(target, "push", "-q", "origin", "main")
    return target, remote


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tracked_state(repo):
    """Everything a person could call 'the project': tracked files' bytes, status, the remote's refs."""
    files = tp.git(repo, "ls-files").split()
    return {f: digest(Path(repo) / f) for f in files}, tp.git(repo, "status", "--porcelain")


def uak_start(repo, *args, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("UAK_") and k not in ("GIT_DIR", "GIT_WORK_TREE")}
    env.update(extra)
    # The Git Bash the other tests use: a bare `bash` is WSL's on a Windows runner.
    return subprocess.run([resolve_binary("bash"), ".uak/bin/uak", "start", *args], cwd=str(repo), env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


def joiner_gets_three_screens(root, tmp):
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    with tp.live(mine, team.Team()) as srv:
        status, state = tp.post(srv, "/api/inspect", {"target": str(mine)})
        assert status == 200 and state["path"] == "join", "the clone is a join: %r" % state.get("path")
        status, view = tp.get(srv, "/api/join")
        assert status == 200, view
        assert view["team"]["rules"]["Mode"] == "sprint" and view["team"]["plan"]["approved"] is True and view["team"]["plan"]["tasks"] == 2, view["team"]
        assert view["human"] == "bea" and view["start"]["agent"] == "bea-1", "a free name for their agent: %r" % view["start"]
        assert [t["id"] for t in view["start"]["claimable"]][0] == "APP-001" and len(view["start"]["claimable"]) <= 3, "the tasks it can claim now: %r" % view["start"]["claimable"]
        assert view["machine"]["hooks"]["state"] == "missing" and view["machine"]["problems"][0]["code"] == "hooks"
        page = wizard.request(srv, "GET", "/")[1].decode("utf-8")
        at = [page.index('id="join-%s"' % n) for n in ("team", "machine", "start")]
        assert at == sorted(at) and 'id="screen-join"' in page, "the page has the three panels in order"
        for name in NAMES:
            assert name in page, name
        before = tracked_state(mine)
        status, view = tp.post(srv, "/api/join/hooks", {})
        assert status == 200 and view["machine"]["hooks"]["state"] == "set", view["machine"]["hooks"]
        assert tracked_state(mine) == before, "nothing is committed and no tracked file changes"
        assert tp.post(srv, "/api/join/hooks", {"x": 1})[0] == 400, "the page sends nothing the server would obey"
        assert tp.post(srv, "/api/inspect", {"target": str(mine)})[1]["path"] == "dashboard", "prepared: the dashboard"


def path_is_decided_from_the_repository(root, tmp):
    target, remote = project_and_origin(root, tmp)
    assert MODULE.start_path(clone(remote, tmp, "a")) == "join"
    assert MODULE.start_path(clone(remote, tmp, "b", hooks=True)) == "dashboard"
    # No kit on the base branch: the setup, even with the kit's files in the folder.
    empty = tmp / "empty.git"
    tp.git(tmp, "init", "-q", "--bare", "-b", "main", str(empty))
    fresh = tmp / "fresh"
    tp.git(tmp, "clone", "-q", str(empty), str(fresh))
    shutil.copytree(str(target / ".uak"), str(fresh / ".uak"))
    assert MODULE.start_path(fresh) == "setup", "the kit is only in this folder: not on the base branch"
    # The terminal says the same, from the same code.
    done = uak_start(clone(remote, tmp, "c"))
    assert done.returncode == 0 and "1. The team" in done.stdout, done.stdout + done.stderr
    assert "1. The team" not in uak_start(clone(remote, tmp, "d", hooks=True)).stdout, "prepared checkout: not the join"
    with tp.live(clone(remote, tmp, "e"), team.Team()) as srv:
        assert tp.post(srv, "/api/inspect", {"target": str(tmp / "e")})[1]["path"] == "join"
        assert tp.post(srv, "/api/inspect", {"target": str(fresh)})[1]["path"] == "setup"


def join_never_writes_project_settings(root, tmp):
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    project = (mine / ".uak/PROJECT.md").read_bytes()
    heads = tp.git(remote, "for-each-ref")
    before = tracked_state(mine)
    with tp.live(mine, team.Team()) as srv:
        tp.post(srv, "/api/inspect", {"target": str(mine)})
        tp.get(srv, "/api/join")
        tp.post(srv, "/api/join/hooks", {})
    uak_start(mine, "--fix")
    assert (mine / ".uak/PROJECT.md").read_bytes() == project, "PROJECT.md is never written"
    assert tracked_state(mine) == before and tp.git(remote, "for-each-ref") == heads, "no tracked file, no remote ref changed"
    text = MODULE.join_text(MODULE.join_view(mine))
    assert "stack" not in text.lower() and "Backlog-Approved" not in text, "the join asks for no project setting"
    assert (mine / ".git/config").read_text().count("hooksPath") == 1, "the one write is this checkout's own Git setting"


def join_offers_no_human_act(root, tmp):
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    view = MODULE.join_view(mine)
    text = MODULE.join_text(view)
    for act in ("register-reviewer", "plan --approve", "git push", "--approve", "publish"):
        assert act not in text, "the join offers no act of the project's human: %s" % act
    assert view["start"]["registered"] is False and view["start"]["who_can"]["reviewer"] is not None
    assert "bea-r must be registered by" in text, "where one is missing it names who can: %r" % text
    html = (Path(root) / ".uak/bin/lib/setup.html").read_text(encoding="utf-8")
    section = html[html.index('id="screen-join"'):html.index("</section>", html.index('id="screen-join"'))]
    for act in ("register", "approve", "publish-kit", "plan/approve"):
        assert act not in section.lower(), "the join screens have no control for: %s" % act


def needs_you_is_per_person(root, tmp):
    spec = importlib.util.spec_from_file_location("dash_join", root / ".uak/bin/lib/dash.py")
    dash = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dash)
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    data = {"agents": [{"name": "ana-1", "human": "ana", "is_human": False}, {"name": "ana", "human": "ana", "is_human": True},
                       {"name": "bea-1", "human": "bea", "is_human": False}]}
    saved = {k: os.environ.pop(k, None) for k in ("UAK_HUMAN", "UAK_AGENT", "UAK_AGENT_HUMAN")}
    try:
        got = dash.viewer_of(str(mine), data)
        assert got == {"name": "bea", "source": "git", "human": True, "agents": ["bea-1"]}, got
        os.environ["UAK_HUMAN"] = "ana"
        assert dash.viewer_of(str(mine), data)["human"] is True
        del os.environ["UAK_HUMAN"]
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
    base = td.rich_data()
    stalled = "d.tasks[0].stalled=45;"
    runs = [{"name": "ana", "tab": "sum", "mutate": stalled + "d.viewer={name:'ana',source:'git',human:true,agents:['kit-0','kit-1']};"},
            {"name": "bea", "tab": "sum", "mutate": stalled + "d.viewer={name:'bea',source:'git',human:false,agents:['bea-1']};"},
            {"name": "nobody", "tab": "sum", "mutate": stalled + "d.viewer={name:'',source:'',human:false,agents:[]};"},
            {"name": "old", "tab": "sum", "mutate": stalled}]
    out = td.stub_run(root, tmp, base, runs)
    if out is None:
        return
    said = {r["name"]: " ".join(r["texts"]) for r in out["results"]}
    assert "has not moved in 45 min" in said["ana"] and "waits for ana" not in said["ana"], "their own stalled task is theirs"
    assert "waits for ana" in said["bea"] and "has not moved in 45 min" not in said["bea"], "someone else's task waits for NAME: %r" % said["bea"][:400]
    assert "No identity on this computer" in said["nobody"] and "has not moved in 45 min" in said["nobody"], "no identity: the project's list, and it says so"
    assert "No identity" not in said["old"] and "has not moved in 45 min" in said["old"], "data without a viewer reads as before"
    es = td.stub_run(root, tmp, base, [runs[1]], lang="es")
    assert "espera a ana" in " ".join(es["results"][0]["texts"]), "Spanish: %r" % " ".join(es["results"][0]["texts"])[:300]


def two_people_join_at_once(root, tmp):
    target, remote = project_and_origin(root, tmp)
    a, b = clone(remote, tmp, "bea"), clone(remote, tmp, "carl", who="Carl Other")
    heads = tp.git(remote, "for-each-ref")
    with tp.live(a, team.Team()) as one, tp.live(b, team.Team()) as two:
        for srv, mine in ((one, a), (two, b)):
            assert tp.post(srv, "/api/inspect", {"target": str(mine)})[1]["path"] == "join"
        views = [tp.get(srv, "/api/join")[1] for srv in (one, two)]
        assert [v["human"] for v in views] == ["bea", "carl"] and [v["start"]["agent"] for v in views] == ["bea-1", "carl-1"]
        for srv in (one, two):
            assert tp.post(srv, "/api/join/hooks", {})[0] == 200
    assert tp.git(remote, "for-each-ref") == heads, "joining writes nothing to the remote"
    for mine in (a, b):
        assert tp.git(mine, "status", "--porcelain") == "" and tp.git(mine, "config", "core.hooksPath").strip() == ".uak/githooks"
    assert not (a / ".git/config").samefile(b / ".git/config"), "each person's own Git folder"


def terminal_join_names_the_same_steps(root, tmp):
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    for args in ((), ("--steps",)):
        done = uak_start(mine, *args)
        assert done.returncode == 0, "start %s exited %s: %s %s" % (args, done.returncode, done.stdout[-600:], done.stderr[-600:])
        lines = [l.strip() for l in done.stdout.splitlines() if re.match(r"\s*[123]\. ", l)]
        assert lines == ["1. The team", "2. Your machine", "3. Start"], "start %s showed %r: %s" % (args, lines, done.stdout[-600:])
    out = uak_start(mine).stdout
    assert "TODO hooks" in out and "bash .uak/bin/wt new APP-001 --agent bea-1" in out, out
    html = (Path(root) / ".uak/bin/lib/setup.html").read_text(encoding="utf-8")
    page = [html.index('JOIN_NAME = { team: "%s"' % NAMES[0])] if 'JOIN_NAME = { team: "The team", machine: "Your machine", start: "Start" }' in html else []
    assert page, "the page names the same three steps"
    fixed = uak_start(mine, "--fix").stdout
    assert "hooks: the kit's hooks run in this checkout" in fixed, fixed
    assert "1. The team" not in uak_start(mine).stdout, "once prepared, the join is over: the usual start"


def join_keeps_what_start_always_did(root, tmp):
    """The join never skips the kit-version message or the --fix repairs (they run first, for every checkout)."""
    target, remote = project_and_origin(root, tmp)
    mine = clone(remote, tmp, "bea")
    home = tmp / "kit-home"
    (home / "kit/.uak").mkdir(parents=True)
    (home / "kit/.uak/VERSION").write_text("99.0.0\n", encoding="utf-8")
    out = uak_start(mine, UAK_KIT_HOME=str(home))
    assert "update the kit: this project has uak" in out.stdout and "has 99.0.0" in out.stdout, "the older-kit message on a join clone: " + out.stdout
    assert out.stdout.index("update the kit") < out.stdout.index("1. The team"), "the kit message comes first: " + out.stdout
    skills = mine / ".agents/skills"
    if skills.exists():
        shutil.rmtree(str(skills)) if skills.is_dir() and not skills.is_symlink() else skills.unlink()
    assert not (mine / ".agents/skills/test-first/SKILL.md").exists()
    fixed = uak_start(mine, "--fix")
    assert "1. The team" in fixed.stdout, "the joiner still sees the join: " + fixed.stdout
    assert (mine / ".agents/skills").is_dir() or not (mine / ".claude/skills").exists(), "--fix repaired the skills folder: " + fixed.stdout[-600:]


TESTS = [joiner_gets_three_screens, path_is_decided_from_the_repository, join_never_writes_project_settings,
         join_offers_no_human_act, needs_you_is_per_person, two_people_join_at_once, terminal_join_names_the_same_steps,
         join_keeps_what_start_always_did]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    global MODULE
    spec = importlib.util.spec_from_file_location("join_setup", root / ".uak/bin/lib/setup.py")
    MODULE = wizard.MODULE = team.MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(MODULE)
    spec = importlib.util.spec_from_file_location("join_planning", root / ".uak/bin/lib/planning.py")
    tp.PLANNING = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tp.PLANNING)
    failed = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        tmp = Path(tempfile.mkdtemp(prefix="uak-join-"))
        started = time.monotonic()
        try:
            test(root, tmp)
            print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    print("SETUP_JOIN_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
