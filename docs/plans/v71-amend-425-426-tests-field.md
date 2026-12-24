# v7.1 amend: UAK-425 and UAK-426 mend a case that exists

`Tests:` names the cases a branch adds. These two tasks mend one that main already has, so the field is empty and the criteria name the case.

## UAK-425 · smoke_runs_only_its_shard passes when other tests run beside it, or names why not

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_ci_shards.py#smoke_runs_only_its_shard,#smoke, kit/.uak/tests/timings/test_ci_shards.txt
- **Reads:** kit/.uak/bin/smoke, kit/.uak/bin/lib/tests.sh
- **Test-First:** no (a flake: the cause is found first)
- **Acceptance:** what was seen (follow-up 103; read on main 0349420e1 on 2026-12-15): the case failed twice on the maintainer's machine with "the shard must pass: rc 1" while other test files ran, and passes alone; its message shows the last 600 characters of smoke's output only (line 78), which did not name the failing file. Not played here (no suites on this machine), after: on a red, the message names the shard file that failed and its own last lines; the cause is found and fixed in these regions (a time bound of the nested run, its temporary folder, or its port); if it lies in kit/.uak/bin/smoke, the author asks for that file to be added, with the reason, the hand-in shows 10 runs in a row green with two other test files running beside it
- **Tests:** None
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `smoke(r, tests)` in test_ci_shards.py: what it passes to the nested run

## UAK-426 · flow_has_the_ten_screens waits for the close button to be ready, and says what it saw when it is not

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_setup_guide.py#flow_has_the_ten_screens, kit/.uak/tests/timings/test_setup_guide.txt
- **Reads:** kit/.uak/bin/lib/setup.py, pages/
- **Test-First:** no (a flake: the cause is found first)
- **Acceptance:** what was seen (follow-up 89; read on main 0349420e1 on 2026-12-15): one timeout on Linux CI, run 47505373391: `#close-wizard` stays disabled while `/api/close` is awaited, and the case clicks it (line 236), after: the case waits, within a bound of 30 s, until the button is enabled, and on a timeout prints the button's state and the last answer of `/api/close`; if the page keeps the button disabled after `/api/close` answered, that is a bug of the page, named in the hand-in for its own task, the hand-in shows 20 runs in a row green on Linux
- **Tests:** None
- **Verify:** `python3 kit/.uak/tests/test_setup_guide.py`
- **Next step:** the `page.click("#close-wizard")` of the flow
