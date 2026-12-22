# shellcheck shell=bash
# The guard's rule for credential files (UAK-376), read by guard_rule_credential_paths only for a command its first
# check does not clear. Sourcing this file only defines functions. Bash 3.2+; builtins only, but for gr_words (the
# guard's word reader) and one subshell that asks the file system where the guard runs and where the home folder is.
# Why (follow-ups I15, 24 and 25, played on 2026-12-15 on main 0349420e1): `cat ~/.ssh/id_rsa`, `cat
# $HOME/.aws/credentials`, `git commit -F ~/.ssh/id_rsa` and `git commit -F .env` passed with no question: the
# settings' Read(~/…) deny entries bind Claude's file tools, not a shell command.
# THE RULE (amend of 2026-12-22: the plain one). A command is refused when one of its words, as gr_words cuts them
# (quotes read, a backslash before a character read; quoted prose of 3+ words and the quoted argument of a message
# option are no words), names a place of gr_list (the guard holds the list) under a home folder WRITTEN OUT in that
# word: after ~ or ~NAME at the start of a path, $HOME, ${HOME}, $USERPROFILE, ${USERPROFILE}, %USERPROFILE%, the value
# of HOME or of the folder it links to, /home/NAME, /Users/NAME (so C:/Users/NAME, C:\Users\NAME, /c/Users/NAME) or
# /root, in any letter case; //, /./ and /../ are read, a \ is a /. The first part of the place (.ssh, .netrc, …) is
# in the word letter for letter; a later part may be a glob or a brace (~/.kube/c*), and the place's name may be
# followed by a character no name holds (.netrc, or .netrc]). Also: a relative word (after ./ and ../; after an =, an
# @ or a file option too) that starts with a place, when the folder the guard runs in, less one level per ../, is the
# home folder; a word that names /proc/…/environ; and .env (the names the .env rule knows) as the file of git commit
# -F/--file/-t/--template, of gh's -F/--body-file/--input/--notes-file or a gist's file, of an @file, of curl
# -T/--upload-file or wget --post-file.
# PASSES: a segment of test, [ or [[, of mkdir, chmod or touch, and of ls when nothing in the command can take its
# output, after a shell keyword too (if [ -f ~/.netrc ]; then …; while, until, !, {, then, elif, else, do); a public key (*.pub), ~/.ssh/known_hosts(.old) and config, gpg's public keyring, trust database and
# configuration; a name that only shares a prefix (~/.sshd_notes); NAME=VALUE before the command word or after export,
# declare, typeset, local or readonly (it reads nothing: export SSH_KEY=~/.ssh/id_rsa); a message that mentions a path
# (git commit -m, gh's --body, --title, -b, -t, uak msg, learn and note), unless output can go on to a reader.
# NOT REACHED (WHY.md, UAK-376; a later task): a path through a name given a value (f=~/.netrc; cat $f), through cd,
# pushd or -C (cd ~ && cat .netrc), a first part put together (~/.net$(printf rc), ~/.ne?rc; a \n or \t
# in it, which the kit's reader of the payload does not tell from a new line and a tab; a backslash-newline in it), code in a quoted text of 3+ words, a program given the whole home folder, a file read from inside a place
# (cat id_rsa in ~/.ssh).
# THE INVARIANT: only the words that hold a first part the first check found in the text (gr_fp) are read, and only
# for the places with that first part (gr_pl): a text with no first part is never refused, wherever the guard runs.
# TIME: a text over 131,072 characters that holds a first part is refused unread; each loop refuses once the guard
# has run 3 s (the hook's timeout is 5 s; past it the harness runs the command unread). The text is cut once into
# lines and words: ${x%%p*} and ${x:N} on a long text cost a pass each, so they are used on a line or a word only.

# The functions below are run only by gr_credential_paths_full: they read its locals (bash's dynamic scope), and
# called any other way (gr_fp not set) they fail, so the guard refuses.
# $1 a text → gr_e: the same with a backslash before each character a shell or a pattern reads.
gr_cp_esc() {
  local t=$1 c=
  gr_e=
  while [ -n "$t" ]; do
    c=${t:0:1}; t=${t:1}
    case $c in [][:space:]\!\"\#\$%\&\'\(\)\*+,:\;\<=\>\?@[\\^\`{\|}~]) gr_e=$gr_e\\$c;; *) gr_e=$gr_e$c;; esac
  done
}
# Where the guard runs (gr_pw) and the home folder (gr_ph) as the file system spells them: one subshell, once.
gr_cp_phys() {
  [ -n "${gr_fp+set}" ] || return 1
  [ -z "$gr_pd" ] || return 0
  gr_pd=1
  local x=
  x=$(pwd -P 2>/dev/null; cd -P -- "$HOME" 2>/dev/null && pwd -P) || x=
  case $x in *"$NL"*) gr_pw=${x%%"$NL"*} gr_ph=${x#*"$NL"};; esac
  [ "$gr_ph" != / ] || gr_ph=
  case $gr_ph in ''|"$gr_hv") ;; *) gr_cp_esc "$gr_ph"; gr_pp=$gr_e/;; esac
}
# $1 a segment's words → c1, its program: the first word that is no shell word a COMMAND follows (if then elif else
# while until do ! {: in if [ -f x ]; then … the program is [, not if), no assignment, and comes after sudo, env,
# timeout and the like; gr_ok when the segment only tests, lists or makes: it prints nothing of a file. After for,
# select, function, coproc and case a NAME follows, so they are not skipped (they are the program, which does not
# pass): round 5 skipped them and `for test in ~/.netrc; do cat "$test"; done` passed as test does.
gr_cp_verb() {
  [ -n "${gr_fp+set}" ] || return 1
  local w= x=
  c1= gr_ok=
  for w in $1; do
    case $w in [A-Za-z_]*=*) continue;; esac
    if [ -z "$x" ]; then case $w in if|then|elif|else|while|until|do|'!'|'{') continue;; esac; fi   # kit-lint: ok (words looked for in the command, not run)
    case ${w##*/} in sudo|doas|env|nice|nohup|time|command|exec|builtin|stdbuf|ionice|timeout) x=1; continue;; esac
    if [ -n "$x" ]; then case $w in -*|[0-9]*) continue;; esac; fi
    c1=${w##*/}; break
  done
  case $c1 in test|'['|'[['|mkdir|chmod|touch) gr_ok=1;; ls) gr_ok=$gr_ls;; esac
}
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
      "$ep"|"$ep"/*) ok=1;;
      "$ep"[!A-Za-z0-9._/-]*) c=${np:${#ep}}; case $c in */*) ;; *) ok=1;; esac;;
      "${ep%%/*}"/*[*?[{]*)
        # A later part of the place written as a glob or with a brace.
        IFS=/; P=($ep); IFS=$gr_ifs
        k=${#P[@]} j=1 ok=1
        [ "$#" -ge "$k" ] || continue
        while [ "$j" -lt "$k" ]; do
          ec=${P[$j]}; j=$((j + 1)); pc=${!j}
          case $pc in "$ec"|*'{'*) ;; "$ec"[!A-Za-z0-9._-]*) [ "$j" -eq "$#" ] || ok=;; *) case $ec in $pc) ;; *) ok=;; esac;; esac
        done;;
    esac
    [ -n "$ok" ] || continue
    # The files of ~/.ssh and ~/.gnupg that hold no secret, named as themselves.
    if [ "$#" -eq 2 ]; then
      case $ep:$2 in
        .ssh:*.pub|.ssh:known_hosts|.ssh:known_hosts.old|.ssh:config) continue;;
        .gnupg:pubring.kbx|.gnupg:pubring.gpg|.gnupg:gpg.conf|.gnupg:gpg-agent.conf|.gnupg:dirmngr.conf|.gnupg:trustdb.gpg) continue;;
      esac
    fi
    c=${e##*:}; c=${c//_/ }; [ "${e%%:*}" = f ] || ep=$ep/
    gr_why="this command names ~/$ep ($c) of a home folder: a credential the kit's settings keep from Claude's file tools, and the guard from every command that names it. The guard reads the command's text, not what a program does with the file. Nothing ran. If the task needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example), or ask the human to run the command. These pass: test and [ ]; mkdir, chmod and touch; a public key (*.pub), ~/.ssh/known_hosts(.old) and ~/.ssh/config, gpg's public keyring, trust database and configuration; and ls passes when nothing in the command takes its output (no pipe, \$( ), backticks, <( ), >( ), xargs, read or mapfile)$gr_msg."   # kit-lint: ok (words of the sentence, not run)
    return 0
  done
}
# $1 a word that holds a first part, $2 the file a file option gives in it (or nothing) → gr_why when it names a place.
gr_cp_word() {
  [ -n "${gr_fp+set}" ] || return 1
  local w=${1//\\//} h= r= x= c= n= d=
  while case $w in *//*) true;; *) false;; esac; do w=${w//\/\///}; done
  case " $gr_fp ":$w in *" environ "*:*/proc/*environ|*" environ "*:*/proc/*environ[!A-Za-z0-9._-]*)
    gr_why="this command names /proc/*/environ (the environment of a process, which holds its tokens): a credential the kit's settings keep from Claude's file tools, and the guard from every command that names it. Nothing ran. If the task needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example), or ask the human to run the command."
    return 0;;
  esac
  # A home folder written out in the word: what follows it is read as a path under it.
  for h in "${gr_homes[@]}" -; do
    case $w in */.*) ;; *) break;; esac
    # (Last, for a word that can be a full path: the folder HOME links to, as the file system spells it.)
    if [ "$h" = - ]; then case $w in /*|*[=@:]/*) gr_cp_phys; h=$gr_pp;; *) h=;; esac; fi
    [ -n "$h" ] || continue
    r=:$w
    case $r in *$h*) ;; *) continue;; esac
    while :; do
      x=${r#*$h}
      [ "$x" != "$r" ] || break
      r=$x
      gr_cp_rest "$r"
      [ -z "$gr_why" ] || return 0
    done
  done
  # A relative word that starts with a place, from the folder the guard runs in.
  x=${2-}; x=${x//\\//}
  case $w in *=.*) x="$x ${w#*=}";; *@.*) x="$x ${w#*@}";; esac
  for c in $w $x; do
    n=0
    while :; do case $c in ./*) c=${c#./};; ../*) c=${c#../}; n=$((n + 1));; *) break;; esac; done
    case $c in .[!./]*) ;; *) continue;; esac
    gr_cp_rest "$c"
    [ -n "$gr_why" ] || continue
    gr_cp_phys
    d=$gr_pw
    while [ "$n" -gt 0 ]; do d=${d%/*}; n=$((n - 1)); done
    case $gr_ph in '') ;; "$d") return 0;; esac
    gr_why=
  done
}
# $1 a segment's words → gr_why when one names a place, or gives .env as the file of an option that commits or sends
# it. $2 set: only its words that hold a backslash, as written, their quotes dropped (the shell drops the backslashes
# of "C:\Users\…", Windows reads them as separators).
gr_cp_seg() {
  [ -n "${gr_fp+set}" ] || return 1
  local w= p= x= c= gr_ek= gr_gc= gr_want= gr_skip= gr_ev= gr_as=1
  gr_cp_verb "$1"
  [ -z "$gr_ok" ] || return 0
  case $c1 in
    git|git.exe) gr_ek=git;; gh|gh.exe) gr_ek=gh;; curl|curl.exe|wget|wget.exe) gr_ek=up;;
  esac
  case " export declare typeset local readonly " in *" $c1 "*) gr_as=2;; esac
  for w in $1; do
    # The file of an option that commits or sends it (gr_ev).
    gr_ev=
    if [ -n "$gr_want" ]; then gr_ev=$w gr_want=
    elif [ -n "$gr_skip" ]; then gr_skip=
    else
      case $gr_ek in
        git)
          if [ -z "$gr_gc" ]; then [ "$w" != commit ] || gr_gc=1
          else
            case $w in
              --) gr_gc=;;
              --fil|--file|--te|--tem|--temp|--templ|--templa|--templat|--template) gr_want=1;;
              --fil=*|--file=*|--te=*|--tem=*|--temp=*|--templ=*|--templa=*|--templat=*|--template=*) gr_ev=${w#*=};;
              --*) ;;
              -?*)
                x=${w#-}
                while [ -n "$x" ]; do
                  c=${x:0:1}; x=${x:1}
                  case $c in
                    [Ft]) if [ -n "$x" ]; then gr_ev=$x; else gr_want=1; fi; break;;
                    [mCc]) [ -n "$x" ] || gr_skip=1; break;;
                    [Su]) break;;
                  esac
                done;;
            esac
          fi;;
        gh)
          case $w in
            -F|--body-file|--input|--notes-file) gr_want=1;;
            --body-file=*|--input=*|--notes-file=*) gr_ev=${w#*=};;
            -F?*) gr_ev=${w#-F};;
            gist) gr_gc=g;;
            create|edit) [ "$gr_gc" != g ] || gr_gc=f;;
            -*) ;;
            *) [ "$gr_gc" != f ] || gr_ev=$w;;
          esac;;
        up)
          case $w in
            -T|--upload-file|--post-file) gr_want=1;;
            --upload-file=*|--post-file=*) gr_ev=${w#*=};;
          esac;;
      esac
    fi
    # NAME=VALUE before the command word, or after export and the like, reads nothing.
    if [ -n "$gr_as" ]; then
      [ "$gr_as" = 2 ] || [ "${w##*/}" != "$c1" ] || gr_as=
      case $w in [A-Za-z_]*=*) x=${w%%=*}; x=${x%+}; case $x in *[!A-Za-z0-9_]*) ;; *) continue;; esac;; esac
    fi
    if [ -n "${2-}" ]; then case $w in *\\*) w=${w//[\"\']/};; *) continue;; esac; fi   # kit-lint: ok (one word)
    x=; for p in $gr_fp; do case $w in *"$p"*) x=1; break;; esac; done
    [ -n "$x" ] || continue
    x=; case $w in *@?*) x=${w##*@};; esac
    for c in "$gr_ev" "$x"; do
      c=${c##*[/\\]}
      [ -n "$c" ] || continue
      case ${gr_envs:-.} in *" $c "*)
        gr_why=".env holds secrets and never enters context or leaves this machine, and this command gives it as the file a command writes into a commit message or sends (git commit -F, --file, -t or --template; gh -F, --body-file, --input, --notes-file or a gist's file; an @file; curl -T or --upload-file; wget --post-file). Nothing ran. To know which variables exist, read .env.example, or ask the human which variable exists."
        return 0;;
      esac
    done
    gr_cp_word "$w" "$gr_ev"
    [ -z "$gr_why" ] || return 0
  done
}
gr_credential_paths_full() {
  # Run only by guard_rule_credential_paths (gr_fp, gr_list, gr_nc and v are its locals): called any other way it has
  # no command to read, and fails (the guard refuses).
  [ -n "${gr_fp+set}" ] || return 1
  [ -n "$gr_fp" ] || return 0
  [ "${#GR_RAW}" -le 131072 ] ||
    block "this command is longer than the guard reads in time (131072 characters) and it holds the first part of the name of a credential place (.ssh, .aws, .netrc, .config, .env, environ and the like), so the guard refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands, or put the long text in a file."
  local gr_dl=3 gr_late="the guard could not finish reading this command in time (3 s). It refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands."
  local gr_envs=' .env .env.local .env.production .env.prod .env.development .env.dev .env.staging .env.test '
  local gr_msg=", as does a path in a quoted commit message, pull request title or body, or uak msg"
  local gr_why= gr_pl= gr_ifs=$IFS gr_f=$- gr_e= gr_pd= gr_pw= gr_ph= gr_pp= gr_ok= gr_ls=1 gr_hv=${HOME:-} gr_hs= c1= W= gr_l= w= p= x= r= t= c= c0= j= ok= h=
  local gr_y= gr_z= gr_seg= gr_mc=$GR_CMD gr_me=$GR_CMD gr_ch= SEGS= rs= SW= SWN=
  local gr_homes=('[!A-Za-z0-9._~-]~*/' '$HOME/' '${HOME}/' '$USERPROFILE/' '${USERPROFILE}/' '%[Uu][Ss][Ee][Rr][Pp][Rr][Oo][Ff][Ii][Ll][Ee]%/' '/[Hh][Oo][Mm][Ee]/*/' '/[Uu][Ss][Ee][Rr][Ss]/*/' '/[Rr][Oo][Oo][Tt]/')
  gr_hv=${gr_hv//\\//}; gr_hv=${gr_hv%/}
  # The value of HOME, and on Windows its other spelling: Git Bash holds /d/x for D:/x (seen in CI run 51024755640:
  # `cat "D:/ci-tmp/…/h/.netrc"` passed with HOME /d/ci-tmp/…/h), a command may write either, the drive in any case.
  gr_hs=$gr_hv
  case $gr_hv in
    /[A-Za-z]/?*) c=${gr_hv:1:1} t=${gr_hv:2}
      for x in aA bB cC dD eE fF gG hH iI jJ kK lL mM nN oO pP qQ rR sS tT uU vV wW xX yY zZ; do
        case $x in *"$c"*) gr_hs=$gr_hs$NL${x:0:1}:$t$NL${x:1:1}:$t;; esac
      done;;
    [A-Za-z]:/?*) c=${gr_hv:0:1} t=${gr_hv:2}
      for x in aA bB cC dD eE fF gG hH iI jJ kK lL mM nN oO pP qQ rR sS tT uU vV wW xX yY zZ; do
        case $x in *"$c"*) gr_hs=$gr_hs$NL/${x:0:1}$t$NL${x:0:1}:$t$NL${x:1:1}:$t;; esac
      done;;
  esac
  IFS=$NL
  for h in $gr_hs; do IFS=$gr_ifs; gr_cp_esc "$h"; gr_homes[${#gr_homes[@]}]=$gr_e/; done
  IFS=$gr_ifs
  case $gr_f in *f*) ;; *) set -f;; esac
  [ -n "$gr_nc" ] || shopt -s nocasematch
  case " $gr_fp " in *" .env "*) ;; *) gr_envs=;; esac
  # The places whose first part the text holds: the only ones a path is compared with.
  for x in $gr_list; do
    p=${x#*:}; p=${p%%[:/]*}
    case ${x%%:*}:" $gr_fp " in [df]:*" $p "*) gr_pl="$gr_pl $x";; esac
  done
  # 1. In a line that holds a first part, the quoted argument of a message option becomes the word uak_msg (and so does
  # a quoted empty word, which strip_prose leaves for 3+ words of prose: an option before it keeps its value), unless
  # it is double-quoted and holds $( or a backtick (it runs). Only a whole word: a quoted text glued to more text is
  # left as it is.
  case $GR_CMD in *msg*|*learn*|*note*|*commit*|*gh*|*'""'*|*"''"*)
    gr_mc= gr_me=
    IFS=$NL
    for gr_l in $GR_CMD; do
      IFS=$gr_ifs
      [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
      ok=; for p in $gr_fp; do case $gr_l in *"$p"*) ok=1; break;; esac; done
      case $ok$gr_l in
        1*msg*|1*learn*|1*note*|1*commit*|1*gh*|1*'""'*|1*"''"*) ;;
        *) gr_mc=$gr_mc$gr_l$NL gr_me=$gr_me$gr_l$NL; continue;;
      esac
      r=$gr_l gr_seg= gr_ch=1
      while [ -n "$r" ]; do
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        x=${r%%[\"\'\\]*}; gr_mc=$gr_mc$x gr_me=$gr_me$x; r=${r:${#x}}
        case $x in *[\;\&\|\(\)\`]*) gr_y=${x%[\;\&\|\(\)\`]*}; gr_seg=${x:$((${#gr_y} + 1))};; *) gr_seg=$gr_seg$x;; esac
        [ -n "$r" ] || break
        case $r in
          \\*) gr_mc=$gr_mc${r:0:2} gr_me=$gr_me${r:0:2}; gr_seg=$gr_seg${r:0:2}; r=${r:2}; continue;;
          \'*) x=${r#\'}; case $x in *\'*) ;; *) gr_mc=$gr_mc$r gr_me=$gr_me$r; break;; esac
               gr_z=${x%%\'*}; gr_y=\'$gr_z\'; r=${x:$((${#gr_z} + 1))};;
          *) x=${r#\"} gr_y=\"
             while :; do
               gr_z=${x%%[\"\\]*}; gr_y=$gr_y$gr_z; x=${x:${#gr_z}}
               case $x in \\?*) gr_y=$gr_y${x:0:2}; x=${x:2};; \"*) gr_y=$gr_y\"; x=${x#\"}; break;; *) gr_y=; break;; esac
             done
             if [ -z "$gr_y" ]; then gr_mc=$gr_mc$r gr_me=$gr_me$r; break; fi
             r=$x;;
        esac
        # gr_y: the quoted text; gr_seg: its segment up to it. A whole word (a blank or = before it, a blank, an
        # operator or the end after it: -F "".env keeps its .env) or the rest of a -m word, that is empty or the
        # argument of a message option, becomes uak_msg.
        ok=
        case $gr_seg in ''|*[[:space:]=]) case $r in ''|[[:space:]\;\&\|\)\<\>]*) ok=1;; esac;; *[[:space:]]-m|*[[:space:]]-[A-Za-z]*m) ok=1;; esac
        if [ -n "$ok" ]; then
          case $gr_y in '""'|"''") ;;
            \"*'$('*|\"*'`'*) ok=;;
            *)
              ok= t=${gr_seg%"${gr_seg##*[![:space:]]}"} c0= c1= j=
              for w in $gr_seg; do
                case $w in [A-Za-z_]*=*) [ -n "$c0" ] || continue;; esac
                if [ -z "$c0" ]; then
                  c0=${w##*/}
                  case $c0 in bash|sh) c0=;; esac
                  continue
                fi
                if [ -z "$c1" ]; then
                  case $c0:$w in git:-[Cc]) j=1; continue;; git:-*) continue;; esac
                  if [ -n "$j" ]; then j=; continue; fi
                  c1=$w; break
                fi
              done
              case $c0:$c1 in
                git:commit) case $t in *[[:space:]]-m|*[[:space:]]-[A-Za-z]*m|*[[:space:]]--message|*[[:space:]]--message=) ok=1;; esac;;
                gh:pr|gh:issue) case $t in *[[:space:]]--body|*[[:space:]]--body=|*[[:space:]]--title|*[[:space:]]--title=|*[[:space:]]-b|*[[:space:]]-t) ok=1;; esac;;
                uak:msg|uak:learn|uak:note) ok=1;;
              esac;;
          esac
        fi
        if [ -z "$ok" ]; then gr_mc=$gr_mc$gr_y gr_me=$gr_me$gr_y
        else
          gr_mc=${gr_mc}uak_msg
          case $gr_y in '""'|"''") gr_me=${gr_me}uak_msg;; *) gr_me=$gr_me$gr_y;; esac
        fi
        gr_seg=${gr_seg}uak_msg
      done
      gr_mc=$gr_mc$NL gr_me=$gr_me$NL
    done
    IFS=$gr_ifs
    [ -n "$gr_ch" ] || gr_mc=$GR_CMD gr_me=$GR_CMD;;
  esac
  # A command where output can go on to a reader (a pipe, $( ), backticks, <( ), >( ), xargs, read, mapfile, readarray:
  # git commit and uak msg print their message, ls a listing) keeps its message arguments, and its ls is read too.
  case " $gr_mc " in
    *[!\|]\|[!\|]*|*'$('*|*'`'*|*'<('*|*'>('*|*xargs*|*[[:space:]\;\&\(]read[[:space:]\;\&\|\)]*|*[[:space:]\;\&\(]mapfile[[:space:]]*|*[[:space:]\;\&\(]readarray[[:space:]]*)   # kit-lint: ok (words looked for in the command, not run)
      gr_ls= gr_mc=$gr_me;;
  esac
  # 2. The words of gr_mc, one segment a line, through gr_words (its cache is put back for the rules after this one).
  if [ "$gr_mc" = "$GR_CMD" ]; then gr_words; W=$GR_WORDS
  else x=$GR_CMD; GR_CMD=$gr_mc GR_WREAD=; gr_words; W=$GR_WORDS; GR_CMD=$x GR_WREAD= GR_WORDS=
  fi
  IFS=$NL
  for gr_l in $W; do
    IFS=$gr_ifs
    [ -z "$gr_why" ] || break
    [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
    ok=; for p in $gr_fp; do case $gr_l in *"$p"*) ok=1; break;; esac; done
    [ -n "$ok" ] || continue
    gr_cp_seg "$gr_l"
  done
  IFS=$gr_ifs
  # The words that hold a backslash, as written, in the lines that hold a first part.
  case $gr_mc in *\\*)
    IFS=$NL
    for gr_l in $gr_mc; do
      IFS=$gr_ifs
      [ -z "$gr_why" ] || break
      [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
      case $gr_l in *\\*) ;; *) continue;; esac
      ok=; for p in $gr_fp; do case $gr_l in *"$p"*) ok=1; break;; esac; done
      [ -n "$ok" ] || continue
      IFS=';|&()<>`'
      for gr_seg in $gr_l; do IFS=$gr_ifs; [ -n "$gr_why" ] || gr_cp_seg "$gr_seg" 1; done
    done;;
  esac
  IFS=$gr_ifs
  # 3. A home folder whose value holds a blank or a quote. The words above come joined by blanks, so such a value is
  # never one of them (and check_bash drops a quoted text of 3+ words as prose before this rule reads it: CI run
  # 50362432992, a temp folder named José Pérez, `cat "<that home>/.netrc"` passed). Round 5 (the reject of round 4:
  # with HOME …/a b, `cat "<HOME>"/.netrc` passed, the value was looked for in the text as written): the command as it
  # was sent is read by gr_words too (every quote and backslash read as the shell reads them, pieces joined: "<HOME>"/.x,
  # '<HOME>'/.x, a" "b/.x, "<HOME>/.net"rc and $'…' give the same word), one segment a line, and in a segment whose
  # program does not pass, the value (its quotes dropped, as the words have none; each blank as a blank or as \ and a
  # blank, as the last reading keeps an escaped one) followed by / is the home folder, the path up to the next blank.
  # Two words that spell the value between them (cat /x/a b/.netrc) are refused too, and a message is not told from a
  # path there: on such a machine a commit message that spells a place with the home folder's full value is refused.
  # Cost: one more reading of the words, only when the text holds /PLACE after a character other than ~ and a home
  # folder's value holds a blank or a quote; each step below cuts a line once.
  x= gr_y=
  for p in $gr_fp; do
    case $p in .env|environ) continue;; esac
    case $v in *[!~]/"$p"*) x=1; break;; esac
  done
  if [ -n "$x" ] && [ -z "$gr_why" ]; then
    gr_cp_phys
    IFS=$NL
    for h in $gr_hs $gr_ph; do case $h in *[[:space:]\'\"]*) gr_y=1;; esac; done
    IFS=$gr_ifs
  fi
  if [ -n "$gr_y" ]; then
    gr_msg=
    x=$GR_CMD c=${cmd-}
    norm_cmd "$GR_RAW"; GR_CMD=$cmd GR_WREAD=; cmd=$c
    gr_words; W=$GR_WORDS; GR_CMD=$x GR_WREAD= GR_WORDS=
    IFS=$NL
    for gr_l in $W; do
      IFS=$gr_ifs
      ok=; for p in $gr_fp; do case $gr_l in *"$p"*) ok=1; break;; esac; done
      [ -n "$ok" ] || continue
      gr_cp_verb "$gr_l"
      [ -z "$gr_ok" ] || continue
      IFS=$NL
      for h in $gr_hs $gr_ph; do
        IFS=$gr_ifs
        case $h in *[[:space:]\'\"]*) ;; *) continue;; esac
        h=${h//[\"\']/}; gr_z=${h%%" "*}; r=$gr_l   # kit-lint: ok (the value of HOME: short)
        while :; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          t=${r#*"$gr_z"}
          [ "$t" != "$r" ] || break
          r=$t c=$h
          # The rest of the value, piece by piece: a blank (after a backslash or not), then the piece.
          while case $c in *" "*) true;; *) false;; esac; do
            c=${c#*" "}; t=${t#\\}
            case $t in " ${c%%" "*}"*) t=${t#" ${c%%" "*}"};; *) c=; t=; break;; esac
          done
          case $t in /*) ;; *) continue;; esac
          gr_cp_rest "${t%%[[:space:]]*}"
          [ -z "$gr_why" ] || break 3
        done
      done
    done
  fi
  IFS=$gr_ifs
  # 4. A piece whose quotes do not close (amend of 2026-12-22 after the fifth review). gr_words cuts the segments at
  # ; | & ( ) < > and a new line wherever they stand, inside a quoted text too: the piece after such a cut starts
  # inside a quote, so the word reader kept its backslashes as written (grep 'a;b' ~/.n\etrc passed) and its first
  # word was taken for the program (cat 'a;test' ~/.netrc passed as test does). Each segment that holds a quote is
  # read here once more: its quotes and backslashes deleted (x), and whether its quotes close (gr_z empty); when they
  # do not, each of its words that holds a first part is read as any word, and no program passes. A place only
  # mentioned in such a quoted text is refused too (echo 'a; ~/.netrc'): accepted, WHY.md. A piece that holds $' is
  # also read by the guard's word reader as from inside each kind of quote (a ' and a " put before it), so that the
  # escapes of a $'…' after the cut are read (grep 'a;b' ~/$'\056netrc'). Last, and only when nothing was found: the
  # deadline of its loop is its own.
  [ -n "$gr_why" ] || case $gr_mc in *[\"\']*)
    bt_marks "$gr_mc"; rule_segments "$rs"
    IFS=$NL
    for gr_l in $SEGS; do
      IFS=$gr_ifs
      [ -z "$gr_why" ] || break
      case $gr_l in *[\"\']*) ;; *) continue;; esac
      r=$gr_l x= gr_z=
      while [ -n "$r" ]; do
        if [ "$SECONDS" -ge "$gr_dl" ]; then block "$gr_late"; fi
        t=${r%%[\"\'\\]*}; x=$x$t; r=${r:${#t}}
        [ -n "$r" ] || break
        c=${r:0:1}; r=${r:1}
        case $gr_z$c in
          \\) case $r in [\"\'\\]*) r=${r:1};; esac;;
          \'|\") gr_z=$c;;
          \'\'|\"\") gr_z=;;
          \"\\) case $r in [\"\\]*) r=${r:1};; esac;;
        esac
      done
      [ -n "$gr_z" ] || continue
      case $gr_l in *"\$'"*) shell_words "'$gr_l$NL\"$gr_l" 1 || block "$swfail"; x="$x $SW";; esac
      for w in $x; do
        ok=; for p in $gr_fp; do case $w in *"$p"*) ok=1; break;; esac; done
        [ -n "$ok" ] || continue
        gr_cp_word "$w"
        [ -z "$gr_why" ] || break
      done
    done
    IFS=$gr_ifs;;
  esac
  [ -z "$gr_why" ] || block "$gr_why"
  case $gr_f in *f*) ;; *) set +f;; esac
  [ -n "$gr_nc" ] || shopt -u nocasematch
  return 0
}
