# v7.1 amend: UAK-499, the close button of the wizard

Why: test_setup_guide was red in run 51876232065 (2026-12-25) with "#close-wizard is not enabled after 30 s; the server is idle; the last answer of /api/close: 409". UAK-426 taught the test to wait; the page kept the defect.

## UAK-499 · Close the wizard, pressed while an action runs, can be pressed again when it ends

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-426
- **Paths:** pages/setup/js-05-requests-feedback.js, kit/.uak/bin/lib/setup.html, kit/.uak/tests/test_wizard_close_again.py, kit/.uak/tests/timings/test_wizard_close_again.txt
- **Reads:** pages/setup/js-02-status-plan.js, pages/setup/js-09-prepare-boot.js, kit/.uak/bin/lib/setup.py, kit/.uak/tests/test_setup_guide.py
- **Test-First:** yes
- **Acceptance:**
  - What happens today: "Close the wizard" is pressed while an action or the check on load runs; /api/close answers 409 and says so; `action()` leaves the button disabled because the phase is busy, and nothing enables it when the phase ends. The person has to reload the page.
  - After: when the running action ends, the button can be pressed again without a reload, and pressing it closes the wizard. The message of the 409 is still shown next to the button while the action runs, in English and in Spanish.
  - Every other button that `action()` leaves disabled while a phase runs behaves as before: only a button whose own phase is over is enabled, and one that waits for an earlier step stays blocked with its reason.
  - setup.html is generated with `python3 scripts/gen_pages.py`, never by hand.
- **Tests:** a_refused_close_can_be_pressed_again, other_buttons_keep_their_state
- **Verify:** `python3 kit/.uak/tests/test_wizard_close_again.py`
- **Next step:** `action()` in pages/setup/js-05-requests-feedback.js and `closeWizard`
