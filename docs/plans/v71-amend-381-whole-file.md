# v7.1 amend: UAK-381 holds the whole file trailers.sh

The region reader cuts `trailers_pre_push` at its here-document.

## UAK-381 · The AI-line check reads an emoji before the tool, a continued trailer, a second co-author on one line and a tag's message

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_trailers_more_shapes.py, kit/.uak/tests/timings/test_trailers_more_shapes.txt
- **Reads:** kit/.githooks/pre-push, kit/.githooks/commit-msg, kit/.uak/tests/test_commit_msg_trailers.py, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/test_ci_ai_trailer.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1: `. kit/.uak/bin/lib/trailers.sh`, then `trailers_scan_text` on a message whose third line is the shape; follow-ups 32 and 47): exit 0 (passes) for `Generated with 🤖 Claude Code`; for `Co-Authored-By:` with ` Claude <noreply@anthropic.com>` on the next line (git reads a trailer continued by a line that starts with a space); for `Co-authored-by: Ana <ana@x.org>, Co-authored-by: Claude <noreply@anthropic.com>`. Exit 1 (refused) for `Co-authored-by: Bernard <claude.bernard@anthropic.com>`, and for the sentence `Generated with Claude Code and then reviewed by me`, though the guard's own refusal says "a sentence that mentions a tool passes". `trailers_pre_push` reads the commit a pushed tag names (`$lsha^{commit}`), never an annotated tag's own message
  - after: the three first shapes are refused by `trailers_scan_text`, so by the guard, commit-msg, pre-push and CI alike; the two last pass (an address at a tool's domain counts when its name or its local part names a tool or is `noreply`; after "Generated with TOOL", words that are not a link, a version or punctuation make a sentence); a pushed annotated tag whose message holds such a line is refused by pre-push with the tag's name and the way out (`git tag -f -a NAME -m …`, a local move, then push again)
  - what must not change: every case of test_commit_msg_trailers.py, test_guard_ai_trailer.py and test_ci_ai_trailer.py
  - not here: the guard's reading of `git tag -m` and git notes (follow-up 86, the other half of this plan)
  - (amend 2026-12-22, asked by the gate) `trailers_pre_push` holds a here-document whose lines stand at the first column, and the kit's region reader ends the function there, so the function's last lines belong to no region and a change to its closing message was refused at hand-in. The task holds the whole file `kit/.uak/bin/lib/trailers.sh` until it merges; it changes only `TRAILERS_AWK`, `trailers_pre_push` and the two comments that describe them
- **Tests:** an_emoji_before_the_tool_is_read, a_continued_trailer_is_read, a_second_coauthor_on_one_line_is_read, a_person_at_a_tool_domain_passes, a_sentence_after_generated_passes, an_annotated_tag_message_is_read
- **Verify:** `python3 kit/.uak/tests/test_trailers_more_shapes.py && python3 kit/.uak/tests/test_commit_msg_trailers.py`
- **Next step:** `ai_line`, `generated` and `identity` inside `TRAILERS_AWK`; the `refs/tags/*` lines of `trailers_pre_push`
