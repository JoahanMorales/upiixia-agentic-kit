# shellcheck shell=bash
# The guard's rule for credential files (UAK-376), read by guard_rule_credential_paths only for a command its first
# check does not clear. Sourcing this file only defines functions. Bash 3.2+; one awk, and one subshell that asks the
# file system where the guard runs and where the home folder is. Why each part is so: WHY.md, UAK-376.
# THE RULE: a command that names a credential place of a home folder is REFUSED, unless the whole command has a form
# that is proven harmless. No part of it guesses which word is a program.
# 1. A FINDING is looked for in the whole text, quoted text, comments and here-documents too, in three readings: every
#    quote and backslash deleted; every backslash a / and the quotes deleted; and, when the text holds $', its escapes
#    decoded wherever they stand. It is a home folder written out (~ or ~NAME, $HOME, ${HOME}, $USERPROFILE,
#    ${USERPROFILE}, %USERPROFILE%, the value of HOME or of the folder it links to, blanks included, on Windows with its
#    drive in both spellings, /home/NAME, /Users/NAME, /root) followed by a place of gr_list; /proc/…/environ; or a
#    relative path that starts with a place, when it leads to the home folder from where the guard runs. Letter case
#    does not count. gr_cp_rest says whether a path names a place, and which files of it are public.
# 2. ONE READER goes through the text from its first character with the shell's rules for quotes and takes out what is
#    harmless; a finding in what is left refuses. It takes out nothing when it meets what it does not read: <<, $', $",
#    ${ but for ${NAME}, a # that starts a word, a quote that never closes, $( or a backtick in double quotes.
#    a. A PLAIN command (only letters, digits, blanks, new lines, _ . / ~ - = : , + @ % * ? [ ] !, $HOME, ${HOME}, the
#       separators ; && ||, quoted text with no $, backtick or backslash, 2>/dev/null >/dev/null 2>&1 &>/dev/null, and
#       none of the words that give a name another meaning): its pieces whose first word, after if then elif else while
#       until do !, is test, [, mkdir, chmod, touch or ls; and those that are only NAME=VALUE, or export, declare,
#       typeset, local or readonly and NAME=VALUE words.
#    b. A MESSAGE: one whole quoted argument of git commit -m or --message, of gh pr or issue --title, --body, -t or -b,
#       or of uak (bash .uak/bin/uak) msg, learn or note, that program the first word of its piece, when nothing in
#       the command can take the output (no pipe, parenthesis, backtick, redirection but to /dev/null, xargs, read …).
# .env, as the file an option commits or sends (git commit -F, gh --body-file, curl -T, an @file …), is looked for in the
# words of the same reader; where it gives up, in the lines of the first and the third reading.
# NOT REACHED (WHY.md; a later task): a path through a name given a value elsewhere, through cd, pushd or -C, a first
# part put together or spelled with a glob, a program given the whole home folder, a file read from inside a place.
# THE TEXT is the command as the harness sent it, read from the payload: GR_RAW writes a new line and the letters \ and
# n alike. A payload that does not give GR_RAW again, or a text with a control character this file uses, is read both
# ways and nothing is taken out of it.
# TIME: linear. A text over 131,072 characters is refused unread; past 3 s of the guard's run the rule refuses (the
# hook's timeout is 5 s; past it the harness runs the command unread). An awk that fails refuses.

# The functions below are run only by gr_credential_paths_full: they read its locals (bash's dynamic scope), and
# called any other way (gr_fp not set) they fail, so the guard refuses.
# $1 a path under a home folder → gr_why when it names a place of the list.
gr_cp_rest() {
  [ -n "${gr_fp+set}" ] || return 1
  local IFS=/ c= np= e= ep= k= j= pc= ec= ok= P=()
  for c in $1; do case $c in ''|.) ;; ..) np=${np%/*};; *) np=$np/$c;; esac; done
  np=${np#/}
  set -- $np
  IFS=$gr_ifs
  for e in $gr_pl; do
    ep=${e#*:}; ep=${ep%%:*}; ok=
    case $np in
      "$ep"|"$ep"/*|"$ep"[!A-Za-z0-9._/-]*) ok=1;;
      "${ep%%/*}"/*[*?[{]*)
        # A later part of the place written as a glob or with a brace.
        IFS=/; P=($ep); IFS=$gr_ifs
        k=${#P[@]} j=1 ok=1
        [ "$#" -ge "$k" ] || continue
        while [ "$j" -lt "$k" ]; do
          ec=${P[$j]}; j=$((j + 1)); pc=${!j}
          case $pc in "$ec"|*'{'*) ;; "$ec"[!A-Za-z0-9._-]*) ;; *) case $ec in $pc) ;; *) ok=;; esac;; esac
        done;;
    esac
    [ -n "$ok" ] || continue
    # The files of ~/.ssh and ~/.gnupg that hold no secret, named as themselves (a name with $IFS in it is two words).
    if [ "$#" -eq 2 ]; then
      case $ep:$2 in
        *'$ifs'*|*'${ifs'*) ;;
        .ssh:*.pub|.ssh:known_hosts|.ssh:known_hosts.old|.ssh:config) continue;;
        .gnupg:pubring.kbx|.gnupg:pubring.gpg|.gnupg:gpg.conf|.gnupg:gpg-agent.conf|.gnupg:dirmngr.conf|.gnupg:trustdb.gpg) continue;;
      esac
    fi
    c=${e##*:}; c=${c//_/ }; [ "${e%%:*}" = f ] || ep=$ep/
    gr_why="~/$ep ($c) of a home folder"
    return 0
  done
}
# The reader and the search, one awk → gr_out: one line for each path to judge (under a home folder, as written there),
# E for /proc/…/environ, L past the deadline, V for .env given to an option that commits or sends it, and a last line ".".
gr_cp_read() {
  [ -n "${gr_fp+set}" ] || return 1
  local gr_rs=$'\036'
  gr_out=$(LC_ALL=C awk -v fp="$gr_fp" -v depth="$gr_depth" -v code="${swl:-1}" -v left="$((gr_dl - SECONDS))" '
    BEGIN {
      RS = sprintf("%c", 30); q = sprintf("%c", 39); D = "\""; b = "\\"; H = sprintf("%c", 2)
      nfp = split(fp, FP, " ")
      k = split("if then elif else while until do !", T, " "); while (k) KW[T[k--]] = 1
      k = split("test [ mkdir chmod touch ls", T, " "); while (k) SAFE[T[k--]] = 1
      k = split("export declare typeset local readonly", T, " "); while (k) DECL[T[k--]] = 1
      # Words that give a name another meaning, or that read what another command printed.
      k = split("alias function eval source exec hash enable trap", T, " "); while (k) TURN[T[k--]] = 1
      k = split("xargs read mapfile readarray", T, " "); while (k) TAKE[T[k--]] = 1   # kit-lint: ok (words looked for in the command, not run)
      k = split("sudo doas env nice nohup time command exec builtin stdbuf ionice timeout xargs", T, " "); while (k) WRAP[T[k--]] = 1
    }
    { REC[NR] = $0 }
    # A[1..n] joined, a piece at a time (no string grown a character at a time).
    function join(A, n,   i, s, t) {
      for (i = 1; i <= n; i++) { t = t A[i]; if (i % 256 == 0) { s = s t; t = "" } }
      return s t
    }
    function utf8(v) {
      if (v < 128) return sprintf("%c", v)
      if ((v >= 55296 && v < 57344) || v > 1114111) return "?"
      if (v < 2048) return sprintf("%c%c", 192 + int(v / 64), 128 + v % 64)
      if (v < 65536) return sprintf("%c%c%c", 224 + int(v / 4096), 128 + int(v / 64) % 64, 128 + v % 64)
      return sprintf("%c%c%c%c", 240 + int(v / 262144), 128 + int(v / 4096) % 64, 128 + int(v / 64) % 64, 128 + v % 64)
    }
    # The number at the start of s in base 16 or 8, at most n digits → NUM, its digits NUMN.
    function num(s, base, n,   d) {
      NUM = 0
      for (NUMN = 0; NUMN < n; NUMN++) {
        d = index("0123456789abcdef", tolower(substr(s, NUMN + 1, 1)))
        if (NUMN >= length(s) || !d || d > base) break
        NUM = NUM * base + d - 1
      }
      return NUMN
    }
    # The command in the payload, as the shell gets it (JV: as the guard keeps it in GR_RAW); JV is "" when it is not read.
    function json(s,   i, n, m, P, X, J, c, t, e) {
      JV = ""
      i = index(s, "\"command\""); if (!i) return ""
      s = substr(s, i + 9)
      if (!match(s, /^[ \t\r\n]*:[ \t\r\n]*"/)) return ""
      s = substr(s, RLENGTH + 1)
      n = split(s, P, /\\/)
      for (i = 1; i <= n; i++) {
        t = P[i]; c = ""
        if (i > 1) {
          c = substr(t, 1, 1); t = substr(t, 2)
          m++
          if (c == "") { X[m] = J[m] = b; if (++i > n) break; t = P[i] }
          else if (c == D) X[m] = J[m] = D
          else {
            J[m] = b c; X[m] = c
            if (c == "n") X[m] = "\n"
            else if (c == "t") X[m] = "\t"
            else if (c == "r") X[m] = "\r"
            else if (c == "b" || c == "f") X[m] = " "
            else if (c == "u") {
              if (num(t, 16, 4) == 4 && NUM) { X[m] = utf8(NUM); J[m] = J[m] substr(t, 1, 4); t = substr(t, 5) }
              else X[m] = b c
            }
          }
        }
        e = index(t, D)
        if (e) t = substr(t, 1, e - 1)
        m++; X[m] = J[m] = t
        if (e) { JV = join(J, m); return join(X, m) }
      }
      return ""
    }
    # The escapes of $\047…\047, read wherever they stand: which quote is open cannot hide one. A NUL ends its quoted text.
    function decode(s,   i, n, P, c, t, k, z, e) {
      n = split(s, P, /\\/)
      for (i = 2; i <= n; i++) {
        t = P[i]
        if (t == "") { P[i] = z ? "" : b; i++; if (z && i <= n) { P[i] = nul(P[i]); z = Z }; continue }
        c = substr(t, 1, 1); t = substr(t, 2); e = 0
        if (c == "x") {
          k = (substr(t, 1, 1) == "{")
          if (num(substr(t, k + 1, 8), 16, k ? 8 : 2)) {
            t = substr(t, k + NUMN + 1); if (k) sub(/^}/, "", t)
            NUM %= 256; c = NUM ? sprintf("%c", NUM) : ""; if (!NUM) e = 1
          } else c = b c
        } else if (c == "u" || c == "U") {
          if (num(substr(t, 1, 8), 16, c == "u" ? 4 : 8)) { t = substr(t, NUMN + 1); c = NUM ? utf8(NUM) : ""; if (!NUM) e = 1 }
          else c = b c
        } else if (num(c t, 8, 3)) {
          t = substr(t, NUMN); NUM %= 256; c = NUM ? sprintf("%c", NUM) : ""; if (!NUM) e = 1
        } else if (c == "c") { t = substr(t, 2); c = " " }
        else if (c == "n") c = "\n"
        else if (c ~ /^[abeEfrtv]$/) c = " "
        else if (c == "\n") c = ""
        if (z) c = ""
        if (z || e) { t = nul(t); z = Z }
        P[i] = c t
      }
      return join(P, n)
    }
    function nul(t,   k) { k = index(t, q); Z = !k; return k ? substr(t, k) : "" }
    function bare(s) { gsub(/[$]["\047]/, "", s); gsub(/["\047\\]/, "", s); return s }   # ($"…" and $\047…\047 too)
    # Reading r of a text (1, 2 or 3), or "" when it says nothing new.
    function reading(s, r) {
      if (r == 1) { gsub(/\\\n/, "", s); return bare(s) }
      if (r == 2) { if (!index(s, b)) return ""; gsub(/\\/, "/", s); return bare(s) }
      return index(s, "$" q) ? bare(decode(s)) : ""
    }
    # Past the seconds left, or past a count of steps, the rule refuses (srand gives the clock: POSIX awk has no other).
    function clock(n,   t) {
      STEPS += n; if (STEPS < 4000) return
      WORK += STEPS; STEPS = 0; srand(); t = srand() + 0; if (!T0) T0 = t
      if (t - T0 >= left || WORK > 4000000) { print "L"; print "."; exit }
    }
    # 1. The findings of a text: its paths under a home folder that hold a first part, printed once each.
    function find(s,   r, t, i, n, L, k) {
      for (r = 1; r <= 3; r++) {
        t = tolower(reading(s, r)); if (t == "") continue
        gsub(/[\t\r\f\v]/, " ", t)
        n = split(t, L, "\n")
        for (i = 1; i <= n; i++) for (k = 1; k <= nfp; k++) if (index(L[i], FP[k])) { scan(L[i]); break }
      }
    }
    function scan(s,   n, T, t, i, d) {
      clock(1)
      names(s)
      # The value of HOME becomes the mark H: with its blanks it would be cut as words are.
      if (HV != "") { t = s; gsub(/\/(\.?\/)+/, "/", t); n = split(t, T, HV); if (n > 1) { for (i = 2; i <= n; i++) T[i] = H "/" T[i]; names(join(T, n)) } }
      if (depth < 0) return
      # A relative path: depth levels up is the home folder.
      n = split(s, T, /[^][a-z0-9._\/~$}%*?{,-]+/)
      for (i = 1; i <= n; i++) {
        t = T[i]; if (!index(t, ".")) continue
        sub(/^[{,]+/, "", t); if (t ~ /^-[a-z]\./) t = substr(t, 3)
        for (d = 0; t ~ /^\.\.?\//; ) { if (sub(/^\.\.\//, "", t)) d++; else t = substr(t, 3); sub(/^\/+/, "", t); clock(1 + int(length(t) / 500)) }
        if (d == depth && t ~ /^\.[^.\/]/) path(t)
      }
    }
    # The names between the slashes of a line (// and /./ are one slash): the paths that stand after a home folder.
    function names(s,   n, S, m, i, t, proc, c) {
      n = split(s, S, "/")
      for (i = 1; i <= n; i++) if (i == 1 || i == n || (S[i] != "" && S[i] != ".")) S[++m] = S[i]
      for (i = 1; i <= m; i++) {
        clock(1)
        if (proc) {
          t = S[i]; c = match(t, /[ ;&|()<>`]/); if (c) { t = substr(t, 1, RSTART - 1); proc = 0 }
          if (t ~ /environ([^a-z0-9._-]|$)/ && index(" " fp " ", " environ ")) put("E")
        }
        if (i == m) break
        t = S[i]; if (index(t, " ")) sub(/^.* /, "", t)
        if (i > 1 && t == S[i]) {
          if (t == "proc") proc = 1
          if (t == "root") { under(S, i + 1, m); continue }
          if ((t == "home" || t == "users") && i + 1 < m && !index(S[i + 1], " ")) under(S, i + 2, m)
        }
        if (t ~ /(^|[^a-z0-9._~])~/ || t ~ /([$]home|[$][{]home[}]|[$]userprofile|[$][{]userprofile[}]|%userprofile%)$/ || substr(t, length(t)) == H) under(S, i + 1, m)
      }
    }
    # The path S[a], S[a + 1], … up to the end of its word.
    function under(S, a, m,   j, k, P) {
      for (j = a; j <= m; j++) { P[++k] = "/" S[j]; if (S[j] ~ /[ ;&|()<>`:]/) break }
      clock(k); path(join(P, k))
    }
    function path(c,   k) {
      if (match(c, /[ ;&|()<>`:]/)) c = substr(c, 1, RSTART - 1)
      for (k = 1; k <= nfp; k++) if (index(c, FP[k])) { put(c); return }
    }
    function put(c) { if (!(c in PUT)) { PUT[c] = 1; print c } }
    # 2. The reader. What is harmless becomes blanks in C[]; returns 0 when it gives up.
    function add(s) { WB = WB s; WL += length(s); if (++WN % 256 == 0) { W = W WB; WB = "" }; INW = 1 }
    function endw(   w) {
      if (!INW) return
      w = W WB; WD[++NW] = w; WQ[NW] = QW; W = WB = ""; WL = WN = QW = INW = 0
      if (w in TURN || w ~ /^[Pp][Aa][Tt][Hh][+]?=/ || w ~ /^(BASH_CMDS|BASH_ALIASES|[a-z_]*aliases|[a-z_]*functions|commands)\[/ ||
          (w == "." && (NW == 1 || WD[NW - 1] in KW))) PLAIN = MSG = 0
      if (w in TAKE) MSG = 0
    }
    function endp(e,   k, j, h, p) {   # the piece PB..e
      endw()
      if (NW) {
        k = 1; while (k <= NW && !WQ[k] && WD[k] in KW) k++
        p = WQ[k] ? "" : WD[k]
        if (k <= NW && p in SAFE) h = 1
        else if (NW == 1 || WD[1] in DECL && !WQ[1]) {
          h = 1
          for (j = (WD[1] in DECL && !WQ[1]) ? 2 : 1; j <= NW; j++)
            if (!match(WD[j], /^[A-Za-z_][A-Za-z0-9_]*=/) || (WQ[j] && WQ[j] <= RLENGTH)) h = 0
        }
        if (h) { PS[++NP] = PB; PE[NP] = e }
        envfile(NW)
      }
      for (k = 1; k <= NW; k++) { delete WD[k]; delete WQ[k] }
      NW = 0
    }
    # Is the quoted text that starts here, after the text w of its own word, the argument of a message option?
    function message(w,   o, a) {
      if (QW || WQ[1] || WQ[2]) return 0
      o = w == "" ? (WQ[NW] ? "" : WD[NW]) : w
      if (WD[1] == "git" && WD[2] == "commit") return (w == "" ? NW > 2 && o ~ /^(-[asvq]*m|--message)$/ : o ~ /^(-[asvq]*m|--message=)$/)
      if (WD[1] == "gh" && (WD[2] == "pr" || WD[2] == "issue"))
        return (w == "" ? NW > 2 && o ~ /^(--title|--body|-t|-b)$/ : o ~ /^(--title=|--body=|-t|-b)$/)
      a = WD[1] == "uak" ? 2 : (WD[1] == "bash" && WD[2] == ".uak/bin/uak") ? 3 : 0
      return a && w == "" && NW >= a && !WQ[a] && WD[a] ~ /^(msg|learn|note)$/
    }
    function at(i, s,   k, n) {   # the text s stands at i, and the word ends after it
      n = length(s)
      for (k = 1; k <= n; k++) if (C[i + k - 1] != substr(s, k, 1)) return 0
      return ends(i + n)
    }
    function ends(i) { return i > N || index(" \t\n;&|", C[i]) }
    function name(i,   k) {   # ${NAME} at i: its length, or 0
      if (C[i + 2] !~ /^[A-Za-z_]$/) return 0
      for (k = i + 3; k <= N && C[k] ~ /^[A-Za-z0-9_]$/; k++) ;
      return C[k] == "}" ? k - i + 1 : 0
    }
    function reader(s,   i, c, d, e, k, t, w, plainq, X) {
      N = split(s, C, ""); PLAIN = MSG = PB = 1; NP = NM = NW = WL = WN = QW = INW = 0; W = WB = ""
      for (i = 1; i <= N; i++) {
        clock(1); c = C[i]; d = C[i + 1]
        if (c == " " || c == "\t") endw()
        else if (c == "\n" || c == ";") { endp(i - 1); PB = i + 1 }
        else if ((c == "&" || c == "|") && d == c) { endp(i - 1); PB = i + 2; i++ }
        else if (c == "&" && at(i, "&>/dev/null")) { endw(); i += 10 }
        else if (c == "`" || index("&|()", c)) { PLAIN = 0; if (c != "&") MSG = 0; endp(i - 1); PB = i + 1 }
        else if (c == ">") {
          t = !QW && W WB == "2"
          if (t && at(i, ">&1")) { W = WB = ""; WL = INW = 0; i += 2; continue }
          if (at(i, ">/dev/null") && (t || W WB !~ /^[0-9]+$/)) { if (t) { W = WB = ""; WL = INW = 0 } else endw(); i += 9; continue }
          PLAIN = 0; endw()
          for (k = i + 1; C[k] == " "; k++) ;
          if (!at(k, "/dev/null") && !at(i, ">&1") && !at(i, ">&2")) MSG = 0
          if (d == "&") i++
        }
        else if (c == "<") { if (d == "<") return 0; PLAIN = 0; endw() }
        else if (c == "#" && !INW) return 0
        else if (c == b) {
          PLAIN = 0; if (i == N) return 0
          i++; if (d != "\n") { if (!QW) QW = WL + 1; add(d) }
        }
        else if (c == "$") {
          if (d == q || d == D) return 0
          if (d == "{") {
            k = name(i); if (!k) return 0
            if (k != 7 || C[i + 2] C[i + 3] C[i + 4] C[i + 5] != "HOME") PLAIN = 0
            for (e = i + k; i < e; i++) add(C[i])
            i--
          } else {
            if (d C[i + 2] C[i + 3] C[i + 4] != "HOME" || C[i + 5] ~ /^[A-Za-z0-9_]$/) PLAIN = 0
            add(c)
          }
        }
        else if (c == q || c == D) {
          k = 0; plainq = 1
          for (e = i + 1; e <= N && C[e] != c; e++) {
            if (c == D && C[e] == b) { plainq = 0; X[++k] = C[e++]; if (e > N) return 0 }
            else if (c == D && (C[e] == "`" || (C[e] == "$" && (C[e + 1] == "(" || (C[e + 1] == "{" && !name(e)))))) return 0
            else if (index("$`\\", C[e])) plainq = 0
            X[++k] = C[e]
          }
          if (e > N) return 0
          t = join(X, k); w = W WB
          if (!plainq && t !~ /^([$]HOME|[$][{]HOME[}])?[A-Za-z0-9_.\/~+@%:,=-]*$/) PLAIN = 0
          if (!plainq && t ~ /^[$]HOME[A-Za-z0-9_]/) PLAIN = 0
          if (ends(e + 1) && message(w)) { MS[++NM] = i; ME[NM] = e }
          else if (code > 1) QT[++NQ] = t
          if (!QW) QW = WL + 1
          add(t); i = e
        }
        else { if (c !~ /^[][A-Za-z0-9_.\/~=:,+@%*?!-]$/) PLAIN = 0; add(c) }
      }
      endp(N)
      if (MSG) for (k = 1; k <= NM; k++) for (i = MS[k]; i <= ME[k]; i++) C[i] = " "
      if (PLAIN) for (k = 1; k <= NP; k++) for (i = PS[k]; i <= PE[k]; i++) C[i] = " "
      return 1
    }
    # .env as the file of an option that commits or sends it, in the words WD[1..n] of a piece. The program is git, gh,
    # curl or wget after shell words and assignments only, or anywhere after sudo, env, timeout and the like.
    function isenv(v) {
      sub(/[;,].*$/, "", v); sub(/^.*[\/\\]/, "", v)
      return tolower(v) ~ /^[.]env([.](local|production|prod|development|dev|staging|test))?$/
    }
    function envfile(n,   i, w, p, x, g, want, skip, v) {
      if (!ENVS) return
      for (i = 1; i <= n; i++) {
        w = WD[i]; v = ""
        if (match(w, /^.*[@<]/) && isenv(substr(w, RLENGTH + 1))) put("V")
        if (p == "") {
          x = w; sub(/^.*[\/\\]/, "", x); sub(/[.]exe$/, "", x)
          if (x ~ /^(git|gh|curl|wget)$/) p = x
          else if (x in WRAP) g = 1
          else if (!g && !(w in KW) && w != "{" && w !~ /^[A-Za-z_][A-Za-z0-9_]*[+]?=/) return envat(i, n)
          if (p != "") g = ""
          continue
        }
        if (want) { v = w; want = 0 }
        else if (skip) skip = 0
        else if (p == "git") {
          if (g == "") { if (w == "commit") g = 1 }
          else if (w == "--") g = ""
          else if (w ~ /^--(fil|file|te|tem|temp|templ|templa|templat|template)$/) want = 1
          else if (w ~ /^--(fil|file|te|tem|temp|templ|templa|templat|template)=/) v = substr(w, index(w, "=") + 1)
          else if (w ~ /^-[^-]/ && match(w, /[FtmCcSu]/)) {
            x = substr(w, RSTART + 1); w = substr(w, RSTART, 1)
            if (w ~ /[Ft]/) { if (x != "") v = x; else want = 1 }
            else if (w ~ /[mCc]/ && x == "") skip = 1
          }
        } else if (p == "gh") {
          if (w ~ /^(-F|--body-file|--input|--notes-file)$/) want = 1
          else if (w ~ /^--(body-file|input|notes-file)=/) v = substr(w, index(w, "=") + 1)
          else if (w ~ /^-F./) v = substr(w, 3)
          else if (w == "gist") g = "g"
          else if (w ~ /^(create|edit)$/ && g == "g") g = "f"
          else if (w !~ /^-/ && g == "f") v = w
        } else if (w ~ /^(-T|--upload-file|--post-file)$/) want = 1
        else if (w ~ /^--(upload-file|post-file)=/) v = substr(w, index(w, "=") + 1)
        else if (w ~ /^-T./) v = substr(w, 3)
        if (v != "" && isenv(v)) put("V")
      }
    }
    function envat(i, n) { for (; i <= n; i++) if (match(WD[i], /^.*[@<]/) && isenv(substr(WD[i], RLENGTH + 1))) put("V") }
    # The same in a text that is not read as words by the reader: each line of its readings, cut at every operator.
    function envtext(s,   r, t, n, L, i) {
      if (!ENVS) return
      for (r = 1; r <= 3; r += 2) {
        t = reading(s, r); gsub(/[;&|()<>`]+/, "\n", t)
        n = split(t, L, "\n")
        for (i = 1; i <= n; i++) if (index(tolower(L[i]), ".env")) { split("", WD); envfile(split(L[i], WD, /[ \t\r]+/)) }
      }
    }
    # The values of the home folder (one a line) → HV, a pattern: each as reading 1 and as reading 2 writes it, the drive
    # of D:/x as /d/x too.
    function homes(s,   n, L, i, r, v, k, C, e, o, d) {
      n = split(tolower(s), L, "\n")
      for (i = 1; i <= n; i++) for (r = 0; r < 4; r++) {
        v = L[i]; if (r % 2) gsub(/\\/, "/", v)
        v = bare(v); gsub(/[\t\r]/, " ", v); gsub(/\/(\.?\/)+/, "/", v); sub(/\/$/, "", v)
        if (r > 1) { if (v ~ /^\/[a-z]\/./) v = substr(v, 2, 1) ":" substr(v, 3); else if (v ~ /^[a-z]:\/./) v = "/" substr(v, 1, 1) substr(v, 3) }
        if (v !~ /[\/:]./ || (v in o)) continue
        o[v]; e = ""; k = split(v, C, "")
        for (d = 1; d <= k; d++) e = e (C[d] == "^" ? "\\^" : C[d] ~ /^[][ !-,.:-@_`{-~]$/ ? "[" C[d] "]" : C[d])
        HV = HV (HV == "" ? "" : "|") e
      }
      if (HV != "") HV = "(" HV ")/"
    }
    END {
      clock(4000); ENVS = index(" " fp " ", " .env ")
      homes(REC[1])
      sub(/\n$/, "", REC[NR])   # the new line of the here-string
      if (NR == 3 && REC[2] == "") { s = REC[3]; ok = 1 }
      else if (NR == 3) { s = json(REC[2]); t = JV; sub(/\n+$/, "", t); ok = (t != "" && t == REC[3]) }
      if (!ok) {
        for (i = 3; i <= NR; i++) r = r " " REC[i]
        s = r; gsub(/\\[nr]/, "\n", s); gsub(/\\t/, " ", s); s = s "\n" r
      }
      if (ok && reader(s)) { s = join(C, N); for (i = 1; i <= NQ; i++) envtext(QT[i]) }
      else envtext(s)
      find(s)
      print "."
    }' 2>/dev/null <<< "$1$gr_rs${input:-}$gr_rs$GR_RAW") || return 1
}
gr_credential_paths_full() {
  # Run only by guard_rule_credential_paths (gr_fp, gr_list, gr_nc and v are its locals): called any other way it has
  # no command to read, and fails (the guard refuses).
  [ -n "${gr_fp+set}" ] || return 1
  [ -n "$gr_fp" ] || return 0
  [ "${#GR_RAW}" -le 131072 ] ||
    block "this command is longer than the guard reads in time (131072 characters) and it holds the first part of the name of a credential place (.ssh, .aws, .netrc, .config, .env, environ and the like), so the guard refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands, or put the long text in a file."
  local gr_dl=3 gr_late="the guard could not finish reading this command in time (3 s). It refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands."
  local gr_why= gr_pl= gr_ifs=$IFS gr_f=$- gr_pw= gr_ph= gr_hv=${HOME:-} gr_depth=-1 gr_out= x= p= c=
  # Where the guard runs and the home folder as the file system spells them; gr_depth: how many levels under it (-1: not).
  x=$(pwd -P 2>/dev/null; cd -P -- "$HOME" 2>/dev/null && pwd -P) || x=
  case $x in *"$NL"*) gr_pw=${x%%"$NL"*} gr_ph=${x#*"$NL"};; esac
  [ "$gr_ph" != / ] || gr_ph=
  case $gr_ph in '') ;; *)
    case $gr_pw/ in "$gr_ph"/*)
      gr_depth=0 p=${gr_pw#"$gr_ph"}
      while [ -n "$p" ]; do p=${p%/*}; gr_depth=$((gr_depth + 1)); done;;
    esac;;
  esac
  [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
  gr_cp_read "$gr_hv$NL$gr_ph" || block "$swfail"
  case $NL$gr_out in *"$NL".) ;; *) block "$swfail";; esac   # (its last line: the awk came to its end)
  case $gr_f in *f*) ;; *) set -f;; esac
  [ -n "$gr_nc" ] || shopt -s nocasematch
  # The places whose first part the text holds: the only ones a path is compared with.
  for x in $gr_list; do
    p=${x#*:}; p=${p%%[:/]*}
    case ${x%%:*}:" $gr_fp " in [df]:*" $p "*) gr_pl="$gr_pl $x";; esac
  done
  IFS=$NL
  for c in $gr_out; do
    IFS=$gr_ifs
    [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
    case $c in
      .) ;;
      L) block "$gr_late";;
      V) block ".env holds secrets and never enters context or leaves this machine, and this command gives it as the file a command writes into a commit message or sends (git commit -F, --file, -t or --template; gh -F, --body-file, --input, --notes-file or a gist's file; an @file; curl -T or --upload-file; wget --post-file). Nothing ran. To know which variables exist, read .env.example, or ask the human which variable exists.";;
      E) gr_why="/proc/*/environ (the environment of a process, which holds its tokens)";;
      *) gr_cp_rest "$c";;
    esac
    [ -z "$gr_why" ] || break
  done
  IFS=$gr_ifs
  case $gr_f in *f*) ;; *) set +f;; esac
  [ -n "$gr_nc" ] || shopt -u nocasematch
  [ -z "$gr_why" ] || block "this command names $gr_why: a credential the kit's settings keep from Claude's file tools, and the guard from every command that names it, unless the whole command is one of the plain forms below. The guard reads the command's text, not what a program does with the file. Nothing ran. If the task needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example), or ask the human to run the command. What passes: test, [, mkdir, chmod, touch or ls as the first word of its command, when the whole text is plain: no pipe, no file redirection, no \$( ), no variable but \$HOME, no comment, no sudo or env before it (test -f ~/.netrc && echo yes); a public key (*.pub), ~/.ssh/known_hosts(.old) and ~/.ssh/config, gpg's public keyring, trust database and configuration; and the quoted text of git commit -m, of gh pr or issue --title or --body, or of uak msg, when nothing in the command takes its output."   # kit-lint: ok (words of the sentence, not run)
  return 0
}
