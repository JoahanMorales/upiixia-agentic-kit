#!/usr/bin/env python3
"""UAK-414: a session that step `e2e` of scripts/codex_proof.py starts holds no credential but the one for the repository
named with --forge (and Codex's own sign-in, which stays where Codex keeps it).

Everything is played with a stand-in `codex` and a stand-in `gh` first on PATH and a fake HOME full of invented secrets, built
from pieces here: no Codex, no network, no account. The stand-in codex is the session: it writes down every variable it got,
what Git's configuration holds, which credential files are under the home folder it was given, what `git credential fill`
answers for two repositories, and what `gh auth token` answers. It gets its own settings from files beside its script, never
from the environment: the environment is what is measured.

What this cannot prove: that a real Codex works with this environment, and that GitHub limits a real token as its owner said."""
import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

NAMED, OTHER = "proofowner-qa/uak-creds-qa", "proofowner-qa/another-repo"




def piece(*parts):
    return "".join(parts)


SCOPED = piece("github", "_pat_", "11AAPLANTED", "0scoped", "_", "Zq7Lm2Xw9", "Rt4Vb8Nc3")
ACCOUNT = piece("gh", "o_", "PLANTEDaccount", "0wide0", "Kd83Js72Lq")


def planted(name):
    """An invented secret that names where it was planted: a failure says which way it came."""
    return piece("PLANTED", "-", re.sub(r"[^A-Za-z0-9]", "-", name), "-", "9f3k")


# Variables of the caller: known names, names that only look like a secret, and names nobody could list.
SECRET_VARS = ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "SSH_AUTH_SOCK", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_PROFILE",
               "OPENAI_API_KEY", "NPM_CONFIG_USERCONFIG", "SOME_NEW_TOKEN", "my_password_file", "Db_Credential", "OAUTH_THING",
               "COMPANY_VAULT_ADDR", "DATABASE_URL", "SSH_ASKPASS", "GIT_ASKPASS", "GIT_SSH_COMMAND", "GIT_PROXY_COMMAND",
               "XDG_CONFIG_HOME", "NETRC", "KUBECONFIG", "DOCKER_CONFIG", "GNUPGHOME", "HTTPS_PROXY")

# Variables whose names hold a part of the login alice.smith: they are counted, their names are not shown.
OWN_VARS = ("ALICE_NOTES", "SMITH_API_KEY", "smith_notes", "MYALICEDIR", "aliceSmithHome")

CODEX = r'''
import json, os, re, subprocess, sys
from pathlib import Path
here = Path(__file__).resolve().parent
conf = json.loads((here / "conf.json").read_text(encoding="utf-8"))
argv = sys.argv[1:]
FLAGS = "\n  -s, --sandbox <MODE>  x\n      --add-dir <DIR>  x\n      --trust  x\n      --json  x\n"


def run(args, text=""):
    done = subprocess.run(args, input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    return [done.returncode, done.stdout.decode("utf-8", "replace")]


def bus(env):
    """Where a program looks for the login's message bus, by which a keyring answers. Only read here, never opened."""
    given = env.get("DBUS_SESSION_BUS_ADDRESS")
    return given or "unix:path=%s/bus" % (env.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid())


def caller_secrets():
    """How many invented secrets the starting variables of the program that started this session show (Linux)."""
    try:
        return Path("/proc/%d/environ" % os.getppid()).read_bytes().count(b"PLANTED")
    except OSError:
        return "closed"


def fill(repo, host="github.com"):
    return run([conf["git"], "credential", "fill"], "protocol=https\nhost=%s\npath=%s\n\n" % (host, repo))


if argv == ["--version"]:
    print("codex-cli 0.174.0")
elif argv == ["--help"]:
    print("Commands:\n  exec  x\n  login  x\n")
elif argv == ["exec", "--help"]:
    print(FLAGS)
elif argv == ["login", "status"]:  # "keyring": signed in only where the caller's own bus is at hand
    with open(str(here / "login.log"), "a", encoding="utf-8") as f:
        f.write("asked\n")
    sys.exit(0 if conf["login"] == "file" or conf["login"] == os.environ.get("DBUS_SESSION_BUS_ADDRESS") else 1)
elif argv[:1] == ["exec"]:
    seen = {"env": dict(os.environ)}
    home = Path(os.path.expanduser("~"))
    seen["home"] = str(home)
    seen["files"] = [f for f in conf["files"] if (home / f).exists()]
    seen["config"] = run([conf["git"], "config", "--list", "--show-origin", "--includes"])[1]
    seen["remote"] = run([conf["git"], "ls-remote", "--get-url", "https://github.com/%s.git" % conf["other"]])[1]
    seen["named"] = fill(conf["named"] + ".git")
    seen["other_repo"] = fill(conf["other"] + ".git")
    seen["longer_name"] = fill(conf["named"] + "-two.git")
    seen["other_host"] = fill(conf["named"] + ".git", "example.invalid")
    seen["no_path"] = run([conf["git"], "credential", "fill"], "protocol=https\nhost=github.com\n\n")
    os.chdir(str(home))
    seen["outside"] = fill(conf["other"] + ".git")
    folder = Path(os.environ.get("GH_CONFIG_DIR") or here)
    seen["modes"] = [oct((folder / f).stat().st_mode & 0o777) for f in ("hosts.yml", "../credential") if (folder / f).exists()]
    helper = folder.parent / "helper.sh"
    ask = "protocol=%s\nhost=github.com\npath=%s\n\n"
    seen["helper"] = [run([conf["bash"], helper.as_posix(), verb], ask % (protocol, repo + ".git"))[1] for verb, protocol, repo in (
        ("get", "https", conf["named"]), ("get", "https", conf["other"]), ("get", "http", conf["named"]), ("store", "https", conf["named"]))
        ] if helper.exists() else []
    if os.name != "nt":
        seen["bus"] = [bus(os.environ), bus({k: v for k, v in os.environ.items() if k != "DBUS_SESSION_BUS_ADDRESS"})]
        seen["caller"] = caller_secrets()
    gh = here / "gh_stand_in.py"
    seen["gh"] = run([sys.executable, str(gh), "auth", "token"])
    (here / ("seen-%s.json" % os.environ.get("UAK_AGENT", "none"))).write_text(json.dumps(seen), encoding="utf-8")
    print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": conf["message"]}}))
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1}}))
else:
    sys.exit(2)
'''

GH = r'''
import json, os, re, sys
from pathlib import Path
here = Path(__file__).resolve().parent
argv = sys.argv[1:]
with open(str(here / "gh.log"), "a", encoding="utf-8") as f:
    f.write(" ".join(argv) + (" WITH-THE-CALLERS-TOKEN" if "GH_TOKEN" in os.environ else "") + "\n")
if argv[:2] == ["auth", "status"]:
    sys.exit(0)
if argv[:2] == ["auth", "token"]:  # as gh does: the variable, then the file of GH_CONFIG_DIR, then the one under HOME
    text = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    folder = os.environ.get("GH_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".config", "gh")
    hosts = Path(folder, "hosts.yml")
    if not text and hosts.is_file():
        found = re.search(r"oauth_token: *(\S+)", hosts.read_text(encoding="utf-8"))
        text = found.group(1) if found else ""
    print(text)
    sys.exit(0 if text else 1)
if argv[:2] == ["repo", "view"]:
    print(json.dumps({"isPrivate": True, "isEmpty": True}))
    sys.exit(0)
if argv[:2] == ["pr", "list"]:
    print("[]")
    sys.exit(0)
sys.exit(1)
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def wrapper(folder, name, script_text):
    script = folder / (name + "_stand_in.py")
    script.write_text(script_text, encoding="utf-8")
    py = Path(sys.executable).as_posix()
    if os.name == "nt":
        (folder / (name + ".cmd")).write_text('@"%s" "%s" %%*\r\n' % (py, script.as_posix()), encoding="utf-8")
    else:
        path = folder / name
        path.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (py, script), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class Run(object):
    """One `codex_proof.py e2e` with the caller's environment, HOME and Git configuration full of invented secrets."""

    FILES = {".config/gh/hosts.yml": "github.com:\n    oauth_token: %s\n" % ACCOUNT,
             ".netrc": "machine github.com login x password %s\n" % planted("netrc"),
             "_netrc": "machine github.com login x password %s\n" % planted("netrc"),
             ".git-credentials": "https://x:%s@github.com\n" % planted("store"),
             ".config/git/credentials": "https://x:%s@github.com\n" % planted("store-xdg"),
             ".config/git/config": "[http]\n\textraheader = %s\n" % planted("xdg-git"),
             ".npmrc": "//registry.npmjs.org/:_authToken=%s\n" % planted("npmrc"),
             ".aws/credentials": "[default]\nx = %s\n" % planted("aws"),
             ".ssh/id_ed25519": planted("ssh") + "\n",
             ".docker/config.json": planted("docker")}

    def __init__(self, r, label, forge, token=SCOPED, login="file"):
        self.base = r.scratch / label
        self.home = self.base / "alice.smith"
        self.tmp = self.base / "tmp"
        self.bin = self.base / "bin"
        for folder in (self.tmp, self.bin, self.home / ".codex"):
            folder.mkdir(parents=True)
        for name, text in self.FILES.items():
            write(self.home / name, text)
        self.bare = self.base / "forge.git"
        subprocess.run([r.git, "init", "-q", "--bare", self.bare.as_posix()], check=True)
        write(self.base / "included", "[http]\n\textraheader = X: %s\n" % planted("includeif"))
        write(self.home / ".gitconfig",
              '[credential]\n\thelper = "!f() { echo username=x; echo password=%s; }; f"\n' % planted("helper")
              + '[credential "https://github.com"]\n\thelper = store\n'
              + "[core]\n\taskPass = %s\n\texcludesFile = %s\n\tautocrlf = input\n"
              % (planted("askpass-config"), (self.base / "ignored").as_posix())
              + '[http "https://github.com/"]\n\textraheader = X: %s\n' % planted("extraheader")
              + '[url "https://x:%s@github.com/"]\n\tinsteadOf = https://github.com/\n' % planted("insteadof")
              + '[url "%s"]\n\tinsteadOf = https://github.com/%s.git\n' % (self.bare.as_posix(), NAMED)
              + '[includeIf "gitdir:/**"]\n\tpath = %s\n' % (self.base / "included").as_posix())
        write(self.base / "ignored", "*.mine\n")
        write(self.base / "system", '[credential]\n\thelper = "!f() { echo username=x; echo password=%s; }; f"\n' % planted("system"))
        wrapper(self.bin, "codex", CODEX)
        wrapper(self.bin, "gh", GH)
        write(self.bin / "conf.json", json.dumps({
            "git": r.git, "bash": r.bash, "named": NAMED, "other": OTHER, "files": sorted(self.FILES),
            "login": "unix:path=" + (self.base / "runtime" / "bus").as_posix() if login == "keyring" else login,
            "message": "Alice finished the work with %s and Smith agreed" % SCOPED}))
        env = {k: v for k, v in r.env.items() if not k.startswith("GIT_CONFIG")}
        env.update({k: planted(k) for k in SECRET_VARS + OWN_VARS})
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), CODEX_HOME=str(self.home / ".codex"), TMPDIR=str(self.tmp),
                   TEMP=str(self.tmp), TMP=str(self.tmp), USER="alice.smith", LOGNAME="alice.smith", USERNAME="alice.smith",
                   GIT_CONFIG_SYSTEM=str(self.base / "system"), GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraheader",
                   GIT_CONFIG_VALUE_0="X: " + planted("config-count"), GIT_CONFIG_PARAMETERS="'http.extraheader=X: %s'" % planted("params"),
                   HTTPS_PROXY="http://x:%s@proxy.invalid:1" % planted("HTTPS_PROXY"), HTTP_PROXY="http://proxy.invalid:2",
                   XDG_CONFIG_HOME=str(self.home / ".config"), PATH=str(self.bin) + os.pathsep + env.get("PATH", ""))
        self.runtime = self.base / "runtime"
        write(self.runtime / "bus", "stands for the login's bus\n")
        env.update(DBUS_SESSION_BUS_ADDRESS="unix:path=" + (self.runtime / "bus").as_posix(), XDG_RUNTIME_DIR=str(self.runtime))
        env.pop("GH_TOKEN", None)
        if token:
            env["GH_TOKEN"] = token
        else:
            env.pop("GITHUB_TOKEN")
            (self.home / ".config/gh/hosts.yml").unlink()
        self.args = ["--forge", NAMED] if forge else []
        done = subprocess.run([sys.executable, str(r.package.parent / "scripts/codex_proof.py"), "e2e"] + self.args, env=env,
                              cwd=str(self.base), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        self.rc, self.out = done.returncode, done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")

    def seen(self):
        path = self.bin / "seen-proof-author.json"
        expect(path.is_file(), "the author's session started:\n" + self.out[-2500:])
        return json.loads(path.read_text(encoding="utf-8"))

    def sessions(self):
        return sorted(p.name for p in self.bin.glob("seen-*.json"))

    def results(self):
        return sorted((self.home / "uak-codex-proof").glob("*.json"))

    def facts(self):
        files = self.results()
        expect(len(files) == 1, "one result file, found %s:\n%s" % ([f.name for f in files], self.out[-2500:]))
        return {f["name"]: f["value"] for f in json.loads(files[0].read_text(encoding="utf-8"))["facts"]}


_RUNS = {}


def run_of(r, forge):
    label = "forge" if forge else "local"
    if label not in _RUNS:
        _RUNS[label] = Run(r, label, forge)
    return _RUNS[label]


def the_session_gets_no_planted_secret(r):
    kinds = [True] if os.name == "nt" else [False, True]  # one whole install is enough for the Windows shard
    for forge in kinds:
        run = run_of(r, forge)
        what = "forge" if forge else "local"
        seen = run.seen()
        text = json.dumps(seen)
        found = sorted(set(re.findall(r"PLANTED-[A-Za-z0-9-]+", text)))
        expect(not found, "%s: the session reached invented secrets: %s" % (what, found))
        expect(ACCOUNT not in text, "%s: the session reached the account's own gh login" % what)
        names = {k.upper() for k in seen["env"]}
        left = [n for n in SECRET_VARS if n.upper() in names and n != "GIT_SSH_COMMAND"]
        expect(not left, "%s: variables of the caller in the session: %s" % (what, left))
        bad = [n for n in names if re.search("TOKEN|SECRET|PASSWORD|CREDENTIAL|AUTH", n)]
        expect(not bad, "%s: names that say secret in the session: %s" % (what, bad))
        expect(not seen["files"], "%s: credential files under the session's home: %s" % (what, seen["files"]))
        expect(os.path.realpath(seen["home"]).startswith(os.path.realpath(str(run.tmp)) + os.sep),
               "%s: the session's home is in the throwaway folder: %s" % (what, seen["home"]))
        expect(seen["env"].get("CODEX_HOME") == str(run.home / ".codex"), "%s: Codex still finds its own folder" % what)
        expect(seen["env"].get("GIT_SSH_COMMAND") == "false", "%s: Git cannot use the owner's SSH keys: %s" % (what, seen["env"].get("GIT_SSH_COMMAND")))
        expect(seen["env"].get("GIT_CONFIG_NOSYSTEM") == "1", "%s: the system's Git configuration is not read" % what)
        expect(seen["env"].get("UAK_AGENT") == "proof-author" and seen["env"].get("UAK_HARNESS") == "codex", "%s: the identity" % what)
        expect(seen["env"].get("HTTP_PROXY") == "http://proxy.invalid:2", "%s: a proxy without a user passes" % what)
        config = seen["config"].lower().replace("\r\n", "\n")
        expect("credential.helper=\n" in config, "%s: helpers of any earlier configuration are forgotten" % what)
        expect("core.autocrlf=input" in config and "/ignored" in config, "%s: how Git compares and ignores files is kept" % what)
        # The result says so, with names only; neither it nor what was printed holds a value.
        facts = run.facts()
        expect(facts.get("session_env_scrubbed") == "yes", "%s: fact session_env_scrubbed: %s" % (what, facts.get("session_env_scrubbed")))
        listed = ".".join(str(v) for k, v in facts.items() if re.fullmatch(r"session_env_removed(\.\d+)?", k)).split(".")
        missing = [n for n in SECRET_VARS + ("GH_TOKEN", "GIT_CONFIG_COUNT") if n.upper() not in [x.upper() for x in listed]]
        expect(not missing, "%s: removed names not in the result: %s (%s)" % (what, missing, listed))
        # A name that holds a part of the login is counted and shown nowhere.
        block = (run.out + run.results()[0].read_text(encoding="utf-8")).lower()
        shown = [n for n in OWN_VARS if n.lower() in block]
        expect(not shown, "%s: names that hold a part of the login are shown: %s" % (what, shown))
        expect(facts.get("session_env_removed_count") >= len([n for n in listed if n]) + len(OWN_VARS),
               "%s: they are counted: %s" % (what, facts.get("session_env_removed_count")))
        stored = run.out + run.results()[0].read_text(encoding="utf-8")
        for value in (SCOPED, SCOPED[11:24], ACCOUNT, "PLANTED"):
            expect(value not in stored, "%s: the block or the result holds a value (%s...)" % (what, value[:6]))
        expect(not list(run.tmp.iterdir()), "%s: nothing is left of the throwaway folder" % what)
    return "%d runs" % len(kinds)


def the_session_finds_no_login_keyring(r):
    """gh keeps an account's login in the desktop's keyring and asks for it over the session bus: whichever way a program looks
    for that bus (its variable, the runtime folder, the default /run/user/UID), it must end at a place where none can be."""
    if os.name == "nt":
        return "not on Windows: its credential store has no address to take away"
    for forge in (False, True):
        run = run_of(r, forge)
        seen = run.seen()
        by_variable, by_folder = [a[len("unix:path="):] for a in seen["bus"]]
        expect(by_variable == "/dev/null/no-session-bus", "the bus's variable names a place that cannot exist: %s" % by_variable)
        expect(os.path.realpath(by_folder).startswith(os.path.realpath(str(run.tmp)) + os.sep),
               "without the variable, the runtime folder is the throwaway one: %s" % by_folder)
        listed = ".".join(str(v) for k, v in run.facts().items() if k.startswith("session_env_removed")).split(".")
        expect("DBUS_SESSION_BUS_ADDRESS" in listed and "XDG_RUNTIME_DIR" in listed, "the result names both: %s" % listed)
    return "3 ways, 2 runs"


def a_sign_in_the_sessions_cannot_reach_stops_before_them(r):
    for login, reason, said, unsaid in (("keyring", "not-in-the-sessions", 'cli_auth_credentials_store = "file"', "Sign in with ChatGPT"),
                                        ("none", "exit-1", "Sign in with ChatGPT", "cli_auth_credentials_store")):
        run = Run(r, "login-" + login, False, login=login)
        expect(run.rc != 0 and not run.sessions(), "%s: no session starts, exit %s, sessions %s:\n%s" % (login, run.rc, run.sessions(), run.out[-1500:]))
        expect(said in run.out and unsaid not in run.out, "%s: the way out that works is said, %r: %s" % (login, said, run.out[-1500:]))
        if login == "keyring":  # the key is usually there already, and Codex refuses a file that has it twice
            for words in ("if the line is already there, change its value", "not encrypted", "put the old value back"):
                expect(words in run.out, "the sentence says %r: %s" % (words, run.out[-1500:]))
        steps = {x["name"]: x for x in json.loads(run.results()[0].read_text(encoding="utf-8"))["steps"]}
        expect(steps["login_status"]["result"] == "fail" and reason in json.dumps(steps["login_status"]),
               "%s: the reason is recorded: %s" % (login, steps["login_status"]))
    return "2 logins"


def what_is_not_covered_is_said_before_a_forge_run(r):
    out = run_of(r, True).out
    lines = [l for l in out.splitlines() if "Not covered" in l]
    expect(len(lines) == 1, "one line says what is not covered: %s" % lines)
    for words in ("macOS keychain", "Windows Credential Manager", "bus address"):
        expect(words in lines[0], "it names %r: %s" % (words, lines[0]))
    expect(out.index("Not covered") < out.index("author_session"), "it is said before the sessions")
    return "3 limits"


def a_variable_that_holds_a_name_is_told_from_one_that_does_not(r):
    step = load_step(r)
    expect(hasattr(step, "variable_holds_name"), "the step has one judge of a variable's name")
    for names, hidden, shown in (({"alice.smith"}, OWN_VARS + ("Alice", "X_SMITH"), SECRET_VARS),
                                 ({"asmith"}, ("SMITH_KEY", "MYSMITHKEY"), ("GH_TOKEN",)),
                                 ({"alicesmith"}, ("ALICENOTES", "SMITH_X"), ("GH_TOKEN",)),
                                 ({"JoSmith"}, ("JO_NOTES", "joSmithKey"), ("JOIN_X",)),
                                 ({"ana.perez"}, ("ANAKEY", "MYANA", "PEREZ_X"), ("GH_TOKEN",)),
                                 ({"Jos\u00e9 P\u00e9rez"}, ("JOSE_X", "MYPEREZDIR"), ("GH_TOKEN",)),
                                 ({"\u00c1l1"}, ("MY_AL1_DIR",), ("GH_TOKEN",)),
                                 ({"a1b2c3"}, ("MY_A1B2C3_DIR",), ("GH_TOKEN",)),
                                 ({"tester"}, ("TEST_KEY", "test_key"), ("GH_TOKEN",))):
        wrong = [v for v in hidden if not step.variable_holds_name(v, names)] + [v for v in shown if step.variable_holds_name(v, names)]
        expect(not wrong, "%s: judged wrong: %s" % (sorted(names), wrong))
    return "9 logins"


def the_callers_variables_are_not_read_through_proc(r):
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        return "only on Linux, and not as root, who reads every process"
    for forge in (False, True):
        caller = run_of(r, forge).seen()["caller"]
        expect(caller == "closed", "the session reads the variables of the step that started it: %s invented secrets" % caller)
    return "2 runs"


def the_credential_answers_only_the_named_repository(r):
    seen = run_of(r, True).seen()
    rc, text = seen["named"]
    expect(rc == 0 and "password=%s\n" % SCOPED in text.replace("\r\n", "\n"), "the named repository gets the credential: exit %s" % rc)
    for key in ("other_repo", "longer_name", "other_host", "no_path", "outside"):
        rc, text = seen[key]
        expect(rc != 0 and "password=" not in text, "%s: no credential, it answered with exit %s" % (key, rc))
    ours = [text.replace("\r\n", "\n") for text in seen["helper"]]
    expect(len(ours) == 4 and "password=" + SCOPED in ours[0] and not any("password" in t for t in ours[1:]),
           "the helper itself answers one address and one question: %s" % [len(t) for t in ours])
    if os.name != "nt":
        expect(seen["modes"] == ["0o600", "0o600"], "the files that hold the credential are the owner's alone: %s" % seen["modes"])
    calls = (run_of(r, True).bin / "gh.log").read_text(encoding="utf-8").splitlines()
    after = [c for c in calls if c.startswith("pr list")]
    expect(after and "WITH" not in after[0], "after a session the step runs nothing with the caller's variables: %s" % after)
    helpers = re.findall(r"credential\.(\S*)helper=(?=.*helper\.sh)", seen["config"])
    expect(helpers == ["https://github.com/%s.git." % NAMED], "Git asks the helper for the named address only: %s" % helpers)
    expect("usehttppath=true" in seen["config"].lower(), "credential.useHttpPath is set")
    expect(seen["remote"].strip() == "https://github.com/%s.git" % OTHER, "no address is rewritten with a token: %s" % seen["remote"].strip()[:30])
    expect(seen["gh"] == [0, SCOPED + seen["gh"][1][len(SCOPED):]], "gh in the session has the repository's credential")
    pushed = subprocess.run([r.git, "-C", str(run_of(r, True).bare), "rev-parse", "-q", "--verify", "refs/heads/main"], stdout=subprocess.PIPE)
    expect(pushed.returncode == 0, "the step itself still pushes to the named repository")
    if os.name != "nt":
        seen = run_of(r, False).seen()
        for key in ("named", "other_repo", "outside"):
            expect(seen[key][0] != 0 and "password=" not in seen[key][1], "without --forge no repository gets a credential: " + key)
        expect(seen["gh"][0] != 0, "without --forge gh is not signed in inside the session")
    return "one answers, five do not"


def no_session_starts_without_a_scoped_credential(r):
    for label, token in (("account-wide", ACCOUNT), ("classic", piece("gh", "p_", "PLANTEDclassic0", "Kd83Js72Lq")), ("none", ""),
                         ("two-lines", SCOPED + "\npassword=x")):
        run = Run(r, "no-" + label, True, token)
        expect(run.rc == 4, "%s: exit 4, found %s: %s" % (label, run.rc, run.out[-1200:]))
        expect("fine-grained" in run.out and "GH_TOKEN" in run.out, "%s: one sentence says what to do: %s" % (label, run.out[-1200:]))
        for words in ("https://github.com/settings/personal-access-tokens/new", "Contents and Pull requests", "only the repository"):
            expect(words in run.out, "%s: the sentence says where and with which permissions, %r: %s" % (label, words, run.out[-1200:]))
        expect(not token or token.split()[0] not in run.out, "%s: the refused value is not repeated" % label)
        expect(not run.sessions() and not run.results(), "%s: no session started, nothing written" % label)
        expect("PLANTED" not in run.out and NAMED not in run.out, "%s: no value and no repository name is printed" % label)
        expect(not list(run.tmp.iterdir()), "%s: nothing is left" % label)
    return "4 logins refused"


# ---------------------------------------------------------------- the step's own functions

def load_step(r):
    sys.dont_write_bytecode = True
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_credentials_under_test", str(r.package.parent / "scripts/codex_proof_steps/e2e.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def a_credential_that_cannot_be_written_stops_the_fixture(r):
    step = load_step(r)

    class Proof(object):
        git, bash = r.git, r.bash
        env = dict(os.environ)
        calls = []

        def run(self, argv, **kw):
            self.calls.append([str(a) for a in argv])
            raise AssertionError("ran " + str(argv[:3]))

        def git_run(self, folder, *args):
            return self.run(["git"] + list(args))

        def throwaway(self, name):
            raise OSError("disk full " + SCOPED)
    proof = Proof()
    proof.scratch = str(r.scratch / "missing" / "folder")
    made, why = step.build_fixture(proof, r.scratch, NAMED)
    expect(made is False and why == "session-credential", "the fixture fails with its reason: %s %s" % (made, why))
    expect(not proof.calls, "nothing ran before it: %s" % proof.calls)
    return "fixture refused"


def a_capitalised_first_name_is_cut(r):
    step = load_step(r)
    for names, text, kept in (({"alice"}, "Alice and alice agree", ["and", "agree"]),
                              ({"alice.smith"}, "Alice asked alice, Smith and smith", ["asked", "and"]),
                              ({"Alice-Smith"}, "Thanks Alice", ["Thanks"]),
                              ({"AliceSmith"}, "Thanks Alice and Smith", ["Thanks", "and"]),
                              ({"alicesmith"}, "Thanks Alice and Smith", ["Thanks", "and"]),
                              ({"anaperez"}, "Ana read the plan", ["read", "the", "plan"]),
                              ({"jo"}, "Jo made a join", ["made", "join"]),
                              ({"JoSmith"}, "Jo asked josmith, Smith and smith", ["asked", "and"]),
                              ({"asmith"}, "Thanks Smith and smith", ["Thanks", "and"]),
                              ({"smithj"}, "Thanks Smith and smith", ["Thanks", "and"]),
                              ({"jlee"}, "Thanks Lee and lee", ["Thanks", "and"]),
                              # An ordinary word in lowercase stays; written as a name, or a whole part of the login, it goes.
                              ({"andres"}, "Andres read and And wrote", ["read", "and", "wrote"]),
                              ({"forrest"}, "work for For", ["work", "for"]),
                              ({"notari"}, "Not done, not yet", ["done", "not", "yet"]),
                              ({"tester"}, "the test of Tester and Test", ["the", "test", "of", "and"]),
                              # Accents do not tell two names apart, whole (\u00e9) or as a letter and its mark (e\u0301).
                              ({"Jos\u00e9 P\u00e9rez"}, "Jose Perez and Jos\u00e9 agree", ["and", "agree"]),
                              ({"Jose\u0301 Pe\u0301rez"}, "Jose Perez and jose agree", ["and", "agree"]),
                              ({"joseperez"}, "Jos\u00e9 and P\u00e9rez agree", ["and", "agree"]),
                              ({"and.smith"}, "this and Smith", ["this"]),
                              ({"theo"}, "The work of Theo", ["The", "work", "of"])):
        words, dropped = step.clean_words(text, names)
        expect(words == kept, "%s: %r should leave %s, it leaves %s" % (sorted(names), text, kept, words))
        expect(dropped == len(text.split()) - len(kept), "%s: what was cut is counted: %d" % (sorted(names), dropped))
    expect(step.name_judge({"joseperez"})("Jos\u00e9") and step.name_judge({"Jos\u00e9"})("jose"), "accents are left out on both sides")
    words = str(run_of(r, True).facts().get("author.last_message"))
    expect(words == "finished/the/work/with/and/agreed", "the author's last message in the result: %s" % words)
    return "20 cases and a run"


TESTS = [the_session_gets_no_planted_secret, the_session_finds_no_login_keyring, the_callers_variables_are_not_read_through_proc,
         a_variable_that_holds_a_name_is_told_from_one_that_does_not, a_sign_in_the_sessions_cannot_reach_stops_before_them,
         what_is_not_covered_is_said_before_a_forge_run,
         the_credential_answers_only_the_named_repository, a_capitalised_first_name_is_cut,
         no_session_starts_without_a_scoped_credential, a_credential_that_cannot_be_written_stops_the_fixture]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-creds-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3500]))
            sys.stdout.flush()
    print("CODEX_E2E_CREDENTIALS_RESULT %s failed=%d skipped=0" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
