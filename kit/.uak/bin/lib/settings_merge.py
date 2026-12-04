#!/usr/bin/env python3
"""Adds the kit's `attribution` setting to a project's .claude/settings.json the team edited (UAK-246).

    python3 .uak/bin/lib/settings_merge.py KIT_SETTINGS PROJECT_SETTINGS

Why: 10 of 19 repositories that use the kit had AI trailers in their commits (harvest of 2026-12-03), and an --update of
a settings file the team had edited only wrote settings.json.uak-new, so the setting never reached them. The key is the
one of Claude Code's settings reference (https://code.claude.com/docs/en/settings-reference, "Git and attribution").

Only the key is added, as the first key of the file, in the file's own indent; every other byte of the team's file stays
(CRLF line endings become LF, as .gitattributes asks). A value the team set is kept: `attribution` in any form, or
`includeCoAuthoredBy: true` (they asked for the trailer). A link (a settings file the team shares) is written through:
the key goes into its real target, which keeps its mode, and the link stays. A dangling link, a link that loops, a target that is
not a regular file (a pipe is told by stat, never opened, UAK-298), a file nobody can read or write, a read-only file or a
folder this user cannot write is left untouched, with the reason (review of UAK-246: the rename replaced a link with a file
and a read-only file with a writable one). The file is read through a bounded read (1 MB). The note after "added" names the
file really edited when the name is a link (and says when it is outside the project), and says when the file has other hard
links: the edit replaces the file, so those names keep the old content. Exit 0: added; 3: the team's value, file
untouched; 2: the project file is not a JSON object, file untouched; 5: left untouched for what the file is (the reason
follows "PROJECT_SETTINGS: " on stderr); 4: anything else (the kit's file, reading or writing), file untouched. Python
3.8 standard library."""
import errno
import json
import os
import re
import shutil
import stat
import sys
import tempfile

KEY = "attribution"
LIMIT = 1 << 20  # a settings file is a few KB: more than this is not one, and is never read
ADDED, KEPT, NOT_JSON, CANNOT, LEFT = 0, 3, 2, 4, 5


def team_value(data):
    """True when the team already decided about attribution."""
    return KEY in data or data.get("includeCoAuthoredBy") is True


def insert_key(text, value):
    """text (a JSON object, LF) with `"attribution": value` as its first key, nothing else changed."""
    start = len(text) - len(text.lstrip(" \t\n"))
    if text[start:start + 1] != "{":
        raise ValueError("not a JSON object")
    ws = re.match(r"[ \t\n]*", text[start + 1:]).group(0)
    after = start + 1 + len(ws)
    empty = text[after:after + 1] == "}"
    if "\n" in ws:
        unit = ws.rsplit("\n", 1)[1] if not empty else ""
        unit = unit or "  "
        body = json.dumps(value, indent=unit, ensure_ascii=False).replace("\n", "\n" + unit)
        entry = "\n" + unit + json.dumps(KEY) + ": " + body
        if empty:
            return text[:start + 1] + entry + "\n" + text[after:]
        return text[:start + 1] + entry + "," + text[start + 1:]
    entry = json.dumps(KEY) + ": " + json.dumps(value, ensure_ascii=False)
    if empty:
        return text[:start + 1] + entry + text[after:]
    return text[:after] + entry + ", " + text[after:]


def shown(text):
    """text as a person's shell may be handed it: control bytes (ESC, newline...) become ?, and it is single-quoted, so a pasted
    line is one word whatever the folder is called ($(...), backticks, quotes, spaces)."""
    clean = "".join("?" if ord(c) < 32 or ord(c) == 127 else c for c in str(text))
    return "'" + clean.replace("'", "'\\''") + "'"


def kind_of(mode):
    """What a file that is not a regular file is."""
    for test, name in ((stat.S_ISFIFO, "a pipe (FIFO)"), (stat.S_ISSOCK, "a socket"), (stat.S_ISCHR, "a character device"),
                       (stat.S_ISBLK, "a block device"), (stat.S_ISDIR, "a folder")):
        if test(mode):
            return name
    return "not a file"


def says_loop(exc, path):
    """True when `exc` (raised by looking at `path`) is a link that loops. Three witnesses, none of them an error TEXT (it is
    localised on Windows): errno ELOOP (POSIX), Windows error 1921 (ERROR_CANT_RESOLVE_FILENAME: Python raises it with no
    ELOOP there), and the links themselves, followed here one by one, which needs no help from the system."""
    return (getattr(exc, "errno", None) == errno.ELOOP or getattr(exc, "winerror", None) == 1921 or chain_loops(path))


def chain_loops(path, bound=40):
    """True when the link at `path` leads, through links alone, back to a name it already went through, or through more than
    `bound` of them (what the systems themselves call too many). False when the chain ends, or cannot be read."""
    seen = set()
    here = os.path.abspath(path)
    for _ in range(bound):
        if here in seen:
            return True
        seen.add(here)
        try:
            if not os.path.islink(here):
                return False
            there = os.readlink(here)
        except (OSError, ValueError):
            return False
        here = os.path.normpath(os.path.join(os.path.dirname(here), there))
    return True


def why_not_writable(path):
    """(the file the harness reads, None) or (None, why it must be left untouched). A link is followed to its real target.
    Nothing is opened here: a pipe or a device is told apart by stat alone, so this never waits for one."""
    try:
        os.lstat(path)
    except OSError as exc:
        return None, ("a link on the way to it loops" if says_loop(exc, path) else "it does not exist")
    link = "it is a link to %s, which " % shown(os.readlink(path)) if os.path.islink(path) else "it "
    try:
        info = os.stat(path)
    except OSError as exc:
        if says_loop(exc, path):
            return None, "it is a link that loops (it leads back to itself), so there is no file to edit"
        if exc.errno == errno.ENOENT:
            return None, link + "does not exist"
        return None, link + "cannot be looked at (error %s: %s)" % (
            getattr(exc, "winerror", None) or exc.errno, exc.strerror or exc)
    real = os.path.realpath(path)
    if not stat.S_ISREG(info.st_mode):
        return None, link + "is not a regular file (it is %s)" % kind_of(info.st_mode)
    can_read, can_write = os.access(real, os.R_OK), os.access(real, os.W_OK)
    if not can_read and not can_write:
        return None, link + "cannot be read or written (its mode lets nobody)"
    if not can_read:
        return None, link + "cannot be read by this user"
    if not can_write or not info.st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
        return None, link + "is read-only"
    if not os.access(os.path.dirname(real), os.W_OK):
        return None, link + "is in a folder this user cannot write (%s)" % shown(os.path.dirname(real))
    return real, None


def where_it_went(project_path, real, names):
    """What the person is told besides "added": the file really edited when it is not the one named, and who else shares it."""
    note = ""
    if os.path.islink(project_path):
        root = os.path.realpath(".")
        inside = os.path.commonpath([root, real]) == root if os.path.splitdrive(root)[0] == os.path.splitdrive(real)[0] else False
        if inside:
            note = " in %s, the file it links to" % shown(os.path.relpath(real, root).replace(os.sep, "/"))
        else:
            note = " in %s, the file it links to, which is outside this project (every repository that shares it gets the change)" % shown(real)
    if names > 1:
        note += "%s the file has %d names: the other %s the old content (the edit replaces the file)" % (
            "," if note else "; ", names, "name keeps" if names == 2 else "%d names keep" % (names - 1))
    return note


def merge(kit_path, project_path):
    """(exit code, message); a LEFT message is only the reason."""
    try:
        with open(kit_path, encoding="utf-8-sig") as fh:
            kit = json.load(fh)
        value = kit[KEY]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return CANNOT, "%s has no %s setting to add (%s)" % (kit_path, KEY, exc)
    real, why = why_not_writable(project_path)
    if why:
        return LEFT, why
    try:
        # O_NONBLOCK: a file swapped for a pipe after the check above still opens at once; fstat then tells it is not a file
        fd = os.open(real, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                return LEFT, "it is not a regular file (it is %s)" % kind_of(os.fstat(fh.fileno()).st_mode)
            raw = fh.read(LIMIT + 1)
        if len(raw) > LIMIT:
            return LEFT, "it is larger than %d KB, too big to be a settings file" % (LIMIT // 1024)
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw[3 if bom else 0:].decode("utf-8").replace("\r\n", "\n")
        data = json.loads(text)
    except OSError as exc:
        return CANNOT, "could not read %s (%s)" % (project_path, exc)
    except ValueError as exc:
        return NOT_JSON, "%s is not valid JSON (%s): fix it, then run this again" % (project_path, exc)
    if not isinstance(data, dict):
        return NOT_JSON, "%s is not a JSON object" % project_path
    if team_value(data):
        return KEPT, "%s already sets %s: kept" % (project_path, KEY if KEY in data else "includeCoAuthoredBy")
    try:
        merged = insert_key(text, value)
        got = json.loads(merged)
    except ValueError as exc:
        return CANNOT, "could not add %s to %s (%s)" % (KEY, project_path, exc)
    want = dict(data)
    want[KEY] = value
    if got != want or list(got) != [KEY] + list(data):
        return CANNOT, "could not add %s to %s without changing another key" % (KEY, project_path)
    names = os.stat(real).st_nlink
    out = (b"\xef\xbb\xbf" if bom else b"") + merged.encode("utf-8")
    try:
        fd, tmp = tempfile.mkstemp(prefix=".settings-merge-", dir=os.path.dirname(real))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(out)
            shutil.copymode(real, tmp)
            os.replace(tmp, real)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except OSError as exc:
        return CANNOT, "could not write %s (%s)" % (project_path, exc)
    return ADDED, "%s: %s added%s" % (project_path, KEY, where_it_went(project_path, real, names))


def main(argv):
    if len(argv) != 3:
        print("usage: settings_merge.py KIT_SETTINGS PROJECT_SETTINGS", file=sys.stderr)
        return CANNOT
    code, message = merge(argv[1], argv[2])
    if code == LEFT:
        message = "%s: %s, so it was left as it is" % (argv[2], message)
    print(message, file=sys.stderr if code in (NOT_JSON, CANNOT, LEFT) else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
