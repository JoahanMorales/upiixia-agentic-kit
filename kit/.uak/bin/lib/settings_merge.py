#!/usr/bin/env python3
"""Adds the kit's `attribution` setting to a project's .claude/settings.json the team edited (UAK-246).

    python3 .uak/bin/lib/settings_merge.py KIT_SETTINGS PROJECT_SETTINGS

Why: 10 of 19 repositories that use the kit had AI trailers in their commits (harvest of 2026-12-03), and an --update of
a settings file the team had edited only wrote settings.json.uak-new, so the setting never reached them. The key is the
one of Claude Code's settings reference (https://code.claude.com/docs/en/settings-reference, "Git and attribution").

Only the key is added, as the first key of the file, in the file's own indent; every other byte of the team's file stays
(CRLF line endings become LF, as .gitattributes asks). A value the team set is kept: `attribution` in any form, or
`includeCoAuthoredBy: true` (they asked for the trailer). A link (a settings file the team shares) is written through:
the key goes into its real target, which keeps its mode, and the link stays. A dangling link, a target that is not a regular
file, a read-only file or a folder this user cannot write is left untouched, with the reason (review of UAK-246: the
rename replaced a link with a file and a read-only file with a writable one). Exit 0: added; 3: the team's value, file
untouched; 2: the project file is not a JSON object, file untouched; 5: left untouched for what the file is (the reason
follows "PROJECT_SETTINGS: " on stderr); 4: anything else (the kit's file, reading or writing), file untouched. Python
3.8 standard library."""
import json
import os
import re
import shutil
import stat
import sys
import tempfile

KEY = "attribution"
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


def why_not_writable(path):
    """(the file the harness reads, None) or (None, why it must be left untouched). A link is followed to its real target."""
    real = os.path.realpath(path)
    link = "it is a link to %s, which " % os.readlink(path) if os.path.islink(path) else "it "
    if not os.path.lexists(path):
        return None, "it does not exist"
    if not os.path.exists(real):
        return None, link + "does not exist"
    if not os.path.isfile(real):
        return None, link + "is not a regular file"
    if not os.access(real, os.W_OK) or not os.stat(real).st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
        return None, link + "is read-only"
    if not os.access(os.path.dirname(real), os.W_OK):
        return None, link + "is in a folder this user cannot write"
    return real, None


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
        with open(real, "rb") as fh:
            raw = fh.read()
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
    where = " (in %s, the file it links to)" % real if os.path.islink(project_path) else ""
    return ADDED, "%s: added %s %s%s" % (project_path, KEY, json.dumps(value), where)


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
