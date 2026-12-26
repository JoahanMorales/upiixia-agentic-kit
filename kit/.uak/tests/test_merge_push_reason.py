#!/usr/bin/env python3
"""UAK-459: when the forge refuses the push of a merge, the reason holds what the forge said and a way out that works.
Why (2026-12-16, main 2f26f717b): `rm_coord_update` said "Queue/base push rejected; check remote, atomic push and
permissions" for every refusal and dropped the push's output; one project saw 9 merges refused with that fixed text while
the forge answered that the protected branch needed a status check.

  the_forge_reason_is_kept        each shape of a push that fails, told apart: a protected branch, a rule set, a branch of
                                  the kit's own, a permission (HTTP 403 of a local server, SSH), a network that dies, a
                                  stale lease, a Git in another language, no output at all; an unknown one as it came
  a_protected_base_names_the_way  a real `uak merge` against a remote that refuses the base: the queue, Next and the message
                                  hold the forge's line and the way out, and claims is as before (REVIEW, HUMAN, no lock);
                                  the way out then works (integrate records the merge); and in every state (engine, forge, gh, the
                                  checks known or not, the rule that refused) the same way, which the HUMAN line after it repeats
  the_reason_is_cleaned           a control byte is `?`, one line, 140 characters at most, no secret, no `%` or `$()` read, no
                                  log marker, no backtick pair, no `|`
  no_credential_is_shown          the rule by word: `<…>` for a word with `=`, `?`, `@`, %3D, %40 or 20 letters and digits in a
                                  row (a digit among them), no line with authorization, bearer, basic or password followed by
                                  something; each shape of the reviews with three kinds of value, ordinary reasons readable,
                                  and generated lines with a planted value, which never appears
  a_refusal_is_not_a_race         a lost race is pushed again as before; a refusal that says a race's words is asked once

The function runs from the engine's own library with real Git and a throwaway bare remote whose pre-receive hook prints the
text; what only a real forge or another Git can print is a stand-in git's answer to `push`. Standard library only."""
import argparse
import concurrent.futures
import http.server
import os
import random
import re
import tempfile
import threading
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary
from test_merge_engine_policy import PR, fixture, forge, merged, runner as gh_runner, ship

WINDOWS = os.name == "nt"
OLD = "Queue/base push rejected; check remote, atomic push and permissions"
HEAD6 = "error: GH006: Protected branch update failed for refs/heads/main."
CHECK = 'Required status check "build" is expected.'
GH006 = HEAD6 + "\nerror: " + CHECK + "\n"
GH013 = ("error: GH013: Repository rule violations found for refs/heads/main.\n"
         "Review all repository rules at https://github.com/org/repo/rules?ref=refs%2Fheads%2Fmain\n\n- ")
BY_HAND = ("the base is protected: a person merges its pull request on the forge's page, then bash .uak/bin/uak integrate HACK-001 "
           "records it (an agent when the merged commit has an approval, else a human with --reason TEXT)")
OTHER = "the forge protects a branch the kit writes itself"
ACCOUNT = "the forge refused this machine's Git account"
NETWORK = "the connection to the forge failed, so the push may or may not have arrived: run uak merge HACK-001 again"

# $1 the engine's .uak/bin, $2 the cases (a dir each), $3 the dir with the stand-in gh, $4 with the stand-in git.
# A case: `env` (shell lines), `hook` (the remote's pre-receive), `answer` (what the stand-in git answers to push).
# It leaves `rc`, `reason` and `tries`.
HARNESS = r'''UAK_BIN=$1 LC_ALL=C; export LC_ALL
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/tx.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
posix() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
GHBIN=$(posix "$3") GITBIN=$(posix "$4") BASEPATH=$PATH
REAL_GIT=$(command -v git); export REAL_GIT
GIT_AUTHOR_NAME=f GIT_AUTHOR_EMAIL=f@example.test GIT_COMMITTER_NAME=f GIT_COMMITTER_EMAIL=f@example.test
export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
coord_init() { :; }
snapshot() { :; }
fresh_state() {
  TX="$TXROOT/try-$ATTEMPT"
  git clone -q -b claims "$CASE/remote.git" "$TX" && git -C "$TX" fetch -q origin main || exit 8
  git -C "$TX" update-ref refs/uak/candidate "$(git -C "$TX" commit-tree -p FETCH_HEAD -m candidate 'FETCH_HEAD^{tree}')" || exit 8
  [ -z "$URL" ] || git -C "$TX" config remote.origin.url "$URL"
  printf 'x\n' >> "$CASE/tries"
}
rival() { # another writer moves claims after this one read it
  git clone -q -b claims "$CASE/remote.git" "$TX.rival" && git -C "$TX.rival" commit -q --allow-empty -m rival &&
    git -C "$TX.rival" push -q origin claims || exit 8
}
rm_coord_mutate() { printf 'x\n' >> "$TX/change"; [ "$(grep -c x "$CASE/tries")" -gt "$RIVALS" ] || rival; return 0; }
# LINES: a push refused with each line of the file, one `status|reason` a line in `said`. No clone and no git: only the text.
lines() {
  fresh_state() { TX=$TXROOT; }
  rm_coord_mutate() { :; }
  git() { case " $* " in *' push '*) printf '%s\n' "$one"; return 1;; *' diff '*) return 1;; esac; return 0; }
  mkdir -p "$TXROOT"
  while IFS= read -r one; do rm_coord_update lock; printf '%s|%s\n' "$?" "$RM_REASON"; done < "$CASE/lines" > "$CASE/said"
}
for CASE in "$2"/*; do
  ( ID=HACK-001 BASE=main AGENT=a NOW=1 TXROOT=$CASE/tx RM_COUNTER=0 RM_REASON= RM_ENGINE=human RM_ENGINE_CHECKS= RM_CI_REQ=
    ACTION=finalize RIVALS=0 URL= PRURL=https://github.com/org/repo/pull/1 REMOTE_URL=https://github.com/org/repo.git RM_TRAIN_DELREFS=
    PATH=$GHBIN:$BASEPATH
    if [ -f "$CASE/lines" ]; then lines; exit 0; fi
    . "$CASE/env"
    mkdir -p "$TXROOT"; git init -q --bare "$CASE/remote.git"; git init -q "$CASE/seed"
    mkdir "$CASE/seed/tasks"; printf 'ID: HACK-001\nPR: %s\n' "$PRURL" > "$CASE/seed/tasks/HACK-001.md"
    git -C "$CASE/seed" add -A && git -C "$CASE/seed" commit -q -m seed &&
      git -C "$CASE/seed" push -q "$CASE/remote.git" HEAD:refs/heads/claims HEAD:refs/heads/main || exit 8
    git -C "$CASE/remote.git" show-ref > "$CASE/before"
    if [ -f "$CASE/hook" ]; then cp "$CASE/hook" "$CASE/remote.git/hooks/pre-receive"; chmod +x "$CASE/remote.git/hooks/pre-receive"; fi
    if [ -f "$CASE/answer" ]; then PATH=$GITBIN:$PATH; ANSWER=$CASE/answer; export ANSWER; fi
    hash -r
    rm_coord_update "$ACTION"; rc=$?
    RM_QUEUE_REASON=$RM_REASON; rm_human_hint > "$CASE/hint"
    printf '%s' "$RM_REASON" > "$CASE/reason"; printf '%s' "$rc" > "$CASE/rc"
    "$REAL_GIT" -C "$CASE/remote.git" show-ref > "$CASE/after" ) > "$CASE/log" 2>&1
done
'''
GIT_STUB = '''#!/usr/bin/env bash
for a in "$@"; do [ "$a" != push ] || { cat "$ANSWER"; exit 1; }; done
exec "$REAL_GIT" "$@"
'''


def porcelain(status, remote=""):
    """What `git push --atomic --porcelain` prints when the forge refuses both refs with STATUS."""
    said = "".join("remote: %s\n" % x for x in remote.splitlines())
    refs = "".join("!\t%s:refs/heads/%s\t[remote rejected] (%s)\n" % (a, b, status)
                   for a, b in (("HEAD", "claims"), ("refs/uak/candidate", "main")))
    return said + "To https://github.com/org/repo.git\n" + refs + "Done\nerror: failed to push some refs to 'https://github.com/org/repo.git'\n"


def hook(text, tail="exit 1"):
    """A pre-receive hook that prints TEXT (bytes kept) on the push's side band."""
    raw = text if isinstance(text, bytes) else text.encode("utf-8")
    octal = "".join("\\%03o" % b for b in raw)
    return "#!/usr/bin/env bash\ncat > /dev/null\nprintf '%s' >&2\n%s\n" % (octal, tail)


def run(r, name, cases):
    """run_once; on Windows a hook's case whose push the machine dropped (test_hack's Runner.run says why) runs once more."""
    got = run_once(r, name, cases)
    lost = {k: c for k, c in cases.items() if WINDOWS and "hook" in c and got[k][1].startswith("Queue/base push failed")}
    if lost:
        got.update(run_once(r, name + "-again", lost))
    return got


def run_once(r, name, cases):
    """{label: dict(hook=, answer=, env=)} -> {label: (rc, reason, tries, dir)}"""
    top = r.scratch / ("cases-" + name)
    ghbin, gitbin = r.scratch / (name + "-gh"), r.scratch / (name + "-git")
    for d, prog, text in ((ghbin, "gh", "#!/usr/bin/env bash\nexit 0\n"), (gitbin, "git", GIT_STUB)):
        d.mkdir()
        (d / prog).write_text(text, encoding="utf-8", newline="\n")
        os.chmod(str(d / prog), 0o755)
    for label, c in cases.items():
        d = top / label
        d.mkdir(parents=True)
        (d / "env").write_text(c.get("env", "") + "\n", encoding="utf-8", newline="\n")
        for part in ("hook", "answer"):
            if part in c:
                data = c[part]
                (d / part).write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    out = harness(r, name, top, ghbin, gitbin)
    got = {}
    for label in cases:
        d = top / label
        expect((d / "rc").is_file(), "%s: the function did not end: %s %s" % (
            label, (d / "log").read_text(encoding="utf-8", errors="replace")[-600:] if (d / "log").is_file() else "", out.stderr[-600:]))
        got[label] = ((d / "rc").read_text(), (d / "reason").read_bytes().decode("utf-8"),
                      (d / "tries").read_text().count("x"), d)
        if (d / "rc").read_text() != "0":
            expect((d / "before").read_text() == (d / "after").read_text() or "rival" in c_env(cases, label),
                   label + ": a refused push moved a ref")
    return got


def harness(r, name, top, ghbin, gitbin):
    script = r.scratch / (name + ".sh")
    script.write_text(HARNESS, encoding="utf-8", newline="\n")
    return r.run([r.bash, script.as_posix(), (r.package / ".uak/bin").as_posix(), top.as_posix(), ghbin.as_posix(),
                  gitbin.as_posix()], cwd=r.scratch, allowed=None)


def shown(r, name, texts):
    """What the reason shows for `remote: TEXT`, for each text."""
    d = r.scratch / ("lines-" + name) / "one"
    d.mkdir(parents=True)
    (d / "lines").write_bytes("".join("remote: %s\n" % t for t in texts).encode("utf-8"))
    out = harness(r, "lines-" + name, d.parent, d, d)
    got = (d / "said").read_bytes().decode("utf-8").splitlines() if (d / "said").is_file() else []
    expect(len(got) == len(texts), "%d answers for %d lines: %s" % (len(got), len(texts), (out.stdout + out.stderr)[-600:]))
    for t, g in zip(texts, got):
        expect(g.startswith("3|Queue/base push "), "%r: %r" % (t[:200], g))
    return [re.split("The forge(?: said: |'s line )", g, maxsplit=1)[-1] for g in got]


def c_env(cases, label):
    return "rival" if "RIVALS" in cases[label].get("env", "") or cases[label].get("moves") else ""


def check(got, want):
    """want: {label: ([texts the reason holds], [texts it must not hold])}; every refusal: status 3 after one push."""
    bad = []
    for label, (has, hasnt) in want.items():
        rc, reason, tries, _ = got[label]
        why = ["lacks %r" % t for t in has if t not in reason] + ["holds %r" % t for t in hasnt if t in reason]
        if rc != "3" or tries != 1:
            why.append("status %s after %d pushes, not 3 after 1" % (rc, tries))
        if why:
            bad.append("%s: %s\n    %r" % (label, "; ".join(why), reason))
    expect(not bad, "\n  ".join(["%d of %d reasons are wrong" % (len(bad), len(want))] + bad))


class Refuses(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(403)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def the_forge_reason_is_kept(r):
    ways = [BY_HAND, OTHER, ACCOUNT, NETWORK]
    server = http.server.HTTPServer(("127.0.0.1", 0), Refuses)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    word = "tok" + "en-of-the-url"
    ssh = "GIT_SSH_COMMAND='printf \"%s\\n\" \"git@github.com: Permission denied (publickey).\" >&2; exit 255 #'; export GIT_SSH_COMMAND; URL=git@github.com:org/repo.git REMOTE_URL=$URL"
    cases = {
        "hook-gh006": {"hook": hook(GH006)},
        "hook-gh013": {"hook": hook(GH013 + CHECK + "\n")},
        "hook-push-protection": {"hook": hook(GH013.replace("- ", "- GITHUB PUSH PROTECTION\n  " + "—" * 41 + "\n    Resolve the "
                                              "following violations before pushing again\n\n    - ") + "Push cannot contain secrets\n")},
        "hook-unknown": {"hook": hook("The build farm is closed on Sundays\n")},
        "hook-progress": {"hook": hook("Resolving deltas: 100% (2/2), done.\n=====\n\nThe farm is closed\n")},
        "forge-gh006": {"answer": porcelain("protected branch hook declined", GH006)},
        "forge-gh013": {"answer": porcelain("push declined due to repository rule violations", GH013 + CHECK)},
        "forge-status-only": {"answer": porcelain("protected branch hook declined")},
        "atomic-second-ref": {"answer": "To x\n!\tHEAD:refs/heads/claims\t[remote rejected] (atomic push failure)\n"
                                        "!\trefs/uak/candidate:refs/heads/main\t[remote rejected] (the farm is closed)\nDone\n"},
        "claims-protected": {"env": "ACTION=lock", "hook": hook(GH006.replace("heads/main", "heads/claims"))},
        "claims-status-only": {"env": "ACTION=lock", "answer":
                               "To x\n!\tHEAD:refs/heads/claims\t[remote rejected] (protected branch hook declined)\nDone\n"},
        "base-longer-name": {"hook": hook(GH006.replace("heads/main", "heads/main-train"))},
        "http-403": {"env": "GIT_ASKPASS=true; export GIT_ASKPASS; URL=http://someone:%s@127.0.0.1:%d/org/repo.git" % (
            word, server.server_address[1])},
        "forge-403": {"answer": "remote: Permission to org/repo.git denied to someone.\nfatal: unable to access "
                                "'https://github.com/org/repo.git/': The requested URL returned error: 403\n"},
        "ssh-denied": {"env": ssh},
        "no-host": {"answer": "fatal: unable to access 'https://github.com/org/repo.git/': Could not resolve host: github.com\n"},
        "died-half-way": {"answer": "error: RPC failed; curl 56 Recv failure: Connection reset by peer\nsend-pack: unexpected "
                                    "disconnect while reading sideband packet\nfatal: the remote end hung up unexpectedly\nEverything up-to-date\n"},
        "stale-info": {"answer": "To x\n!\tHEAD:refs/heads/claims\t[rejected] (stale info)\nDone\n"},
        "spanish": {"answer": "To x\n!\tHEAD:refs/heads/claims\t[rechazado remoto] (el servidor está cerrado)\nDone\n"
                              "error: falló el empuje de algunas referencias a 'x'\n"},
        "hook-says-denied": {"hook": hook("scan: Permission denied, the scanner timed out\n")},  # its words, not the push's end
        "ssh-first-visit": {"answer": "Warning: Permanently added 'forge.test' to the list of known hosts.\nfatal: the farm is closed\n"},
        "silent": {"answer": ""},
        "no-cleaner": {"env": "awk() { return 3; }", "answer": "remote: \x1b[31mred\n"},  # an awk the cleaner refuses
    }
    if not WINDOWS:  # the receiving process itself killed inside the hook: Git for Windows gives the hook another parent pid
        cases["killed-half-way"] = {"hook": hook("", "kill -9 $PPID; sleep 1; exit 1")}
    try:
        got = run(r, "shapes", cases)
    finally:
        server.shutdown()
        server.server_close()
    only = lambda *keep: [w for w in ways if w not in keep]  # noqa: E731
    want = {
        "hook-gh006": (["The forge said: remote: " + HEAD6 + " " + CHECK, BY_HAND], only(BY_HAND)),
        "hook-gh013": (["The forge said: remote: error: GH013: Repository rule violations found for refs/heads/main. " + CHECK,
                        BY_HAND], only(BY_HAND)),
        "hook-push-protection": (["found for refs/heads/main. Push cannot contain secrets", BY_HAND], only(BY_HAND) + ["GITHUB", "—"]),
        "hook-unknown": ([OLD + ". The forge said: remote: The build farm is closed on Sundays"], ways),
        "hook-progress": ([OLD + ". The forge said: remote: The farm is closed"], ways + ["Resolving", "==="]),
        "forge-gh006": (["remote: " + HEAD6 + " " + CHECK, BY_HAND], only(BY_HAND)),
        "forge-gh013": (["GH013", CHECK, BY_HAND], only(BY_HAND)),
        "forge-status-only": (["Git said: ! HEAD:refs/heads/claims [remote rejected] (protected branch hook declined)", BY_HAND],
                              only(BY_HAND)),
        "atomic-second-ref": ([OLD + ". Git said: ! refs/uak/candidate:refs/heads/main [remote rejected] (the farm is closed)"], ways),
        "claims-protected": ([OTHER, "GH006"], only(OTHER) + ["the base is protected"]),
        "claims-status-only": ([OTHER], only(OTHER) + ["the base is protected"]),
        "base-longer-name": ([OTHER], only(OTHER) + ["the base is protected"]),
        "http-403": ([ACCOUNT, "Git said: fatal: unable to access '", "403"], only(ACCOUNT) + [word, "someone"]),
        "forge-403": ([ACCOUNT, "gh auth login", "The forge said: remote: Permission to org/repo.git denied to someone."], only(ACCOUNT)),
        "ssh-denied": ([ACCOUNT, "Git said: <…> Permission denied (publickey)."], only(ACCOUNT) + ["gh auth login"]),
        "no-host": (["Queue/base push failed: " + NETWORK, "Could not resolve host"], only(NETWORK) + ["rejected"]),
        "died-half-way": (["Queue/base push failed: " + NETWORK, "Git said: error: RPC failed; curl 56"], only(NETWORK) + ["rejected"]),
        "stale-info": (["the remote moved since it was read: run uak merge HACK-001 again", "(stale info)"], ways),
        "spanish": ([OLD + ". Git said: ! HEAD:refs/heads/claims [rechazado remoto] (el servidor está cerrado)"], ways),
        "hook-says-denied": ([OLD + ". The forge said: remote: scan: Permission denied, the scanner timed out"], ways),
        "ssh-first-visit": ([OLD + ". Git said: fatal: the farm is closed"], ways),
        "silent": ([OLD], ways + ["said"]),
        "no-cleaner": ([OLD], ways + ["said", "red"]),
        "killed-half-way": (["Queue/base push failed: " + NETWORK, "Git said: "], only(NETWORK)),
    }
    check(got, {k: v for k, v in want.items() if k in cases})
    for label in ("silent", "no-cleaner"):
        expect(got[label][1] == OLD, "%s: main's sentence alone: %r" % (label, got[label][1]))
    return "%d shapes" % len(cases)


def a_protected_base_names_the_way(r):
    pull = "Changes must be made through a pull request."
    review = "At least 1 approving review is required by reviewers with write access."
    refused = lambda *lines: hook(HEAD6 + "\n" + "".join("error: %s\n" % x for x in lines))  # noqa: E731
    cases = {
        # The two layouts of the first review: a check asked and nothing to read it from, and a base that takes no merge commit.
        "checks-not-readable": {"hook": refused(CHECK)},
        "linear-history": {"env": "RM_CI_REQ=build", "hook": refused(CHECK, "This branch must not contain merge commits.")},
        "checks-known": {"env": "RM_ENGINE_CHECKS=build", "hook": refused(CHECK)},
        "engine-ci": {"env": "RM_ENGINE=ci", "hook": refused(CHECK)},
        "train": {"env": "RM_ENGINE=ci ACTION=train_finalize", "hook": refused(CHECK)},
        "not-github": {"env": "REMOTE_URL=/srv/remote.git", "hook": refused(CHECK)},
        "gitlab": {"env": "REMOTE_URL=https://gitlab.com/org/repo.git",
                   "hook": hook("\nGitLab: You are not allowed to push code to protected branches on this project.\n")},
        "review-asked": {"hook": refused(CHECK, review)},
        "pull-request-asked": {"hook": refused(CHECK, pull)},
        "pull-request-known-checks": {"env": "RM_ENGINE_CHECKS=build", "hook": refused(pull)},
        "queue-asked": {"hook": refused(CHECK, "Changes must be made through the merge queue")},
        "nobody-may-push": {"hook": hook(GH013 + "Cannot update this protected ref.\n")},
    }
    got = run(r, "ways", cases)
    check(got, {k: ([BY_HAND], ["uak land", "Merge-Engine", "--admin", "force"]) for k in cases})
    for label, (_, _, _, d) in got.items():
        hint = (d / "hint").read_text(encoding="utf-8")
        expect(hint.count("HUMAN: ") == 1 and "uak land" not in hint and "on the forge, then record it: an agent runs bash "
               ".uak/bin/uak integrate HACK-001 when the merged commit has an approval; otherwise a human" in hint,
               "%s: the line after the reason says another way: %s" % (label, hint))
    # The whole merge, on a github.com remote that git reaches as a local bare repository.
    scratch = r.scratch / "whole"
    scratch.mkdir()
    g = gh_runner(scratch)
    g.package = r.package
    forge(g, "protected")
    f = fixture(g, "protected", "src/value.txt")
    tip = ship(f, g)
    target = f.remote / "hooks" / "pre-receive"
    target.parent.mkdir(exist_ok=True)
    target.write_text("#!/usr/bin/env bash\nwhile read -r a b ref; do\n  [ \"$ref\" != refs/heads/main ] || {\n"
                      "    printf 'error: GH006: Protected branch update failed for refs/heads/main.\\nerror: %s\\n' >&2; exit 1; }\n"
                      "done\n" % CHECK.replace('"', '\\"').replace("\\", ""), encoding="utf-8", newline="\n")
    os.chmod(str(target), 0o755)
    out = f.hack(0, "merge", "HACK-001", now=1000030, allowed=None)
    text = out.stdout + out.stderr
    line = "The forge said: remote: " + HEAD6 + " " + CHECK
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | " in text, "the merge goes to the human: " + text[-900:])
    queue, record = f.show("queue/HACK-001.md"), f.show("tasks/HACK-001.md")
    for where, body in (("the terminal", text), ("queue", queue), ("Next", record), ("messages", f.show("inbox/log.md"))):
        expect(line in body and BY_HAND in body, "%s lacks the forge's line or the way out: %s" % (where, body[-900:]))
    expect("State: HUMAN" in queue and "State: REVIEW" in record and "Owner: agent-1" in record, "claims: " + queue + record)
    expect("merge-lock.md" not in "\n".join(f.files("queue")), "the merge lock is released")
    expect(not merged(g, f), "the base did not move")
    # The way out, as it is said: the forge merges the pull request, then an agent records it.
    target.unlink()
    g.g(f.seed, "fetch", "origin")
    g.g(f.seed, "checkout", "-q", "-B", "page", "origin/main")
    g.g(f.seed, "merge", "-q", "--no-ff", "-m", "Merge pull request #1", tip)
    g.g(f.seed, "push", "origin", "HEAD:main")
    done = f.hack(0, "integrate", "HACK-001", now=1000040, allowed=None)
    expect(done.returncode == 0 and "State: INTEGRATED" in f.show("tasks/HACK-001.md"), "integrate records it: " + (done.stdout + done.stderr)[-900:])
    return "%d states and a whole merge" % len(cases)


def the_reason_is_cleaned(r):
    key = "gh" + "p_" + "aB3dE5fG7h" * 3 + "Zz90Qw"
    word = "s3cr" + "etword"
    cases = {
        "control": {"hook": hook(b"stop \x1b[31mred\x07 \xc2\x9b2J \xe2\x80\xae end\n")},
        "bad-utf8": {"hook": hook(b"caf\xc3\xa9 \xff\xfe closed\n")},
        "long": {"hook": hook("é" * 300 + "\n")},
        "exact": {"hook": hook("x" * 132 + "\n")},  # "remote: " and 132: the 140 characters whole
        "url": {"hook": hook("see https://bot:%s@forge.test/org/repo and ssh://%s@forge.test/x\n" % (word, word))},
        "url-at-the-cut": {"hook": hook("y" * 110 + " https://bot:%s@forge.test/org\n" % (word * 9))},
        "url-far": {"answer": "remote: see https://bot:%s@forge.test/x https://bot:%s@forge.test/y\n" % ("a" * 3940, word * 9)},
        "secret": {"hook": hook("no room for %s here\n" % key)},
        "secret-at-the-cut": {"hook": hook("y" * 118 + " " + key + "\n")},
        "secret-split": {"hook": hook(("no room for %s here\n" % (key[:12] + "\u200b" + key[12:])))},
        "format": {"hook": hook("100%% %s%n%d $(touch HACKED) `touch HACKED` \\033[31m \\n & ; done\n".replace("%%", "%"))},
        "marker": {"hook": hook("a|b (log: hidden) then (log:\n")},
        "many-lines": {"hook": hook("first line\rsecond line\nthird line\n")},
        "huge": {"answer": b"remote: " + b"\x01" * 400000 + b"\n"},
        "nul-byte": {"answer": b"remote: a\x00b\n"},  # never `nul` alone: Windows keeps that name for a device
        # A newer Git (seen with 2.56.1) writes the remote's control characters as ^G itself, colours apart: both by hand too.
        "control-in-a-value": {"hook": hook("see %s\x07%s now\n" % (key[4:18], key[18:32]))},
        "caret-in-a-value": {"answer": "remote: see %s^G%s now\n" % (key[4:18], key[18:32])},
        "caret-secret-split": {"answer": "remote: no room for %s^G%s here\n" % (key[:12], key[12:])},
    }
    got = run(r, "clean", cases)
    said = {}
    for label, (rc, reason, tries, d) in got.items():
        expect(rc == "3" and tries == 1 and reason.startswith(OLD + ". The forge"), "%s: %s %s %r" % (label, rc, tries, reason))
        expect(not re.search("[\x00-\x1f\x7f-\x9f\u200b\u202e]", reason), "%s: a control or hidden character: %r" % (label, reason))
        said[label] = reason[len(OLD) + 2:].replace("The forge said: ", "", 1)
        expect(len(said[label]) <= 141, "%s: %d characters: %r" % (label, len(said[label]), reason))
        expect(not list(d.rglob("HACKED")) and not (r.scratch / "HACKED").exists(), label + ": the text was run")
        for bad in (word, key[:8], "bot:"):
            expect(bad not in reason, "%s shows a credential: %r" % (label, reason))
    hidden = "The forge's line is not shown: it may hold a credential"
    if said["control"] == "remote: stop ?[31mred^G ?2J ? end":  # that newer Git
        said["control"] = "remote: stop ?[31mred? ?2J ? end"
    want = {
        "control": "remote: stop ?[31mred? ?2J ? end", "bad-utf8": "remote: café ?? closed",
        "long": "remote: " + "é" * 132 + "…", "exact": "remote: " + "x" * 132,
        "url": "remote: see <…> and <…>",
        "url-at-the-cut": "remote: " + "y" * 110 + " <…>", "url-far": "remote: see <…> <…>",
        "secret": hidden, "secret-at-the-cut": hidden, "secret-split": hidden,
        "format": "remote: 100% %s%n%d $(touch HACKED) 'touch HACKED' \\033[31m \\n & ; done",
        "marker": "remote: a/b (log hidden) then (log):", "many-lines": "remote: first line", "nul-byte": "remote: a?b",
        "huge": "remote: <…>", "control-in-a-value": "remote: see <…> now", "caret-in-a-value": "remote: see <…> now",
        "caret-secret-split": hidden,
    }
    bad = ["%s: %r, not %r" % (k, said[k], v) for k, v in want.items() if said[k] != v]
    expect(not bad, "\n  ".join(["wrong text"] + bad))
    return "%d texts" % len(cases)


def no_credential_is_shown(r):
    hexa, chars, b64 = "9f8e7d6c5b" * 4, "aB3dE5fG7hJ9kL1m" * 2, "Zm9v/YmFy+cXV4" * 3 + "Zg=="
    gone = "is not shown: it may hold a credential"
    shapes = [(t, "remote: see <…> now") for t in (
        "see https://h.test/x?%s={v} now" % n for n in ("access_token", "access-token", "private-token", "api-key", "oauth2_token",
                                                         "token[]", "sig", "a=b&private_token"))]
    shapes += [(t, "remote: see <…> now") for t in (
        "see https://h.test/x;token={v} now", "see https://h.test/x#access_token={v} now", "see https://h.test/x?a=1&amp;token={v} now",
        "see token%3D{v} now", "see token%3d{v} now", "see token={v} now", "see bot:{v}@h.test now", "see bot%3A{v}%40h.test now",
        "see https://bot:{v}@h.test/x now", "see to\u200bken={v} now")]
    shapes += [(t, gone) for t in (
        "sent Authorization: Bearer {v}", 'sent "Authorization": "Bearer {v}"', "sent Authorization : token {v}", "sent AUTHORIZATION: {v}",
        "sent Proxy-Authorization: Basic {v}", "a bearer {v}", "a basic {v}", "password: {v}", "PASSWORD:{v}", "the password is {v} here",
        "sent Author\u200bization: {v}", "{v} is the password of x",
        "sent Author^Gization: {v}", "sent Author^?ization: {v}", "sent ^Basic {v}")]
    values = [hexa] if WINDOWS else [hexa, chars, b64]
    rows = [(t.replace("{v}", v), want, v) for t, want in shapes for v in values]
    rows += [("password: x", gone, None), ("commit %s is refused" % hexa,
             "remote: commit <…> is refused", hexa)]
    rows += [("see %s now" % t, "remote: see <…> now", None) for t in (  # each mark alone, the value too short to tell
        "token=x", "bot:x@h.test", "https://h.test/?x", "token%3Dx", "token%3dx", "bot:x%40h.test")]
    # A value cut in two by a control character, as it comes and as a newer Git writes it (^G, ^?), a terminal's sequence too.
    rows += [("see %s%s%s now" % (chars[:14], cut, chars[14:28]), "remote: see <…> now", chars) for cut in (
        "\x07", "^G", "^@", "^_", "^[", "^?", "^G^H", "\x1b[31m", "\x1b[1;31m", "^[[2K", "^[[?25l")]
    rows += [("see ^%s now" % "A1b2C3d4E5f6G7h8J9k0", "remote: see <…> now", None),  # a `^` of the text's own hides nothing
             ("see bot:x^@h.test now", "remote: see <…> now", None), ("wait ^G for x^2 now", "remote: wait ^G for x^2 now", None)]
    # What a person needs stays readable: the wording of GitHub, GitLab, Gitea and Bitbucket, and hooks of a team.
    whole = [HEAD6, "error: " + CHECK, "- Changes must be made through a pull request.",
             "error: At least 1 approving review is required by reviewers with write access.", "error: 3 of 3 required status checks are expected.",
             '- Required status check "build (ubuntu-24.04, 3.12)" is expected.', "- Commits must have verified signatures.",
             "- This branch must not contain merge commits.", "- Cannot update this protected ref.", "- Cannot force-push to this branch",
             "- Changes must be made through the merge queue", "Permission to org/repo.git denied to someone.",
             "refusing to allow a Personal Access Token to create or update workflow .github/workflows/ci.yml without workflow scope",
             "personal access token without 'workflow' scope", "ERROR: The key you are authenticating with has been marked as read only: deploy key",
             "GitLab: You are not allowed to push code to protected branches on this project.", "Gitea: Not allowed to push to protected branch main",
             "Repository not found.", "remote hook NonFastForwardPushRejected ran", "Invalid username or password.", "error: File data/big.bin is 142.50 MB; this exceeds GitHub's file size limit "
             "of 100.00 MB", "HACK-001: the commit message needs a ticket (see docs/COMMITS.md, section 2.1)"]
    rows += [(t, "remote: " + t, None) for t in whole]
    rows += [("Review all repository rules at https://github.com/org/repo/rules?ref=refs%2Fheads%2Fmain",
              "remote: Review all repository rules at <…>", None)]
    got = shown(r, "shapes", [t for t, _, _ in rows])
    bad = ["%r\n    shows %r, not %r" % (t, g, want) for (t, want, v), g in zip(rows, got)
           if (g != want and not (len(want) > 140 and g == want[:140] + "…")) or (v and v[:8] in g)]
    expect(not bad, "\n  ".join(["%d of %d lines are wrong" % (len(bad), len(rows))] + bad))
    # A value of 20 to 60 letters and digits planted anywhere: neither it nor ten characters of it in a row.
    rnd, alnum = random.Random(459), "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    plain = ["push", "refused", "main:", "by", "rule", "(see", "docs/a.md)", "é", "'x'", "refs/heads/main.", "\t", "50%", "$(id)", "—"]
    texts, planted = [], []
    for k in range(40 if WINDOWS else 300):
        v = "".join(rnd.choice(alnum) for _ in range(rnd.randint(19, 59)))
        at = rnd.randint(0, len(v))
        v = v[:at] + rnd.choice("0123456789") + v[at:]
        put = v if k % 5 else v[:at] + ("\u200b", "^G", "\x1b[31m", "^[[0m")[k // 5 % 4] + v[at:]  # one in five is split by what nobody sees
        put = rnd.choice(["", "", "key/", "id:", "('", "https://h.test/", "a.b-", "é"]) + put + rnd.choice(["", "", ".", "')", "/z", "-end", ",é"])
        words = [rnd.choice(plain) for _ in range(rnd.randint(0, 40))]
        if k % 10 == 3:  # what is read of a long line ends inside the value, 10 to 19 characters of it, after a word not shown
            put, words = v, ["x=" + "b" * rnd.randint(3970, 3979)]
        words.insert(len(words) if k % 10 == 3 else rnd.randint(0, len(words)), put)
        texts.append(" ".join(words))
        planted.append(v)
    bad = []
    for t, v, g in zip(texts, planted, shown(r, "planted", texts)):
        seen = g.replace("?", "")
        if any(v[i:i + 10] in seen for i in range(len(v) - 9)):
            bad.append("%r\n    shows %r" % (t[-200:], g))
    expect(not bad, "\n  ".join(["%d of %d planted values are shown" % (len(bad), len(texts))] + bad[:5]))
    return "%d lines, %d planted values" % (len(rows), len(texts))


def a_refusal_is_not_a_race(r):
    words = "tag v1 already exists, fetch first (non-fast-forward): cannot lock ref, failed to update ref\n"
    # The remote's own race: the hook moves claims under the push, once (as test_tx_time_budget's stand-in writer does).
    mover = hook("", "[ ! -f \"$GIT_DIR/moved\" ] || exit 0\n: > \"$GIT_DIR/moved\"\nunset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY "
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES\nt=$(git rev-parse 'refs/heads/claims^{tree}')\nc=$(git commit-tree \"$t\" -p "
                 "refs/heads/claims -m rival)\ngit update-ref refs/heads/claims \"$c\"")
    cases = {
        "lost-twice": {"env": "RIVALS=2"},
        "lost-in-the-remote": {"hook": mover, "moves": True},
        "refused-with-its-words": {"hook": hook(words)},
        "refused-by-a-rule": {"answer": porcelain("push declined due to repository rule violations", GH013 + "Tag already exists")},
        "refused-by-protection": {"answer": porcelain("protected branch hook declined", GH006 + "error: non-fast-forward")},
    }
    if not WINDOWS:  # 80 clones: minutes there, and nothing of it depends on the system
        cases["always-lost"] = {"answer": "To x\n!\tHEAD:refs/heads/claims\t[rejected] (fetch first)\n"}
    got = run(r, "race", cases)
    for label, n in (("lost-twice", 3), ("lost-in-the-remote", 2)):
        rc, reason, tries, _ = got[label]
        expect(rc == "0" and tries == n, "%s: pushed again until it lands: status %s, %d pushes, %r" % (label, rc, tries, reason))
    rc, reason, tries, _ = got.get("always-lost", ("3", "Contention exceeded retries; try again", 80, None))
    expect((rc, reason, tries) == ("3", "Contention exceeded retries; try again", 80), "always lost: main's end: %s %r %d" % (rc, reason, tries))
    check(got, {"refused-with-its-words": ([OLD + ". The forge said: remote: tag v1 already exists"], ["Contention"]),
                "refused-by-a-rule": (["GH013", "the base is protected"], ["Contention"]),
                "refused-by-protection": (["GH006", BY_HAND], ["Contention"])})
    return "races tried again, refusals asked once"


TESTS = [the_forge_reason_is_kept, a_protected_base_names_the_way, the_reason_is_cleaned, no_credential_is_shown, a_refusal_is_not_a_race]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--only", default="", help="comma-separated test names")
    parser.add_argument("--jobs", type=int, default=1 if WINDOWS else 3, help="independent scenes at once")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-push-reason-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(r)
                return True, "PASS %s (%s, %.1fs)" % (test.__name__, note, time.monotonic() - started)
            except Failure as exc:
                return False, "FAIL %s: %s" % (test.__name__, str(exc)[:9000])

        # Each scene has folders, repositories and stand-ins under names of its own: they run three at a time.
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for ok, line in pool.map(one, [t for t in TESTS if not args.only or t.__name__ in args.only.split(",")]):
                failed += not ok
                print(line, flush=True)
    print("MERGE_PUSH_REASON_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
