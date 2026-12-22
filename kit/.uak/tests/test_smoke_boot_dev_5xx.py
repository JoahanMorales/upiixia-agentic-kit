#!/usr/bin/env python3
"""UAK-351: a dev server (next dev) compiles on its first request and can answer 5xx meanwhile; `smoke_boot` ended its
wait at that first 5xx, so the merge gate failed a healthy app. A 5xx is now final only after 10 s of nothing else, or at
the timeout. A real smoke_boot starts a real http.server on 127.0.0.1, on a port the OS picked (handed to smoke_boot as
UAK_PORT). The test stops the server itself if smoke_boot left it, and the server ends on its own after 45 s."""
import argparse
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

# argv: folder, then one step per request on /health, the last one repeating: a status, `hang` (no answer for longer
# than the probe waits), `500exit` (answer 500, then end the process), `500for8` (500 until 8 s after the first request on
# /health, then 200: by the clock, so a slow machine asks fewer times but never sees 500 for longer). Each request is
# written down with the server's clock.
SERVER = '''import os, socketserver, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

folder, steps = sys.argv[1], sys.argv[2:]
lock = threading.Lock()
seen = []


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):  # no reverse DNS lookup: it took 36 s on macOS runners
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/health":
            return
        with lock:
            step = steps[min(len(seen), len(steps) - 1)]
            seen.append(time.monotonic())
            if step == "500for8":
                step = "500" if seen[-1] - seen[0] < 8 else "200"
            with open(os.path.join(folder, "requests"), "a") as f:
                f.write("%s %.3f\\n" % (step, seen[-1]))
        if step == "hang":
            time.sleep(3.6)
            return
        self.send_response(int(step[:3]))
        self.send_header("Content-Length", "0")
        self.end_headers()
        if step.endswith("exit"):
            self.wfile.flush()
            threading.Timer(0.2, os._exit, [3]).start()

    def log_message(self, *args):
        pass


watchdog = threading.Timer(45, os._exit, [4])
watchdog.daemon = True
watchdog.start()
server = Server(("127.0.0.1", int(os.environ["PORT"])), Handler)
with open(os.path.join(folder, "pid"), "w") as f:
    f.write(str(os.getpid()))
server.serve_forever()
'''


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def serving(port):
    s = socket.socket()
    s.settimeout(1)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


class Boot:
    def __init__(self, package, scratch, bash):
        self.script = package / ".uak/bin/lib/smoke-init.sh"
        self.scratch, self.bash = scratch, bash

    def __call__(self, *steps, timeout=30, command=None, slow_stop=0):
        """One `smoke_boot` of the stand-in (or of `command`): (result, output, seconds, requests on /health, and the
        server's seconds from the first of them to the last). `slow_stop` makes `smoke_stop` take that much longer."""
        folder = Path(tempfile.mkdtemp(dir=str(self.scratch)))
        (folder / "server.py").write_text(SERVER, encoding="utf-8")
        words = [Path(sys.executable).as_posix(), (folder / "server.py").as_posix(), folder.as_posix(), *steps]
        command = command or "exec " + " ".join(shlex.quote(w) for w in words)
        port = free_port()
        env = {k: v for k, v in os.environ.items() if not k.startswith("UAK_")}
        env.update({"UAK_PORT": str(port), "TMPDIR": folder.as_posix()})
        argv = [self.bash, self.script.as_posix(), "boot"]
        if slow_stop:   # the script sourced (it then runs nothing), its smoke_stop wrapped, the same smoke_boot
            argv = [self.bash, "-c", 's=$1; shift; . "$s"; eval "real_$(declare -f smoke_stop)"; '
                    'smoke_stop() { sleep %d; real_smoke_stop "$@"; }; smoke_boot "$@"' % slow_stop, "wrapped", self.script.as_posix()]
        started = time.monotonic()
        try:
            out = subprocess.run(argv + ["--path", "/health", "--timeout", str(timeout), "--", command], cwd=str(folder),
                                 env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            seconds = time.monotonic() - started
            end = time.monotonic() + 5
            while serving(port) and time.monotonic() < end:
                time.sleep(0.2)
            expect(not serving(port), "smoke_boot left the server running on port %d" % port)
        finally:
            if serving(port) and (folder / "pid").exists():   # ours only: it answers on our port and wrote its pid
                os.kill(int((folder / "pid").read_text()), signal.SIGTERM)
        log = folder / "requests"
        rows = [line.split() for line in log.read_text().splitlines()] if log.exists() else []
        span = float(rows[-1][1]) - float(rows[0][1]) if rows else 0.0
        return out.returncode, out.stdout + out.stderr, seconds, [row[0] for row in rows], span


def said_seconds(out):
    found = re.search(r" first, then \d+ after (\d+) s on port ", out)
    expect(found, "the line gives the seconds: " + out)
    return int(found.group(1))


def a_first_5xx_then_200_passes(boot):
    # A stop that takes 4 s more: the seconds in the line are those until the answer, not until the app was stopped.
    rc, out, seconds, asked, span = boot("500", "500", "500", "200", slow_stop=4)
    expect(rc == 0 and "BOOT_PASS" in out, "500 three times then 200 is a pass: %r %s" % (rc, out))
    expect("BOOT_PASS: /health answered 500 first, then 200 after " in out, "the line says what happened: " + out)
    expect(asked == ["500", "500", "500", "200"], "it asked until the 200: %r" % asked)
    said = said_seconds(out)   # whole seconds of bash against the server's clock: 3 here when a probe takes no time
    expect(abs(said - span) <= 1.2, "N is the time from the first 5xx to the 200: said %d, the server saw %.1fs" % (said, span))
    rc, out, _, _, _ = boot("503", "404")
    expect(rc == 0 and "answered 503 first, then 404 after " in out and "(the app is up)" in out, "5xx then 4xx: " + out)
    return "%.1fs, N=%d for %.1fs" % (seconds, said, span)


def a_5xx_for_8_seconds_then_200_passes(boot):
    rc, out, _, asked, span = boot("500for8")
    expect(rc == 0 and "answered 500 first, then 200 after " in out, "8 s of 5xx is inside the window: %s %r" % (out, asked))
    expect(span >= 8 and said_seconds(out) >= 7, "it was 500 for 8 s: %.1fs, %s" % (span, out))
    return "%.1fs" % span


def a_5xx_that_stays_fails_within_the_window(boot):
    rc, out, seconds, asked, span = boot("500")
    expect(rc == 1 and "BOOT_FAIL: /health answered 500." in out and "BOOT_PASS" not in out, "always 500 fails: " + out)
    # The server's clock, first probe to last: starting and stopping smoke_boot (seconds on Windows) are not in it. A slow
    # machine only lengthens it by one probe step, so the lower bound cannot fail for slowness.
    expect(8.5 <= span < 15, "final after the window, not before, and within 15 s: %.1fs %r" % (span, asked))
    return "%.1fs" % span


def a_4xx_still_passes_at_once(boot):
    rc, out, seconds, asked, _ = boot("404")
    expect(rc == 0 and "BOOT_PASS: /health answered 404 on port " in out and "(the app is up)" in out, "404 passes: " + out)
    expect("first" not in out and asked == ["404"], "one request, and no 5xx is claimed: %r %s" % (asked, out))
    return "%.1fs" % seconds


def the_timeout_ends_the_window(boot):
    rc, out, seconds, asked, _ = boot("500", timeout=4)
    expect(rc == 1 and "BOOT_FAIL: /health answered 500." in out, "the timeout is shorter than the window: " + out)
    expect(seconds < 9 and len(asked) <= 5, "never after the timeout: %.1fs %r" % (seconds, asked))
    return "%.1fs" % seconds


def a_5xx_then_silence_is_not_called_no_answer(boot):
    rc, out, seconds, _, _ = boot("500", "hang", timeout=6)
    expect(rc == 1 and "BOOT_FAIL: /health answered 500, then gave no answer below 500 within 6s" in out, "true: " + out)
    return "%.1fs" % seconds


def a_gap_restarts_the_window(boot):
    rc, out, seconds, asked, _ = boot("500", "hang", "hang", "hang", "500", "200")
    expect(rc == 0 and "answered 500 first, then 200 after " in out, "5xx is not every probe here: %s %r" % (out, asked))
    return "%.1fs" % seconds


def a_5xx_then_exit_says_so(boot):
    rc, out, seconds, _, _ = boot("500exit")
    expect(rc == 1 and "BOOT_FAIL: the app answered 500 on /health and then exited" in out, "it did answer: " + out)
    return "%.1fs" % seconds


def an_exit_and_a_silent_app_fail_as_before(boot):
    rc, out, _, _, _ = boot(command="exit 3")
    expect(rc == 1 and "BOOT_FAIL: the app exited before answering /health (port " in out, "exit: " + out)
    rc, out, seconds, _, _ = boot(command="exec sleep 20", timeout=3)
    expect(rc == 1 and "BOOT_FAIL: no answer from /health on port " in out and "within 3s" in out, "silent: " + out)
    return "%.1fs" % seconds


TESTS = [a_first_5xx_then_200_passes, a_5xx_for_8_seconds_then_200_passes, a_5xx_that_stays_fails_within_the_window, a_4xx_still_passes_at_once,
         the_timeout_ends_the_window, a_5xx_then_silence_is_not_called_no_answer, a_gap_restarts_the_window,
         a_5xx_then_exit_says_so, an_exit_and_a_silent_app_fail_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    # Not TemporaryDirectory: Windows may still hold a file of a process that has just been stopped.
    tmp = tempfile.mkdtemp(prefix="uak-boot-5xx-")
    try:
        boot = Boot(args.package.resolve(), Path(tmp), resolve_binary("bash"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(boot)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("SMOKE_BOOT_DEV_5XX_RESULT %s failed=%d" % ("FAIL" if fails else "PASS", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
