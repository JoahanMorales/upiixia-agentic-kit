#!/usr/bin/env python3
"""UAK-424: deliver real signals to an isolated setup process at startup, while serving and during cleanup."""
import argparse
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading


def probe(module, sig, point):
    """Observe the child's own writes so a fast machine cannot outrun a signal from the parent."""
    spec = importlib.util.spec_from_file_location("setup_signal", module)
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)
    original_open, original_remove = os.open, setup.shutil.rmtree
    lines = 0

    def send():
        print("SIGNAL", flush=True)
        os.kill(os.getpid(), sig)

    def opening(path, *args, **kwargs):
        fd = original_open(path, *args, **kwargs)
        if point == "port" and Path(path).name == setup.PORT_FILE:
            send()  # the port has been created, but the startup write is not yet complete
        return fd

    def output(*args, **kwargs):
        nonlocal lines
        print(*args, **kwargs)
        lines += 1
        if point == "line-%d" % lines or (lines == 3 and point == "cleanup"):
            send()

    def removing(path, *args, **kwargs):
        if Path(path).name.startswith("uak-setup-"):
            print("REMOVE", flush=True)
            if point == "cleanup":
                send()  # the second signal lands inside the real cleanup, before it removes the folder
        return original_remove(path, *args, **kwargs)

    if point == "gone":
        setup.IDLE_SECONDS = 1  # the notice of an idle session is the watcher's own print
    if point.startswith("serve-"):
        serve = setup.SetupServer.serve_forever

        def serving(server, *args, **kwargs):
            threading.Timer(int(point[6:]) / 1000, send).start()
            return serve(server, *args, **kwargs)

        setup.SetupServer.serve_forever = serving
    setup.print, setup.os.open = output, opening
    if point != "gone":  # with no terminal its own print would fail inside the cleanup under test
        setup.shutil.rmtree = removing
    sys.argv = [module, "--no-open", str(Path.cwd())]
    return setup.main()


def check(root, sig, point):
    from test_setup_trust import popen_with_terminal
    label = "%s at %s" % (sig.name, point)
    with tempfile.TemporaryDirectory(prefix="uak-signal-") as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q"], cwd=tmp, env=env, check=True)
        argv = [sys.executable, "-B", str(Path(__file__).resolve()), "--probe", str(root / ".uak/bin/lib/setup.py"),
                sig.name, point]
        proc = popen_with_terminal(argv, cwd=tmp, env=env)
        try:
            out, err = proc.communicate(timeout=20)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
            os.close(proc.master)
        lines = out.splitlines()
        assert lines.count("SIGNAL") == (2 if point == "cleanup" else 1), "%s: signal not delivered: %s" % (label, err[-300:])
        assert proc.returncode == 0, "%s: expected exit 0, got %d: %s" % (label, proc.returncode, err[-300:])
        assert lines.count("REMOVE") == (0 if point == "port" else 1), "%s: wrong launcher removal count" % label
        assert not list(Path(tmp).glob("uak-setup-*")), "%s: launcher folder left behind" % label
        for name in ("uak-wizard.port", "uak-wizard.key"):
            assert not (Path(tmp) / ".git" / name).exists(), "%s: %s left behind" % (label, name)


def a_signal_at_any_point_ends_with_zero(root):
    for sig in (signal.SIGTERM, signal.SIGHUP):
        for point in ("line-1", "line-2", "line-3", "serve-10", "serve-25", "serve-50", "serve-100",
                      "serve-150", "serve-250", "serve-400", "port"):
            check(root, sig, point)


def the_launcher_is_removed_once(root):
    for sig in (signal.SIGTERM, signal.SIGHUP):
        check(root, sig, "cleanup")


def a_closed_terminal_does_not_leave_the_server_behind(root):
    from test_setup_trust import popen_with_terminal
    with tempfile.TemporaryDirectory(prefix="uak-signal-") as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q"], cwd=tmp, env=env, check=True)
        argv = [sys.executable, "-B", str(Path(__file__).resolve()), "--probe", str(root / ".uak/bin/lib/setup.py"),
                "SIGTERM", "gone"]
        proc = popen_with_terminal(argv, cwd=tmp, env=env)
        try:
            for _ in range(3):
                assert proc.stdout.readline(), "setup did not start"
            proc.stdout.close()
            try:  # longer than IDLE_SECONDS and the watcher's second: its notice has failed by now
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                raise AssertionError("SIGTERM did not end the server after its terminal was closed") from None
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stderr.close()
            os.close(proc.master)
        assert not list(Path(tmp).glob("uak-setup-*")), "launcher folder left behind"
        for name in ("uak-wizard.port", "uak-wizard.key"):
            assert not (Path(tmp) / ".git" / name).exists(), "%s left behind" % name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    tests = (a_signal_at_any_point_ends_with_zero, the_launcher_is_removed_once, a_closed_terminal_does_not_leave_the_server_behind)
    parser.add_argument("--case", choices=[test.__name__ for test in tests])
    args = parser.parse_args()
    failed = skipped = 0
    for test in tests:
        if args.case and args.case != test.__name__:
            continue
        if os.name == "nt":
            skipped += 1
            print("SKIP %s (POSIX signals)" % test.__name__)
            continue
        try:
            test(args.package.resolve())
            print("PASS " + test.__name__)
        except Exception as exc:
            failed += 1
            print("FAIL %s: %s: %s" % (test.__name__, type(exc).__name__, exc))
    print("SETUP_SIGNAL_EXIT_RESULT %s failed=%d skipped=%d" % ("FAIL" if failed else "PASS", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        raise SystemExit(probe(sys.argv[2], getattr(signal, sys.argv[3]), sys.argv[4]))
    raise SystemExit(main())
