# v7.1 amend: UAK-350, the regeneration step finds the real folder too

A real node_modules is not in the list of links that step reads.

## UAK-350 · A Next.js package gets a real node_modules folder in the merge gate's candidate, so Turbopack serves it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#rm_regenerate,#rm_link_dir,#new:rm_gate_node_copy, kit/.uak/tests/test_gate_node_next.py, kit/.uak/tests/timings/test_gate_node_next.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_log,#rm_run_smoke, kit/.uak/bin/lib/smoke-init.sh#smoke_detect, kit/.uak/tests/test_gate_reasons_way_out.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (four black box notes of 2026-12-11, one Next.js project on v6.13, from Claude Code and from Cursor; read on main 0349420 on 2026-12-15): "merge gate links node_modules into its temp candidate (review-merge.sh rm_link_dir); Next 16 Turbopack refuses a node_modules symlink outside the project root, so next dev answers 500 and every web task fails smoke", and from the second harness "every merge goes to a human". On main `rm_gate_node` still gives each package.json whose lockfile matches a link made by `rm_link_dir`: `ln -s "$1" "$2"` (a junction on Windows), pointing into the worktree or the main checkout, outside the candidate
  - after: a package (any of the package.json files `rm_gate_node` reads today, up to two levels deep) whose `dependencies` or `devDependencies` name `next` gets a real folder inside the candidate, never a link: `npm ci` when its lockfile is package-lock.json and npm is on PATH; otherwise a copy of the same-lockfile node_modules (copy-on-write where the system has it: `cp -c` on macOS, `cp --reflink=auto` on GNU; `cp -R` elsewhere). gate-node.log says which way and how many seconds it took; a folder that could not be made is one line there, and the gate's reason quotes it through `rm_gate_log` as today
  - every other package keeps the link, as today (test_gate_reasons_way_out.py passes unchanged)
  - the test runs the gate's node step with a stand-in `npm` on PATH (it writes a marker file and exits 0) and a package.json that names next: the candidate's node_modules is a directory and not a link, and the log names npm ci; with no npm, it is a copy; a package without next is still a link
  - the merge goes to the human (this task changes the gate's library)
  - (amend 2026-12-23, from the author's report) (1) the regeneration of a `Generated:` file after a conflict (`rm_regenerate`) also finds the node_modules of a Next package, which is a real folder now and not in the list of links: it had one before this task. The cleanup prints no error for it and never removes anything through a link. (2) Kept, as the author did: both `npm ci` calls of the gate pass `--prefix .`, so that a member of an npm workspace never empties the node_modules of the checkout through the gate's link (seen on main with npm 10.8.2). (3) Kept: when `npm ci` fails, the copy is tried, and the log says both. (4) Not here: a workspace member with no lock file of its own that names `next` keeps the link; the hand-in and WHY say so where the gate's folders are described, or a follow-up does
- **Tests:** a_regenerated_file_finds_the_real_folder, a_next_package_gets_a_real_folder, a_next_package_without_npm_is_copied, other_packages_keep_the_link, the_log_says_how_the_folder_was_made
- **Verify:** `python3 kit/.uak/tests/test_gate_node_next.py && python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** the `for src in "$ROOT/${d:+$d/}" "$RM_MAIN/${d:+$d/}"` loop of `rm_gate_node`: read the package.json for `"next"` before it calls `rm_link_dir`
