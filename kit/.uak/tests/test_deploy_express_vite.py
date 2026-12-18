#!/usr/bin/env python3
"""UAK-342: a monorepo with an Express server in server/ and a Vite app in web/ (a root package.json with workspaces,
2026-12-15) got "DEPLOY: no known stack here" from `uak deploy`, and `uak init-smoke` the /ROUTE template: deploy read
only the root package.json for "next" and "vite". Now deploy finds Express in server/package.json (or the root's), says
its start command and health route, writes a Dockerfile that builds web/ and runs the server on $PORT, and init-smoke
boots that command on the health route. Every stack deploy knew before answers as it did. deploy reads files only: no
npm install. Light on purpose (one throwaway folder per project, a few short processes)."""
import argparse
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

GIT = ("-c", "maintenance.auto=false", "-c", "gc.auto=0")
INDEX = ("const express = require('express');\nconst app = express();\n%s"
         "app.listen(process.env.PORT || 3000);\n")
HEALTH = "app.get('/api/health', (req, res) => res.json({ ok: true }));\n"
START = "bash .uak/bin/lib/smoke-init.sh boot --path %s -- '%s'"
NPM_SERVER = "npm --prefix server start"


def put(t, rel, text):
    f = t / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")


def pkg(**fields):
    return json.dumps(fields, indent=2) + "\n"


def project(r, name, files):
    """A throwaway project with history, its own tests, its own CI, a README and an AGENTS.md, the deploy files of the
    kit under test installed as .uak/bin (deploy and smoke-init read only these two)."""
    t = r.scratch / name
    t.mkdir(parents=True)
    r.g(t, "init", "-q", "-b", "main")
    put(t, "README.md", "# Queue\n")
    put(t, "AGENTS.md", "# Rules\n")
    put(t, "tests/test_app.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
    put(t, ".github/workflows/ci.yml", "name: ci\non: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n")
    for rel, text in files.items():
        put(t, rel, text)
    for rel in ("deploy", "lib/smoke-init.sh"):
        (t / ".uak/bin" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(r.package / ".uak/bin" / rel, t / ".uak/bin" / rel)
    r.g(t, "-c", "user.name=T", "-c", "user.email=t@example.invalid", *GIT, "add", "-A")
    r.g(t, "-c", "user.name=T", "-c", "user.email=t@example.invalid", *GIT, "commit", "-qm", "first")
    return t


def deploy(r, t, *args):
    return r.run([r.bash, ".uak/bin/deploy", *args], cwd=t, allowed=None)


def detect(r, t):
    return r.run([r.bash, ".uak/bin/lib/smoke-init.sh", "detect"], cwd=t, allowed=None)


def monorepo(r, name, start=True, health=HEALTH, web=True, root=None):
    server = {"name": "server", "main": "src/index.js", "dependencies": {"express": "^4.19.0"}}
    if start:
        server["scripts"] = {"start": "node src/index.js"}
    files = {"package.json": root or pkg(name="queue", private=True, workspaces=["server", "web"]),
             "server/package.json": json.dumps(server, indent=2) + "\n",
             "server/src/index.js": INDEX % health}
    if web:
        files["web/package.json"] = pkg(name="web", scripts={"build": "vite build"}, devDependencies={"vite": "^5.0.0"})
        files["web/.env.example"] = "VITE_API_URL=\n"
    files[".env.example"] = "ADMIN_PIN=\nPORT=3000\n"
    return project(r, name, files)


def cmd_of(dockerfile):
    m = re.search(r"^CMD (\[.*\])\s*$", dockerfile, re.M)
    expect(m, "the Dockerfile has an exec-form CMD: " + dockerfile)
    return json.loads(m.group(1))


def express_in_server_with_vite_in_web_is_found(r):
    t = monorepo(r, "monorepo")
    plan = deploy(r, t)
    expect(plan.returncode == 0 and not (t / "Dockerfile").exists(), "found, nothing written yet: %d %s %s" % (plan.returncode, plan.stdout, plan.stderr))
    first = plan.stdout.splitlines()[0]
    expect(first == "DEPLOY express-vite · target Render (Blueprint, one Docker web service) · port $PORT (default 3000) · health /api/health",
           "the stack, the port and the health route: " + plan.stdout)
    expect("DEPLOY start: %s (from server/package.json)" % NPM_SERVER in plan.stdout, "its start command: " + plan.stdout)
    expect("DEPLOY env" in plan.stdout and "ADMIN_PIN" in plan.stdout, "the variable names: " + plan.stdout)
    wrote = deploy(r, t, "--write")
    expect(wrote.returncode == 0, "writes: %s %s" % (wrote.stdout, wrote.stderr))
    dockerfile = (t / "Dockerfile").read_text(encoding="utf-8")
    expect("FROM node:" in dockerfile and "COPY . ." in dockerfile and "npm --prefix web run build" in dockerfile
           and "ARG VITE_API_URL" in dockerfile and "ENV PORT=3000" in dockerfile and "EXPOSE 3000" in dockerfile
           and "uv sync" not in dockerfile, "builds web/ and runs the server: " + dockerfile)
    expect(cmd_of(dockerfile) == ["sh", "-c", NPM_SERVER], "the CMD runs the server's start: " + dockerfile)
    expect(dockerfile.index("npm install") < dockerfile.index("npm --prefix web run build"), "installs, then builds: " + dockerfile)
    blueprint = (t / "render.yaml").read_text(encoding="utf-8")
    expect("runtime: docker" in blueprint and "healthCheckPath: /api/health" in blueprint
           and "key: ADMIN_PIN\n        sync: false" in blueprint and "key: PORT" not in blueprint, "the Blueprint: " + blueprint)
    ignore = (t / ".dockerignore").read_text(encoding="utf-8").split()
    expect(".git" in ignore and "server/node_modules" in ignore, "a .dockerignore that leaves node_modules out: %s" % ignore)

    # No scripts.start: node and its main. The root's express counts too (no server/ folder), the root's start is npm start.
    m = monorepo(r, "monorepo-main", start=False, health="")
    plan = deploy(r, m)
    expect(plan.returncode == 0 and "DEPLOY start: node server/src/index.js (from server/src/index.js)" in plan.stdout
           and " · health " not in plan.stdout.splitlines()[0], "no start script: node and the main: " + plan.stdout + plan.stderr)
    deploy(r, m, "--write")
    expect(cmd_of((m / "Dockerfile").read_text(encoding="utf-8")) == ["sh", "-c", "node server/src/index.js"]
           and "healthCheckPath" not in (m / "render.yaml").read_text(encoding="utf-8"), "the Dockerfile runs the main; no health route")

    # Vite also named by the root (a dev dependency hoisted there): the server in server/ is still the app to deploy.
    v = monorepo(r, "monorepo-rootvite", root=pkg(name="queue", workspaces=["server", "web"], devDependencies={"vite": "^5.0.0"}))
    expect(deploy(r, v).stdout.startswith("DEPLOY express-vite"), "a root that names vite does not hide the server")
    return "express-vite found: line, start, health, Dockerfile, Blueprint"


def express_alone_is_found(r):
    a = monorepo(r, "server-only", web=False)
    plan = deploy(r, a)
    expect(plan.returncode == 0 and plan.stdout.startswith("DEPLOY express · target Render (Blueprint, one Docker web service) · port $PORT (default 3000)"),
           "express without web/vite: " + plan.stdout + plan.stderr)
    deploy(r, a, "--write")
    dockerfile = (a / "Dockerfile").read_text(encoding="utf-8")
    expect("web" not in dockerfile.replace("--prefix server", "") and "vite" not in dockerfile and cmd_of(dockerfile) == ["sh", "-c", NPM_SERVER],
           "no web build: " + dockerfile)
    # web/ without vite is not a Vite app.
    w = monorepo(r, "server-web-plain", web=False)
    put(w, "web/package.json", pkg(name="web", dependencies={"left-pad": "1"}))
    expect(deploy(r, w).stdout.startswith("DEPLOY express ·"), "web/ without vite: express alone")
    # Express in the root package.json, the app at the root: its start is npm start.
    s = project(r, "root-express", {"package.json": pkg(name="app", scripts={"start": "node app.js"}, dependencies={"express": "4"}),
                                    "app.js": INDEX % "app.get('/health', (q, s) => s.send('ok'));\n"})
    plan = deploy(r, s, "--write")
    expect(plan.stdout.startswith("DEPLOY express ·") and " · health /health" in plan.stdout.splitlines()[0]
           and "DEPLOY start: npm start (from package.json)" in plan.stdout and cmd_of((s / "Dockerfile").read_text(encoding="utf-8")) == ["sh", "-c", "npm start"],
           "express at the root: " + plan.stdout + plan.stderr)
    # A health route named only by the web app (a fetch in web/) is not the server's: the root server has none.
    q = project(r, "root-express-web", {"package.json": pkg(name="app", scripts={"start": "node app.js"}, dependencies={"express": "4"}),
                                        "app.js": INDEX % "", "web/package.json": pkg(name="web", devDependencies={"vite": "5"}),
                                        "web/src/main.js": "fetch('/api/health');\n"})
    plan = deploy(r, q)
    expect(plan.stdout.startswith("DEPLOY express-vite ·") and " · health" not in plan.stdout.splitlines()[0],
           "web/ is not searched for the server's health route: " + plan.stdout + plan.stderr)
    # A server that never reads $PORT gets a to-do, as the Python one does.
    n = monorepo(r, "no-port", health="")
    put(n, "server/src/index.js", "require('express')().listen(3000);\n")
    expect("to do" in deploy(r, n).stdout and "process.env.PORT" in deploy(r, n).stdout, "a server that ignores $PORT gets a to-do")
    # No express anywhere: nothing new is claimed.
    o = project(r, "no-express", {"package.json": pkg(name="x", workspaces=["server"]), "server/package.json": pkg(name="server", dependencies={"koa": "2"})})
    out = deploy(r, o)
    expect(out.returncode == 1 and "no known stack" in out.stdout + out.stderr, "koa is not express: " + out.stdout + out.stderr)
    return "express alone, at the root, without $PORT; koa not claimed"


def the_health_route_becomes_the_smoke_path(r):
    t = monorepo(r, "smoke-health")
    d = detect(r, t)
    expect(d.returncode == 0 and d.stdout.strip() == START % ("/api/health", NPM_SERVER), "detect: boot on the health route: %d %s %s" % (d.returncode, d.stdout, d.stderr))
    sug = r.run([r.bash, ".uak/bin/lib/smoke-init.sh", "suggest"], cwd=t, allowed=None)
    expect("/api/health" in sug.stdout and "/ROUTE" not in sug.stdout and "init-smoke --command" in sug.stdout, "the suggestion is the exact command: " + sug.stdout)
    h = monorepo(r, "smoke-health2", health="app.get('/health', (q, s) => s.send('ok'));\n", web=False)
    expect(detect(r, h).stdout.strip() == START % ("/health", NPM_SERVER), "/health: " + detect(r, h).stdout)
    n = monorepo(r, "smoke-nohealth", health="")
    expect(detect(r, n).stdout.strip() == START % ("/", NPM_SERVER), "no health route: the root answers for the app: " + detect(r, n).stdout)
    m = monorepo(r, "smoke-main", start=False)
    expect(detect(r, m).stdout.strip() == START % ("/api/health", "node server/src/index.js"), "main: " + detect(r, m).stdout)
    # A server file name with a quote is refused, as for Python (smoke_plain); nothing runs, and deploy writes nothing.
    h = monorepo(r, "smoke-hostile", start=False)
    put(h, "server/package.json", pkg(name="server", main="x';touch PWNED;'.js", dependencies={"express": "4"}))
    d = detect(r, h)
    expect(d.returncode != 0 and not d.stdout.strip() and "SMOKE_REFUSED" in d.stderr and not (h / "PWNED").exists() and not (h / "server/PWNED").exists(),
           "refused by name: %d %s %s" % (d.returncode, d.stdout, d.stderr))
    w = deploy(r, h, "--write")
    expect(w.returncode != 0 and not (h / "Dockerfile").exists() and not (h / "render.yaml").exists(), "no file is written with that name: %s %s" % (w.stdout, w.stderr))
    return "boot on /api/health, /health, /; a quoted name is refused"


def write_never_overwrites(r):
    t = monorepo(r, "keep")
    for name in ("Dockerfile", "render.yaml", ".dockerignore"):
        put(t, name, "# mine: " + name + "\n")
    out = deploy(r, t, "--write")
    expect(out.returncode == 0, out.stdout + out.stderr)
    for name in ("Dockerfile", "render.yaml", ".dockerignore"):
        expect((t / name).read_text(encoding="utf-8") == "# mine: " + name + "\n", name + " was overwritten")
        expect((t / (name + ".uak-new")).is_file() and "DEPLOY kept your %s; the proposal is %s.uak-new" % (name, name) in out.stdout,
               "the proposal is beside it: " + out.stdout)
    expect("npm --prefix web run build" in (t / "Dockerfile.uak-new").read_text(encoding="utf-8"), "the proposal is the express one")
    return "three files kept, three proposals"


# One project per stack deploy knew before this task, with the first line it printed (taken from main at 0349420e1).
TABLE = [
    ("fastapi", {"pyproject.toml": 'dependencies = ["fastapi"]\n'},
     "DEPLOY fastapi · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("fastapi-react", {"pyproject.toml": 'dependencies = ["fastapi"]\n', "web/package.json": "{}\n"},
     "DEPLOY fastapi-react · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("django", {"manage.py": "x\n"}, "DEPLOY django · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("next", {"package.json": pkg(dependencies={"next": "1"})},
     "DEPLOY nextjs · target Vercel (import the repo: zero config), or Render with the Dockerfile · port $PORT (default 3000)"),
    ("streamlit", {"pyproject.toml": 'dependencies = ["streamlit"]\n'},
     "DEPLOY streamlit · target Render (Blueprint, one Docker web service) · port $PORT (default 8501)"),
    ("go", {"go.mod": "module x\n"}, "DEPLOY go · target Render (Blueprint, one Docker web service) · port $PORT (default 8080)"),
    ("spring", {"pom.xml": "<project/>\n"}, "DEPLOY spring · target Render (Blueprint, one Docker web service) · port $PORT (default 8080)"),
    ("expo", {"app.json": '{"expo": {}}\n'}, "DEPLOY expo · target Render static site (or any static host) · port $PORT (default 8000)"),
    ("vite", {"package.json": pkg(devDependencies={"vite": "5"})},
     "DEPLOY vite · target Render static site (or any static host) · port $PORT (default 8000)"),
    # express and vite both in the root package.json, no server/ folder: it was a static Vite site and stays one.
    ("root-express-vite", {"package.json": pkg(dependencies={"express": "4"}, devDependencies={"vite": "5"})},
     "DEPLOY vite · target Render static site (or any static host) · port $PORT (default 8000)"),
    ("stdlib", {"server.py": "import http.server\nif __name__ == '__main__':\n    pass\n"},
     "DEPLOY python-stdlib · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("none", {}, "DEPLOY: no known stack here; add the piece your app is missing, then run uak deploy again:"),
]


def known_stacks_answer_as_before(r):
    for name, files, first in TABLE:
        t = project(r, "known-" + name, files)
        out = deploy(r, t)
        expect(out.stdout.splitlines()[0] == first and out.returncode == (1 if name == "none" else 0),
               "%s answers as before: rc %d %s %s" % (name, out.returncode, out.stdout, out.stderr))
    return "%d stacks unchanged" % len(TABLE)


TESTS = [express_in_server_with_vite_in_web_is_found, express_alone_is_found, the_health_route_becomes_the_smoke_path,
         write_never_overwrites, known_stacks_answer_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-deploy-express-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("DEPLOY_EXPRESS_VITE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
