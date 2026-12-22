#!/usr/bin/env python3
"""List every version the kit ever shipped of the files the installer places in a project (kit/.uak/settings/known-files.txt).

    python3 scripts/kit_hashes.py          # rewrite the list from the Git history
    python3 scripts/kit_hashes.py --check  # CI: exit 1 if the list is stale (needs the full history: fetch-depth 0)

`install.sh --update` replaces a project file that differs from the kit's when its Git blob hash is in this list: it is
an earlier kit version nobody edited. Only a file the team changed gets a .uak-new to merge by hand.
Why: an update from v5.0 to v5.2 left 16 .uak-new files that nobody had touched, settings.json among them, so the
v5.1/v5.2 hooks (uak away on SessionEnd, the map lens) never reached the updated project.
Variants the installer writes are listed too: CLAUDE.md as .claude/CLAUDE.md (@../AGENTS.md) and the --no-mcp configs.
"""
import hashlib
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "kit/.uak/settings/known-files.txt"
# Copied whole on every install or update, or project data created once: never merged, so not listed.
# The kit's tests are listed (UAK-127): a light --update removes the ones a project has unedited.
SKIP = ("kit/.uak/bin/", "kit/.uak/docs/", "kit/.uak/modes/", "kit/.uak/templates/",
        "kit/.uak/VERSION", "kit/.uak/reminders.md", "kit/.uak/settings/known-files.txt")
EMPTY = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
# install.sh's nomcp(): the same awk/sed, so the hashes match what --no-mcp wrote.
NOMCP = {
    "toml": r"""awk '/^# The harness as native tools/{exit} {print}' | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}'""",
    "json": r"""awk '/^  "mcpServers": \{/{sub(/,$/, "", prev); print prev; print "}"; done=1; exit} NR>1{print prev} {prev=$0} END{if(!done)print prev}'""",
}


def git(*args, data=None):
    return subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def shipped():
    """(path, sha) of every regular file under kit/ in every commit. One read of the history (UAK-311): `git log` over kit/
    with the raw changes of every commit against each of its parents (-m) and the root commits' trees (--root); every
    version a commit holds is either in a root's tree or new against one of its parents, so the set is the one the
    ls-tree of each commit gave (2,232 commits took 55 s on a Jetson). --full-history so no side of a merge is pruned,
    --no-renames so a renamed file is its new path, -z so a path is never quoted."""
    seen = set()
    out = git("log", "-m", "--root", "--full-history", "--no-renames", "--raw", "-z", "--no-abbrev", "--format=%x01",
              "HEAD", "--", "kit")
    meta = None
    for token in out.split(b"\0"):
        if meta is not None:
            path = token.decode("utf-8", "surrogateescape")
            mode, sha = meta[1], meta[3]
            if mode in ("100644", "100755") and path.startswith("kit/") and not path.startswith(SKIP):
                seen.add((path, sha))
            meta = None
            continue
        token = token.lstrip(b"\n\x01")
        if token.startswith(b":"):
            meta = token[1:].decode().split()
    # The working tree too: the version about to be committed (in CI it is HEAD's).
    seen.update((path, blob(data)) for path, data in working_files())
    return seen


def working_files():
    for name in git("ls-files", "-z", "--", "kit").split(b"\0"):
        path = name.decode("utf-8", "surrogateescape")
        p = ROOT / path
        if p.is_file() and not p.is_symlink() and not path.startswith(SKIP):
            yield path, p.read_bytes()


def extra_owners(extra, owner):
    """A list made on another checkout can include a line-ending variant absent from this history."""
    unknown = set(extra) - owner.keys()
    if not unknown:
        return
    for path, data in working_files():
        if b"\0" in data or b"\n" not in data:
            continue
        lf = data.replace(b"\r\n", b"\n")
        other = blob(lf if lf != data else lf.replace(b"\n", b"\r\n"))
        if other in unknown:
            owner[other] = path
            unknown.remove(other)
            if not unknown:
                return


def describe(versions, owner):
    """Count one file per known path. Keep unknown hashes distinct even when their prefixes match."""
    counts = Counter(owner.get(h, h) for h in versions)
    names = [f"{path}: {n} version{'s' if n != 1 else ''}" if path.startswith("kit/") else path[:12]
             for path, n in sorted(counts.items())[:3]]
    return len(counts), ", ".join(names) + (f" and {len(counts) - 3} more" if len(counts) > 3 else "")


def esc(text):
    """GitHub workflow command data: replace percent first so a literal %0A survives decoding."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def main():
    import os  # here, not at the top: the top of the file is outside this task's regions (UAK-272)
    import shutil  # the same (UAK-311)
    files = shipped()
    hashes = {sha for _, sha in files}
    owner = {sha: path for path, sha in sorted(files, reverse=True)}  # a hash's file, for the stale message
    # The versions of the files that get a variant, read in one `git cat-file --batch` (UAK-311), not one call each.
    def wanted(path):
        return path.endswith("CLAUDE.md") or path.rsplit(".", 1)[-1] in NOMCP
    local, source = {}, {}  # source: a variant's hash -> the version it was made from (the stale message)
    for path, sha in files:
        p = ROOT / path
        if wanted(path) and p.is_file() and blob(p.read_bytes()) == sha:
            local[sha] = p.read_bytes()
    need = sorted({sha for path, sha in files if wanted(path) and sha not in local})
    if need:
        raw = git("cat-file", "--batch", data="".join(h + "\n" for h in need).encode())
        at = 0
        while at < len(raw):
            end = raw.index(b"\n", at)
            head = raw[at:end].split()
            size = int(head[2])
            local[head[0].decode()] = raw[end + 1:end + 1 + size]
            at = end + 1 + size + 1
    for path, sha in files:
        if not wanted(path):
            continue
        data = local[sha]
        if path.endswith("CLAUDE.md"):
            hashes.add(blob(re.sub(rb"(?m)^@AGENTS\.md$", b"@../AGENTS.md", data)))
            source.setdefault(blob(re.sub(rb"(?m)^@AGENTS\.md$", b"@../AGENTS.md", data)), sha)
            owner.setdefault(blob(re.sub(rb"(?m)^@AGENTS\.md$", b"@../AGENTS.md", data)), path)
        ext = path.rsplit(".", 1)[-1]
        if ext in NOMCP and (b"mcpServers" in data or b"# The harness as native tools" in data):
            # The bash of PATH (Git Bash in a Windows job), never one found first by Windows' own search (System32).
            out = subprocess.run([shutil.which("bash") or "bash", "-c", NOMCP[ext]], input=data, capture_output=True, check=True).stdout
            hashes.add(blob(out))
            owner.setdefault(blob(out), path)
            source.setdefault(blob(out), sha)
    hashes.discard(EMPTY)
    text = "# Generated by scripts/kit_hashes.py: Git blob hashes of every kit file version ever shipped.\n" + \
           "".join(h + "\n" for h in sorted(hashes))
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            have = set(OUT.read_text().split()) if OUT.exists() else set()
            have = {h for h in have if re.fullmatch(r"[0-9a-f]{40}", h)}
            missing, extra = sorted(hashes - have), sorted(have - hashes)
            extra_owners(extra, owner)
            files_missing, names = describe(missing, owner)
            files_extra, gone = describe(extra, owner)
            rel = OUT.relative_to(ROOT).as_posix()
            msg = f"{rel} is stale: {files_missing} missing file{'s' if files_missing != 1 else ''}"
            if missing:
                msg += f" (of {names})"
            if not OUT.exists() and len(missing) != files_missing:
                msg += f", {len(missing)} missing versions in total"
            msg += f", {files_extra} extra" + (f" ({gone})" if extra else "")
            msg += "; run python3 scripts/kit_hashes.py and commit what it changes (never edit it by hand)"
            # Since UAK-311 the gate writes the list into every merge it makes and pull requests never carry it, so a
            # stale list on main comes from a merge done elsewhere (land, the forge's button): name the first one, on the
            # first-parent line, whose change brought a version the list lacks. Read only here, on a stale list.
            lost = {source.get(h, h) for h in missing}
            blame = msg0 = ""
            log = git("log", "--first-parent", "-m", "--root", "--no-renames", "--raw", "-z", "--no-abbrev",
                      "--format=%x01%h %p%x02%s", "HEAD", "--", "kit")
            for part in log.split(b"\x01")[1:]:  # newest first: the last hit is the oldest
                head, _, rest = part.partition(b"\0")
                ids, _, subject = head.decode("utf-8", "replace").partition("\x02")
                if any(t.lstrip(b"\n").startswith(b":") and t.split()[3].decode() in lost for t in rest.split(b"\0")):
                    blame = ids.split()[0] if len(ids.split()) > 2 else ""
                    msg0 = (f"{rel} is stale since the merge {blame} ({subject.strip()}), which did not regenerate it (a "
                            "merge outside the gate: land, the forge's button): run python3 scripts/kit_hashes.py, then "
                            "commit on main")
            if blame:
                msg = msg0 + ". " + msg
            if os.environ.get("GITHUB_ACTIONS"):
                # Workflow command; escaping as actions/toolkit command.ts (`escapeData`): % \r \n. The properties are
                # constants without : or , (a path and a title), so they need only the same escape.
                print(f"::error file={esc(rel)},title={esc('known-files.txt is stale')}::{esc(msg)}", flush=True)
            if blame:  # the plain lines: the blame first, then UAK-272's line as it was
                print("kit_hashes: " + msg0, file=sys.stderr)
                msg = msg[len(msg0) + 2:]
            # A filename with a line break must not start another workflow command on stderr either.
            print("kit_hashes: " + msg.replace("\r", r"\r").replace("\n", r"\n"), file=sys.stderr)
            return 1
        print(f"kit_hashes: {len(hashes)} known versions, up to date")
        return 0
    OUT.write_text(text)
    print(f"kit_hashes: {len(hashes)} known versions → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
