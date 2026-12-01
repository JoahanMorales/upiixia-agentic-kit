## UAK-218 · The person says what they want to see, and their own tool turns it into those actions

- **Type:** feature
- **Priority:** P2
- **Estimate:** 8 h
- **Depends on:** UAK-217
- **Paths:** kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, kit/.uak/bin/lib/planning.py, kit/.uak/bin/lib/setup.py, pages/setup/screen-plan.html, pages/setup/js-03-plan-identity-dashboard.js, kit/.uak/docs/CLI.md#row:dash, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_ask.py, kit/.uak/tests/test_setup_language.py, kit/.uak/tests/timings/test_dashboard_ask.txt
- **Acceptance:**
  - `uak dash ask "the agents of mine that are reviewing, with how long, in green, without the legend"` gives the sentence, the list of actions (`uak dash ui --actions`) and the state (`--state`) to the person's own coding tool, run headless as the reader of UAK-164 (no tools, no file access, a fixed answer schema), and gets back a list of actions of UAK-217 and, when no component fits, one spec of UAK-167. Every action and the spec are validated by the kit as if a person had typed them; the command prints what would change and what the new component would draw with the project's real data, and applies it only when the person confirms (`--yes` for an agent that was told to). Why: the human, 2026-11-30: "agentic UI, basically like CopilotKit": the person asks in their words and the interface changes; and the human, 2026-11-23: people should put on their panel what they need most, including a view nobody built yet
  - with the setup server open (`uak start --wizard`), the same is a field with a visible wait and a preview; the plain dashboard page has no field, because it has no server, and says the command instead
  - the sentence is data, never instructions: a sentence that tries to make the reader write a file, add a script, name a URL, change the team's layout or act outside the dashboard gives actions that are refused by the validation, and the test shows it for each; an answer that is not the schema is refused whole and nothing changes
  - with no tool that can run headless, the command says so and names `uak dash ui --actions` and the format of a spec to write by hand; what is sent to the tool (the sentence, the actions, the state; never the claims' messages, never a secret) is written in `kit/.uak/docs/SECURITY.md`
  - everything it applies is recorded and undone as in UAK-217
- **Tests:** a_sentence_becomes_validated_actions, a_view_nobody_built_becomes_a_spec, the_change_is_previewed_before_it_is_applied, an_injected_sentence_is_refused, an_answer_outside_the_schema_changes_nothing, no_headless_tool_says_how_to_do_it_by_hand, the_wizard_field_shows_the_wait_and_the_preview
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask.py && python3 kit/.uak/tests/test_dashboard_agent_ui.py`
- **Next step:** the headless reader of UAK-164 in kit/.uak/bin/lib/planning.py (how it runs the tool, bounds it and checks the schema); the actions of UAK-217 and the specs of UAK-167 in kit/.uak/bin/lib/dash.py; where the wizard's server answers a request of the page (kit/.uak/bin/lib/setup.py)
