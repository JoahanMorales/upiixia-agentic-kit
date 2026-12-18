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
import sys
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


def project(r, name, files, history=False):
    """A throwaway project with history, its own tests, its own CI, a README and an AGENTS.md, the deploy files of the
    kit under test installed as .uak/bin (deploy and smoke-init read only these two). The history (a commit) is made for the
    first monorepo only: a git process costs a second on Windows, and deploy reads the files, not the history."""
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
    if history:
        r.g(t, "-c", "user.name=T", "-c", "user.email=t@example.invalid", *GIT, "add", "-A")
        r.g(t, "-c", "user.name=T", "-c", "user.email=t@example.invalid", *GIT, "commit", "-qm", "first")
    return t


def deploy(r, t, *args):
    return r.run([r.bash, ".uak/bin/deploy", *args], cwd=t, allowed=None)


def detect(r, t):
    return r.run([r.bash, ".uak/bin/lib/smoke-init.sh", "detect"], cwd=t, allowed=None)


def monorepo(r, name, start=True, health=HEALTH, web=True, root=None, history=False):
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
    return project(r, name, files, history)


# What `--write` puts in .dockerignore for every stack. Docker matches a pattern from the project root, so `.env` leaves
# server/.env in the image (UAK-342, review): the .env and node_modules patterns are `**/`.
IGNORE = [".git", ".env", "**/.env", "**/.env.*", "!**/.env.example", ".venv", "**/node_modules", "**/__pycache__", ".uak-env", "*-wt"]


def cmd_of(dockerfile):
    m = re.search(r"^CMD (\[.*\])\s*$", dockerfile, re.M)
    expect(m, "the Dockerfile has an exec-form CMD: " + dockerfile)
    return json.loads(m.group(1))


def express_in_server_with_vite_in_web_is_found(r):
    t = monorepo(r, "monorepo", history=True)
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
    expect(ignore == IGNORE, "a .dockerignore whose patterns reach every depth (Docker matches from the project root): %s" % ignore)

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
    # a stack main already knew stays ahead of express: python-stdlib with an Express package.json beside it
    ("stdlib-root-express", {"server.py": "import http.server\nif __name__ == '__main__':\n    pass\n",
                             "package.json": pkg(dependencies={"express": "4"})},
     "DEPLOY python-stdlib · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("stdlib-server-express", {"server.py": "import http.server\nif __name__ == '__main__':\n    pass\n",
                               "server/package.json": pkg(dependencies={"express": "4"})},
     "DEPLOY python-stdlib · target Render (Blueprint, one Docker web service) · port $PORT (default 8000)"),
    ("stdlib-rootvite-server-express", {"server.py": "import http.server\nif __name__ == '__main__':\n    pass\n",
                                        "package.json": pkg(devDependencies={"vite": "5"}),
                                        "server/package.json": pkg(dependencies={"express": "4"})},
     "DEPLOY vite · target Render static site (or any static host) · port $PORT (default 8000)"),
    ("none", {}, "DEPLOY: no known stack here; add the piece your app is missing, then run uak deploy again:"),
]


def known_stacks_answer_as_before(r):
    for name, files, first in TABLE:
        t = project(r, "known-" + name, files)
        out = deploy(r, t)
        expect(out.stdout.splitlines()[0] == first and out.returncode == (1 if name == "none" else 0),
               "%s answers as before: rc %d %s %s" % (name, out.returncode, out.stdout, out.stderr))
    # The .dockerignore every stack writes: the same list, with the patterns that reach every depth.
    for name in ("fastapi", "go"):
        t = r.scratch / ("known-" + name)
        deploy(r, t, "--write")
        expect((t / ".dockerignore").read_text(encoding="utf-8").split() == IGNORE, name + ": .dockerignore " + (t / ".dockerignore").read_text(encoding="utf-8"))
    return "%d stacks unchanged" % len(TABLE)


def clear(t, *names):
    for n in names:
        f = t / n
        if f.exists():
            f.unlink()


def the_dockerignore_covers_every_env(r):
    t = monorepo(r, "env-rows")
    envs = ".env", "server/.env", "web/.env"
    out = deploy(r, t, "--write")
    expect("DEPLOY wrote .dockerignore" in out.stdout and "warning" not in out.stdout, "a written .dockerignore is whole: " + out.stdout)
    # An existing .dockerignore is kept; it is said when it leaves a .env of the project out, in one sentence naming the file.
    rows = [  # (existing .dockerignore, the .env files, the paths the sentence names)
        ("**/.env\n**/.env.*\n", [".env", "server/.env", "web/.env"], []),
        (".env\n.env.*\n", [".env"], []),
        (".env\n.env.*\n", ["server/.env"], ["server/.env"]),
        (".env\n.env.*\n", ["web/.env"], ["web/.env"]),
        (".env\n.env.*\n", [".env", "server/.env", "web/.env"], ["server/.env", "web/.env"]),
        ("# mine\r\n**/.env\r\n!server/.env\r\n", ["server/.env", "web/.env"], ["server/.env"]),
        ("server/.env\nweb\n", ["server/.env", "web/.env"], []),
        ("node_modules\n", [], []),
        ("**/.env*\n", ["server/.env", "web/.env.local", ".env.production"], []),
        (".env*\n", ["server/.env.local"], ["server/.env.local"]),
    ]
    for existing, present, named in rows:
        clear(t, *envs, "web/.env.local", ".env.production", "server/.env.local", "Dockerfile", "render.yaml", ".dockerignore.uak-new")
        for e in present:
            put(t, e, "SECRET=sentinel-secret\n")
        (t / ".dockerignore").write_bytes(existing.encode("utf-8"))
        out = deploy(r, t, "--write")
        text = out.stdout + out.stderr
        said = [l for l in text.splitlines() if "does not exclude" in l]
        label = "%r with %s" % (existing, present)
        expect(out.returncode == 0 and (t / ".dockerignore").read_bytes() == existing.encode("utf-8"), label + ": kept as it is")
        if not named:
            expect(not said, label + ": nothing to say: " + text)
        else:
            expect(len(said) == 1 and said[0].startswith("DEPLOY warning: your .dockerignore does not exclude ")
                   and all((e in said[0]) == any(e in n for n in named) for e in ("server/.env", "web/.env")) and all(n in said[0] for n in named)
                   and "**/.env" in said[0] and "COPY . ." in said[0], label + ": one true sentence: " + text)
            expect("sentinel-secret" not in text and "node_modules" not in said[0], label + ": no contents are printed")
    # Seven uncovered files: five are named, the count of the rest is said.
    clear(t, *envs, "Dockerfile", "render.yaml", ".dockerignore.uak-new", "web/.env.local", ".env.production", "server/.env.local")
    for k in range(1, 8):
        put(t, "server/s%d/.env" % k, "SECRET=sentinel-secret\n")
    (t / ".dockerignore").write_text("node_modules\n", encoding="utf-8")
    said = [l for l in deploy(r, t, "--write").stdout.splitlines() if "does not exclude" in l]
    expect(len(said) == 1 and "server/s1/.env, server/s2/.env, server/s3/.env, server/s4/.env, server/s5/.env and 2 more (" in said[0], "five named, two counted: %s" % said)
    # Without --write nothing is said about a file that is not touched.
    out = deploy(r, t)
    expect("does not exclude" not in out.stdout, "a plan alone says nothing about .dockerignore")
    return "written list whole; a kept .dockerignore is named when a .env at any depth is left out"


def the_health_route_is_never_stated_as_certain(r):
    t = project(r, "health-rows", {
        "package.json": pkg(name="q", workspaces=["server"]),
        "server/package.json": pkg(name="server", scripts={"start": "node src/index.js"}, dependencies={"express": "4"}),
        "server/src/index.js": INDEX % "app.use('/api', require('./routes'));\n",
        "server/src/routes.js": "const router = require('express').Router();\nrouter.get('/health', (q, s) => s.send('ok'));\nmodule.exports = router;\n"})
    out = deploy(r, t, "--write")
    guess = "health path /health found in server/src/routes.js; a router mounted under a prefix would change it: check"
    expect(out.returncode == 0 and guess in out.stdout, "a bare /health under a mounted prefix is a guess, and says so: " + out.stdout)
    blueprint = (t / "render.yaml").read_text(encoding="utf-8")
    expect("# " + guess in blueprint and "healthCheckPath: /health" in blueprint, "the same note stands in render.yaml: " + blueprint)
    # With no mount at all there is nothing to doubt.
    put(t, "server/src/index.js", INDEX % "")
    out = deploy(r, t)
    expect("health path" not in out.stdout and " · health /health" in out.stdout.splitlines()[0], "no mount: the route is stated: " + out.stdout)
    # A string that already holds the full /api/health wins, wherever it is; the pick does not depend on the file system's order.
    put(t, "server/src/index.js", INDEX % "app.use('/api', require('./routes'));\napp.get('/api/health', (q, s) => s.send('ok'));\n")
    out = deploy(r, t, "--write")
    expect(" · health /api/health" in out.stdout.splitlines()[0] and "health path" not in out.stdout, "the full path wins and is no guess: " + out.stdout)
    put(t, "server/src/index.js", INDEX % "")
    put(t, "server/src/a.js", "x('/healthz');\n")
    put(t, "server/src/z.js", "x('/api/healthy');\n")
    for k in "hgfedcb":  # no file sorts before a.js; the folder's own order is not the pick
        put(t, "server/src/%s.js" % k, "x('/health%s');\n" % k)
    expect(" · health /api/healthy" in deploy(r, t).stdout.splitlines()[0], "/api/ first, then the sorted file order")
    clear(t, "server/src/z.js")
    out = deploy(r, t)
    expect(" · health /healthz" in out.stdout.splitlines()[0], "bare routes: a.js sorts before routes.js: " + out.stdout)
    # Tests, the web app and built folders do not name the server's route.
    clear(t, "server/src/a.js", "server/src/routes.js", *["server/src/%s.js" % k for k in "hgfedcb"])
    for rel in ("server/test/h.js", "server/tests/h.js", "server/__tests__/h.js", "server/src/x.test.js", "server/src/y.spec.ts",
                "server/node_modules/m/h.js", "server/dist/h.js", "web/src/h.js"):
        put(t, rel, "fetch('/api/health');\n")
    put(t, "server/src/index.js", INDEX % "")
    out = deploy(r, t)
    expect(out.returncode == 0 and " · health" not in out.stdout.splitlines()[0], "only the server's own files count: " + out.stdout)
    return "a guessed route says so in both outputs; the pick is sorted, /api first, tests and web left out"


def the_dockerfile_matches_what_the_server_needs(r):
    ts = {"package.json": pkg(name="q", workspaces=["server"]),
          "server/package.json": pkg(name="server", main="dist/index.js", scripts={"build": "tsc"}, dependencies={"express": "4"}),
          "server/src/index.ts": INDEX % ""}
    t = project(r, "ts-build", ts)
    out = deploy(r, t, "--write")
    dockerfile = (t / "Dockerfile").read_text(encoding="utf-8")
    expect("DEPLOY start: node server/dist/index.js (from server/dist/index.js)" in out.stdout
           and "DEPLOY build: npm --prefix server run build" in out.stdout, "the build is said: " + out.stdout)
    expect("RUN npm --prefix server run build" in dockerfile and dockerfile.index("RUN npm --prefix server run build") < dockerfile.index("\nCMD "),
           "the image builds the server before it starts: " + dockerfile)
    # No build script either: the start file is said to be missing, and nothing is built.
    nb = project(r, "ts-nobuild", {**ts, "server/package.json": pkg(name="server", main="dist/index.js", dependencies={"express": "4"})})
    out = deploy(r, nb, "--write")
    expect("the start file server/dist/index.js was not found" in out.stdout and "DEPLOY build" not in out.stdout
           and "run build" not in (nb / "Dockerfile").read_text(encoding="utf-8"), "missing start file, no build: " + out.stdout)
    # A start file that exists needs no build, even when there is a build script.
    ok = monorepo(r, "ts-ok", start=False)
    put(ok, "server/package.json", pkg(name="server", main="src/index.js", scripts={"build": "tsc"}, dependencies={"express": "4"}))
    out = deploy(r, ok, "--write")
    expect("DEPLOY build" not in out.stdout and "was not found" not in out.stdout and "run build" not in (ok / "Dockerfile").read_text(encoding="utf-8").replace("web run build", ""),
           "an existing start file: no build: " + out.stdout)
    # No start, no main, no index.js: the fallback is pinned, with its to-do.
    fb = project(r, "fallback", {"package.json": pkg(name="q"), "server/package.json": pkg(name="server", dependencies={"express": "4"})})
    out = deploy(r, fb, "--write")
    expect("DEPLOY start: npm --prefix server start (from server/package.json)" in out.stdout and 'add "start" to scripts in server/package.json' in out.stdout
           and cmd_of((fb / "Dockerfile").read_text(encoding="utf-8")) == ["sh", "-c", NPM_SERVER], "the fallback start line: " + out.stdout)
    # A lock file of another package manager: said, the Dockerfile still uses npm.
    lk = monorepo(r, "locks")
    for rel in ("pnpm-lock.yaml", "yarn.lock", "server/pnpm-lock.yaml", "server/yarn.lock"):
        put(lk, rel, "lock\n")
        out = deploy(r, lk)
        expect(("%s found: the Dockerfile installs with npm" % rel) in out.stdout, rel + ": " + out.stdout)
        clear(lk, rel)
    expect("installs with npm" not in deploy(r, lk).stdout, "no lock, no sentence")
    # Express with Vite: the server must serve web/dist, said twice.
    mv = monorepo(r, "serve-dist")
    out = deploy(r, mv, "--write")
    expect("the server must serve web/dist" in out.stdout and "# the server must serve web/dist" in (mv / "Dockerfile").read_text(encoding="utf-8"),
           "express-vite: who serves web/dist: " + out.stdout)
    expect("serve web/dist" not in deploy(r, monorepo(r, "no-dist", web=False)).stdout, "express alone has no web/dist")
    return "build, missing start file, fallback, other lock files, web/dist"


def a_start_script_for_development_is_said(r):
    t = monorepo(r, "dev-words")
    for word, script in (("nodemon", "nodemon src/index.js"), ("ts-node-dev", "ts-node-dev src/index.ts"),
                         ("--env-file", "node --env-file=.env src/index.js"), ("--watch", "node --watch src/index.js")):
        put(t, "server/package.json", pkg(name="server", scripts={"start": script}, dependencies={"express": "4"}))
        out = deploy(r, t)
        to_do = out.stdout.split("DEPLOY to do:")[-1]
        expect(("scripts.start of server/package.json uses " + word) in to_do and script not in out.stdout,
               "%s is named, the script is not printed: %s" % (word, out.stdout))
    put(t, "server/package.json", pkg(name="server", scripts={"start": "node src/index.js"}, dependencies={"express": "4"}))
    expect("scripts.start" not in deploy(r, t).stdout, "node src/index.js is no development tool")
    return "four development words named, never the script"


def express_must_be_a_dependency_in_a_file_that_reads(r):
    t = project(r, "dev-only", {"package.json": pkg(name="q"), "server/package.json": pkg(name="server", dependencies={"koa": "2"}, devDependencies={"express": "4"})})
    out = deploy(r, t)
    expect(out.returncode == 1 and "no known stack" in out.stdout + out.stderr, "express in devDependencies is no server: " + out.stdout)
    for name, text in (("broken", '{"name": "server", "dependencies": {"express": "4"\n'), ("empty", ""), ("array", '["express"]')):
        b = project(r, "json-" + name, {"package.json": pkg(name="q"), "server/package.json": text})
        out = deploy(r, b)
        said = "DEPLOY: server/package.json could not be read as JSON, so it was not used to look for Express." in out.stdout + out.stderr
        expect(out.returncode == 1 and "DEPLOY express" not in out.stdout and said == (name == "broken"), name + ": " + out.stdout + out.stderr)
    # The root's file too.
    rb = project(r, "json-root", {"package.json": '{"dependencies": {"express": "4",}}\n'})
    expect("DEPLOY: package.json could not be read as JSON" in deploy(r, rb).stdout, "the root's file is named")
    return "devDependencies and unreadable files do not make a server, and the unreadable one is named"


def a_hostile_start_file_is_refused_in_both_modes(r):
    esc = "\x1b"
    names = {"quote": "x';touch PWNED;'.js", "escape": "x" + esc + "[31m.js", "unicode-escape": "x\\u001b.js", "long": "a" * 5000 + ".js",
             "dollar": "x$(touch PWNED).js"}
    t = monorepo(r, "hostile", start=False)
    for label, main in names.items():
        put(t, "server/package.json", '{"name": "server", "main": %s, "dependencies": {"express": "4"}}\n' % json.dumps(main))
        for args in ((), ("--write",)) if label == "quote" else ((),):
            out = deploy(r, t, *args)
            text = out.stdout + out.stderr
            expect(out.returncode == 1 and "DEPLOY refused: the server file " in out.stdout and "DEPLOY start" not in text and "DEPLOY express" not in text,
                   "%s %s: refused: %s" % (label, args, text[:600]))
            expect(esc not in text and len(text) < 1500 and not list(t.rglob("PWNED")), "%s %s: nothing raw, bounded: %d" % (label, args, len(text)))
            expect(not (t / "Dockerfile").exists() and not (t / "render.yaml").exists(), "%s %s: nothing written" % (label, args))
    # A raw ESC inside the file's JSON string is not valid JSON: the file is said unreadable, and nothing raw is echoed.
    (t / "server/package.json").write_bytes(b'{"name": "s", "main": "x\x1b[31m.js", "dependencies": {"express": "4"}}\n')
    out = deploy(r, t)
    expect(esc not in out.stdout + out.stderr, "no raw ESC reaches the terminal")
    # The smoke side refuses a name too, on its own: a deploy that printed one (stand-in) is not trusted.
    s = monorepo(r, "hostile-stub")
    (s / ".uak/bin/deploy").write_text(
        "#!/usr/bin/env bash\n"
        "printf '%s\\n' 'DEPLOY express · target Render (Blueprint, one Docker web service) · port $PORT (default 3000)'\n"
        "printf '%s\\n' \"DEPLOY start: node x';touch PWNED;'.js (from x';touch PWNED;'.js)\"\n", encoding="utf-8")
    d = detect(r, s)
    expect(d.returncode != 0 and not d.stdout.strip() and "SMOKE_REFUSED" in d.stderr and not (s / "PWNED").exists(), "detect distrusts a name: %d %s %s" % (d.returncode, d.stdout, d.stderr))
    h = detect(r, project(r, "hostile-refused", {"package.json": pkg(name="q"), "server/package.json": '{"main": "x\';touch PWNED;\'.js", "dependencies": {"express": "4"}}\n'}))
    expect(h.returncode != 0 and not h.stdout.strip() and "SMOKE_REFUSED" in h.stderr, "detect says deploy refused: %s" % h.stderr)
    return "quote (also with --write), ESC, escape sequence, 5000 characters and $( are refused"


TESTS = [express_in_server_with_vite_in_web_is_found, express_alone_is_found, the_health_route_becomes_the_smoke_path,
         write_never_overwrites, known_stacks_answer_as_before, a_hostile_start_file_is_refused_in_both_modes]
# The rows that only read files and print lines run on Linux and macOS: a process costs ~8 times more on a Windows runner
# (the Windows table has little room), and nothing in them depends on the system.
TESTS_NOT_ON_WINDOWS = [the_dockerignore_covers_every_env, the_health_route_is_never_stated_as_certain,
                        the_dockerfile_matches_what_the_server_needs, a_start_script_for_development_is_said,
                        express_must_be_a_dependency_in_a_file_that_reads]
if sys.platform != "win32":
    TESTS += TESTS_NOT_ON_WINDOWS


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
