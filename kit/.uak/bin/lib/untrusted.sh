# The one cleaner of text from an untrusted source, for DISPLAY (UAK-313); Bash 3.2+ and any POSIX awk.
# Why (reviews of UAK-300, UAK-276, UAK-247 and UAK-264, 2026-12-03 and 04): six tasks were rejected for one defect, a
# lesson, an identity, a commit line, a PR title, a reason, a remote URL or a file name that reached the terminal or a
# record with control bytes, a limit in "characters" counted in bytes, a cut in the middle of a character. Each fix was
# its own copy, and the copies disagreed. This file and untrusted.py are the one cleaner; scripts/kit_lint.py's rule
# clean-copy finds a new copy (CLEAN_COPIES names the ones left for a later move).
#
# The contract (untrusted.py gives the same bytes for every input; test_untrusted_clean.py runs one table through both):
# - Bytes in, an allow-list. Kept: printable ASCII and every whole, valid UTF-8 character that is not in UAK_HIDDEN.
# - A tab is a space. Every other C0 control (a newline and CR too), DEL, a C1 control (raw or as UTF-8), a character
#   of UAK_HIDDEN and every byte that starts no valid UTF-8 character (a lone continuation, a lead cut short, an overlong
#   form C0/C1/E0 80/F0 80, a surrogate ED A0-BF, F4 90 and above, F5-FF) is ONE `?`: one per character or bad byte,
#   nothing deleted (deleting joins the text around it: "rm" + U+200B + " -rf" would read as one word).
# - UAK_HIDDEN, and why each: invisible or reordering characters a person cannot see on a terminal and an agent reads
#   anyway. U+00AD soft hyphen and U+034F (invisible, they split a word a filter looks for); U+061C, U+200E-200F,
#   U+202A-202E, U+2066-2069 (bidi controls: "Trojan Source"); U+115F-1160, U+3164, U+FFA0 (Hangul fillers: a name that
#   looks empty); U+17B4-17B5, U+180B-180F (invisible vowels, Mongolian selectors and U+180E); U+200B-200D, U+2060-206F,
#   U+FEFF (zero width, word joiner, invisible operators, deprecated format characters); U+2028-2029 (a line break that
#   no line reader sees); U+FFF9-FFFB, U+1D173-1D17A (annotation and musical format controls); U+E0000-E007F (tags:
#   invisible ASCII, "ASCII smuggling"); U+FE00-FE0F, U+E0100-E01EF (variation selectors: one hidden byte each, "emoji
#   smuggling"). Chosen on purpose: an emoji's U+FE0F and the ZWJ U+200D of a family emoji show as `?` ("❤️" is "❤?"),
#   and a Persian or Indic text's ZWNJ too. Keeping them "after an emoji" is a rule an attacker can satisfy; `?` is safe.
#   U+0085 (NEL) is a C1 control: `?`. Visible spaces (U+00A0, U+2000-200A, U+3000) and combining marks are kept.
# - MAX counts characters (a `?` is one), a cut falls between two characters, and a cut text ends with "… (cut: N
#   characters)", N the true count of what was left out. MAX 0 (or empty): no cut.
#
# NOT for secret scans: a scan judges the RAW text, and the text with the hidden characters deleted (a key split by a
# zero-width character cleans to "AKIA?…", one `?` away from the key), never only the cleaned text (UAK-276's reject).
#
# Two ways in, both with no process per text:
# - UAK_CLEAN_AWK: awk functions as text, put BEFORE a caller's own program, run under LC_ALL=C (the cleaner reads bytes):
#     LC_ALL=C awk "$UAK_CLEAN_AWK"' { print uak_show($0, 80) }' FILE
#   uak_show(s, max) is the cleaned text with the cut sentence; uak_clean(s, max) the cleaned text alone, with UAK_NCH
#   (the characters of s) and UAK_KEPT (the ones returned) set. Every name it defines starts with uak_ or UAK_. An awk
#   that does not read bytes (an awk that reads characters under LC_ALL=C) is refused: a message on stderr and exit 3,
#   never empty text with a zero status; a caller's END that prints without calling uak_clean starts with
#   `if (UAK_BAD) exit UAK_BAD`.
# - uak_clean MAX: stdin, all of it, as ONE text (a final newline is a character too, as `$(…)` would not keep it) to
#   stdout, then a newline. NUL and CR become 0x01 (tr) before the awk, so both show as `?` like any C0 control: no
#   bash variable holds a NUL and BSD awk ends a line at one; Git for Windows' gawk drops a CR before a newline (CI run
#   47393069322, windows). A failed awk: a message on stderr and its non-zero status, never an empty success.
#   In a FILE a caller's own awk reads, those two are that awk's: a NUL shows `?` on mawk and gawk and may end the line
#   on BSD awk; on Windows a CR that ends a line is dropped before the cleaner sees it. Neither reaches a terminal raw.
# Sourced by the files that use it (memory.sh), never by the dispatcher: kit/.uak/bin/uak keeps its line cap.
#
# Portable to mawk, gawk, BSD awk (macOS 20200816) and busybox awk: no {n} intervals, no gensub, no length(array), no
# for-in order, no \x escapes; the bytes come from sprintf("%c", N) for N in 1..255, checked in BEGIN.
UAK_HIDDEN='80-9F AD 34F 61C 115F-1160 17B4-17B5 180B-180F 200B-200F 2028-202E 2060-206F 3164 FE00-FE0F FEFF FFA0 FFF9-FFFB 1D173-1D17A E0000-E007F E0100-E01EF'
UAK_CLEAN_AWK='
function uak_hex(h,   v, k) { v = 0; for (k = 1; k <= length(h); k++) v = v * 16 + index("0123456789ABCDEF", substr(h, k, 1)) - 1; return v }
function uak_hidden(c,   k) { for (k = 1; k <= UAK_HN; k++) if (c >= UAK_HLO[k] && c <= UAK_HHI[k]) return 1; return 0 }
# The width in bytes of the valid UTF-8 character at byte i of s (n bytes), UAK_CP its code point; 0: that byte starts none.
function uak_u8(s, i, n,   k, b, c, need, lo, hi) {
  UAK_CP = index(UAK_BYTES, substr(s, i, 1)); if (UAK_CP < 128) return 1
  lo = 128; hi = 191
  if (UAK_CP >= 194 && UAK_CP <= 223) { need = 1; c = UAK_CP - 192 }
  else if (UAK_CP >= 224 && UAK_CP <= 239) { need = 2; c = UAK_CP - 224; if (UAK_CP == 224) lo = 160; if (UAK_CP == 237) hi = 159 }
  else if (UAK_CP >= 240 && UAK_CP <= 244) { need = 3; c = UAK_CP - 240; if (UAK_CP == 240) lo = 144; if (UAK_CP == 244) hi = 143 }
  else return 0
  for (k = 1; k <= need; k++) { b = (i + k <= n) ? index(UAK_BYTES, substr(s, i + k, 1)) : 0
    if (b < lo || b > hi) return 0
    c = c * 64 + b - 128; lo = 128; hi = 191 }
  UAK_CP = c; return need + 1 }
# Runs of kept bytes are copied whole (one substr each), so a long clean text costs one pass. Plain ASCII is found with
# /[^ -~]/, never /^[ -~]*$/: BSD awk (20180827, the line of macOS) matches byte 0x02 with the anchored form.
function uak_clean(s, max,   n, i, w, o, st, t) {
  if (UAK_BAD) exit UAK_BAD
  UAK_NCH = UAK_KEPT = 0; o = ""; st = 1; n = length(s); max = max + 0
  if (s !~ /[^ -~]/) { UAK_NCH = n; UAK_KEPT = (max > 0 && n > max) ? max : n; return substr(s, 1, UAK_KEPT) }
  for (i = 1; i <= n; i += w) {
    w = uak_u8(s, i, n); UAK_NCH++
    if (max > 0 && UAK_NCH > max) { if (st) { o = o substr(s, st, i - st); st = 0; UAK_KEPT = max } if (!w) w = 1; continue }
    if (!w) { t = "?"; w = 1 }
    else if (w == 1) { if (UAK_CP >= 32 && UAK_CP != 127) continue; t = (UAK_CP == 9) ? " " : "?" }
    else if (uak_hidden(UAK_CP)) t = "?"
    else continue
    o = o substr(s, st, i - st) t; st = i + w }
  if (st) { o = o substr(s, st); UAK_KEPT = UAK_NCH }
  return o }
function uak_show(s, max,   r) { r = uak_clean(s, max); return (UAK_NCH > UAK_KEPT) ? r "\342\200\246 (cut: " (UAK_NCH - UAK_KEPT) " characters)" : r }
BEGIN { UAK_BYTES = ""; for (UAK_I = 1; UAK_I < 256; UAK_I++) UAK_BYTES = UAK_BYTES sprintf("%c", UAK_I)
  if (length(UAK_BYTES) != 255 || length("\303\251") != 2 || index(UAK_BYTES, "\303") != 195 || index(UAK_BYTES, "\377") != 255) {
    printf "uak: this awk does not read bytes under LC_ALL=C: text from an untrusted source is not shown\n" > "/dev/stderr"; UAK_BAD = 3; exit 3 }
  UAK_HN = split("'"$UAK_HIDDEN"'", UAK_HW, " ")
  for (UAK_I = 1; UAK_I <= UAK_HN; UAK_I++) { UAK_J = index(UAK_HW[UAK_I], "-")
    if (UAK_J) { UAK_HLO[UAK_I] = uak_hex(substr(UAK_HW[UAK_I], 1, UAK_J - 1)); UAK_HHI[UAK_I] = uak_hex(substr(UAK_HW[UAK_I], UAK_J + 1)) }
    else UAK_HLO[UAK_I] = UAK_HHI[UAK_I] = uak_hex(UAK_HW[UAK_I]) } }
'
# uak_clean MAX: stdin (one text) cleaned to stdout, a newline after it. The "." marks the end of the input, so a final
# newline stays a character of the text (awk cannot see whether the last line had one).
uak_clean() {
  { LC_ALL=C tr '\000\015' '\001\001'; printf '.'; } | LC_ALL=C awk -v max="${1:-0}" "$UAK_CLEAN_AWK"'
    { t = (NR > 1) ? t "\n" $0 : $0 }
    END { if (UAK_BAD) exit UAK_BAD; printf "%s\n", uak_show(substr(t, 1, length(t) - 1), max) }' && return 0
  set -- "$?"; printf 'uak_clean: the awk failed (exit %s): the text is not shown\n' "$1" >&2; return "$1"
}
