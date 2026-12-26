# worklog/WL-1798262751-codex-mac-UAK-499-hack.RauqAF.md · UAK-499

## Live summary
- Done: PR #456 at 4e8774125647b64b1823b9a3dcb7b59d80748649. RED_OK before the fix, Chromium 409 then 200 in English and Spanish, Node owner and blocked reason, 49 neighbor cases, gen_pages --check and kit_lint passed on macOS.
- Decision: Remember only refused close controls while busy and enable them on the next idle render. Preserve the running phase owner.
- Why: The close button stayed disabled after a busy refusal in run 51876232065.
- Failing: None locally. CI pending.
- Commands: python3 kit/.uak/tests/test_wizard_close_again.py, python3 scripts/gen_pages.py --check, python3 scripts/kit_lint.py
- Next: Wait for Linux and Windows in run 51903756703, then uak done UAK-499 with draft PR #456 per message 2899.

## History
- 1798262751 | CLAIMED | codex-mac | claim; next: Reproduce the 409 in Chromium before changing action() and regenerating the setup page.; lessons shown #26,#20,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798263427 | CLAIMED | codex-mac | checkpoint; next: Wait for Linux and Windows in run 51903756703, then uak done UAK-499 with draft PR #456 per message 2899. | Harness: codex | Model: gpt-6.3-astra
