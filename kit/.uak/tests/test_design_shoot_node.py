#!/usr/bin/env python3
"""UAK-362: design shoot uses the project's Node Playwright when Python's is absent.
The project's stand-in chromium requests the real loopback page. No browser, npm install or external network."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from unittest import SkipTest

from test_design_color import png
from test_design_shoot_qa import Env
from test_hack import resolve_binary


PACKAGES = ("playwright", "@playwright/test", "playwright-core")
VIEWS = [(1920, 1080, 1), (1280, 720, 1), (390, 844, 2)]
PNG = png(3, 2, [("#276cba", 1)])
# The scripts are compared to the candidate's own probes, including their complete bodies.
FAKE = r"""
const fs = require('fs'), path = require('path');
const read = name => fs.readFileSync(path.join(__dirname, name));
const probes = JSON.parse(read('probes.json'));
const log = (...row) => fs.appendFileSync(process.env.FAKE_PW_LOG, JSON.stringify(row) + '\n');
function page(options) {
  const {width: w, height: h} = options.viewport;
  log('page', w, h, options.deviceScaleFactor || 1);
  return {
    on() {}, async waitForTimeout() {}, async close() {},
    async goto(url) {
      const target = new URL(url);
      if (target.hostname !== '127.0.0.1') throw Error('expected a loopback address');
      if (process.env.FAKE_MISSING) target.pathname = '/missing.html';
      return new Promise((resolve, reject) => {
        const req = require('http').get(target, res => {
          let body = '';
          res.setEncoding('utf8');
          res.on('data', chunk => { body += chunk; });
          res.on('error', reject);
          res.on('end', () => {
            log('goto', w, target.pathname, res.statusCode, body);
            if (process.env.FAKE_POLLS) return reject(Error('page.goto: Timeout 60000ms exceeded.'));
            resolve({ok: () => res.statusCode >= 200 && res.statusCode < 300, status: () => res.statusCode});
          });
        });
        req.on('error', reject);
        req.setTimeout(5000, () => req.destroy(Error('loopback request timed out')));
      });
    },
    async evaluate(expression, arg) {
      const source = String(expression), data = JSON.stringify(arg || {});
      const key = Object.keys(probes).find(k => source.includes(probes[k]) || data.includes(JSON.stringify(probes[k])));
      if (!key && source.includes('scrollHeight')) return 12620;
      log('evaluate', w, key || 'unknown');
      if (key === 'MEDIA') return 0;
      if (key === 'QA') return {w, gl:true, share:93, overflow:false, upscaled:[], sig:{head:[0,0,1,1]}, textRects:[[2,3,4,5]]};
      if (key === 'MASS') {
        if (!data.includes(read('pixel.png').toString('base64')) || !data.includes('[[2,3,4,5]]'))
          throw Error('MASS must receive the projector PNG and QA text rectangles');
        return {mass:{centroid:[0.3,0.6], box:[0,0,1,1], share:0.25}};
      }
      throw Error('unknown probe');
    },
    async screenshot(opts) {
      const name = path.basename(opts.path);
      log('shot', w, name, !!opts.fullPage, opts.timeout);
      if (name === process.env.FAKE_TIMEOUT) throw Error('Page.screenshot: Timeout exceeded');
      const bytes = read('pixel.png');
      fs.writeFileSync(opts.path, bytes);
      return bytes;
    }
  };
}
exports.chromium = {async launch() {
  log('launch', JSON.parse(read('package.json')).name);
  return {
    async newPage(options) { return page(options); },
    async newContext(options) { return {async newPage() { return page(options); }, async close() {}}; },
    async close() {}
  };
}};
"""


def project(e, package):
    import design_round as dr
    root = e.project()
    for name in PACKAGES:
        folder = root / "node_modules" / name
        folder.mkdir(parents=True)
        # An unavailable export stops Node from finding a real package in an ancestor of the temp directory.
        entry = "./capture.cjs" if name == package else None
        (folder / "package.json").write_text(json.dumps({"name": name, "exports": {".": entry}}), encoding="utf-8")
        if entry:
            (folder / entry).write_text(FAKE, encoding="utf-8")
            (folder / "pixel.png").write_bytes(PNG)
            probes = {"QA": dr.QA_JS, "MEDIA": dr.MEDIA_JS, "MASS": dr.MASS_JS}
            (folder / "probes.json").write_text(json.dumps(probes), encoding="utf-8")
    e.log.write_text("", encoding="utf-8")
    return root


def detect(e, root, python=False):
    # The project argument and the working directory deliberately differ. Ask only for the public command and label.
    code = ("import json,sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); import design_round as dr; "
            "print(json.dumps(dr.find_capture(Path(sys.argv[2])),default=str))")
    env = dict(e.base, PYTHONPATH=str(e.site) if python else e.base["PYTHONPATH"])
    result = subprocess.run([sys.executable, "-S", "-c", code, str(e.pkg / "bin/lib"), str(root)], cwd=e.tmp,
                            env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def node_playwright_is_found_from_the_project(e):
    for name in PACKAGES:
        root = project(e, name)
        cmd, how = detect(e, root)
        assert cmd and how == "playwright (node, from the project)", "%s: expected Node capture, got %s" % (name, how)
        assert Path(cmd[0]).stem.lower() == "node" and any(Path(a).name == "design_shoot_node.js" for a in cmd), cmd
        e.design(root, "shoot", "R1")
        assert ["launch", name] in e.calls(), "%s did not supply chromium" % name
    # No Python Playwright and no usable Node package: warn about both ways to install before attempting a shot.
    root = project(e, None)
    result = e.design(root, "shoot", "R1", ok=(1,))
    assert "no capture tool" in result.stderr and "pip install playwright" in result.stderr, result.stderr
    assert re.search(r"\bnpm (?:install|i)\b[^\n]*playwright", result.stderr), result.stderr
    assert not e.calls() and not list(root.rglob("qa.json")), "a refused capture leaves no report"


def the_node_capture_writes_what_python_writes(e):
    root = project(e, "playwright")
    result = e.design(root, "shoot", "R1")
    assert "captured v1" in result.stdout, result.stdout
    variant = root / ".uak/design/rounds/R1/v1"
    calls = e.calls()
    assert sorted(tuple(c[1:]) for c in calls if c[0] == "page") == sorted(VIEWS), calls
    qa = json.loads((variant / "qa.json").read_text(encoding="utf-8"))
    assert set(qa) == {"1920", "1280", "390"}, qa
    for width, _, _ in VIEWS:
        view = str(width)
        q = qa[view]
        assert q["w"] == width and q["gl"] is True and q["share"] == 93 and q["errors"] == 0 and not q["first"], q
        assert "textRects" not in q, q
        probes = [c[2] for c in calls if c[:2] == ["evaluate", width]]
        assert probes == ["MEDIA", "MEDIA", "QA"] + (["MASS"] if width == 1920 else []), probes
        for suffix in ("", "-full"):
            name = view + suffix + ".png"
            assert (variant / name).read_bytes() == PNG, name
            shots = [c for c in calls if c[:3] == ["shot", width, name]]
            assert len(shots) == 1 and shots[0][3] == bool(suffix), shots
    assert qa["1920"]["sig"]["mass"]["centroid"] == [0.3, 0.6], qa["1920"]

    root = project(e, "playwright")
    result = e.design(root, "shoot", "R1", env={"FAKE_TIMEOUT": "390-full.png"})
    assert "DESIGN_SHOOT QA v1 390-full timed out after" in result.stderr and "pause loops off screen" in result.stderr, result.stderr
    variant = root / ".uak/design/rounds/R1/v1"
    qa = json.loads((variant / "qa.json").read_text(encoding="utf-8"))
    assert "390-full" in " ".join(qa["timeouts"]) and not (variant / "390-full.png").exists(), qa
    assert all((variant / name).read_bytes() == PNG for name in ("1920.png", "1280.png", "390.png", "1920-full.png", "1280-full.png"))


def a_linked_round_loads_the_variant_over_http(e):
    root = project(e, "playwright")
    logical = root / ".uak/design/rounds/R1"
    physical = root / "round with spaces"
    logical.rename(physical)
    try:
        logical.symlink_to(physical, target_is_directory=True)
    except OSError as exc:
        if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
            raise SkipTest("cannot create a directory symlink") from exc
        raise
    result = e.design(root, "shoot", "R1")
    visits = [c for c in e.calls() if c[0] == "goto"]
    expected = (physical / "v1/index.html").read_text(encoding="utf-8")
    assert len(visits) == 3 and all(c[2:] == ["/v1/index.html", 200, expected] for c in visits), visits
    assert "captured v1" in result.stdout and (physical / "v1/qa.json").is_file(), result.stdout


def an_http_error_is_not_a_capture(e):
    root = project(e, "playwright")
    result = e.design(root, "shoot", "R1", env={"FAKE_MISSING": "1"}, ok=(0, 1))
    visits = [c for c in e.calls() if c[0] == "goto"]
    assert visits and visits[0][3] == 404, visits
    assert result.returncode == 1 and "404" in result.stderr, result.stdout + result.stderr
    assert "captured v1" not in result.stdout and "not captured: v1" in result.stderr, result.stdout
    variant = root / ".uak/design/rounds/R1/v1"
    assert not list(variant.glob("*.png")) and not (variant / "qa.json").exists(), "captured an HTTP error page"


def a_page_that_never_goes_idle_is_still_captured(e):
    root = project(e, "playwright")
    result = e.design(root, "shoot", "R1", env={"FAKE_POLLS": "1"}, ok=(0, 1))
    variant = root / ".uak/design/rounds/R1/v1"
    assert "captured v1" in result.stdout and (variant / "qa.json").is_file(), result.stdout + result.stderr
    qa = json.loads((variant / "qa.json").read_text(encoding="utf-8"))
    for width, _, _ in VIEWS:
        q = qa[str(width)]
        assert q["errors"] == 1 and q["first"].startswith("load: ") and "Timeout" in q["first"], q
        assert all((variant / (str(width) + end)).read_bytes() == PNG for end in (".png", "-full.png")), width


def python_playwright_stays_first(e):
    root = project(e, "playwright")
    cmd, how = detect(e, root, python=True)
    assert cmd and Path(cmd[0]).samefile(sys.executable) and how == "playwright (webapp-testing)", how
    assert not e.calls(), "Node was launched despite Python Playwright being installed"


TESTS = [node_playwright_is_found_from_the_project, the_node_capture_writes_what_python_writes,
         a_linked_round_loads_the_variant_over_http, an_http_error_is_not_a_capture,
         a_page_that_never_goes_idle_is_still_captured, python_playwright_stays_first]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak shoot node ") as tmp:
        e = Env(tmp, resolve_binary("bash"), args.package.resolve())
        missing = e.tmp / "missing"
        missing.mkdir()
        (missing / "playwright.py").write_text("raise ImportError('Python Playwright unavailable')\n", encoding="utf-8")
        for key in ("NODE_PATH", "NODE_OPTIONS", "UAK_TEST_NODE_PLAYWRIGHT", "FAKE_TIMEOUT", "FAKE_MISSING", "FAKE_POLLS"):
            e.base.pop(key, None)
        e.base.update(HOME=tmp, USERPROFILE=tmp, PYTHONPATH=str(missing), PYTHONNOUSERSITE="1",
                      FAKE_PW_LOG=str(e.log), PLAYWRIGHT_BROWSERS_PATH=str(e.tmp / "no-browsers"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            if not shutil.which("node"):
                print("SKIP %s (no node)" % test.__name__)
                skipped += 1
                continue
            try:
                test(e)
                print("PASS " + test.__name__)
            except SkipTest as exc:
                skipped += 1
                print("SKIP %s (%s)" % (test.__name__, exc))
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
    print("DESIGN_SHOOT_NODE_RESULT %s failed=%d skipped=%d" % ("FAIL" if failed else "PASS", failed, skipped))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
