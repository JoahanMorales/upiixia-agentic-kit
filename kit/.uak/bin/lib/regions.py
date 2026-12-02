#!/usr/bin/env python3
"""regions: the named regions of a version of a file, so two tasks can share a file (UAK-204).

    regions.py list FILE [--as NAME]                       name<TAB>start-end[,start-end] per region, by line number;
                                                           a constant whose list is held by entry adds <TAB>items:KEY,...
    regions.py plan --repo DIR --rev REV --specs FILE [--rev-name NAME]   every region a plan names exists in the base: one sentence per
                                                           problem on stdout, exit 1
    regions.py check --repo DIR --old REV --new REV|:0 --files FILE --specs FILE --task ID
                                                           every changed line of each file lies in a region of the task;
                                                           no region another live claim holds is deleted or renamed;
                                                           what the task does not hold is unchanged, in place, and read
                                                           in the same context (a region cannot grow over it)
    regions.py reads --repo DIR --old REV --new REV --specs FILE --merges FILE
                                                           UAK-207: READ-CHANGED / READ-UNKNOWN per region or path a task
                                                           reads that is not byte for byte the same in both; exit 0
    regions.py suggest --repo DIR --old REV --new REV --files FILE --specs FILE
                                                           UAK-207: READS? PATH#NAME (at most five) for what the task's
                                                           changed lines name outside its Paths and Reads; exit 0
    regions.py rowjoin --repo DIR --mb REV --base REV --tip REV --path PATH --specs FILE --out FILE
                                                           UAK-210: PATH from the base with the rows the task holds as
                                                           the tip has them, written to FILE when proved; exit 1 refused
    regions.py rowproof --repo DIR --mb REV --base REV --tip REV --path PATH --specs FILE --result BLOB
                                                           UAK-210: BLOB is the base plus the task's held rows (row_proof)
    regions.py itemjoin|itemproof (the options of rowjoin|rowproof)
                                                           UAK-223: the same for the entries a task holds in a list
                                                           (NAME:item:KEY, NAME:new:item:KEY): item_join, item_proof

A region is a name, never a line number: a function, a class or a method (`Class.method`, a nested function
`outer.inner`) in Python (the standard `ast`), a function in shell, a top-level function, class or `name = function`/arrow
assignment in JavaScript and TypeScript (a small scanner: the code starts in column 0 and ends at the first line back in
column 0), and in any text file a marked block named `block:NAME`, the lines from the one that holds
`uak-region:` + `begin NAME` to the one that holds `uak-region:` + `end NAME`. A region starts at the decorators and at
the comments directly above it (same indentation, no blank line between). Two definitions with one name are one region.

UAK-209: in a Markdown file (.md, .markdown) `row:KEY` is every row of its tables whose KEY is KEY. A table is a line that
starts with `|` (up to three spaces before it) directly followed by a delimiter line (`|---|:-:|`, a dash in every cell,
as many cells as the header), then every following line that starts with `|`; it ends at the first line that does not,
as the forge's renderer ends it at a blank line or another block. Nothing in a fenced code block or a multi-line HTML
comment is a table. A row's KEY is the first word of its first cell (split at every `|` not escaped as `\\|`), with its
backticks and leading spaces and tabs removed; the word ends at a space, a tab, a comma or the end of the cell, so
`claim` is not `claims` nor `claim:`, and case counts. A word with a quote, a backslash or a shell character (ROW_KEY) is
no KEY: that row is held only with the whole file. A header and a delimiter line belong to no row. Rows are looked for
only when a plan names a row of that file, so a plan with no `row:` reads exactly what it read before.

What a task may change comes from the published plan (the shell passes its Paths), and where each region is comes from
the base and the branch versions of the file, read here from Git, never from the branch's own declaration. A file that
does not parse, markers that do not pair, a region that cannot be found: refused with a sentence, never allowed.
Standard library only, Python 3.8+. Exit 0 ok, 1 refused (sentences on stdout), 2 usage."""
import ast
import collections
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
MD_EXT = (".md", ".markdown")
MD_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MD_PIPE = re.compile(r"^ {0,3}\|")
MD_DELIM = re.compile(r"^[ \t]*:?-+:?[ \t]*$")
MD_COMMENT = re.compile(r"^ {0,3}<!--")
ROW_WORD = re.compile(r"[^ \t,]*")
ROW_KEY = re.compile(r"^[^\s,#|\\$\"'`()\[\]{};&<>*?!~^%\x00-\x1f\x7f]+$")
ROW_RULE = ("a row KEY is the first word of the row's first cell (it ends at a space, a tab or a comma) and has no quote, "
            "backslash, backtick or any of # | $ ( ) [ ] { } ; & < > * ? ! ~ ^ %")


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


def is_markdown(path):
    return path.lower().endswith(MD_EXT)


def md_cells(line):
    """The cells of a table line (it starts with a pipe): split at every | that no backslash escapes."""
    s = line.strip(" \t")[1:]
    out, cur, i = [], [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        if s[i] == "|":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(s[i])
        i += 1
    rest = "".join(cur)
    if rest.strip(" \t") or not out:
        out.append(rest)
    return out


def row_key(line):
    """The KEY of a row: the first word of its first cell without backticks; None when that word cannot be a KEY."""
    word = ROW_WORD.match(md_cells(line)[0].replace("`", "").lstrip(" \t")).group(0)
    return word if ROW_KEY.match(word) else None


def md_scan(lines):
    """({line: (role, line that opened it)}, [(line, KEY or None)]) for the lines of a Markdown file, grouped as the
    renderer groups them: role fence, html (a multi-line comment), header, delimiter, row or text. One pass."""
    roles, rows, n, i = {}, [], len(lines), 0
    while i < n:
        line = lines[i]
        m = MD_FENCE.match(line)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            j = i + 1
            while j < n:
                c = MD_FENCE.match(lines[j])
                if c and c.group(1)[0] == m.group(1)[0] and len(c.group(1)) >= len(m.group(1)) and not c.group(2).strip(" \t"):
                    break
                j += 1
            for k in range(i, min(j, n - 1) + 1):
                roles[k + 1] = ("fence", i + 1)
            i = j + 1
            continue
        if MD_COMMENT.match(line) and "-->" not in line.split("<!--", 1)[1]:
            j = i + 1
            while j < n and "-->" not in lines[j]:
                j += 1
            for k in range(i, min(j, n - 1) + 1):
                roles[k + 1] = ("html", i + 1)
            i = j + 1
            continue
        if MD_PIPE.match(line) and i + 1 < n and MD_PIPE.match(lines[i + 1]):
            delim = md_cells(lines[i + 1])
            if all(MD_DELIM.match(c) for c in delim) and len(md_cells(line)) == len(delim):
                roles[i + 1], roles[i + 2] = ("header", i + 1), ("delimiter", i + 1)
                j = i + 2
                while j < n and MD_PIPE.match(lines[j]):
                    roles[j + 1] = ("row", i + 1)
                    rows.append((j + 1, row_key(lines[j])))
                    j += 1
                i = j
                continue
        roles[i + 1] = ("text", None)
        i += 1
    return roles, rows


def split_lines(text):
    """Lines as Git numbers them: split at LF only; a CRLF file keeps its CR out of the scanners. A lone CR is refused:
    Python would count it as a line end and every line number after it would be off by one."""
    if "\r" in text.replace("\r\n", ""):
        raise Refused("has a carriage return without a line feed; its regions cannot be numbered: claim the whole file")
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def raw_lines(text):
    """The same lines, each with its own line ending as in the file (LF, CRLF, none at the end): what the task does not
    hold is compared in these, never in split_lines (a CR added to a line `g` does not hold broke bash on it)."""
    out = [line + "\n" for line in text.split("\n")]
    out[-1] = out[-1][:-1]
    if out[-1] == "":
        out.pop()
    return out


def indent(line):
    return len(line) - len(line.lstrip(" \t"))


def comments_above(lines, start, col, prefixes):
    """The first line of a region: its comments (and decorators) directly above, at its indentation, with no blank line.
    A block's marker line is the block's, never a comment of the function under it."""
    i = start - 1
    while i >= 1:
        prev = lines[i - 1]
        s = prev.strip()
        if not s or indent(prev) != col or not s.startswith(prefixes) or (i == 1 and s.startswith("#!")) or MARK in s:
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


class _Consts(dict):
    """The constants of top_statements: {name: [(first, last)]}, and in firsts the line each statement starts at."""
    firsts = None


def top_statements(path, text, found=None):
    """UAK-222: the statements at the top of a file that give a name its value, held like a function: ({name: [(first,
    last)]}, {name: sentence}). A region is the whole statement (every line of a list, a table or a string) with the
    comments right above it. A name is refused, with the lines of each, when it is given a value more than once at the top
    (twice, `+=`, both arms of an `if`), when it is also a function or a class, when it is not the first of several names
    one statement gives (two names are never one region: tasks are compared by name), and when the end of its statement
    cannot be told for certain (never a guessed span). Python: assignments, read with `ast`; shell: `NAME=…`, `readonly`,
    `export`, `declare`/`typeset` and arrays, outside every function and here-document; JavaScript: `const`, `let`, `var`
    at column 0, read with the scanner of js_context (no parser here). found: (regs, kind, lines) from find_regions; None
    reads them from find_regions (the tables it keeps beside its result: the table of definitions stays as it was)."""
    if found is None:
        regs = find_regions(path, text)[0]
        return dict(getattr(regs, "consts", {})), dict(getattr(regs, "refused", {}))
    regs, kind, lines = found
    if kind not in ("python", "shell", "js"):
        return {}, {}
    import bisect
    total = len(lines)
    defs = {n: sp for n, sp in regs.items() if not n.startswith(("block:", "row:"))}
    in_def = set()
    for sp in defs.values():
        for s, e in sp:
            in_def.update(range(s, e + 1))
    gives = {}  # name -> [(how, first, last, extra)]: how is const (extra: the region's first line), with (extra: the
    #             statement's first name), unsure (extra: why) or other (an import, a loop, `+=`, a nested assignment)

    def give(name, how, a, b, extra=None):
        gives.setdefault(name, []).append((how, a, b, extra))

    def where(a, b):
        return ("line %d" % a) if a == b else ("lines %d-%d" % (a, b))

    if kind == "python":
        tree = ast.parse(text.replace("\r\n", "\n"))  # python_regions parsed it already
        scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
                  ast.GeneratorExp)
        cookie = re.compile(r"^[ \t\f]*#.*?coding[:=]")

        def bound(stmt):
            """(line, column, name) of every name the statement binds at the top of the module, in source order."""
            out = []

            def walk(node):
                for c in ast.iter_child_nodes(node):
                    if isinstance(c, scopes):
                        continue
                    if isinstance(c, ast.Name) and isinstance(c.ctx, ast.Store):
                        out.append((c.lineno, c.col_offset, c.id))
                    elif isinstance(c, ast.alias) and c.name != "*":
                        out.append((getattr(c, "lineno", stmt.lineno), getattr(c, "col_offset", 0), c.asname or c.name.split(".")[0]))
                    elif isinstance(c, ast.ExceptHandler) and c.name:
                        out.append((c.lineno, c.col_offset, c.name))
                    elif type(c).__name__ in ("MatchAs", "MatchStar", "MatchMapping"):
                        got = getattr(c, "rest" if type(c).__name__ == "MatchMapping" else "name", None)
                        if got:
                            out.append((c.lineno, c.col_offset, got))
                    walk(c)
            walk(stmt)
            return sorted(out)

        body = tree.body
        for idx, node in enumerate(body):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue  # python_regions has it (and every definition nested in an if or a try at the top)
            names = bound(node)
            a, b = node.lineno, node.end_lineno
            if names and (isinstance(node, ast.Assign) or (isinstance(node, ast.AnnAssign) and node.value is not None)):
                first = names[0][2]
                if (idx and body[idx - 1].end_lineno >= a) or (idx + 1 < len(body) and body[idx + 1].lineno <= b):
                    give(first, "unsure", a, b, "a line it shares with another statement (a `;`)")
                else:
                    start = max(comments_above(lines, a, 0, ("#",)), body[idx - 1].end_lineno + 1 if idx else 1)
                    while start < a and start <= 2 and cookie.match(lines[start - 1]):
                        start += 1  # the encoding line is the whole file's
                    give(first, "const", a, b, start)
                for line, _, nm in names[1:]:
                    give(nm, "with", a, b, first)
            else:
                for line, _, nm in names:
                    give(nm, "other", line, line)

    elif kind == "shell":
        ctx = shell_context(lines, lambda n: 0)
        skip = heredoc_lines(lines)
        full = "\n".join(lines) + "\n"
        offs = [0]
        for line in lines:
            offs.append(offs[-1] + len(line) + 1)
        head = re.compile(r"[ \t]*(?:(readonly|export|declare|typeset)((?:[ \t]+[-+][A-Za-z]+)*)[ \t]+)?"
                          r"(?=[A-Za-z_][A-Za-z0-9_]*(?:\[|\+?=))")
        word = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^\]\n]*\])?(\+?=)?")
        nested = re.compile(r"(?:^|[;&|{(]|\b(?:then|do|else|elif)\b)[ \t]*(?:(?:export|readonly|declare|typeset|local)"
                            r"(?:[ \t]+[-+]\w+)*[ \t]+)?([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=")

        def clean(n):
            return n not in in_def and n not in skip and ctx[n] == ((), False)

        def value_end(i):
            """The index just after the value that starts at i: quotes, $( ), ${ }, backquotes and an array ( ) may
            hold spaces and newlines; -1 when it cannot be told."""
            stack = []
            if full.startswith("(", i):
                stack.append("(")
                i += 1
            size = len(full)
            while i < size:
                c, top = full[i], (stack[-1] if stack else "")
                if top == "'":
                    j = full.find("'", i)
                    if j < 0:
                        return -1
                    stack.pop()
                    i = j + 1
                elif top in ('"', "`", "$'"):
                    if c == "\\":
                        i += 2
                    elif (top, c) in (('"', '"'), ("`", "`"), ("$'", "'")):
                        stack.pop()
                        i += 1
                    elif top == '"' and full.startswith(("$(", "${"), i):
                        stack.append(full[i:i + 2])
                        i += 2
                    elif top == '"' and c == "`":
                        stack.append("`")
                        i += 1
                    else:
                        i += 1
                elif c == "\\":
                    i += 2
                elif full.startswith(("$(", "${", "$'"), i):
                    stack.append(full[i:i + 2])
                    i += 2
                elif c in "'\"`":
                    stack.append(c)
                    i += 1
                elif not stack:
                    if c in " \t\n;&|<>":
                        return i
                    if c in "()":
                        return -1
                    i += 1
                elif top == "${":
                    if c == "}":
                        stack.pop()
                    i += 1
                elif c == "#" and full[i - 1] in " \t\n(":
                    j = full.find("\n", i)
                    i = size if j < 0 else j
                elif c == "(":
                    stack.append("(")
                    i += 1
                elif c == ")":
                    stack.pop()
                    i += 1
                else:
                    i += 1
            return -1

        def statement(n):
            """(how, names, last line or why) for the line n that starts with an assignment: const (only assignments,
            one statement ending on a line of its own), other (assignments in a statement that does more), command (an
            environment prefix: nothing is given), unsure."""
            m = head.match(full, offs[n - 1])
            if not m:
                return None
            kw, i, names, other = m.group(1), m.end(), [], False
            while True:
                w = word.match(full, i)
                if w and w.group(3):
                    names.append(w.group(1))
                    other = other or bool(w.group(2)) or w.group(3) == "+="
                    i = value_end(w.end())
                    if i < 0:
                        return "unsure", names, "a quote or a bracket it does not close"
                elif w and kw and (w.end() == len(full) or full[w.end()] in " \t\n;"):
                    i = w.end()  # export NAME, declare NAME: no value given
                elif names and not kw:
                    return "command", names, None
                else:
                    return "other", names, None
                while full.startswith(("\\\n", " ", "\t"), i):
                    i += 2 if full[i] == "\\" else 1
                c = full[i] if i < len(full) else "\n"
                if c == ";":
                    i += 1
                    while full.startswith((" ", "\t"), i):
                        i += 1
                    c = full[i] if i < len(full) else "\n"
                    if c not in "\n#":
                        return "other", names, None
                if c == "#":
                    i = full.find("\n", i)
                    c = "\n"
                if c == "\n":
                    last = bisect.bisect_right(offs, i)  # the line of the newline that ends it
                    break
                if c in "&|<>()":
                    return "other", names, None
            body = full[offs[n - 1]:i]
            if "<<" in body or re.search(r"\bcase\b", body):
                return "unsure", names, "a here-document or a case in it"
            if other or not names:
                return "other", names, None
            if any(k in in_def or k in skip or ctx[k] == ((), False) for k in range(n + 1, last + 1)) or \
                    (last < total and ctx[last + 1] != ((), False)) or n in skip:
                return "unsure", names, "the lines around it read differently to the shell reader"
            return "const", names, last

        n, done = 1, set()
        while n <= total:
            if not clean(n):
                n += 1
                continue
            got = statement(n)
            if got and got[0] == "const":
                _, names, last = got
                start = comments_above(lines, n, indent(lines[n - 1]), ("#",))
                for k in range(n - 1, start - 1, -1):
                    if not clean(k):
                        start = k + 1
                        break
                give(names[0], "const", n, last, start)
                for nm in names[1:]:
                    give(nm, "with", n, last, names[0])
                done.update(range(n, last + 1))
                n = last + 1
                continue
            if got and got[0] == "unsure":
                give(got[1][0], "unsure", n, n, got[2])
                for nm in got[1][1:]:
                    give(nm, "with", n, n, got[1][0])
                done.add(n)
            elif got and got[0] == "command":
                done.add(n)
                rest = lines[n - 1]
                for mm in nested.finditer(rest):
                    if mm.start() > indent(rest):
                        give(mm.group(1), "other", n, n)
            n += 1
        for n in range(1, total + 1):
            if n in done or n in in_def or n in skip:
                continue
            if any(k not in ("if", "elif", "else", "case", "do", "{", "(") for k, _ in ctx[n][0]):
                continue  # inside a string or a $( ): text, or a command's own
            for mm in nested.finditer(lines[n - 1]):
                give(mm.group(1), "other", n, n)

    else:
        ctx = js_context(lines, lambda n: 0)
        cont_end = set("+-*/%&|^!~?:=<>,.")
        cont_words = ("in", "instanceof", "typeof", "void", "delete", "new", "await", "yield", "of", "as", "satisfies",
                      "extends", "keyof")
        cont_start = set(".([`,?:=*%&|^<>+-")
        decl = re.compile(r"(?:export[ \t]+)?(?:const|let|var)[ \t]")
        name_re = re.compile(JS_NAME + r"$")
        assign = re.compile(r"(" + JS_NAME + r")[ \t]*(?:(?:[-+*/%&|^]|\*\*|<<|>>>?|&&|\|\||\?\?)?=(?!=)|\+\+|--)")
        var_re = re.compile(r"(?:^|[^\w$.])var[ \t]+(" + JS_NAME + r")")

        def scan(line, stack):
            """js_context's reader on one line from its start stack: (stack after it, tokens (column, text, depth)).
            A string's opening quote is a token, its end the token `a`, a regular expression `a`; comments none."""
            stack, toks = list(stack), []
            i, size, prev = 0, len(line), ""
            while i < size:
                top, c = (stack[-1] if stack else ""), line[i]
                if top == "/*":
                    j = line.find("*/", i)
                    if j < 0:
                        break
                    stack.pop()
                    i = j + 2
                elif top in ("'", '"', "`"):
                    if c == "\\":
                        i += 2
                        continue
                    if c == top:
                        stack.pop()
                        prev = "a"
                        toks.append((i, "a", len(stack)))
                    elif top == "`" and line.startswith("${", i):
                        stack.append("${")
                        i += 1
                    i += 1
                elif c in " \t":
                    i += 1
                elif line.startswith("//", i):
                    break
                elif line.startswith("/*", i):
                    stack.append("/*")
                    i += 2
                elif c in "'\"`":
                    toks.append((i, c, len(stack)))
                    stack.append(c)
                    i += 1
                elif c == "/" and (prev == "" or prev in JS_REGEX_AFTER or prev in JS_REGEX_WORDS):
                    j, cls = i + 1, False
                    while j < size and (line[j] != "/" or cls):
                        if line[j] == "\\":
                            j += 1
                        elif line[j] in "[]":
                            cls = line[j] == "["
                        j += 1
                    toks.append((i, "a", len(stack)))
                    i, prev = j + 1, "a"
                elif c in "{([":
                    toks.append((i, c, len(stack)))
                    stack.append(c)
                    i, prev = i + 1, c
                elif c in JS_CLOSE:
                    if top in JS_CLOSE[c]:
                        stack.pop()
                    toks.append((i, c, len(stack)))
                    i, prev = i + 1, c
                elif c.isalnum() or c in "_$":
                    j = i
                    while j < size and (line[j].isalnum() or line[j] in "_$"):
                        j += 1
                    toks.append((i, line[i:j], len(stack)))
                    i, prev = j, line[i:j]
                else:
                    toks.append((i, c, len(stack)))
                    i, prev = i + 1, c
            if stack and stack[-1] in ("'", '"') and not line.endswith("\\"):
                stack.pop()
            return stack, toks

        def start_of(k):
            return [c for c, _ in ctx[k]]

        def next_code(k):
            """(line, its tokens) of the first line after k with a token; (None, None) at the end of the file."""
            for j in range(k + 1, total + 1):
                toks = scan(lines[j - 1], start_of(j))[1]
                if toks:
                    return j, toks
            return None, None

        def statement(n):
            """(last line, tokens (line, column, text, depth)) of the declaration at line n, or (None, why)."""
            k, toks_all = n, []
            while k <= total:
                if k != n and k in in_def:
                    return None, "it runs into a function"
                stack, toks = scan(lines[k - 1], start_of(k))
                if k < total and stack != start_of(k + 1):
                    return None, "the reader of brackets and strings disagrees at line %d" % k
                toks_all += [(k,) + t for t in toks]
                semis = [t for t in toks if t[1] == ";" and t[2] == 0]
                if semis:
                    if any(t[0] > semis[0][0] for t in toks):
                        return None, "line %d holds another statement after its `;`" % k
                    return k, toks_all
                if stack:
                    k += 1
                    continue
                if not toks:
                    k += 1
                    continue
                last = toks[-1][1]
                if len(toks) > 1 and last in "+-" and toks[-2][1] == last and toks[-2][0] == toks[-1][0] - 1:
                    return None, "line %d ends with %s" % (k, last * 2)
                if last in cont_end or last in cont_words:
                    k += 1
                    continue
                j, nxt = next_code(k)
                if j is None:
                    return k, toks_all
                first = nxt[0][1]
                if first in "+-" and len(nxt) > 1 and nxt[1][1] == first and nxt[1][0] == nxt[0][0] + 1:
                    return None, "the line after it starts with %s" % (first * 2)
                if first == "a":
                    return None, "the line after it starts with a `/`"
                if first in cont_start or first in ("in", "instanceof", "as", "satisfies"):
                    k = j
                    continue
                if first in ("'", '"', "a", "@") or first[0].isalnum() or first[0] in "_$":
                    return k, toks_all
                return None, "the line after it starts with %s" % first
            return None, "it is never closed"

        def declared(toks):
            """The names a declaration gives, in order; None when they cannot be told for certain."""
            toks = [t for t in toks if not (t[3] == 0 and t[2] == ";")]
            i = 0
            while i < len(toks) and toks[i][2] in ("export", "const", "let", "var"):
                i += 1
            names = []
            while i < len(toks):
                t = toks[i]
                if t[3] != 0:
                    return None
                if t[2] in ("{", "["):
                    close = "}" if t[2] == "{" else "]"
                    j = i + 1
                    while j < len(toks) and not (toks[j][3] == 0 and toks[j][2] == close):
                        j += 1
                    inner = toks[i + 1:j]
                    if j == len(toks) or any(x[3] != 1 or not (name_re.match(x[2]) or x[2] in ",:.") for x in inner):
                        return None
                    items, cur = [], []
                    for x in inner + [(0, 0, ",", 1)]:
                        if x[2] == ",":
                            items.append([y[2] for y in cur])
                            cur = []
                        else:
                            cur.append(x)
                    for it in items:
                        if t[2] == "[" and not it:
                            continue
                        if it[:3] == [".", ".", "."]:
                            it = it[3:]
                        if len(it) == 3 and it[1] == ":" and t[2] == "{":
                            it = it[2:]
                        if len(it) != 1 or not name_re.match(it[0]):
                            return None
                        names.append(it[0])
                    i = j + 1
                elif name_re.match(t[2]) and t[2] not in ("enum", "of", "in", "await", "yield"):
                    names.append(t[2])
                    i += 1
                else:
                    return None
                if i < len(toks) and toks[i][2] == ":" and toks[i][3] == 0:  # a type
                    while i < len(toks) and not (toks[i][3] == 0 and toks[i][2] in ("=", ",")):
                        i += 1
                if i < len(toks) and toks[i][2] == "=" and toks[i][3] == 0:
                    while i < len(toks) and not (toks[i][3] == 0 and toks[i][2] == ","):
                        i += 1
                elif i < len(toks) and toks[i][2] != ",":
                    return None
                if i < len(toks):
                    i += 1  # the comma before the next declarator
            return names or None

        jsx = path.lower().endswith((".jsx", ".tsx"))
        n, done = 1, set()
        while n <= total:
            line = lines[n - 1]
            if n in in_def or ctx[n] or not decl.match(line):
                n += 1
                continue
            first = re.match(r"(?:export[ \t]+)?(?:const|let|var)[ \t]+(" + JS_NAME + r")", line)
            label = first.group(1) if first else "line %d" % n
            if jsx:
                give(label, "unsure", n, n, "JSX, which this reader does not read")
                n += 1
                continue
            last, got = statement(n)
            names = declared(got) if last else None
            if not last or not names:
                why = got if not last else "names it cannot tell (a pattern with defaults or nesting, a type)"
                give(label if first else "line %d" % n, "unsure", n, n, why)
                n += 1
                continue
            start = comments_above(lines, n, 0, ("//", "/*", "*", "@"))
            for k in range(n - 1, start - 1, -1):
                if k in in_def or ctx[k] or k in done:
                    start = k + 1
                    break
            give(names[0], "const", n, last, start)
            for nm in names[1:]:
                give(nm, "with", n, last, names[0])
            done.update(range(n, last + 1))
            n = last + 1
        for n in range(1, total + 1):
            if n in done or n in in_def:
                continue
            line = lines[n - 1]
            if not ctx[n]:
                m = assign.match(line) or re.match(r"(?:\+\+|--)[ \t]*(" + JS_NAME + r")", line)
                if m and not decl.match(line):
                    give(m.group(1), "other", n, n)
            elif all(c in "{([" for c, _ in ctx[n]):
                for m in var_re.finditer(line):
                    give(m.group(1), "other", n, n)

    consts, refused = _Consts(), {}
    consts.firsts = {}  # UAK-223: the first line of each constant's statement (its span starts at the comments above)
    for name, got in gives.items():
        seen = ", ".join(where(a, b) for _, a, b, _ in sorted(got, key=lambda g: (g[1], g[2])))
        if name.startswith("line "):
            continue
        if name in defs:
            refused[name] = ("%s is a function or a class (%s) and is also given a value at the top of the file (%s): it "
                             "is no region; claim the whole file (%s)" % (name, ", ".join(where(s, e) for s, e in defs[name]),
                                                                         seen, path))
        elif len(got) > 1:
            refused[name] = ("%s is given a value more than once at the top of the file (%s): it is no region; claim the "
                             "whole file (%s)" % (name, seen, path))
        else:
            how, a, b, extra = got[0]
            if how == "const":
                consts[name] = [(extra, b)]
                consts.firsts[name] = a
            elif how == "with":
                refused[name] = ("%s is given its value in the statement at %s, whose region is %s: write %s"
                                 % (name, where(a, b), extra, show(path, extra)))
            elif how == "unsure":
                refused[name] = ("%s is given its value at %s, whose statement cannot be told for certain (%s): it is no "
                                 "region; claim the whole file (%s)" % (name, where(a, b), extra, path))
    # Never two regions on one line: a statement that crosses another statement or a definition is no region (a block
    # may hold it whole, or lie inside it: two tasks never hold both, a block overlaps every name by name).
    spans = sorted((sp[0][0], sp[0][1], name) for name, sp in consts.items())
    bad = {}
    for i, (s, e, name) in enumerate(spans):
        for s2, e2, other in spans[i + 1:]:
            if s2 > e:
                break
            bad[name] = bad[other] = "the statement of %s (%s) and that of %s (%s)" % (name, where(s, e), other, where(s2, e2))
        for rname, rsp in regs.items():
            for rs, re_ in rsp:
                if rs <= e and s <= re_ and not (rname.startswith("block:") and (rs <= s and e <= re_ or s <= rs and re_ <= e)):
                    bad[name] = "the statement of %s (%s) and the region %s (%s)" % (name, where(s, e), rname, where(rs, re_))
    for name, why in bad.items():
        del consts[name]
        refused[name] = "%s: %s share lines: it is no region; claim the whole file (%s)" % (name, why, path)
    return consts, refused


def find_regions(path, text, rows=False):
    """{name: [(start, end), ...]} for one version of a file, and its kind (None: marked blocks only). rows: also the
    rows of a Markdown file's tables, one `row:KEY` region of one line per row (UAK-209)."""
    lines = split_lines(text)
    kind = kind_of(path, text)
    found = block_regions(lines)
    if kind == "python":
        found += python_regions(text, lines)
    elif kind == "shell":
        found += shell_regions(lines)
    elif kind == "js":
        found += js_regions(lines)
    if rows and is_markdown(path):
        found += [("row:" + key, n, n) for n, key in md_scan(lines)[1] if key]
    # UAK-222: the table of definitions is as it was (a dict equal to the old one); the constants and the names that
    # cannot be held are kept beside it, as attributes spans_for, plan and check_file read.
    regs = type("Regions", (dict,), {})()
    for name, s, e in found:
        regs.setdefault(name, []).append((s, e))
    regs.consts, regs.refused = top_statements(path, text, (regs, kind, lines))
    return regs, kind, lines


# ---------------------------------------------------------------- specs (what the plan names)

def parse_spec(spec):
    """("fn", "Class.method") | ("block", NAME) | ("row", KEY) | ("new", NAME or row:KEY) | ("item", NAME): UAK-223, an
    entry of the list NAME (NAME:item:KEY, NAME:new:item:KEY; item_spec gives the KEY)."""
    if item_spec(spec):
        return "item", item_spec(spec)[0]
    if spec.startswith("block:"):
        return "block", spec[6:]
    if spec.startswith("row:"):
        return "row", spec[4:]
    if spec.startswith("new:"):
        return "new", spec[4:]
    return "fn", spec


def reg_name(spec):
    """The name of the region a spec names in a find_regions result (a new: one: the name it will have)."""
    kind, name = parse_spec(spec)
    return {"block": "block:", "row": "row:"}.get(kind, "") + name


def is_row_spec(spec):
    kind, name = parse_spec(spec)
    return kind == "row" or (kind == "new" and name.startswith("row:"))


def held_by(others, name):
    """', which A, B hold' for a row someone else claims (row:KEY or new:row:KEY); nothing for other regions (their
    sentences are those of UAK-204)."""
    if not name or not name.startswith("row:"):
        return ""
    who = [label for label, spec in others if reg_name(spec) == name]
    return (", which %s holds" % ", ".join(who)) if who else ""


def spans_for(spec, regs, old_regs=None):
    """The spans a spec holds in one version. UAK-222: a constant (top_statements) is a name like a function; a name
    that cannot be held (given twice, also a function, one of several names of a statement) holds nothing, never the
    first of its lines."""
    kind, name = parse_spec(spec)
    consts, refused = getattr(regs, "consts", {}), getattr(regs, "refused", {})
    if kind == "block":
        return list(regs.get("block:" + name, []))
    if kind == "row":
        return list(regs.get("row:" + name, []))
    if kind == "item":  # UAK-223: an entry holds the lines of its list's statement, not the comments above it
        if name in refused or name not in consts:
            return []
        first = (getattr(consts, "firsts", None) or {}).get(name)
        return [(first or s, e) for s, e in consts[name]]
    if kind == "new":
        if old_regs is not None and (name in old_regs or "block:" + name in old_regs or name in getattr(old_regs, "consts", {})
                                     or name in getattr(old_regs, "refused", {})):
            return []
        if name in refused:
            return list(regs.get("block:" + name, []))
        return list(regs.get(name, [])) + list(regs.get("block:" + name, [])) + list(consts.get(name, []))
    if name in refused:
        return []
    return list(regs.get(name, [])) + list(consts.get(name, []))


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
    cache, texts = {}, {}
    specs = read_tsv(specs_file, 2)
    row_files = {folded for folded, spec in specs if is_row_spec(spec)}
    for folded, spec in specs:
        try:
            if folded not in cache:
                real = resolve(repo, rev, folded)
                if real is None:
                    cache[folded] = Refused("is not a file in the base (%s): a new file is claimed whole (%s)"
                                            % (rev_name or rev, folded))
                else:
                    text = git_blob(repo, rev, real)
                    texts[folded] = text or ""
                    try:
                        cache[folded] = (real,) + find_regions(real, text or "", folded in row_files)
                    except Refused as exc:
                        cache[folded] = exc
            got = cache[folded]
            if isinstance(got, Refused):
                raise got
            real, regs, kind, _ = got
            k, name = parse_spec(spec)
            if k == "item":  # UAK-223: an entry of a list the base holds and can hold by entry
                _, key, new = item_spec(spec)
                if kind not in ("python", "shell", "js"):
                    raise Refused("has no reader of lists (Python, shell and JavaScript have one): claim a marked block "
                                  "(%s#block:NAME) or the whole file" % real)
                if not ROW_KEY.match(key):
                    raise Refused(ITEM_RULE)
                consts, refused = getattr(regs, "consts", {}), getattr(regs, "refused", {})
                if name in refused:  # no region at all (UAK-222): the sentence says what to claim instead
                    raise Refused("cannot hold %s by entry: %s" % (name, refused[name]))
                if name not in consts:
                    names = sorted(consts)
                    listed = ", ".join(names[:25]) + (" and %d more" % (len(names) - 25) if len(names) > 25 else "")
                    raise Refused("has no constant %s in the base (a statement at the top of the file that gives a name its "
                                  "value), so no list to hold an entry of; its constants are: %s" % (name, listed or "none"))
                it, why = items_of(real, texts[folded], name, regs, kind)
                if why:
                    raise Refused("cannot hold %s by entry: %s; hold the whole list (%s)" % (name, why, show(real, name)))
                keys = it.keys()
                if new and key in keys:
                    raise Refused("already has the entry %s in %s: it is not new; claim it as %s"
                                  % (key, name, show(real, name + ":item:" + key)))
                if not new and key not in keys:
                    listed = ", ".join(keys[:40]) + (" and %d more" % (len(keys) - 40) if len(keys) > 40 else "")
                    raise Refused("has no entry %s in %s in the base; its entries are: %s (a new one is %s)"
                                  % (key, name, listed or "none", show(real, name + ":new:item:" + key)))
                continue
            if k == "fn" and kind is None:
                raise Refused("has no parser for functions (Python, shell and JavaScript have one): claim a marked block "
                              "(%s#block:NAME) or the whole file" % real)
            if is_row_spec(spec):
                key = name if k == "row" else name[4:]
                if not is_markdown(real):
                    raise Refused("is not Markdown (.md, .markdown): row:KEY names rows of a Markdown table; claim a marked "
                                  "block (%s#block:NAME) or the whole file" % real)
                if not ROW_KEY.match(key):
                    raise Refused(ROW_RULE)
                if k == "row" and not spans_for(spec, regs):
                    keys = sorted(r[4:] for r in regs if r.startswith("row:"))
                    listed = ", ".join(keys[:40]) + (" and %d more" % (len(keys) - 40) if len(keys) > 40 else "")
                    raise Refused("has no row %s in the base; its rows are: %s" % (key, listed or "none (a table starts "
                                  "with a line `| ... |` and a delimiter line under it)"))
            consts, refused = getattr(regs, "consts", {}), getattr(regs, "refused", {})
            if k == "new":
                if name in regs or "block:" + name in regs or name in consts:
                    raise Refused("already has %s in the base: it is not new; claim it as %s" % (
                        name, show(real, "block:" + name if "block:" + name in regs and name not in regs else name)))
                if name in refused:  # UAK-222: given a value in the base already, so not new either
                    raise Refused("already has %s in the base, so it is not new: %s" % (name, refused[name]))
                continue
            if k == "fn" and name in refused:
                raise Refused(refused[name])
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


def allowed_line(n, lines, regs, owned, loose=None):
    """owned: the spans of the task's regions in this version. A blank line next to one (through blank lines) is
    allowed; any other line must lie in an owned span, and no region holding it may cross that span. loose: the spans a
    blank line may stand next to (default all); never a row's (UAK-209): a blank line between two rows ends the table."""
    text = lines[n - 1] if 0 < n <= len(lines) else ""
    if not text.strip():
        for s, e in (owned if loose is None else loose):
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
            for spans in list(regs.values()) + list(getattr(regs, "consts", {}).values()):  # UAK-222: constants too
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


# ---------------------------------------------------------------- what the task does not hold stays as it was

OWN, NEW = "\0own", "\0new"
JS_CLOSE = {"}": ("{", "${"), ")": ("(",), "]": ("[",)}
JS_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
JS_REGEX_WORDS = ("return", "typeof", "case", "do", "else", "in", "of", "void", "yield", "await", "delete", "new")


def union(spans):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [tuple(x) for x in out]


def inside(s, e, ivs):
    return any(a <= s and e <= b for a, b in ivs)


def skeleton(lines, owned, new=()):
    """The file as the task may not change it, as (key, first, last) entries in order: each stretch of the task's
    regions is one entry (OWN; NEW when it holds only regions the task declares new), every other non-blank line is
    itself. Blank lines are left out (the line check rules them)."""
    ivs = [(s, e, OWN if any(a <= e and s <= b for a, b in owned) else NEW) for s, e in union(list(owned) + list(new))]
    out, k, n = [], 0, 1
    while n <= len(lines):
        while k < len(ivs) and ivs[k][1] < n:
            k += 1
        if k < len(ivs) and ivs[k][0] <= n:
            out.append((ivs[k][2], n, ivs[k][1]))
            n = ivs[k][1] + 1
            continue
        if lines[n - 1].strip():
            out.append((lines[n - 1], n, n))
        n += 1
    return out


def aligned(a, b):
    """The pairs (i, j) of entries a[i] == b[j] that line up, and the opcodes that do not."""
    ops = opcodes(a, b)
    pairs, i, j = [], 0, 0
    for _, i1, i2, j1, j2 in ops:
        pairs += [(i + d, j + d) for d in range(i1 - i)]
        i, j = i2, j2
    pairs += [(i + d, j + d) for d in range(len(a) - i)]
    return pairs, ops


def anchors(skel, mapping=None):
    """line -> the base skeleton entry that holds it (a branch entry is mapped to the base entry it lines up with)."""
    at = {}
    for idx, (_, s, e) in enumerate(skel):
        key = idx if mapping is None else mapping.get(idx, ("branch", idx))
        for n in range(s, e + 1):
            at[n] = key
    return at.get


def python_context(text, anchor):
    """line -> the statements that hold it (kind, field, name, where each starts) and whether it starts its own: a line
    the branch puts in another statement, an `else:`, a call's brackets or a string, reads differently."""
    ctx = {}

    def visit(body, field, path):
        for node in body:
            if not isinstance(node, ast.stmt):
                continue
            me = path + ((type(node).__name__, field, getattr(node, "name", ""), anchor(node.lineno)),)
            start = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
            for n in range(start, node.end_lineno + 1):
                ctx[n] = (me, n == node.lineno)
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(node, attr, None)
                if isinstance(sub, list):
                    visit(sub, attr, me)
            for h in getattr(node, "handlers", None) or []:
                visit(h.body, "handler", me + (("except", anchor(h.lineno)),))
            for c in getattr(node, "cases", None) or []:
                visit(c.body, "case", me + (("case", anchor(c.pattern.lineno)),))

    visit(ast.parse(text.replace("\r\n", "\n")).body, "body", ())
    return ctx


def shell_context(lines, anchor):
    """line -> what is open where it starts (quotes, $( ), { }, if/case/do and the branch of each, a continuation): a
    small reader, wrong in the same way on both versions; a here-document body is text."""
    skip = heredoc_lines(lines)
    stack, out, cont = [], {}, False
    for n, line in enumerate(lines, 1):
        if n in skip:
            out[n] = (tuple(stack), "heredoc")
            continue
        out[n] = (tuple(stack), cont)
        a, i, size, cmd, cont = anchor(n), 0, len(line), True, False
        while i < size:
            top, c = (stack[-1][0] if stack else ""), line[i]
            if top == "'":
                j = line.find("'", i)
                if j < 0:
                    break
                stack.pop()
                i = j + 1
                continue
            if top in ('"', "$'", "`"):
                if c == "\\":
                    i += 2
                elif (top, c) in (('"', '"'), ("$'", "'"), ("`", "`")):
                    stack.pop()
                    i += 1
                elif top != "$'" and line.startswith(("$(", "${"), i):
                    stack.append((line[i:i + 2], a))
                    i += 2
                elif top == '"' and c == "`":
                    stack.append(("`", a))
                    i += 1
                else:
                    i += 1
                continue
            if c == "\\":
                cont = i == size - 1
                i += 2
            elif c in " \t<>":
                i += 1
            elif c == "#" and (i == 0 or line[i - 1] in " \t;&|("):
                break
            elif line.startswith(("$'", "$(", "${"), i):
                stack.append((line[i:i + 2], a))
                i, cmd = i + 2, line[i + 1] == "("
            elif c in "'\"`":
                stack.append((c, a))
                i, cmd = i + 1, c == "`"
            elif c == "(":
                stack.append(("(", a))
                i, cmd = i + 1, True
            elif c == ")":
                if top in ("(", "$("):
                    stack.pop()
                i, cmd = i + 1, True
            elif c == "}" and top == "${":
                stack.pop()
                i += 1
            elif c in ";&|":
                if line.startswith((";;", ";&"), i) and top == "case":
                    stack[-1] = ("case", a)
                    i += 1
                i, cmd = i + 1, True
            else:
                j = i
                while j < size and line[j] not in " \t;&|()<>'\"`\\$#" and (line[j] != "}" or top != "${"):
                    j += 1
                if j == i:
                    i += 1
                    continue
                w = line[i:j]
                if cmd:
                    if w in ("if", "case", "do", "{"):
                        stack.append((w, a))
                    elif w in ("elif", "else") and top in ("if", "elif", "else"):
                        stack[-1] = (w, a)
                    elif (w, top) in (("fi", "if"), ("fi", "elif"), ("fi", "else"), ("esac", "case"), ("done", "do"), ("}", "{")):
                        stack.pop()
                cmd = cmd and w in ("then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "time")
                i = j
    return out


def js_context(lines, anchor):
    """line -> what is open where it starts (brackets, template literals, block comments): a small reader, wrong in the
    same way on both versions. A quote left open at the end of a line is closed there (JS strings do not span lines)."""
    stack, out = [], {}
    for n, line in enumerate(lines, 1):
        out[n] = tuple(stack)
        a, i, size, prev = anchor(n), 0, len(line), ""
        while i < size:
            top, c = (stack[-1][0] if stack else ""), line[i]
            if top == "/*":
                j = line.find("*/", i)
                if j < 0:
                    break
                stack.pop()
                i = j + 2
            elif top in ("'", '"', "`"):
                if c == "\\":
                    i += 2
                    continue
                if c == top:
                    stack.pop()
                    prev = "a"
                elif top == "`" and line.startswith("${", i):
                    stack.append(("${", a))
                    i += 1
                i += 1
            elif c in " \t":
                i += 1
            elif line.startswith("//", i):
                break
            elif line.startswith("/*", i):
                stack.append(("/*", a))
                i += 2
            elif c in "'\"`":
                stack.append((c, a))
                i += 1
            elif c == "/" and (prev == "" or prev in JS_REGEX_AFTER or prev in JS_REGEX_WORDS):
                j, cls = i + 1, False
                while j < size and (line[j] != "/" or cls):
                    if line[j] == "\\":
                        j += 1
                    elif line[j] in "[]":
                        cls = line[j] == "["
                    j += 1
                i, prev = j + 1, "a"
            elif c in "{([":
                stack.append((c, a))
                i, prev = i + 1, c
            elif c in JS_CLOSE:
                if top in JS_CLOSE[c]:
                    stack.pop()
                i, prev = i + 1, c
            elif c.isalnum() or c in "_$":
                j = i
                while j < size and (line[j].isalnum() or line[j] in "_$"):
                    j += 1
                i, prev = j, line[i:j]
            else:
                i, prev = i + 1, c
        if stack and stack[-1][0] in ("'", '"') and not line.endswith("\\"):
            stack.pop()
    return out


def md_context(lines, anchor):
    """line -> its role in a Markdown file (fence, html, header, delimiter, row, text) and the line that opened it."""
    return {n: (role, anchor(at) if at else None) for n, (role, at) in md_scan(lines)[0].items()}


def context(kind, text, lines, anchor):
    if kind == "python":
        return python_context(text, anchor)
    if kind == "shell":
        return shell_context(lines, anchor)
    return js_context(lines, anchor)


def say(nums):
    return ", ".join(("line %d" % a) if a == b else ("lines %d-%d" % (a, b)) for a, b in ranges(sorted(nums)))


def by_region(regs, nums):
    """Consecutive line numbers grouped by the innermost region that holds them: [(region or None, [n, ...])]."""
    out = []
    for n in sorted(nums):
        inner = innermost(regs, n)
        name = inner[0] if inner else None
        if out and out[-1][0] == name and n == out[-1][1][-1] + 1:
            out[-1][1].append(n)
        else:
            out.append((name, [n]))
    return out


def unowned_unchanged(path, old, new, own, others, task, covered, md=False):
    """Every region the task does not hold is byte-identical in the branch (one that holds a region of the task: its
    other lines), every region of the base still exists unless the task holds it, the code outside every region stays
    as it was except a region the task declares new, no marker line of a block changes, and every line the task does
    not hold is read in the same context (a string, a bracket, an `else:` opened by the task's lines does not reach
    it). Where each region of the task is comes from the branch, and the rest of the file must line up with the base
    around it, so a region that grows over code it does not hold is refused. Sentences; covered: lines said already."""
    old_text, old_regs, _ = old
    new_text, new_regs, _ = new
    old_lines, new_lines = raw_lines(old_text), raw_lines(new_text)  # compared byte for byte, line endings included
    errs = []
    if old_text.startswith("\ufeff") != new_text.startswith("\ufeff"):
        errs.append("%s: the branch adds or removes a byte order mark: it changes how the whole file is read, so only "
                    "with the whole file claimed (%s)" % (path, path))

    def region(name):
        return ("in region %s, not a region of %s%s" % (name, task, held_by(others, name))) if name else "outside every region"

    fixed = [spec for spec in own if parse_spec(spec)[0] != "new"]
    fresh = [spec for spec in own if parse_spec(spec)[0] == "new"]
    own_old = union([sp for spec in fixed for sp in spans_for(spec, old_regs)])
    own_new = union([sp for spec in fixed for sp in spans_for(spec, new_regs)])
    new_new = union([sp for spec in fresh for sp in spans_for(spec, new_regs, old_regs)])
    named = [(spec, s, e) for spec in own for s, e in spans_for(spec, new_regs, old_regs)]
    fresh_names = set()
    for spec in fresh:
        fresh_names.update((parse_spec(spec)[1], "block:" + parse_spec(spec)[1]))
    kind_old, kind_new = kind_of(path, old_text), kind_of(path, new_text)
    if kind_old != kind_new:
        errs.append("%s: the branch changes how the file is read (%s, the base %s): its first line changes only with the "
                    "whole file claimed (%s)" % (path, kind_new or "no parser", kind_old or "no parser", path))
    # Markers: the same lines in the same order (a block declared new adds its own); moving one is caught below.
    def markers(lines, skip):
        return [(n, line.strip()) for n, line in enumerate(lines, 1)
                if BLOCK_RE.search(line) and not all(m.group(2) in skip for m in BLOCK_RE.finditer(line))]
    mo = markers(old_lines, ())
    mn = markers(new_lines, {name[6:] for name in fresh_names if name.startswith("block:")})
    if [t for _, t in mo] != [t for _, t in mn]:
        _, ops = aligned([t for _, t in mo], [t for _, t in mn])
        what = []
        for _, i1, i2, j1, j2 in ops[:3]:
            what += ["line %d of the base `%s`" % mo[k] for k in range(i1, i2)]
            what += ["line %d of the branch `%s`" % mn[k] for k in range(j1, j2)]
        errs.append("%s: the branch adds, removes or changes the marker lines of a block (%s): a marker changes only "
                    "with the whole file claimed (%s)" % (path, "; ".join(what[:4]), path))
    # The code the task does not hold, in order, around the stretches it holds.
    so = skeleton(old_lines, own_old)
    sn = skeleton(new_lines, own_new, new_new)
    pairs, ops = aligned([k for k, _, _ in so], [k for k, _, _ in sn])
    said = []
    for _, i1, i2, j1, j2 in ops:
        left, right = so[i1:i2], sn[j1:j2]
        mine = [k for k, _, _ in left + right if k in (OWN, NEW)]
        if len(mine) == len(left) + len(right) and sum(k == OWN for k, _, _ in right) <= sum(k == OWN for k, _, _ in left):
            continue  # the task deletes a region of its own, or adds one it declares new
        gone = [s for k, s, _ in left if k not in (OWN, NEW) and s not in covered["base"]]
        for name, nums in by_region(old_regs, gone):
            into = [spec for spec, s, e in named if any(s <= n2 <= e and new_lines[n2 - 1] == old_lines[nums[0] - 1]
                                                         for n2 in range(s, e + 1))]
            how = ("%s of %s now spans them: its extent grew over code it does not hold" % (show(path, into[0]), task)
                   if into else "they were deleted, moved or changed")
            said.append("%s: %s of the base, %s, left its place outside the regions of %s: %s"
                        % (path, say(nums), region(name), task, how))
        added = [s for k, s, _ in right if k not in (OWN, NEW) and s not in covered["branch"]]
        for name, nums in by_region(new_regs, added):
            said.append("%s: the branch adds or moves %s, %s" % (path, say(nums), region(name)))
        if sum(k == OWN for k, _, _ in right) > sum(k == OWN for k, _, _ in left):
            s = [s for k, s, _ in right if k == OWN][0]
            held = [spec for spec, a, b in named if a <= s <= b]
            said.append("%s: %s of %s stands at line %d of the branch, where it was not in the base: a region of a task "
                        "moves only with the whole file claimed" % (path, show(path, held[0] if held else "?"), task, s))
    # A region the task declares new lies outside every region it does not hold.
    for s, e in new_new:
        if inside(s, e, own_new):
            continue
        for name, spans in sorted(new_regs.items()):
            if name in fresh_names:
                continue
            for rs, re_ in spans:
                if rs <= s and e <= re_ and not inside(rs, re_, own_new):
                    said.append("%s: the new region at %s of the branch lies %s" % (path, say(range(s, e + 1)), region(name)))
    # Every region of the base the task does not hold: still there, and the same.
    for name in sorted(old_regs):
        spans = old_regs[name]
        if all(inside(s, e, own_old) for s, e in spans):
            continue
        holders = [label for label, spec in others if parse_spec(spec)[0] != "new" and reg_name(spec) == name]
        mine = {n for s, e in spans for n in range(s, e + 1)}
        quiet = bool(mine & covered["base"]) and not holders
        got = new_regs.get(name, [])
        if not got:
            if not holders and not quiet:
                said.append("%s: the branch deletes or renames %s, which is not a region of %s" % (path, show(path, name), task))
            continue
        if len(got) != len(spans):
            said.append("%s: the branch has %d definition(s) of %s where the base has %d%s" % (path, len(got), show(path, name), len(spans),
                                                                                            held_by(others, name)))
            continue
        for (s, e), (s2, e2) in zip(spans, got):
            if inside(s, e, own_old) or any(s <= a and b <= e for a, b in own_old):
                continue  # held by the task, or it holds a region of the task: its other lines are checked above
            if old_lines[s - 1:e] != new_lines[s2 - 1:e2] and not (quiet or covered["branch"] & set(range(s2, e2 + 1))):
                whose = ("which %s holds" % ", ".join(holders)) if holders else "not a region of %s%s" % (task, held_by(others, name))
                said.append("%s: the branch changes %s (%s of the base, %s of the branch), %s"
                            % (path, show(path, name), say(range(s, e + 1)), say(range(s2, e2 + 1)), whose))
    # The lines the task does not hold are read as they were (strings, brackets, blocks, statements; in Markdown with
    # rows, UAK-209: the fence, comment or table each line is in, and its role there).
    ctx_old = ctx_new = None
    what = "a string, comment, bracket or block"
    if kind_old and kind_old == kind_new:
        ctx_old = context(kind_old, old_text, old[2], anchors(so))  # the scanners read lines without their CR
        ctx_new = context(kind_new, new_text, new[2], anchors(sn, {j: i for i, j in pairs}))
    elif md:
        ctx_old = md_context(old[2], anchors(so))
        ctx_new = md_context(new[2], anchors(sn, {j: i for i, j in pairs}))
        what = "a fence, an HTML comment or a table"
    if ctx_old is not None:
        moved = [(so[i][1], sn[j][1]) for i, j in pairs if so[i][0] not in (OWN, NEW)
                 and ctx_old.get(so[i][1]) != ctx_new.get(sn[j][1])
                 and so[i][1] not in covered["base"] and sn[j][1] not in covered["branch"]]
        where = dict((b, a) for a, b in moved)
        for name, nums in by_region(new_regs, [b for _, b in moved]):
            inner = innermost(old_regs, where[nums[0]])
            said.append("%s: the branch reads %s (%s of the base), %s, in another context than the base: %s that a "
                        "change of %s opens or closes reaches it"
                        % (path, say(nums), say([where[n] for n in nums]), region(inner[0] if inner else None), what, task))
    errs += said[:8]
    if len(said) > 8:
        errs.append("%s: and %d more way(s) the branch changes what %s does not hold" % (path, len(said) - 8, task))
    return errs


def check_file(path, old_text, new_text, own, others, task):
    """Sentences for every way the change from old_text to new_text leaves the task's regions (empty: allowed)."""
    errs = []
    if old_text is None:
        return ["%s is not in the base: a region claim cannot add a file; claim it whole (%s)" % (path, path)]
    if new_text is None:
        return ["%s is deleted: a region claim cannot delete a file; claim it whole (%s)" % (path, path)]
    # Rows (UAK-209) are regions only when someone names a row of this file: a plan with no row: reads what it read.
    md = is_markdown(path) and any(is_row_spec(s) for s in list(own) + [s for _, s in others])
    try:
        old_regs, _, old_lines = find_regions(path, old_text, md)
    except Refused as exc:
        return ["%s in the base %s" % (path, exc)]
    try:
        new_regs, _, new_lines = find_regions(path, new_text, md)
    except Refused as exc:
        return ["%s in the branch %s" % (path, exc)]
    old_c, new_c = getattr(old_regs, "consts", {}), getattr(new_regs, "consts", {})
    for spec in own:
        k, name = parse_spec(spec)
        if k == "new" and (name in old_regs or "block:" + name in old_regs or name in old_c or name in old_regs.refused):
            errs.append("%s: %s already exists in the base, so it is no longer new; a human amends the Paths to %s"
                        % (show(path, spec), name, show(path, name)))
        elif k in ("fn", "new", "item"):  # UAK-222: a name that cannot be held holds nothing; say why, once a version
            said = None
            for side, regs_ in (("base", old_regs), ("branch", new_regs)):
                why = regs_.refused.get(name)
                if why and why != said and not (k == "new" and side == "base"):
                    errs.append("%s: in the %s, %s" % (show(path, spec), side, why))
                said = why
    owned_old = [s for spec in own for s in spans_for(spec, old_regs, old_regs) if parse_spec(spec)[0] != "new"]
    owned_new = [s for spec in own for s in spans_for(spec, new_regs, old_regs)]
    loose_old = [s for spec in own for s in spans_for(spec, old_regs, old_regs) if parse_spec(spec)[0] != "new" and not is_row_spec(spec)]
    loose_new = [s for spec in own if not is_row_spec(spec) for s in spans_for(spec, new_regs, old_regs)]
    bad = []  # (side, first, last, hunk, region or None)
    covered = {"base": set(), "branch": set()}  # the lines of every hunk refused here: said once, not again below
    # Hunks of the bytes, line endings included: a line that only gains or loses a CR or the file's final newline is
    # a change (UAK-204, review round 2); split_lines only numbers the lines and finds the regions.
    raw_old, raw_new = raw_lines(old_text), raw_lines(new_text)
    for _, i1, i2, j1, j2 in opcodes(raw_old, raw_new):
        before = len(bad)
        hunk = "@@ -%d,%d +%d,%d @@" % (i1 + (1 if i2 > i1 else 0), i2 - i1, j1 + (1 if j2 > j1 else 0), j2 - j1)
        # One sentence per stretch of refused lines, said on the branch side when both sides of the hunk are refused.
        for side, lines, regs, owned, loose, lo, hi in (("branch", raw_new, new_regs, owned_new, loose_new, j1, j2),
                                                        ("base", raw_old, old_regs, owned_old, loose_old, i1, i2)):
            out = [n for n in range(lo + 1, hi + 1) if not allowed_line(n, lines, regs, owned, loose)]
            for a, b in ranges(out):
                inner = innermost(regs, a)
                bad.append((side, a, b, hunk, inner[0] if inner else None))
            if out:
                break
        if len(bad) > before:
            covered["base"].update(range(i1 + 1, i2 + 1))
            covered["branch"].update(range(j1 + 1, j2 + 1))
    for side, a, b, hunk, region in bad[:6]:
        where = ("in region %s, not a region of %s%s" % (region, task, held_by(others, region))) if region else "outside every region"
        if not region:  # UAK-222: a constant is a region by name; any other line at the top is nobody's
            consts = new_c if side == "branch" else old_c
            const = next((nm for nm, sp in sorted(consts.items()) for s, e in sp if s <= a <= e), None)
            if const and const in old_c:
                where = "in region %s, not a region of %s%s" % (const, task, held_by(others, const))
            elif const:
                where += (": line %d gives %s a value, a constant the base does not have: it is held as %s"
                          % (a, const, show(path, "new:" + const)))
            else:
                where += (": %s nobody's; it changes only with the whole file claimed (%s), or after a human amends the Paths"
                          % ("line %d is" % a if a == b else "lines %d-%d are" % (a, b), path))
        lines = "line %d" % a if a == b else "lines %d-%d" % (a, b)
        errs.append("%s: the change at %s of the %s (hunk %s) falls %s" % (path, lines, side, hunk, where))
    if len(bad) > 6:
        errs.append("%s: and %d more change(s) outside the regions of %s" % (path, len(bad) - 6, task))
    for label, spec in others:
        k, name = parse_spec(spec)
        if k == "new":
            continue
        key = reg_name(spec)
        if (key in old_regs or key in old_c) and key not in new_regs and key not in new_c:
            errs.append("%s: the branch deletes or renames %s, which %s holds" % (path, show(path, spec), label))
    # The line check above takes each region where the branch says it is, so a region of the task that grows over
    # code it does not hold passes it; the invariant below is computed from both versions (UAK-204, review round 1).
    errs += unowned_unchanged(path, (old_text, old_regs, old_lines), (new_text, new_regs, new_lines), own, others, task, covered, md)
    # UAK-223: an entry holds the lines of its list's statement; what it may change there is told by meaning.
    errs += item_check(path, old_text, new_text, own)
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


# ---------------------------------------------------------------- reads (UAK-207)
#
# A region a task reads "changed" when its text in the base the task was claimed on and its text in the base now differ
# byte for byte: the lines of every span of the name, with their own line endings, decorators and the comments above.
# So a region moved but identical is unchanged; a line-ending change is a change; a region renamed or deleted, a file
# deleted or renamed, a region that appears are changes (said as such); a name in neither base, a version that does not
# parse, a missing or non-ancestor base are READ-UNKNOWN, never silence. A whole path (file or directory) changed when
# any file under it was added, removed or got another blob. Who changed it: the first-parent commits between the bases
# whose own change alters that text, named by the task record whose Merge-Commit each one is; a commit no record names is
# said as a commit, never guessed.

def clean(s):
    """Names come from plans and trees: no control character reaches a line, a record or a message."""
    return "".join("?" if ord(c) < 32 or ord(c) == 127 else c for c in s)


def quote(s):
    return "'" + clean(s).replace("'", "'\\''") + "'"


class Objects:
    """One `git cat-file --batch` for every object a check reads."""

    def __init__(self, repo):
        self.p = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def get(self, name):
        """(oid, type, bytes), or None when the name is missing, ambiguous or cannot be asked (a line break)."""
        if "\n" in name or "\r" in name:
            return None
        self.p.stdin.write(name.encode("utf-8", "surrogateescape") + b"\n")
        self.p.stdin.flush()
        head = self.p.stdout.readline()
        parts = head.split()
        if len(parts) != 3 or not re.match(rb"^[0-9a-f]{40,64}$", parts[0]) or not parts[2].isdigit():
            return None
        data = self.p.stdout.read(int(parts[2]))
        self.p.stdout.read(1)
        return parts[0].decode(), parts[1].decode(), data

    def text(self, name):
        got = self.get(name)
        if got is None or got[1] != "blob":
            return None
        return got[2].decode("utf-8", "surrogateescape")

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=30)
        except Exception:  # noqa: BLE001 - closing never decides anything
            pass


def tree_index(repo, rev):
    """{folded path: [(real path, object id), ...]} of REV, from one ls-tree."""
    p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", "ls-tree", "-r", "-z", rev], capture_output=True)
    if p.returncode != 0:
        raise Refused("cannot list the files of %s" % rev)
    idx = {}
    for ent in p.stdout.decode("utf-8", "surrogateescape").split("\0"):
        meta, tab, path = ent.partition("\t")
        if tab and len(meta.split()) == 3:
            idx.setdefault(fold(path), []).append((path, meta.split()[2]))
    return idx


def under(idx, prefix):
    """{real path: object id} of the files at or under a folded prefix."""
    return {real: oid for f, hits in idx.items() if prefix == "." or f == prefix or f.startswith(prefix + "/")
            for real, oid in hits}


def region_text(text, path, spec):
    """The bytes of a region in one version: None when the name is not there; a Refused when it cannot be told."""
    regs, kind, _ = find_regions(path, text, is_row_spec(spec))
    k, name = parse_spec(spec)
    if k == "new":
        raise Refused("is a new: region; a read names what exists")
    if k == "fn" and kind is None:
        raise Refused("has no parser for functions (Python, shell and JavaScript have one)")
    spans = spans_for(spec, regs)
    if not spans:
        return None
    raw = raw_lines(text)
    return "\0".join("".join(raw[s - 1:e]) for s, e in sorted(spans))


def first_parent_files(repo, old, new, paths):
    """[(commit, [paths])] oldest first: the first-parent commits between the bases that touch any of the paths."""
    if not paths:
        return []
    p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", "log", "-m", "--first-parent", "--no-renames",
                        "--name-only", "-z", "--format=%x01%H", "%s..%s" % (old, new), "--"] +
                       [":(literal)" + x for x in sorted(paths)], capture_output=True)
    if p.returncode != 0:
        raise Refused("cannot read the history between the bases")
    out = []
    for chunk in p.stdout.decode("utf-8", "surrogateescape").split("\x01"):
        sha, nul, rest = chunk.partition("\0")
        if not nul or not re.match(r"^[0-9a-f]{40,64}$", sha):
            continue
        rest = rest[1:] if rest.startswith("\n") else rest
        out.append((sha, [n for n in rest.split("\0") if n]))
    out.reverse()
    return out


def reads(repo, old, new, specs_file, merges_file):
    specs = []
    with open(specs_file, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if line:
                path, _, spec = line.partition("\t")
                specs.append((path, spec))
    if not specs:
        return 0
    label = {}
    try:
        with open(merges_file, encoding="utf-8", errors="surrogateescape") as fh:
            for line in fh:
                parts = line.rstrip("\n").rstrip("\r").split("\t")
                if len(parts) == 3 and re.match(r"^[0-9a-f]{40,64}$", parts[0]) and re.match(r"^[A-Z][A-Z0-9]*-[0-9]+$", parts[1]):
                    label[parts[0]] = "%s (%s)" % (parts[1], clean(parts[2]) or "?")
    except OSError:
        pass

    def name(path, spec):
        return clean(show(path, spec) if spec else path)

    def unknown_all(why):
        for path, spec in specs:
            print("READ-UNKNOWN %s: %s" % (name(path, spec), why))
        return 0

    for rev, what in ((old, "the base the task was claimed on"), (new, "the base now")):
        if not re.match(r"^[0-9A-Za-z][0-9A-Za-z_./-]*$", rev or ""):
            return unknown_all("%s is not known (%s), so what changed cannot be told" % (what, clean(rev or "empty")))
    obj = Objects(repo)
    try:
        ends = []
        for rev, what in ((old, "the base the task was claimed on"), (new, "the base now")):
            got = obj.get(rev + "^{commit}")
            if got is None:
                return unknown_all("%s (%s) is not in this repository (a shallow clone, or not fetched): git fetch origin, "
                                   "then ask again" % (what, clean(rev)))
            ends.append(got[0])
        o, n = ends
        if o == n:
            return 0
        anc = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", o, n], capture_output=True).returncode
        if anc != 0:
            return unknown_all("the base the task was claimed on (%s) is %s the base now (%s): the history was rewritten "
                               "or is incomplete, so what changed cannot be told" % (o[:12], "not an ancestor of" if anc == 1
                                                                                   else "not comparable with", n[:12]))
        old_idx, new_idx = tree_index(repo, o), tree_index(repo, n)
        changed = []  # (line name, note, old real, new real, spec or None for a whole path, files under it)
        for path, spec in specs:
            shown = name(path, spec)
            try:
                if not spec:
                    a, b = under(old_idx, path), under(new_idx, path)
                    if not a and not b:
                        raise Refused("is not in either base")
                    if a != b:
                        files = {f for f in set(a) | set(b) if a.get(f) != b.get(f)}
                        changed.append((shown, "", None, None, None, files))
                    continue
                ro, rn = old_idx.get(path, []), new_idx.get(path, [])
                if len(ro) > 1 or len(rn) > 1:
                    raise Refused("names files that differ only in case")
                ro = ro[0] if ro else None
                rn = rn[0] if rn else None
                if ro is None and rn is None:
                    raise Refused("is not a file in either base")
                if rn is None:
                    changed.append((shown, " (the file is no longer in the base)", ro[0], None, spec, {ro[0]}))
                    continue
                if ro is not None and ro[1] == rn[1]:
                    continue
                tn = obj.text("%s:%s" % (n, rn[0]))
                if tn is None:
                    raise Refused("cannot be read in the base now")
                text_n = region_text(tn, rn[0], spec)
                if ro is None:
                    if text_n is None:
                        raise Refused("is in neither base")
                    changed.append((shown, " (the file was not in the base the task was claimed on)", None, rn[0], spec, {rn[0]}))
                    continue
                to = obj.text("%s:%s" % (o, ro[0]))
                if to is None:
                    raise Refused("cannot be read in the base the task was claimed on")
                text_o = region_text(to, ro[0], spec)
                if text_o is None and text_n is None:
                    raise Refused("has no region %s in either base" % spec)
                if text_o == text_n:
                    continue
                note = (" (no longer in the base: deleted or renamed)" if text_n is None else
                        " (not in the base the task was claimed on)" if text_o is None else "")
                changed.append((shown, note, ro[0], rn[0], spec, {ro[0], rn[0]}))
            except Refused as exc:
                print("READ-UNKNOWN %s: %s." % (shown, clean(str(exc))))
        if not changed:
            return 0
        touched = set()
        for c in changed:
            touched |= c[5]
        try:
            history = first_parent_files(repo, o, n, touched)
        except Refused:
            history = None
        for shown, note, real_o, real_n, spec, files in changed:
            who = []
            if history is None:
                by = "someone who cannot be named (the history between the bases cannot be read)"
            else:
                for sha, names in history:
                    hit = [x for x in names if x in files]
                    if not hit:
                        continue
                    if spec is not None:
                        def at(rev):
                            for x in (real_n, real_o):
                                t = obj.text("%s:%s" % (rev, x)) if x else None
                                if t is not None:
                                    return region_text(t, x, spec)
                            return None
                        try:
                            if at(sha + "^1") == at(sha):
                                continue
                        except Refused:
                            pass  # it touched the file and its region cannot be told there: named, not skipped
                    who.append(label.get(sha, "commit %s (no task merged it: a direct push?)" % sha[:12]))
                uniq = []
                for w in who:
                    if w not in uniq:
                        uniq.append(w)
                by = ", ".join(uniq) if uniq else "a change no first-parent commit between the bases shows (cannot be attributed)"
            target = real_n or real_o
            cmd = "git diff %s %s -- %s" % (o[:12], n[:12], quote(target) if target else quote(shown))
            print("READ-CHANGED %s%s by %s · %s" % (shown, note, by, cmd))
        return 0
    finally:
        obj.close()


# ---------------------------------------------------------------- undeclared reads (UAK-207): a suggestion, never a rule

CALL_RE = re.compile(r"([A-Za-z_$][\w$]*)[ \t]*\(")
WORD_RE = re.compile(r"[A-Za-z_][\w]*")
GREP_EXT = ["*" + e for e in PY_EXT + SH_EXT + JS_EXT]


def suggest(repo, old, new, files_file, specs_file, most=5):
    """READS? PATH#NAME for the functions and classes of the repository that the lines a task changed inside its own
    regions name, when neither its Paths nor its Reads hold them: by name, top-level definitions only."""
    specs = read_tsv(specs_file, 3)
    obj = Objects(repo)
    try:
        order = []
        for real, folded in read_tsv(files_file, 2):
            own = [s for label, p, s in specs if label == "self" and p == folded and s]
            if not own:
                continue
            nt, ot = obj.text("%s:%s" % (new, real)), obj.text("%s:%s" % (old, real))
            if nt is None:
                continue
            try:
                new_regs, kind, _ = find_regions(real, nt)
                old_regs = find_regions(real, ot)[0] if ot is not None else {}
            except Refused:
                continue
            spans = []
            for s in own:
                spans += spans_for(s, new_regs, old_regs)
            a, b = raw_lines(ot or ""), raw_lines(nt)
            for _, _, _, j1, j2 in opcodes(a, b):
                for j in range(j1, j2):
                    if any(s <= j + 1 <= e for s, e in spans):
                        words = WORD_RE.findall(b[j]) if kind == "shell" else CALL_RE.findall(b[j])
                        for w in words:
                            if w not in order and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", w) and len(order) < 200:
                                order.append(w)
        if not order:
            return 0
        alt = "|".join(order)
        p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", "grep", "-z", "-l", "-I", "-E",
                            "-e", r"(def|class|function)[[:space:]]+(%s)([^A-Za-z0-9_]|$)" % alt,
                            "-e", r"^[[:space:]]*(%s)[[:space:]]*\(\)" % alt,
                            "-e", r"(const|let|var)[[:space:]]+(%s)[[:space:]]*=" % alt,
                            "-e", r"^(%s)[[:space:]]*=" % alt, new, "--"] + GREP_EXT, capture_output=True)
        found = {}
        for ent in p.stdout.decode("utf-8", "surrogateescape").split("\0"):
            if not ent.startswith(new + ":"):
                continue
            real = ent[len(new) + 1:]
            if len(found) >= 50:
                break
            text = obj.text("%s:%s" % (new, real))
            try:
                regs = find_regions(real, text)[0] if text is not None else {}
            except Refused:
                continue
            for w in order:
                if w in regs:
                    found.setdefault(w, []).append(real)

        def held(real, w):
            f = fold(real)
            for _, p_, s in specs:
                if not s and (p_ == "." or f == p_ or f.startswith(p_ + "/")):
                    return True
                if s and p_ == f:
                    nm = parse_spec(s)[1]
                    if nm == w or w.startswith(nm + ".") or nm.startswith(w + "."):
                        return True
            return False

        shown = 0
        for w in order:
            for real in sorted(found.get(w, [])):
                if shown < most and not held(real, w):
                    print("READS? %s#%s" % (clean(real), w))
                    shown += 1
        return 0
    finally:
        obj.close()


# ---------------------------------------------------------------- rows joined at the merge (UAK-210)
#
# A conflict between a task's branch and the base that lies only in rows of a Markdown table the task holds is joined by
# the gate: row_join builds the file from the base (M the merge base, B the base tip, T the reviewed tip) and row_proof,
# which never sees the builder's positions, proves the result from B and T alone. The gate proves the blob it stages,
# not the builder's output, so a bug in the builder can only end in today's refusal.

class _Md:
    """One version of a Markdown file: raw lines (own endings), role and table (header line number) of each, held."""

    def __init__(self, text, keys):
        lines = split_lines(text)
        self.raw = raw_lines(text)
        if len(lines) != len(self.raw):
            raise Refused("internal: its lines cannot be numbered")
        roles, _ = md_scan(lines)
        self.n = len(lines)
        self.role = [roles[i + 1][0] for i in range(self.n)]
        self.table = [roles[i + 1][1] for i in range(self.n)]
        self.held = [self.role[i] == "row" and row_key(lines[i]) in keys for i in range(self.n)]

    def held_rows(self):
        return [self.raw[i] for i in range(self.n) if self.held[i]]

    def unheld(self):
        return [self.raw[i] for i in range(self.n) if not self.held[i]]

    def head(self, i):
        """The header and delimiter bytes of the table of row i."""
        h = self.table[i]
        return self.raw[h - 1], self.raw[h]


def held_keys(specs):
    keys = set()
    for spec in specs:
        if not is_row_spec(spec):
            raise Refused("is held by %s too, not only by rows: the gate joins only rows" % spec)
        k, name = parse_spec(spec)
        key = name if k == "row" else name[4:]
        if not ROW_KEY.match(key):
            raise Refused(ROW_RULE)
        keys.add(key)
    if not keys:
        raise Refused("holds no row of this file")
    return keys


def _row_build(path, mb_text, base_text, tip_text, specs):
    if not is_markdown(path):
        raise Refused("is not Markdown (.md, .markdown)")
    keys = held_keys(specs)
    if mb_text is None or base_text is None or tip_text is None:
        raise Refused("is not in the merge base, the base and the task's tip")
    m, b, t = _Md(mb_text, keys), _Md(base_text, keys), _Md(tip_text, keys)
    # P1: the task touched only its rows.
    if m.unheld() != t.unheld():
        raise Refused("was changed by the task outside the rows it holds")
    # P2: the base kept the rows the task holds (none changed, deleted or added with a held KEY).
    mh = [i for i in range(m.n) if m.held[i]]
    bh = [i for i in range(b.n) if b.held[i]]
    if [m.raw[i] for i in mh] != [b.raw[i] for i in bh]:
        raise Refused("has a row the task holds changed, added or deleted on the base")
    # P3: every line of a conflict is a row. Two hunks touch when their merge-base ranges overlap or are adjacent, as
    # Git's conflicts do. difflib, not Git's xdiff: an edge case may join here that Git would have merged, or refuse
    # here what Git saw differently; either way only a result the proof accepts lands.
    for _, ai1, ai2, aj1, aj2 in opcodes(m.raw, b.raw):
        for _, ti1, ti2, tj1, tj2 in opcodes(m.raw, t.raw):
            if not (ai2 >= ti1 and ti2 >= ai1):
                continue
            for ver, lo, hi in ((m, ai1, ai2), (m, ti1, ti2), (b, aj1, aj2), (t, tj1, tj2)):
                for n in range(lo, hi):
                    if ver.role[n] != "row":
                        raise Refused("has a line that is not a table row in the conflict (%s)" % ver.role[n])
    # Slots: slot s holds the held lines after the s-th unheld line (the same unheld lines in M and T, P1).
    um, hm, ht = [], {}, {}
    for i in range(m.n):
        if m.held[i]:
            hm.setdefault(len(um), []).append(i)
        else:
            um.append(i)
    s = 0
    for i in range(t.n):
        if t.held[i]:
            ht.setdefault(s, []).append(t.raw[i])
        else:
            s += 1
    to_b = dict(zip(mh, bh))
    b_rows = {}
    for i in range(b.n):
        if b.role[i] == "row":
            b_rows.setdefault(b.raw[i], []).append(i)

    def in_b(k):
        """The B line of M's row k: through the held mapping, or its bytes once among B's rows; None otherwise."""
        if m.held[k]:
            return to_b[k]
        hits = b_rows.get(m.raw[k], [])
        return hits[0] if len(hits) == 1 else None

    def last_row(bi):
        tb = b.table[bi]
        return max(i for i in range(b.n) if b.role[i] == "row" and b.table[i] == tb)

    repl, ins = {}, {}
    for s in range(len(um) + 1):
        hs, ts = hm.get(s, []), ht.get(s, [])
        if hs:
            repl[to_b[hs[0]]] = list(ts)
            for k in hs[1:]:
                repl[to_b[k]] = []
            continue
        if not ts:
            continue
        if s == 0:
            raise Refused("has a row added before any other line")
        a = um[s - 1]
        nxt = a + 1
        same_next = nxt < m.n and m.role[nxt] == "row" and m.table[nxt] == m.table[a]
        pos = None
        if m.role[a] == "row":
            if same_next:
                pos = in_b(a)
            if pos is None:
                k = a
                while pos is None and k >= 0 and m.role[k] == "row" and m.table[k] == m.table[a]:
                    bi = in_b(k)
                    if bi is not None:
                        pos = last_row(bi)
                    k -= 1
            if pos is None:
                raise Refused("has a row added to a table the base no longer has")
        elif m.role[a] == "delimiter":
            bi = in_b(nxt) if same_next else None
            if bi is None:
                raise Refused("has a row added to a table whose rows cannot be found on the base")
            pos = b.table[bi]  # the header's line number is the delimiter's index
        else:
            raise Refused("has a row added after a line that is not a table row")
        ins.setdefault(pos, []).extend(ts)
    out = []
    for i in range(b.n):
        out.extend(repl.get(i, [b.raw[i]]))
        out.extend(ins.get(i, []))
    return "".join(out)


def row_join(path, mb_text, base_text, tip_text, specs):
    """(text, None): the base with the task's held rows as the tip has them, proved; (None, reason) otherwise."""
    try:
        text = _row_build(path, mb_text, base_text, tip_text, specs)
    except Refused as exc:
        return None, "%s %s" % (path, exc)
    except Exception as exc:  # noqa: BLE001 - never a traceback, never a join
        return None, "%s could not be joined (%s: %s)" % (path, type(exc).__name__, exc)
    problems = row_proof(path, base_text, tip_text, text, specs, mb_text=mb_text)
    if problems:
        return None, " ".join(problems)
    return text, None


def row_proof(path, base_text, tip_text, result_text, specs, mb_text=None):
    """[] when RESULT is B with the held rows of T: its other lines are B's byte for byte and in order, its held rows T's,
    each under the header it has in T, its rows B's unheld rows plus T's held ones (none lost, none doubled); with M,
    the base did not change a held row. One sentence per problem otherwise. Never sees how RESULT was built."""
    try:
        if not is_markdown(path):
            raise Refused("is not Markdown (.md, .markdown)")
        keys = held_keys(specs)
        if None in (base_text, tip_text, result_text):
            raise Refused("is missing in a version the proof reads")
        b, t, r = _Md(base_text, keys), _Md(tip_text, keys), _Md(result_text, keys)
        out = []
        if mb_text is not None and _Md(mb_text, keys).held_rows() != b.held_rows():
            out.append("%s: the base changed, added or deleted a row the task holds." % path)
        if r.unheld() != b.unheld():
            out.append("%s: a line outside the held rows is not the base's, byte for byte and in order." % path)
        if r.held_rows() != t.held_rows():
            out.append("%s: the held rows are not the reviewed tip's, byte for byte and in order." % path)
        rh = [i for i in range(r.n) if r.held[i]]
        th = [i for i in range(t.n) if t.held[i]]
        if len(rh) == len(th) and any(r.head(i) != t.head(j) for i, j in zip(rh, th)):
            out.append("%s: a held row is under another table header than in the reviewed tip." % path)
        got = collections.Counter(r.raw[i] for i in range(r.n) if r.role[i] == "row")
        want = collections.Counter(b.raw[i] for i in range(b.n) if b.role[i] == "row" and not b.held[i])
        want.update(t.held_rows())
        if got != want:
            out.append("%s: a row is lost, doubled or no longer a row." % path)
        return out
    except Refused as exc:
        return ["%s %s." % (path, exc)]
    except Exception as exc:  # noqa: BLE001 - never a traceback, never a proof
        return ["%s could not be proved (%s: %s)." % (path, type(exc).__name__, exc)]


def file_row_specs(specs_file, path):
    """The specs the Paths (normalize_paths lines) give for one file; Refused when a whole entry covers it."""
    folded, specs = fold(path), []
    with open(specs_file, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            p, tab, spec = line.partition("\t")
            if not line:
                continue
            if not tab:
                if p in (".", folded) or folded.startswith(p + "/"):
                    raise Refused("is held whole (%s), not only by rows: the gate joins only rows" % p)
                continue
            if p == folded:
                specs.append(spec)
    held_keys(specs)
    return specs


def blob_text(repo, sha):
    if not re.match(r"^[0-9a-f]{40}([0-9a-f]{24})?$", sha):
        raise Refused("internal: %r is not an object name" % sha)
    p = subprocess.run(["git", "-C", repo, "cat-file", "blob", sha], capture_output=True)
    if p.returncode != 0:
        raise Refused("internal: blob %s is not in the repository" % sha)
    return p.stdout.decode("utf-8", "surrogateescape")


def rows_cmd(cmd, opts):
    path, repo = opts["path"], opts["repo"]
    try:
        specs = file_row_specs(opts["specs"], path)
    except Refused as exc:
        print("%s %s." % (path, exc))
        return 1
    mb, base, tip = (git_blob(repo, opts[k], path) for k in ("mb", "base", "tip"))
    if cmd == "rowjoin":
        text, why = row_join(path, mb, base, tip, specs)
        if why:
            print(why)
            return 1
        with open(opts["out"], "wb") as fh:
            fh.write(text.encode("utf-8", "surrogateescape"))
        return 0
    if mb is None:
        print("%s is not in the merge base: refused." % path)
        return 1
    problems = row_proof(path, base, tip, blob_text(repo, opts["result"]), specs, mb_text=mb)
    for p in problems:
        print(p)
    return 1 if problems else 0


# ---------------------------------------------------------------- entries of a list (UAK-223)
#
# `PATH#NAME:item:KEY` holds one entry of the list, tuple, set, array or mapping a constant NAME (top_statements) is, and
# `PATH#NAME:new:item:KEY` one the task adds. KEY is the entry's first word with the rule of a row's KEY (ROW_KEY): a
# name, the first word of a plain string, the first cell of a row (a tuple or array whose first element is one of
# these), a mapping's plain string key (or a JavaScript key or shorthand). A list is held by entry only when every entry
# is read for certain: one line each, all laid out alike (one a line with one indentation, or all on one line with one
# separator), no comment, no spread, no call where a KEY is, no number as a KEY, no KEY twice, no carriage return; in
# JavaScript no template literal, backslash or `/` anywhere in it, in shell no `$`, backquote, backslash or glob. Anything
# else is said with its line and the list is held whole (PATH#NAME). Read in Items, rendered by Items.render: the reader
# keeps only what render gives back byte for byte, so a list it reads is a list it can write.

ITEM_SPEC = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(new:)?item:(.*)$")
ITEM_RULE = ("an entry KEY is the entry's first word (a name, the first word of a plain string, the first cell of a row, "
             "the key of a mapping; it ends at a space, a tab or a comma) and has no quote, backslash, backtick or any of "
             "# | $ ( ) [ ] { } ; & < > * ? ! ~ ^ %")
SIMPLE_STR = re.compile(r"""^(?:'[^'\\\n\r]*'|"[^"\\\n\r]*")$""")
JS_IDENT = re.compile(r"^[A-Za-z_$][\w$]*$")
JS_KEY = re.compile(r"""^([A-Za-z_$][\w$]*|'[^'\\\n]*'|"[^"\\\n]*")[ \t]*:""")
JS_ROW = re.compile(r"""^\[[ \t]*([A-Za-z_$][\w$]*|'[^'\\\n]*'|"[^"\\\n]*")[ \t]*(?:,|\]$)""")
SH_PLAIN = re.compile(r"""[^\s'"$`\\*?{}\[\]~;&|<>()!#]+""")
SH_INDEX = re.compile(r"""\[([^\]\s'"$`\\*?{}\[;&|<>()!~#]+)\]=""")
SH_BAD = {"$": "a $ (an expansion)", "`": "a backquote (a command)", "\\": "a backslash", "*": "a glob (* ? [)",
          "?": "a glob (* ? [)", "[": "a glob (* ? [)", "]": "a glob (* ? [)", "{": "a brace", "}": "a brace",
          "~": "a ~ (a home directory)", "#": "a # (a comment)", "(": "a bracket inside it", ";": "a ; & | < or >",
          "&": "a ; & | < or >", "|": "a ; & | < or >", "<": "a ; & | < or >", ">": "a ; & | < or >",
          "!": "a ! (history)"}


def item_spec(spec):
    """(NAME, KEY, new) for NAME:item:KEY or NAME:new:item:KEY; None for any other spec."""
    m = ITEM_SPEC.match(spec or "")
    if not m or m.group(1) in ("block", "new", "row"):
        return None
    return m.group(1), m.group(3), bool(m.group(2))


class NotHeld(Exception):
    """Why a list cannot be held by entry, and where (an offset in its statement)."""

    def __init__(self, why, at=0):
        Exception.__init__(self, why)
        self.at = at


def first_word(s):
    w = ROW_WORD.match(s.lstrip(" \t")).group(0)
    return w if ROW_KEY.match(w) else None


class Items:
    """The entries of the list NAME is in one version of a file. S: its statement (lines first-last, line endings kept);
    S[o] the bracket that opens the list, S[c] the one that closes it; entries: [(KEY, text, line)] in order; lay: how they
    are laid out (multi: one a line, indent and close; else lead, sep, pad), trail: a comma after the last one (None
    where it cannot be told: a Python tuple of one entry has it because it must). vtype: the kind of literal (Python List,
    Tuple, Set, Dict; JavaScript array, object; shell array): what its brackets mean, which the frame text alone does not
    say (`{}` is a dict in Python, `(a)` no tuple)."""

    def __init__(self, kind, name, first, last, S, o, c, spans, comma, vtype):
        self.kind, self.name, self.first, self.last, self.S, self.o, self.c = kind, name, first, last, S, o, c
        self.comma, self.vtype = comma, vtype
        # a Python tuple of one entry needs the comma after it: `(a)` is `a`, and `((x, y))` the tuple (x, y)
        self.one_needs_comma = kind == "python" and vtype == "Tuple"
        self.entries = [(k, S[s:e], first + S.count("\n", 0, s)) for s, e, k in spans]
        seen = {}
        for (k, _, line), (s, _, _) in zip(self.entries, spans):
            if k in seen:
                raise NotHeld("the KEY %s is there twice (lines %d and %d)" % (k, seen[k], line), s)
            seen[k] = line
        inner = S[o + 1:c]
        defsep = ", " if comma else " "
        lay = {"multi": False, "lead": "", "pad": "", "sep": defsep, "trail": False, "n": len(spans)}
        if not spans:
            if "\n" in inner or inner.strip(" \t"):
                raise NotHeld("it is empty over several lines, so how an entry would be laid out cannot be told", o)
            lay["lead"] = inner
        else:
            gaps = [S[o + 1:spans[0][0]]] + [S[spans[k - 1][1]:spans[k][0]] for k in range(1, len(spans))] + [S[spans[-1][1]:c]]
            for k, g in enumerate(gaps):
                at = [g.find(x) for x in ("#", "//", "/*") if x in g]
                if at:
                    raise NotHeld("a comment among its entries", (o + 1 if k == 0 else spans[k - 1][1]) + min(at))
            last_gap = gaps[-1]
            lay["trail"] = bool(comma) and last_gap.startswith(comma)
            rest = last_gap[len(comma):] if lay["trail"] else last_gap
            if self.one_needs_comma and len(spans) == 1:
                lay["trail"] = None
            if gaps[0].startswith("\n"):
                lay.update(multi=True, indent=gaps[0][1:], close=rest[1:] if rest.startswith("\n") else None)
            else:
                lay.update(lead=gaps[0], pad=rest)
                if len(gaps) > 2:
                    lay["sep"] = gaps[1]
        self.lay = lay
        if (lay["multi"] and lay.get("close") is None) or self.inner([t for _, t, _ in self.entries]) != inner:
            raise NotHeld("its entries are not laid out alike (one a line with one indentation, or all on one line with "
                          "one separator), or a blank line is among them", spans[0][0] if spans else o)

    def inner(self, texts):
        lay, comma = self.lay, self.comma
        for a in (lay.get("indent"), lay.get("close"), lay["lead"], lay["pad"]):
            if a is not None and a.strip(" \t"):
                return None
        trail = lay["multi"] if lay["trail"] is None else lay["trail"]
        if self.one_needs_comma and len(texts) == 1:
            trail = True
        if lay["multi"]:
            if not texts:
                return ""  # an empty list over several lines tells no layout to the next reader: `[]`, as people write it
            return ("\n" + lay["indent"] + (comma + "\n" + lay["indent"]).join(texts) + (comma if trail else "")
                    + "\n" + lay["close"])
        sep = lay["sep"]
        if (comma and not re.match(r"^,[ \t]*$", sep)) or (not comma and not re.match(r"^[ \t]+$", sep)):
            return None
        return lay["lead"] + sep.join(texts) + (comma if trail and texts else "") + lay["pad"]

    def render(self, texts):
        """The statement with these entry texts, laid out as this version lays out its own."""
        return self.S[:self.o + 1] + self.inner(texts) + self.S[self.c:]

    def keys(self):
        return [k for k, _, _ in self.entries]

    def unheld(self, held):
        return [(k, t) for k, t, _ in self.entries if k not in held]

    def held(self, held):
        return dict((k, t) for k, t, _ in self.entries if k in held)

    def in_order(self):
        """Every KEY in order (by code point), whatever their number."""
        keys = self.keys()
        return all(a < b for a, b in zip(keys, keys[1:]))

    def is_sorted(self):
        """Every KEY in order, with three entries or more (two are in order half the time by chance)."""
        return len(self.entries) >= 3 and self.in_order()

    def what(self):
        return VTYPE_WORDS.get(self.vtype, self.vtype)

    def same_frame(self, other):
        """The other version opens, closes and lays out the list as this one (what each cannot tell is not compared)."""
        a, b = self.lay, other.lay
        if (self.S[:self.o + 1], self.S[self.c:], self.vtype) != (other.S[:other.o + 1], other.S[other.c:], other.vtype):
            return False
        if not b["n"]:
            return True  # the other has no entry left: it cannot show a layout, and an empty list is written `[]`
        if not a["n"]:
            return a["multi"] == b["multi"]
        if a["multi"] != b["multi"] or None not in (a["trail"], b["trail"]) and a["trail"] != b["trail"]:
            return False
        if a["multi"]:
            return (a["indent"], a["close"]) == (b["indent"], b["close"])
        return (a["lead"], a["pad"]) == (b["lead"], b["pad"]) and (a["n"] < 2 or b["n"] < 2 or a["sep"] == b["sep"])


VTYPE_WORDS = {"List": "a list", "Tuple": "a tuple", "Set": "a set", "Dict": "a dict", "array": "an array", "object": "an object"}


def kind_changed(name, a, b, a_label, b_label, a_text=None, b_text=None, held=None):
    """A sentence when the literal NAME is in b is not the kind it is in a, or when the kind of b cannot be shown to be
    a's (None when it is the same). The kind is what the brackets mean (vtype) and, in shell, whether the array is
    associative (UAK-231): `[k]=v` is a key there and an index of an array here, a word alone an entry here and an error
    there. The statement's own options are compared (`declare -A L=(`). What the rest of a shell file does to NAME is
    not read (a shell can be made to declare it in more ways than any reader follows); given both whole files (A_TEXT,
    B_TEXT), the text around the statement is compared instead, line by line (difflib): when no line of it that could
    bear on NAME differs, the kind is the same in both, whatever the shell does. Could bear, deliberately broad and
    syntactic: a line that names NAME, has a word that declares, sources, evaluates or aliases (BEARS), runs a command
    whose name is an expansion, is inside a quote or a here-document that spans lines, or continues one; the first line
    when it is a shebang (`#!`); the statement moved among the other lines. Before the statement, where a line runs a
    declaration that may reach NAME (with NAME, a name given by an expansion, eval, source, alias, a command named by an
    expansion...), any other line that differs there may decide whether it runs, and is refused too. Given HELD (the
    keys the task holds), the entries of b it holds are written in a form a writes its entries in (shell: `[key]=value`
    or a plain word; when a has no entry, the comparison above alone decides). Python and JavaScript: the brackets alone
    say the kind; another statement can give NAME another value later (the reader refuses a name given a value twice at
    the top) but never changes what the literal's entries mean, so their files are not compared."""
    import shlex
    decl = ("declare", "typeset", "local", "readonly", "export", "unset")
    bears = decl + ("eval", "alias", "unalias", "source", "shopt", "enable", "builtin", "command", "trap", "fc",
                    "mapfile", "readarray", "BASH_ALIASES")
    named = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name))

    def kind(it):
        """(kind, None), or (None, why) when the statement's own options leave the kind of a shell list in doubt."""
        if it.kind != "shell":
            return it.vtype, None
        head = it.S[:it.o].split()
        opts = [w for w in head[1:-1] if re.match(r"^[-+][A-Za-z]+$", w)] if len(head) > 1 else []
        on = "".join(f[1:] for f in opts if f[0] == "-")
        if any(f[0] == "+" and ("A" in f or "a" in f) for f in opts):
            return None, "its own statement turns an array attribute off (+a, +A), which the shells do not treat alike"
        if "A" in on and head[0] == "export":
            return None, "its own statement is export -A: an error in bash, a declaration in zsh"
        if "A" in on and "a" in on:
            return None, "its own statement gives both -a (indexed) and -A (associative)"
        return ("assoc" if "A" in on else "array"), None

    def what(it, k):
        return "an associative array" if k == "assoc" else it.what()

    def lines_of(it, text):
        """The file around the statement: [[line number, its text with its CR, the line as a command (joined with the
        lines a backslash continues it into), continued, inside a quote or a here-document that spans lines, what judge
        says once asked]], the statement as one entry (its first line number, None...); and whether the quotes of the
        file are still open at its end as they are read here."""
        phys = text.split("\n")
        bare = [l[:-1] if l.endswith("\r") else l for l in phys]
        doc = heredoc_lines(bare)
        spans, q = set(), None
        for n, l in enumerate(bare, 1):  # quotes that span lines (`$'...'` and "..." with their escapes)
            if n in doc:
                continue
            if q:
                spans.add(n)
            i = 0
            while i < len(l):
                c = l[i]
                if q is None:
                    if c == "\\":
                        i += 2
                        continue
                    if c == "#" and (i == 0 or l[i - 1] in " \t;&|()"):
                        break
                    if c == "'":
                        q = "$'" if i and l[i - 1] == "$" else "'"
                    elif c in "\"`":
                        q = c
                elif q == "'":
                    if c == "'":
                        q = None
                elif c == "\\":
                    i += 2
                    continue
                elif c == q[-1]:
                    q = None
                i += 1
            if q:
                spans.add(n)
        whole, n = {}, 1
        while n <= len(bare):  # a line continued with a backslash is read with the lines it continues into
            m = n
            while m < len(bare) and re.search(r"(?<!\\)(?:\\\\)*\\$", bare[m - 1]):
                m += 1
            joined = "".join(re.sub(r"\\$", "", x) for x in bare[n - 1:m - 1]) + bare[m - 1]
            for k in range(n, m + 1):
                whole[k] = (joined, m > n)
            n = m + 1
        out = []
        for n, raw in enumerate(phys, 1):
            if it.first <= n <= it.last:
                if n == it.first:
                    out.append([n, None, None, False, False, (
                        "it is the statement of %s itself, moved among the lines around it" % name,
                        "it is the statement of %s itself" % name)])
                continue
            out.append([n, raw, whole[n][0], whole[n][1], n in spans or n in doc, None])
        return out, q is not None

    def judge(e):
        """(why the line could bear on NAME if it differs, what it may do to NAME when it runs), each None when
        nothing; read once, when first asked."""
        if e[5] is None:
            n, _, line, cont, inspan, _ = e
            try:
                lx = shlex.shlex(line, posix=True, punctuation_chars=True)
                lx.whitespace_split, lx.commenters = True, ""
                toks = list(lx)
            except ValueError:
                toks = None
            cmds, cur, pos, redir = [], None, True, False
            for t in toks or []:
                if redir:
                    redir = False
                elif t and all(ch in "();<>|&" for ch in t):
                    redir = "<" in t or ">" in t
                    pos = pos or not redir
                    if not redir:
                        cur = None
                elif pos and t in ("!", "{", "}", "if", "then", "do", "else", "elif", "while", "until", "time", "fi",
                                   "done", "esac"):
                    pass
                elif pos and re.match(r"^[A-Za-z_]\w*(?:\[[^]]*\])?\+?=", t):
                    pass
                elif pos:
                    cur, pos = [t], False
                    cmds.append(cur)
                elif cur is not None:
                    cur.append(t)
            words = set(re.findall(r"[A-Za-z_]\w*", line)) | set(t for t in toks or [] if re.match(r"^[A-Za-z_]\w*$", t))
            why = None
            if named.search(line) or name in words:
                why = "it names %s" % name
            elif any(w in words for w in bears):
                why = "it has the word `%s`" % next(w for w in bears if w in words)
            elif toks is None:
                why = "its quotes do not close on the line"
            elif inspan:
                why = "it is inside a quote or a here-document that spans lines"
            elif cont:
                why = "it is continued from or onto another line (`\\`)"
            elif re.search(r"(?:^|[\s;&|({])\.[ \t]", line) or any(c[0] == "." for c in cmds):
                why = "it sources a file (`.`)"
            elif any(re.search(r"[$`]", c[0]) for c in cmds):
                why = "it runs a command whose name is an expansion"
            elif re.search(r"\$\{[\s|]", line):
                why = "it runs commands in the shell itself (`${ ...; }`)"
            may = None  # what the line may do to NAME when it runs (read only before the statement)
            if toks is None:
                if any(w in words for w in decl) and (name in words or re.search(r"[$`]", line)) or \
                        any(w in words for w in bears[len(decl):]):
                    may = "it declares, evaluates or sources something and its quotes do not close on the line"
            else:
                for c in cmds:
                    w, args = c[0], c[1:]
                    if re.search(r"[$`]", w):
                        may = "it runs a command whose name is an expansion"
                    elif w in decl:
                        opts = [x for x in args if x[:1] in "-+"]
                        names = [re.split(r"\+?=|\[", x, maxsplit=1)[0] for x in args if x[:1] not in "-+"]
                        if name in names:
                            may = "it declares %s" % name
                        elif any(re.search(r"[$`]", x) for x in opts + names):
                            may = "it declares a name given by an expansion, which may be %s" % name
                        elif any("n" in x for x in opts):
                            may = "it declares a reference to another name (-n), which may be %s" % name
                    elif w in ("eval", "alias", "unalias", "source", ".", "enable", "builtin", "fc", "mapfile",
                               "readarray") or (w == "command" and not any(
                                   x[:1] == "-" and ("v" in x or "V" in x) for x in args[:2])):
                        may = "it runs `%s`" % w
                    elif w == "trap" and any(x not in ("EXIT", "SIGEXIT", "0", "--") for x in args[1:]):
                        may = "it sets a trap that may run before the statement"
                    elif w == "shopt" and "expand_aliases" in args:
                        may = "it turns aliases on"
                    if may:
                        break
                if not may and ("BASH_ALIASES" in words or re.search(r"\$\{[\s|]", line) or
                                (any(w in words for w in decl) and named.search(line))):
                    may = "it names %s with a declaration, an alias or a command run in the shell itself" % name
            e[5] = (why, may)
        return e[5]

    def around(a, a_text, b, b_text):
        """Why the text around the statement differs in a way that could bear on NAME (None when it cannot)."""
        la, qa = lines_of(a, a_text)
        lb, qb = lines_of(b, b_text)
        sha = la[0][2] if la and la[0][1] is not None and la[0][2].startswith("#!") else None
        shb = lb[0][2] if lb and lb[0][1] is not None and lb[0][2].startswith("#!") else None
        if sha != shb:
            return "the shebang of the %s (`%s`) is not the %s's (`%s`): the shell that runs the file can change what " \
                   "kind of list %s is" % (b_label, clip_text(shb or "none"), a_label, clip_text(sha or "none"), name)
        ka_, kb_ = ([x[1] if x[1] is not None else "\0statement" for x in side] for side in (la, lb))
        top = 0  # the lines both have alike at the top and at the bottom are not given to difflib (it is slow on them)
        while top < min(len(ka_), len(kb_)) and ka_[top] == kb_[top]:
            top += 1
        end = 0
        while end < min(len(ka_), len(kb_)) - top and ka_[-1 - end] == kb_[-1 - end]:
            end += 1
        sm = difflib.SequenceMatcher(None, ka_[top:len(ka_) - end], kb_[top:len(kb_) - end], autojunk=False)
        diff = []  # (side, line, how): every line that differs, the base's side first
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            i1, i2, j1, j2 = i1 + top, i2 + top, j1 + top, j2 + top
            for j in range(j1, j2):
                diff.append((lb, j, "is new since the %s" % a_label if tag == "insert" else
                             "replaces what the %s has there" % a_label))
            for i in range(i1, i2):
                diff.append((la, i, "is gone from the %s" % b_label if tag == "delete" else
                             "is replaced in the %s" % b_label))
        if not diff:
            return None

        def where(side, i):
            n, raw = side[i][:2]
            label = b_label if side is lb else a_label
            return "line %d of the %s (%s)" % (n, label, "the statement of %s" % name if raw is None else
                                                 "`%s`" % clip_text(raw.rstrip("\r").strip(), 60))

        for side, i, how in diff:
            why = judge(side[i])[0] or ("the quotes of the %s do not close as they are read here" % (b_label if side is lb else
                                                                                               a_label)
                                 if (qb if side is lb else qa) else None)
            if why:
                line = side[i][2] or ""
                if re.match(r"^\s*(?:declare|typeset|local|readonly)\s+(?:-\w+\s+)*-\w*A\w*\s+(?:.*\s)?%s(?:\s|=|$)"
                            % re.escape(name), line):
                    other = (b_label, what(b, kb)) if side is la else (a_label, what(a, ka))
                    why += "; it makes %s an associative array, and the %s's statement makes %s" % (name, other[0],
                                                                                                    other[1])
                return "%s %s and can change what kind of list %s is (%s)" % (where(side, i), how, name, why)
        # before the statement, any line that differs may decide whether a line that may declare NAME runs
        mark_a = next(i for i, x in enumerate(la) if x[1] is None)
        mark_b = next(i for i, x in enumerate(lb) if x[1] is None)
        early = [(side, i, how) for side, i, how in diff if i < (mark_b if side is lb else mark_a)
                 and (side[i][2] or "").strip() and not ((side[i][2] or "").lstrip().startswith("#"))]
        risky = next(((side, i) for side, mark in ((la, mark_a), (lb, mark_b)) for i in range(mark)
                      if early and judge(side[i])[1]), None)
        if risky:
            side, i, how = early[0]
            rs, ri = risky
            return "%s %s, and %s may declare %s before its statement runs (%s): whether and how it runs may depend on " \
                   "the lines that changed, so it can change what kind of list %s is" % (
                       where(side, i), how, where(rs, ri), name, judge(rs[ri])[1], name)
        return None

    ka, wa = kind(a)
    kb, wb = kind(b)
    if wa or wb:
        return "whether %s is an associative array in the %s cannot be told for certain: %s" % (
            name, a_label if wa else b_label, wa or wb)
    if ka != kb:
        why = ""
        if a.kind == "python" and (ka, kb) == ("Set", "Dict") and not b.entries:
            why = " (`{}` is an empty dict in Python, and an empty set has no literal: `set()` is a call)"
        return "%s is %s in the %s and %s in the %s%s" % (name, what(a, ka), a_label, what(b, kb), b_label, why)
    if a.kind != "shell":
        return None
    if a_text is not None and b_text is not None:
        changed = around(a, a_text, b, b_text)
        if changed:
            return changed
    if held is not None:
        forms = set(t.startswith("[") for _, t, _ in a.entries)
        for k, t, _ in b.entries:
            if k in held and forms and t.startswith("[") not in forms:
                return "the %s writes the entries of %s as %s and the task's entry `%s` is %s" % (
                    a_label, name, "`[key]=value`" if True in forms else "plain words", k,
                    "`[key]=value`" if t.startswith("[") else "a plain word")
    return None


def moved_held(a, b, keys):
    """The entries the task holds that b moved among the entries a has too, as words ("c", "x, y and z", "a or b"); None
    when none moved. Moved (UAK-231): an entry outside a longest common subsequence of the two orders of the entries
    both have, among the subsequences that keep every entry the task does not hold (those it cannot move; when even they
    changed order, the longest of all). Each entry outside every such subsequence moved ("and"); where several
    subsequences are equally long, each entry outside one of them, and not all, is one that may have moved ("or"). That
    search grows as the cube of the entries: above 60 entries in both, the words name only the held entries outside every
    such subsequence (its first pass, the square), above 600 or when there is none every held entry whose order the task
    changed against another (one pass each way), and say so; never None when one moved."""
    bset = set(b.keys())
    ca = [k for k in a.keys() if k in bset]
    at = dict((k, i) for i, k in enumerate(ca))
    seq = [at[k] for k in b.keys() if k in at]
    if all(x < y for x, y in zip(seq, seq[1:])):
        return None
    n = len(seq)

    def words(xs, joint):
        return xs[0] if len(xs) == 1 else "%s %s %s" % (", ".join(xs[:-1]), joint, xs[-1])
    full, some = 60, 600  # the search below grows as the cube of the entries (about 1 s for 200); its first pass as the
    #                       square (about 0.1 s for 500): above each, a simpler sentence that says so

    def crossed():
        """Each held entry that is before some entry in one order and after it in the other (one pass each way)."""
        hi, lo, out = -1, [n] * (n + 1), set()
        for i in range(n - 1, -1, -1):
            lo[i] = min(seq[i], lo[i + 1])
        for i in range(n):
            if seq[i] < hi or seq[i] > lo[i + 1]:
                out.add(i)
            hi = max(hi, seq[i])
        named = sorted((ca[seq[i]] for i in out if ca[seq[i]] in keys), key=at.get) or \
            sorted((ca[seq[i]] for i in out), key=at.get)
        shown = named[:8] + (["one of %d more" % (len(named) - 8)] if len(named) > 8 else [])
        return "%s (of %d entries in both, more than %d: the entries whose order the task changed, not which of them " \
               "moved)" % (words(shown, "or"), n, full)
    if n > some:
        return crossed()
    w = [1 if ca[p] in keys else n + 1 for p in seq]

    def runs(skip, order):
        """Best weight of a run in order (increasing in a) ending at each place (from the end when order is -1)."""
        idx = list(range(n))[::order]
        f = [None] * n
        for x, i in enumerate(idx):
            if i == skip:
                continue
            f[i] = w[i] + max([f[j] for j in idx[:x] if f[j] is not None and (seq[j] < seq[i]) == (order == 1)] or [0])
        return f

    fw, bw = runs(None, 1), runs(None, -1)
    best = max(fw)
    in_none = set(i for i in range(n) if fw[i] + bw[i] - w[i] < best)
    if n > full:
        sure = sorted((ca[seq[i]] for i in in_none if ca[seq[i]] in keys), key=at.get)
        if not sure:
            return crossed()
        sure = sure[:8] + (["%d more" % (len(sure) - 8)] if len(sure) > 8 else [])
        return "%s (of %d entries in both, more than %d: only the held entries that moved for certain are named)" % (
            words(sure, "and"), n, full)

    def out_one(places):
        """The places some longest run leaves out: in none of them, or the best is as long without it."""
        return [i for i in places if i in in_none or max([v for v in runs(i, 1) if v is not None] or [0]) == best]
    held = out_one([i for i in range(n) if ca[seq[i]] in keys]) or out_one(range(n))
    sure = sorted((ca[seq[i]] for i in held if i in in_none), key=at.get)
    maybe = sorted((ca[seq[i]] for i in held if i not in in_none), key=at.get)
    return " and ".join(([words(sure, "and")] if sure else []) + ([words(maybe, "or")] if maybe else []))


def _offsets(S, first, raw):
    """A function (line, column in UTF-8 bytes) -> offset in S, for the lines first.. of the file."""
    starts, at = {}, 0
    for n in range(first, first + len(raw)):
        starts[n] = at
        at += len(raw[n - first])

    def off(line, col):
        text = raw[line - first]
        return starts[line] + len(text.encode("utf-8", "surrogateescape")[:col].decode("utf-8", "surrogateescape"))
    return off


def _py_items(text, S, name, first, raw):
    tree = ast.parse(text.replace("\r\n", "\n"))
    node = None
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == name:
            node = n
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name and n.value is not None:
            node = n
    if node is None or node.lineno != first:
        raise NotHeld("its statement is not `%s = [...]`" % name)
    v = node.value
    if not isinstance(v, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        raise NotHeld("its value is not a literal list, tuple, set or mapping")
    off = _offsets(S, first, raw)
    o, c = off(v.lineno, v.col_offset), off(v.end_lineno, v.end_col_offset) - 1
    if S[o] not in "[({":
        raise NotHeld("a tuple with no brackets around it", o)
    if S[c + 1:].strip(" \t\n"):
        raise NotHeld("something after the bracket that closes it", c)

    def src(n):
        return S[off(n.lineno, n.col_offset):off(n.end_lineno, n.end_col_offset)]

    def key_of(n):
        if isinstance(n, ast.Name):
            return n.id if ROW_KEY.match(n.id) else None
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and SIMPLE_STR.match(src(n)):
            return first_word(n.value)
        return None

    pairs = list(zip(v.keys, v.values)) if isinstance(v, ast.Dict) else [(e, e) for e in v.elts]
    spans = []
    for a, b in pairs:
        if a is None or isinstance(a, ast.Starred):
            raise NotHeld("a spread (* or **)", off(b.lineno, b.col_offset))
        s, e = off(a.lineno, a.col_offset), off(b.end_lineno, b.end_col_offset)
        if a.lineno != b.end_lineno:
            raise NotHeld("an entry over several lines", s)
        if isinstance(v, ast.Dict):
            key = key_of(a) if not isinstance(a, ast.Name) else None
        elif isinstance(a, (ast.Tuple, ast.List)) and a.elts:
            key = key_of(a.elts[0])
        else:
            key = key_of(a)
        if not key:
            raise NotHeld("the entry `%s` has no KEY this reader can read (a name, a plain string, a row whose first cell "
                          "is one, a mapping's plain string key)" % clip_text(S[s:e]), s)
        spans.append((s, e, key))
    return o, c, spans, ",", type(v).__name__


def clip_text(t, n=40):
    t = "".join("?" if ord(ch) < 32 else ch for ch in t)
    return t if len(t) <= n else t[:n - 3] + "..."


def _js_items(S, name):
    m = re.match(r"(?:export[ \t]+)?(?:const|let|var)[ \t]+" + re.escape(name) + r"[ \t]*(?::[^=\n]*)?=[ \t]*", S)
    if not m or S[m.end():m.end() + 1] not in ("[", "{"):
        raise NotHeld("its value is not a literal array or object")
    o = m.end()
    obj = S[o] == "{"
    stack, i, commas, c = [S[o]], o + 1, [], None
    pair = {"]": "[", "}": "{", ")": "("}
    while i < len(S):
        ch = S[i]
        if S.startswith("//", i) or S.startswith("/*", i):
            raise NotHeld("a comment among its entries", i)
        if ch in "/`\\":
            raise NotHeld({"/": "a / (a division or a regular expression)", "`": "a template literal",
                           "\\": "a backslash"}[ch], i)
        if S.startswith("...", i):
            raise NotHeld("a spread (...)", i)
        if ch in "'\"":
            j = S.find(ch, i + 1)
            if j < 0 or "\n" in S[i + 1:j] or "\\" in S[i + 1:j]:
                raise NotHeld("a string it cannot read (a backslash or a newline in it)", i)
            i = j + 1
            continue
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack[-1] != pair[ch]:
                raise NotHeld("brackets that do not pair", i)
            stack.pop()
            if not stack:
                c = i
                break
        elif ch == "," and len(stack) == 1:
            commas.append(i)
        i += 1
    if c is None:
        raise NotHeld("it is never closed", o)
    if not re.match(r"^[ \t]*(?:as[ \t]+const[ \t]*)?;?[ \t]*\n?$", S[c + 1:]):
        raise NotHeld("its value goes on after the bracket that closes it", c)
    bounds = [o] + commas + [c]
    spans = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k] + 1, bounds[k + 1]
        piece = S[a:b]
        t = piece.strip(" \t\n")
        if not t:
            if k == len(bounds) - 2 and commas and k > 0:
                continue  # the comma after the last entry
            if len(bounds) == 2:
                continue  # an empty list
            raise NotHeld("an empty entry (two commas in a row)", a)
        s = a + len(piece) - len(piece.lstrip(" \t\n"))
        e = s + len(t)
        if "\n" in t:
            raise NotHeld("an entry over several lines", s)
        key = None
        if obj:
            if JS_IDENT.match(t):
                key = t
            else:
                km = JS_KEY.match(t)
                if km:
                    key = first_word(km.group(1)[1:-1]) if km.group(1)[0] in "'\"" else km.group(1)
        elif JS_IDENT.match(t):
            key = t
        elif SIMPLE_STR.match(t):
            key = first_word(t[1:-1])
        else:
            km = JS_ROW.match(t)
            if km and t.endswith("]") and _closes_at_end(t):
                key = first_word(km.group(1)[1:-1]) if km.group(1)[0] in "'\"" else km.group(1)
        if not key or not ROW_KEY.match(key):
            raise NotHeld("the entry `%s` has no KEY this reader can read (a name, a plain string, a row whose first cell "
                          "is one, a key or a shorthand of an object)" % clip_text(t), s)
        spans.append((s, e, key))
    return o, c, spans, ",", "object" if obj else "array"


def _closes_at_end(t):
    depth, i = 0, 0
    while i < len(t):
        ch = t[i]
        if ch in "'\"":
            i = t.index(ch, i + 1) + 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0 and i != len(t) - 1:
                return False
        i += 1
    return depth == 0


def _sh_items(S, name):
    m = re.match(r"(?:(?:readonly|declare|typeset|export)(?:[ \t]+[-+][A-Za-z]+)*[ \t]+)?" + re.escape(name) + r"=\(", S)
    if not m:
        raise NotHeld("its value is not an array `%s=( ... )`" % name)
    o = m.end() - 1
    i, spans, c = o + 1, [], None

    def word(i, empty=False):
        """(end, value) of the word at i: a plain word or one quoted string, never parts joined."""
        ch = S[i] if i < len(S) else ""
        if ch in ("'", '"'):
            j = S.find(ch, i + 1)
            seg = S[i + 1:j] if j > 0 else ""
            if j < 0 or "\n" in seg or (ch == '"' and any(x in seg for x in "$`\\!")):
                raise NotHeld("a string with a $, a backquote, a backslash or a newline in it", i)
            end, value = j + 1, seg
        else:
            pm = SH_PLAIN.match(S, i)
            if not pm and not empty:
                raise NotHeld(SH_BAD.get(ch, "a character it cannot read"), i)
            end, value = (pm.end(), pm.group(0)) if pm else (i, "")
        nxt = S[end] if end < len(S) else ""
        if nxt not in (" ", "\t", "\n", ")"):
            raise NotHeld("a word joined from several parts" if nxt in "'\"" or ch in "'\"" else SH_BAD.get(nxt, "a character it cannot read"), end)
        return end, value

    while i < len(S):
        ch = S[i]
        if ch in " \t\n":
            i += 1
            continue
        if ch == ")":
            c = i
            break
        s = i
        if ch == "[":
            im = SH_INDEX.match(S, i)
            if not im:
                raise NotHeld("a [ that is not `[KEY]=value` (a glob)", i)
            key = im.group(1) if ROW_KEY.match(im.group(1)) else None
            i, _ = word(im.end(), empty=True)
        else:
            i, value = word(i)
            key = first_word(value)
        if not key:
            raise NotHeld("the entry `%s` has no KEY this reader can read (its first word)" % clip_text(S[s:i]), s)
        spans.append((s, i, key))
    if c is None:
        raise NotHeld("it is never closed", o)
    if not re.match(r"^[ \t]*\n?$", S[c + 1:]):
        raise NotHeld("something after the bracket that closes it", c)
    return o, c, spans, "", "array"


def items_of(path, text, name, regs=None, kind=None):
    """(Items, None) for the list NAME is in this version of the file; (None, why with the line) when it cannot be held by
    entry. regs, kind: find_regions of this text (read here when None)."""
    if text is None:
        return None, "the file is not there"
    if regs is None:
        try:
            regs, kind, _ = find_regions(path, text)
        except Refused as exc:
            return None, "%s %s" % (path, exc)
    if kind not in ("python", "shell", "js"):
        return None, "%s has no reader of lists (Python, shell and JavaScript have one)" % path
    refused = getattr(regs, "refused", {})
    consts = getattr(regs, "consts", {})
    if name in refused:
        return None, refused[name]
    if name not in consts:
        return None, "%s is not a constant of %s (a statement at the top of the file that gives a name its value)" % (name, path)
    first = (getattr(consts, "firsts", None) or {}).get(name, consts[name][0][0])
    last = consts[name][0][1]
    raw = raw_lines(text)[first - 1:last]
    S = "".join(raw)
    try:
        if "\r" in S:
            raise NotHeld("a carriage return (CR or CRLF line endings) in its statement", S.index("\r"))
        if not S.endswith("\n"):
            raise NotHeld("its statement is the end of the file with no newline after it", len(S) - 1)
        if kind == "python":
            o, c, spans, comma, vtype = _py_items(text, S, name, first, raw)
        elif kind == "js":
            o, c, spans, comma, vtype = _js_items(S, name)
        else:
            o, c, spans, comma, vtype = _sh_items(S, name)
        return Items(kind, name, first, last, S, o, c, spans, comma, vtype), None
    except NotHeld as exc:
        return None, "%s at line %d" % (exc, first + S.count("\n", 0, max(0, min(exc.at, len(S)))))


def held_items(specs):
    """{NAME: {KEY: new}} of the entries the specs hold; Refused when a spec holds a list whole or no entry is held."""
    out = {}
    for spec in specs:
        got = item_spec(spec)
        if got:
            if not ROW_KEY.match(got[1]):
                raise Refused(ITEM_RULE)
            out.setdefault(got[0], {})[got[1]] = got[2]
    if not out:
        raise Refused("holds no entry of a list in this file")
    for spec in specs:
        k, name = parse_spec(spec)
        if k == "block" or (k in ("fn", "new") and name in out):
            raise Refused("is held by %s too, a region that holds a list it holds by entry: the gate joins only entries" % spec)
    return out


def _versions(path, texts, names):
    """{NAME: [Items per text]}; Refused with the first why."""
    got = {name: [] for name in names}
    for label, text in texts:
        try:
            regs, kind, _ = find_regions(path, text) if text is not None else (None, None, None)
        except Refused as exc:
            raise Refused("in the %s %s" % (label, exc))
        for name in names:
            it, why = items_of(path, text, name, regs, kind) if text is not None else (None, "the file is not there")
            if why:
                raise Refused("cannot hold %s by entry in the %s: %s" % (name, label, why))
            got[name].append(it)
    return got


def _placeheld(text, items, tag):
    """text with the statement of each list replaced by one line naming it (the rest of the file, as Git merges it)."""
    raw = raw_lines(text)
    for it in sorted(items, key=lambda x: -x.first):
        raw[it.first - 1:it.last] = ["%s:%s\n" % (tag, it.name)]
    return "".join(raw)


def _merge_rest(mb, base, tip):
    """git merge-file of the three versions (the base's side first); None on a conflict or a failure."""
    import tempfile
    import os
    with tempfile.TemporaryDirectory(prefix="uak-items-") as d:
        names = []
        for n, text in (("base", base), ("mb", mb), ("tip", tip)):
            p = os.path.join(d, n)
            with open(p, "wb") as fh:
                fh.write(text.encode("utf-8", "surrogateescape"))
            names.append(p)
        p = subprocess.run(["git", "merge-file", "-p", "-q"] + names, capture_output=True)
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "surrogateescape")


def _rest_tag(*texts):
    import hashlib
    h = hashlib.sha1("\0".join(t or "" for t in texts).encode("utf-8", "surrogateescape")).hexdigest()[:16]
    tag = "uak-item-placeholder-" + h
    if any(tag in (t or "") for t in texts):
        raise Refused("holds a line the join cannot tell from its own placeholder")
    return tag


def _item_build(path, mb, base, tip, specs):
    names = held_items(specs)
    if None in (mb, base, tip):
        raise Refused("is not in the merge base, the base and the task's tip")
    got = _versions(path, (("merge base", mb), ("base", base), ("tip", tip)), names)
    built = {}
    for name, keys in names.items():
        m, b, t = got[name]
        changed = kind_changed(name, m, t, "merge base", "task's tip")
        if changed:
            raise Refused("was changed by the task outside its entries: %s" % changed)
        if not m.same_frame(t):
            raise Refused("was changed by the task in %s outside its entries (the lines that open and close it, or how "
                          "its entries are laid out)" % name)
        if m.unheld(keys) != t.unheld(keys):
            raise Refused("has an entry of %s the task does not hold changed, added, moved or deleted by the task" % name)
        if m.held(keys) != b.held(keys):
            raise Refused("has an entry of %s the task holds changed, added or deleted on the base" % name)
        moved = moved_held(m, t, keys)
        if moved:
            raise Refused("has the entry %s of %s moved by the task: the join keeps each entry of the base where the base "
                          "has it; moving it needs the whole list held (%s)" % (moved, name, show(path, name)))
        mset = set(m.keys())
        tip_held = t.held(keys)
        out = [(k, tip_held[k] if k in keys else x) for k, x, _ in b.entries if k not in keys or k in tip_held]
        # Sorted is told from the merge base too: every task built on it decides alike, so any order of merge gives one
        # file (a list the base made sorted by chance would make the first merge decide for the next ones). In the base
        # its keys need only be in order: a task that deleted entries since leaves fewer, still sorted.
        sorted_mode = m.is_sorted() and b.in_order()
        tkeys = t.keys()
        for idx, k in enumerate(tkeys):
            if k not in keys or k in mset:
                continue
            have = [x for x, _ in out]
            if sorted_mode:
                pos = next((j for j, x in enumerate(have) if x > k), len(have))
            else:
                anchor = next((a for a in reversed(tkeys[:idx]) if a in mset and a in have), None)
                pos = have.index(anchor) + 1 if anchor is not None else 0
                while pos < len(have) and have[pos] not in mset and have[pos] < k:
                    pos += 1
            out.insert(pos, (k, tip_held[k]))
        if not out and b.kind == "python" and b.vtype == "Set":
            raise Refused("would leave the set %s with no entry, and Python has no literal for an empty set (`{}` is an "
                          "empty dict, `set()` a call): a human writes it" % name)
        built[name] = b.render([x for _, x in out])
    tag = _rest_tag(mb, base, tip)
    rest = _merge_rest(_placeheld(mb, [v[0] for v in got.values()], tag), _placeheld(base, [v[1] for v in got.values()], tag),
                       _placeheld(tip, [v[2] for v in got.values()], tag))
    if rest is None:
        raise Refused("has a conflict outside the lists it holds by entry")
    lines = raw_lines(rest)
    for name in names:
        hits = [i for i, l in enumerate(lines) if l == "%s:%s\n" % (tag, name)]
        if len(hits) != 1:
            raise Refused("lost the place of %s in the merge of the rest of the file" % name)
        lines[hits[0]] = built[name]
    return "".join(lines)


def item_join(path, mb_text, base_text, tip_text, specs):
    """(text, None): the base with the task's held entries placed in each list as the tip has them, proved; (None, reason).
    Refused before anything is built (UAK-231), the task having written its entries for the merge base's kind: a list
    whose kind the base or the tip changed since the merge base, or whose kind cannot be told for certain (the
    statement's own options); in shell, a list whose file the base or the tip changed around its statement in a line
    that could bear on its kind (kind_changed reads no declaration: it compares the two texts), or whose task's entries
    are not written in the form the base writes its own (`[key]=value` or a plain word)."""
    try:
        names = held_items(specs)
        texts = [(label, t) for label, t in (("merge base", mb_text), ("base", base_text), ("task's tip", tip_text))
                 if t is not None]
        if len(texts) > 1 and texts[0][0] == "merge base":
            try:
                got = _versions(path, texts, names)
            except Refused:
                got = {}  # a list that cannot be read: the builder says why
            for name in sorted(got):
                for (label, text), it in list(zip(texts, got[name]))[1:]:
                    changed = kind_changed(name, got[name][0], it, "merge base", label, mb_text, text)
                    if changed and changed.startswith("whether "):  # the kind cannot be told: never guessed
                        raise Refused("cannot join %s by entry: %s; a human joins it" % (name, changed))
                    if changed and label == "base" and changed.startswith(name + " is "):
                        raise Refused("has the kind of %s changed on the base: %s; the task wrote its entries for the merge "
                                      "base's kind, so a human joins them" % (name, changed))
                    if changed and label == "base":
                        raise Refused("cannot join %s by entry: %s; the task wrote its entries for the merge base, so a "
                                      "human joins them" % (name, changed))
                    if changed:
                        raise Refused("was changed by the task outside its entries: %s" % changed)
                if len(got[name]) == 3:  # the task's entries in the form the base writes its own
                    changed = kind_changed(name, got[name][1], got[name][2], "base", "task's tip", held=names[name])
                    if changed:
                        raise Refused("cannot join %s by entry: %s; a human joins them" % (name, changed))
        text = _item_build(path, mb_text, base_text, tip_text, specs)
    except Refused as exc:
        return None, "%s %s." % (path, exc)
    except Exception as exc:  # noqa: BLE001 - never a traceback, never a join
        return None, "%s could not be joined (%s: %s)." % (path, type(exc).__name__, exc)
    problems = item_proof(path, base_text, tip_text, text, specs, mb_text=mb_text)
    if problems:
        return None, " ".join(problems)
    return text, None


def item_proof(path, base_text, tip_text, result_text, specs, mb_text=None):
    """[] when RESULT is the base with the task's held entries as the tip has them: outside the lists it holds, the merge
    of the three versions (git merge-file); in each list, the base's opening, closing and layout, the base's other
    entries unchanged and in order, the held entries the tip's (none lost, none added), the base's order kept, a new
    entry after the entry it follows in the tip and before the next one of the merge base (in key order where the
    merge base is sorted and the base in order, then in order); the file still read by find_regions. What the result
    means is read again from its own text, not from the base's frame: the same kind of literal as the base (a Python
    `{}` is a dict, `(a)` no tuple), the statement up to the bracket, exactly the entries wanted, in shell each held one
    written in the form the base writes its own (`[key]=value` or a plain word). The kind of each list is also the
    same in the merge base, the base and the tip (UAK-231): the statement's own options, and in shell no line around
    the statement that could bear on its kind differs from the merge base's (kind_changed compares the texts; it reads
    no declaration): entries written for one kind are not proved in another's frame. Never sees how RESULT was built."""
    try:
        names = held_items(specs)
        if None in (mb_text, base_text, tip_text, result_text):
            raise Refused("is missing in a version the proof reads")
        try:
            got = _versions(path, (("merge base", mb_text), ("base", base_text), ("tip", tip_text)), names)
        except Refused as exc:
            return ["%s %s." % (path, exc)]
        # the kinds of the three versions first: said even when the result cannot be read at all
        out = []
        for name in sorted(names):
            m, b, t = got[name]
            changed = kind_changed(name, m, b, "merge base", "base", mb_text, base_text)
            if changed:
                out.append("%s: %s%s." % (path, changed, "" if changed.startswith("whether ") else
                                                     ", and the task wrote its entries for the merge base's kind"
                                                     if changed.startswith(name + " is ") else
                                                     "; the task wrote its entries for the merge base, so a human joins "
                                                     "them"))
            changed = kind_changed(name, m, t, "merge base", "task's tip", mb_text, tip_text)
            if changed and not any(changed in x for x in out):
                out.append("%s: %s%s." % (path, changed, "" if changed.startswith("whether ") else
                                                     ": the task changed the file outside its entries"))
        try:
            res = _versions(path, (("result", result_text),), names)
        except Refused as exc:
            return out + ["%s %s." % (path, exc)]
        for name in names:
            got[name].append(res[name][0])
        for name, keys in names.items():
            m, b, t, r = got[name]
            # What the result means is read again from its own text (r): the kind of literal is the base's (the frame text
            # alone does not tell `{}` a dict from an emptied set), the statement is the base's around the entries r has
            # (NAME and the brackets included), and its entries are exactly the base's others and the tip's held ones.
            changed = kind_changed(name, b, r, "base", "result", held=keys)
            if changed and not any(changed in x for x in out):
                out.append("%s: %s." % (path, changed))
            if r.S != b.render([x for _, x, _ in r.entries]):
                out.append("%s: %s is not opened, closed or laid out as the base has it." % (path, name))
            if r.unheld(keys) != b.unheld(keys):
                out.append("%s: an entry of %s the task does not hold is not the base's, byte for byte and in order." % (path, name))
            if r.held(keys) != t.held(keys):
                out.append("%s: the entries of %s the task holds are not the reviewed tip's." % (path, name))
            if m.held(keys) != b.held(keys):
                out.append("%s: the base changed, added or deleted an entry of %s the task holds." % (path, name))
            rk, bk = r.keys(), b.keys()
            both = [k for k in rk if k in bk]
            if both != [k for k in bk if k in rk]:
                out.append("%s: the entries of %s are not in the base's order." % (path, name))
            mset = set(m.keys())
            sorted_mode = m.is_sorted() and b.in_order()
            if sorted_mode and not r.in_order():
                bad = next(a for a, z in zip(rk, rk[1:]) if not a < z)
                out.append("%s: the keys of %s are in order in the merge base (three or more) and in the base, and not in "
                           "the result (%s is before %s)." % (path, name, bad, rk[rk.index(bad) + 1]))
            tk = t.keys()
            for idx, k in enumerate(tk):
                if k not in keys or k in mset or k not in rk or sorted_mode:
                    continue
                anchor = next((a for a in reversed(tk[:idx]) if a in mset and a in rk), None)
                after = bk[bk.index(anchor) + 1:] if anchor in bk else bk
                nxt = next((a for a in after if a in mset and a in rk), None)
                if (anchor is not None and rk.index(k) < rk.index(anchor)) or (nxt is not None and rk.index(k) > rk.index(nxt)):
                    out.append("%s: the new entry %s of %s is not where the tip puts it (after %s)." % (path, k, name, anchor or "the start"))
        tag = _rest_tag(mb_text, base_text, tip_text, result_text)
        rest = _merge_rest(_placeheld(mb_text, [v[0] for v in got.values()], tag),
                           _placeheld(base_text, [v[1] for v in got.values()], tag),
                           _placeheld(tip_text, [v[2] for v in got.values()], tag))
        if rest is None or rest != _placeheld(result_text, [v[3] for v in got.values()], tag):
            out.append("%s: outside the lists the task holds by entry, the file is not the merge of the base and the tip." % path)
        return out
    except Refused as exc:
        return ["%s %s." % (path, exc)]
    except Exception as exc:  # noqa: BLE001 - never a traceback, never a proof
        return ["%s could not be proved (%s: %s)." % (path, type(exc).__name__, exc)]


def file_item_specs(specs_file, path):
    """The specs the Paths give for one file (held_items checks them); Refused when a whole entry covers it."""
    folded, specs = fold(path), []
    with open(specs_file, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            p, tab, spec = line.partition("\t")
            if not line:
                continue
            if not tab:
                if p in (".", folded) or folded.startswith(p + "/"):
                    raise Refused("is held whole (%s), not only by entries: the gate joins only entries" % p)
                continue
            if p == folded:
                specs.append(spec)
    held_items(specs)
    return specs


def items_cmd(cmd, opts):
    path, repo = opts["path"], opts["repo"]
    try:
        specs = file_item_specs(opts["specs"], path)
    except Refused as exc:
        print("%s %s." % (path, exc))
        return 1
    mb, base, tip = (git_blob(repo, opts[k], path) for k in ("mb", "base", "tip"))
    if cmd == "itemjoin":
        text, why = item_join(path, mb, base, tip, specs)
        if why:
            print(why)
            return 1
        with open(opts["out"], "wb") as fh:
            fh.write(text.encode("utf-8", "surrogateescape"))
        return 0
    problems = item_proof(path, base, tip, blob_text(repo, opts["result"]), specs, mb_text=mb)
    for p in problems:
        print(p)
    return 1 if problems else 0


def item_check(path, old_text, new_text, own):
    """Sentences for every way the branch changes a list the task holds by entry outside its entries (UAK-223): the base's
    statement and the branch's, each with the task's entries taken out, are the same, byte for byte and in order."""
    groups = {}
    for spec in own:
        got = item_spec(spec)
        if got:
            groups.setdefault(got[0], {})[got[1]] = got[2]
    errs = []
    for name, keys in sorted(groups.items()):
        if name in own:
            continue  # the list is held whole too
        whole = show(path, name)
        o, why_o = items_of(path, old_text, name)
        n, why_n = items_of(path, new_text, name)
        if why_o or why_n:
            try:
                in_base = old_text is not None and name in top_statements(path, old_text)[0]
            except Exception:  # noqa: BLE001 - a base no reader reads has no list to hold whole either
                in_base = False
            fix = ("a human amends the Paths to the whole list (%s)" % whole if in_base else
                   "the base has no constant %s, so no list to hold whole either: a human amends the Paths" % name)
            errs.append("%s: in the %s, %s cannot be held by entry: %s; %s"
                        % (show(path, name + ":item:" + sorted(keys)[0]), "base" if why_o else "branch", name, why_o or why_n, fix))
            continue
        for key, new in sorted(keys.items()):
            if new and key in o.keys():
                errs.append("%s: the base has the entry %s already, so it is not new; a human amends the Paths to %s"
                            % (show(path, name + ":new:item:" + key), key, show(path, name + ":item:" + key)))
            elif not new and key not in o.keys():
                errs.append("%s: the base has no entry %s in %s" % (show(path, name + ":item:" + key), key, name))
        changed = kind_changed(name, o, n, "base", "branch")
        if changed:
            errs.append("%s: %s: that changes only with the whole list held (%s)" % (path, changed, whole))
        elif not o.same_frame(n):
            errs.append("%s: the branch changes %s outside its entries (the lines that open and close it, or how its "
                        "entries are laid out): that changes only with the whole list held (%s)" % (path, name, whole))
        a, b = o.unheld(keys), n.unheld(keys)
        if a != b:
            diff = [k for k, _ in a if (k, dict(a)[k]) not in b] + [k for k, _ in b if (k, dict(b)[k]) not in a]
            what = ("the entry %s" % diff[0]) if diff else "the order of its entries"
            errs.append("%s: the branch changes %s of %s, which is not an entry this task holds (it holds %s)"
                        % (path, what, name, ", ".join(sorted(keys))))
        else:
            moved = moved_held(o, n, keys)
            if moved:
                errs.append("%s: the branch moves the entry %s of %s: the gate keeps each entry of the base where the base "
                            "has it, so the move would not land; moving it needs the whole list held (%s)"
                            % (show(path, name + ":item:" + moved), moved, name, whole))
    return errs


# ---------------------------------------------------------------- command line

def written(repo, old, new, paths_file):
    """UAK-226: what a branch wrote between OLD and NEW, as the reserve its task keeps after the hand-in.

    regions.py written --repo DIR --old REV --new REV --paths FILE
        FILE: the task's Paths as normalize_paths prints them ("path" or "path<TAB>spec" a line). Prints the entries the
        task keeps, folded like Paths: a changed file it holds whole is "path"; inside a file with regions only the
        regions its changed lines fall in ("path<TAB>name": a function, Class.method, block:NAME, row:KEY), as the base
        and the branch versions number them; a changed line in no region (a blank one counts with the region next to
        it), an added, deleted or binary file, or a name Paths cannot spell keeps the whole file. Never more than Paths
        holds: a region of a file held by regions is kept as Paths names it. A changed file outside Paths is not kept.
        Exit 1 with one sentence when the branch cannot be read (a revision, a file that does not parse, markers that
        do not pair, a path Paths cannot spell): the task keeps its whole reserve."""
    fn_re = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$-]*(\.[A-Za-z_$][A-Za-z0-9_$-]*)*$")
    entries = []
    with open(paths_file, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if line:
                p, _, s = line.partition("\t")
                entries.append((p, s))

    def spellable(name):
        if name.startswith("block:"):
            return re.match(r"^[A-Za-z0-9_.$-]+$", name[6:]) is not None
        if name.startswith("row:"):
            return ROW_KEY.match(name[4:]) is not None
        return fn_re.match(name) is not None

    def names_overlap(x, y):
        ix, iy = item_spec(x), item_spec(y)  # UAK-223: entries by NAME and KEY; against anything else, NAME itself
        if ix and iy:
            return ix[:2] == iy[:2]
        x, y = ix[0] if ix else x, iy[0] if iy else y
        kx, nx = (x.split(":", 1) if re.match(r"^(block|new):", x) else ("", x))
        ky, ny = (y.split(":", 1) if re.match(r"^(block|new):", y) else ("", y))
        if kx == "block" or ky == "block":
            return nx == ny if kx == ky else True
        if kx == "new" and ky == "new":
            return nx == ny
        if nx.startswith("row:") or ny.startswith("row:"):
            return nx == ny
        return nx == ny or nx.startswith(ny + ".") or ny.startswith(nx + ".")

    def inner_of(regs, line):
        # UAK-222: a constant is a region too; the smallest span holding the line, regions and constants alike.
        best = innermost(regs, line)
        for name, spans in getattr(regs, "consts", {}).items():
            for s, e in spans:
                if s <= line <= e and (best is None or e - s < best[2] - best[1]):
                    best = (name, s, e)
        return best

    p = subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false", "diff", "--no-renames", "--name-only", "-z", old, new],
                       capture_output=True)
    if p.returncode != 0:
        raise Refused("cannot be compared: git diff %s %s failed" % (old[:12], new[:12]))
    keep = set()
    for real in sorted(n for n in p.stdout.decode("utf-8", "surrogateescape").split("\0") if n):
        folded = fold(real)
        mine = [(ep, es) for ep, es in entries if ep == "." or ep == folded or folded.startswith(ep + "/")]
        if not mine:
            continue
        segs = folded.split("/")
        if (any(c in folded for c in ",{}`*?\\") or folded != folded.strip() or re.search(r"\s\([^)]*\)$", folded)
                or any("[" in s and not re.match(r"^\[[^\]]*\]$", s) for s in segs) or any(ord(c) < 32 for c in folded)):
            raise Refused("%s cannot be written in Paths" % real)
        whole = any(not es or ep != folded for ep, es in mine)
        old_text, new_text = git_blob(repo, old, real), git_blob(repo, new, real)
        names = None  # None: the whole file
        if old_text is not None and new_text is not None and "\0" not in old_text + new_text:
            md = is_markdown(real)
            try:
                old_regs, _, old_lines = find_regions(real, old_text, md)
            except Refused as exc:
                raise Refused("%s in the base %s" % (real, exc))
            try:
                new_regs, _, new_lines = find_regions(real, new_text, md)
            except Refused as exc:
                raise Refused("%s in the branch %s" % (real, exc))
            names, blanks = set(), []
            for _, i1, i2, j1, j2 in opcodes(raw_lines(old_text), raw_lines(new_text)):
                for regs, lines, lo, hi in ((old_regs, old_lines, i1, i2), (new_regs, new_lines, j1, j2)):
                    for n in range(lo + 1, hi + 1):
                        inner = inner_of(regs, n)
                        if inner:
                            names.add(inner[0])
                            continue
                        text = lines[n - 1] if 0 < n <= len(lines) else ""
                        near = []
                        if not text.strip():
                            a, b = n - 1, n + 1
                            while a >= 1 and not lines[a - 1].strip():
                                a -= 1
                            while b <= len(lines) and not lines[b - 1].strip():
                                b += 1
                            near = [x for x in (inner_of(regs, a) if a >= 1 else None,
                                                inner_of(regs, b) if b <= len(lines) else None) if x]
                        if not near:
                            names = None
                            break
                        blanks.append(set(x[0] for x in near))
                    if names is None:
                        break
                if names is None:
                    break
            # A blank line goes with a region next to it that the branch changed; else with the regions next to it.
            for near in blanks if names is not None else ():
                if not near & names:
                    names.update(near)
            if names is not None and (not names or not all(spellable(x) for x in names)):
                names = None
        if whole:
            keep.update([(folded, "")] if names is None else [(folded, x) for x in names])
            continue
        specs = [es for _, es in mine]
        if names is None:
            keep.update((folded, s) for s in specs)
            continue
        for x in names:
            for s in specs:
                if names_overlap(x, s):
                    narrower = not re.match(r"^(block|new|row):", s) and not re.match(r"^(block|row):", x) and x.startswith(s + ".")
                    keep.add((folded, x if narrower else s))
    for path, spec in sorted(keep):
        if spec and (path, "") in keep:
            continue
        print(path + ("\t" + spec if spec else ""))
    return 0


def main(argv):
    # One sentence a line, LF only: on Windows Python writes CRLF, and the shell that reads the sentences (`head -n 4 |
    # tr '\n' ' '`) kept the CR, which cut the gate's reason after the first one (CI run 46182954444, windows (1)).
    try:
        sys.stdout.reconfigure(newline="\n")
    except (AttributeError, ValueError):
        pass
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
            name_as = opts.get("as", pos[0])
            regs, kind, _ = find_regions(name_as, text, True)
            # UAK-223: the constants of UAK-222 too, and a third field `items:KEY,KEY` for a list held by entry.
            consts = getattr(regs, "consts", {})
            spans = dict(consts)
            spans.update(regs)
            for name in sorted(spans, key=lambda n: (spans[n][0][0], n)):
                line = "%s\t%s" % (name, ",".join("%d-%d" % se for se in spans[name]))
                if name in consts and name not in regs:
                    it, _ = items_of(name_as, text, name, regs, kind)
                    if it:
                        line += "\titems:" + ",".join(it.keys())
                print(line)
            return 0
        if cmd == "plan" and {"repo", "rev", "specs"} <= set(opts):
            return plan(opts["repo"], opts["rev"], opts["specs"], opts.get("rev-name"))
        if cmd == "check" and {"repo", "old", "new", "files", "specs", "task"} <= set(opts):
            return check(opts["repo"], opts["old"], opts["new"], opts["files"], opts["specs"], opts["task"])
        if cmd == "reads" and {"repo", "old", "new", "specs", "merges"} <= set(opts):
            return reads(opts["repo"], opts["old"], opts["new"], opts["specs"], opts["merges"])
        if cmd == "suggest" and {"repo", "old", "new", "files", "specs"} <= set(opts):
            return suggest(opts["repo"], opts["old"], opts["new"], opts["files"], opts["specs"])
        if cmd == "written" and {"repo", "old", "new", "paths"} <= set(opts):
            try:
                return written(opts["repo"], opts["old"], opts["new"], opts["paths"])
            except Refused as exc:
                print("%s." % exc)
                return 1
        rows ={"repo", "mb", "base", "tip", "path", "specs"}
        if (cmd == "rowjoin" and rows | {"out"} <= set(opts)) or (cmd == "rowproof" and rows | {"result"} <= set(opts)):
            return rows_cmd(cmd, opts)
        if (cmd == "itemjoin" and rows | {"out"} <= set(opts)) or (cmd == "itemproof" and rows | {"result"} <= set(opts)):
            if "mb" in opts and cmd == "itemproof" and git_blob(opts["repo"], opts["mb"], opts["path"]) is None:
                print("%s is not in the merge base: refused." % opts["path"])
                return 1
            return items_cmd(cmd, opts)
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
