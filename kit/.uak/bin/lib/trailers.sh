#!/usr/bin/env bash
# The one list of lines that name an AI tool as a commit's co-author or as its source (UAK-247). Why (harvest of
# 2026-12-03): 10 of the 19 public repositories that use the kit carry them (Claude, Cursor, Devin), and a team redid a
# 20-commit branch by hand to remove them. The hooks (commit-msg, pre-push), the guard (UAK-248) and CI (UAK-249) all
# ask this file, so the list lives here only.
#
# The rule, line by line (blanks before it, a CR after it and letter case do not matter):
#   - a Co-authored-by, Co-developed-by or Signed-off-by trailer whose identity is a tool's: a known tool address
#     (noreply@anthropic.com, cursoragent@cursor.com, N+Copilot@users.noreply.github.com …, with or without <>; at a
#     tool's own maker every address that starts with its name, claude… at anthropic.com, codex… at openai.com, devin…
#     at Cognition's: a person's too, claude.bernard@anthropic.com, whose way out is UAK_KEEP_AI_LINE=1, below), the
#     GitHub `[bot]` account of an AI coding tool (the list BOT below, as the name or in the address; dependabot[bot],
#     renovate[bot], github-actions[bot], a release bot and any other bot pass: they are not AI tools), or a name:
#       refused by the name alone (TOOL, and the patterns in tool()): product names nobody is called, Cursor, Copilot,
#       GitHub Copilot, Codex, ChatGPT, Windsurf, Devin AI, Claude Code, Claude with a model word or a version (Claude
#       Opus 5.5, Claude Sonnet), Claude AI, Claude (Anthropic), Claude by Anthropic, Anthropic, GPT-5, Gemini Pro …;
#       refused only with no address, a noreply address or a tool's address (NEED): a first name or a common word a
#       person can be called, Claude, Devin, Jules, Kiro, Gemini, Aider, Amp, Cascade, Sweep, Qodo, Cline, Codegen; so
#       `Claude <claude.dupont@example.org>`, `Amp <amp@example.com>` and `Claude Monet <…>` pass (never a substring);
#     every identity of the value is read (a second co-author after the first, with its key or without; in the first
#     65536 bytes), and so is a trailer folded over the next lines, which start with a blank: it is judged joined, when
#     the fold ends (20 lines and 2000 bytes at most), and shown at the line of its key. In a commit message file a
#     comment line (#) inside the fold does not end it (git strips the line). The guard reads no fold: it has one line
#     at a time, and judges each alone (the commit-msg hook reads the message after it). All of a text, a range or a push
#     has 65536 bytes for these readings and the decoration below (T_LEFT; each awk of the guard a tenth); past them each
#     line is judged by its first identity alone, a footer as it is written, and what those refuse is refused to the last
#     line. A further identity or a joined trailer over 1024 bytes is not judged (ask());
#   - a Claude-Session (or "Link to Devin run") trailer, whatever its value;
#   - a whole line that is only "Generated with/by/using TOOL" (a name of TOOL or NEED), with or without a link in
#     brackets, and any line that starts "Generated with" and a tool that tool() takes by its first words (Claude
#     Code, Claude Opus, GPT-5), whatever follows: no sentence passes there ("Generated with Claude Code and then
#     reviewed by me" is refused; "I used Claude Code and reviewed it" was never read). Blanks of any kind between the
#     words, an emoji or another symbol before or after the tool, an emoji short code (:robot:) and the marks of
#     emphasis (* _ `) around it are decoration and change nothing (in the first 1024 bytes after the words);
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
  name = norm(name); name = unmask(name); sub(/[ .!:]+$/, "", name)
  return tool(name) || (name in NEED)
}
# The two readings below (UAK-381) are asked only of what identity() and generated() let pass: they add refusals and take
# none away. They share one budget, T_LEFT, 65536 bytes for everything one awk reads (a message, a file, all the commits of
# a range, newest first; trailers_pre_push hands it on from one awk to the next, so a push has one): each pays for what it
# reads and none starts when it is spent, and then every later line gets the answer of main alone. Main never pays and never
# stops. A budget for each commit would not do: a range of 200 commits of 25 KB of > then took 2.3 s more than on main.
# A value with one plain identity ("Ana <a@x.org>", which identity() has judged) holds no other: it is not read again and
# pays nothing, so a long history of sign-offs does not spend the budget.
# Mode guard: a tenth of it, 6553 bytes, for each awk, because one command can start ten and they hand nothing on: the guard
# reads the text of the command with one and each file it names with one more, four at most (commit_text), and reads a
# command that holds a \t or a \r twice when the first reading found nothing.
function plain(v) {
  if (index(v, T_SEP)) return 0
  if (!index(v, ">")) return !index(v, ":")
  return v ~ /^[ \t]*[^ \t,;&+>:][^>:]*>[ \t]*$/ && v !~ /^[ \t]*and[ \t]/ && !index(v, "..")
}
# The one door from the new readings to the functions of main, which cost the square of a run of mixed punctuation where a
# pattern is tied to the end (64 KB of ".," took 10 s). What goes in is at most 1024 bytes (after the words of a footer,
# pre); a longer piece is not asked. Before that each run of blanks and each run of dots is one, and four or more of blank
# . ! : in a row, whatever their mix, are " . " (generated() drops it at the end of a name, as it would the run), with a
# , or ; among them " ; ". No name of the lists holds either, so a person does not become a tool by it.
function ask(x, pre) {
  gsub(/[ \t]+/, " ", x); gsub(/[.]+/, ".", x)
  if (x ~ /[ .,;:!][ .,;:!][ .,;:!][ .,;:!]/) {
    gsub(/[ .!:][ .!:][ .!:][ .!:]+/, " . ", x); gsub(/[ .,;:!][ .,;:!][ .,;:!][ .,;:!]+/, " ; ", x)
  }
  if (length(x) > 1024) return 0
  return (pre != "") ? generated(pre norm(x)) : identity(x)
}
# The other identities of a trailer value: another trailer key inside the value starts one, and so does what follows the >
# of an address ("Ana <a@x.org>, Co-authored-by: Claude <…>", "Ana <a@x.org>, Claude <…>"). In its first 65536 bytes, or
# what is left of the budget; an identity that the bound cuts is not read. The end of each identity is found from its last
# byte, in steps of 1024, 32 and 1: a pattern tied to the end costs the square of a run, and so does one byte at a time in
# an awk that measures the string at each substr (macOS).
function idents(v,   n, s, i, x, l, k, cut) {
  if (T_LEFT <= 0 || plain(v)) return 0
  cut = (length(v) > T_LEFT); if (cut) v = substr(v, 1, T_LEFT)
  T_LEFT -= length(v) + 8
  gsub(/[ \t]+/, " ", v)
  gsub(/(co-authored-by|co-developed-by|signed-off-by) ?:/, T_SEP, v); gsub(/>/, ">" T_SEP, v)
  n = split(v, s, T_SEP); if (n < 2) return 0
  if (cut) n--
  for (i = 1; i <= n; i++) {
    x = s[i]; sub(/^[ ,;&+]+/, "", x); sub(/^and /, "", x)
    l = length(x)
    if (l && index(" ,;.", substr(x, l, 1))) for (k = 1024; k; k = int(k / 32)) while (l >= k && substr(x, l - k + 1, k) !~ /[^ ,;.]/) l -= k
    if (l && x ~ /[a-z]/ && ask(substr(x, 1, l))) return 1
  }
  return 0
}
function named(v) { return identity(v) || idents(v) }
# A "Generated with" line without its decoration, for generated(): blanks of any number and kind between the words and,
# after them, an emoji or another symbol (U+2000..U+303F, U+FE00..U+FE3F, U+1F000..U+1FFFF, by their UTF-8 bytes; letters
# of any script stay), the marks of emphasis * _ ` (not inside a word) and an emoji short code (:robot:), each read as a
# blank. In the first 1024 bytes after the words; a z stands for what follows them, so no name ends where the bound cuts.
function decorated(g,   i, n, c, b, b2, out) {
  if (!match(g, /[a-z0-9#]/)) return 0
  g = substr(g, RSTART)
  if (!match(g, /^generated[ \t]+(with|by|using)/)) return 0
  g = substr(g, RLENGTH + 1, 1025); n = length(g); out = ""
  if (n > 1024) n = 1024
  T_LEFT -= RLENGTH + n
  for (i = 1; i <= n; i++) {
    c = substr(g, i, 1); b = (c in ORD) ? ORD[c] : 0
    if (index("*_`", c)) { if (i == 1 || substr(g, i - 1, 1) !~ /[a-z0-9]/ || substr(g, i + 1, 1) !~ /[a-z0-9]/) c = " " }
    else if (b >= 226) {
      b2 = substr(g, i + 1, 1); b2 = (b2 in ORD) ? ORD[b2] : 0
      if (b == 226 || (b == 227 && b2 == 128) || (b == 239 && b2 == 184) || (b == 240 && b2 == 159)) {
        c = " "; while (b2 >= 128 && b2 < 192) { i++; b2 = substr(g, i + 1, 1); b2 = (b2 in ORD) ? ORD[b2] : 0 }
      }
    }
    out = out c
  }
  gsub(/:[a-z0-9_+-]+:/, " ", out)
  if (out !~ /^[ \t]/) return 0
  return ask(out (length(g) > 1024 ? "z" : ""), "generated with ")
}
# A line, after the lines before it (UAK-381): git reads a line that starts with a blank as the trailer above continued
# (folded), so the identity may be on the next lines ("Co-Authored-By:" and then " Claude <noreply@…>"). The lines of
# one text come here in order. A line over 4096 bytes as written continues nothing. Every line is judged alone first; a key line that is refused alone is named at once and
# its fold is not read. A fold is read for 20 lines and 2000 bytes; a blank line, a line at column 0 or the end of the
# text ends it, and only then is the joined trailer judged, as git would read it unfolded: "Co-authored-by:", " Claude",
# " <ana@example.org>" is Claude <ana@example.org>, a person. Each line of a fold pays its length and 8 to the budget; no
# fold begins when that is spent, and one that is being read is dropped unjudged.
# T_ON: a fold may go on here (T_PV: the value so far, T_PN: its lines). For the reader, which clears them, and only when
# T_X is set: T_K, a key starts this line; T_C, this line continued a trailer; T_E, a fold ended before this line and its
# joined trailer is a hit. The reader calls ai_fold() where a text ends. Without a fold a line does no more here than on
# main but for one test: a text of 5 MB can be millions of lines.
# Mode guard reads no fold: the guard hands over one line at a time, of several texts, and has no end of a fold to
# judge at, so there every line is judged alone, as before UAK-381; the hook, the push and CI read the fold.
# Mode msg (a commit message file): a comment line (#) inside a fold is not there, as git strips it from the message.
function ai_fold(v, n) { return (n && T_LEFT > 0) ? (ask(v) || idents(v)) : 0 }
function ai_folded(line,   v, n, t, own) {
  v = T_PV; n = T_PN; T_ON = 0; own = ai_line(line); T_LEFT -= 8
  if (!T_K && T_LEFT > 0) {
    if (mode == "msg" && substr(line, 1, 1) == "#") { T_ON = 1; return own }
    t = (length(line) <= 4096) ? tolower(nz(line)) : ""
    if (t ~ /^[ \t]+[^ \t]/) {
      sub(/^[ \t]+/, "", t)
      if (n < 20 && length(v) + length(t) <= 2000) { T_LEFT -= length(t); T_ON = T_X = T_C = 1; T_PV = v " " t; T_PN = n + 1; return own }
    }
  }
  if (ai_fold(v, n)) T_X = T_E = 1
  return own
}
function ai_line(line,   t, c, key, u, own) {
  if (T_ON) return ai_folded(line)
  t = tolower(nz(line)); sub(/^[ \t]+/, "", t)
  c = index(t, ":")
  if (c > 1) {
    key = substr(t, 1, c - 1); sub(/[ \t]+$/, "", key)
    if (key == "claude-session" || key == "link to devin run") return 1
    if (key == "co-authored-by" || key == "co-developed-by" || key == "signed-off-by") {
      t = substr(t, c + 1); own = named(t)
      if (mode != "guard") { T_X = T_K = 1; if (!own && T_LEFT > 0) { T_ON = 1; T_PV = t; T_PN = 0 } }
      return own
    }
  }
  u = t; sub(/[ \t]+$/, "", u)
  if (u ~ /^<?https?:\/\/(www\.)?claude\.ai\/code\/session_[^ \t]*$/) return 1
  if (!index(t, "generated")) return 0
  if (index(t, "generated ") && generated(t)) return 1
  return (T_LEFT > 0) ? decorated(t) : 0
}
# The author or the committer of a commit (UAK-467), as "NAME <ADDRESS>": only the address is judged, with the test of the
# trailers, never the name. Git lets no < into a name nor > into an address. Shown as a line of the header of the commit, in
# the shape "SHA … line …: …" that the CI step of an installed project reads.
function ai_who(s,   a) {
  a = substr(s, index(s, "<") + 1); sub(/>$/, "", a)
  return ai_addr(unmask(tolower(nz(a))))
}
function who(roles, role, s) { hits++; if (hits <= MAXHITS) printf "  %sheader line %s: %s: %s is an AI tool\047s identity: set git config user.name and user.email to the person\047s\n", sha, roles, clean(s), role }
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
# What the way out of a push deletes: "SHA Nd;Nd;" for each commit with a line that is refused, as sed takes it. A trailer
# goes whole: a refused key at column 0 takes the lines folded under it (T_GONE), or they would join the trailer above.
function cut(from, to) {
  if (T_CUTSHA != sha) { T_PLAN = T_PLAN (T_PLAN == "" ? "" : "\n") sha; T_CUTSHA = sha }
  for (; from <= to; from++) T_PLAN = T_PLAN from "d;"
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
  for (i = 1; i <= n; i++) TOOL[w[i]] = 1
  n = split("claude|devin|jules|kiro|gemini|aider|amp|cascade|sweep|qodo|cline|codegen", w, "|"); for (i = 1; i <= n; i++) NEED[w[i]] = 1
  # GitHub accounts "NAME[bot]" of AI coding tools only (dependabot[bot], renovate[bot], github-actions[bot] and every
  # other bot pass): the owner of the app read from the GitHub API (GET /apps/NAME, 2026-12-03), or the account seen next to
  # the own line of the tool in public commits. The source of each name is in the note of UAK-247 and the test table.
  n = split("copilot|github-copilot|copilot-swe-agent|claude|cursor|cursoragent|devin-ai-integration|chatgpt-codex-connector|gemini-code-assist|google-labs-jules|kiro-agent|amazon-q-developer|coderabbitai|codegen-sh|factory-droid|openhands-ai|windsurf-bot|sweep-ai|sweep-ai-deprecated|aider|amp", w, "|")
  for (i = 1; i <= n; i++) BOT[w[i]] = 1
  n = split("anthropic.com|cursor.com|cursor.sh|openai.com|cognition.ai|cognition-labs.com|devin.ai|aider.chat|ampcode.com", w, "|")
  for (i = 1; i <= n; i++) TOOLDOMAIN[w[i]] = 1
  T_SEP = sprintf("%c", 31); T_LEFT = (mode == "guard") ? 6553 : 65536
  SCISSORS = "------------------------ >8 ------------------------"
  HDR = sprintf("%c", 30) tag " "
  # mode tag: the output of `git cat-file tag` on stdin, tag the name; only the message (after the header) is read.
  if (mode == "tag") { sha = "tag " clean(tag) " "; while ((getline line) > 0 && line !~ /^\r?$/) continue }
}
mode == "clean" { print clean($0); next }
mode == "log" && index($0, HDR) == 1 { if (T_ON && ai_fold(T_PV, T_PN)) { hit(sha, pln, pline); cut(pln, ln) } T_ON = T_GONE = 0; sha = clean(substr($0, length(HDR) + 1)) " "; ln = 0; stop = 0; T_WHO = 2; next }
# After the header of a commit, its author and then its committer; one line for a commit, which says who is the tool in it.
mode == "log" && T_WHO == 2 { T_WHO = 1; T_A = $0; T_AI = ai_who($0); next }
mode == "log" && T_WHO {
  T_WHO = 0; x = ai_who($0)
  if (T_AI) who(x ? "author and committer" : "author", "author", T_A); else if (x) who("committer", "committer", $0)
  next
}
{
  ln++
  if (stop) next
  line = $0; sub(/\r$/, "", line)
  if (mode == "msg" && index(line, SCISSORS) && line !~ /^[ \t]*[A-Za-z0-9]/) { stop = 1; next }
  h = ai_line(line); if (T_GONE && line !~ /^[ \t]+[^ \t]/) T_GONE = 0
  # A folded trailer is shown joined, at the line of its key, when the fold has ended.
  if (T_X) {
    if (T_E) { hit(sha, pln, pline); cut(pln, ln - 1) }
    if (T_K) { pln = ln; pline = line } else if (T_C) { x = line; sub(/^[ \t]+/, "", x); pline = pline " " x }
    if (h && T_K && line !~ /^[ \t]/) T_GONE = 1
    T_X = T_E = T_K = T_C = 0
  }
  if (h || T_GONE) cut(ln, ln)
  if (h) hit(sha, ln, line)
}
END { if (T_ON && ai_fold(T_PV, T_PN)) { hit(sha, pln, pline); cut(pln, ln) } if (hits > MAXHITS) printf "  and %d more\n", hits - MAXHITS; if (T_CUT && mode == "log") printf "%c%s", 30, T_PLAN; if (T_TELL && mode != "clean") printf "%c%d", 30, (T_LEFT > 0) ? T_LEFT : 0; exit hits ? 1 : 0 }'

trailers_scan_text() { LC_ALL=C awk -v mode="${1:-text}" -v tag= "$TRAILERS_AWK"; }

# The commit header carries a tag nobody can know when writing a message, so a message line cannot pose as a header. After it
# come the author and the committer, one line each (git keeps no newline in them), and then the message.
trailers_scan_revs() {
  local tag="uak$$.${RANDOM:-0}.$(date +%s 2>/dev/null)"
  git -c log.showSignature=false log --no-color --format="%x1e$tag %h%n%an <%ae>%n%cn <%ce>%n%B" "$@" | LC_ALL=C awk -v mode=log -v tag="$tag" "$TRAILERS_AWK"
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
  local f=${1:-} hits= rc=
  [ -f "$f" ] || { printf '%s\n' "trailers.sh msg: no file ${f:-given}" >&2; return 2; }
  hits=$(trailers_scan_text msg < "$f"); rc=$?
  [ "$rc" != 0 ] || return 0
  if [ "$rc" != 1 ] || [ -z "$hits" ]; then
    printf '%s\n' "This commit message could not be read (awk ended with status $rc), so nobody knows whether it names an AI tool; nothing was committed." \
      "Commit again (the message is kept in $f). If it happens again, the awk of this machine does not run the check (.uak/bin/lib/trailers.sh)." >&2
    return 1
  fi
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
  local base=${1:-} tip=${2:-} hits= rc=
  git rev-parse -q --verify "$tip^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $(printf '%s' "$tip" | trailers_clean) is not a commit" >&2; return 2; }
  if [ -z "$base" ] || trailers_zeros "$base"; then set -- "$tip" --not --remotes
  else
    git rev-parse -q --verify "$base^{commit}" >/dev/null 2>&1 || { printf '%s\n' "trailers.sh range: $(printf '%s' "$base" | trailers_clean) is not a commit" >&2; return 2; }
    set -- "$base..$tip"
  fi
  hits=$(trailers_scan_revs "$@"); rc=$?
  [ "$rc" != 0 ] || return 0
  if [ "$rc" != 1 ] || [ -z "$hits" ]; then
    printf '%s\n' "trailers.sh range: the messages of these commits could not be read (awk ended with status $rc), so nothing was checked" >&2; return 2
  fi
  printf '%s\n' "These commits name an AI tool as a co-author or as their source:" "$hits" >&2
  return 1
}

# In a push, what an awk printed (hits) into its lines (hits) and the budget it leaves (left). No number there, as when an
# awk was cut short: the budget is read as spent.
trailers_left() {
  local mark=$'\036' end=$'\n'
  hits=${hits:-}; left=${hits##*"$mark"}; case "$left" in ''|*[!0-9]*) left=0;; esac
  hits=${hits%"$mark"*}; hits=${hits%"$end"}
}

# git's pre-push lines on stdin: "<local ref> <local sha> <remote ref> <remote sha>". What is read: the commits each
# pushed ref brings that no remote-tracking ref of this clone has, nor the remote's current tip; so history the remote
# already has (old commits from before the kit) never blocks a push, and a thousand new commits are one git log. A
# deletion sends nothing; a force push sends its rewritten commits, read so. A pushed tag is read twice: the commits it
# brings, through the commit it names, like a branch; and, when it is annotated, its own message and the message of
# every tag it names (5 deep), also when the remote already has its commit. The tagger of a tag is not read.
trailers_pre_push() {
  local refs= lref= lsha= rref= rsha= revs= nots= hits= base= bounds= out= rname= where= how=
  local plan= author= committer= sha= what= drop= yet= theirs= me=
  local obj= gitrc= rs=$'\036' th= thits= tout= tname= tl= depth= bad= nl= rc= left=65536 all= unread= rest= l=
  # The budget of the new readings (T_LEFT) is one for the push: each awk that reads a tag or the commits ends its output
  # with RS and what is left, and the next one starts from there (this TRAILERS_AWK is what the functions called here see).
  local awk0="$TRAILERS_AWK"
  local TRAILERS_AWK="$awk0"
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
      while [ "$obj" != "$lsha" ] && [ "$depth" -lt 5 ]; do
        # A tag may name a tree or a blob, which has no message; a git that cannot tell is a message that cannot be read.
        l=$(git cat-file -t "$obj" 2>/dev/null) || l=tag
        [ "$l" = tag ] || break
        TRAILERS_AWK="$awk0${nl}BEGIN { T_TELL = 1; T_LEFT = $left }"
        # The message goes from git to awk and is never in a variable (5 MB of it took bash seconds). Printed: the first
        # line of the tag (the object it names), what awk says, and after one more RS how git and awk ended.
        hits=$(git cat-file tag "$obj" 2>/dev/null | {
          IFS= read -r l; printf '%s\n' "$l"; LC_ALL=C awk -v mode=tag -v tag="$tl" "$TRAILERS_AWK"
          }; printf '\036%s' "${PIPESTATUS[*]}")
        rc=${hits##*"$rs"}; hits=${hits%"$rs"*}; l=${hits%%"$nl"*}; hits=${hits#*"$nl"}
        gitrc=${rc% *}; rc=${rc#* }
        trailers_left
        if [ "$gitrc" != 0 ]; then
          hits=; unread="$unread$nl  $(printf '%s' "$rref" | trailers_clean) (the tag's own message): git ended with status $gitrc"
        elif [ "$rc" = 0 ]; then hits=
        elif [ "$rc" != 1 ] || [ -z "$hits" ]; then
          hits=; unread="$unread$nl  $(printf '%s' "$rref" | trailers_clean) (the tag's own message): awk ended with status $rc"
        fi
        th="$th${th:+${hits:+$nl}}$hits"
        obj=${l#object }; obj=${obj%%[!0-9a-f]*}; depth=$((depth + 1))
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
  [ -n "$revs$thits$unread" ] || return 0
  hits=; TRAILERS_AWK="$awk0${nl}BEGIN { T_TELL = 1; T_LEFT = $left }"
  # shellcheck disable=SC2086 # object names, one word each
  rc=0; [ -z "$revs" ] || { hits=$(trailers_scan_revs $revs --not --remotes $nots); rc=$?; }
  trailers_left
  if [ "$rc" = 1 ] && [ -n "$hits" ]; then bad=1; else hits=; fi
  if [ "$rc" != 0 ] && [ -z "$bad" ]; then unread="$unread$nl  the commits: awk ended with status $rc"; fi
  all=$hits; left=65536
  if [ -n "$unread" ]; then
    printf '%s\n' "pre-push: messages that this push sends could not be read, so nobody knows whether they name an AI tool; nothing was pushed:$unread" \
      "Push again. If it happens again, see what git cat-file says of the tag, or whether the awk of this machine runs the check (.uak/bin/lib/trailers.sh)." >&2
    [ -n "$bad$thits" ] || return 1
  fi
  [ -n "$bad$thits" ] || return 0
  [ -n "$unread" ] || { trailers_keep push "$hits${hits:+${thits:+$nl}}$thits" && return 0; }
  # Only now, on the way out: which ref brought which line, and the commit each one can be rewritten from.
  while read -r lref lsha rref rsha; do
    [ -n "$bad" ] || continue
    [ -n "${rref:-}" ] && ! trailers_zeros "${lsha:-0}" || continue
    case "$rref" in refs/tags/*) lsha=$(git rev-parse -q --verify "$lsha^{commit}" 2>/dev/null) || continue;; esac
    nots=
    trailers_zeros "${rsha:-0}" || ! git cat-file -e "$rsha^{commit}" 2>/dev/null || nots=$rsha
    # The second look has one budget of its own, shared by the refs.
    TRAILERS_AWK="$awk0${nl}BEGIN { T_TELL = T_CUT = 1; T_LEFT = $left }"
    # shellcheck disable=SC2086
    hits=$(trailers_scan_revs "$lsha" --not --remotes $nots); rc=$?
    trailers_left
    plan=${hits##*"$rs"}; hits=${hits%"$rs"*}; hits=${hits%"$nl"}
    [ "$rc" = 1 ] && [ -n "$hits" ] || continue
    if [ -n "$nots" ] && git merge-base --is-ancestor "$rsha" "$lsha" 2>/dev/null; then base=$(git rev-parse --short "$rsha")
    else
      # shellcheck disable=SC2086
      bounds=$(git rev-list --boundary "$lsha" --not --remotes $nots | sed -n 's/^-//p')
      # shellcheck disable=SC2086
      if [ -n "$bounds" ]; then base=$(git log --no-walk --format=%h $bounds | head -n 1); else base=--root; fi
    fi
    rname=$(printf '%s\n%s' "$rref" "${lref#refs/heads/}" | trailers_clean)
    tname=${rref#refs/tags/}; case "$lref" in refs/tags/*) tname=${lref#refs/tags/};; esac
    # A rebase makes the commits again, and a merge that holds an edit made by hand loses it in silence (review of
    # a92868307, UAK-467). So only what is refused is rewritten, the names and the lines of the messages: filter-branch
    # copies the tree of each commit. The commits are named by their ids and the lines by their numbers, never by a text.
    # This clone only knows what its remote-tracking branches hold: a commit pulled from refs/pull/N/head is listed as new
    # (review of 2cb61c446). So nothing here says a remote lacks it.
    author=; committer=; theirs=; l=; drop=; [ -z "$plan" ] || drop=', without the line'
    yet='No remote-tracking branch of this clone holds these commits; if no remote has them, rewriting them needs no force-push.'
    while IFS= read -r l; do
      l=${l#  }; sha=${l%% *}
      case "$sha" in ''|*[!0-9a-f]*) continue;; esac
      case "${l#* }" in
        "header line author and committer: "*) author="$author${author:+|}$sha*"; committer="$committer${committer:+|}$sha*";;
        "header line author: "*) author="$author${author:+|}$sha*"; theirs="$theirs$(git -c log.showSignature=false log --no-walk --format='%ce%x09%h (committer %cn <%ce>)' "$sha" --)$nl";;
        "header line committer: "*) committer="$committer${committer:+|}$sha*"; theirs="$theirs$(git -c log.showSignature=false log --no-walk --format='%ae%x09%h (author %an <%ae>)' "$sha" --)$nl";;
      esac
    done <<EOF
$hits
EOF
    if [ -n "$author$committer" ]; then
      # An address of a listed commit that is not user.email is shown, as an address: whose it is, nothing here can know. With
      # user.email unset or a tool's (the commit header rule of the scan decides), her own commits would be listed: no list.
      me=$(git config user.email) || me=
      if [ -z "$me" ] || ! printf '\036x a\n<%s>\n<>\n' "$me" | LC_ALL=C awk -v mode=log -v tag=x "$TRAILERS_AWK" > /dev/null; then theirs=
      else
        theirs=$(printf '%s' "$theirs" | UAK_ME=$me LC_ALL=C awk -F '\t' '
          tolower($1) != tolower(ENVIRON["UAK_ME"]) { sub(/^[^\t]*\t/, ""); if (++n <= 5) print }
          END { if (n > 5) printf "and %d more\n", n - 5 }' | trailers_clean | awk '{ printf "%s%s", (NR == 1 ? "" : (/^and [0-9]+ more$/ ? " " : ", ")), $0 }')
        [ -z "$theirs" ] || theirs="These commits also carry an address that is not this clone's user.email: $theirs. "
      fi
      l=" --env-filter 'n=\$(git config user.name); e=\$(git config user.email);"
      [ -z "$author" ] || l="$l case \$GIT_COMMIT in $author) GIT_AUTHOR_NAME=\$n; GIT_AUTHOR_EMAIL=\$e;; esac;"
      [ -z "$committer" ] || l="$l case \$GIT_COMMIT in $committer) GIT_COMMITTER_NAME=\$n; GIT_COMMITTER_EMAIL=\$e;; esac;"
      l="$l'"
    fi
    sha=$(git rev-parse --short "$lsha")
    if [ -z "$author$committer" ] && [ "${plan#*"$nl"}" = "$plan" ] && [ "${plan%% *}" = "$(git -c log.showSignature=false log --no-walk --format=%h "$lsha")" ]; then
      # The last commit alone: an amend with its own message less the line. --only leaves what is staged out of it, and the
      # test keeps another commit, checked out by mistake, from taking this message.
      what=${plan#* }; what=${what%;}
      how="Run this in that checkout (an agent that is refused it: a person runs it). It makes the last commit again without the line, with the same files (each commit keeps its author and date):$nl    [ \"\$(git rev-parse HEAD)\" = $lsha ] && git -c log.showSignature=false log -1 --format=%B | LC_ALL=C sed \"$what\" | git commit --amend --only --cleanup=whitespace -F -"
      how="$how$nl    Check it: git diff $sha HEAD    prints nothing, as no file changed. What is lost: the signature of a signed commit, unless git signs the new one."
    else
      if [ -n "$plan" ]; then
        l="$l --msg-filter 'export LC_ALL=C; case \$GIT_COMMIT in"
        while read -r me what; do l="$l $me*) sed \"${what%;}\";;"; done <<< "$plan"
        l="$l *) cat;; esac'"
      fi
      how="n the top folder of that checkout with nothing left to commit, run this one command (an agent that is refused it: a person runs it). It"
      if [ -z "$author$committer" ]; then how="I$how deletes only those lines: every file, merge, empty commit and the rest of each message stays as it is (each commit keeps its author and date)"
      else
        how="${theirs}Correct only commits that are yours.$nl    Then set git config user.name and user.email to the person's and, i$how rewrites only those names and addresses"
        if [ -z "$plan" ]; then how="$how: every file, merge, empty commit, message and date stays as it is"
        else how="$how, and deletes only those lines: every file, merge, empty commit, date and the rest of each message stays as it is"; fi
      fi
      how="$how:$nl    FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --original refs/before-$sha$l -- HEAD --not --remotes${nots:+ $(git rev-parse --short "$nots")}"
      how="$how$nl    Check it: git diff $sha HEAD    prints nothing, as no file changed (the commits as they were stay at refs/before-$sha).$nl    What is lost: the signature of a signed commit that is rewritten. A commit that a remote-tracking branch of this clone holds is not touched"
      # A line in a pushed commit has the way out of the CI step, with no force-push (rule 7 of AGENTS.md).
      if [ -z "$author$committer" ]; then how="$how, and this push is not refused for it: leave it there. If the check of a pull request names it, that check prints the way out: a new branch and a new pull request, no force-push."
      else how="$how: to correct that one the owner of its branch rewrites it and pushes with --force-with-lease."; fi
    fi
    case "$rref" in
      refs/tags/*)
        if trailers_zeros "${rsha:-0}"; then where="  The tag points at these commits, which are not on the remote yet: on the branch that holds them,"
        else where="  The tag points at these commits: on the branch that holds them,"; fi
        out="$out
${rname%%
*}:
$hits
$where
    $how
  Then point the tag at the new commit (git tag -f $(printf '%s' "$tname" | trailers_clean) <new commit>, a local move) and push again.";;
      *)
        case "$lref" in refs/heads/*) where="On ${rname#*
}:";; *) where="On the branch that holds them:";; esac
        out="$out
${rname%%
*} (from ${rname#*
}):
$hits
  $yet $where
    $how
    Or, as one commit (a squash: the commits' own authors and dates are lost, the new one is yours, dated now):
    git reset --soft $base && git commit -m \"<the message$drop>\"
  then push again.";;
    esac
  done <<EOF
$refs
EOF
  # What the first look found and no ref showed in the second (an earlier ref had spent its budget): named without a ref.
  while IFS= read -r l; do
    case "$nl$out$nl" in *"$nl$l$nl"*) continue;; esac
    case "$l" in "  and "*" more") case "$out" in *"$nl  and "*" more$nl"*) continue;; esac;; esac
    rest="$rest$nl$l"
  done <<EOF
$all
EOF
  # The headline and the last words say only what was found: a line, an author or committer, or both.
  what='as a co-author or as its source; the kit keeps those lines'
  l='Reword each of them on its branch, without the line,'
  case "$nl$all" in *" header line "*": "*" is an AI tool's identity: "*)
    what='as a co-author, as its source, or as the author or committer of a commit; the kit keeps those'
    l='Correct each of them on its branch (delete the line, or amend who made the commit),';;
  esac
  [ -z "$bad" ] || [ -z "$rest" ] || out="$out${nl}In the commits being pushed, brought by a ref that was not worked out:$rest$nl  $l then push again."
  printf '%s\n' "pre-push: what is about to be pushed names an AI tool $what out of the project's history ('?' stands for a hidden or control character).$out$tout" \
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
