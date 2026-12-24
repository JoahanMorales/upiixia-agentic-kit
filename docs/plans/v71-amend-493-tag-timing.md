# v7.1 amend: UAK-493, only the timing case of a tag

The follow-up took the paths of UAK-381; it needs one case of one test.

## UAK-493 · The tag timing case bounds the time by the machine's speed, not by one fixed second (follow-up of UAK-381)

- **Type:** follow-up
- **Priority:** P0
- **Depends on:** UAK-381
- **Follow-up of:** UAK-381
- **Paths:** kit/.uak/tests/test_trailers_more_shapes.py#a_tag_of_megabytes_costs_no_more_than_its_text
- **Reads:** kit/.uak/bin/lib/trailers.sh
- **Test-First:** no
- **Freeze-Allowed:** no
- **Acceptance:**
  - what was seen (2026-12-24): main e5b8caecf was red on a slow macOS runner, both runs of `a_tag_of_megabytes_costs_no_more_than_its_text`: mixed identities 4.94 s against 3.89 s and 4.96 against 3.62, over the fixed bound of 1 s more; no code of it had changed since the green run before (4.33 against 3.49). A Windows runner missed the bound by 0.03 s on another branch the same night
  - after: the bound follows the machine: at most 1.55 times what main's program took on the same text plus 0.2 s of CPU (plus 1 s on Windows, where the clock is read and a process costs more to start). Measured the same day: today's code takes 1.17 to 1.37 times on Linux and macOS; the program before UAK-381's fix, which held the message in a variable, takes 1.76 times and stays red
  - nothing else of the case changes: the same texts, the refusal expected of each, two attempts
- **Verify:** `python3 kit/.uak/tests/test_trailers_more_shapes.py --case a_tag_of_megabytes_costs_no_more_than_its_text`
