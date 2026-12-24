#!/usr/bin/env python3
"""UAK-355: `guard agent` reads the subagent's model inside `tool_input` only. Before, it took the first "model" key of the
whole hook input, so a Sonnet subagent launched from an Opus session spent the Opus budget.
A payload that cannot be read whole (cut, malformed, a model that is no text) counts as strong: a failed reading never
skips the budget. Every payload reaches the guard on stdin from a file, as bytes."""
import argparse
import itertools
import json
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

CALLS = itertools.count()
PARENT = "claude-opus-5-5"
UNREAD = "could not be read whole"


def repo(r, name):
    """A Git folder with one agent definition per tier, and a strong budget of 1."""
    d = r.scratch / name
    (d / ".claude" / "agents").mkdir(parents=True)
    (d / ".uak").mkdir()
    r.g(d, "init", "-q")
    (d / ".uak" / "PROJECT.md").write_text("Mode: sprint\nPace: off\nMax-Parallel-Subagents: 6\n"
                                           "Opus-Subagents-Per-Session: 1\n", encoding="utf-8")
    for agent, model in (("design-critic", "sonnet"), ("uak-scout", "haiku"), ("uak-architect", "opus")):
        (d / ".claude" / "agents" / (agent + ".md")).write_text("---\nname: %s\nmodel: %s\n---\n" % (agent, model),
                                                                encoding="utf-8")
    return d


def launch(r, d, payload):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    src = r.scratch / ("p355-%d.json" % next(CALLS))
    src.write_bytes(raw.encode("utf-8"))
    script = 'exec < "$1"; shift; exec "$@"'
    return r.run([r.bash, "-c", script, "_", src.as_posix(), r.bash, str(r.package / ".uak" / "bin" / "guard"), "agent"],
                 cwd=d, allowed=None)


def log(d):
    f = d / ".git" / "uak-agents.log"
    return [" ".join(line.split()[2:]) for line in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


def counted(r, d, payload):
    """The line `TIER TYPE` the guard logs for this payload, on an empty log."""
    for name in ("uak-agents.log", "uak-agents.active"):
        (d / ".git" / name).unlink(missing_ok=True)
    out = launch(r, d, payload)
    expect(out.returncode == 0, "a first launch passes: %d %s\n%s" % (out.returncode, out.stderr[-300:], str(payload)[:300]))
    return log(d)[-1]


def rows(r, d, table):
    for what, payload, want in table:
        got = counted(r, d, payload)
        expect(got == want, "%s: counted as %r, not %r\n%s" % (what, got, want, str(payload)[:400]))
    return "%d payloads" % len(table)


def tool(ti, **top):
    return {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Agent", **top, "tool_input": ti}


def after(ti, session):
    return {**tool(ti), "session": session}


def a_parent_model_is_not_the_subagents(r):
    d = repo(r, "parent")
    p = tool({"subagent_type": "design-critic"}, model=PARENT)
    for n in (1, 2):
        out = launch(r, d, p)
        expect(out.returncode == 0, "launch %d of a sonnet subagent from an Opus session: %s" % (n, out.stderr))
    expect(log(d) == ["balanced design-critic"] * 2, "the log: %r" % log(d))
    # A model given to the subagent wins over the parent's in both directions.
    return rows(r, d, [
        ("haiku given, Opus parent", tool({"subagent_type": "uak-architect", "model": "haiku"}, model=PARENT), "fast uak-architect"),
        ("opus given, haiku parent", tool({"subagent_type": "uak-scout", "model": "opus"}, model="haiku"), "strong uak-scout"),
        ("a parent's model in an object", tool({"subagent_type": "design-critic"}, session={"model": PARENT}), "balanced design-critic"),
    ])


def a_tool_input_model_still_counts(r):
    d = repo(r, "own")
    p = tool({"subagent_type": "design-critic", "model": "opus"})
    first, second = launch(r, d, p), launch(r, d, p)
    expect(first.returncode == 0 and log(d) == ["strong design-critic"], "the first: %r %s" % (log(d), first.stderr))
    expect(second.returncode == 2 and "Opus subagent budget" in second.stderr and "(1/1)" in second.stderr,
           "the second is refused: %d %s" % (second.returncode, second.stderr))
    expect(UNREAD not in second.stderr, "a payload read whole is not called unread: " + second.stderr)
    return "strong, and capped at 1"


def key_order_does_not_matter(r):
    d = repo(r, "order")
    top = {"model": "haiku", "tool_name": "Task", "session_id": "s1"}
    ti = {"model": "opus", "subagent_type": "design-critic", "prompt": "look"}
    table = []
    for keys in itertools.permutations(("model", "tool_name", "tool_input")):
        for inner in (("model", "subagent_type", "prompt"), ("prompt", "subagent_type", "model")):
            full = {**top, "tool_input": {k: ti[k] for k in inner}}
            table.append(("%s / %s" % (keys, inner), {k: full[k] for k in keys + ("session_id",)}, "strong design-critic"))
    spaced = json.dumps(tool(ti, model="haiku"), indent=2)
    table.append(("pretty printed", spaced, "strong design-critic"))
    table.append(("pretty printed, CRLF, last newline", spaced.replace("\n", "\r\n") + "\r\n", "strong design-critic"))
    return rows(r, d, table)


def text_and_nested_objects_are_no_model(r):
    d = repo(r, "text")
    kind = {"subagent_type": "design-critic"}
    want = "balanced design-critic"
    return rows(r, d, [
        ("JSON in the prompt", tool({"prompt": 'use {"model":"opus"} or "tool_input":{"model":"opus"}', **kind}), want),
        ("the word model as a value", tool({"description": "model", "prompt": "opus", **kind}), want),
        ("a prompt that ends in backslashes", tool({"prompt": 'C:\\a\\', "note": '\\"model\\":\\"opus\\"\\\\', **kind}), want),
        ("an object before", tool({"meta": {"model": "opus", "subagent_type": "uak-architect"}, **kind}), want),
        ("objects in a list", tool({"list": [{"model": "opus"}, ["model", "opus"], {}], **kind}), want),
        ("a tool_input in another object", tool(kind, extra={"tool_input": {"model": "opus"}}), want),
        # Decoys behind the subagent's own model, in both directions: the last model read must not win.
        ("strong, a weak object after tool_input", after({"model": "opus", **kind}, {"model": "haiku"}), "strong design-critic"),
        ("weak, a strong object after tool_input", after({"model": "haiku", **kind}, {"model": "opus"}), "fast design-critic"),
        ("strong, a weak object after it inside", tool({"model": "opus", **kind, "meta": {"model": "haiku"}}), "strong design-critic"),
        ("weak, a strong object after it inside", tool({"model": "haiku", **kind, "meta": {"model": "opus"}}), "fast design-critic"),
        ("strong, a null after tool_input", after({"model": "opus", **kind}, {"model": None}), "strong design-critic"),
        ("weak, an object as another's model", after({"model": "haiku", **kind}, {"model": {"id": "opus"}}), "fast design-critic"),
        ("weak, a backslash in another's key", after({"model": "haiku", **kind}, {"a\\b": 1}), "fast design-critic"),
        ("another's subagent_type after", after(kind, {"subagent_type": "uak-architect"}), want),
        ("text and object before, the model after", tool({"prompt": '"model":"haiku"', "meta": {"model": "haiku"}, **kind,
                                                          "model": "opus"}), "strong design-critic"),
        ("braces and brackets in text", tool({"prompt": "}}]{[ \" }", **kind, "model": "opus"}), "strong design-critic"),
    ])


def no_model_reads_the_definition(r):
    d = repo(r, "definition")
    start = {"session_id": "s1", "hook_event_name": "SubagentStart", "agent_type": "design-critic", "model": PARENT}
    return rows(r, d, [
        ("strong definition", tool({"subagent_type": "uak-architect"}, model="haiku"), "strong uak-architect"),
        ("null", tool({"subagent_type": "uak-architect", "model": None}), "strong uak-architect"),
        ("null, no strong definition", tool({"subagent_type": "design-critic", "model": None}), "balanced design-critic"),
        ("tool_input null", tool(None, agent_type="uak-scout"), "fast uak-scout"),
        ("tool_input twice: the last one, as JSON readers do", '{"tool_name":"Agent","tool_input":{"model":"haiku"},'
         '"tool_input":{"subagent_type":"uak-architect"}}', "strong uak-architect"),
        ("empty", tool({"model": "", "subagent_type": "design-critic"}), "balanced design-critic"),
        ("no definition", tool({"subagent_type": "nobody"}, model=PARENT), "inherit nobody"),
        ("no tool_input", {"session_id": "s1", "tool_name": "Agent", "model": PARENT}, "inherit unknown"),
        ("a start event", start, "balanced design-critic"),
        ("a start event with a tool_input", {**start, "tool_input": {"model": "opus"}}, "balanced design-critic"),
    ])


def an_unread_payload_counts_as_strong(r):
    d = repo(r, "unread")
    whole = json.dumps(tool({"subagent_type": "uak-scout", "prompt": 'say \\ "x"', "model": "opus"}))
    cuts = [whole.index(t) + n for t, n in (('"tool_input"', 0), ('"tool_input"', 14), ('uak-scout', 9), ('say', 2), ('\\"x', 1),
                                            ('"model"', 0), ('"model"', 7), ('"opus"', 0), ('"opus"', 3), ('"opus"', 6))]
    cuts.append(len(whole) - 1)
    head = '{"session_id":"s1","tool_name":"Agent","tool_input":'
    bad = [whole[:n] for n in cuts] + [head + t for t in (
        '{"subagent_type":"uak-scout","model":opus}}',
        '{"subagent_type":"uak-scout","model":["opus"]}}',
        '{"subagent_type":"uak-scout","model":{"id":"opus"}}}',
        '{"subagent_type":"uak-scout","model" "opus"}}',
        '{"subagent_type":"uak-scout","model":"\\u006fpus"}}',
        '{"subagent_type":"uak-scout","\\u006dodel":"opus"}}',
        '{"subagent_type":"uak-scout","prompt":"say "model":"haiku" now","model":"opus"}}',
        '{"subagent_type":"uak-scout","list":[{"a":1]}}}',
        '{"subagent_type":"uak-scout","prompt":"x" "n":1}}',
        '{"subagent_type":"uak-scout",model:opus}}',
        '{"subagent_type":"uak-scout"}}{"model":"opus"}',
        '{"subagent_type":"uak-scout",model:"opus"}}',
        '"{\\"subagent_type\\":\\"uak-scout\\",\\"model\\":\\"opus\\"}"}',
        '{"subagent_type":"uak-scout"}}}')]
    bad.append('[{"tool_name":"Agent","tool_input":{"subagent_type":"uak-scout","model":"opus"}}]')
    bad.append('{"hook_event_name":"SubagentStart","session_id":"s1","agent_type":"uak-sc')
    for raw in bad:
        got = counted(r, d, raw)
        expect(got.split()[0] == "strong", "not read whole, yet counted as %r: %s" % (got, raw))
    out = launch(r, d, bad[0])
    expect(out.returncode == 2 and "Opus subagent budget" in out.stderr and UNREAD in out.stderr,
           "the next one is refused and says why: %d %s" % (out.returncode, out.stderr))
    return "%d payloads" % len(bad)


def a_long_prompt_is_read_quickly(r):
    d = repo(r, "long")
    text = ('a "quoted" word, C:\\dir\\ and {"model": "haiku"}\n' * 12000)[:500000]
    t0 = time.monotonic()
    got = counted(r, d, tool({"prompt": text, "subagent_type": "design-critic", "model": "opus"}, model="haiku"))
    took = time.monotonic() - t0
    expect(got == "strong design-critic", "a long prompt before the model: %r" % got)
    expect(took < 20, "a 500 KB prompt took %.1f s" % took)
    return "500 KB in %.1f s" % took


TESTS = [a_parent_model_is_not_the_subagents, a_tool_input_model_still_counts, key_order_does_not_matter,
         text_and_nested_objects_are_no_model, no_model_reads_the_definition, an_unread_payload_counts_as_strong,
         a_long_prompt_is_read_quickly]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-agent-model-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUARD_AGENT_MODEL_KEY_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
