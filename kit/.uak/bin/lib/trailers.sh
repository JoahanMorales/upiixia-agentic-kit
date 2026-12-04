#!/usr/bin/env bash
# The one list of lines that name an AI tool as a commit's co-author or as its source (UAK-247). Why (harvest of
# 2026-12-03): 10 of the 19 public repositories that use the kit carry them (Claude, Cursor, Devin), and a team redid a
# 20-commit branch by hand to remove them. The hooks (commit-msg, pre-push), the guard (UAK-248) and CI (UAK-249) all
# ask this file, so the list lives here only.
#
# The rule, line by line (blanks before it, a CR after it and letter case do not matter):
#   - a Co-authored-by, Co-developed-by or Signed-off-by trailer whose identity is a tool's: a known tool address
#     (noreply@anthropic.com, cursoragent@cursor.com, N+Copilot@users.noreply.github.com …), the GitHub `[bot]` account
#     of an AI coding tool (claude[bot], cursor[bot], copilot-swe-agent[bot], devin-ai-integration[bot] …: the list BOT
#     below, as the name or in the address; dependabot[bot], renovate[bot], github-actions[bot], a release bot and any
#     other bot pass: they are not AI tools, and Dependabot signs its own commits), an
#     exact tool or model name (Cursor, Copilot, Codex, Claude Code, Claude Opus 5.5, Claude Sonnet, GPT-5 …). A bare
#     name that is also a person's first name (Claude, Devin, Jules, Kiro) counts only with no address or a noreply one,
#     so `Claude <claude.dupont@example.org>` and `Claude Monet <…>` pass: the name is never matched as a substring;
#   - a Claude-Session (or "Link to Devin run") trailer, whatever its value;
#   - a whole line that is only "Generated with/by TOOL", with or without a link and a leading emoji.
# Prose that mentions a tool passes: the key has to start the line. What it cannot tell apart: an AI that signs with a
# person's name and address, a tool missing from the list (a new AI app's `[bot]` passes until it is added here), and a
# person who signs only as a bare tool name with no address. Comment lines (#) and everything under git's scissors line in a commit message file are not the message.
#
# Sourced: trailers_scan_text MODE (stdin; MODE msg stops at the scissors line, text does not) and trailers_scan_revs
# GIT-LOG-ARGS print "  [SHA ]line N: LINE" per hit and return 1 when there is one. Run:
#   bash trailers.sh msg FILE          a commit message file (the commit-msg hook)
#   bash trailers.sh range BASE HEAD   the commits of BASE..HEAD (an empty or all-zero BASE: what no remote ref has)
#   bash trailers.sh pre-push          git's pre-push lines on stdin (the pre-push hook)
# A human who wants a line on purpose says UAK_KEEP_AI_LINE=1 (exactly 1): it passes and is logged in
# <git common dir>/uak-ai-line.log. Bash 3.2 and POSIX tools: one awk per message file or per range, never per line.

TRAILERS_AWK='
function norm(s) { gsub(/[ \t]+/, " ", s); sub(/^ /, "", s); sub(/ $/, "", s); return s }
function bot(n,   l) {
  l = length(n); if (l < 6 || substr(n, l - 4) != "[bot]") return 0
  return (substr(n, 1, l - 5) in BOT)
}
function tool(n) {
  if ((n in TOOL) || bot(n)) return 1
  if ((n " ") ~ /^claude[ -](code|opus|sonnet|haiku|fable|instant)[^a-z]/ || n ~ /^claude[ -]?[0-9]/) return 1
  if (n ~ /^gpt[ -]?o?[0-9]/ || n ~ /^gemini[ -]([0-9]|pro|flash|ultra)/ || n ~ /^aider[ (]/) return 1
  return 0
}
function ai_addr(a,   at, lp, d) {
  at = index(a, "@"); if (!at) return bot(a)
  lp = substr(a, 1, at - 1); d = substr(a, at + 1)
  if (d == "users.noreply.github.com") sub(/^[0-9]+[+]/, "", lp)
  if (bot(lp)) return 1
  if (d == "users.noreply.github.com") return lp == "copilot"
  if (lp == "noreply" || lp == "no-reply") return (d in TOOLDOMAIN)
  if (d == "ampcode.com") return lp == "amp"
  if (d == "anthropic.com") return lp ~ /^claude/
  if (d == "cursor.com" || d == "cursor.sh") return lp == "cursoragent"
  if (d == "openai.com") return lp ~ /^codex/
  if (d == "cognition.ai" || d == "cognition-labs.com" || d == "devin.ai") return lp ~ /^devin/
  if (d == "aider.chat") return lp == "aider"
  return 0
}
function identity(v,   lt, gt, name, addr, at) {
  lt = index(v, "<")
  if (lt) { name = substr(v, 1, lt - 1); addr = substr(v, lt + 1); gt = index(addr, ">"); if (gt) addr = substr(addr, 1, gt - 1) }
  else { name = v; addr = "" }
  name = norm(name); addr = norm(addr)
  if (addr != "" && ai_addr(addr)) return 1
  if (tool(name)) return 1
  if (!(name in FIRST)) return 0
  if (addr == "") return 1
  at = index(addr, "@")
  return at && (substr(addr, 1, at - 1) == "noreply" || substr(addr, 1, at - 1) == "no-reply")
}
function generated(g,   rest, e, name, after) {
  while (g != "" && substr(g, 1, 1) !~ /[a-z0-9#]/) g = substr(g, 2)
  if (g !~ /^generated (with|by|using) /) return 0
  rest = g; sub(/^generated (with|by|using) /, "", rest)
  if (substr(rest, 1, 1) == "[") { e = index(rest, "]"); if (!e) return 0; name = substr(rest, 2, e - 2); after = substr(rest, e + 1) }
  else { e = index(rest, "("); if (e) { name = substr(rest, 1, e - 1); after = substr(rest, e) } else { name = rest; after = "" } }
  sub(/^[ \t]+/, "", after)
  if (substr(after, 1, 1) == "(") { e = index(after, ")"); if (!e) return 0; after = substr(after, e + 1) }
  gsub(/[ \t.!]/, "", after)
  if (after != "") return 0
  name = norm(name); sub(/[ .!:]+$/, "", name)
  return tool(name) || (name in FIRST)
}
function ai_line(line,   t, c, key) {
  t = tolower(line); sub(/^[ \t]+/, "", t)
  c = index(t, ":")
  if (c > 1) {
    key = substr(t, 1, c - 1)
    if (key == "claude-session" || key == "link to devin run") return 1
    if (key == "co-authored-by" || key == "co-developed-by" || key == "signed-off-by") return identity(substr(t, c + 1))
  }
  return index(t, "generated ") ? generated(t) : 0
}
BEGIN {
  n = split("claude code|claude-code|cursor|cursor agent|cursoragent|cursor-agent|copilot|github copilot|copilot agent|copilot coding agent|copilot-swe-agent|devin ai|devin-ai|devin-ai-integration|codex|codex cli|openai codex|chatgpt|chatgpt codex|gemini|gemini cli|gemini code assist|google gemini|google jules|aider|windsurf|cascade|windsurf cascade|amp|sourcegraph amp|amazon q|amazon q developer|q developer|openhands|opencode|cline|roo code|tabnine|sweep|codegen|coderabbit|qodo", w, "|")
  for (i = 1; i <= n; i++) TOOL[w[i]] = 1
  n = split("claude|devin|jules|kiro", w, "|"); for (i = 1; i <= n; i++) FIRST[w[i]] = 1
  # GitHub accounts "NAME[bot]" of AI coding tools only (dependabot[bot], renovate[bot], github-actions[bot] and every
  # other bot pass): the owner of the app read from the GitHub API (GET /apps/NAME, 2026-12-03), or the account seen next to
  # the own line of the tool in public commits. The source of each name is in the note of UAK-247 and the test table.
  n = split("copilot|github-copilot|copilot-swe-agent|claude|cursor|cursoragent|devin-ai-integration|chatgpt-codex-connector|gemini-code-assist|google-labs-jules|kiro-agent|amazon-q-developer|coderabbitai|codegen-sh|factory-droid|openhands-ai|windsurf-bot|sweep-ai|sweep-ai-deprecated|aider|amp", w, "|")
  for (i = 1; i <= n; i++) BOT[w[i]] = 1
  n = split("anthropic.com|cursor.com|cursor.sh|openai.com|cognition.ai|cognition-labs.com|devin.ai|aider.chat|ampcode.com", w, "|")
  for (i = 1; i <= n; i++) TOOLDOMAIN[w[i]] = 1
  SCISSORS = "------------------------ >8 ------------------------"
  RSEP = sprintf("%c", 30)
}
mode == "log" && substr($0, 1, 1) == RSEP { sha = substr($0, 2) " "; ln = 0; stop = 0; next }
{
  ln++
  if (stop) next
  line = $0; sub(/\r$/, "", line)
  if (mode == "msg" && index(line, SCISSORS) && line !~ /^[ \t]*[A-Za-z0-9]/) { stop = 1; next }
  if (ai_line(line)) { hits++; printf "  %sline %d: %s\n", sha, ln, line }
}
END { exit hits ? 1 : 0 }'

trailers_scan_text() { LC_ALL=C awk -v mode="${1:-text}" "$TRAILERS_AWK"; }

trailers_scan_revs() {
  git -c log.showSignature=false log --no-color --format='%x1e%h%n%B' "$@" | LC_ALL=C awk -v mode=log "$TRAILERS_AWK"
}

trailers_zeros() { case "$1" in *[!0]*) return 1;; *) return 0;; esac; }

# UAK_KEEP_AI_LINE=1: kept on purpose, one log line per kept line (WHAT is commit or push).
trailers_keep() {
  [ "${UAK_KEEP_AI_LINE:-}" = 1 ] || return 1
  local gd now who l
  gd=$(git rev-parse --git-common-dir 2>/dev/null) || gd=
  now=$(date +%s 2>/dev/null); who=${UAK_HUMAN:-${UAK_AGENT:-human}}
  if [ -n "$gd" ]; then
    while IFS= read -r l; do printf '%s %s %s %s\n' "$now" "$who" "$1" "${l#  }"; done <<EOF >> "$gd/uak-ai-line.log"
$2
EOF
  fi
  printf '%s\n' "UAK_KEEP_AI_LINE=1: the $1 keeps a line that names an AI tool, on purpose; logged in ${gd:-.git}/uak-ai-line.log" >&2
  return 0
}

trailers_msg() {
  local f=${1:-} hits
  [ -f "$f" ] || { printf '%s\n' "trailers.sh msg: no file ${f:-given}" >&2; return 2; }
  hits=$(trailers_scan_text msg < "$f") && return 0
  trailers_keep commit "$hits" && return 0
  printf '%s\n' "This commit message names an AI tool as a co-author or as its source; the kit keeps those lines out of the project's history:" \
    "$hits" \
    "Remove the line and commit again (the message is kept in $f)." \
    "To stop the tool writing it, turn its attribution off in the tool's settings. Claude Code: \"attribution\" in .claude/settings.json (the kit installs it; bash install.sh --update adds it to an older project); an instruction in the project or the session can still make it write the line, and this hook refuses it then too." \
    "A human who wants the line on purpose: UAK_KEEP_AI_LINE=1 git commit … (logged)." >&2
  return 1
}

trailers_range() {
  local base=${1:-} tip=${2:-} hits
  git rev-parse -q --verify "$tip^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $tip is not a commit" >&2; return 2; }
  if [ -z "$base" ] || trailers_zeros "$base"; then set -- "$tip" --not --remotes
  else
    git rev-parse -q --verify "$base^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $base is not a commit" >&2; return 2; }
    set -- "$base..$tip"
  fi
  hits=$(trailers_scan_revs "$@") && return 0
  printf '%s\n' "These commits name an AI tool as a co-author or as their source:" "$hits" >&2
  return 1
}

# git's pre-push lines on stdin: "<local ref> <local sha> <remote ref> <remote sha>". What is read: the commits each
# pushed ref brings that no remote-tracking ref of this clone has, nor the remote's current tip; so history the remote
# already has (old commits from before the kit) never blocks a push, and a thousand new commits are one git log. A
# deletion sends nothing; a tag is read through the commit it names; a force push sends its rewritten commits, read so.
trailers_pre_push() {
  local refs lref lsha rref rsha revs= nots= hits base bounds out=
  refs=$(cat)
  while read -r lref lsha rref rsha; do
    [ -n "${rref:-}" ] && ! trailers_zeros "${lsha:-0}" || continue
    case "$rref" in refs/tags/*) lsha=$(git rev-parse -q --verify "$lsha^{commit}" 2>/dev/null) || continue;; esac
    revs="$revs $lsha"
    trailers_zeros "${rsha:-0}" || ! git cat-file -e "$rsha^{commit}" 2>/dev/null || nots="$nots $rsha"
  done <<EOF
$refs
EOF
  [ -n "$revs" ] || return 0
  # shellcheck disable=SC2086 # object names, one word each
  hits=$(trailers_scan_revs $revs --not --remotes $nots) && return 0
  trailers_keep push "$hits" && return 0
  # Only now, on the way out: which ref brought which line, and the commit each one can be rewritten from.
  while read -r lref lsha rref rsha; do
    [ -n "${rref:-}" ] && ! trailers_zeros "${lsha:-0}" || continue
    case "$rref" in refs/tags/*) lsha=$(git rev-parse -q --verify "$lsha^{commit}" 2>/dev/null) || continue;; esac
    nots=
    trailers_zeros "${rsha:-0}" || ! git cat-file -e "$rsha^{commit}" 2>/dev/null || nots=$rsha
    # shellcheck disable=SC2086
    hits=$(trailers_scan_revs "$lsha" --not --remotes $nots) && continue
    if [ -n "$nots" ] && git merge-base --is-ancestor "$rsha" "$lsha" 2>/dev/null; then base=$(git rev-parse --short "$rsha")
    else
      # shellcheck disable=SC2086
      bounds=$(git rev-list --boundary "$lsha" --not --remotes $nots | sed -n 's/^-//p')
      # shellcheck disable=SC2086
      if [ -n "$bounds" ]; then base=$(git log --no-walk --format=%h $bounds | head -n 1); else base=--root; fi
    fi
    out="$out
$rref (from ${lref#refs/heads/}):
$hits
  These commits are not on the remote yet, so rewriting them needs no force-push. On ${lref#refs/heads/}:
    git rebase -i $base    then mark each commit above 'reword' and delete the line; or, as one commit:
    git reset --soft $base && git commit -m \"<the message, without the line>\"
  then push again."
  done <<EOF
$refs
EOF
  printf '%s\n' "pre-push: what is about to be pushed names an AI tool as a co-author or as its source; the kit keeps those lines out of the project's history.$out" \
    "A human who wants the line on purpose: UAK_KEEP_AI_LINE=1 git push … (logged)." >&2
  return 1
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  case "${1:-}" in
    msg) trailers_msg "${2:-}";;
    range) trailers_range "${2:-}" "${3:-}";;
    pre-push) trailers_pre_push;;
    *) printf '%s\n' "usage: bash trailers.sh msg FILE | range BASE HEAD | pre-push (stdin: git's pre-push lines)" >&2; exit 2;;
  esac
fi
