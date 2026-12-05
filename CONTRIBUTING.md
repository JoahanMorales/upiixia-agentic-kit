# Contributing

Thanks for helping agent teams ship faster. The kit lives in `kit/`; `install.sh` copies it into projects.

## Your first pull request

You do not need to be on the team, a task id or a plan. The maintainers' own work goes through the kit's merge gate (plans,
tasks, a reviewer who is not the author); a pull request from a fork is read by a maintainer instead.

1. **Pick an issue.** Each open issue ends with a "How to contribute" paragraph that names the files to touch and when it is done.
   A change with no issue is welcome too: say in the pull request what you saw and how to see it.
2. **Fork, branch from `main`, keep the change small**: the files the issue names, and nothing else.
3. **Add a test that fails without your change** (rule 2 below). Add cases; do not change or delete the lines of a test that exists.
4. **Before you push, run these** from the root of the repository:
   ```bash
   python3 scripts/gen_pages.py     # only if you edited a part under pages/: it rebuilds the page under kit/.uak/bin/lib/
   python3 scripts/kit_lint.py      # must end with KIT_LINT_PASS
   ```
   **Never commit `kit/.uak/settings/known-files.txt` in a pull request**: the merge gate writes it into every merge, and CI
   writes it for your pull request's merge result before the tests (UAK-311: every merge changed that one sorted list, so
   every other open pull request conflicted and its CI did not run). You may run `python3 scripts/kit_hashes.py` locally so
   the tests read a current list; leave the change out of your commits. A branch that already has it changed puts back
   main's copy with `git checkout origin/main -- kit/.uak/settings/known-files.txt` (after `git fetch origin`), then commits.
5. **Run the test file you touched**, for example `python3 kit/.uak/tests/test_dashboard_truth.py`. The whole suite takes tens of
   minutes on a laptop; CI runs it for you.
6. **Open the pull request.** No attribution lines of tools in commits or in the description (`Co-Authored-By` of an assistant,
   "Generated with …").

What happens next:
- **CI waits for a maintainer the first time.** GitHub holds the workflows of a first-time contributor until a maintainer
  approves the run. Nothing is wrong with your pull request while it says so.
- A pull request runs the first tier of CI: Linux and Windows, no macOS (macOS runs on `main` after the merge). A maintainer
  adds the label `ci-full` when the whole matrix (Linux, macOS, Windows) is needed on the pull request.
- A maintainer may add a small commit on top of yours (regenerated files, a line of style). When the fork cannot be written to,
  your commits are carried, unchanged and under your name, in a branch of this repository; your pull request then shows as merged.

## Quick loop
```bash
git clone https://github.com/JoahanMorales/upiixia-agentic-kit && cd upiixia-agentic-kit
python3 kit/.uak/tests/test_v3.py                 # a fast suite: plan, deps, leases, guard, graph, loop
python3 scripts/kit_lint.py                       # the kit's own rules
cd kit && bash .uak/bin/smoke --package-only      # everything, with real Git and bare remotes, no network: tens of minutes
```

## Rules for a mergeable PR
1. **Evidence.** A new rule cites the incident or data behind it in `kit/.uak/docs/WHY.md`.
2. **Tests.** An engine change (`kit/.uak/bin/`) adds a test in `kit/.uak/tests/` that fails without it.
3. **Portability.**
   - Bash 3.2 (macOS) and POSIX tools; no jq.
   - **No awk `{n}` intervals** (mawk ignores them); use `grep -E`.
   - No `gensub` and no arrays of arrays.
4. **Tokens.** `kit/AGENTS.md` stays at 100 lines or fewer. Prefer one imperative line per rule. Detail goes in `.uak/docs/`.
5. **Skills.** Pin the commit, review the content, include the LICENSE and record it in `kit/.uak/skills/SOURCES.md`. Skills that fetch instructions at runtime are rejected.
6. **English** in code, messages and docs. Conventional commits (`feat:`, `fix:`, `docs:`…).

## Great first contributions
- A stack preset in `kit/.uak/stacks/<name>/` (STACK.md + skills + smoke command).
- A retro from your hackathon in `docs/retro/`, with numbers. It is the best way to improve the rules.
- New `uak graph` checks (for example, two wave-1 tasks sharing Paths) or `uak loop` features.

Security issues: see [SECURITY.md](SECURITY.md). Please don't open a public issue.

## Releasing (maintainers)
1. `kit/.uak/VERSION`, `server.json`, `.claude-plugin/plugin.json` and `marketplace.json` get the new version; `CHANGELOG.md` gets the entry.
2. README (the version paragraph), `llms.txt`, `docs/HACKATHON.md` and `docs/media/demo.svg` mention what changed. The banner is
   regenerated from the tutorial's drawing: `cd docs/video && npm run readme -- DIR`, then `python3 scripts/make_media.py --from DIR`
   (copies `banner.png` and the other README art into `docs/media/` and writes `banner.version` from `VERSION`; `kit_lint` fails when they differ).
3. The kit's default design prior is regenerated from the maintainers' taste profiles and its evidence line goes into the
   CHANGELOG entry: `python3 scripts/design_prior.py --from ~/.uak/taste/<maintainer>.json [--from …]` (UAK-075: only traits
   picked in 2+ projects enter; stylistic genes need 3).
4. `python3 scripts/kit_hashes.py` after `git add`, then `python3 scripts/kit_lint.py` and the full `bash .uak/bin/smoke`.
5. Tag only after every CI run of the release commit is green (Linux, macOS, Windows), then check the tag's runs too.
