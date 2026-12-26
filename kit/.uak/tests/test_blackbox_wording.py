#!/usr/bin/env python3
"""UAK-471: no text of the kit calls the black box anonymous, and each one that says what it records says whose commit it is.

Why (2026-12-21 and 23): thirteen places said "anonymous", or "no names, paths or code". The notes are pushed in commits with
the Git name and email of the checkout (UAK-352), the Stop hook pushes them with no command of the person, and a note with a
name, two paths and a piece of code was published as written. The person who ticks the box read the opposite. The review of
2026-12-26 found two more: "takes out secrets" (a key of a shape the kit does not know was published whole) and "with it off,
nothing is written, counted or pushed" (with `Blackbox: off` the commands are counted, and published once it is on again).

  the_doc_says_what_clean_really_removes   bin/bb publishes to a local remote one note per kind of thing (a name, a relative
                                           path, another absolute path, code; an e-mail address, a commit ID, the repository's
                                           and the home folder, a key of a known and of an unknown shape): what BLACKBOX.md
                                           says of each kind is what happened
  each_switch_does_what_the_doc_says       commands and a note with `Blackbox: off`, then with `UAK_BLACKBOX=off`: what is
                                           counted, what is pushed, and what goes out once the box is on again
  no_place_says_anonymous_without_the_commit_sentence   every place, one line each: no word of BANNED in it, and where it says
                                           what is recorded, whose name and email the commit carries
  no_place_promises_more_than_the_kit_does   the same places: none denies that a note can hold names, paths or code, none says
                                           "secrets" are taken out without "looks like", and each names the branch claims-box
  the_choice_that_turns_it_on_says_who_the_commit_names   the two checkboxes, in the page's parts and in the generated page: the
                                           box's own text says it, what a note can hold, and the branch; both start unticked
  both_languages_say_it                    each of those texts has its row in workspace.js, and the Spanish says the same
  the_rule_is_written_once_in_blackbox_md  one heading, one paragraph, the three ways out

Run: python3 kit/.uak/tests/test_blackbox_wording.py [--case NAME] [--package KIT]"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BANNED = ("anonym", "no names", "no identities", "never recorded", "anónim", "sin nombres")
RULE = "## What is published, and under whose name"
# "A note never holds names, paths or code", in any order of the words, inside one clause.
DENIES = re.compile(r"\b(?:never|cannot|can't|not|nunca|no)\b[^.;:]*\b(?:h[oe]ld|carr|contain|includ|llev|contien|conten)\w*[^.;:]*"
                    r"\b(?:names?|paths?|code|nombres?|rutas?|código)\b"
                    r"|\b(?:h[oe]ld|carr|contain|includ|llev|contien|conten)\w*\s+(?:no|neither|ningún|ninguna)\b[^.;:]*"
                    r"\b(?:names?|paths?|code|nombres?|rutas?|código)\b", re.I)
REMOVES = re.compile(r"\b(?:takes? out|taken out|removes?|removed|drops?|dropped|quita)\b", re.I)
SECRET = re.compile(r"\b(?:secrets?|API keys?|secretos?|claves?)\b", re.I)
LOOKS = re.compile(r"(?:looks? like an? |parecen? un )$", re.I)
PERSON, EMAIL, AGENT = "Sample Committer", "sample@example.com", "probe-agent"
PKG = Path(__file__).resolve().parents[2]


def expect(cond, message):
    if not cond:
        raise AssertionError(message)


def read(rel):
    return (PKG.parent / rel).read_text(encoding="utf-8")


def names_the_commit(text):
    low = text.lower()
    return "commit" in low and ("name and email" in low or "nombre y el correo" in low)


def paragraphs(rel):
    """[(first line, the paragraph as one line)]: the lines between blank lines."""
    out, line = [], 1
    for block in re.split(r"(\n[ \t]*\n)", read(rel)):
        if block.strip():
            out.append((line, " ".join(block.split())))
        line += block.count("\n")
    return out


def row(rel, key):
    found = [l for l in read(rel).split("\n") if re.match(r"\|\s*`?%s\b" % re.escape(key), l)]
    expect(found, "%s has a row %s" % (rel, key))
    return found


def pairs():
    """[(line, English, Spanish)]: the `[ "…", "…" ]` rows of workspace.js."""
    text, string = read("kit/.uak/bin/lib/workspace.js"), r'"(?:[^"\\\n]|\\.)*"'
    return [(text.count("\n", 0, m.start()) + 1, json.loads(m.group(1)), json.loads(m.group(2)))
            for m in re.finditer(r"\[\s*(%s)\s*,\s*(%s)\s*,?\s*\]" % (string, string), text)]


CHOICES = [("pages/setup/screen-project.html", "blackbox"), ("pages/setup/screen-rules.html", "diagnostics"),
           ("kit/.uak/bin/lib/setup.html", "blackbox"), ("kit/.uak/bin/lib/setup.html", "diagnostics")]


def choice(rel, ident):
    """(line, the <input>, its title, its text) of the one <label> that holds the checkbox."""
    text = read(rel)
    found = [m for m in re.finditer(r"<label\b.*?</label>", text, re.S) if re.search(r'<input[^>]*id="%s"' % ident, m.group(0))]
    expect(len(found) == 1, "%s: one label holds the checkbox %s: %d" % (rel, ident, len(found)))
    label = found[0].group(0)
    title, small = re.search(r"<strong>(.*?)</strong>", label, re.S), re.search(r"<small>(.*?)</small>", label, re.S)
    expect(title and small, "%s: the label of %s has a title and a text" % (rel, ident))
    return text.count("\n", 0, found[0].start()) + 1, re.search(r"<input[^>]*>", label).group(0), title.group(1), small.group(1)


def places():
    """[(where, text, does it say what is recorded)]"""
    out = []
    for rel in ("README.md", "docs/GUIDE.md", "docs/DASHBOARD.md", "kit/.uak/docs/BLACKBOX.md"):
        for line, text in paragraphs(rel):
            # a paragraph that says how to turn the box off is the one that says what it is
            says = rel in ("README.md", "docs/GUIDE.md") and "`Blackbox: off`" in text
            out.append(("%s:%d" % (rel, line), text, says))
    for rel in ("README.md", "docs/GUIDE.md"):
        expect(any(w.startswith(rel) and says for w, _, says in out), "%s has the paragraph with `Blackbox: off`" % rel)
    header = read("kit/.uak/bin/bb").split("\nset -u\n", 1)[0]
    out.append(("kit/.uak/bin/bb (header)", header, True))
    # The comments below the header: no promise there either (the one above SECRET_RE said "no identities or paths").
    comments = "\n".join(l for l in read("kit/.uak/bin/bb").split("\n") if l.lstrip().startswith("#"))
    out.append(("kit/.uak/bin/bb (comments)", comments, False))
    out += [("kit/.uak/docs/CLI.md row bb", l, "Black box:" in l) for l in row("kit/.uak/docs/CLI.md", "bb")]
    out += [("kit/.uak/docs/WHY.md row Black", l, True) for l in row("kit/.uak/docs/WHY.md", "Black")]
    for line, en, es in pairs():
        if re.search(r"(?i)kit (?:events|diagnostics)", en) or any(b in (en + es).lower() for b in BANNED):
            for text in (en, es):
                out.append(("kit/.uak/bin/lib/workspace.js:%d" % line, text, "kit events" in en))
    for rel, ident in CHOICES:
        line, _, title, small = choice(rel, ident)
        out.append(("%s:%d #%s" % (rel, line, ident), title + ". " + small, True))
    out.append(("scripts/blackbox_harvest.py (help)", read("scripts/blackbox_harvest.py").split('"""')[1], False))
    return out


def no_place_says_anonymous_without_the_commit_sentence(tmp):
    bad, seen = [], places()
    for where, text, says in seen:
        words = [b for b in BANNED if b in text.lower()]
        if words:
            bad.append("%s says %s" % (where, ", ".join(words)))
        elif says and not names_the_commit(text):
            bad.append("%s says what is recorded and not whose name and email the commit carries" % where)
    expect(not bad, "%d place(s):\n    %s" % (len(bad), "\n    ".join(bad)))
    return "%d texts, %d say what is recorded" % (len(seen), sum(1 for s in seen if s[2]))


def no_place_promises_more_than_the_kit_does(tmp):
    bad = []
    # The row that tells the history quotes the false sentences: what it says itself is read, the quotes are not.
    history = [("kit/.uak/docs/WHY.md row UAK-471", re.sub(r'"[^"]*"', "", l), False) for l in row("kit/.uak/docs/WHY.md", "UAK-471")]
    for where, text, _ in history + places():
        flat = " ".join(re.sub(r"(?m)^\s*#", "", text).split())
        if re.search(r"(?i)black box|blackbox|\bnotes?\b|\bnotas?\b|\blines?\b", flat):
            bad += ["%s denies what a note can hold: %r" % (where, m.group(0)) for m in DENIES.finditer(flat)]
        for sentence in re.split(r"(?<=[.;])\s", flat):
            if REMOVES.search(sentence):
                bad += ["%s says that secrets are taken out, not what looks like one: %r" % (where, sentence)
                        for m in SECRET.finditer(sentence) if not LOOKS.search(sentence[:m.start()])]
    for rel, holds, branch in (
            ("README.md", "a note can hold names, paths or code", "the black box on the branch `claims-box`"),
            ("docs/GUIDE.md", "a line can still hold names, file names, other paths or code", "They go to the branch `claims-box` under `blackbox/`")):
        for line, text in paragraphs(rel):
            if "`Blackbox: off`" in text:
                bad += ["%s:%d does not say %r" % (rel, line, words) for words in (holds, branch) if words not in text]
    guide = read("docs/GUIDE.md").split("\n## The black box\n", 1)[1].split("\n## ", 1)[0]
    if re.search(r"\bclaims\b(?!-box)", guide):
        bad.append("docs/GUIDE.md, the black box: it names the branch claims, and the notes go to claims-box")
    # The harvester reads both branches (UAK-444), and the two texts on it say so.
    maintainers = read("kit/.uak/docs/BLACKBOX.md").split("\n## For kit maintainers\n", 1)[1].split("\n## ", 1)[0]
    for where, text in (("BLACKBOX.md, for kit maintainers", maintainers), ("blackbox_harvest.py (help)", places()[-1][1])):
        bad += ["%s does not name %s" % (where, b) for b in ("`claims-box:blackbox/", "`claims:blackbox/") if b not in text]
    expect(not bad, "%d promise(s):\n    %s" % (len(bad), "\n    ".join(bad)))
    return "%d texts" % len(places())


def the_choice_that_turns_it_on_says_who_the_commit_names(tmp):
    for rel, ident in CHOICES:
        _, box, _, small = choice(rel, ident)
        where = "%s #%s" % (rel, ident)
        expect("checked" not in box, where + ": the box starts unticked")
        expect(names_the_commit(small), "%s: the box's own text says whose name and email the commit carries: %r" % (where, small))
        expect(re.search(r"note can still hold names, file names or code", small), "%s: it says what a note can hold: %r" % (where, small))
        expect(ident != "blackbox" or "takes out what looks like a secret, " in small, "%s: only what looks like a secret is taken out: %r" % (where, small))
        expect("branch claims-box" in small and "public" in small, "%s: it says where, and that it can be public: %r" % (where, small))
    summary = read("pages/setup/js-08-team-folder.js")
    label = re.search(r'\["Kit diagnostics", choices\.blackbox \? "([^"]*)" : "Off"\]', summary)
    expect(label and "claims-box" in label.group(1), "the summary before the install names the branch: %r" % (label and label.group(1)))
    return "%d labels" % len(CHOICES)


def both_languages_say_it(tmp):
    known = {}
    for line, en, es in pairs():
        expect(known.setdefault(en, es) == es or "kit" not in en.lower(), "workspace.js:%d: a second Spanish text for %r" % (line, en))
    for rel, ident in CHOICES:
        _, _, title, small = choice(rel, ident)
        for text in (title, small):
            expect(text in known, "%s #%s: workspace.js has no row for %r" % (rel, ident, text))
        es = known[small]
        expect(names_the_commit(es) and "rama claims-box de este repositorio" in es, "%s #%s: the Spanish says whose commit and where: %r" % (rel, ident, es))
        expect(ident != "blackbox" or "quita lo que parece un secreto, " in es, "%s #%s: the Spanish says that only what looks like a secret is taken out: %r" % (rel, ident, es))
        expect("puede llevar nombres, archivos o código" in es and "públic" in es, "%s #%s: the Spanish says what a note can hold: %r" % (rel, ident, es))
    events = [(l, es) for l, en, es in pairs() if "kit events" in en]
    expect(len(events) >= 3 and all(names_the_commit(es) for _, es in events), "each row on kit events says it in Spanish: %r" % events)
    label = re.search(r'"(On · stored [^"]*)"', read("pages/setup/js-08-team-folder.js")).group(1)
    expect("claims-box" in known.get(label, ""), "the summary's Spanish names the branch: %r" % known.get(label))
    return "%d rows on kit events" % len(events)


def section_of_the_rule():
    text = read("kit/.uak/docs/BLACKBOX.md")
    expect(text.count(RULE + "\n") == 1, "BLACKBOX.md has the heading %r once: %d" % (RULE, text.count(RULE + "\n")))
    return " ".join(text.split(RULE + "\n", 1)[1].split("\n## ", 1)[0].split())


def the_rule_is_written_once_in_blackbox_md(tmp):
    rule = section_of_the_rule()
    expect(names_the_commit(rule), "the rule says whose name and email the commit carries: %r" % rule)
    for word in ("`metrics/*.tsv`", "the agent's name", "`Blackbox: off` in `.uak/PROJECT.md`", "`UAK_BLACKBOX=off`", "`user.name`", "`user.email`",
                 "no-reply address", "public repository"):
        expect(word in rule, "the rule names %s: %r" % (word, rule))
    said = [line for line, text in paragraphs("kit/.uak/docs/BLACKBOX.md") if names_the_commit(text)]
    expect(len(said) == 1, "BLACKBOX.md says it in one paragraph, not in %d (lines %r)" % (len(said), said))
    return "one paragraph"


class Box:
    """A throwaway project with a local bare remote; HOME, the Git settings and the temporary folder are its own."""

    def __init__(self, tmp):
        self.base = Path(tmp).resolve() / "box"
        self.dir, self.remote, self.home = self.base / "project", self.base / "remote.git", self.base / "home"
        self.home.mkdir(parents=True)
        (self.base / "tmp").mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "CLAUDE", "CODEX"))}
        self.env.update(HOME=self.home.as_posix(), TMPDIR=(self.base / "tmp").as_posix(), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=(self.home / "gitconfig").as_posix(), UAK_AGENT=AGENT, UAK_HARNESS="claude-code")
        self.run("git", "init", "-q", "--bare", "-b", "main", self.remote.as_posix(), cwd=self.base)
        self.run("git", "init", "-q", "-b", "main", self.dir.as_posix(), cwd=self.base)
        for key, value in (("user.name", PERSON), ("user.email", EMAIL)):
            self.run("git", "config", key, value)
        self.run("git", "remote", "add", "origin", self.remote.as_posix())
        (self.dir / ".uak").mkdir()
        (self.dir / ".uak/PROJECT.md").write_bytes(b"# Project\n\n```text\nMode: sprint\nBlackbox: on\n```\n")
        self.run("git", "add", ".uak/PROJECT.md")
        self.run("git", "commit", "-q", "-m", "first")
        self.run("git", "push", "-q", "origin", "main")

    def run(self, *argv, cwd=None, ok=0):
        r = subprocess.run(argv, cwd=str(cwd or self.dir), env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=120)
        expect(r.returncode == ok, "%s exits %d: %s" % (" ".join(argv[:4]), r.returncode, r.stdout[-600:]))
        return r.stdout

    def uak(self, *args, ok=0, **env):
        before, self.env = self.env, dict(self.env, **env)
        try:
            return self.run(shutil.which("bash") or "bash", (PKG / ".uak/bin/uak").as_posix(), *args, ok=ok)
        finally:
            self.env = before

    def switch(self, value):
        (self.dir / ".uak/PROJECT.md").write_bytes(("# Project\n\n```text\nMode: sprint\nBlackbox: %s\n```\n" % value).encode())

    def local(self):
        """What the three local files of the black box hold, by name."""
        files = {n: self.dir / ".git" / n for n in ("uak-blackbox.calls", "uak-blackbox.pending", "uak-ledger.pending")}
        return {n: f.read_text(encoding="utf-8") if f.exists() else "" for n, f in files.items()}

    def published(self):
        """Every file of claims-box as one text; empty when the branch does not exist."""
        if not self.run("git", "branch", "--list", "claims-box", cwd=self.remote).strip():
            return ""
        names = self.run("git", "ls-tree", "-r", "--name-only", "claims-box", cwd=self.remote).split()
        return "\n".join(n + "\n" + self.run("git", "show", "claims-box:" + n, cwd=self.remote) for n in names)

    def bb(self, *args, ok=0):
        return self.run(shutil.which("bash") or "bash", (PKG / ".uak/bin/bb").as_posix(), *args, ok=ok)


def the_doc_says_what_clean_really_removes(tmp):
    box = Box(tmp)
    top = box.run("git", "rev-parse", "--show-toplevel").strip()
    home = box.run(shutil.which("bash") or "bash", "-c", 'printf %s "$HOME"')
    # kind: (what the note holds, the words BLACKBOX.md uses for it)
    kinds = {
        "name": ("Testina Fakename", "a person's name"),
        "relative": ("src/screens/plan.ts", "relative path"),
        "absolute": ("/srv/elsewhere/app", "any other absolute path"),
        "code": ("const total = price * 2;", "code"),
        "e-mail": ("testina@example.org", "e-mail addresses"),
        "commit": ("4f2a9c1d7be80356", "commit IDs"),
        "repository": (top + "/server/app.js", "the repository"),
        "home": (home + "/notes.txt", "the home folder"),
        "temporary": ("/tmp/uak-471-sample/file", "the temporary folders"),
        "unknown key": ("zq9" + "_vault_" + "Q7x2M9k4" * 4, "a key of a shape the kit does not know"),
        "secret": ("gh" + "p_" + "A1b2C3d4" * 4, "looks like a secret"),
    }
    for kind, (value, _) in kinds.items():
        said = box.bb("add", "friction", "sample %s: %s" % (kind, value), ok=2 if kind == "secret" else 0)
        expect(kind != "secret" or "dropped" in said, "the note with a secret is dropped whole: %r" % said)
    # one row of the ledger, in the form lib/ledger.sh writes it: what the same push carries to metrics/
    (box.dir / ".git/uak-ledger.pending").write_bytes(("%d\tstatus\t-\t0\t-\t12\t%s\tclaude-code\n" % (time.time(), AGENT)).encode())
    box.bb("flush")
    names = box.run("git", "ls-tree", "-r", "--name-only", "claims-box", cwd=box.remote).split()
    notes = "".join(box.run("git", "show", "claims-box:" + n, cwd=box.remote) for n in names if n.startswith("blackbox/"))
    metrics = "".join(box.run("git", "show", "claims-box:" + n, cwd=box.remote) for n in names if n.startswith("metrics/"))
    expect(notes.count("sample ") == len(kinds) - 1, "each note but the one with a secret was published: %r" % notes)
    text = " ".join(read("kit/.uak/docs/BLACKBOX.md").split())
    removed = [re.match(".*", t) for _, t in paragraphs("kit/.uak/docs/BLACKBOX.md") if t.startswith("**Taken out of a line:**")]
    expect(len(removed) == 1, "BLACKBOX.md says what is taken out of a line, in one paragraph: %d" % len(removed))
    removed = removed[0]
    expect("only the shapes the kit knows" in removed.group(0) and "dropped whole" in removed.group(0),
           "BLACKBOX.md says that only the shapes the kit knows are dropped: %r" % removed.group(0))
    kept = re.match(r"A note can still hold .*?\.", section_of_the_rule())
    expect(kept, "BLACKBOX.md says what a note can still hold")
    for kind, (value, words) in kinds.items():
        stays = value in notes
        expect((words in kept.group(0)) == stays and (words in removed.group(0)) == (not stays),
               "%s was %s, and BLACKBOX.md says otherwise (%r): kept %r; taken out %r" % (
                   kind, "published as written" if stays else "taken out", words, kept.group(0), removed.group(0)))
    for mark in ("<email>", "<sha>", "<repo>", "~", "<tmp>"):
        expect(mark in notes and "`%s`" % mark in removed.group(0), "the mark %s is in the notes and in BLACKBOX.md: %r" % (mark, notes))
    rule = section_of_the_rule()
    expect(AGENT in metrics and "`metrics/*.tsv`" in rule and "the agent's name" in rule, "the metrics carry the agent's name, and the rule says it: %r" % metrics)
    who = box.run("git", "log", "-1", "--format=%an <%ae>", "claims-box", cwd=box.remote).strip()
    expect(who == "%s <%s>" % (PERSON, EMAIL) and names_the_commit(rule), "the commit is the checkout's person: %s" % who)
    return "%d kinds" % len(kinds)


def each_switch_does_what_the_doc_says(tmp):
    text = read("kit/.uak/docs/BLACKBOX.md")
    expect(text.count("\n## Turn it off\n") == 1, "BLACKBOX.md has the heading Turn it off once")
    off = text.split("\n## Turn it off\n", 1)[1].split("\n## ", 1)[0]
    items = {k: " ".join(i.split()) for k in ("Team", "One person") for i in re.split(r"\n(?=- |\n)", "\n" + off) if i.startswith("- %s:" % k)}
    expect(sorted(items) == ["One person", "Team"], "Turn it off has one item per switch: %r" % sorted(items))
    team, person = items["Team"], items["One person"]
    expect("`Blackbox: off`" in team and "`UAK_BLACKBOX=off`" in person, "each item names its switch: %r" % items)
    expect("With it off" not in off, "one sentence for both switches is false: %r" % off)

    def use(**env):
        box.uak("bb", "status", **env)
        box.uak("nosuch", ok=2, **env)
        expect("nothing recorded" in box.uak("bb", "add", "friction", "sample note while off", **env), "a note is refused while off")
        box.uak("bb", "flush", **env)

    def held(item, words, happened, what):
        expect(happened, "the kit did otherwise: %s: local %r, published %r" % (what, box.local(), box.published()))
        expect(words in item, "%s, and BLACKBOX.md does not say %r: %r" % (what, words, item))

    box = Box(Path(tmp) / "team")
    box.switch("off")
    use()
    now = box.local()
    held(team, "no error and no note is recorded", not now["uak-blackbox.pending"], "with Blackbox: off no line is recorded")
    held(team, "each `uak` command is still counted", "nosuch" in now["uak-blackbox.calls"] and "\tnosuch\t" in now["uak-ledger.pending"],
         "with Blackbox: off the commands are counted")
    for name in ("`uak-blackbox.calls`", "`uak-ledger.pending`"):
        expect(name in team, "the item names the local file %s: %r" % (name, team))
    held(team, "nothing of it is pushed while the box is off", not box.published(), "with Blackbox: off nothing is pushed")
    box.switch("on")
    box.uak("bb", "flush")
    out = box.published()
    held(team, "Turned on again, the next push publishes them, the commands run while it was off too",
         "nosuch:1" in out and "\tnosuch\t" in out and "while off" not in out, "on again, the commands run while off are published")

    box = Box(Path(tmp) / "person")
    use(UAK_BLACKBOX="off")
    held(person, "is not recorded or counted, and pushes nothing", not any(box.local().values()) and not box.published(),
         "with UAK_BLACKBOX=off nothing is recorded, counted or pushed")
    box.uak("bb", "flush")
    expect("nosuch" not in box.published(), "without the variable again, nothing of those commands is published: %r" % box.published())

    # Typed by hand, `tokens --publish` asks neither switch.
    for name, value, env in (("tokens-team", "off", {}), ("tokens-person", "on", {"UAK_BLACKBOX": "off"})):
        box = Box(Path(tmp) / name)
        box.switch(value)
        box.uak("tokens", "--publish", **env)
        expect("tokens/" in box.published() and "metrics/" not in box.published(), "%s: tokens --publish pushes the token counts only: %r" % (name, box.published()))
    expect("`uak tokens --publish` typed by hand still publishes" in " ".join(off.split()), "BLACKBOX.md says that tokens --publish by hand still publishes: %r" % off)
    return "2 switches"


TESTS = [the_doc_says_what_clean_really_removes, each_switch_does_what_the_doc_says, no_place_promises_more_than_the_kit_does, no_place_says_anonymous_without_the_commit_sentence,
         the_choice_that_turns_it_on_says_who_the_commit_names, both_languages_say_it, the_rule_is_written_once_in_blackbox_md]


def main():
    global PKG
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=PKG)
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    PKG, fails = args.package.resolve(), 0
    with tempfile.TemporaryDirectory(prefix="uak-bb-words-") as tmp:
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(tmp)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:4000]), flush=True)
    print("BLACKBOX_WORDING_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
