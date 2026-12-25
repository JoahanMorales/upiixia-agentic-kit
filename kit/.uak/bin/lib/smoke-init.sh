# Adapter compiled from the user's explicit command, or from the detected web app; Bash 3.2+.
# Why (QA round C, UAK-181): the hand-made smoke ran only unit tests that forced a fake store, so two green merges
# integrated an app that crashed on boot (ImportError). A web app's smoke boots it and requests one route.

# A file, package or route name that is put into the boot command: only plain characters. Why (UAK-155): the command is a
# shell string (`bash -c`), and a file named x';touch PWNED;'.py or x$(touch PWNED).py ran as a command in the user's
# shell on `uak init-smoke`. A name outside this set is refused (never quoted and hoped for), and the refusal says which.
smoke_plain() { case "$1" in ''|-*|*[!A-Za-z0-9_./-]*) return 1;; esac; return 0; }
smoke_refuse() {
  printf 'SMOKE_REFUSED: the %s %q has a character outside A-Z a-z 0-9 _ . / - (a quote, a space, ; or $( among them), so it is never put into a shell command. Rename it, or pass the real boot command with --command.\n' "$1" "$2" >&2
}
# A name with a newline: deploy lists files one per line, so it would split into two names and the detection would end
# with exit 1 and no word (UAK-186). The Python files and cmd folders it looks at are checked first, and refused by name.
smoke_newline_name() {
  local nl= found= kind=
  nl=$(printf '\nx'); nl=${nl%x}
  found=$(cd "$ROOT" && find . -maxdepth 3 \( -name .git -o -name node_modules -o -name venv \) -prune -o -path "*${nl}*.py" -exec sh -c 'printf "%s" "$1" | tr "\n" "~"; echo' _ {} \; 2>/dev/null | head -n 1)
  [ -z "$found" ] || kind='file name'
  # A newline in any folder above the file counts (UAK-189), also in the folder the project itself sits in.
  case "$ROOT" in *"$nl"*) found=$(printf '%s' "$ROOT" | tr '\n' '~'); kind='folder name';; esac
  [ -n "$found" ] || { found=$(cd "$ROOT" && find cmd -maxdepth 2 -type d -path "*${nl}*" -exec sh -c 'printf "%s" "$1" | tr "\n" "~"; echo' _ {} \; 2>/dev/null | head -n 1); kind='folder name'; }
  [ -n "$found" ] || return 1
  smoke_refuse "$kind" "${found#./}"
}
# The boot check for the web app `uak deploy` detects (read-only: deploy without --write writes nothing), or nothing.
smoke_detect() {
  local out= stack= run= path= entry=
  ! smoke_newline_name || return 1
  # deploy refuses a start file with a character it will not put in a command (UAK-342): say it, never run it.
  out=$(cd "$ROOT" && bash .uak/bin/deploy 2>/dev/null | tr -d '\r') || return 1
  case "$out" in *'DEPLOY refused: '*)
    printf 'SMOKE_REFUSED: %s\n' "$(printf '%s\n' "$out" | sed -n 's/^DEPLOY refused: //p' | head -n 1)" >&2; return 1;; esac
  stack=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY \([a-z][a-z-]*\) · target .*/\1/p' | head -n 1)
  path=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY .* · health \(\/[^ ]*\)$/\1/p' | head -n 1)
  case "$stack" in
    python-stdlib) smoke_plain "$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: .* (from \(.*\))$/\1/p' | head -n 1)" ||
        { smoke_refuse "file name" "$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: .* (from \(.*\))$/\1/p' | head -n 1)"; return 1; }
      run=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: \(.*\) (from .*)$/\1/p' | head -n 1)
      entry=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: .* (from \(.*\))$/\1/p' | head -n 1)
      # No health route: the route the Render Blueprint checks, else the first quoted "/api/..." the server names.
      [ -n "$path" ] || path=$(sed -n 's/^ *healthCheckPath: *\(\/[^ ]*\).*/\1/p' "$ROOT/render.yaml" 2>/dev/null | tr -d '\r' | head -n 1)
      [ -n "$path" ] || [ -z "$entry" ] ||
        path=$(grep -oE "[\"'](/api/[A-Za-z0-9_./-]*)[\"']" "$ROOT/$entry" 2>/dev/null | head -n 1 | tr -d "\"'");;
    # Express (UAK-342): the start line deploy printed (npm start of server/, or node and its main), on its health route.
    express|express-vite) entry=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: .* (from \(.*\))$/\1/p' | head -n 1)
      smoke_plain "$entry" || { smoke_refuse "file name" "$entry"; return 1; }
      run=$(printf '%s\n' "$out" | sed -n 's/^DEPLOY start: \(.*\) (from .*)$/\1/p' | head -n 1);;
    fastapi|fastapi-react) run='uv run uvicorn app.main:app --host 127.0.0.1 --port $PORT';;
    django) run='uv run python manage.py runserver 127.0.0.1:$PORT --noreload';;
    # An explicit IPv4 host wherever the tool takes one: Vite and Next bind `localhost`, which Node 17+ resolves to ::1
    # on macOS, and the probe asks 127.0.0.1 first (review of UAK-181: every healthy Vite app failed).
    nextjs) run='npm run dev -- --port $PORT --hostname 127.0.0.1';;
    vite) run='npm run dev -- --host 127.0.0.1 --port $PORT --strictPort';;
    streamlit) entry=$(cd "$ROOT" && for f in streamlit_app.py app.py main.py src/app.py; do [ -f "$f" ] && { printf '%s' "$f"; break; }; done)
      [ -z "$entry" ] || run="uv run streamlit run $entry --server.address 127.0.0.1 --server.port \$PORT --server.headless true";;
    go) entry=$(cd "$ROOT" && find cmd -maxdepth 2 -name main.go 2>/dev/null | head -n 1); entry=${entry%/main.go}
      smoke_plain "${entry:-.}" || { smoke_refuse "folder name" "$entry"; return 1; }
      run="go run ./${entry:-.}"; run=${run%/.};;   # the app reads $PORT, as uak deploy's image runs it
    # Spring Boot reads SERVER_ADDRESS and SERVER_PORT from the environment; the wrapper when the repo has one.
    spring) if [ -f "$ROOT/pom.xml" ]; then run='mvn'; [ ! -f "$ROOT/mvnw" ] || run='./mvnw'; run="$run -q spring-boot:run"
      else run='gradle'; [ ! -f "$ROOT/gradlew" ] || run='./gradlew'; run="$run -q bootRun"; fi
      run="SERVER_ADDRESS=127.0.0.1 SERVER_PORT=\$PORT $run";;
    *) return 1;;
  esac
  [ -n "$run" ] || return 1
  case "$path" in /*) ;; *) path=/;; esac
  smoke_plain "$path" || path=/   # a route with a quote or $( is never put into the command: the root answers for the app
  printf "bash .uak/bin/lib/smoke-init.sh boot --path %s -- '%s'\n" "$path" "$run"
}
# The init-smoke line `uak start` shows: the exact one for a detected web app, else a template to fill in.
smoke_suggest() {
  local cmd=
  if cmd=$(smoke_detect) && [ -n "$cmd" ]; then
    printf 'bash .uak/bin/uak init-smoke --command "%s"\n' "$(printf '%s' "$cmd" | sed 's/\$/\\$/g')"
  else
    printf '%s\n' "bash .uak/bin/uak init-smoke --command \"bash .uak/bin/lib/smoke-init.sh boot --path /ROUTE -- 'COMMAND THAT STARTS THE APP ON \\\$PORT'\""
  fi
}
init_smoke() {
  local adapter= provenance= hash= command_hash= result=
  if [ -z "${SMOKE_COMMAND:-}" ]; then
    SMOKE_COMMAND=$(smoke_detect) || SMOKE_COMMAND=
    [ -n "$SMOKE_COMMAND" ] || die "init-smoke found no web app to boot (uak deploy names the stacks it knows); pass the real product check: $(smoke_suggest)"
    printf 'SMOKE_DETECTED: %s\n' "$SMOKE_COMMAND"
  fi
  adapter="$ROOT/.uak/bin/smoke-project"
  provenance="$ROOT/.uak/bin/.smoke-project.provenance"
  if [ -e "$adapter" ] && ! grep -Fqx '# UAK_PRODUCT_ADAPTER: generated-v2.1' "$adapter"; then
    die "a manual .uak/bin/smoke-project already exists; review it and remove it to regenerate."
  fi
  printf '%s\n' '#!/usr/bin/env bash' '# UAK_PRODUCT_ADAPTER: generated-v2.1' 'set -u' 'set -o pipefail' > "$adapter" || return 2
  printf '%s\n' 'root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)' 'cd "$root" || exit 2' >> "$adapter"
  printf 'exec bash -c %q\n' "$SMOKE_COMMAND" >> "$adapter"
  chmod +x "$adapter" || return 2
  hash=$(git -C "$ROOT" hash-object "$adapter") || return 2
  command_hash=$(printf '%s' "$SMOKE_COMMAND" | git -C "$ROOT" hash-object --stdin) || return 2
  printf 'Adapter-Blob: %s\nCommand-Blob: %s\nGenerated-By: %s\nCreated-At: %s\nProduct-Result: UNVERIFIED\n' "$hash" "$command_hash" "${AGENT:-user-command}" "${NOW:-$(date +%s)}" > "$provenance"
  bash "$adapter"
  result=$?
  if [ "$result" -ne 0 ]; then
    printf 'PRODUCT_UNVERIFIED: supplied command exited %s.\n' "$result" >&2
    return "$result"
  fi
  printf 'Adapter-Blob: %s\nCommand-Blob: %s\nGenerated-By: %s\nCreated-At: %s\nProduct-Result: PASS\n' "$hash" "$command_hash" "${AGENT:-user-command}" "${NOW:-$(date +%s)}" > "$provenance"
  printf '%s\n' 'SMOKE_ADAPTER_CREATED: supplied command exited 0; the gate will run it again.'
}
product_gate() {
  local adapter= provenance= expected= actual= result=
  adapter="$ROOT/.uak/bin/smoke-project"
  provenance="$ROOT/.uak/bin/.smoke-project.provenance"
  if [ ! -f "$adapter" ]; then
    printf '%s\n' 'PRODUCT_UNVERIFIED: missing .uak/bin/smoke-project; exit 2.' >&2; return 2
  fi
  if ! grep -Fqx '# UAK_PRODUCT_ADAPTER: generated-v2.1' "$adapter" || [ ! -f "$provenance" ]; then
    printf '%s\n' 'PRODUCT_UNVERIFIED: adapter without init-smoke provenance; exit 2.' >&2; return 2
  fi
  expected=$(sed -n 's/^Adapter-Blob: //p' "$provenance" | head -n 1)
  actual=$(git -C "$ROOT" hash-object "$adapter" 2>/dev/null) || return 2
  if [ -z "$expected" ] || [ "$expected" != "$actual" ] || ! grep -Fqx 'Product-Result: PASS' "$provenance"; then
    printf '%s\n' 'PRODUCT_UNVERIFIED: adapter modified or initial command unvalidated; exit 2.' >&2; return 2
  fi
  bash "$adapter"
  result=$?
  if [ "$result" -ne 0 ]; then printf 'PRODUCT_FAIL: adapter exit=%s\n' "$result" >&2; return "$result"; fi
  printf '%s\n' 'PRODUCT_PASS: current adapter exited 0.'
}
# boot [--path ROUTE] [--timeout SECONDS] -- COMMAND: start the app on $PORT (UAK_PORT when it is free, else a free
# one), request ROUTE until it answers below 500 or the timeout (default 60 s, or UAK_SMOKE_BOOT_TIMEOUT), then stop the
# whole process tree. Exit 0 = it answered (a 4xx too: the app is up); 1 = it exited, answered 5xx or never answered.
# The app's output is shown on failure. An occupied UAK_PORT is never probed: a stale dev server there answered for an
# app that could not bind it (review of UAK-181).
smoke_windows() { case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) return 0;; esac; return 1; }
smoke_probe() { # print the HTTP status of URL, 000 when nothing answers; 127.0.0.1, then [::1] (an app on localhost)
  local code=
  code=$(smoke_probe_one "$1")
  case "$code:$1" in 000:*://127.0.0.1:*) code=$(smoke_probe_one "$(printf '%s' "$1" | sed 's#://127\.0\.0\.1:#://[::1]:#')");; esac
  printf '%s' "${code:-000}"
}
smoke_probe_one() {
  if command -v curl >/dev/null 2>&1; then
    curl -g -s -o /dev/null -w '%{http_code}' --max-time 3 "$1" 2>/dev/null || :
  else
    "$SMOKE_PY" -c 'import sys, urllib.request, urllib.error
try: print(urllib.request.urlopen(sys.argv[1], timeout=3).status)
except urllib.error.HTTPError as e: print(e.code)
except Exception: print("000")' "$1" 2>/dev/null || printf '000'
  fi
}
smoke_stop() { # the process tree of $1: taskkill /T on Git Bash, the process group (set -m) elsewhere
  local pid=$1 win=
  kill -0 "$pid" 2>/dev/null || return 0
  if smoke_windows; then
    win=$(cat "/proc/$pid/winpid" 2>/dev/null)
    MSYS_NO_PATHCONV=1 taskkill /F /T /PID "${win:-$pid}" >/dev/null 2>&1 || kill "$pid" 2>/dev/null
  else
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
    sleep 1
    kill -KILL -- "-$pid" 2>/dev/null || :
  fi
  { wait "$pid"; } 2>/dev/null || :
}
smoke_boot() {
  local path=/ timeout=${UAK_SMOKE_BOOT_TIMEOUT:-60} port= code= pid= log= i= end= rc=1 cmd= first= at= since= took=
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --path) path=${2:-/}; shift 2 2>/dev/null || shift;;
      --timeout) timeout=${2:-60}; shift 2 2>/dev/null || shift;;
      --) shift; break;;
      *) break;;
    esac
  done
  case "$timeout" in ''|*[!0-9]*) timeout=60;; esac
  case "$path" in /*) ;; *) path=/$path;; esac
  [ "$#" -gt 0 ] || { printf '%s\n' 'Usage: smoke-init.sh boot [--path ROUTE] [--timeout SECONDS (default 60, or UAK_SMOKE_BOOT_TIMEOUT)] -- COMMAND' >&2; return 2; }
  cmd=$*
  SMOKE_PY=python3; "$SMOKE_PY" -c 'import sys' >/dev/null 2>&1 || SMOKE_PY=python
  # A python3 that does not run (Windows has only `python`, or the Store stub): the command's python3 is python.
  [ "$SMOKE_PY" = python3 ] || cmd="python3() { python \"\$@\"; }; $cmd"
  port=${UAK_PORT:-}
  case "$port" in ''|*[!0-9]*) ;; *)
    if [ "$(smoke_probe "http://127.0.0.1:$port/")" != 000 ]; then
      printf 'BOOT_NOTE: port %s (UAK_PORT) already answers (a dev server still running?); booting on a free port instead.\n' "$port"
      port=
    fi;;
  esac
  case "$port" in ''|*[!0-9]*)
    port=
    for i in 1 2 3 4 5 6 7 8; do
      port=$(( 20000 + ($$ * 7 + i * 1009 + RANDOM) % 20000 ))
      [ "$(smoke_probe "http://127.0.0.1:$port/")" = 000 ] && break
    done;;
  esac
  log=$(mktemp "${TMPDIR:-/tmp}/uak-boot.XXXXXX") || return 2
  set -m   # its own process group, so the stop reaches npm's node or a shell's child too
  PORT=$port bash -c "$cmd" > "$log" 2>&1 < /dev/null &
  pid=$!
  set +m
  end=$(( SECONDS + timeout )) code=000
  while [ "$SECONDS" -lt "$end" ]; do
    if ! kill -0 "$pid" 2>/dev/null; then
      if [ -z "$first" ]; then printf 'BOOT_FAIL: the app exited before answering %s (port %s). Its output:\n' "$path" "$port" >&2
      else printf 'BOOT_FAIL: the app answered %s on %s and then exited (port %s). Its output:\n' "$first" "$path" "$port" >&2; fi
      tail -n 30 "$log" >&2; rm -f "$log"; { wait "$pid"; } 2>/dev/null; return 1
    fi
    code=$(smoke_probe "http://127.0.0.1:$port$path")
    # A dev server compiles on its first request and may answer 5xx meanwhile (UAK-351): a 5xx is final only when every
    # probe has answered one for 10 s, or at the timeout. first/at: the first 5xx; since: the start of the current run.
    case "$code" in
      [1-4][0-9][0-9]) rc=0; break;;
      5[0-9][0-9]) [ -n "$first" ] || { first=$code at=$SECONDS; }
        [ -n "$since" ] || since=$SECONDS
        [ $(( SECONDS - since )) -lt 10 ] || break;;
      *) since=;;
    esac
    sleep 1
  done
  [ -z "$first" ] || took=$(( SECONDS - at ))   # before the stop, which sleeps: the line gives the time to the answer
  smoke_stop "$pid" 2>/dev/null   # also the shell's "Terminated" job notice
  if [ "$rc" -eq 0 ]; then
    i=; case "$code" in 4*) i=' (the app is up)';; esac
    if [ -z "$first" ]; then printf 'BOOT_PASS: %s answered %s on port %s%s.\n' "$path" "$code" "$port" "$i"
    else printf 'BOOT_PASS: %s answered %s first, then %s after %s s on port %s%s.\n' "$path" "$first" "$code" "$took" "$port" "$i"; fi
  elif [ "$code" = 000 ] && [ -n "$first" ]; then printf 'BOOT_FAIL: %s answered %s, then gave no answer below 500 within %ss on port %s. Its output:\n' "$path" "$first" "$timeout" "$port" >&2; tail -n 30 "$log" >&2
  elif [ "$code" = 000 ]; then printf 'BOOT_FAIL: no answer from %s on port %s within %ss. Its output:\n' "$path" "$port" "$timeout" >&2; tail -n 30 "$log" >&2
  else printf 'BOOT_FAIL: %s answered %s. Its output:\n' "$path" "$code" >&2; tail -n 30 "$log" >&2; fi
  rm -f "$log"
  return "$rc"
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd) || exit 2
  case "${1:-}" in
    gate) product_gate; exit "$?";;
    boot) shift; smoke_boot "$@"; exit "$?";;
    suggest) smoke_suggest; exit 0;;
    detect) smoke_detect; exit "$?";;
    *) printf '%s\n' 'Internal usage: smoke-init.sh gate|boot|suggest|detect' >&2; exit 2;;
  esac
fi
