#!/usr/bin/env python3
"""regions: the named regions of a version of a file, so two tasks can share a file (UAK-204).

    regions.py list FILE [--as NAME]                       name<TAB>start-end[,start-end] per region, by line number
    regions.py plan --repo DIR --rev REV --specs FILE [--rev-name NAME]   every region a plan names exists in the base: one sentence per
                                                           problem on stdout, exit 1
    regions.py check --repo DIR --old REV --new REV|:0 --files FILE --specs FILE --task ID
                                                           every changed line of each file lies in a region of the task;
                                                           no region another live claim holds is deleted or renamed

A region is a name, never a line number: a function, a class or a method (`Class.method`, a nested function
`outer.inner`) in Python (the standard `ast`), a function in shell, a top-level function, class or `name = function`/arrow
assignment in JavaScript and TypeScript (a small scanner: the code starts in column 0 and ends at the first line back in
column 0), and in any text file a marked block named `block:NAME`, the lines from the one that holds
`uak-region:` + `begin NAME` to the one that holds `uak-region:` + `end NAME`. A region starts at the decorators and at
the comments directly above it (same indentation, no blank line between). Two definitions with one name are one region.

What a task may change comes from the published plan (the shell passes its Paths), and where each region is comes from
the base and the branch versions of the file, read here from Git, never from the branch's own declaration. A file that
does not parse, markers that do not pair, a region that cannot be found: refused with a sentence, never allowed.
Standard library only, Python 3.8+. Exit 0 ok, 1 refused (sentences on stdout), 2 usage."""
import ast
import difflib
import re
import subprocess
import sys

MARK = "uak-region:"
BLOCK_RE = re.compile(re.escape(MARK) + r"(begin|end)[ \t]+([A-Za-z0-9_.$-]+)")
PY_EXT = (".py", ".pyw")
SH_EXT = (".sh", ".bash", ".ksh", ".zsh")
JS_EXT = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
SH_DEF = re.compile(r"^([ \t]*)(?:function[ \t]+([A-Za-z_][\w.:-]*)[ \t]*(?:\([ \t]*\))?[ \t]*(\{|$)|"
                    r"([A-Za-z_][\w.:-]*)[ \t]*\([ \t]*\)[ \t]*(\{|\(|$))")
SH_HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_]\w*)\2")
JS_NAME = r"[A-Za-z_$][\w$]*"
JS_FUNC = r"(?:async[ \t]+)?(?:function\b|\([^()]*\)[ \t]*(?::[^=]*)?=>|" + JS_NAME + r"[ \t]*=>)"
JS_DEFS = (
    re.compile(r"^(?:export[ \t]+(?:default[ \t]+)?)?(?:async[ \t]+)?function[ \t]*\*?[ \t]*(" + JS_NAME + r")[ \t]*[(<]"),
    re.compile(r"^(?:export[ \t]+(?:default[ \t]+)?)?(?:abstract[ \t]+)?class[ \t]+(" + JS_NAME + r")\b"),
    re.compile(r"^(?:export[ \t]+)?(?:const|let|var)[ \t]+(" + JS_NAME + r")[ \t]*(?::[^=]*)?=[ \t]*" + JS_FUNC),
    re.compile(r"^(" + JS_NAME + r"(?:\." + JS_NAME + r")*)[ \t]*=[ \t]*" + JS_FUNC),
)
CLOSERS = ("}", ")", "]")


class Refused(Exception):
    """A sentence for the person: the file or the claim cannot be checked, so nothing is allowed."""


# ---------------------------------------------------------------- finding regions

def kind_of(path, text):
    low = path.lower()
    if low.endswith(PY_EXT):
        return "python"
    if low.endswith(SH_EXT):
        return "shell"
    if low.endswith(JS_EXT):
        return "js"
    first = text.split("\n", 1)[0]
    if first.startswith("#!"):
        if "python" in first:
            return "python"
        if "node" in first or "deno" in first:
            return "js"
        if re.search(r"\b(ba|z|k|da)?sh\b", first):
            return "shell"
    return None


def split_lines(text):
    """Lines as Git numbers them: split at LF only; a CRLF file keeps its CR out of the scanners. A lone CR is refused:
    Python would count it as a line end and every line number after it would be off by one."""
    if "\r" in text.replace("\r\n", ""):
        raise Refused("has a carriage return without a line feed; its regions cannot be numbered: claim the whole file")
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def indent(line):
    return len(line) - len(line.lstrip(" \t"))


def comments_above(lines, start, col, prefixes):
    """The first line of a region: its comments (and decorators) directly above, at its indentation, with no blank line."""
    i = start - 1
    while i >= 1:
        prev = lines[i - 1]
        s = prev.strip()
        if not s or indent(prev) != col or not s.startswith(prefixes) or (i == 1 and s.startswith("#!")):
            break
        i -= 1
    return i + 1


def python_regions(text, lines):
    try:
        tree = ast.parse(text.replace("\r\n", "\n"))
    except (SyntaxError, ValueError) as exc:
        where = getattr(exc, "lineno", None)
        raise Refused("does not parse as Python (%s%s); its regions cannot be found: claim the whole file"
                      % ("line %s: " % where if where else "", getattr(exc, "msg", None) or exc))
    out = []

    def visit(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                start = min([d.lineno for d in node.decorator_list] + [node.lineno])
                start = comments_above(lines, start, indent(lines[node.lineno - 1]), ("#", "@"))
                out.append((name, start, node.end_lineno))
                visit(node.body, name + ".")
                continue
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(node, attr, None)
                if isinstance(sub, list) and sub and isinstance(sub[0], ast.stmt):
                    visit(sub, prefix)
            for h in getattr(node, "handlers", None) or []:
                visit(h.body, prefix)
            for c in getattr(node, "cases", None) or []:
                visit(c.body, prefix)

    visit(tree.body, "")
    return out


def scan_end(lines, i, col, skip):
    """The last line of a definition that starts at line i (1-based): the first later line back at its indentation or
    less ends it, inclusive when it closes (`}`, `)`, `]`), else the definition ended at the non-blank line before."""
    last = i
    j = i + 1
    while j <= len(lines):
        if j in skip:
            last = j
            j += 1
            continue
        line = lines[j - 1]
        if line.strip():
            if indent(line) <= col:
                return j if line.lstrip(" \t").startswith(CLOSERS) else last
            last = j
        j += 1
    return last


def heredoc_lines(lines):
    """Line numbers inside shell here-documents: a body at column 0 there is text, not the end of a function."""
    skip, j = set(), 0
    while j < len(lines):
        m = SH_HEREDOC.search(lines[j]) if "<<<" not in lines[j] else None
        if m:
            word, dash = m.group(3), m.group(1) == "-"
            k = j + 1
            while k < len(lines) and (lines[k].lstrip("\t") if dash else lines[k]) != word:
                k += 1
            if k < len(lines):
                skip.update(range(j + 2, k + 2))
                j = k + 1
                continue
        j += 1
    return skip


def shell_regions(lines):
    skip = heredoc_lines(lines)
    out = []
    for n, line in enumerate(lines, 1):
        if n in skip:
            continue
        m = SH_DEF.match(line)
        if not m:
            continue
        col = len(m.group(1))
        name = m.group(2) or m.group(4)
        opener = m.group(3) if m.group(2) else m.group(5)
        start = comments_above(lines, n, col, ("#",))
        first = n
        if not opener:  # `name()` then `{` alone on the next line
            k = n + 1
            while k <= len(lines) and not lines[k - 1].strip():
                k += 1
            if k > len(lines) or lines[k - 1].strip() not in ("{", "("):
                continue
            first = k
        out.append((name, start, scan_end(lines, first, col, skip)))
    return nest(out)


def js_regions(lines):
    out = []
    for n, line in enumerate(lines, 1):
        for rx in JS_DEFS:
            m = rx.match(line)
            if m:
                start = comments_above(lines, n, 0, ("//", "/*", "*", "@"))
                out.append((m.group(1), start, scan_end(lines, n, 0, set())))
                break
    return out


def nest(found):
    """A definition inside another one's lines is named outer.inner (shell: a function defined in a function)."""
    out = []
    for name, s, e in found:
        parent = None
        for pname, ps, pe in out:
            if ps <= s and e <= pe and (ps, pe) != (s, e):
                if parent is None or (ps >= parent[1] and pe <= parent[2]):
                    parent = (pname, ps, pe)
        out.append(((parent[0] + "." if parent else "") + name, s, e))
    return out


def block_regions(lines):
    out, open_ = [], None
    seen = set()
    for n, line in enumerate(lines, 1):
        for m in BLOCK_RE.finditer(line):
            what, name = m.group(1), m.group(2)
            if what == "begin":
                if open_:
                    raise Refused("has the marker begin %s at line %d inside block %s (opened at line %d): blocks do not "
                                  "nest" % (name, n, open_[0], open_[1]))
                if name in seen:
                    raise Refused("marks block %s twice (line %d): give each block its own name" % (name, n))
                open_ = (name, n)
            else:
                if not open_ or open_[0] != name:
                    raise Refused("has the marker end %s at line %d with no begin %s open before it" % (name, n, name))
                out.append(("block:" + name, open_[1], n))
                seen.add(name)
                open_ = None
    if open_:
        raise Refused("opens block %s at line %d and never ends it (end %s)" % (open_[0], open_[1], open_[0]))
    return out


def find_regions(path, text):
    """{name: [(start, end), ...]} for one version of a file, and its kind (None: marked blocks only)."""
    lines = split_lines(text)
    kind = kind_of(path, text)
    found = block_regions(lines)
    if kind == "python":
        found += python_regions(text, lines)
    elif kind == "shell":
        found += shell_regions(lines)
    elif kind == "js":
        found += js_regions(lines)
    regs = {}
    for name, s, e in found:
        regs.setdefault(name, []).append((s, e))
    return regs, kind, lines


# ---------------------------------------------------------------- specs (what the plan names)

def parse_spec(spec):
    """("fn", "Class.method") | ("block", NAME) | ("new", NAME)."""
    if spec.startswith("block:"):
        return "block", spec[6:]
    if spec.startswith("new:"):
        return "new", spec[4:]
    return "fn", spec


def spans_for(spec, regs, old_regs=None):
    kind, name = parse_spec(spec)
    if kind == "block":
        return list(regs.get("block:" + name, []))
    if kind == "new":
        if old_regs is not None and (name in old_regs or "block:" + name in old_regs):
            return []
        return list(regs.get(name, [])) + list(regs.get("block:" + name, []))
    return list(regs.get(name, []))


def show(path, spec):
    return "%s#%s" % (path, spec)


# ---------------------------------------------------------------- Git

def git_blob(repo, rev, path):
    obj = (":" + path) if rev == ":0" else "%s:%s" % (rev, path)
    p = subprocess.run(["git", "-C", repo, "cat-file", "blob", obj], capture_output=True)
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "surrogateescape")


FOLD = {"Á": "á", "É": "é", "Í": "í", "Ó": "ó", "Ú": "ú", "Ü": "ü", "Ñ": "ñ", "À": "à", "È": "è", "Ì": "ì", "Ò": "ò",
        "Ù": "ù", "Â": "â", "Ê": "ê", "Î": "î", "Ô": "ô", "Û": "û", "Ç": "ç", "Ã": "ã", "Õ": "õ"}


def fold(p):
    """The case folding of normalize_paths (ASCII and the accented capitals it lists)."""
    return "".join(FOLD.get(c, c.lower() if c < "\x80" else c) for c in p)


def resolve(repo, rev, folded):
    """The real path in REV whose folded form is `folded` (Paths are case-folded); None when absent, a Refused when two."""
    p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", "ls-tree", "-r", "-z", "--name-only", rev],
                       capture_output=True)
    if p.returncode != 0:
        raise Refused("cannot read the base %s" % rev)
    hits = [n for n in p.stdout.decode("utf-8", "surrogateescape").split("\0") if n and fold(n) == folded]
    if len(hits) > 1:
        raise Refused("%s names %d files that differ only in case (%s): claim them whole" % (folded, len(hits), ", ".join(hits)))
    return hits[0] if hits else None


def read_tsv(path, width):
    rows = []
    with open(path, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if line:
                parts = line.split("\t")
                if len(parts) != width:
                    raise Refused("internal: a malformed line in %s: %r" % (path, line))
                rows.append(parts)
    return rows


# ---------------------------------------------------------------- plan

def plan(repo, rev, specs_file, rev_name=None):
    problems = []
    cache = {}
    for folded, spec in read_tsv(specs_file, 2):
        try:
            if folded not in cache:
                real = resolve(repo, rev, folded)
                if real is None:
                    cache[folded] = Refused("is not a file in the base (%s): a new file is claimed whole (%s)"
                                            % (rev_name or rev, folded))
                else:
                    text = git_blob(repo, rev, real)
                    try:
                        cache[folded] = (real,) + find_regions(real, text or "")
                    except Refused as exc:
                        cache[folded] = exc
            got = cache[folded]
            if isinstance(got, Refused):
                raise got
            real, regs, kind, _ = got
            k, name = parse_spec(spec)
            if k == "fn" and kind is None:
                raise Refused("has no parser for functions (Python, shell and JavaScript have one): claim a marked block "
                              "(%s#block:NAME) or the whole file" % real)
            if k == "new":
                if name in regs or "block:" + name in regs:
                    raise Refused("already has %s in the base: it is not new; claim it as %s" % (
                        name, show(real, name if name in regs else "block:" + name)))
                continue
            if not spans_for(spec, regs):
                names = sorted(regs)
                listed = ", ".join(names[:25]) + (" and %d more" % (len(names) - 25) if len(names) > 25 else "")
                raise Refused("has no region %s in the base; it has: %s" % (spec, listed or "no region at all"))
        except Refused as exc:
            hint = ""
            if "is not a file" in str(exc) and "#" not in folded:
                hint = " (if %s#%s is itself a file name, write its # as \\#)" % (folded, spec)
            problems.append("%s: %s%s." % (show(folded, spec), exc, hint))
    for p in problems:
        print(p)
    return 1 if problems else 0


# ---------------------------------------------------------------- check

def innermost(regs, line):
    best = None
    for name, spans in regs.items():
        for s, e in spans:
            if s <= line <= e and (best is None or e - s < best[2] - best[1]):
                best = (name, s, e)
    return best


def allowed_line(n, lines, regs, owned):
    """owned: the spans of the task's regions in this version. A blank line next to one (through blank lines) is
    allowed; any other line must lie in an owned span, and no region holding it may cross that span."""
    text = lines[n - 1] if 0 < n <= len(lines) else ""
    if not text.strip():
        for s, e in owned:
            a, b = s, e
            while a > 1 and not lines[a - 2].strip():
                a -= 1
            while b < len(lines) and not lines[b].strip():
                b += 1
            if a <= n <= b:
                return True
        return False
    for s, e in owned:
        if s <= n <= e:
            ok = True
            for spans in regs.values():
                for rs, re_ in spans:
                    if rs <= n <= re_ and not ((s <= rs and re_ <= e) or (rs <= s and e <= re_)):
                        ok = False
            if ok:
                return True
    return False


def ranges(nums):
    out = []
    for n in nums:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def opcodes(a, b):
    """Changed line ranges (0-based, end exclusive) of a -> b; the common head and tail are cut first (speed)."""
    lo = 0
    while lo < len(a) and lo < len(b) and a[lo] == b[lo]:
        lo += 1
    hi = 0
    while hi < len(a) - lo and hi < len(b) - lo and a[-1 - hi] == b[-1 - hi]:
        hi += 1
    sm = difflib.SequenceMatcher(None, a[lo:len(a) - hi], b[lo:len(b) - hi], autojunk=False)
    return [(t, i1 + lo, i2 + lo, j1 + lo, j2 + lo) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != "equal"]


def check_file(path, old_text, new_text, own, others, task):
    """Sentences for every way the change from old_text to new_text leaves the task's regions (empty: allowed)."""
    errs = []
    if old_text is None:
        return ["%s is not in the base: a region claim cannot add a file; claim it whole (%s)" % (path, path)]
    if new_text is None:
        return ["%s is deleted: a region claim cannot delete a file; claim it whole (%s)" % (path, path)]
    try:
        old_regs, _, old_lines = find_regions(path, old_text)
    except Refused as exc:
        return ["%s in the base %s" % (path, exc)]
    try:
        new_regs, _, new_lines = find_regions(path, new_text)
    except Refused as exc:
        return ["%s in the branch %s" % (path, exc)]
    for spec in own:
        k, name = parse_spec(spec)
        if k == "new" and (name in old_regs or "block:" + name in old_regs):
            errs.append("%s: %s already exists in the base, so it is no longer new; a human amends the Paths to %s"
                        % (show(path, spec), name, show(path, name)))
    owned_old = [s for spec in own for s in spans_for(spec, old_regs, old_regs) if parse_spec(spec)[0] != "new"]
    owned_new = [s for spec in own for s in spans_for(spec, new_regs, old_regs)]
    bad = []  # (side, first, last, hunk, region or None)
    for _, i1, i2, j1, j2 in opcodes(old_lines, new_lines):
        hunk = "@@ -%d,%d +%d,%d @@" % (i1 + (1 if i2 > i1 else 0), i2 - i1, j1 + (1 if j2 > j1 else 0), j2 - j1)
        # One sentence per stretch of refused lines, said on the branch side when both sides of the hunk are refused.
        for side, lines, regs, owned, lo, hi in (("branch", new_lines, new_regs, owned_new, j1, j2),
                                                 ("base", old_lines, old_regs, owned_old, i1, i2)):
            out = [n for n in range(lo + 1, hi + 1) if not allowed_line(n, lines, regs, owned)]
            for a, b in ranges(out):
                inner = innermost(regs, a)
                bad.append((side, a, b, hunk, inner[0] if inner else None))
            if out:
                break
    for side, a, b, hunk, region in bad[:6]:
        where = ("in region %s, not a region of %s" % (region, task)) if region else "outside every region"
        lines = "line %d" % a if a == b else "lines %d-%d" % (a, b)
        errs.append("%s: the change at %s of the %s (hunk %s) falls %s" % (path, lines, side, hunk, where))
    if len(bad) > 6:
        errs.append("%s: and %d more change(s) outside the regions of %s" % (path, len(bad) - 6, task))
    for label, spec in others:
        k, name = parse_spec(spec)
        if k == "new":
            continue
        key = name if k == "fn" else "block:" + name
        if key in old_regs and key not in new_regs:
            errs.append("%s: the branch deletes or renames %s, which %s holds" % (path, show(path, spec), label))
    return errs


def check(repo, old, new, files_file, specs_file, task):
    specs = read_tsv(specs_file, 3)
    errs = []
    for real, folded in read_tsv(files_file, 2):
        own = [s for label, p, s in specs if label == "self" and p == folded]
        others = [(label, s) for label, p, s in specs if label != "self" and p == folded]
        if not own:
            errs.append("%s: no region of %s names this file" % (real, task))
            continue
        errs += check_file(real, git_blob(repo, old, real), git_blob(repo, new, real), own, others, task)
    for e in errs:
        print(e)
    return 1 if errs else 0


# ---------------------------------------------------------------- command line

def main(argv):
    if not argv:
        print(__doc__.strip().split("\n\n")[1])
        return 2
    cmd, rest = argv[0], argv[1:]
    opts, pos = {}, []
    i = 0
    while i < len(rest):
        if rest[i].startswith("--") and i + 1 < len(rest):
            opts[rest[i][2:]] = rest[i + 1]
            i += 2
        else:
            pos.append(rest[i])
            i += 1
    try:
        if cmd == "list" and len(pos) == 1:
            with open(pos[0], "rb") as fh:
                text = fh.read().decode("utf-8", "surrogateescape")
            regs, _, _ = find_regions(opts.get("as", pos[0]), text)
            for name in sorted(regs, key=lambda n: (regs[n][0][0], n)):
                print("%s\t%s" % (name, ",".join("%d-%d" % se for se in regs[name])))
            return 0
        if cmd == "plan" and {"repo", "rev", "specs"} <= set(opts):
            return plan(opts["repo"], opts["rev"], opts["specs"], opts.get("rev-name"))
        if cmd == "check" and {"repo", "old", "new", "files", "specs", "task"} <= set(opts):
            return check(opts["repo"], opts["old"], opts["new"], opts["files"], opts["specs"], opts["task"])
    except Refused as exc:
        print("%s %s." % (pos[0] if pos else "the file", exc))
        return 1
    except Exception as exc:  # noqa: BLE001 - never a traceback, never an allow
        print("regions.py could not check this (%s: %s): refused." % (type(exc).__name__, exc))
        return 1
    print("usage: " + __doc__.strip().split("\n\n")[1].splitlines()[0].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
