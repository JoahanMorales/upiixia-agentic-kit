#!/usr/bin/env python3
"""UAK-427: exercise the shared HTTP helpers, including a listener whose thread never started."""
import argparse
import importlib.util
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import test_dashboard_profiles as profiles
import test_setup_wizard as wizard


def never_served(root):
    spec = importlib.util.spec_from_file_location("uak_visual_setup", root / ".uak/bin/lib/setup.py")
    wizard.MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wizard.MODULE)
    profiles.patient_requests()
    live = wizard.LiveServer()
    started = time.monotonic()
    with patch.object(wizard.threading.Thread, "start", return_value=None):
        try:
            with live:
                raise AssertionError("entered the case without an answer")
        except AssertionError as exc:
            assert "the setup server did not answer GET /" in str(exc), str(exc)
            assert live.server.fileno() == -1, "the unserved listener must close"
            assert time.monotonic() - started < 5, "the failed start took at least five seconds"
            print(exc)
            return
    raise AssertionError("the failed start must be reported")


def a_server_that_never_served_ends_the_case_quickly(root):
    # BaseServer.shutdown waits forever if serve_forever never ran. Bound that regression in a child.
    try:
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--package", str(root),
                                "--never-served"], capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired as exc:
        raise AssertionError("cleanup hung instead of reporting the unanswered GET /") from exc
    assert child.returncode == 0, child.stdout + child.stderr
    assert "the setup server did not answer GET /" in child.stdout, child.stdout


def a_request_has_the_patient_bound(root):
    # Exercise the ordinary helper before patient_requests replaces it in other test files.
    server = SimpleNamespace(server_port=8080, token="fixture")
    with patch.object(wizard.http.client, "HTTPConnection") as connect:
        wizard.request(server, "GET", "/")
        assert connect.call_args.kwargs.get("timeout") == profiles.ONE_REQUEST_S, str(connect.call_args)
        connect.return_value.close.assert_called_once_with()


TESTS = (a_server_that_never_served_ends_the_case_quickly, a_request_has_the_patient_bound)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[case.__name__ for case in TESTS])
    parser.add_argument("--never-served", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.never_served:
        never_served(args.package.resolve())
        return 0
    failed = 0
    for case in TESTS:
        if args.case and case.__name__ not in args.case:
            continue
        try:
            case(args.package.resolve())
            print("PASS", case.__name__, flush=True)
        except Exception as exc:
            failed += 1
            print("FAIL %s: %s: %s" % (case.__name__, type(exc).__name__, exc), flush=True)
    print("SETUP_SERVER_HELPERS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
