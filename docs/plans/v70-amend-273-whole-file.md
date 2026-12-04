# v7.0 flow amend: UAK-273 holds the whole of scripts/ci_select.py

## UAK-273 · A push that changes only documents runs the checks, not the matrix

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, scripts/ci_select.py, AGENTS.md, kit/.uak/tests/test_ci_docs_only.py, kit/.uak/tests/timings/test_ci_docs_only.txt
- **Reads:** scripts/kit_lint.py, scripts/kit_hashes.py, scripts/gen_harness.py, kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_readme.py
- **Test-First:** yes
- **Acceptance:**
  - every push to main starts the whole matrix, 24 jobs on Linux, macOS and Windows, a plan or a `.md` included: `decide` gives `full` to every push of main that no train candidate tested, and a push has no list of changed files (`changed = []` in `main`; read 2026-12-03). On 2026-12-02 five such runs queued in one afternoon, and no merge lands while main is not green. After: a push of main, and a pull request, whose every changed file is a document run tier `docs`: discover and one Linux job that runs `scripts/kit_lint.py` (it checks the pages with `gen_pages.py --check`), `scripts/kit_hashes.py --check` and `scripts/gen_harness.py --check`; no suite and no Windows job. `ci` passes when discover and that job succeeded (the gate is told what the tier planned, as for `tested`)
  - a document is a file under `docs/` or a `*.md` at the top of the repository that no test file and no check of kit_lint reads. The rule asks the selector of `smoke --affected` (`_affected`): a file it answers with a test name is not a document (test_readme.py reads README.md). A test that reads such files by a glob is found by the hand-in's search, shown with its command, and the rule keeps those files out
  - nothing under `kit/` is ever a document: those files are installed into projects and hashed in `kit/.uak/settings/known-files.txt`, and agents and tests read `kit/AGENTS.md` and `kit/.uak/docs/*`. Nothing else outside `docs/` and the top-level `*.md` is one either (the installer, the plugin, the pages, the scripts, the tests, the examples, the workflows). One changed file that is not a document gives the tier of today; a deleted document counts as a changed document
  - a push's changed files are `before..after` of the event, passed to the step through `env:`, never through `${{ }}` inside `run:`. A `before` of all zeros, one that is not in the fetched history (a force push) or any failure of the diff runs the whole matrix, as today
  - a push of a tag, of a `uak-train/**` branch (the train's candidate is tested whole, documents or not), a manual run, the label `ci-full`, a change to the workflow or the selector, and a push of main that a candidate tested (`tested`) run what they run today
  - a run of tier `docs` on main never closes the issue "main is red at SHA": a push of documents on a red main leaves the code red. Only a run whose matrix ran on that code closes it (tier `full` or `tested`)
  - the run's summary says in one line why the tier is `docs`, with the number of files; rule 8 of the root AGENTS.md says the tier in one sentence
  - the cases of test_ci_tiers.py and test_ci_shards.py pass unchanged
  - the rule for a document needed more helpers and constants in scripts/ci_select.py than the Paths named (the author, 2026-12-03): the task holds the whole file, which no other open task touches
- **Tests:** a_docs_only_push_runs_the_checks_only, a_docs_only_pull_request_runs_the_checks_only, a_document_a_test_reads_keeps_the_tier, a_kit_file_is_never_a_document, a_train_candidate_of_documents_runs_whole, an_unreadable_before_runs_the_whole_matrix, the_docs_tier_turns_ci_green, a_docs_run_never_closes_the_red_main_issue
- **Verify:** `python3 kit/.uak/tests/test_ci_docs_only.py && python3 kit/.uak/tests/test_ci_tiers.py`
- **Next step:** `decide` and `main` of scripts/ci_select.py; the `pick` step, the `if:` of `suite` and `windows`, and `needs` of `ci` and `red-main` in .github/workflows/test.yml; `plan_issue` (who closes the issue)
