#!/usr/bin/env python3
"""UAK-384: the second half of test_update_local_patches.py (UAK-259: an update names the kit files a project changed before it
replaces them). The cases moved here whole, none changed, so that each file stays under the 300 s of a re-run on Windows; the
helpers are the first file's. Real install.sh, real Git."""
import argparse
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_install_light import kit_copy, run_install, tree
from test_update_local_patches import PARTS, PATCHED, commit_kit, edit, fresh, paste, saved_dirs, shown, update


def an_unpatched_update_is_quiet(r):
    if os.name == "nt":
        return "SKIP an update with nothing changed saying nothing, twice the same, has no Windows part; Linux and macOS run it, and the Windows cases that name a patch run the same comparison (UAK-384: Windows time)"
    root, d = fresh(r, "quiet")
    out = update(r, root, d)
    expect("changed here" not in out and "Could not check" not in out, "nothing new to say: " + out[:800])
    expect(not (d / ".uak/local-patches").exists(), "nothing saved")
    after = tree(d)
    out2 = update(r, root, d)
    expect(tree(d) == after and out2 == out, "a second update changes nothing and says the same")
    # a file the project is meant to edit, and the project's smoke adapter, are not patches
    (d / ".uak/bin/smoke-project").write_text("#!/bin/sh\necho ours\n", encoding="utf-8")
    edit(d, ".uak/OWNERS.md", "\nAna\n")
    out3 = update(r, root, d)
    expect("changed here" not in out3 and (d / ".uak/bin/smoke-project").is_file(), "adapter and OWNERS stay quiet: " + out3[:800])
    expect((d / ".uak/MANIFEST").is_file(), "the install writes .uak/MANIFEST")
    manifest = (d / ".uak/MANIFEST").read_text(encoding="utf-8")
    lines = manifest.splitlines()
    expect(any(ln.endswith(" bin/uak") for ln in lines) and not any(ln.endswith("/smoke-project") or ln.endswith(" smoke-project") for ln in lines), "the manifest lists the kit's files, not the adapter")
    return "quiet"


def a_file_added_to_a_kit_folder_is_named_and_saved(r):
    if os.name == "nt":
        return "SKIP naming a file the kit never shipped has no Windows part (the names are plain, no path form, no line ending); Linux and macOS run it, Windows runs the saved copies and path forms in other cases (UAK-384: Windows time)"
    root, d = fresh(r, "added")
    (d / ".uak/bin/lib/ours.sh").write_text("echo ours\n", encoding="utf-8")
    (d / ".uak/docs/NOTES-OURS.md").write_text("# ours\n", encoding="utf-8")
    (d / ".uak/bin/smoke-project.example").write_text("echo installer's own\n", encoding="utf-8")   # the installer puts it
    out = update(r, root, d)
    expect(len(shown(out, "      .uak/bin/lib/ours.sh  (added here")) == 1 and len(shown(out, "      .uak/docs/NOTES-OURS.md  (added here")) == 1,
           "each added file is named once: " + out[:1500])
    expect("smoke-project.example" not in out.split("+ .uak/ (engine")[0], "the installer's own file is not named: " + out[:1500])
    saved = list((d / ".uak/local-patches").glob("*/bin/lib/ours.sh"))
    expect(len(saved) == 1 and saved[0].read_text(encoding="utf-8") == "echo ours\n", "saved whole")
    expect(not list((d / ".uak/local-patches").glob("*.patch")), "no patch for a file the kit never shipped")
    expect(not (d / ".uak/bin/lib/ours.sh").exists(), "and the update replaced the folder, as it says")
    res, cmd = paste(r, out, "To put back one the new kit does not have: ", r.scratch)
    expect(res.returncode in (0, 1) and not res.stderr or "ours" in res.stderr + res.stdout, "the printed command runs: %s %s" % (cmd, res.stderr))
    return "named and saved"


def an_update_that_cannot_check_saves_the_folders_whole_first(r):
    """Review of UAK-259: with no manifest and no tag in the clone (a zip, a shallow or tagless clone: every project installed
    before the manifest) the update printed 'copy it now' and replaced the folders in the same run; the patch was gone."""
    root, d = fresh(r, "whole")
    (d / ".uak/MANIFEST").unlink()
    edit(d)
    mine = (d / PATCHED).read_bytes()
    out = update(r, root, d)
    expect("copy it now" not in out, "no sentence asks for a copy the update does not wait for: " + out[:1200])
    line = [ln for ln in out.splitlines() if "Could not check" in ln]
    expect(len(line) == 1 and "saved them whole in .uak/local-patches/" in line[0] and re.search(r"\(\d+(\.\d)? (MB|KB)\)", line[0]),
           "one line says where the folders went and their size: " + out[:1200])
    expect(shown(out, "Could not check")[0] < shown(out, "+ .uak/ (engine")[0], "said before the folders are replaced")
    saved = saved_dirs(d)
    expect(len(saved) == 1 and all((saved[0] / p).is_dir() for p in PARTS), "the six folders, whole: %s" % saved)
    expect((saved[0] / "bin/lib/tests.sh").read_bytes() == mine, "the team's version, byte for byte")
    expect(b"uak-259 marker" not in (d / PATCHED).read_bytes(), "and the kit's version took its place")
    res, cmd = paste(r, out, "(the kit's own changes since then are listed too): ", r.scratch)
    expect("bin/lib/tests.sh" in res.stdout and "fatal" not in res.stderr, "the printed command lists the changed file: %s %s %s" % (cmd, res.stdout[-800:], res.stderr))
    size = re.search(r"\((\d+(\.\d)? (MB|KB))\)", line[0]).group(1)
    # a save that fails (here .uak/local-patches is a file, so no folder can be made in it) stops the update before any replace
    root5, d5 = fresh(r, "whole-cannot-save", root)
    (d5 / ".uak/local-patches").write_text("not a folder\n", encoding="utf-8")
    edit(d5)
    out5 = run_install(r, root5, d5, "--mode", "sprint", "--update")
    expect(out5.returncode != 0 and "Nothing was replaced" in out5.stderr, "the update stops and says so: " + out5.stdout[-600:] + out5.stderr[-600:])
    expect(b"uak-259 marker" in (d5 / PATCHED).read_bytes(), "and the team's file is still in place")
    if os.name == "nt":
        return "saved whole before the replace, %s; the newline name not tried (Windows has none)" % size
    # a name git cannot list one per line (a newline in it) with a whole manifest: cannot check either, so the same, and the true name is kept
    root2, d2 = fresh(r, "whole-newline", root)
    (d2 / ".uak/docs/two\nlines.md").write_text("ours\n", encoding="utf-8")
    edit(d2)
    out2 = update(r, root2, d2)
    expect("Could not check" in out2 and "git could not read" in out2 and "changed here" not in out2, "says it could not check: " + out2[:1200])
    saved2 = saved_dirs(d2)
    expect(len(saved2) == 1 and (saved2[0] / "docs/two\nlines.md").read_text(encoding="utf-8") == "ours\n", "saved under its true name")
    # a name ending in a space (`read` would drop it): the same
    root3, d3 = fresh(r, "whole-space", root)
    (d3 / ".uak/docs/ends in a space ").write_text("ours too\n", encoding="utf-8")
    out3 = update(r, root3, d3)
    saved3 = saved_dirs(d3)
    expect("Could not check" in out3 and len(saved3) == 1 and (saved3[0] / "docs/ends in a space ").read_text(encoding="utf-8") == "ours too\n",
           "a name ending in a space: saved whole: " + out3[:1200])
    expect(b"uak-259 marker" in (saved2[0] / "bin/lib/tests.sh").read_bytes(), "and the patch with it")
    return "saved whole before the replace, " + size


def a_damaged_manifest_is_checked_only_where_it_covers(r):
    """A manifest is a project file: truncated, garbage, without one valid line, or missing a line, it leaves files unchecked
    (the folders are then saved whole, and it is said); with CRLF line endings it is the same manifest."""
    root, d = fresh(r, "damaged")
    seen = []
    for kind in ("truncated", "garbage", "no valid line", "a line missing", "crlf"):
        text = (d / ".uak/MANIFEST").read_bytes()
        lines = text.decode().splitlines()
        expect(re.fullmatch(r"# end: \d+ files", lines[-1]) is not None, "the manifest ends with its count line: " + lines[-1])
        late = lines[-2][41:]                                   # the last file it lists
        rel = PATCHED if kind in ("a line missing", "crlf") else ".uak/" + late
        edit(d, rel)
        mine = (d / rel).read_bytes()
        damaged = {"truncated": text[:len(text) // 2],
                   "garbage": b"\x00\xff not a manifest\n",
                   "no valid line": b"abc bin/uak\n# end: 1 files\n",
                   "a line missing": "".join(ln + "\n" for ln in lines if not ln.endswith(" bin/lib/tests.sh")).encode(),
                   "crlf": text.replace(b"\n", b"\r\n")}[kind]
        (d / ".uak/MANIFEST").write_bytes(damaged)
        before = set(saved_dirs(d))
        out = update(r, root, d)
        new = [p for p in saved_dirs(d) if p not in before]
        copy = new[0] / rel[len(".uak/"):] if len(new) == 1 else None
        expect(copy is not None and copy.read_bytes() == mine, "%s: the changed file is saved (%s): %s" % (kind, new, out[:1200]))
        if kind == "crlf":
            expect("Could not check" not in out and len(shown(out, "      " + PATCHED)) == 1, "crlf: checked as usual: " + out[:1200])
        else:
            line = [ln for ln in out.splitlines() if "Could not check" in ln]
            expect(len(line) == 1 and ".uak/MANIFEST is damaged" in line[0] and "saved them whole" in line[0], "%s: said: %s" % (kind, out[:1200]))
            expect(all((new[0] / p).is_dir() for p in PARTS), "%s: the six folders, whole" % kind)
        seen.append(kind)
    return ", ".join(seen)


def a_tag_comparison_says_so_and_skips_the_kits_own_lines(r):
    """A project installed from an unreleased commit whose VERSION equals a tag got every file the kit changed since the tag
    named (23 of 24 false in the review of UAK-259), and a patch that would put older kit lines back, without a word."""
    root = kit_copy(r, "unreleased")
    version = (root / "kit/.uak/VERSION").read_text(encoding="utf-8").strip()
    commit_kit(r, root, "release", tag="v" + version)
    later = [".uak/docs/LOOPS.md", ".uak/docs/WHY.md", ".uak/modes/sprint.md"]
    for rel in later:
        edit(root / "kit", rel, "\nA line of a commit after the tag.\n")
    (root / "kit/.uak/docs/BRIEF.md").write_text("A file added after the tag, removed again before the next version.\n", encoding="utf-8")
    commit_kit(r, root, "unreleased")
    root, d = fresh(r, "unreleased", root)
    (d / ".uak/MANIFEST").unlink()
    edit(d)
    for rel in later:
        edit(root / "kit", rel, "\nA line of the next version.\n")
    (root / "kit/.uak/docs/BRIEF.md").unlink()
    commit_kit(r, root, "next")
    out = update(r, root, d)
    names = [ln.strip() for ln in out.splitlines() if ln.startswith("      .uak/")]
    expect(names == [PATCHED], "only the team's change is named: %s %s" % (names, out[:1500]))
    caveat = shown(out, "Compared with the tag v%s, not with what this project installed" % version)
    warn = shown(out, "Read it before applying it")
    expect(len(caveat) == 1 and len(warn) == 1 and warn[0] < shown(out, "To apply them to the new files: ")[0],
           "the tag is said, and the warning comes before the apply command: " + out[:1500])
    return "1 name of 1 change (%d later kit files skipped)" % (len(later) + 1)


def links_deletions_and_odd_names_are_named(r):
    """A kit file replaced by a link, a kit file and a whole folder deleted, and a file name with an ESC byte: each is named
    (the name cleaned), the link and the file are saved as they were, and nothing saved is listed as the kit's."""
    if os.name == "nt":
        return "SKIP on Windows this case only named deleted files and folders (its link and ESC rows never ran there): that a file is absent is the same test on every system; Linux and macOS run all of it (UAK-384: Windows time)"
    root, d = fresh(r, "odd")
    (d / ".uak/docs/WHY.md").unlink()
    shutil.rmtree(d / ".uak/stacks")
    nt = os.name == "nt"
    if not nt:      # Windows: no ESC in a file name, and a link needs a privilege the runner lacks
        (d / ".uak/docs/ours\x1b[31mred.md").write_text("ours\n", encoding="utf-8")
        (d / PATCHED).unlink()
        os.symlink("../../PROJECT.md", d / PATCHED)
    mode = d / ".uak/docs/CLI.md"                              # the mode bit alone: the install sets modes itself
    mode.chmod(0o755)
    out = update(r, root, d)
    expect("\x1b" not in out, "no raw control byte reaches the terminal: %r" % out[:1500])
    dl = shown(out, "deleted here; this update puts them back")
    expect(len(dl) == 1 and len(shown(out, "      .uak/docs/WHY.md")) == 1 and len(shown(out, "      .uak/stacks/")) == 1
           and shown(out, "      .uak/stacks/")[0] > dl[0], "the deleted file and folder, each once: " + out[:1500])
    expect(".uak/docs/CLI.md" not in out, "a mode bit alone is quiet: " + out[:1500])
    listed = (d / ".uak/installed-files.txt").read_text(encoding="utf-8")
    expect("local-patches" not in listed, "saved copies are not the kit's files")
    if nt:
        return "deletions named, saved copies unlisted; link and ESC name not tried (Windows)"
    expect(len(shown(out, "      .uak/docs/ours?[31mred.md  (added here")) == 1, "the name, cleaned: " + out[:1500])
    expect(len(shown(out, "      " + PATCHED + "  (a link here)")) == 1, "the link is named: " + out[:1500])
    saved = saved_dirs(d)
    expect(len(saved) == 1 and (saved[0] / "docs/ours\x1b[31mred.md").read_text(encoding="utf-8") == "ours\n", "saved under its true name")
    expect(os.readlink(saved[0] / "bin/lib/tests.sh") == "../../PROJECT.md", "the link saved as a link")
    return "link, deletions and ESC name named; saved copies unlisted"


def an_update_names_a_patched_kit_file(r):
    root, d = fresh(r, "names")
    edit(d)
    edit(d, ".uak/PROJECT.md", "\n# ours\n")                 # project data: never the kit's
    crlf = d / ".uak/docs/CLI.md"                              # the kit's own file with Windows line endings
    crlf.write_bytes(crlf.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    new = root / "kit/.uak/docs/CLI.md"                       # the kit moved on since this project was installed
    new.write_bytes(new.read_bytes() + b"\nA new line of the next version.\n")
    out = update(r, root, d)
    hit = shown(out, "      " + PATCHED)
    expect(len(hit) == 1, "the patched file is named once: " + out[:1500])
    expect(len(shown(out, "were changed here")) + len(shown(out, "was changed here")) == 1, "the list is printed once: " + out[:1500])
    expect(".uak/docs/CLI.md" not in out, "a CRLF copy of an unedited file is not a patch: " + out[:1500])
    expect("PROJECT.md" not in out.split("+ .uak/")[0], "project data is not a patch: " + out[:1500])
    expect(hit[0] < shown(out, "+ .uak/ (engine")[0], "named before the folders are replaced")
    expect("replaces .uak/bin" in out and "saved whole" in out, "says what happens to it: " + out[:1500])
    expect(b"uak-259 marker" not in (d / PATCHED).read_bytes(), "the kit's version took its place")
    return "named once, before the replace"


def a_removed_part_or_missing_file_is_not_a_patch(r):
    if os.name == "nt":
        return "SKIP that a missing file or folder is not a patch is the same test on every system (the file is absent); Linux and macOS run it, and Windows runs the comparison in the cases that name patched files (UAK-384: Windows time)"
    root, d = fresh(r, "gone")
    (d / ".uak/bin/lib/tests.sh").unlink()
    shutil.rmtree(d / ".uak/stacks")
    out = update(r, root, d)
    expect("changed here" not in out, "a missing file is not a patch: " + out[:800])
    return "quiet"


def the_printed_commands_work_as_pasted_per_kind(r):
    """The apply command when the next kit deleted one patched file and renamed another (git apply is all or nothing without
    --reject), the compare command for a kit file, and the put-back command for a file the team added, listed first."""
    root = commit_kit(r, kit_copy(r, "kinds"))
    root, d = fresh(r, "kinds", root)
    edit(d)
    edit(d, ".uak/docs/COSTS.md")                          # the next kit deletes it
    edit(d, ".uak/docs/GRAPH.md")                          # the next kit renames it
    (d / ".uak/bin/aaa-ours.sh").write_text("echo ours\n", encoding="utf-8")   # the team's own file, first in the list
    (root / "kit/.uak/docs/COSTS.md").unlink()
    (root / "kit/.uak/docs/GRAPH.md").rename(root / "kit/.uak/docs/GRAPH-2.md")
    commit_kit(r, root, "next kit")
    mine = (d / PATCHED).read_bytes()          # with CRLF on Windows, where the runner checks the kit out with CRLF
    out = update(r, root, d)
    expect(len(shown(out, "      .uak/docs/COSTS.md  (the new kit has no such file)")) == 1, "said: " + out[:1500])
    copy = [p for p in saved_dirs(d)][0] / "bin/lib/tests.sh"
    expect(copy.read_bytes() == mine, "the saved copy is the team's file byte for byte (CRLF kept)")
    res, cmd = paste(r, out, "To apply them to the new files: ", r.scratch)
    expect(b"uak-259 marker" in (d / PATCHED).read_bytes(), "the change that can apply is applied: %s %s" % (cmd, res.stderr))
    expect("docs/COSTS.md" in res.stderr and "docs/GRAPH.md" in res.stderr, "and the two it cannot are named: " + res.stderr)
    res2, cmd2 = paste(r, out, "compare by hand: ", r.scratch)
    # Git for Windows may warn that the saved copy has CRLF (the project's .gitattributes says eol=lf): a warning, not a failure
    errors = [ln for ln in res2.stderr.splitlines() if ln.startswith(("fatal", "error")) or "Could not access" in ln]
    expect(res2.returncode in (0, 1) and not errors and "tests.sh" in cmd2, "the compare command works: %s %s" % (cmd2, res2.stderr))
    res3, cmd3 = paste(r, out, "To put back one the new kit does not have: ", r.scratch)
    expect(res3.returncode == 0 and (d / ".uak/bin/aaa-ours.sh").read_text(encoding="utf-8") == "echo ours\n",
           "the put-back command works for the added file: %s %s" % (cmd3, res3.stderr))
    return "apply --reject applies one, names two; compare and put-back run"


TESTS = [an_update_names_a_patched_kit_file, a_removed_part_or_missing_file_is_not_a_patch, the_printed_commands_work_as_pasted_per_kind,
         an_unpatched_update_is_quiet, a_file_added_to_a_kit_folder_is_named_and_saved, an_update_that_cannot_check_saves_the_folders_whole_first,
         a_damaged_manifest_is_checked_only_where_it_covers, a_tag_comparison_says_so_and_skips_the_kits_own_lines, links_deletions_and_odd_names_are_named]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak-local-patches-more-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                skip = note.startswith("SKIP")
                skipped += skip
                print("%s %s (%s, %.2fs)" % ("SKIP" if skip else "PASS", test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("UPDATE_LOCAL_PATCHES_MORE_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skipped))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
