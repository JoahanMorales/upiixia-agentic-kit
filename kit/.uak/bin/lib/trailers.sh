#!/usr/bin/env bash
# The one list of lines that name an AI tool as a commit's co-author or as its source (UAK-247). Why (harvest of
# 2026-12-03): 10 of the 19 public repositories that use the kit carry them (Claude, Cursor, Devin), and a team redid a
# 20-commit branch by hand to remove them. The hooks (commit-msg, pre-push), the guard (UAK-248) and CI (UAK-249) all
# ask this file, so the list lives here only.
#
# The rule, line by line (blanks before it, a CR after it and letter case do not matter):
#   - a Co-authored-by, Co-developed-by or Signed-off-by trailer whose identity is a tool's: a tool's address
#     (N+Copilot@users.noreply.github.com; at a tool's domain, TOOLDOMAIN, every address whose local part holds no word
#     of a person: noreply@anthropic.com, cursoragent@cursor.com, claude-bot@, claudebot@, codex-bot@openai.com; so
#     claude.bernard@anthropic.com and aruiz@openai.com pass; with or without <>), the
#     GitHub `[bot]` account of an AI coding tool (the list BOT below, as the name or in the address; dependabot[bot],
#     renovate[bot], github-actions[bot], a release bot and any other bot pass: they are not AI tools), or a name:
#       refused by the name alone (TOOL, and the patterns in tool()): product names nobody is called, Cursor, Copilot,
#       GitHub Copilot, Codex, ChatGPT, Windsurf, Devin AI, Claude Code, Claude with a model word or a version (Claude
#       Opus 5.5, Claude Sonnet), Claude AI, Claude (Anthropic), Claude by Anthropic, Anthropic, GPT-5, Gemini Pro …;
#       refused only with no address, a noreply address or a tool's address (NEED): a first name or a common word a
#       person can be called, Claude, Devin, Jules, Kiro, Gemini, Aider, Amp, Cascade, Sweep, Qodo, Cline, Codegen; so
#       `Claude <claude.dupont@example.org>`, `Amp <amp@example.com>` and `Claude Monet <…>` pass (never a substring);
#     every identity of the value is read (a second co-author after the first, with its key or without), and so is a
#     trailer folded over the next lines, which start with a blank: it is judged joined, when the fold ends (20 lines
#     and 2000 bytes at most), and shown at the line of its key;
#   - a Claude-Session (or "Link to Devin run") trailer, whatever its value;
#   - a line that starts "Generated with/by/using TOOL" (a name of TOOL or NEED; an emoji, a short code or markup
#     before the tool is decoration), unless a sentence follows the tool: three words or more, none of them a link with
#     or without a scheme, an address, a version or a number, a word in brackets, a tool, model, maker or product word,
#     or via, at, from, on, using, with, in, for. "Generated with Claude Code and then reviewed by me" passes; the
#     footer with its link, its address, its version, "via Cursor" or "(1M context)" is refused, and so is a line with
#     one or two words after the tool. When in doubt the line is refused;
#   - a whole line that is only a Claude Code session link, https://claude.ai/code/session_… (Claude Code writes it
#     alone under "Generated with"); other claude.ai links, and a session link inside a sentence, pass.
# Where: a trailer-shaped line counts wherever it is in the message, at column 0 or indented, in a code block or not.
# GitHub credits a Co-authored-by line it finds in the message (docs.github.com, "Creating a commit with multiple
# authors": one `Co-authored-by: name <email>` line per co-author after the description; the page sets no column or
# paragraph rule), git interpret-trailers reads only the last paragraph, and every reader of `git log` sees all of it:
# a rule by position would let an agent keep a real line by moving it. An example in a commit message goes inside a
# sentence ("a line like Co-authored-by: …"): prose that mentions a tool passes, the key has to start the line.
# Before matching (on a copy; the message is never altered): NBSP, narrow NBSP and the other Unicode spaces become a
# space; zero-width characters, the BOM, the soft hyphen and the bidi controls are removed; and in a word that mixes ASCII
# letters with Cyrillic or Greek look-alikes (FOLD: а е о с р х у і ѕ ј, ο α ε ρ …) those are read as the Latin letters,
# and a trailer whose name, so read, is any name of TOOL or NEED (Clаude with a Cyrillic а) is refused whatever its address.
# The table is small on purpose: a name written fully in Cyrillic or Greek, or with accents (Pérez, Søren, Ελένη), is
# not folded and passes; fullwidth or mathematical letters are not read. What it cannot tell apart: an AI that signs
# with a person's name and address, a tool missing from the list (a new AI app's `[bot]` passes until it is added here).
# Comment lines (#) and everything under git's scissors line in a commit message file are not the message.
#
# What is shown: a line of a commit message is untrusted text (another agent or a fetched branch wrote it), so every
# line, commit id and ref printed passes an allow-list (clean()): printable ASCII and valid UTF-8 letters as they are, a
# tab as a space, any other control character (C0, DEL, C1, also as UTF-8), the invisible and bidi characters above and
# every invalid byte as `?`, cut at 200 characters. At most 20 lines are named, then "and N more".
#
# Sourced: trailers_scan_text MODE (stdin; MODE msg stops at the scissors line, text does not) and trailers_scan_revs
# GIT-LOG-ARGS print "  [SHA ]line N: LINE" per hit and return 1 when there is one. Run:
#   bash trailers.sh msg FILE          a commit message file (the commit-msg hook)
#   bash trailers.sh range BASE HEAD   the commits of BASE..HEAD (an empty or all-zero BASE: what no remote ref has)
#   bash trailers.sh pre-push          git's pre-push lines on stdin (the pre-push hook): the messages of the commits
#                                      a push brings and the own message of every annotated tag it sends
# A human who wants a line on purpose says UAK_KEEP_AI_LINE=1 (exactly 1): it passes and is logged in
# <git common dir>/uak-ai-line.log, one entry per named line as shown above (cleaned and cut; never more than the line).
# Bash 3.2 and POSIX tools under LC_ALL=C, bytes only: one awk per message file or per range, never per line.

TRAILERS_AWK='
function norm(s) { gsub(/[ \t]+/, " ", s); sub(/^ /, "", s); sub(/ $/, "", s); return s }
function rep(s, from, to,   i, out, n) {
  n = length(from); out = ""
  while ((i = index(s, from)) > 0) { out = out substr(s, 1, i - 1) to; s = substr(s, i + n) }
  return out s
}
# Unicode spaces to a space, invisible and bidi characters removed: by their UTF-8 bytes (index, no regex).
function nz(s,   k) {
  if (!index(s, B194) && !index(s, B225) && !index(s, B226) && !index(s, B227) && !index(s, B239)) return s
  for (k = 1; k <= NSP; k++) if (index(s, SPC[k])) s = rep(s, SPC[k], " ")
  for (k = 1; k <= NDEL; k++) if (index(s, DEL[k])) s = rep(s, DEL[k], "")
  return s
}
function lookalike(s) { return index(s, B206) || index(s, B207) || index(s, B208) || index(s, B209) || index(s, B210) || index(s, B211) || index(s, B212) }
function fold(s,   k) {
  if (!lookalike(s)) return s
  for (k = 1; k <= NFOLD; k++) if (index(s, FOLDK[k])) s = rep(s, FOLDK[k], FOLDV[k])
  return s
}
# A word that mixes ASCII letters with look-alikes: the whole value is read folded.
function unmask(v,   n, w, i) {
  if (!lookalike(v)) return v
  n = split(v, w, /[ <>@.()_+-]+/)
  for (i = 1; i <= n; i++) if (w[i] ~ /[a-z]/ && fold(w[i]) != w[i]) return fold(v)
  return v
}
function bot(n,   l) {
  l = length(n); if (l < 6 || substr(n, l - 4) != "[bot]") return 0
  return (substr(n, 1, l - 5) in BOT)
}
function tool(n) {
  if ((n in TOOL) || bot(n)) return 1
  if ((n " ") ~ /^claude[ -](code|opus|sonnet|haiku|fable|instant)[^a-z]/ || n ~ /^claude[ -]?[0-9]/) return 1
  if (n ~ /^claude[ .-]/ && (index(n, "anthropic") || (n " ") ~ /^claude[ .-]ai[^a-z]/)) return 1
  if (n == "anthropic" || n ~ /^anthropic[ -]/) return 1
  if (n ~ /^gpt[ -]?o?[0-9]/ || n ~ /^gemini[ -]([0-9]|pro|flash|ultra)/ || n ~ /^aider[ (]/) return 1
  return 0
}
# Service words, glued or alone (bot, noreply, aiagent): r is made of them only.
function svc(r,   k) {
  if (r == "") return 1
  for (k = 1; k <= NSV; k++) if (index(r, SV[k]) == 1 && svc(substr(r, length(SV[k]) + 1))) return 1
  return 0
}
# A word of a local part that is no person: service words, or a tool word (LPT) with nothing or service words glued
# after it (claude, claudebot, devinai, cursoragent); claudette and codexandria are people.
function noperson(w,   k) {
  if (svc(w)) return 1
  for (k = 1; k <= NLPT; k++) if (index(w, LPT[k]) == 1 && svc(substr(w, length(LPT[k]) + 1))) return 1
  return 0
}
function lpt(s,   p, j, m) {
  m = split(s, p, /[ -]/)
  for (j = 1; j <= m; j++) if (length(p[j]) > 2 && !(p[j] in LPW)) { LPW[p[j]] = 1; LPT[++NLPT] = p[j] }
}
function ai_addr(a,   at, lp, d, n, w, i) {
  at = index(a, "@"); if (!at) return bot(a)
  lp = substr(a, 1, at - 1); d = substr(a, at + 1)
  if (d == "users.noreply.github.com") sub(/^[0-9]+[+]/, "", lp)
  if (bot(lp)) return 1
  if (d == "users.noreply.github.com") return lp == "copilot"
  # At a tool domain (UAK-381) an address is a person only when its local part, cut at . - _ + and digits, holds a
  # word of two letters or more that is no tool word and no service word: claude.bernard@, claudette@, aruiz@ are
  # people; noreply@, claude@, claude-bot@, claudebot@, claude_agent@, codex-bot@, devin-ai@, claude-opus-5@ are not.
  if (!(d in TOOLDOMAIN)) return 0
  n = split(lp, w, /[._+0-9-]+/)
  for (i = 1; i <= n; i++) if (length(w[i]) > 1 && !noperson(w[i])) return 0
  return 1
}
function identity(v,   lt, gt, name, addr, at, n, w, i, masked) {
  masked = unmask(v); masked = (masked != v) ? 1 : 0; if (masked) v = fold(v)
  lt = index(v, "<")
  if (lt) { name = substr(v, 1, lt - 1); addr = substr(v, lt + 1); gt = index(addr, ">"); if (gt) addr = substr(addr, 1, gt - 1) }
  else {
    # An address written without <>: the word with an @ is the address, the rest the name.
    name = ""; addr = ""; n = split(v, w, /[ \t]+/)
    for (i = 1; i <= n; i++) if (addr == "" && index(w[i], "@")) addr = w[i]; else name = name " " w[i]
    gsub(/[(),;:"]/, "", addr); sub(/[.]+$/, "", addr)
  }
  gsub(/"/, "", name); name = norm(name); addr = norm(addr)
  if (addr != "" && ai_addr(addr)) return 1
  if (tool(name)) return 1
  if (!(name in NEED)) return 0
  if (masked) return 1
  if (addr == "") return 1
  # A name a person can have: with a noreply address, or any address at a tool domain (UAK-381).
  at = index(addr, "@"); if (!at) return 0
  return substr(addr, 1, at - 1) == "noreply" || substr(addr, 1, at - 1) == "no-reply" || (substr(addr, at + 1) in TOOLDOMAIN)
}
# Every identity of a trailer value (UAK-381): another trailer key inside the value starts one, and so does what
# follows the > of an address ("Ana <a@x.org>, Co-authored-by: Claude <…>", "Ana <a@x.org>, Claude <…>").
function idents(v,   n, s, i, x) {
  if (index(v, "-by")) gsub(/(co-authored-by|co-developed-by|signed-off-by)[ \t]*:/, T_SEP, v)
  if (index(v, ">")) gsub(/>/, ">" T_SEP, v)
  n = split(v, s, T_SEP)
  if (identity(n ? s[1] : "")) return 1
  for (i = 2; i <= n; i++) {
    x = s[i]; sub(/^[ \t,;&+]+/, "", x); sub(/^and /, "", x); sub(/[ \t,;.]+$/, "", x)
    if (x != "" && identity(x)) return 1
  }
  return 0
}
# In a "Generated with" line an emoji or another symbol is decoration, read as a space (UAK-381): U+2000..U+303F, the
# variation selectors U+FE00..U+FE0F and U+1F000..U+1FFFF, by their UTF-8 bytes; letters of any script stay.
function deco(s,   out, i, n, b, b2, need, j, k, st) {
  out = ""; n = length(s); st = 1; i = 1
  while (i <= n) {
    b = substr(s, i, 1); b = (b in ORD) ? ORD[b] : 0
    if (b < 226) { i++; continue }
    b2 = substr(s, i + 1, 1); b2 = (b2 in ORD) ? ORD[b2] : 0
    if (!(b == 226 || (b == 227 && b2 == 128) || (b == 239 && b2 == 184) || (b == 240 && b2 == 159))) { i++; continue }
    need = (b < 240) ? 2 : 3
    for (j = 1; j <= need && i + j <= n; j++) { k = substr(s, i + j, 1); k = (k in ORD) ? ORD[k] : 0; if (k < 128 || k > 191) break }
    out = out substr(s, st, i - st) " "; i += j; st = i
  }
  return out substr(s, st)
}
function trimp(x) {
  while (x != "" && index(T_PUNCT, substr(x, 1, 1))) x = substr(x, 2)
  while (x != "" && index(T_PUNCT, substr(x, length(x), 1))) x = substr(x, 1, length(x) - 1)
  return x
}
# A word after the tool of a "Generated with" line (UAK-381): 0 no word (punctuation, an emoji short code), 1 a plain
# word, 2 a word that keeps the line a footer: a link with or without a scheme (a /,
# so ://, or a dot between letters, so www.x and claude.ai), an address, a digit (a version, a number, #1, 1M), a bracket, a tool, a model, a
# maker or a product word (TOOL, NEED, T_GW; also as Cursor\047s and Anthropic-made), or via, at, from, on, using, with, in, for.
function sword(x,   c, n, p, i) {
  if (x ~ /^:[a-z0-9_+-]+:$/) return 0
  if (index(x, "/") || index(x, "@") || x ~ /[0-9]/ || x ~ /[a-z][.][a-z]/) return 2
  for (i = 1; i <= 8; i++) if (index(x, substr("[](){}<>", i, 1))) return 2
  c = trimp(x); if (c == "") return 0
  n = length(c); if (n > 2 && substr(c, n - 1) == T_Q "s") c = substr(c, 1, n - 2)
  if ((c in T_GW) || (c in TOOL) || (c in NEED)) return 2
  n = split(c, p, "-")
  for (i = 1; n > 1 && i <= n; i++) if ((p[i] in T_GW) || (p[i] in TOOL) || (p[i] in NEED)) return 2
  return 1
}
# 1: the line is "Generated with/by/using TOOL" and what follows the tool is no sentence. A sentence is three words or
# more, none of them a 2 of sword(); anything less is the footer, refused. When in doubt it is refused.
function generated(g,   rest, e, name, after, n, m, w, a, s, k, i, cand, t, K, P, br, words) {
  g = norm(g)
  while (g != "" && substr(g, 1, 1) !~ /[a-z0-9#]/) g = substr(g, 2)
  if (g !~ /^generated (with|by|using) /) return 0
  rest = g; sub(/^generated (with|by|using) /, "", rest)
  if (length(rest) > 1024) rest = substr(rest, 1, 1024)
  rest = norm(deco(unmask(rest)))
  while (rest != "" && index("*_`\" ", substr(rest, 1, 1))) rest = substr(rest, 2)
  br = 0
  if (substr(rest, 1, 1) == "[") { e = index(rest, "]"); if (!e) return 0; name = substr(rest, 2, e - 2); after = substr(rest, e + 1); br = 1 }
  else { name = rest; after = "" }
  n = split(name, w, " "); m = split(after, a, " ")
  for (i = 1; i <= m; i++) w[n + i] = a[i]
  s = 1; while (s <= n && (trimp(w[s]) == "" || w[s] ~ /^:[a-z0-9_+-]+:$/)) s++
  # The tool is the words s..K: the longest name of TOOL or NEED (or a [bot] account), or the shortest run that a
  # pattern of tool() takes (claude opus, gpt-5), whichever ends later.
  cand = ""; K = 0; P = 0
  for (k = s; k <= n && k < s + 6; k++) {
    cand = (k == s) ? w[k] : cand " " w[k]; t = trimp(cand)
    if ((t in TOOL) || (t in NEED) || bot(cand) || bot(t)) K = k
    if (!P && tool(t)) P = k
  }
  if (P > K) K = P
  if (!K) return 0
  # More words inside the [ ] of the name are words in brackets.
  if (br && K < n) return 1
  words = 0
  for (i = K + 1; i <= n + m; i++) { t = sword(w[i]); if (t == 2) return 1; words += t }
  return (words < 3) ? 1 : 0
}
# One line alone. It leaves what the continuation needs: T_K (a co-author, co-developer or sign-off key starts the
# line), T_V (its value), T_T (the line as read) and T_IND (it starts with a blank and holds more).
function ai_one(line,   t, c, key, u) {
  t = tolower(nz(line)); sub(/[ \t\r]+$/, "", t)
  T_IND = (t ~ /^[ \t]+[^ \t]/) ? 1 : 0; sub(/^[ \t]+/, "", t)
  T_T = t; T_K = 0; T_V = ""
  c = index(t, ":")
  if (c > 1) {
    key = substr(t, 1, c - 1); sub(/[ \t]+$/, "", key)
    if (key == "claude-session" || key == "link to devin run") return 1
    if (key == "co-authored-by" || key == "co-developed-by" || key == "signed-off-by") { T_K = 1; T_V = substr(t, c + 1); return idents(T_V) }
  }
  u = t
  if (u ~ /^<?https?:\/\/(www\.)?claude\.ai\/code\/session_[^ \t]*$/) return 1
  return index(t, "generated") ? generated(t) : 0
}
# A line, after the lines before it (UAK-381): git reads a line that starts with a blank as the trailer above continued
# (folded), so the identity may be on the next lines ("Co-Authored-By:" and then " Claude <noreply@…>"). The lines of
# one text come here in order. A fold is read for 20 lines and 2000 bytes; a blank line, a line at column 0 or the end
# of the text ends it, and only then is the joined trailer judged, as git would read it unfolded: "Co-authored-by:",
# " Claude", " <ana@example.org>" is Claude <ana@example.org>, a person. A key line that is refused alone is refused at
# once, as before. T_C: this line continued a trailer. T_E: a fold ended before this line and its joined trailer is a
# hit. The reader calls ai_fold() where a text ends. A caller that has no end to call it at (mode guard, which hands
# over one line at a time) is answered at the continuation line as soon as the lines read so far name a tool (T_J).
function ai_fold(   r) { r = (T_PEND && idents(T_PV)) ? 1 : 0; T_PEND = 0; T_ON = 0; return r }
function ai_line(line,   own) {
  own = ai_one(line); T_C = 0; T_J = 0; T_E = 0
  if (T_ON && !T_K && T_IND && T_PN < 20 && length(T_PV) + length(T_T) <= 2000) {
    T_PN++; T_C = 1; T_PV = T_PV " " T_T
    if (mode != "guard") { if (!T_HIT) T_PEND = 1 }
    else if (!own && !T_HIT && idents(T_PV)) { T_HIT = 1; T_J = 1; return 1 }
    return own
  }
  T_E = ai_fold()
  if (T_K) { T_ON = 1; T_HIT = own; T_PV = T_V; T_PN = 0 }
  return own
}
function hit(pre, n, line) { hits++; if (hits <= MAXHITS) printf "  %sline %d: %s\n", pre, n, clean(line) }
# The allow-list of what is printed: see the head of this file.
function clean(s,   out, i, n, c, b, b2, k, need, j, ok, chars) {
  out = ""; n = length(s); chars = 0; i = 1
  while (i <= n) {
    if (chars >= MAXC) { out = out "..."; break }
    c = substr(s, i, 1); b = (c in ORD) ? ORD[c] : 0; chars++
    if (b >= 32 && b < 127) { out = out c; i++; continue }
    if (b == 9) { out = out " "; i++; continue }
    if (b < 194 || b > 244) { out = out "?"; i++; continue }
    need = (b < 224) ? 1 : ((b < 240) ? 2 : 3); ok = (i + need <= n)
    for (j = 1; ok && j <= need; j++) { k = substr(s, i + j, 1); k = (k in ORD) ? ORD[k] : 0; if (k < 128 || k > 191) ok = 0 }
    if (ok) {
      b2 = ORD[substr(s, i + 1, 1)]
      if ((b == 224 && b2 < 160) || (b == 237 && b2 > 159) || (b == 240 && b2 < 144) || (b == 244 && b2 > 143)) ok = 0
    }
    if (!ok) { out = out "?"; i++; continue }
    c = substr(s, i, need + 1); i += need + 1
    if ((b == 194 && b2 < 160) || (c in HIDE)) c = "?"
    out = out c
  }
  return out
}
function b3(x, y, z) { return sprintf("%c%c%c", x, y, z) }
BEGIN {
  for (i = 1; i < 256; i++) ORD[sprintf("%c", i)] = i
  MAXC = 200; MAXHITS = 20
  B194 = sprintf("%c", 194); B225 = sprintf("%c", 225); B226 = sprintf("%c", 226); B227 = sprintf("%c", 227); B239 = sprintf("%c", 239)
  B206 = sprintf("%c", 206); B207 = sprintf("%c", 207); B208 = sprintf("%c", 208); B209 = sprintf("%c", 209)
  B210 = sprintf("%c", 210); B211 = sprintf("%c", 211); B212 = sprintf("%c", 212)
  # Spaces: U+00A0, U+2000..U+200A, U+202F, U+205F, U+3000.
  NSP = 0; SPC[++NSP] = sprintf("%c%c", 194, 160)
  for (i = 128; i <= 138; i++) SPC[++NSP] = b3(226, 128, i)
  SPC[++NSP] = b3(226, 128, 175); SPC[++NSP] = b3(226, 129, 159); SPC[++NSP] = b3(227, 128, 128)
  # Removed: U+00AD, U+180E, U+200B..U+200F, U+202A..U+202E, U+2060..U+2064, U+2066..U+2069, U+FEFF.
  NDEL = 0; DEL[++NDEL] = sprintf("%c%c", 194, 173); DEL[++NDEL] = b3(225, 160, 142); DEL[++NDEL] = b3(239, 187, 191)
  for (i = 139; i <= 143; i++) DEL[++NDEL] = b3(226, 128, i)
  for (i = 170; i <= 174; i++) DEL[++NDEL] = b3(226, 128, i)
  for (i = 160; i <= 164; i++) DEL[++NDEL] = b3(226, 129, i)
  for (i = 166; i <= 169; i++) DEL[++NDEL] = b3(226, 129, i)
  for (i = 1; i <= NSP; i++) HIDE[SPC[i]] = 1
  for (i = 1; i <= NDEL; i++) HIDE[DEL[i]] = 1
  HIDE[b3(226, 128, 168)] = 1; HIDE[b3(226, 128, 169)] = 1
  # FOLD: Cyrillic and Greek letters that look like Latin ones, as "lead second latin".
  n = split("208 176 a|208 181 e|208 190 o|209 129 c|209 128 p|209 133 x|209 131 y|209 150 i|209 149 s|209 152 j|212 129 d|210 187 h|211 143 l|208 144 a|208 146 b|208 149 e|208 154 k|208 156 m|208 157 h|208 158 o|208 160 p|208 161 c|208 162 t|208 165 x|208 134 i|208 136 j|208 133 s|206 191 o|206 177 a|206 181 e|207 129 p|206 189 v|207 132 t|206 185 i|206 186 k|207 133 u|206 145 a|206 146 b|206 149 e|206 150 z|206 151 h|206 153 i|206 154 k|206 156 m|206 157 n|206 159 o|206 161 p|206 164 t|206 167 x|206 165 y", w, "|")
  NFOLD = 0
  for (i = 1; i <= n; i++) { split(w[i], p, " "); FOLDK[++NFOLD] = sprintf("%c%c", p[1] + 0, p[2] + 0); FOLDV[NFOLD] = p[3] }
  n = split("claude code|claude-code|cursor|cursor agent|cursoragent|cursor-agent|copilot|github copilot|copilot agent|copilot coding agent|copilot-swe-agent|devin ai|devin-ai|devin-ai-integration|codex|codex cli|openai codex|chatgpt|chatgpt codex|gemini cli|gemini code assist|google gemini|google jules|windsurf|windsurf cascade|sourcegraph amp|amazon q|amazon q developer|q developer|openhands|opencode|roo code|tabnine|coderabbit", w, "|")
  NLPT = 0
  for (i = 1; i <= n; i++) { TOOL[w[i]] = 1; lpt(w[i]) }
  n = split("claude|devin|jules|kiro|gemini|aider|amp|cascade|sweep|qodo|cline|codegen", w, "|"); for (i = 1; i <= n; i++) { NEED[w[i]] = 1; lpt(w[i]) }
  # GitHub accounts "NAME[bot]" of AI coding tools only (dependabot[bot], renovate[bot], github-actions[bot] and every
  # other bot pass): the owner of the app read from the GitHub API (GET /apps/NAME, 2026-12-03), or the account seen next to
  # the own line of the tool in public commits. The source of each name is in the note of UAK-247 and the test table.
  n = split("copilot|github-copilot|copilot-swe-agent|claude|cursor|cursoragent|devin-ai-integration|chatgpt-codex-connector|gemini-code-assist|google-labs-jules|kiro-agent|amazon-q-developer|coderabbitai|codegen-sh|factory-droid|openhands-ai|windsurf-bot|sweep-ai|sweep-ai-deprecated|aider|amp", w, "|")
  for (i = 1; i <= n; i++) { BOT[w[i]] = 1; lpt(w[i]) }
  # A local part at a tool domain: the tool words are the words of the three lists above (three letters or more) and
  # the model words; SV are the service words.
  lpt("opus sonnet haiku fable instant gpt")
  NSV = split("bot|agent|noreply|no|reply|ai|code|assistant|app|action|actions", SV, "|")
  n = split("anthropic.com|cursor.com|cursor.sh|openai.com|cognition.ai|cognition-labs.com|devin.ai|aider.chat|ampcode.com", w, "|")
  for (i = 1; i <= n; i++) TOOLDOMAIN[w[i]] = 1
  T_SEP = sprintf("%c", 31); T_Q = sprintf("%c", 39); T_PUNCT = "[](){}<>.,;:!?*_`|~+=&/\\-\"" T_Q
  # Words that end a sentence after "Generated with TOOL": model, product and maker words, and the words that link a tool to where it ran.
  n = split("code|opus|sonnet|haiku|fable|instant|ai|cli|agent|assistant|pro|flash|ultra|mini|max|web|desktop|mobile|app|action|actions|extension|plugin|bot|model|llm|gpt|anthropic|openai|google|github|microsoft|amazon|cognition|via|at|from|on|using|with|in|for", w, "|")
  for (i = 1; i <= n; i++) T_GW[w[i]] = 1
  SCISSORS = "------------------------ >8 ------------------------"
  HDR = sprintf("%c", 30) tag " "
  # mode tag: the output of `git cat-file tag` on stdin, tag the name; only the message (after the header) is read.
  if (mode == "tag") sha = "tag " clean(tag) " "
}
mode == "clean" { print clean($0); next }
mode == "log" && index($0, HDR) == 1 { if (ai_fold()) hit(sha, pln, pline); sha = clean(substr($0, length(HDR) + 1)) " "; ln = 0; stop = 0; next }
mode == "tag" && !tbody { if ($0 ~ /^\r?$/) tbody = 1; next }
{
  ln++
  if (stop) next
  line = $0; sub(/\r$/, "", line)
  if (mode == "msg" && index(line, SCISSORS) && line !~ /^[ \t]*[A-Za-z0-9]/) { stop = 1; next }
  h = ai_line(line)
  # A folded trailer is shown joined, at the line of its key, when the fold has ended.
  if (T_E) hit(sha, pln, pline)
  if (T_K) { pln = ln; pline = line } else if (T_C) { x = line; sub(/^[ \t]+/, "", x); pline = pline " " x }
  if (h) hit(sha, ln, line)
}
END { if (ai_fold()) hit(sha, pln, pline); if (hits > MAXHITS) printf "  and %d more\n", hits - MAXHITS; exit hits ? 1 : 0 }'

trailers_scan_text() { LC_ALL=C awk -v mode="${1:-text}" -v tag= "$TRAILERS_AWK"; }

# The commit header carries a tag nobody can know when writing a message, so a message line cannot pose as a header.
trailers_scan_revs() {
  local tag="uak$$.${RANDOM:-0}.$(date +%s 2>/dev/null)"
  git -c log.showSignature=false log --no-color --format="%x1e$tag %h%n%B" "$@" | LC_ALL=C awk -v mode=log -v tag="$tag" "$TRAILERS_AWK"
}

trailers_clean() { LC_ALL=C awk -v mode=clean -v tag= "$TRAILERS_AWK"; }

trailers_zeros() { case "$1" in *[!0]*) return 1;; *) return 0;; esac; }

# UAK_KEEP_AI_LINE=1: kept on purpose, one log line per named line (WHAT is commit or push), as shown: cleaned and cut.
trailers_keep() {
  [ "${UAK_KEEP_AI_LINE:-}" = 1 ] || return 1
  local gd= now= who= l=
  gd=$(git rev-parse --git-common-dir 2>/dev/null) || gd=
  now=$(date +%s 2>/dev/null); who=$(printf '%s' "${UAK_HUMAN:-${UAK_AGENT:-human}}" | LC_ALL=C tr -cd 'A-Za-z0-9._@+-')
  if [ -n "$gd" ]; then
    while IFS= read -r l; do printf '%s %s %s %s\n' "$now" "${who:-human}" "$1" "${l#  }"; done <<EOF >> "$gd/uak-ai-line.log"
$2
EOF
  fi
  printf '%s\n' "UAK_KEEP_AI_LINE=1: the $1 keeps a line that names an AI tool, on purpose; logged in ${gd:-.git}/uak-ai-line.log" >&2
  return 0
}

trailers_msg() {
  local f=${1:-} hits=
  [ -f "$f" ] || { printf '%s\n' "trailers.sh msg: no file ${f:-given}" >&2; return 2; }
  hits=$(trailers_scan_text msg < "$f") && return 0
  trailers_keep commit "$hits" && return 0
  printf '%s\n' "This commit message names an AI tool as a co-author or as its source; the kit keeps those lines out of the project's history:" \
    "$hits" \
    "Remove the line and commit again (the message is kept in $f)." \
    "Such a line is refused wherever it is in the message, indented or in a code block too (a '?' above stands for a hidden or control character). To quote one as an example, put it inside a sentence: only a line that starts with the trailer, or holds only \"Generated with …\" or a session link, is refused." \
    "To stop the tool writing it, turn its attribution off in the tool's settings. Claude Code: \"attribution\" in .claude/settings.json (the kit installs it; bash install.sh --update adds it to an older project); an instruction in the project or the session can still make it write the line, and this hook refuses it then too." \
    "A human who wants the line on purpose: UAK_KEEP_AI_LINE=1 git commit … (logged)." >&2
  return 1
}

trailers_range() {
  local base=${1:-} tip=${2:-} hits=
  git rev-parse -q --verify "$tip^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $(printf '%s' "$tip" | trailers_clean) is not a commit" >&2; return 2; }
  if [ -z "$base" ] || trailers_zeros "$base"; then set -- "$tip" --not --remotes
  else
    git rev-parse -q --verify "$base^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $(printf '%s' "$base" | trailers_clean) is not a commit" >&2; return 2; }
    set -- "$base..$tip"
  fi
  hits=$(trailers_scan_revs "$@") && return 0
  printf '%s\n' "These commits name an AI tool as a co-author or as their source:" "$hits" >&2
  return 1
}

# git's pre-push lines on stdin: "<local ref> <local sha> <remote ref> <remote sha>". What is read: the commits each
# pushed ref brings that no remote-tracking ref of this clone has, nor the remote's current tip; so history the remote
# already has (old commits from before the kit) never blocks a push, and a thousand new commits are one git log. A
# deletion sends nothing; a force push sends its rewritten commits, read so. A pushed tag is read twice: the commits it
# brings, through the commit it names, like a branch; and, when it is annotated, its own message and the message of
# every tag it names (5 deep), also when the remote already has its commit. The tagger of a tag is not read.
trailers_pre_push() {
  local refs= lref= lsha= rref= rsha= revs= nots= hits= base= bounds= out= rname= where= how=
  local obj= body= th= thits= tout= tname= tl= depth= bad= nl=
  nl=$(printf '\nx'); nl=${nl%x}
  refs=$(cat)
  while read -r lref lsha rref rsha; do
    [ -n "${rref:-}" ] && ! trailers_zeros "${lsha:-0}" || continue
    case "$rref" in refs/tags/*)
      # UAK-381: an annotated tag has a message of its own, which no git log of commits shows: it is read here, and the
      # message of a tag it names (5 deep at most). A lightweight tag is its commit: nothing more is started for it.
      # The tag is called as this clone calls it (refs/tags/a:refs/tags/other sends the local a; other may not exist).
      tl=${rref#refs/tags/}; tname=; case "$lref" in refs/tags/*) tl=${lref#refs/tags/}; tname=$tl;; esac
      obj=$lsha; lsha=$(git rev-parse -q --verify "$obj^{commit}" 2>/dev/null) || lsha=
      th=; depth=0
      while [ "$obj" != "$lsha" ] && [ "$depth" -lt 5 ] && body=$(git cat-file tag "$obj" 2>/dev/null); do
        th="$th${th:+$nl}$(printf '%s\n' "$body" | LC_ALL=C awk -v mode=tag -v tag="$tl" "$TRAILERS_AWK")"
        obj=${body#object }; obj=${obj%%[!0-9a-f]*}; depth=$((depth + 1))
      done
      if [ -n "$th" ]; then
        thits="$thits${thits:+$nl}$th"
        # The name goes into a command only when it is a local tag's and a shell reads it as one plain word.
        case "$tname" in ''|-*|*[!A-Za-z0-9._/@+-]*) tname='<the tag>';; esac
        tout="$tout$nl$(printf '%s' "$rref" | trailers_clean) (the tag's own message):$nl$th$nl  An annotated tag carries a message, and this one holds the line. Write the tag again without it:$nl    git tag -f -a $tname -m \"<the message, without the line>\" $tname^{}$nl  (a local move: the tag still names the same commit), then push again."
      fi
      [ -n "$lsha" ] || continue;;
    esac
    revs="$revs $lsha"
    trailers_zeros "${rsha:-0}" || ! git cat-file -e "$rsha^{commit}" 2>/dev/null || nots="$nots $rsha"
  done <<EOF
$refs
EOF
  [ -n "$revs$thits" ] || return 0
  # shellcheck disable=SC2086 # object names, one word each
  [ -z "$revs" ] || hits=$(trailers_scan_revs $revs --not --remotes $nots) || bad=1
  [ -n "$bad$thits" ] || return 0
  trailers_keep push "$hits${hits:+${thits:+$nl}}$thits" && return 0
  # Only now, on the way out: which ref brought which line, and the commit each one can be rewritten from.
  while read -r lref lsha rref rsha; do
    [ -n "$bad" ] || continue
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
    rname=$(printf '%s\n%s' "$rref" "${lref#refs/heads/}" | trailers_clean)
    tname=${rref#refs/tags/}; case "$lref" in refs/tags/*) tname=${lref#refs/tags/};; esac
    how="git rebase -i $base    then mark each commit above 'reword' and delete the line (each commit keeps its author and date)"
    case "$rref" in
      refs/tags/*)
        if trailers_zeros "${rsha:-0}"; then where="  The tag points at these commits, which are not on the remote yet: on the branch that holds them,"
        else where="  The tag points at these commits: on the branch that holds them,"; fi
        out="$out
${rname%%
*}:
$hits
$where
    $how;
  then point the tag at the new commit (git tag -f $(printf '%s' "$tname" | trailers_clean) <new commit>, a local move) and push again.";;
      *)
        case "$lref" in refs/heads/*) where="On ${rname#*
}:";; *) where="On the branch that holds them:";; esac
        out="$out
${rname%%
*} (from ${rname#*
}):
$hits
  These commits are not on the remote yet, so rewriting them needs no force-push. $where
    $how; or, as one commit (a squash: the commits' own authors and dates are lost, the new one is yours, dated now):
    git reset --soft $base && git commit -m \"<the message, without the line>\"
  then push again.";;
    esac
  done <<EOF
$refs
EOF
  printf '%s\n' "pre-push: what is about to be pushed names an AI tool as a co-author or as its source; the kit keeps those lines out of the project's history ('?' stands for a hidden or control character).$out$tout" \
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
