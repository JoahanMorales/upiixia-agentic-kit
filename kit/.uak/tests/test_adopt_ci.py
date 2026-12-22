#!/usr/bin/env python3
"""UAK-338: in an adopted project the kit's CI workflow does not repeat the team's CI, and secrets already tracked are
listed (path, line, rule, never a value) before the first pull request.
  the_kits_workflow_is_unchanged_outside_the_region  the markers sit once each; the bytes outside them are the ones of main
                                                      (frozen sha256 of 2026-12-16, 0349420e1), so a plain install changes nothing
  the_adopted_workflow_runs_no_product_checks        no setup- action, no smoke-project; the four kit gates stay; one comment line
  existing_findings_are_listed_without_values        a committed key-shaped fixture: path, line, rule, exact exception command, no
                                                      value; the project's fsmonitor/filter never run; nothing in the project changes
  a_clean_history_lists_nothing                      no fixture: scan clean, empty list
  a_file_name_that_looks_like_a_key_is_not_shown     a tracked file NAMED like a key is counted, never written (path, exception)
  the_output_is_never_written_through_a_link         a dangling link, a link to a file, a linked parent, a missing parent: refused
  the_scan_never_leaves_the_machine                  a file://, ext::, http and ssh remote of the project: no marker, no connection
  the_scan_process_has_no_network_of_its_own         whatever secret-scan does, the process adopt_ci starts cannot fetch, ask or ssh
  each_state_of_the_scan_gets_a_true_sentence        could not scan / scanned and a tool listed nothing: never "clean"
  a_subfolder_of_another_repository_is_refused       the PARENT repository is not scanned and shown as ROOT's
The key-shaped value is built from pieces at run time. Run: python3 kit/.uak/tests/test_adopt_ci.py [--case NAME] [--package KIT]"""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from test_hack import resolve_binary

OUTSIDE_SHA = "2c70082f83e75aabfb844818f24c0c39a9f99b6f46c4f9943eb9a912cfebea4c"   # the file before the region
INSIDE_SHA = "e1ae745af452270c2eb60700799f87e290d36cd576a62b3586c3ba18b43f89bb"    # the region's lines, markers not counted
BEGIN = b"      # uak-region:begin product-checks\n"
END = b"      # uak-region:end product-checks\n"


def expect(ok, msg):
    if not ok:
        raise AssertionError(msg)


def key_value():
    return "AK" + "IA" + "IOSFODNN7" + "EXAMPLE"


def slack_value():
    return "xo" + "xb-" + "1234567890" + "-abcdefghij"


def git(root, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    return subprocess.run([resolve_binary("git"), "-C", str(root), *args], env=env, capture_output=True, text=True, check=True)


def project(base, name, fixtures):
    root = Path(base) / name
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("# team project\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("team rules\n", encoding="utf-8")
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text("name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
                                                    "    steps:\n      - run: npm test\n", encoding="utf-8")
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hook.chmod(0o755)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    for rel, text in fixtures.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if fixtures:
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fixtures")
    return root


def tree_state(root):
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.name != "index":
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run_script(pkg, root, out, env=None):
    r = subprocess.run([resolve_binary("bash"), str(pkg / ".uak/bin/lib/adopt_ci.sh"), str(root), str(out)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120, env=env)
    return r


def one_sentence(text):
    lines = [l for l in text.splitlines() if l.strip()]
    return len(lines) == 1 and lines[0].startswith("adopt_ci: ") and ".sh: line" not in lines[0]


def link(target, name):
    """A symbolic link, or None when this system does not let the test make one (Windows without the privilege)."""
    try:
        os.symlink(str(target), str(name))
        return True
    except (OSError, NotImplementedError, AttributeError):
        return False


def the_kits_workflow_is_unchanged_outside_the_region(pkg, tmp):
    data = (pkg / ".github/workflows/uak.yml").read_bytes().replace(b"\r\n", b"\n")   # a Windows checkout may hold CRLF
    expect(data.count(BEGIN) == 1 and data.count(END) == 1, "each marker must sit once, on its own line")
    b, e = data.index(BEGIN), data.index(END)
    expect(b < e and data.endswith(END), "begin comes first and the end marker closes the file")
    outside = data[:b] + data[e + len(END):]
    inside = data[b + len(BEGIN):e]
    expect(hashlib.sha256(outside).hexdigest() == OUTSIDE_SHA, "bytes outside the region differ from main's (if the kit's workflow changed on purpose: update OUTSIDE_SHA at the top of this "
           "test, a change that needs this test file in the editing task's Paths or an amend)")
    expect(hashlib.sha256(inside).hexdigest() == INSIDE_SHA, "the region's own lines differ from main's (if the kit's workflow changed on purpose: update INSIDE_SHA at the top of this "
           "test, a change that needs this test file in the editing task's Paths or an amend)")
    for name in ("Python toolchain (uv)", "Node toolchain", "Java toolchain", "Go toolchain", "Web dependencies", "Product smoke"):
        expect(("- name: " + name).encode() in inside, name + " is not inside the region")
    return "markers once, outside and inside frozen"


def the_adopted_workflow_runs_no_product_checks(pkg, tmp):
    root = project(tmp, "adopted", {})
    out = Path(tmp) / "adopted-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    expect(out.exists(), "no workflow was written")
    text = out.read_text(encoding="utf-8")
    expect("setup-" not in text, "a setup- action is left")
    expect("smoke-project" not in text and "Product smoke" not in text, "the product smoke is left")
    expect("uak-region" not in text, "a marker is left")
    for step in ("Secrets in tracked files", "No AI attribution lines", "Kit syntax", "Backlog graph"):
        expect("- name: " + step in text, step + " is gone")
    comments = [l for l in text.splitlines() if "team" in l and "CI runs the product checks" in l]
    expect(len(comments) == 1, "exactly one comment line about the team's CI: %r" % comments)
    again = run_script(pkg, root, out)
    expect(again.returncode == 2 and "never written over" in again.stderr, "an existing output is refused")
    expect(out.read_text(encoding="utf-8") == text, "the refusal left the file alone")
    return "no setup-, no smoke, gates kept"


def existing_findings_are_listed_without_values(pkg, tmp):
    key, slack = key_value(), slack_value()
    root = project(tmp, "findings", {"test/fixtures/aws.txt": "aws_key=%s\n" % key,
                                     "docs/slack.txt": "\n\nt=%s\n" % slack,
                                     "odd name.txt": "k=%s\n" % key})
    marker = Path(tmp) / "marker-ran"
    probe = Path(tmp) / "probe.sh"
    probe.write_text("#!/bin/sh\ntouch '%s'\n" % marker.as_posix(), encoding="utf-8")
    probe.chmod(0o755)
    (root / ".gitattributes").write_text("*.txt filter=probe diff=probe\n", encoding="utf-8")
    git(root, "add", ".gitattributes")
    git(root, "commit", "-q", "-m", "attrs")
    git(root, "config", "core.fsmonitor", probe.as_posix())
    git(root, "config", "filter.probe.clean", probe.as_posix())
    git(root, "config", "diff.probe.textconv", probe.as_posix())
    before = tree_state(root)
    out = Path(tmp) / "findings-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    lines = r.stdout.strip().splitlines()
    expect(len(lines) == 1, "one JSON line, got %d" % len(lines))
    data = json.loads(lines[0])
    expect("workflow" in data and "secrets" in data, "the JSON line lacks its keys: " + lines[0])
    expect(data["workflow"].replace("\\", "/").endswith(out.name) and Path(data["workflow"]).name == out.name,
           "the output path is shown whole: %r" % data["workflow"])
    expect(data["version"] == 1 and data["scan"] == "findings", lines[0])
    by = {s["path"]: s for s in data["secrets"]}
    aws = by.get("test/fixtures/aws.txt")
    expect(aws and aws["line"] == 1 and aws["rule"] == "SEC_CLOUD_ACCESS", "aws finding: %r" % data["secrets"])
    expect(aws["exception"] == 'bash .uak/bin/uak secret-exception TASK-ID --path test/fixtures/aws.txt --rule SEC_CLOUD_ACCESS '
                               '--reason "why it is a false positive"', aws["exception"])
    sl = by.get("docs/slack.txt")
    expect(sl and sl["line"] == 3 and sl["rule"] == "SEC_SLACK" and sl["exception"] is None, "slack has no exception: %r" % sl)
    expect(data["odd_names"] == 1 and "odd name.txt" not in r.stdout, "the odd name is counted, not shown")
    expect("rotated" in data["advice"] and "false positive" in data["advice"], "advice says rotate, not except")
    expect("secret-scan --tracked" in data["advice"] and "not shown" in data["advice"],
           "advice must say how to see the findings that are counted and not shown: " + data["advice"])
    expect(key not in r.stdout + r.stderr and slack not in r.stdout + r.stderr, "a value was printed")
    expect(not marker.exists(), "a filter, textconv or fsmonitor of the project ran")
    expect(tree_state(root) == before, "the project changed")
    expect(out.exists(), "the workflow was written as well")
    return "path, line, rule listed; no value; project untouched"


def a_clean_history_lists_nothing(pkg, tmp):
    root = project(tmp, "clean", {})
    out = Path(tmp) / "clean-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    data = json.loads(r.stdout.strip())
    expect(data.get("scan") == "clean" and data["secrets"] == [] and data["odd_names"] == 0, r.stdout)
    notgit = Path(tmp) / "plain"
    notgit.mkdir()
    r2 = run_script(pkg, notgit, Path(tmp) / "plain-uak.yml")
    expect(r2.returncode == 3 and json.loads(r2.stdout.strip() or "{}").get("scan") == "unverified", "a folder that is not a repository is unverified, not clean: " + r2.stdout)
    return "empty list; no repository is unverified"


def a_file_name_that_looks_like_a_key_is_not_shown(pkg, tmp):
    name = "gh" + "p_" + "A1b2C3d4E5" * 3 + "A1b2C3"   # 36 characters after its prefix
    expect(len(name) == 40, "the test's own name is 40 characters")
    root = project(tmp, "keyname", {"keys/%s.txt" % name: "aws_key=%s\n" % key_value(), "test/fixtures/aws.txt": "k=%s\n" % key_value()})
    out = Path(tmp) / "keyname-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    expect(name not in r.stdout and name not in r.stderr, "a value in a file name was printed: " + r.stdout[:300])
    expect(name[:12] not in r.stdout + r.stderr, "a part of the name was printed")
    data = json.loads(r.stdout.strip())
    paths = [s["path"] for s in data["secrets"]]
    expect(paths == ["test/fixtures/aws.txt"], "only the plain name is listed: %r" % paths)
    expect(data["odd_names"] == 1, "the key-like name is counted like an odd name: %r" % data["odd_names"])
    return "name counted, never shown"


def the_output_is_never_written_through_a_link(pkg, tmp):
    tmp = Path(tmp).resolve()
    root = project(tmp, "linkroot", {})
    made = 0
    # a dangling link as the output: it passes `[ ! -e ]`, and writing through it creates its target
    target = tmp / "target-not-made.yml"
    if link(target, tmp / "dangling.yml"):
        made += 1
        r = run_script(pkg, root, tmp / "dangling.yml")
        expect(r.returncode == 2, "a dangling link is refused (exit 2), got %d: %s" % (r.returncode, r.stdout + r.stderr))
        expect(not target.exists() and not target.is_symlink(), "the link's target was created")
        expect(one_sentence(r.stderr) and r.stdout == "" and "is a link" in r.stderr, "one sentence that says link, no JSON: %r %r" % (r.stderr, r.stdout))
    # a link to a file that exists
    keep = tmp / "keep.txt"
    keep.write_text("keep\n", encoding="utf-8")
    if link(keep, tmp / "tofile.yml"):
        made += 1
        r = run_script(pkg, root, tmp / "tofile.yml")
        expect(r.returncode == 2 and keep.read_text(encoding="utf-8") == "keep\n", "a link to a file is refused and the file kept")
    # a symlinked parent folder
    real = tmp / "real-dir"
    real.mkdir()
    if link(real, tmp / "linked-dir"):
        made += 1
        r = run_script(pkg, root, tmp / "linked-dir" / "uak.yml")
        expect(r.returncode == 2, "a linked parent is refused (exit 2), got %d: %s" % (r.returncode, r.stdout + r.stderr))
        expect(not (real / "uak.yml").exists(), "the output was written through the linked parent")
        expect(one_sentence(r.stderr), "one sentence: %r" % r.stderr)
    # a folder of the project that is a link out of it (a stranger's repository can hold one)
    if link(real, root / "outside-link"):
        made += 1
        r = run_script(pkg, root, root / "outside-link" / "uak.yml")
        expect(r.returncode == 2 and not (real / "uak.yml").exists(), "a link inside the project is not followed")
    # the project reached through a link is the caller's own way in: the output inside it is fine
    (root / "wf").mkdir()
    if link(root, tmp / "rootlink"):
        made += 1
        r = run_script(pkg, tmp / "rootlink", tmp / "rootlink" / "wf" / "uak.yml")
        expect(r.returncode == 0 and (root / "wf" / "uak.yml").exists(), "ROOT through a link, output inside it: %s" % (r.stdout + r.stderr))
    # a missing parent: a sentence, not a bash error line
    r = run_script(pkg, root, tmp / "no-such-folder" / "uak.yml")
    expect(r.returncode == 2 and one_sentence(r.stderr) and "does not exist" in r.stderr and "No such file" not in r.stderr and r.stdout == "",
           "a missing parent is a sentence: rc %d %r" % (r.returncode, r.stderr))
    expect(not (tmp / "no-such-folder").exists(), "the parent was made")
    # the file is created with noclobber: a link put there after the checks is not written through
    dang = tmp / "late-dangling.yml"
    late = tmp / "late-target.yml"
    if link(late, dang):
        made += 1
        src = Path(pkg) / ".github/workflows/uak.yml"
        r = subprocess.run([resolve_binary("bash"), "-c", '. "$1"; adopt_ci_workflow "$2" "$3"', "_",
                            str(pkg / ".uak/bin/lib/adopt_ci.sh"), str(src), str(dang)],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        expect(r.returncode != 0 and not late.exists(), "the workflow writer followed a link that appeared after the checks")
    return "%d link cases refused, nothing written through" % made if made else "no symbolic links here: parent and message cases only"


class Listener:
    """A port on 127.0.0.1 that counts who connects: an http or ssh fetch of the scan would show here."""
    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.count = 0
        self.stop = False
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop:
            try:
                c, _ = self.sock.accept()
                self.count += 1
                c.close()
            except (socket.timeout, OSError):
                pass

    def close(self):
        self.stop = True
        self.thread.join(5)
        self.sock.close()


def the_scan_never_leaves_the_machine(pkg, tmp):
    tmp = Path(tmp).resolve()
    marker = tmp / "net-marker"
    probe = tmp / "probe.sh"
    probe.write_text("#!/bin/sh\ntouch '%s'\nexit 1\n" % marker.as_posix(), encoding="utf-8")
    probe.chmod(0o755)
    root = project(tmp, "net", {"test/fixtures/aws.txt": "k=%s\n" % key_value()})
    blob = git(root, "rev-parse", "HEAD:test/fixtures/aws.txt").stdout.strip()
    # a remote whose claims branch already excepts the finding: a fetch would hide it
    bare = tmp / "remote.git"
    git(tmp, "init", "-q", "--bare", "-b", "claims", str(bare))
    seed = project(tmp, "seed", {})
    (seed / "DECISIONS.md").write_text("Secret-Exception: UAK-901|test/fixtures/aws.txt|SEC_CLOUD_ACCESS|%s|human|approved|1797000000\n" % blob,
                                      encoding="utf-8")
    git(seed, "add", "DECISIONS.md")
    git(seed, "commit", "-q", "-m", "decisions")
    git(seed, "push", "-q", str(bare), "HEAD:refs/heads/claims")
    listener = Listener()
    urls = {"file": "file://" + bare.as_posix(),
            "ext": "ext::touch %s x://" % marker.as_posix(),
            "http": "http://127.0.0.1:%d/x.git" % listener.port,
            "ssh": "ssh://nobody@127.0.0.1:%d/x.git" % listener.port}
    git(root, "config", "protocol.ext.allow", "always")
    git(root, "config", "core.sshCommand", probe.as_posix())
    # secret-scan fetches inside a fresh repository of its own, so what reaches it is the caller's environment and global config
    env = dict(os.environ, GIT_SSH_COMMAND=probe.as_posix(), GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="protocol.ext.allow",
               GIT_CONFIG_VALUE_0="always", GIT_CONFIG_KEY_1="protocol.file.allow", GIT_CONFIG_VALUE_1="always")
    slowest = 0.0
    bad = []
    try:
        for kind, url in urls.items():
            git(root, "config", "remote.origin.url", url)
            out = Path(tmp) / ("net-%s.yml" % kind)
            t0 = time.time()
            r = run_script(pkg, root, out, env=env)
            slowest = max(slowest, time.time() - t0)
            data = json.loads(r.stdout.strip() or "{}")
            if r.returncode != 0 or [x["path"] for x in data.get("secrets", [])] != ["test/fixtures/aws.txt"] or data.get("scan") != "findings":
                bad.append("%s: the finding is not listed as without the remote (rc %d): %s" % (kind, r.returncode, r.stdout[:120]))
            if marker.exists():
                bad.append("%s: a command of the project ran" % kind)
                marker.unlink()
            if listener.count:
                bad.append("%s: the scan connected to the network (%d times)" % (kind, listener.count))
                listener.count = 0
    finally:
        listener.close()
    expect(not bad, "; ".join(bad))
    expect(slowest < 60, "the scan waited %.0f s" % slowest)
    return "four remotes, no marker, no connection, same finding"


def the_scan_process_has_no_network_of_its_own(pkg, tmp):
    """secret-scan itself skips its fetch with --decisions; this holds the OTHER lines: a stand-in secret-scan, in a copy of the
    package, runs the fetches a scan could run, and the process adopt_ci starts must have no way to do any of them."""
    tmp = Path(tmp).resolve()
    copy = tmp / "pkg"
    (copy / ".github/workflows").mkdir(parents=True)
    shutil.copytree(pkg / ".uak/bin", copy / ".uak/bin")
    shutil.copy(pkg / ".github/workflows/uak.yml", copy / ".github/workflows/uak.yml")
    marker, args, prompt, seen = tmp / "ran", tmp / "args", tmp / "prompt", tmp / "seen"
    probe = tmp / "probe.sh"
    probe.write_text("#!/bin/sh\ntouch '%s'\nexit 1\n" % marker.as_posix(), encoding="utf-8")
    probe.chmod(0o755)
    askpass = tmp / "ask.sh"
    askpass.write_text("#!/bin/sh\ntouch '%s'\necho x\n" % prompt.as_posix(), encoding="utf-8")
    askpass.chmod(0o755)
    listener = Listener()
    stand_in = copy / ".uak/bin/secret-scan"
    stand_in.write_text("#!/usr/bin/env bash\nprintf '%%s\\n' \"$*\" > '%s'\n"
                        "git fetch -q 'ext::touch %s x://' refs/heads/claims < /dev/null\n"
                        "git fetch -q 'http://u@127.0.0.1:%d/x.git' refs/heads/claims < /dev/null\n"
                        "git fetch -q 'ssh://u@127.0.0.1:%d/x.git' refs/heads/claims < /dev/null\n"
                        "git fetch -q 'file://%s' refs/heads/claims < /dev/null\n"
                        "printf 'protocol=https\\nhost=example.invalid\\n\\n' | git credential fill > /dev/null 2>&1\n"
                        "printf '%%s|%%s|%%s|%%s|%%s|%%s|%%s\\n' \"$GIT_TERMINAL_PROMPT\" \"$GIT_ASKPASS\" \"$SSH_ASKPASS\" \"$GIT_SSH_COMMAND\" "
                        "\"$(git config --get protocol.allow)\" \"$(git config --get protocol.ext.allow)\" \"$(git config --get protocol.file.allow)\" > '%s'\n"
                        "printf 'SECRET_SCAN_PASS files=0 mode=tracked\\n'\n"
                        % (args.as_posix(), marker.as_posix(), listener.port, listener.port, (tmp / "pkg").as_posix(), seen.as_posix()), encoding="utf-8")
    root = project(tmp, "nonet", {})
    git(root, "config", "protocol.ext.allow", "always")
    git(root, "config", "protocol.file.allow", "always")
    git(root, "config", "core.sshCommand", probe.as_posix())
    env = dict(os.environ, GIT_SSH_COMMAND=probe.as_posix(), GIT_ASKPASS=askpass.as_posix(), SSH_ASKPASS=askpass.as_posix())
    try:
        r = run_script(copy, root, tmp / "nonet-uak.yml", env=env)
    finally:
        listener.close()
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    expect(args.exists() and "--tracked" in args.read_text(encoding="utf-8") and "--decisions" in args.read_text(encoding="utf-8"),
           "secret-scan is called with --decisions, so it never fetches the claims branch: %r" % (args.read_text(encoding="utf-8") if args.exists() else None))
    expect(seen.exists() and seen.read_text(encoding="utf-8").strip() == "0|true|true|false|never|never|never",
           "the environment of the scan process: %r" % (seen.read_text(encoding="utf-8") if seen.exists() else None))
    expect(not marker.exists(), "an ext:: command or an ssh command ran")
    expect(not prompt.exists(), "a password was asked for")
    expect(listener.count == 0, "the process connected to the network (%d times)" % listener.count)
    return "no transport, no prompt, no ssh from the process"


def each_state_of_the_scan_gets_a_true_sentence(pkg, tmp):
    tmp = Path(tmp).resolve()
    # 1. no repository: the scan could not run
    plain = tmp / "plain"
    plain.mkdir()
    r = run_script(pkg, plain, tmp / "plain-uak.yml")
    data = json.loads(r.stdout.strip() or "{}")
    expect(r.returncode == 3 and data.get("scan") == "unverified", "no repository: unverified, exit 3: %r" % r.stdout)
    expect("could not scan" in r.stderr and "nothing was checked" not in r.stderr and "clean" not in r.stderr,
           "the sentence says the scan could not run: %r" % r.stderr)
    # 2. the scan ran, a tool it runs failed and listed nothing
    stub = tmp / "stubs"
    stub.mkdir()
    gl = stub / "gitleaks"
    gl.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    gl.chmod(0o755)
    root = project(tmp, "toolfail", {})
    env = dict(os.environ, PATH=str(stub) + os.pathsep + os.environ["PATH"])
    r = run_script(pkg, root, tmp / "toolfail-uak.yml", env=env)
    data = json.loads(r.stdout.strip() or "{}")
    expect(data.get("scan") == "unlisted" and data.get("secrets") == [] and r.returncode == 3,
           "a tool failed with no list: scan unlisted, exit 3, not clean: rc %d %r" % (r.returncode, r.stdout))
    expect("secret-scan --tracked" in r.stderr and "nothing was checked" not in r.stderr and "clean" not in r.stderr
           and "ran" in r.stderr, "the sentence says the scan ran and a tool listed nothing, and what to run: %r" % r.stderr)
    return "unverified and unlisted say what happened"


def a_subfolder_of_another_repository_is_refused(pkg, tmp):
    tmp = Path(tmp).resolve()
    parent = project(tmp, "parentrepo", {"sub/inner.txt": "k=%s\n" % key_value(), "top.txt": "k=%s\n" % key_value()})
    out = Path(tmp) / "sub-uak.yml"
    r = run_script(pkg, parent / "sub", out)
    expect(r.returncode == 2 and r.stdout == "", "a subfolder of a repository is refused, nothing printed: rc %d %r" % (r.returncode, r.stdout))
    expect(one_sentence(r.stderr) and "subfolder" in r.stderr, "one sentence that says why: %r" % r.stderr)
    expect(not out.exists(), "nothing was written")
    ok = run_script(pkg, parent, Path(tmp) / "top-uak.yml")
    expect(ok.returncode == 0 and json.loads(ok.stdout.strip())["scan"] == "findings", "the repository's own top folder still works")
    return "refused with a sentence"


TESTS = [the_kits_workflow_is_unchanged_outside_the_region, the_adopted_workflow_runs_no_product_checks,
         existing_findings_are_listed_without_values, a_clean_history_lists_nothing,
         a_file_name_that_looks_like_a_key_is_not_shown, the_output_is_never_written_through_a_link,
         the_scan_never_leaves_the_machine, the_scan_process_has_no_network_of_its_own, each_state_of_the_scan_gets_a_true_sentence,
         a_subfolder_of_another_repository_is_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-adopt-ci-") as tmp:
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            sub = os.path.realpath(tempfile.mkdtemp(dir=tmp))  # macOS: /var is a link to /private/var, and adopt_ci refuses an OUTFILE whose folder goes through a link
            try:
                print("PASS %s (%s)" % (test.__name__, test(args.package.resolve(), sub)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("ADOPT_CI_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
