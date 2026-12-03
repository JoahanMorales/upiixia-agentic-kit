# Existing tests a human allowed to change (uak allow --tests)

Append-only. Format: - ID | epoch | human | reason. Why: a test is a spec; changing one is a human decision.

- UAK-068 | 1794533900 | JoahanMorales | gene count 8 to 9 (stage gene)
- UAK-082 | 1794637977 | JoahanMorales | flake de Windows en la limpieza
- UAK-083 | 1794676817 | JoahanMorales | premisas que cambian con el tope de three.js y las fuentes distintas
- UAK-141 | 1795300954 | JoahanMorales | the minimal-count assertions compare against the bound with its 15% margin; calibrated from real Windows runs (one shard took 26m36s of 25)
- UAK-144 | 1795382352 | JoahanMorales | the Windows table is now in measured Windows seconds, the bound is 30 min (test_flaky_guard alone takes 25 min on Windows), WINDOWS_SCALE is gone
- UAK-150 | 1795392855 | JoahanMorales | twenty_runs_under_load and its assertion line moved unchanged from test_flaky_guard.py to test_flaky_guard_race.py; the MEASURED_* anchors in test_ci_shards.py got new values for the two files
- UAK-152 | 1795434435 | JoahanMorales | 19 jobs: los tests del asistente no caben en 9 grupos de Windows
- UAK-153 | 1795451178 | JoahanMorales | el token ya no se imprime y el nombre es la identidad de git; cuatro tests de asistente se ajustan a eso
- UAK-154 | 1795451182 | JoahanMorales | 99.0.0 ahora es version mayor y bloquea; cuatro lineas de tests publican una version de la misma mayor
- UAK-156 | 1795476545 | JoahanMorales | la tarea quita el temporizador de 60 s que test_dashboard_profiles.py:137 exige
- UAK-158 | 1795494033 | JoahanMorales | el asistente usa los tokens del panel y marcas SVG; cuatro líneas de test leían la paleta vieja y el glifo ✓
- UAK-159 | 1795502193 | JoahanMorales | el flujo pasa a diez pantallas; los tests de Dylan describen el flujo anterior
- UAK-160 | 1795502196 | JoahanMorales | el español se escribe desde códigos; los tests comparan frases traducidas
- UAK-162 | 1795502200 | JoahanMorales | el panel se rediseña según la maqueta; los tests leen la estructura anterior
- UAK-191 | 1795537986 | JoahanMorales | dos casos de test_ci_tiers leen la tabla viva y tres casos fijan el tope en 19 trabajos
- UAK-197 | 1795625101 | JoahanMorales | mueve casos del hook a otro archivo sin cambiarlos y sube a 12 los bloques de Windows en tres casos
- UAK-165 | 1795625127 | JoahanMorales | la enmienda 12 subió el límite de peso de la página a 256 KiB
- UAK-205 | 1795905781 | JoahanMorales | las dos aserciones se movieron a una función nueva sin cambiar lo que comprueban
- UAK-166 | 1795985083 | JoahanMorales | the bound of dash.html goes from 256 to 320 KiB, as the amend v612-amend-166-size.md says
- UAK-163 | 1795992400 | JoahanMorales | the join screen is written like the other screens, so the order assertion of the ten setup screens leaves it out
- UAK-214 | 1796063678 | JoahanMorales | the changed lines are clean-ups that signal a process by number, not assertions; kill_if_alive replaces the check-then-kill that raced (the first criterion of the task)
- UAK-221 | 1796072691 | JoahanMorales | two lines call another helper with a longer stated wait; the assertion (status 200) is the same
- UAK-217 | 1796083028 | JoahanMorales | the one changed line is the bound of dash.html, 320 KiB to 384 KiB, asked by the task's own criterion (the human said on 2026-11-30 to raise it)
- UAK-220 | 1796083046 | JoahanMorales | dash.py leaves the example loop of released_set_matches_the_source_chain; ledger_py.py stays; the rule and the equality assertion are unchanged
- UAK-216 | 1796105749 | JoahanMorales | the one changed line is the assertion of hidden_parts_leave_the_picture that required the chip visible; the task's criterion says to replace it with the new rule (a hidden title takes its chip), and a_hidden_title_takes_its_chip asserts that rule
- UAK-226 | 1796144960 | JoahanMorales | the one changed line is the assertion of a_task_without_reads_is_unchanged that regions.py never starts at a hand-in; it is narrowed to the check of Reads (regions.py reads), which is what the case is about; the hand-in now starts regions.py written once to narrow the reserve
- UAK-230 | 1796189060 | JoahanMorales | One line of the_humans_own_layout_survives_an_agents_change: lay.carry(pg, [key]) now carries the second key the page writes in the same change (uak-agent-own), which Chromium may not have flushed at the reload; the assertion itself is unchanged. The TESTS list gains the new case.
- UAK-228 | 1796190447 | JoahanMorales | Two existing lines, one in test_ci_tiers.py and one in test_ci_shards.py, pinned the workflow's push trigger as [main]; the merge train needs a run for its candidate branches, so both now require exactly [main, 'uak-train/**'] (still failing for any other branch). No other existing test line changes.
- UAK-239 | 1796262868 | JoahanMorales | The one existing line that changes is the env of the harness call in a_forge_answer_cut_short_is_unread: the global UAK_FORGE_READ_SECONDS=1 goes (the bound is now set per cell inside CI_HARNESS: 3 s for hang cells, 120 s for the rest) and FAULT_SLEEP goes from 5 to 8 to stay above the hang bound. No cell or assertion is dropped. Read by Claude under the standing delegation of 2026-12-01.
- UAK-234 | 1796319174 | JoahanMorales | Two cases of test_plan_check.py asserted the bug this task removes: that a region name beyond ASCII (u.py#ñandú, #Árbol.m, row:Ünï, row:Éxito, row:Ñandú, v.py#Ñandú) cannot be written in Paths. They now assert the name is offered as written; the refusal of foo:bar and the still-waits line are kept (on r1.sh); prop_files gains two names the kit still refuses (k:v, p:q) so the property keeps three refusals. Diff read by Claude under the standing delegation of 2026-12-01.
- UAK-244 | 1796331128 | JoahanMorales | claim_is_not_slower: the absolute bound of 300 ms (1 s on Windows) between a claim with ten lessons and one with none becomes the ratio of the two best times of the same run (at most 2.5; the worst seen in CI was 1.97); the docstring, the limit line and the expect line change; the process-count check is untouched and no system is skipped. Diff read by Claude under the standing delegation of 2026-12-01.
- UAK-245 | 1796331618 | JoahanMorales | test_dashboard_checks_pr.py: the dead first main() and the comment and noqa that explained the duplicate go; one main() runs the five cases. test_merge_train.py: the hang cells get a wider margin (bound 3 to 4 s, stub sleep 8 to 10 s, the assertion secs <= 6 to <= 8); no cell or assertion is dropped. Diff read by Claude under the standing delegation of 2026-12-01.
- UAK-242 | 1796332968 | JoahanMorales | test_dashboard_ask_pages.py: five assertions held the old sentence 'applied from another page' (EN and ES), which the server cannot know; they now hold 'is being applied right now' / 'was applied' and that 'another page' is absent. The dead line dash.ui_undo_all = None goes (an acceptance bullet). One click on Discard is made from the page's script instead of Playwright's click, because the page's own poll can hide the button between the two steps (the case failed 5 of 6 on main under load). The list of cases gains the two new ones. Diff read by Claude under the standing delegation of 2026-12-01.
