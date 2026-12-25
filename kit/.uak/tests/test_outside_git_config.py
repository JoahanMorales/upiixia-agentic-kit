#!/usr/bin/env python3
"""UAK-491: integrated_outside_check (lib/review-merge.sh) answers the same whatever Git is configured to print. Review of
UAK-405 (2026-12-23): with log.showSignature=true and a signed commit, the text of the signature joined the name of the
commit's first file; that name is on neither side, "absent on both" is a match, and `uak integrate` recorded approved work that
never landed as INTEGRATED (outside:content:1). With diff.ignoreSubmodules=all a submodule change was never compared.
Every setting `git help -c` lists was then tried with seven values (2026-12-23, Git 2.34): those two and log.showRoot change
what the function's Git commands answer. Beside them do submodule.NAME.ignore (config or .gitmodules), replace refs, grafts,
GIT_SHALLOW_FILE and, from Git 2.46 on, diff.external with diff.trustExitCode. Each is held here, in the user's config and in the repository's where it is a setting:
  - a_signed_commit_with_signatures_shown_is_no_false_yes, a_submodule_change_is_compared_whatever_the_config,
    a_first_commit_is_listed_whatever_the_config, a_rewritten_view_of_history_is_not_believed: work that did not land is
    refused with the name of its file;
  - a_branch_cut_short_is_no_false_yes: a list of cut commits in the repository itself. remote.origin.tagOpt=--tags and a tag on
    the branch make uak's own `fetch --depth 2` leave one (review of UAK-491): half of a branch's commits is never a yes;
  - landed_work_is_still_recorded: the same settings, all at once too, and work that landed: the function and `uak integrate`;
  - integrate_refuses_unlanded_signed_work: `uak integrate` of an approved signed commit that is not on main.
Real Git, no network. The signature is made here by a stand-in signing program, with no key at all."""
import argparse
import copy
import signal
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import approve, commit_file, fx, integrate, record, seed, seed_pull
from test_integrate_outside_cost import FILE, MODULE, NEW_FN, START, Repo

SIGNATURES = "[log]\n\tshowSignature = true\n"
SUBMODULES = "[diff]\n\tignoreSubmodules = all\n"
ONE_SUBMODULE = '[submodule "lib"]\n\tignore = all\n'
NO_ROOT = "[log]\n\tshowRoot = false\n"
EXTERNAL = "[diff]\n\texternal = true\n\ttrustExitCode = true\n"  # a program that says "no difference": Git believes it from 2.46 on
TAGS = '[remote "origin"]\n\ttagOpt = --tags\n'
LEVELS = ("global", "repository")

# Signs and verifies as Git asks a gpg to: a signature on stdout when it signs, what a person reads on stderr when it verifies.
SIGNER = r'''#!/bin/sh
cat > /dev/null
case " $* " in
  *" --verify "*) echo 'gpg: Signature made by the stand-in of the test' >&2; echo '[GNUPG:] GOODSIG 0123456789ABCDEF Test';;
  *) printf '\n[GNUPG:] SIG_CREATED D\n' >&2; printf -- '-----BEGIN PGP SIGNATURE-----\n\nAAAA\n-----END PGP SIGNATURE-----\n';;
esac
'''


def signer(r):
    path = r.scratch / "signer.sh"
    if not path.is_file():
        path.write_bytes(SIGNER.encode())
        path.chmod(0o755)
    return path.as_posix()


def user_of(r, name, text=""):
    """A Runner whose user has a global config of its own: the identity, the stand-in signer and `text`."""
    mine = copy.copy(r)
    path = r.scratch / (name + ".gitconfig")
    path.write_text("[user]\n\tname = Test\n\temail = test@example.invalid\n[gpg]\n\tprogram = \"%s\"\n%s" % (signer(r), text), encoding="utf-8")
    mine.env = dict(r.env, GIT_CONFIG_GLOBAL=str(path))
    return mine


class Board(Repo):
    """The states the tests ask about, once: `ask_with` puts settings in force at one level and asks."""

    def __init__(self, r, name):
        self.plain = user_of(r, name)
        super().__init__(self.plain, name)
        start, modules = dict(START), b'[submodule "lib"]\n\tpath = vendor/lib\n\turl = ./lib\n'
        start[b".gitmodules"] = (FILE, modules)
        # Git takes the name of a submodule from the .gitmodules of a working tree: it has one, with that file alone.
        tree = self.side / "tree"
        tree.mkdir()
        (tree / ".gitmodules").write_bytes(modules)
        self.git("config", "core.bare", "false")
        self.git("config", "core.worktree", tree.resolve().as_posix())
        self.config = (self.dir / "config").read_bytes()
        self.root = self.commit(start)
        new, bumped, both, moved = dict(start), dict(start), dict(start), dict(start)
        new[b"src/new.txt"] = (FILE, b"mine\n")
        bumped[b"vendor/lib"] = (MODULE, b"2" * 40)
        both[b"src/new.txt"], both[b"vendor/lib"] = new[b"src/new.txt"], bumped[b"vendor/lib"]
        moved[b"unrelated"] = (FILE, b"u\n")
        self.signed = self.commit(new, self.root)
        self.both = self.commit(both, self.root)           # one signed commit: a file and the submodule
        self.bumped = self.commit(bumped, self.root)
        self.other = self.commit(moved, self.root)         # nothing of the branches landed
        self.all_landed = self.commit({**both, b"unrelated": moved[b"unrelated"]}, self.root)
        self.file_landed = self.commit({**new, b"unrelated": moved[b"unrelated"]}, self.root)  # of `both`, the file alone
        self.merged = self.commit({**bumped, b"unrelated": moved[b"unrelated"]}, self.other, self.bumped)
        # A branch with a first commit of its own (no parent): lost.txt is in it, and only the second commit landed.
        first = {b"lost.txt": (FILE, b"lost\n")}
        self.orphan = self.commit({**first, b"src/second.txt": (FILE, b"2\n")}, self.commit(first))
        self.second_landed = self.commit({**moved, b"src/second.txt": (FILE, b"2\n")}, self.other)
        self.orphan_landed = self.commit({**moved, b"src/second.txt": (FILE, b"2\n"), **first}, self.other)
        # README deleted by the first commit of a branch, a file added by the second; on the base the second alone.
        gone = {p: e for p, e in start.items() if p != b"README"}
        self.deleted = self.commit({**gone, b"src/second.txt": (FILE, b"2\n")}, self.commit(gone, self.root))
        self.deleted_landed = self.commit({**gone, b"src/second.txt": (FILE, b"2\n"), b"unrelated": moved[b"unrelated"]}, self.root)
        self.deleted_merged = self.commit({**gone, b"src/second.txt": (FILE, b"2\n"), b"unrelated": moved[b"unrelated"]}, self.other, self.deleted)
        self.write()
        for mark in (self.signed, self.both):
            self.sha[mark] = self.sign(self.sha[mark])

    def git(self, *args):
        return self.plain.g(self.dir, *args).stdout

    def sign(self, commit):
        made = self.git("commit-tree", "-S", "-m", "signed", "-p", commit + "^", commit + "^{tree}").strip()
        expect("\ngpgsig " in self.git("cat-file", "commit", made), "the fixture's commit is signed")
        return made

    def configure(self, text, level):
        self.r = user_of(self.plain, self.dir.name + "-user", text if level == "global" else "")
        (self.dir / "config").write_bytes(self.config + (text.encode() if level == "repository" else b""))

    def ask_with(self, text, level, cases, **env):
        self.configure(text, level)
        self.r.env.update(env)
        try:
            return self.ask([(NEW_FN, t, b, self.sha[k] if k else "-") for t, b, k in cases])
        finally:
            self.configure("", "global")

    def shown(self, text, level, *args):
        """What Git prints with the settings in force: a test of a setting Git does not read would hold nothing."""
        self.configure(text, level)
        out = self.r.g(self.dir, *args).stdout
        self.configure("", "global")
        return out


def unlanded(got, name):
    return got[0] == 1 and got[1] == "" and got[2].startswith(name + b" is not on main as the task branch has it: the work did not land")


def names(repo, tip):
    return ("log", "--no-renames", "--name-only", "--format=", repo.sha[tip], "--not", repo.sha[repo.root])


def a_signed_commit_with_signatures_shown_is_no_false_yes(r):
    repo, bad = Board(r, "signed"), []
    for label, text in (("log.showSignature", SIGNATURES), ("both settings", SIGNATURES + SUBMODULES), ("diff.ignoreSubmodules", SUBMODULES)):
        for level in LEVELS:
            expect(("Signature made" in repo.shown(text, level, *names(repo, repo.signed))) == (text != SUBMODULES),
                   "%s, %s: Git reads the setting and shows the signature" % (label, level))
            got = repo.ask_with(text, level, [(repo.signed, repo.other, None), (repo.signed, repo.other, repo.root), (repo.both, repo.other, None)])
            bad += ["%s, %s: %r" % (label, level, g) for g in got if not unlanded(g, b"src/new.txt")]
    expect(not bad, "signed work that did not land:\n" + "\n".join(bad))
    return "alone and together, at two levels"


def a_submodule_change_is_compared_whatever_the_config(r):
    repo, bad = Board(r, "submodule"), []
    for label, text in (("diff.ignoreSubmodules", SUBMODULES), ("both settings", SIGNATURES + SUBMODULES), ("submodule.lib.ignore", ONE_SUBMODULE)):
        for level in LEVELS:
            expect("vendor/lib" not in repo.shown(text, level, *names(repo, repo.both)), "%s, %s: Git reads the setting and leaves the submodule out" % (label, level))
            half, none, merged = repo.ask_with(text, level, [(repo.both, repo.file_landed, None), (repo.bumped, repo.other, None), (repo.bumped, repo.merged, repo.root)])
            bad += ["%s, %s, %s: %r" % (label, level, what, g) for what, g in (("the file landed and the submodule did not", half), ("the submodule alone", none))
                    if not unlanded(g, b"vendor/lib")]
            if merged != (0, "ancestry", b""):
                bad.append("%s, %s, a submodule change that was merged: %r" % (label, level, merged))
    expect(not bad, "\n".join(bad))
    return "three settings, at two levels"


def a_first_commit_is_listed_whatever_the_config(r):
    repo, bad = Board(r, "first"), []
    for level in LEVELS:
        expect("lost.txt" not in repo.shown(NO_ROOT, level, *names(repo, repo.orphan)), "%s: Git reads the setting and leaves the first commit out" % level)
        lost, landed = repo.ask_with(NO_ROOT, level, [(repo.orphan, repo.second_landed, None), (repo.orphan, repo.orphan_landed, None)])
        if not unlanded(lost, b"lost.txt"):
            bad.append("%s, the first commit did not land: %r" % (level, lost))
        if landed != (0, "outside:content:2", b""):
            bad.append("%s, both commits landed: %r" % (level, landed))
    expect(not bad, "log.showRoot=false:\n" + "\n".join(bad))
    return "log.showRoot=false, at two levels"


def a_rewritten_view_of_history_is_not_believed(r):
    """Replace refs, grafts and a list of cut commits show Git another history than the one that was pushed."""
    repo = Board(r, "view")
    tip, base, root = repo.sha[repo.signed], repo.sha[repo.other], repo.sha[repo.root]
    case, bad = [(repo.signed, repo.other, None)], []

    def held(label, name=b"src/new.txt", cases=case, **env):
        got = repo.ask_with("", "global", cases, **env)[0]
        if not unlanded(got, name):
            bad.append("%s: %r" % (label, got))

    def is_ancestor(**env):
        return repo.plain.run([r.git, "-C", str(repo.dir), "merge-base", "--is-ancestor", tip, base], env=env, allowed=(0, 1)).returncode == 0
    repo.git("replace", "--graft", base, root, tip)
    expect(is_ancestor(), "the replace ref makes the tip a parent of the base")
    held("a replace ref of the base's commit")
    repo.git("replace", "-d", base)
    repo.git("replace", tip + "^{tree}", base + "^{tree}")
    held("a replace ref of the tip's tree")
    repo.git("replace", "-d", repo.git("rev-parse", tip + "^{tree}").strip())
    line = ("%s %s %s\n" % (base, root, tip)).encode()
    away = repo.side / "grafts"
    away.write_bytes(line)
    expect(is_ancestor(GIT_GRAFT_FILE=away.as_posix()), "the graft makes the tip a parent of the base")
    held("GIT_GRAFT_FILE", GIT_GRAFT_FILE=away.as_posix())
    inside = repo.dir / "info" / "grafts"
    inside.parent.mkdir(exist_ok=True)
    inside.write_bytes(line)
    held("info/grafts")
    inside.unlink()
    cut = repo.side / "cut"
    cut.write_bytes((repo.sha[repo.deleted] + "\n").encode())
    held("GIT_SHALLOW_FILE", b"README", [(repo.deleted, repo.second_landed, None)], GIT_SHALLOW_FILE=cut.as_posix())
    expect(not bad, "\n".join(bad))
    return "two replace refs, two grafts, a list of cut commits"


def a_branch_cut_short_is_no_false_yes(r):
    """The commit that deletes README is before the cut: a list made of the rest does not hold that name."""
    repo, bad = Board(r, "short"), []
    cases = [(repo.deleted, base, repo.root) for base in (repo.second_landed, repo.deleted_landed, repo.deleted_merged)]
    # The list names the tip and every commit is there: the answers are those of the whole branch.
    (repo.dir / "shallow").write_bytes((repo.sha[repo.deleted] + "\n").encode())
    lost, landed, merged = repo.ask_with("", "global", cases)
    if not unlanded(lost, b"README"):
        bad.append("every commit is there, not landed: %r" % (lost,))
    if (landed, merged) != ((0, "outside:content:2", b""), (0, "ancestry", b"")):
        bad.append("every commit is there, landed: %r, %r" % (landed, merged))
    (repo.dir / "shallow").unlink()
    # A clone that was cut when it was fetched does not have the commits before the cut: only the ancestry can still be told.
    cut = copy.copy(repo)
    cut.dir = r.scratch / "short-clone"
    r.run([r.git, "init", "-q", "--bare", str(cut.dir)])
    origin = repo.dir.resolve().as_uri()
    cut.git("fetch", "-q", "--depth", "1", origin, "refs/heads/c%d:refs/uak/task" % repo.deleted)
    for base in (repo.second_landed, repo.deleted_landed, repo.deleted_merged):
        cut.git("fetch", "-q", origin, "refs/heads/c%d:refs/heads/c%d" % (base, base))
    expect((cut.dir / "shallow").read_text().split() == [repo.sha[repo.deleted]], "the clone is cut at the tip, and there alone")
    cut.config = (cut.dir / "config").read_bytes()
    lost, landed, merged = cut.ask_with("", "global", cases)
    for what, got in (("not landed", lost), ("landed, with no way to tell", landed)):
        if got[:2] != (1, "") or not got[2].startswith(b"Could not read every commit of the task branch"):
            bad.append("the commits are missing, %s: %r" % (what, got))
    if merged != (0, "ancestry", b""):
        bad.append("the commits are missing, merged: %r" % (merged,))
    # `uak integrate`: AGENTS.md is deleted by the first of three commits, the tag is on the last; main has the two files alone.
    f = fx(user_of(r, "og-cut"), "og-cut")
    f.claim(0, "HACK-001")
    w = f.worktrees[0]
    (w / ".uak-env").write_bytes(b"UAK_TASK=HACK-001\nUAK_AGENT=agent-1\n")
    f.r.g(w, "rm", "-q", "AGENTS.md")
    f.r.g(w, "commit", "-q", "-m", "HACK-001: a file less")
    for name in ("one", "two"):
        commit_file(f.r, w, "src/%s.txt" % name, name + "\n", "HACK-001: " + name)
        commit_file(f.r, f.seed, "src/%s.txt" % name, name + "\n", "part of the work: " + name)
    f.r.g(w, "tag", "v-try")
    f.r.g(w, "push", "-q", "origin", f.branches[0], "v-try")
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "x", "--no-red", "fixture", now=1000010)
    approve(f.r, f, "HACK-001", f.r.g(w, "rev-parse", "HEAD").stdout.strip())
    seed(f.r, f, "push", "-q", "origin", "main")
    settle(f, TAGS, "global")
    out = integrate(f)
    said, rec = out.stdout + out.stderr, record(f, "HACK-001")
    if out.returncode == 0 or "Not on main either: AGENTS.md is not on main as the task branch has it" not in said or "State: REVIEW" not in rec or "Integration-Proof" in rec:
        bad.append("uak integrate with tagOpt=--tags: rc %d %s\n%s" % (out.returncode, said[-700:], rec))
    expect(not bad, "\n".join(bad))
    return "a list of cut commits, a clone cut at the tip, and uak integrate with tagOpt=--tags"


def signed_task(r, name):
    """HACK-001 in REVIEW and approved: one signed commit that adds src/one.txt."""
    f = fx(user_of(r, name), name)
    f.claim(0, "HACK-001")
    w = f.worktrees[0]
    (w / ".uak-env").write_bytes(b"UAK_TASK=HACK-001\nUAK_AGENT=agent-1\n")
    (w / "src").mkdir(exist_ok=True)
    (w / "src/one.txt").write_bytes(b"the work\n")
    f.r.g(w, "add", "src/one.txt")
    f.r.g(w, "commit", "-q", "-S", "-m", "HACK-001: the work")
    f.r.g(w, "push", "-q", "origin", f.branches[0])
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "x", "--no-red", "fixture", now=1000010)
    tip = f.r.g(w, "rev-parse", "HEAD").stdout.strip()
    expect("\ngpgsig " in f.r.g(w, "cat-file", "commit", tip).stdout, "the task's commit is signed")
    approve(f.r, f, "HACK-001", tip)
    seed_pull(f.r, f)
    return f


def settle(f, text, level):
    """The settings in the user's config, or in that of the project's own checkouts (every clone of the fixture)."""
    path = Path(f.r.env["GIT_CONFIG_GLOBAL"])
    if level == "global":
        path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")
        return
    for clone in {Path(f.r.g(w, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) for w in f.worktrees + f.clones}:
        with open(clone / "config", "a", encoding="utf-8", newline="\n") as out:
            out.write(text)


def integrate_refuses_unlanded_signed_work(r):
    f = signed_task(r, "og-unlanded")
    (f.seed / "other.txt").write_bytes(b"other\n")
    seed(f.r, f, "add", "other.txt")
    seed(f.r, f, "commit", "-q", "-m", "other work")
    seed(f.r, f, "push", "-q", "origin", "main")
    for level in ("repository", "global"):  # the second adds to the first
        settle(f, SIGNATURES + SUBMODULES, level)
        out = integrate(f)
        said, rec = out.stdout + out.stderr, record(f, "HACK-001")
        expect(out.returncode != 0 and "src/one.txt is not on main as the task branch has it" in said and "State: REVIEW" in rec
               and "Integration-Proof" not in rec, "%s: approved signed work that is not on main: rc %d %s\n%s" % (level, out.returncode, said[-700:], rec))
    return "both settings, in the project's config and in the user's"


def landed_work_is_still_recorded(r):
    repo, bad = Board(r, "landed"), []
    everything = SIGNATURES + SUBMODULES + ONE_SUBMODULE + NO_ROOT + EXTERNAL
    for label, text in (("no setting", ""), ("log.showSignature", SIGNATURES), ("diff.ignoreSubmodules", SUBMODULES), ("both", SIGNATURES + SUBMODULES), ("diff.external", EXTERNAL), ("all of them", everything)):
        for level in LEVELS if text else LEVELS[:1]:
            got = repo.ask_with(text, level, [(repo.signed, repo.all_landed, None), (repo.both, repo.all_landed, None), (repo.bumped, repo.merged, repo.root)])
            want = [(0, "outside:content:1", b""), (0, "outside:content:2", b""), (0, "ancestry", b"")]
            bad += ["%s, %s: %r, not %r" % (label, level, g, w) for g, w in zip(got, want) if g != w]
    expect(not bad, "work that landed:\n" + "\n".join(bad))
    f = signed_task(r, "og-landed")
    seed(f.r, f, "merge", "--squash", "-q", "origin/" + f.branches[0])
    seed(f.r, f, "commit", "-q", "-m", "PR 1 (squash)")
    (f.seed / "other.txt").write_bytes(b"other\n")
    seed(f.r, f, "add", "other.txt")
    seed(f.r, f, "commit", "-q", "-m", "other work")
    seed(f.r, f, "push", "-q", "origin", "main")
    settle(f, SIGNATURES + SUBMODULES, "global")
    out = integrate(f)
    rec = record(f, "HACK-001")
    expect(out.returncode == 0 and "State: INTEGRATED" in rec and "Integration-Proof: outside:content:1" in rec,
           "uak integrate of signed work that landed: rc %d %s\n%s" % (out.returncode, (out.stdout + out.stderr)[-700:], rec))
    return "content and ancestry under eleven configs, and uak integrate"


TESTS = [a_signed_commit_with_signatures_shown_is_no_false_yes, a_submodule_change_is_compared_whatever_the_config,
         a_first_commit_is_listed_whatever_the_config, a_rewritten_view_of_history_is_not_believed,
         a_branch_cut_short_is_no_false_yes, integrate_refuses_unlanded_signed_work, landed_work_is_still_recorded]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so that the driver's group is killed: see bounded
    failed = passed = 0
    with tempfile.TemporaryDirectory(prefix="uak-outside-config-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                passed += 1
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s, %.2fs)" % (test.__name__, str(exc)[:6000], time.monotonic() - started), flush=True)
    print("OUTSIDE_GIT_CONFIG_RESULT %s passed=%d failed=%d" % ("FAIL" if failed else "PASS", passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
