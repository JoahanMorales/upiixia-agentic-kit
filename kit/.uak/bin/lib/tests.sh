# Test integrity and test-first evidence: what `uak done` checks and `uak red` records. Bash 3.2, POSIX awk.
# Why (v5.10, test-first): agents optimize toward green. Stuck on red, an agent edits the assertion, adds a skip or
# deletes the test; a test written after the code passes by construction; a test that only checks "the mock was
# called" passes whatever the code does. A rule in prose is a suggestion, so each of these is a check here.
# The patterns reach awk through ENVIRON: -v would turn their backslashes into escape sequences.

# Test files. `uak loop` reads this same table (UAK-318: it had a shorter copy of its own). `Tests/` with a capital counts in every language, as `tests/` does (UAK-256: SwiftPM's folder; C#, PHP and Ruby
# projects that name it so gained it too). A file named *Tests.swift is Xcode's: case matters, Contests.swift is a source file.
# `APITest.swift`, `UITest.kt`, `IOTest.java`: an acronym (two or more capitals) before Test is a test (UAK-318); one capital is
# a type prefix, not an acronym: `ITest.java` is the interface Test (UAK-297), as `TTest` in Pascal. `Latest.swift` is a word.
TF_PROTECT='(^|/)(tests?|__tests__|spec|specs|e2e)/|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$|(^|/)Tests/|Tests\.swift$|([a-z0-9]|[A-Z][A-Z])Tests?\.(swift|java|kt)$|[a-z0-9]Spec\.(swift|kt)$'
# A test definition: pytest, jest/vitest/mocha, go, JUnit, Rust. Swift has its own set below: these four are read in every
# protected file that does not end in .swift, and only there.
TF_DEF='^[[:space:]]*(async[[:space:]]+)?def[[:space:]]+test|^[[:space:]]*(it|test|describe|context)(\.each[^(]*)?[[:space:]]*\(|^[[:space:]]*func[[:space:]]+Test|@(Test|ParameterizedTest)([^A-Za-z]|$)|#\[(tokio::)?test\]|^[[:space:]]*fn[[:space:]]+test_'
TF_ASSERT='assert|expect[[:space:]]*\(|\.should|t\.(Error|Errorf|Fatal|Fatalf|Fail)|require\.|XCTAssert|refute'
# Turning a test off without deleting it.
TF_SKIP='@pytest\.mark\.(skip|xfail)|pytest\.(skip|xfail|importorskip)[[:space:]]*\(|unittest\.skip|@skip|(^|[^A-Za-z0-9_])(it|test|describe|context)\.(skip|only|todo|fixme)[[:space:]]*\(|(^|[^A-Za-z0-9_.])x(it|test|describe)[[:space:]]*\(|t\.Skip|@Disabled|@Ignore|#\[ignore\]'
# Swift (UAK-256), read only in files ending in .swift. Why per language: a shared `func test` read a Go helper
# `func testServer() int` in a_test.go as a test, and its refactor was refused (review of 2026-12-03).
#   XCTest runs a method whose name starts with `test` and that takes no parameters: `func testX()` (async/throws after the
#   parentheses, modifiers and attributes before `func`). `func testHelper(_ x: Int)` is not one; a helper named
#   `testSomething()` with no parameters is, as XCTest itself would run it inside an XCTestCase: no class is parsed here.
#   Swift Testing: a line with the `@Test` attribute (after other attributes or alone), and a function line whose old-side
#   line above is such an attribute line (attribute-only lines between them are skipped): TF_SWIFT_UNDER is that attribute.
TF_SWIFT_UNDER='^[[:space:]]*(@[A-Za-z_]+(\([^)]*\))?[[:space:]]+)*@Test([^A-Za-z0-9_]|$)'
#   Quick (UAK-297): `describe("…")`, `context("…")` and `it("…")` at the start of a line.
TF_SWIFT_DEF="$TF_SWIFT_UNDER"'|^[[:space:]]*(describe|context|it)[[:space:]]*\(|^[[:space:]]*([@A-Za-z_]+(\([^)]*\))?[[:space:]]+)*func[[:space:]]+test[A-Za-z0-9_]*[[:space:]]*\([[:space:]]*\)'
# Assertions: XCTest (swift-corelibs-xctest XCTAssert.swift: XCTAssert*, XCTFail, XCTUnwrap), Swift Testing (#expect,
# #require, Issue.record) and Nimble's `expect(…)` and `expect { … }` (which also reads `#expect(`).
TF_SWIFT_ASSERT='XCTAssert[A-Za-z]*[[:space:]]*\(|XCTFail[[:space:]]*\(|XCTUnwrap[[:space:]]*\(|(^|[^A-Za-z0-9_])expect[[:space:]]*[({]|#require[[:space:]]*\(|Issue\.record[[:space:]]*\('
# Skips: XCTest's XCTSkip/XCTSkipIf/XCTSkipUnless (XCTSkip.swift) and XCTExpectFailure (Apple's XCTest, an xfail), Swift
# Testing's condition traits `.disabled(…)`/`.enabled(if: …)` and their trailing-closure forms (ConditionTrait.swift), and
# withKnownIssue (an xfail), Quick's xit/xdescribe/xcontext/pending and focus fit/fdescribe/fcontext. SwiftUI's `.disabled(…)` modifier on an added line of a test file reads as a skip too.
TF_SWIFT_SKIP='XCTSkip(If|Unless)?[[:space:]]*\(|XCTExpectFailure[[:space:]]*\(|\.(disabled|enabled)[[:space:]]*[({]|withKnownIssue[[:space:]]*[({]|^[[:space:]]*(xit|xdescribe|xcontext|fit|fdescribe|fcontext|pending)[[:space:]]*\('
# Taking tests out of the run from the runner's config.
TF_DESELECT='--deselect|--ignore[= ]|testPathIgnorePatterns|modulePathIgnorePatterns|testIgnore|norecursedirs|collect_ignore|exclude[[:space:]]*[:=].*(test|spec)'
TF_CONFIG='(^|/)(pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|conftest\.py|package\.json|(jest|vitest|playwright|vite)\.config\.[a-z]+)$'
TF_MOCKCALL='assert_called|assert_any_call|assert_has_calls|toHaveBeenCalled|toBeCalled|verify[[:space:]]*\(|\.called[[:space:]]*(==|is)'
# A red that says nothing about behavior: the file, the module or the tests are missing, or the code does not parse.
# A log has no language, so Swift's lines need Swift's shape (UAK-256): the compiler's `File.swift:L:C: error:` (swift
# test/NameLookup/accessibility.swift: `:L:10: error: cannot find 'z' in scope`; XCTest's failure line has no column),
# SwiftPM's `error: Build failed` (SwiftBuildSystem.swift) and `error: no tests found; …` (SwiftTestCommand.swift),
# xcodebuild's `** BUILD FAILED **` / `** TEST BUILD FAILED **` (not open source: Apple's documented output), and XCTest's
# `Executed 0 tests, with` (PrintObserver.swift): nothing ran.
TF_WRONG_RED='ModuleNotFoundError|ImportError|Cannot find module|Module not found|No such file or directory|command not found|SyntaxError|IndentationError|collected 0 items|no tests ran|No tests found|No test files found|ERROR: file or directory not found|is not recognized as|Failed to resolve import|undefined: |cannot find package|error\[E04(25|32|33)\]|NameError|ReferenceError: [A-Za-z_]+ is not defined|\.swift:[0-9]+:[0-9]+: error: |^error: Build failed|^error: no tests found; create a target in the '"'"'Tests'"'"' directory|\*\* (TEST )?BUILD FAILED \*\*|Executed 0 tests, with'
# A red on an assertion: the behavior is wrong, which is what a new test must show.
# Not a bare "expected": Python's SyntaxError says "expected ':'". Not a bare XCTAssert: the compiler echoes the source line
# it choked on in a build error. XCTest (PrintObserver.swift, XCTAssert.swift): `XCTAssertEqual failed`, `XCTUnwrap failed`,
# `Test Case 'NAME' failed (`. Swift Testing (Event.HumanReadableOutputRecorder.swift, Issue.swift): `Test NAME recorded an
# issue … : KIND`, KIND one of Expectation failed, Issue recorded, Caught error:, Time limit was exceeded (not a warning,
# not a known issue: those say "recorded a warning" / "recorded a known issue").
TF_RIGHT_RED='AssertionError|assert .*(==|!=| in | is )|Expected:|expected:|Expected value|Received:|to equal|--- FAIL:|AssertionFailedError|assertion failed|FAILED [^ ]+::|XCT(Assert[A-Za-z]*|Unwrap) failed|Test Case '"'"'[^'"'"']+'"'"' failed \(|(Test|Suite) .+ recorded an issue.*: (Expectation failed|Issue recorded|Caught error:|Time limit was exceeded)'

# Findings of a branch against its base, one per line: "FAIL text" or "WARN text".
#   tf_findings WORKTREE RANGE TMPDIR [DIFFS]      (RANGE: origin/main...TIP)
tf_findings() {
  # No line is an answer only when the reading came to its end (UAK-489): then TMPDIR/tf-read holds the number of test
  # files read. A git, grep, awk or temporary file that failed: status 1, and on stderr "UNREAD: what failed" for each.
  # Names come with -z, as they are. One with a control character is shown as the shell writes it, so a finding is one line.
  # With DIFFS nothing is judged: the diff of each test file the branch adds or changes goes there (tf_missing_names).
  # Findings are written by the shell, in one way: a finding that cannot be written (a full disk) is a failure too.
  local wt=$1 range=$2 tmp=$3 diffs=${4:-} st= f= def= as= sk= under= ctx= show= flat= kind= tool= bad= count=0 nl=$'\n' one=$'\002'
  local found= text= line= ids= id= hunk= bin= seen=
  # Plain text, whatever the configuration, the attributes or an external diff tool say (color.ui=always hid every line).
  local plain="--no-color --no-ext-diff --no-textconv --no-renames --ignore-submodules=none --submodule=short"
  rm -f "$tmp/tf-read" 2>/dev/null && [ ! -e "$tmp/tf-read" ] || { printf 'UNREAD: %s cannot be removed\n' "$tmp/tf-read" >&2; return 1; }
  git -C "$wt" -c core.quotePath=false diff $plain --name-status -z "$range" 2>/dev/null > "$tmp/tf-ns" ||
    { printf 'UNREAD: git could not list the files changed in %s\n' "$range" >&2; return 1; }
  while IFS= read -r -d '' st; do
    IFS= read -r -d '' f && [ -n "$f" ] || { printf 'UNREAD: the list of git ends in the middle\n' >&2; bad=1; break; }
    show=$f flat=${f//$nl/$one}  # grep reads lines: the name is one
    case "$f" in *[[:cntrl:]]*) show=$(printf '%q' "$f");; esac
    kind=other
    printf '%s\n' "$flat" | grep -Eq "$TF_PROTECT" && kind=test || case $? in
      1) printf '%s\n' "$flat" | grep -Eq "$TF_CONFIG" && kind=config || case $? in 1) ;; *) kind=unread;; esac;;
      *) kind=unread;;
    esac
    case "$kind" in
      unread) printf 'UNREAD: grep failed on the name %s\n' "$show" >&2; bad=1; continue;;
      other) continue;;
      config) [ -z "$diffs" ] || continue; ctx=-U0;;
      test) case "$f" in *.swift) ctx=-U3;; *) ctx=-U0;; esac
        case "$st" in
          D) count=$((count + 1)); [ -z "$diffs" ] || continue
            printf 'FAIL %s: an existing test file was deleted\n' "$show" || { printf 'UNREAD: a finding on %s could not be written\n' "$show" >&2; bad=1; }
            continue;;
          A|M|T) ;;  # T: a file that became a link: its lines are gone
          *) printf 'UNREAD: git gave the status %s to %s\n' "$st" "$show" >&2; bad=1; continue;;
        esac;;
    esac
    # The diff of the file. One with no hunk is of an empty file, of one that is binary by its content (a NUL in its first
    # 8000 bytes, as Git tells it: it has no lines), or of one an attribute or a setting calls binary: that one is read as text.
    tool=git
    for text in '' --text; do
      [ -n "$text" ] || [ "$st" != T ] || continue
      GIT_DIFF_OPTS= git -C "$wt" --literal-pathspecs -c core.quotePath=false -c diff.suppressBlankEmpty=false diff $plain \
        --inter-hunk-context=0 --full-index $text "$ctx" "$range" -- "$f" 2>/dev/null > "$tmp/tf-diff" || { tool=; break; }
      ids= hunk= bin= seen=
      while IFS= read -r line; do
        case "$line" in
          "diff --git "*) seen=1;;
          "index "*) line=${line#index }; line=${line%% *}; ids="$ids ${line%%..*} ${line#*..}";;
          "@@ "*) hunk=1; break;;
        esac
      done < "$tmp/tf-diff" && [ -n "$seen" ] || { tool=; break; }
      [ -z "$hunk" ] && [ -z "$text" ] && [ -n "$ids" ] || break
      for id in $ids; do
        case "$id" in *[!0]*) ;; *) continue;; esac
        git -C "$wt" cat-file blob "$id" 2>/dev/null > "$tmp/tf-blob" || { tool=; break 2; }
        head -c 8000 < "$tmp/tf-blob" > "$tmp/tf-head" 2>/dev/null || { tool=; kind=head; break 2; }
        ! IFS= read -r -d '' line < "$tmp/tf-head" || bin=1
      done
      [ -z "$bin" ] || break
    done
    if [ -z "$tool" ]; then
      [ "$kind" = head ] && tool=head || tool=git
    elif [ -n "$diffs" ]; then
      cat "$tmp/tf-diff" >> "$diffs" && { count=$((count + 1)); continue; }
      tool=cat
    elif [ "$kind" = test ]; then
      # A language's patterns in that language's files: Swift's in .swift, the shared set (unchanged) everywhere else. Swift
      # reads 3 lines of context to see an `@Test` above a function line; every other file keeps -U0 and no context rule.
      case "$f" in
        *.swift) def=$TF_SWIFT_DEF as=$TF_SWIFT_ASSERT sk=$TF_SWIFT_SKIP under=$TF_SWIFT_UNDER;;
        *) def=$TF_DEF as=$TF_ASSERT sk=$TF_SKIP under='';;
      esac
      # LC_ALL=C: every awk counts and matches BYTES. The awk of macOS cuts by bytes and matches by characters in a UTF-8
      # locale: one byte of a character given to a match ended it there (run 50994234986), and a reader that ends says
      # nothing of the file. So a reader that ends with an error is itself a finding.
      tool=awk
      found=$(LC_ALL=C TF_F=$f TF_SHOW=$show TF_NEW=$st TF_DEF=$def TF_ASSERT=$as TF_SKIP=$sk TF_UNDER=$under TF_MOCKCALL=$TF_MOCKCALL awk '
          # At most 90 bytes of t, cut between two characters of UTF-8: the byte after the cut is not a continuation byte.
          function cut(t,   k, c) { k = 90; while (k > 86 && (c = substr(t, k + 1, 1)) >= "\200" && c < "\300") k--; return substr(t, 1, k) }
          # Without the blanks at both ends; those at the end are looked for in what is shown (a long run of blanks inside
          # the line cost its square).
          function trim(t,   c) { sub(/^[[:space:]]+/, "", t); c = cut(t); if (substr(t, length(c) + 1) !~ /[^[:space:]]/) sub(/[[:space:]]+$/, "", c); return c }
          BEGIN { def = ENVIRON["TF_DEF"]; as = ENVIRON["TF_ASSERT"]; sk = ENVIRON["TF_SKIP"]; mc = ENVIRON["TF_MOCKCALL"]; un = ENVIRON["TF_UNDER"]
                  nw = (ENVIRON["TF_NEW"] == "A"); if (nw) language(ENVIRON["TF_F"]) }
          # A file the branch adds: a match wholly inside a string opened and closed on its line is data (a table of a test
          # of skips), any other is a skip. code(line) gives the line without the text of such strings. It only EXEMPTS: where
          # it is not sure (a shape it does not follow, a string or a comment still open at the end, a file over one
          # of the three bounds), the whole file reads as an edited one (whole), the lines above included.
          # THE BOUNDS, in any language: a line of 2,000 bytes (a pattern may cost the square of a line), and for the added
          # lines of one file 100,000 lines (each has a fixed cost) and 1,000,000 bytes, ends of line counted. No reader runs on
          # a file over one of them. With them a file of up to 2 MB costs at most 5 s of CPU (measured: 2.2 s, mawk, on an
          # ARM board). They are for each file: 20 new files at the bound cost 20 times that (45 s there). There is no bound on
          # their number, nor on main, which bounds nothing but reads such a file in 0.1 s.
          # A string that is RUN is not data (first review of UAK-400). runf: something that runs a string in the language of the file
          # or in a shell; the string may come from another line, so the whole file reads as on main. runl: a
          # word that may start a process (it cannot skip the test that starts it); that line reads whole.
          # The run words are WORDS (second review: `(exec)(s)`, `run = exec`, `window.Function(s)` were not seen as calls):
          # runw, one of them anywhere in the file outside a string and outside a comment (wd: what code() read of a line
          # without either), whatever stands before or after it, and the whole file reads as an edited one. The list is
          # closed (amend of 2026-12-22). OUT OF REACH by decision: a real skip hidden behind any other way to run a
          # string (a pipe into an interpreter, a file that is generated and then run, a name not in the list, a helper of
          # another module, a name built from pieces for getattr) is not found, as other shapes are not found on main.
          function language(f) {
            lg = f; sub(/.*\./, "", lg); re = op = runf = runl = ""; jsx = 0
            # A simple interpolated expression: no brace, comment or regular expression in it, its strings whole.
            str = "|\047[^{}()\047\"\\\\]*\047|\"[^{}()\047\"\\\\]*\""
            brace = "[{]([^{}\047\"`#/]" str ")*[}]"; paren = "[(]([^()\047\"`#/]" str ")*[)]"
            if (lg ~ /^[cm]?[jt]sx?$/) {
              # .ts, .mts and .cts have no JSX: there "<" opens type arguments, whose strings are strings.
              jsx = (lg !~ /^[cm]?ts$/); lg = "js"; far = jsx ? "`|/[*]|<" : "`|/[*]|<[A-Za-z>/!]"; re = "[$]" brace; op = "[$][{]"
              # A name may be spelled with an escape (\u0065val is eval): a backslash-u in code turns the file.
              runw = "(^|[^A-Za-z0-9_$])(eval|Function|_compile|vm|Reflect)([^A-Za-z0-9_$]|$)"
              runf = "[.]constructor|runIn(This|New)?Context|\\\\u"
              runl = "child_process|exec|spawn|fork"
            }
            else if (lg == "py") {
              far = "\"\"\"|\047\047\047"; re = "[{]([^{}\047\"`#]" str ")*[}]"; op = "[{}]"
              # `re.compile` holds a listed word too: such a file reads as an edited one (the price of a rule of words).
              runw = "(^|[^A-Za-z0-9_])(exec|eval|compile|__import__|importlib|runsource|runcode|cProfile|profile|pdb|timeit|builtins|__builtins__)([^A-Za-z0-9_]|$)"
              runf = "runpy"
              runl = "subprocess|Popen|pexpect|(^|[^A-Za-z0-9_])os[.](system|popen|exec|spawn)"
            }
            else if (lg == "swift") {
              far = "\"\"\"|/[*]"; re = "\\\\" paren; op = "\\\\[(]"
              runf = "JSContext|evaluate(Java)?Script|NSExpression"; runl = "Process|NSTask|posix_spawn|(^|[^A-Za-z0-9_])system[[:space:]]*[(]"
            }
            else if (lg == "kt" || lg == "java") {
              far = "\"\"\"|/[*]"; if (lg == "kt") { re = "[$]" brace; op = "[$][{]" }
              runf = "ScriptEngine|GroovyShell|JShell|[.]eval(uate)?[[:space:]]*[(]"; runl = "Runtime|ProcessBuilder|[.]exec[[:space:]]*[(]"
            }
            else if (lg == "go") { far = "`|/[*]"; runl = "exec[.]Command|StartProcess|syscall[.]Exec" }
            else if (lg ~ /^(sh|bash|bats|zsh)$/) {
              lg = "sh"; far = "[\047\"`]|<<"; re = "[$]" paren "|[$]" brace; op = "[$][({]|`"
              runf = "(^|[^A-Za-z0-9_.-])eval([[:space:]\\\\$<>]|$)"
            }
            else whole = 1
            if (re != "") re = "^(" re ")"
            mk = (lg == "sh") ? "[\047\"`#<\\\\$]" : "[\047\"`/#<\\\\]"  # where code() stops
          }
          # A Python coding line (PEP 263; Python reads it in the first two lines) that names anything but UTF-8, ASCII
          # or Latin-1: the bytes of a string may end elsewhere than this reader thinks (in UTF-7 "+ACI-" is a quote).
          function coding(t) {
            if (t !~ /^[ \t\f]*#/ || !match(t, /coding[:=][ \t]*[-_.A-Za-z0-9]*/)) return 0
            t = tolower(substr(t, RSTART, RLENGTH)); sub(/^coding[:=][ \t]*/, "", t); gsub(/[-_]/, "", t)
            return t !~ /^(utf8|ascii|usascii|latin1|iso88591)$/
          }
          # 2: the line (c: its code, raw: as written, wd: its code without comments) runs a string or may, 1: it starts a
          # process, 0: neither.
          function runs(c, raw,   t, w, seen) {
            if (runf != "" && wd ~ runf) return 2
            if (runw != "" && wd ~ runw) return 2
            if (lg == "py") {
              # Python folds characters outside ASCII in a name (a fullwidth "e" is "e"): one of them in code may spell a run word.
              if (wd ~ /[^ -~\t]/) return 2
            }
            if (lg == "js" && wd ~ /set(Timeout|Interval)/) {
              # A timer runs a string it is given. Not a run: the call whose first argument is a function written there
              # (`function`, or an arrow after a name or after parentheses that hold none); any other use of the word is.
              t = wd; gsub(/set(Timeout|Interval)[[:space:]]*[(][[:space:]]*((async[[:space:]]+)?function([^A-Za-z0-9_$]|$)|(async[[:space:]]*)?[(][^()]*[)][[:space:]]*=>|(async[[:space:]]+)?[A-Za-z_$][A-Za-z0-9_$]*[[:space:]]*=>)/, " ", t)
              if (t ~ /(^|[^A-Za-z0-9_$])set(Timeout|Interval)([^A-Za-z0-9_$]|$)/) return 2
            }
            if (lg == "js" && c ~ /import[[:space:]]*[(]/) {
              # import() of anything but one plain string, or of a data: address, loads code this reader does not see.
              t = c; gsub(/import[[:space:]]*[(][[:space:]]*["\047][[:space:]]*["\047][[:space:]]*[)]/, "", t)
              if (t ~ /import[[:space:]]*[(]/ || raw ~ /data:/) return 2
            }
            if (lg == "sh") {
              # -c, -e and -p (alone or last in a group: -lc, -ne, -pe), --eval and --print hand a string to an interpreter
              # (bash -c, python3 -c, node -e, node -p, "$PY" -c), with a blank after the flag or glued to the quote, the
              # variable, the "=", the redirection, the backtick or the backslash that follows, unless the command
              # that takes the flag is one of the plain tools below. A flag that a line continuation cuts may be any of them.
              # `set` is plain with options alone, 200 bytes of them at most (they are read again at each flag): its operands
              # are a command once "$@" runs them. A comment is read here too (`# python3 -c x` turns the file: the safe side).
              # Out of reach: a run word or flag written with quotes ("eval"), a word cut by a line continuation, perl -E,
              # bash -ceu and bash -cx (a group whose "c" is not the last letter).
              t = c; seen = ""
              while (match(t, /(^|[[:space:]])((-[A-Za-z0-9]*[cep]|--eval|--print)([[:space:]\047"$=<>`\\]|$)|--?[A-Za-z0-9]*\\$)/)) {
                w = seen substr(t, 1, RSTART - 1); seen = seen substr(t, 1, RSTART + RLENGTH - 2); t = substr(t, RSTART + RLENGTH - 1)
                sub(/.*[;&|(){}`]/, "", w); sub(/^[[:space:]]*((if|then|else|elif|while|until|do|!)[[:space:]]+)*/, "", w)
                if (w !~ /^(grep|egrep|fgrep|sed|wc|head|tail|cut|tr|sort|uniq|test|[[]|[[][[]|cmp|ls|echo|printf|mkdir|cp|read)([[:space:]]|$)/ &&
                    (length(w) > 200 || w !~ /^set([[:space:]]+[-+]([A-Za-z]*o[[:space:]]+[a-z]+|[A-Za-z]+))*[[:space:]]*$/)) return 2
              }
            }
            # A doctest runs what follows the prompt in a docstring.
            if (lg == "py" && raw ~ />>>/) return 1
            return (runl != "" && c ~ runl) ? 1 : 0
          }
          # In JSX-capable files: is the "<" after t an operator for certain? Only after "]" or a name that is no keyword.
          # It looks at the last 64 bytes read of the line (o), not at all of it at every "<": a name that fills them, or
          # blanks that do, cannot be told from a keyword.
          function operand(o,   t) {
            t = substr(o, length(o) - 63); sub(/[ \t]+$/, "", t)
            if (t ~ /[]]$/) return 1
            if (!match(t, /[A-Za-z0-9_$]+$/) || (RSTART == 1 && length(o) > 64)) return 0
            return substr(t, RSTART) !~ /^(await|break|case|catch|class|const|continue|debugger|default|delete|do|else|enum|export|extends|false|finally|for|function|if|import|in|instanceof|new|null|return|super|switch|this|throw|true|try|typeof|var|void|while|with|yield|let|static|implements|interface|package|private|protected|public|as|async|from|get|of|set|type|satisfies|keyof|is|asserts|infer|readonly|declare|abstract|namespace|module)$/
          }
          # The code a string interpolates, left to right. In Python doubled braces are text OUTSIDE an expression; inside one
          # they are two braces. An opener (op) that does not begin a simple expression (re) cannot be placed: whole.
          function inner(b,   e) {
            e = ""
            while (mark && match(b, op)) {
              b = substr(b, RSTART)
              if (lg == "py" && b ~ /^([{][{]|[}][}])/) { b = substr(b, 3); continue }
              if (!match(b, re)) { whole = 1; break }
              e = e " " substr(b, 1, RLENGTH); b = substr(b, RLENGTH + 1)
            }
            return e
          }
          # Where the open string (q) ends in t, 0 if not there; cont = 1 when t ends in an escape.
          function ending(t,   i, b, o) {
            o = cont = 0
            while (1) {
              i = index(t, q); b = esc ? index(t, "\\") : 0
              if (!b || (i && i < b)) return i ? o + i : 0
              if (b == length(t)) { cont = 1; return 0 }
              o += b + 1; t = substr(t, b + 2)
            }
          }
          # The rest of a line that is read as code (after a "/", a name in backticks), unless something in it may stay open.
          function rest(t) { if (t ~ far || t ~ /\\$/ || (op != "" && t ~ op)) whole = 1; return t }
          # Shell: is the "#" that begins s, after o (its last byte: z), a comment? 1 yes, 0 no: a part of a word. Text without a quote or a
          # here-document changes nothing. With one it must stand at the start of the line or after a blank, and not where
          # a "#" may be text: in arithmetic, in a pattern of ( ).
          function comment(o, s, z) {
            if (z !~ /^[[:space:];(&|)<>]?$/) return 0
            if (s ~ far && (z !~ /^[[:space:]]?$/ || o ~ /[(][(]|[@?*+!][(]|=~/)) whole = 1
            return 1
          }
          # wd: the same line without its comments and without the text of any string, for the run words. It is out from
          # byte w0 on, taken at each place where the two part, not built byte by byte.
          function code(s,   out, c, p, b, e, last, here, w0) {
            sub(/\r$/, "", s); out = wd = ""; here = 0; w0 = 1
            if (s ~ /\r/ || (lg == "java" && s ~ /\\u/)) whole = 1
            # JavaScript ends a line at U+2028 and U+2029 too, and reads HTML comment marks.
            if (lg == "js" && (index(s, "\342\200\250") || index(s, "\342\200\251") || index(s, "<!--") || s ~ /^(.*[*]\/)?[[:space:]]*-->/)) whole = 1
            # Shell: a line continuation in the middle of a word (glue) joins it to the next line: a "#" there is no comment and
            # a quote may belong to the "$" before it; one after "$" or "<" may cut a mark in two.
            if (lg == "sh" && ((glue && s ~ /^[#\047"]/) || s ~ /[$<]\\$/)) whole = 1
            glue = 0
            while (!whole) {
              if (q == "*/") {
                # Comments nest in Kotlin and Swift: a "/*" before the end, or one that shares its "*" with it ("/*/").
                p = index(s, q); b = index(s, "/*")
                if (lg != "js" && b && (!p || b < p)) break
                b = p ? substr(s, 1, p - 1) : s
                if (!p) return out s
                out = out b q; w0 = length(out) + 1; s = substr(s, p + 2); q = ""; continue
              }
              if (q != "") {
                p = ending(s); b = p ? substr(s, 1, p - 1) : s; e = inner(b)
                if (whole || (!p && !many && !cont)) break
                wd = wd substr(out, w0) e
                if (!p) return out s
                s = substr(s, p + length(q))
                if (length(q) == 3 && substr(s, 1, 1) == substr(q, 1, 1)) break
                if (here) b = e
                out = out b q; wd = wd q; w0 = length(out) + 1; q = ""; continue
              }
              if (!match(s, mk)) { wd = wd substr(out, w0) s; return out s }
              if (RSTART > 1) { out = out substr(s, 1, RSTART - 1); s = substr(s, RSTART) }
              c = substr(s, 1, 1); last = substr(out, length(out)); mark = many = 0; esc = 1; here = 1
              if (c == "#" && (lg == "py" || (lg == "sh" && comment(out, s, last)))) { wd = wd substr(out, w0); return out s }
              if (c == "#" && lg == "swift") {
                # A run of "#" is read once and passed over whole: asked again at each of them, it cost its square.
                match(s, /^#+/); if (substr(s, RLENGTH + 1, 1) ~ /["\/]/) break
                out = out substr(s, 1, RLENGTH); s = substr(s, RLENGTH + 1); continue
              }
              if (c == "/" && lg != "py" && lg != "sh") {
                if (s ~ /^\/\//) { wd = wd substr(out, w0); return out s }
                if (s ~ /^\/[*]/) { wd = wd substr(out, w0) " "; out = out "/*"; s = substr(s, 3); q = "*/"; continue }
                if (lg == "js" || lg == "swift") { wd = wd substr(out, w0) s; return out rest(s) }
              }
              if (c == "<" && lg == "sh" && s ~ /^<</) break
              if (c == "<" && lg == "js" && jsx) {
                # JSX text is not code and its apostrophes are not quotes: "<" may open an element after anything, with
                # or without a space, so the reading goes on only where "<" is an operator for certain.
                p = substr(s, 2, 1)
                if (p == "=" || p == "<") { out = out c p; s = substr(s, 3); continue }
                if (p !~ /[0-9(+.~\047"`[-]/ && !(p ~ /[ \t]/ && operand(out))) break
                out = out c; s = substr(s, 2); continue
              }
              if (c == "<" && lg == "js" && s ~ /^<[A-Za-z>\/!]/ && (last !~ /[A-Za-z0-9_$]/ || substr(out, length(out) - 7) ~ /(^|[^A-Za-z0-9_$])(return|default|case|yield|await|else|do|in|of)$/)) break
              if (c == "$" && lg == "sh" && s ~ /^[$][{]/) {
                # An expansion that holds no quote, and no "#" after a blank, is passed over whole.
                if (!match(s, /^[$][{]([^{}\047"`\\#]*|[^{}\047"`\\[:space:]]*)[}]/)) break
                out = out substr(s, 1, RLENGTH); s = substr(s, RLENGTH + 1); continue
              }
              if (c == "\\" && lg == "sh") {
                if (substr(s, 3, 1) == "#") break
                if (length(s) == 1) glue = (last !~ /[[:space:]]/)
                out = out substr(s, 1, 2); s = substr(s, 3); continue
              }
              if (c == "`" && lg == "sh") break
              if (c == "`" && (lg == "kt" || lg == "swift")) { wd = wd substr(out, w0) s; return out rest(s) }
              if (c == "\047" && (lg == "swift" || (lg == "sh" && last == "$"))) break
              if (c !~ /[\047"`]/ || (c == "`" && lg != "js" && lg != "go")) { out = out c; s = substr(s, 2); continue }
              q = c
              if (lg != "js" && lg != "go" && lg != "sh" && (c == "\"" || lg == "py") && substr(s, 1, 3) == (c c c)) { q = c c c; many = 1 }
              if (c == "`" || lg == "sh") many = 1
              if ((c == "`" && lg == "go") || (c == "\047" && lg == "sh") || (many && lg == "kt")) esc = 0
              mark = (re != "" && (lg == "py" ? substr(out, length(out) - 1) ~ /[fFtT][rR]?$/ : (lg == "js" ? c == "`" : c == "\"")))
              out = out q; s = substr(s, length(q) + 1)
            }
            whole = 1
          }
          nw && /^@@/ { body = 1 }
          !(nw && body) && /^(\+\+\+|---) / { next }
          # Swift only (un set): the old side, context and removed lines in order, tells whether a function line sits under
          # an @Test attribute; a hunk starts with nothing above.
          un != "" && /^@@/ { above = 0; next }
          un != "" && /^ / { s = substr($0, 2); above = (s ~ un) ? 1 : ((above && s ~ /^[[:space:]]*@/) ? 1 : 0); next }
          un != "" && /^-/ { s = substr($0, 2); n = s; gsub(/[[:space:]]+/, "", n)
                  if (s ~ def || s ~ as || (above && s ~ /(^|[[:space:]])func[[:space:]]/)) { nr++; rem[nr] = n; txt[nr] = s }
                  above = (s ~ un) ? 1 : ((above && s ~ /^[[:space:]]*@/) ? 1 : 0); next }
          /^-/ { s = substr($0, 2); n = s; gsub(/[[:space:]]+/, "", n); if (s ~ def || s ~ as) { nr++; rem[nr] = n; txt[nr] = s }; next }
          /^\+/ { s = substr($0, 2)
                  if (nw) {
                    # No line of a new file is removed (add), and nothing is kept once the file has turned but its first match.
                    nb += length(s) + 1
                    if (length(s) > 2000 || ++nl > 100000 || nb > 1000000) whole = 1
                    if (!whole) line[nl] = s
                    if (s ~ sk) { nk = nl; if (hit == "") hit = s }
                  } else { n = s; gsub(/[[:space:]]+/, "", n); add[n] = 1; if (s ~ sk && skip == "") skip = s }
                  if (s ~ as) { na++; if (s ~ mc) nm++ }
                  next }
          END {
            f = ENVIRON["TF_SHOW"]
            for (i = 1; nk && !whole && i <= nl; i++) {
              cv[i] = code(line[i]); n = whole ? 2 : runs(cv[i], line[i])
              if (n == 2 || (lg == "py" && i <= 2 && coding(line[i]))) whole = 1
              if (n) cv[i] = line[i]
            }
            if (q != "") whole = 1
            if (whole) skip = hit
            for (i = 1; !whole && i <= nk && skip == ""; i++) if (cv[i] ~ sk) skip = line[i]
            # A line moved or re-indented is the same line; one edited or gone is an existing check changed.
            for (i = 1; i <= nr; i++) if (!(rem[i] in add)) { lost++; if (first == "") first = txt[i] }
            if (lost) printf "FAIL %s: %d existing test or assertion line(s) changed or removed (%s)\n", f, lost, trim(first)
            if (skip != "") printf "FAIL %s: a skip, only or todo was added (%s)\n", f, trim(skip)
            if (nm >= 2 && nm == na) printf "WARN %s: its new assertions only check that mocks were called; a Fake with state fails for the right reason (skill test-first)\n", f
          }' < "$tmp/tf-diff") && count=$((count + 1)) && tool=
    else
      tool=awk
      found=$(LC_ALL=C TF_F=$show TF_DESELECT=$TF_DESELECT awk 'BEGIN { d = ENVIRON["TF_DESELECT"] }
          function cut(t,   k, c) { k = 90; while (k > 86 && (c = substr(t, k + 1, 1)) >= "\200" && c < "\300") k--; return substr(t, 1, k) }
          /^\+\+\+ / { next }
          # The first such line only; the input is read to its end, so that git never writes to a closed pipe.
          /^\+/ && !found && substr($0, 2) ~ d { s = substr($0, 2); gsub(/^[[:space:]]+/, "", s); found = 1; printf "FAIL %s: tests taken out of the run (%s)\n", ENVIRON["TF_F"], cut(s) }' < "$tmp/tf-diff") && tool=
    fi
    if [ -n "$tool" ]; then
      printf 'UNREAD: %s failed on %s\n' "$tool" "$show" >&2; bad=1
      [ "$kind" = config ] && found="this file" || found="this test file"
      found="FAIL $show: $found could not be read (its reader ended with an error), so nothing in it was checked"
    fi
    [ -z "$found" ] || [ -n "$diffs" ] || printf '%s\n' "$found" || { printf 'UNREAD: a finding on %s could not be written\n' "$show" >&2; bad=1; }
  done < "$tmp/tf-ns" || { printf 'UNREAD: the list of git could not be read back\n' >&2; bad=1; }
  [ -z "$st" ] || [ -n "$bad" ] || { printf 'UNREAD: the list of git ends in the middle\n' >&2; bad=1; }
  printf '%s\n' "$count" > "$tmp/tf-read" || { printf 'UNREAD: %s cannot be written\n' "$tmp/tf-read" >&2; bad=1; }
  [ -z "$bad" ]
}

# The names a task's `Tests:` line lists that no added line of a test file contains. Names compare as words:
# "places order when stock is enough" matches places_order_when_stock_is_enough and placesOrderWhenStockIsEnough.
#   tf_missing_names WORKTREE RANGE "name, name; name" [TMPDIR]
tf_missing_names() {
  # Status 1, no name and "UNREAD: what failed" on stderr when the files could not be listed or read (UAK-489).
  # TF_KNOWN: the answer test_gate already has from its judged call.
  if [ -z "${4:-}" ] && [ -n "${TF_KNOWN+x}" ]; then [ -z "$TF_KNOWN" ] || printf '%s\n' "$TF_KNOWN"; return 0; fi
  local wt=$1 range=$2 names=$3 tmp=${4:-} own= none= bad= out=
  [ -n "$tmp" ] || { tmp=$(mktemp -d 2>/dev/null) && own=$tmp || { printf 'UNREAD: no temporary folder\n' >&2; return 1; }; }
  if ! : > "$tmp/tm-diff"; then bad="$tmp/tm-diff cannot be written"
  else tf_findings "$wt" "$range" "$tmp" "$tmp/tm-diff" || bad=said; fi
  [ -s "$tmp/tm-diff" ] || none=1
  # With no test file every name is missing, one with no letter or digit too.
  if [ -z "$bad" ]; then
    out=$(LC_ALL=C TF_NAMES=$names TF_NONE=$none awk '
      function norm(t) { t = tolower(t); gsub(/[^a-z0-9]+/, "", t); return t }
      BEGIN { n = split(ENVIRON["TF_NAMES"], raw, /[,;]/)
              for (i = 1; i <= n; i++) { s = raw[i]; gsub(/^[[:space:]`]+|[[:space:]`]+$/, "", s); if (s != "") { k++; name[k] = s; key[k] = norm(s) } } }
      /^\+/ && !/^\+\+\+ / { body = body norm(substr($0, 2)) "\n" }
      END { for (i = 1; i <= k; i++) if (ENVIRON["TF_NONE"] != "" || (key[i] != "" && index(body, key[i]) == 0)) print name[i] }' < "$tmp/tm-diff") ||
      bad="awk failed on the tests the branch adds"
  fi
  [ -z "$own" ] || rm -rf "$own"
  [ -n "$bad" ] || [ -z "$out" ] || printf '%s\n' "$out" || bad="the missing names could not be written"
  [ -z "$bad" ] || { [ "$bad" = said ] || printf 'UNREAD: %s\n' "$bad" >&2; return 1; }
}

# Why a red output is or is not a red: prints "right LINE", "wrong LINE" or "unknown".
tf_red_kind() {
  local log=$1 line=
  # pytest prints "FAILED t.py::test_x - NameError: …": a FAILED line that names a missing name is still wrong.
  # The error line first (AssertionError: …); the `assert x == y` source line Python 3.11+ echoes only after it.
  line=$(grep -E -- "$TF_RIGHT_RED" "$log" 2>/dev/null | grep -Ev -- "$TF_WRONG_RED" | grep -Ev -m 1 '^[[:space:]]*assert ')
  [ -n "$line" ] || line=$(grep -E -- "$TF_RIGHT_RED" "$log" 2>/dev/null | grep -Ev -m 1 -- "$TF_WRONG_RED")
  if [ -n "$line" ]; then printf 'right %s\n' "$line"; return 0; fi
  line=$(grep -E -m 1 -- "$TF_WRONG_RED" "$log" 2>/dev/null)
  if [ -n "$line" ]; then printf 'wrong %s\n' "$line"; return 0; fi
  printf 'unknown\n'
}

# Which test files `smoke --affected` runs for a diff (UAK-129). The same idea as the gate's `Merge-Smoke: affected`
# (a test file that was changed or names a changed file, by `grep -F`), with a conservative rule on top: only a person or an
# agent calling smoke by hand uses it. The merge gate never passes --affected and no variable turns it on: the gate's run on
# the merged result stays the whole suite. Why (audit section 1): the suite took 8-10 min and ran three times per task.
#   tf_affected_select ROOT CHANGED TESTS
#     ROOT: the kit root (holds .uak/tests); CHANGED: a file of root-relative paths, one per line (../x is outside ROOT);
#     TESTS: a file of test file names (test_x.py), one per line.
# The floor of 3 test files does not count test_smoke_affected.py: it only lists engine file names (UAK-129 review).
# Prints TAB-separated lines: `ALL<TAB>why` (run everything, and nothing else), or `test_x.py<TAB>why` per chosen file, or
# `-<TAB>why` for a changed file no test names (a note). A shared engine file, a test helper (test_hack.py, a module another
# test imports, anything else under .uak/tests), install.sh, a file it cannot classify, or an engine file no test names and
# the small map below does not know: everything.
tf_affected_select() {
  local root=$1 changed=$2 tests=$3 tab= f= t= base= mod= hits= sel='' mapped= cmds=
  tab=$(printf '\t')
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    base=${f##*/}; hits=''
    case "$f" in
      .uak/tests/test_*.py)
        t=$base; mod=${t%.py}
        grep -qx -- "$t" "$tests" || continue   # a deleted test file has nothing to run
        if [ "$mod" = test_hack ] || (cd "$root/.uak/tests" && grep -lE -- "^[[:space:]]*(import|from)[[:space:]]+$mod([[:space:]]|[.]|,|\$)" $(grep -vx -- "$t" "$tests") 2>/dev/null | grep -q .); then
          printf 'ALL%s%s is a test helper (another test imports it)\n' "$tab" "$f"; return 0
        fi
        sel="$sel$t${tab}changed test file
"; continue;;
      .uak/tests/*) printf 'ALL%s%s is under .uak/tests and is not a test file (a helper or data)\n' "$tab" "$f"; return 0;;
      .uak/bin/lib/core.sh|.uak/bin/lib/tx.sh|.uak/bin/lib/cache.sh|.uak/bin/uak|.uak/bin/uak-coordination|install.sh|../install.sh)
        printf 'ALL%s%s is shared by every command\n' "$tab" "$f"; return 0;;
      .uak/bin/lib/*)
        # A library is tested through the commands that use it, not through its own file name (review of UAK-129: lib/claim.sh
        # selected 1 of 115 test files and test_coordination, which runs `claim`, was missed). The commands come from the
        # engine itself: the rows of commands.tsv that name the file, and the scripts in .uak/bin that mention it (one hop
        # through a python module for lib/*.py). A shell or awk library no row names is shared plumbing: everything.
        cmds=$(tf_lib_commands "$root" "$base")
        case "$base" in
          *.py|*.html) [ -n "$cmds" ] || { printf 'ALL%s%s is a library no command is known to use\n' "$tab" "$f"; return 0; };;
          *) if ! awk -F'\t' -v f="$base" '$1 !~ /^#/ && $4 == f { n++ } END { exit n ? 0 : 1 }' "$root/.uak/bin/lib/commands.tsv" 2>/dev/null; then
               printf 'ALL%s%s is shared plumbing: no command of commands.tsv is implemented in it\n' "$tab" "$f"; return 0; fi;;
        esac
        mapped=''
        case "$base" in
          review-merge.sh) mapped='test_review_merge.py test_merge_affected.py';;
          smoke-init.sh) mapped='test_smoke_env.py';;
        esac
        for t in $mapped; do grep -qx -- "$t" "$tests" && hits="$hits $t"; done
        hits="$hits $(tf_command_tests "$root" "$tests" $cmds) $(cd "$root/.uak/tests" && grep -lF -e "$base" $(cat "$tests") 2>/dev/null | tr '\n' ' ')"
        hits=$(printf '%s\n' $hits | LC_ALL=C sort -u)
        if [ "$(printf '%s\n' $hits | grep -v '^test_smoke_affected.py$' | grep -c .)" -lt 3 ]; then
          printf 'ALL%s%s: fewer than 3 test files run its commands (%s), too few to trust\n' "$tab" "$f" "$(printf '%s' "$cmds" | tr '\n' ' ' | sed 's/ $//')"; return 0; fi
        sel="$sel$(printf '%s\n' $hits | sed "s/\$/${tab}runs its commands ($(printf '%s' "$cmds" | tr '\n' ' ' | sed 's/ $//'))/")
"; continue;;
      .uak/bin/*)
        hits=$(cd "$root/.uak/tests" && { grep -lF -e "bin/$base" $(cat "$tests") 2>/dev/null; [ "${#base}" -lt 5 ] || grep -lF -e "$base" $(cat "$tests") 2>/dev/null; } | LC_ALL=C sort -u)
        if [ "$(printf '%s\n' $hits | grep -v '^test_smoke_affected.py$' | grep -c .)" -lt 3 ]; then   # too few: widen with the tests that run it as a command
          hits=$(printf '%s\n%s\n' "$hits" "$(tf_command_tests "$root" "$tests" "$base")" | grep . | LC_ALL=C sort -u)
        fi
        if [ "$(printf '%s\n' $hits | grep -v '^test_smoke_affected.py$' | grep -c .)" -lt 3 ]; then printf 'ALL%s%s is an engine file fewer than 3 test files name or run\n' "$tab" "$f"; return 0; fi;;
      .uak/docs/*|.uak/modes/*|.uak/templates/*|.uak/skills/*|.uak/stacks/*|.uak/settings/*|.claude/*|.codex/*|.cursor/*|.gemini/*|.github/*|.githooks/*|docs/*|scripts/*|*.md|\
../docs/*|../scripts/*|../skills/*|../.claude-plugin/*|../.github/*|../llms.txt|../*.md)
        hits=$(cd "$root/.uak/tests" && grep -lF -e "$base" $(cat "$tests") 2>/dev/null | LC_ALL=C sort -u)
        if [ -z "$hits" ]; then sel="$sel-${tab}$f: no test file names it
"; continue; fi;;
      *) printf 'ALL%s%s: the kit cannot classify it\n' "$tab" "$f"; return 0;;
    esac
    for t in $hits; do sel="$sel$t${tab}names $f
"; done
  done < "$changed"
  printf '%s' "$sel" | LC_ALL=C sort -t "$tab" -u -k1,1
}

# The commands a library file takes part in: the rows of commands.tsv whose file column is it, and the scripts of .uak/bin
# (not the dispatcher uak, nor uak-coordination, which source every library) that mention it, one hop through the python
# modules of lib/ that mention it (design_color.py is reached through design_round.py). One command name per line.
#   tf_lib_commands ROOT FILE
tf_lib_commands() {
  local root=$1 file=$2 seen=" $2 " add= m= g= round= names= stem=
  for round in 1 2; do
    add=''
    for m in $seen; do
      case "$m" in *.py|*.html) ;; *) continue;; esac
      stem=${m%.*}; [ "${#stem}" -ge 6 ] || stem=$m   # a python module is imported by its stem
      for g in $(cd "$root/.uak/bin/lib" && grep -lF -e "$m" -e "$stem" *.py 2>/dev/null); do
        [ "$g" != "$m" ] || continue
        case "$seen" in *" $g "*) ;; *) add="$add $g";; esac
      done
    done
    seen="$seen$add "
  done
  names=$(for m in $seen; do
    awk -F'\t' -v f="$m" '$1 !~ /^#/ && $4 == f { print $1 }' "$root/.uak/bin/lib/commands.tsv" 2>/dev/null
    for g in $(cd "$root/.uak/bin" && grep -slF -e "$m" * 2>/dev/null); do
      [ -f "$root/.uak/bin/$g" ] || continue
      if [ "$g" != uak ] && [ "$g" != uak-coordination ] && [ "$g" != smoke ]; then printf '%s\n' "$g"; fi
    done
  done | LC_ALL=C sort -u)
  printf '%s\n' "$names" | grep .
  return 0
}

# The test files that run a command: its name as a quoted argument (`"claim"`, 'claim'), after `uak ` or as `bin/NAME`.
# A short or common name matches many tests: wider is the safe side.
#   tf_command_tests ROOT TESTS NAME...      prints test file names, one per line
tf_command_tests() {
  local root=$1 tests=$2 n=; shift 2
  for n in "$@"; do
    (cd "$root/.uak/tests" && grep -lF -e "\"$n\"" -e "'$n'" -e "uak $n" -e "bin/$n" $(cat "$tests") 2>/dev/null)
  done | LC_ALL=C sort -u
}
