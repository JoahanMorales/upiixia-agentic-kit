# shellcheck shell=bash
# The guard's rule for credential files past its stage 0 (UAK-376). guard_rule_credential_paths, in the guard, runs
# the cheap first look and sources this file only for a command that look does not clear (amend of 2026-12-18: bash
# parsed the rule's ~660 lines on every guard call, +8 ms a command), then calls gr_credential_paths_full, which
# reads what stage 0 set in the caller's locals (v, it, gr_hv, gr_f, gr_nc, gr_snd, gr_cd0, r, x, w: bash's dynamic
# scope) and answers as the rule did (block, gr_ask, ask_human or return 0). Sourcing this file only defines the
# function. Bash 3.2+, builtins and POSIX tools only.
# UAK-376: a command that names a credential place of a home folder, or gives .env as the file a command sends or
# commits, is refused. Why (follow-ups I15, 24 and 25, played on 2026-12-15 on main 0349420e1): `cat ~/.ssh/id_rsa`,
# `cat $HOME/.aws/credentials`, `git commit -F ~/.ssh/id_rsa`, `gh pr review 3 --comment -F ~/.netrc` and `git commit
# -F .env` passed with no question: the settings' Read(~/…) deny entries bind Claude's file tools, not a shell command,
# and the guard's .env rule knows cat, grep, cp and the like, not the file options of git and gh.
# The places (the Read(~/…) deny entries of settings.sprint.json and settings.marathon.json; the test holds the two lists
# together): ~/.ssh/ (but a public key, *.pub, and the public known_hosts and config), ~/.aws/, ~/.config/gcloud/,
# ~/.config/gh/, ~/.docker/config.json, ~/.kube/config, ~/.npmrc, ~/.pypirc, ~/.netrc, ~/.git-credentials,
# ~/.claude/.credentials.json, the shell histories, ~/.cargo/credentials.toml, ~/.azure/, ~/.vault-token,
# ~/.config/op/, ~/.gnupg/ (but its public keyring and configuration files), and /proc/*/environ. A home folder is ~
# (and ~NAME), $HOME, ${HOME…}, $USERPROFILE, $HOMEPATH, %USERPROFILE%, %HOMEPATH%, $env:USERPROFILE, the value of HOME,
# /home/NAME, /Users/NAME, C:/Users/NAME, C:\Users\NAME (any quoting, any mix of separators), /c/Users/NAME, /mnt/c/…
# and /cygdrive/c/…, /root and /var/root; letter case is ignored (macOS and Windows ignore it).
# Read on the words of gr_words (quotes, backslashes and $'…' as the shell reads them; quoted prose of 3+ words is not
# there, nor the quoted argument of a message option, whatever its length: git commit -m/--message, gh's --body,
# --title, -b, -t, and uak msg, learn and note; a double-quoted one with $( or a backtick is read, and all of them
# when output can go on to a reader, as for ls below: git commit and uak msg print the message), and on the text as
# written for a word with a backslash (the shell drops it in "C:\Users\…", Windows keeps it): //, /./ and .. are
# resolved; a path starts at a ~ and at a / that follows no letter of a name (so in [/home/…] and x,/home/…); it ends
# where a letter of a name ends (.netrc,r and .netrc] are .netrc), and a file place names its file however much
# follows; a glob or a brace in a part of the path matches what the shell would expand it to (a leading dot only by a
# dot, as without dotglob); a variable set in the same command is read through its value (NAME=VALUE) or as any name
# (for, read, select, printf -v, a substitution), and one at the start of a word as the home folder too; $PWD is the
# guard's folder; a relative path is read from the folder of an earlier cd or pushd of the command (no folder: the
# home folder), from -C DIR (tar, git), or, with .., from $PWD.
# Refused: a word that names a place or a path in it; a folder that holds one (the home folder, ~/.config) only for a
# program that can read every file under it (tar, zip, 7z, rsync, scp, cp, grep, rg, ag, ack, find -exec). Passes: a
# segment of test, [ or [[; of ls when nothing in the command can take its output (a pipe, $( ), backticks, <( ),
# >( ), xargs, read, mapfile); of mkdir, chmod and touch, which print nothing of a file; of ssh-keygen making a new
# key (only -t -b -C -f -N -q -a -Z -m -O -v: no option that reads a key); a public key, ~/.ssh/known_hosts and
# config, gpg's public keyring, trust database and configuration (not authorized_keys: a key written into it logs
# in); a name that only shares a prefix (~/.sshd_notes). ssh
# given a private key (ssh -i, scp -i, GIT_SSH_COMMAND, core.sshCommand, rsync -e "ssh -i …") is refused alike: it
# logs in as the human with the human's key (WHY.md, UAK-376). A command that runs an interpreter (python, node, perl,
# ruby, php, awk, sed, …) or names an ssh command in a variable or a git setting is read again with its quoted text,
# which is its code there.
# .env (the names the .env rule knows, in any spelling or glob) is refused as the file of git commit -F/--file/-t/
# --template, of gh's -F/--body-file/--input/--notes-file or a gist's file, of an @file (curl, gh api -F, httpie), of
# curl -T/--upload-file or wget --post-file.
# HONEST LIMIT (the settings, the gate and the human are the next look): a path made at run time (a variable set by an
# earlier command or outside it, the output of $( ), base64, printf escapes into a variable, eval of built text), a
# script file that reads it, code that builds it from parts (os.path.join(os.environ['HOME'], '.netrc'),
# Path.home()), a relative path after a cd this text cannot follow (cd -, cd "$(…)"), a symlink, a home folder
# elsewhere, a variable glued to a quoted text ($d'me/…': the reading drops the quote, so the name is read longer). The
# text of a command that runs an interpreter is read whole, so a message in that same command that mentions a place is
# refused with it; so is a path given to echo or printf (their output can feed a reader: echo ~/.netrc | xargs cat).
# Cost: first stage 0, in the guard: plain substring tests of check_bash's reading of the command (ctw: quotes,
# backslashes and $'…' already read) for a home folder, /proc, a glob after a slash, a variable and an assignment, a cd,
# .env with a sender; and a text kept by those is cleared all the same when it holds no glob, brace, variable, % or
# backslash, no name of a program that reads whole folders and no first part of a place. Then stage 1, here: the whole
# matching below, with builtins only, on the words of all the text (prose included, cut at each operator, and the text
# as written cut also at quotes and commas, the cut of stage 2's code reading), more loosely (any variable as any
# name, a relative word from / and from the home folder when the text has a cd, pushd or -C); of a text that holds no
# first part of a place and no program that reads whole folders, only the words with a glob, a brace, a variable or a
# % (gr_keep, below). The text is cut into words by the shell's own splitting (IFS), never by a program. A command
# that stage 1 clears starts no process more than before; only past it come gr_words (UAK-375) and stage 2, which
# decides. The test turns both early clearances off in a copy of the guard and
# checks that every answer stays the same (stage_one_never_clears_what_stage_two_refuses). Measured on a slow ARM Linux
# machine (2026-12-17, 200 calls each, medians; round 1 of this rule, then this one): git status 27.8, then 29.3 ms;
# cd ~/proj && npm test | tail -3 39.3, then 37.0 ms (a part that starts no place is skipped at once); cat ~/.ssh/id_rsa
# 68.4, then 70.8 ms. About 1.4 ms of it is bash parsing the longer function on every call (main: 23.0 ms).
gr_credential_paths_full() {
  # Run only by guard_rule_credential_paths past its stage 0 (v, it, gr_hv, gr_f, gr_nc, gr_snd, gr_cd0, r, x and w
  # are its locals, gr_f always set): called any other way it has no command to read, and fails (the guard refuses).
  [ -n "${gr_f+set}" ] || return 1
  local t= c= c0= c1= b= cands= cand= np= s= n= k= j= pi= pc= e= kind= ep= ec= ok= dotok= last= nm= val= starts=
  local W= gr_l= gr_q= gr_qx= gr_n= gr_why= gr_base= gr_sb= gr_cx= gr_ls=1 gr_bulk= gr_ek= gr_gc= gr_want= gr_skip= gr_ev= gr_e2= en=
  local gr_ifs=$IFS T=$'\t' gr_wl= gr_dg= gr_place= gr_label= gr_anc= gr_code= gr_i= gr_lbl= gr_cc=
  local gr_stage= gr_v1= gr_s1= gr_s1c= gr_bs= gr_mc= gr_sshi= gr_bk=0 gr_lv= gr_first= gr_ak=
  local gr_seg= gr_y= gr_z= gr_tl='~' gr_rw= gr_me=  gr_fx= gr_asg= gr_rd= gr_capwhy= gr_cap=2000 gr_k= gr_dl= gr_late= gr_keep= gr_hp= gr_hpd= gr_sn= gr_ht=
  local gr_list='d1:.ssh d1:.aws d2:.config/gcloud d2:.config/gh f2:.docker/config.json f2:.kube/config f1:.npmrc f1:.pypirc f1:.netrc f1:.git-credentials f2:.claude/.credentials.json f1:.bash_history f1:.zsh_history f1:.zhistory f1:.sh_history f4:.local/share/fish/fish_history f2:.cargo/credentials.toml d1:.azure f1:.vault-token d2:.config/op d1:.gnupg'
  local gr_envs='.env .env.local .env.production .env.prod .env.development .env.dev .env.staging .env.test'
  local gr_i0=$' \t\n();|&<>`' gr_px='[*?[{$%]' gr_i1= gr_s1x=   # kit-lint: ok (characters to cut at, not a redirection)
  gr_i1=$gr_i0\"\',
  local gr_nu=$GR_RAW gr_nv=
  # The net's text and values (read in pass B): the text as written (GR_RAW, before check_bash drops prose) with each
  # backslash escape \X read as X; once it names a place's first part after a / that follows no ~ (~/ is read as ever;
  # a value ends in a letter of a name), the home folder's values (HOME's and the folder it links to, one subshell)
  # that hold a blank or a character the shell reads.
  case $gr_nu in *\\*) gr_y=$'\036' gr_z='\'; gr_nu=${gr_nu//"$gr_z$gr_z"/$gr_y}; gr_nu=${gr_nu//"$gr_z"/}; gr_nu=${gr_nu//"$gr_y"/"$gr_z"};; esac
  [ -n "$gr_nc" ] || shopt -s nocasematch
  for e in $gr_list; do ep=${e#*:}; case $gr_nu in *[!~]"/${ep%%/*}"*) gr_nv=$NL; break;; esac; done
  [ -n "$gr_nc" ] || shopt -u nocasematch
  if [ -n "$gr_nv" ]; then
    gr_nv=
    case $gr_hv in ''|/) ;; *[[:space:]\'\"\;\|\&\(\)\<\>\`\*\?\$\!\{\}]*|*\[*|*\]*) gr_nv=$gr_hv$NL;; esac
    [ -n "$gr_hpd" ] || { gr_hpd=1; gr_hp=$(cd -P -- "$HOME" 2>/dev/null && pwd -P) || gr_hp=; }
    case $gr_hp in ''|/|"$gr_hv") ;; *[[:space:]\'\"\;\|\&\(\)\<\>\`\*\?\$\!\{\}]*|*\[*|*\]*) gr_nv=$gr_nv$gr_hp$NL;; esac
  fi
  # A home folder whose value holds a character that cuts the text into words here (a blank, a quote, ; | & ( ) < > `
  # or a comma): each spelling of that value in this rule's copy of the texts (as written, and with a backslash before
  # each such character) becomes first one word, gr_ht, which the / loop reads as ~. Why (CI run 50362432992, HOME
  # /home/runner/work/_temp/José Pérez/…): `cat "<that value>/.netrc"` was cut at the blank and passed.
  case $gr_hv in *[[:space:]\'\"\;\|\&\(\)\<\>\`,]*)
    local GR_CMD="$GR_CMD" GR_RAW="$GR_RAW" GR_WREAD= GR_WORDS= gr_he= gr_hc="$gr_hv"
    gr_ht=$'\037uak-home\037'
    while [ -n "$gr_hc" ]; do
      c=${gr_hc:0:1}; gr_hc=${gr_hc:1}
      case $c in [[:space:]\'\"\;\|\&\(\)\<\>\`,]) gr_he=$gr_he\\$c;; *) gr_he=$gr_he$c;; esac
    done
    v=${v//"$gr_hv"/$gr_ht}; GR_RAW=${GR_RAW//"$gr_hv"/$gr_ht}; GR_CMD=${GR_CMD//"$gr_hv"/$gr_ht}
    GR_RAW=${GR_RAW//"$gr_he"/$gr_ht}; GR_CMD=${GR_CMD//"$gr_he"/$gr_ht};;
  esac
  case $gr_f in *f*) ;; *) set -f;; esac
  case "$GR_CMD" in *dotglob*|*GLOBIGNORE*) gr_dg=1;; esac
  # The first part of each place (.ssh, .config, …): a literal part that is none of them names no place.
  gr_first=' '
  for e in $gr_list; do ep=${e#*:}; gr_first="$gr_first${ep%%/*} "; done
  # Stage 1 asks, with builtins only, whether the text can name a place at all: every word of check_bash's reading (all
  # of the text, prose too), cut at each operator ((, ), ;, |, &, <, >, `), the text as written cut also at quotes and
  # commas (the cut of stage 2's code reading), GR_CMD's words that hold a backslash, any variable as any name,
  # a relative word also from / and from the home folder when the command has a cd, pushd or -C, a home folder itself
  # when it has a program that reads whole folders or a cd. Only then stage 2 reads the segments (gr_words, prose and
  # message arguments dropped) and decides.
  # The cap (fail-closed): a stage reads at most gr_cap (2000) paths (its words with ~, /, \, $ or {, the paths stage 1
  # adds for a cd, each alternative of a brace; in stage 2 first the words and the quoted texts of the command) and 32
  # times as many parts of them (each part of each path, each ~ and / read, a path's letters by 64, each variable, a
  # look of a variable by the command's letters by 64: one long word cannot cost more than 2000 paths). A command that
  # gives stage 2 more is refused with gr_capwhy, never read in part; stage 1 hands it to stage 2. Each string the loops below cut they cut by offset
  # (${r:N}), never by a pattern from its start (${r#*/}), which costs bash a pass per letter: one pass over a long
  # word. Measured on a slow ARM Linux machine (2026-12-18): 2000 paths of the costliest shape read in under 0.5 s;
  # 100,000 characters of each shape the test tries answered in under 1 s. The test's commands of every day hold < 30.
  gr_capwhy="this command gives the guard more to read than it reads in one command in time: more than $gr_cap paths (its words with ~, /, \\, \$ or {, each alternative of a brace; once a path in it may be a credential, also its quoted texts), more than $((gr_cap * 32)) parts of paths (each part, ~ and / read, a long path's letters by 64, each variable, a look of a variable by the command's letters by 64), a word or a path longer than 8192 characters, or, once a path in it may be a credential, more than $((gr_cap * 3)) words or 131072 characters to read. It refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands."
  # The deadline (fail-closed): the hook's timeout is 5 s and past it the harness runs the command unread, so each loop
  # that goes round once a path, a word, a quoted text or a part of a path refuses once the guard has run 3 s (bash's
  # SECONDS counts from the guard's start; an exported SECONDS only moves the refusal earlier). The caps keep each
  # single step short: a word read as a path is at most 8192 characters, stage 2's text at most 131072.
  gr_dl=3
  gr_late="the guard could not finish reading this command in time (3 s). It refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands."
  # The text is cut into words by the shell's own splitting (IFS: no program, any length): check_bash's reading at each
  # blank and operator (gr_i0), the text as written also at quotes and commas (gr_i1, the cut of stage 2's code reading:
  # check_bash's reading drops a quote inside the other kind and glues what is around it, open("/home/u/.netrc'x") is
  # /home/u/.netrcx there).
  case "$v" in *-exec*|*-ok*) gr_fx=1;; esac
  # A name assigned anywhere in the text (stage 1 sends a variable to stage 2 then, which looks it up).
  case "$v" in *[A-Za-z0-9_]=*|*[A-Za-z0-9_]+=*) gr_asg=1;; esac
  # A cd, pushd, -C or --directory anywhere in the text (plain substrings: more than the words, never fewer).
  case "$v" in *cd*|*pushd*|*-C*|*--directory*) gr_s1c=1;; esac
  # A program that reads whole folders: a word of the text, looked for only in the lines that hold one of the names.
  IFS=$NL
  for gr_l in $v; do
    IFS=$gr_ifs
    [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
    case $gr_l in *tar*|*zip*|*7z*|*rsync*|*cp*|*rg*|*grep*|*ag*|*ack*|*find*) ;; *) continue;; esac
    IFS=$gr_i0
    for w in $gr_l; do
      case ${w##*/} in
        tar|bsdtar|gtar|zip|7z|7za|rsync|scp|cp|rg|grep|egrep|fgrep|ag|ack) gr_s1=1; break 2;;
        find) [ -z "$gr_fx" ] || { gr_s1=1; break 2; };;
      esac
    done
  done
  IFS=$gr_ifs
  # What stage 1 reads as a path (gr_keep). A place is matched part by part, and a part of the command matches a
  # place's part only as the same letters or through a glob, a brace, a variable or a %NAME%. So when no text of the
  # command (check_bash's reading, the text as written) and not the guard's folder holds the first part of any place
  # (.ssh, .aws, .config, ... of gr_list, or environ; letter case ignored), a word without * ? [ { $ or % names no
  # place; a folder that holds one is refused only for a program that reads whole folders (gr_s1); and .env only as
  # those letters or through a glob. With none of the three in the text, stage 1 reads only the words that hold one of
  # those characters, found with one look a line and a word: the other words (ordinary paths, the text of a
  # here-document, the files of git add) are data to this rule, are not counted for the cap and cost that one look.
  # Otherwise every word of the text is read. Past gr_cap such words stage 1 hands the command to stage 2 unread.
  gr_keep=$gr_s1
  if [ -z "$gr_keep" ]; then
    [ -n "$gr_nc" ] || shopt -s nocasematch
    x=$v$NL$GR_RAW$NL$PWD
    case $x in *environ*) gr_keep=1;; esac
    [ -z "$gr_snd" ] || case $x in *.env*) gr_keep=1;; esac
    for e in $gr_list; do [ -z "$gr_keep" ] || break; ep=${e#*:}; case $x in *"${ep%%/*}"*) gr_keep=1;; esac; done
    [ -n "$gr_nc" ] || shopt -u nocasematch
  fi
  if [ -n "$gr_keep" ]; then gr_v1=$v; [ "$GR_RAW" = "$v" ] || gr_rw=$GR_RAW
  else
    # Such a word is read when it also holds a ~, /, \ or % (it can be a path), when the text has a cd or a folder
    # option (a relative word is read from the home folder) or a program that may send a file (a glob can be .env),
    # or when it holds a $ and the text assigns a name.
    gr_n=0
    for gr_i in 1 2; do
      t= x=$v c=$gr_i0; [ "$gr_i" = 1 ] || { x= c=$gr_i1; [ "$GR_RAW" = "$v" ] || x=$GR_RAW; }
      IFS=$NL
      for gr_l in $x; do
        IFS=$gr_ifs
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        case $gr_l in *$gr_px*) ;; *) continue;; esac
        IFS=$c
        for w in $gr_l; do
          case $w in *$gr_px*) ;; *) continue;; esac
          case $w in
            *[~/\%]*) ;;
            *'$'*) [ -n "$gr_s1c$gr_snd$gr_asg" ] || continue;;
            *) [ -n "$gr_s1c$gr_snd" ] || continue;;
          esac
          t="$t $w"; gr_n=$((gr_n + 1)); [ "$gr_n" -le "$gr_cap" ] || { gr_s1x=1; break 3; }
        done
      done
      IFS=$gr_ifs
      if [ "$gr_i" = 1 ]; then gr_v1=$t; else gr_rw=$t; fi
    done
    IFS=$gr_ifs
  fi
  for gr_stage in 1 2; do
    gr_q=(-) gr_n=0 gr_k=0 gr_why= gr_base=
    if [ "$gr_stage" = 1 ]; then
      [ -z "$gr_s1x" ] || continue
      [ -z "$gr_cd0" ] || gr_s1c=1
      IFS=$gr_i0
      for w in $gr_v1; do
        IFS=$gr_ifs
        [ -n "$w" ] || continue
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        case $w in *[~/\\\$]*|*'{'*) gr_q[${#gr_q[@]}]="1$T$w";; esac
        case $w in /*|'~'*|'$'*|-*) ;; *) [ -z "$gr_s1c" ] || { gr_q[${#gr_q[@]}]="1$T~/$w"; gr_q[${#gr_q[@]}]="1$T/$w"; };; esac
        case /$w/ in
          */../*) gr_q[${#gr_q[@]}]="1$T$PWD/$w";;
        esac
        [ "${#gr_q[@]}" -le $((gr_cap + 1)) ] || { gr_why=1; break; }
        # .env as a value (after =, @, -F or -t, or alone), with a program that may send it.
        case $w in *.*)
          case $gr_snd in 1)
            x=${w##*/}
            [ -n "$gr_nc" ] || shopt -s nocasematch
            for c in "$x" "${x##*=}" "${x##*@}" "${x#*F}" "${x#*t}"; do
              case $c in .*) ;; *) continue;; esac
              for en in $gr_envs; do case $en in $c) gr_why=1; break;; esac; done
              [ -z "$gr_why" ] || break
            done
            [ -n "$gr_nc" ] || shopt -u nocasematch;;
          esac;;
        esac
        [ -z "$gr_why" ] || break
      done
      IFS=$gr_ifs
      [ -z "$gr_why" ] || continue
      IFS=$gr_i1
      for w in $gr_rw; do
        IFS=$gr_ifs
        case $w in *[~/\\\$%]*|*'{'*) gr_q[${#gr_q[@]}]="1$T$w";; esac
        [ "${#gr_q[@]}" -le $((gr_cap + 1)) ] || { gr_why=1; break; }
      done
      IFS=$gr_ifs
    else
      # 2. The words, one segment a line. First the quoted argument of a message option becomes the word uak_msg (and so
      # does a quoted empty word, which strip_prose leaves for 3+ words of prose: an option before it keeps its value),
      # unless it is double-quoted and holds $( or a backtick (it runs). Only a whole word: a quoted text glued to more
      # text ($'…' and $"…" too, after their $) is left as it is.
      [ "${#GR_CMD}" -le 131072 ] || block "$gr_capwhy"
      # The cap counts what stage 2 reads (GR_CMD: a here-document's body that nothing runs and quoted prose of 3 or
      # more words dropped), its words that can be paths (not every word: a 300-line here-document that is read holds
      # 3,000 words and few paths): past it the command is refused before the rest is read.
      for w in $GR_CMD; do
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        case $w in *[~/\\\$]*|*'{'*) gr_n=$((gr_n + 1)); [ "$gr_n" -le "$gr_cap" ] || block "$gr_capwhy";; esac
      done
      gr_n=0
      gr_mc=$GR_CMD gr_me=$GR_CMD
      case "$GR_CMD" in
        *msg*|*learn*|*note*|*commit*|*gh*|*'""'*|*"''"*)
          gr_mc= gr_me= r=$GR_CMD gr_seg=
          while [ -n "$r" ]; do
            [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
            x=${r%%[\"\'\\]*}; gr_mc=$gr_mc$x gr_me=$gr_me$x; r=${r:${#x}}
            case $x in *[\;\&\|\(\)\`$NL]*) gr_y=${x%[\;\&\|\(\)\`$NL]*}; gr_seg=${x:$((${#gr_y} + 1))};; *) gr_seg=$gr_seg$x;; esac
            [ -n "$r" ] || break
            gr_n=$((gr_n + 1)); [ "$gr_n" -le "$gr_cap" ] || block "$gr_capwhy"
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
          done;;
      esac
      # A command where output can go on to a reader (a pipe, $( ), backticks, <( ), >( ), xargs, read, mapfile,
      # readarray: git commit and uak msg print their message, ls a listing) keeps its message arguments, and its ls is
      # read too. eval takes output only through one of these.
      x=" ${gr_mc//||/} "
      case "$x" in
        *'|'*|*'$('*|*'`'*|*'<('*|*'>('*|*xargs*|*[[:space:]\;\&\(]read[[:space:]\;\&\|\)]*|*[[:space:]\;\&\(]mapfile[[:space:]]*|*[[:space:]\;\&\(]readarray[[:space:]]*)   # kit-lint: ok (words looked for in the command, not run)
          gr_ls= gr_mc=$gr_me;;
      esac
      # The words of gr_mc, through gr_words (its cache is put back for the rules after this one).
      if [ "$gr_mc" = "$GR_CMD" ]; then gr_words; W=$GR_WORDS
      else x=$GR_CMD; GR_CMD=$gr_mc GR_WREAD=; gr_words; W=$GR_WORDS; GR_CMD=$x GR_WREAD= GR_WORDS=
      fi
      # Pass A: each segment's program, the .env file options, the folder of cd and -C; every word (and its path from
      # that folder) goes to the queue gr_q as "KIND<TAB>TEXT" (KIND 0: a word, 1: a word of a program that reads whole
      # folders, 2: a word of an interpreter's code).
      gr_wl=" $W "
      # Every word costs pass A a look: three times the cap of them (a 300-line here-document that is read holds
      # 3,000 to 5,000 words, few of them paths), so that 30,000 words are refused at once, not by the deadline.
      set -- $W; [ "$#" -le $((gr_cap * 3)) ] || block "$gr_capwhy"
      for w; do [ "${#w}" -le 8192 ] || block "$gr_capwhy"; done
      case $gr_wl in *[[:space:]]read[[:space:]]*|*[[:space:]]mapfile[[:space:]]*|*[[:space:]]readarray[[:space:]]*) gr_rd=1;; esac   # kit-lint: ok (words looked for in the command, not run)
      IFS=$NL
      for gr_l in $W; do
        IFS=$gr_ifs
        [ -z "$gr_why" ] || break
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        c0= c1= x=
        for w in $gr_l; do
          case $w in [A-Za-z_]*=*) continue;; esac
          [ -n "$c0" ] || c0=$w
          case ${w##*/} in sudo|doas|env|nice|nohup|time|command|exec|builtin|stdbuf|ionice|timeout) x=1; continue;; esac
          if [ -n "$x" ]; then case $w in -*|[0-9]*) continue;; esac; fi
          c1=${w##*/}; break
        done
        # A segment of assignments only (x=~/.netrc): its words, as written.
        if [ -z "$c0" ]; then for w in $gr_l; do gr_q[${#gr_q[@]}]="0$T$w"; done; continue; fi
        case $c0 in test|'['|'[[') continue;; ls) [ -z "$gr_ls" ] || continue;; esac
        # mkdir, chmod and touch print nothing of a file; ssh-keygen with only the options that make a new key neither.
        case $c1 in
          mkdir|chmod|touch) continue;;
          ssh-keygen)
            ok=1 j= x=
            for w in $gr_l; do
              if [ -z "$x" ]; then [ "${w##*/}" != ssh-keygen ] || x=1; continue; fi
              if [ -n "$j" ]; then j=; continue; fi
              case $w in
                -?*)
                  r=${w#-}
                  while [ -n "$r" ]; do
                    c=${r:0:1}; r=${r:1}
                    case $c in
                      [bCfNtaZmO]) [ -n "$r" ] || j=1; break;;
                      [qv]) ;;
                      *) ok=; break;;
                    esac
                  done;;
                *) ok=;;
              esac
              [ -n "$ok" ] || break
            done
            [ -z "$ok" ] || [ -n "$j" ] || continue;;
        esac
        for w in $gr_l; do
          case ${w##*/} in python|python[0-9]*|pypy*|py|node|nodejs|deno|bun|perl|perl[0-9]*|ruby|irb|php|php[0-9]*|lua|lua[0-9]*|luajit|Rscript|R|julia|osascript|pwsh|powershell|powershell.exe|awk|gawk|mawk|nawk|busybox|sed|gsed|tclsh|wish|groovy|swift|ts-node|tsx|jshell|sqlite3|watch|tmux|screen|su|script) gr_code=1;; esac
        done
        gr_bulk= gr_ek= gr_gc= gr_want= gr_skip= gr_sb= gr_cx=
        case $c1 in
          tar|bsdtar|gtar|zip|7z|7za|rsync|scp|cp|rg|grep|egrep|fgrep|ag|ack) gr_bulk=1;;
          find) case " $gr_l " in *' -exec'*|*' -ok '*|*' -okdir '*) gr_bulk=1;; esac;;
        esac
        case $c1 in ssh|scp|sftp|autossh|sshfs|mosh) case " $gr_l " in *' -i'*) gr_sshi=1;; esac;; esac
        case $c1 in git|git.exe) gr_ek=git;; gh|gh.exe) gr_ek=gh;; curl|curl.exe|wget|wget.exe) gr_ek=up;; esac
        b=0; [ -z "$gr_bulk" ] || b=1 gr_bk=1
        for w in $gr_l; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          # .env as the file of an option that sends or commits it (gr_ek: git commit, gh, curl or wget), or an @file.
          gr_ev=
          if [ -n "$gr_want" ]; then gr_ev=$w; gr_want=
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
                          F|t) if [ -n "$x" ]; then gr_ev=$x; else gr_want=1; fi; break;;
                          m|C|c) [ -n "$x" ] || gr_skip=1; break;;
                          S|u) break;;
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
          gr_e2=; [ -z "$gr_ev" ] || gr_e2=$gr_ek$T$gr_ev
          case $w in @?*) gr_e2=$gr_e2$NL"up$T${w#@}";; *=@?*) gr_e2=$gr_e2$NL"up$T${w##*=@}";; esac
          r=$gr_e2$NL
          while [ -n "$gr_e2" ] && [ -n "$r" ]; do
            x=${r%%"$NL"*}; r=${r:$((${#x} + 1))}
            [ -n "$x" ] || continue
            kind=${x%%"$T"*}; val=${x#*"$T"}
            # $NAME or ${NAME}: the value of NAME=VALUE in the same command (a look, counted as stage 2's are).
            case $val in '$'*) nm=${val#'$'}; nm=${nm#'{'}; nm=${nm%'}'}
              gr_k=$((gr_k + 1 + ${#gr_wl} / 64)); [ "$gr_k" -le $((gr_cap * 32)) ] || block "$gr_capwhy"
              case $gr_wl in *[[:space:]]"$nm="*)
                x=${gr_wl%%[[:space:]]"$nm="*}; val=${gr_wl:$((${#x} + ${#nm} + 2))}; val=${val%%[[:space:]]*};;
              esac;;
            esac
            val=${val##*/}
            case $val in .*) ;; *) continue;; esac
            [ -n "$gr_nc" ] || shopt -s nocasematch
            for en in $gr_envs; do case $en in $val) it=; break;; *) it=1;; esac; done
            [ -n "$gr_nc" ] || shopt -u nocasematch
            [ -z "$it" ] || continue
            case $kind in
              git) x="the file of git commit's -F, --file, -t or --template, so its contents would be written into a commit message";;
              gh) x="the file of a gh command (-F, --body-file, --input, --notes-file, or a gist's file), so its contents would be sent to GitHub";;
              *) x="a file to send (an @file of curl, gh api -F or httpie, curl -T or --upload-file, wget --post-file), so its contents would leave this machine";;
            esac
            gr_why=".env holds secrets and never enters context or leaves this machine, and this command gives it as $x. Nothing ran. To know which variables exist, read .env.example, or ask the human which variable exists."
            break
          done
          [ -z "$gr_why" ] || break
          # The word, and its path from the folder of -C or an earlier cd (none: from $PWD when it holds ..).
          gr_q[${#gr_q[@]}]=$b$T$w
          case $w in
            /*|'~'*|'$'*|-*) ;;
            *)
              if [ -n "$gr_sb" ]; then gr_q[${#gr_q[@]}]=$b$T$gr_sb/$w
              elif [ -n "$gr_base" ]; then gr_q[${#gr_q[@]}]=$b$T$gr_base/$w
              else case /$w/ in */../*) gr_q[${#gr_q[@]}]=$b$T$PWD/$w;; esac
              fi;;
          esac
          if [ -n "$gr_cx" ]; then
            case $w in /*|'~'*|'$'*) gr_sb=$w;; *) gr_sb=${gr_sb:-${gr_base:-$PWD}}/$w;; esac
          fi
          gr_cx=; case $w in -C) gr_cx=1;; --directory=?*) gr_sb=${w#*=};; esac
        done
        # cd and pushd: the folder the next segments' relative paths are read from (cd with no folder: the home folder).
        case $c0 in cd|pushd)
          x=
          for w in $gr_l; do case $w in "$c0"|--) ;; -) x=-;; -*) ;; *) x=$w;; esac; done
          case $x in
            '') [ "$c0" = pushd ] || gr_base='~';;
            -) gr_base=;;
            /*|'~'*|'$'*) gr_base=$x;;
            *) gr_base=${gr_base:-$PWD}/$x;;
          esac;;
        esac
      done
      IFS=$gr_ifs
      # An ssh command in a variable or a git setting (GIT_SSH_COMMAND, core.sshCommand, RSYNC_RSH, rsync -e "ssh …"):
      # its text is a command, which strip_prose dropped as prose.
      case "$GR_RAW" in
        *GIT_SSH*|*[Ss][Ss][Hh][Cc][Oo][Mm][Mm][Aa][Nn][Dd]*|*RSYNC_RSH*|*rsync*-e*ssh*|*rsync*--rsh*)
          gr_code=${gr_code:-0}
          case "$GR_RAW" in *GIT_SSH*|*[Ss][Ss][Hh][Cc][Oo][Mm][Mm][Aa][Nn][Dd]*|*RSYNC_RSH*|*-e[[:space:]][\"\']ssh*-i*|*--rsh=*-i*) gr_sshi=1;; esac;;
      esac
      # An interpreter's code: its quoted text, which the words above do not hold, read too (check_bash's reading, cut as
      # stage 1 cut it). Also a command with the payload's \t or \r inside a word: GR_CMD reads it as a blank, the shell
      # as the letter after a backslash (cat ~/.ne\trc is cat ~/.netrc), and check_bash's reading holds that one too.
      # The payload's \n is a new line here as everywhere in the guard (a here-document is made of them), so ~/.\netrc
      # is not read (HONEST LIMIT).
      [ -n "$gr_code" ] || case "$GR_RAW" in *[!\ n\\]\\[tr]*) gr_code=0;; esac
      if [ -z "$gr_why" ] && [ -n "$gr_code" ]; then
        b=2; [ "$gr_code" = 1 ] || b=0
        IFS=$gr_i0
        for w in $v; do IFS=$gr_ifs; [ -z "$w" ] || gr_q[${#gr_q[@]}]=$b$T$w; done
        IFS=$gr_i1
        [ "$GR_RAW" = "$v" ] || for w in $GR_RAW; do IFS=$gr_ifs; [ -z "$w" ] || gr_q[${#gr_q[@]}]=$b$T$w; done
        IFS=$gr_ifs
      fi
      # The words that hold a backslash, as written (gr_mc, the message arguments dropped): the shell drops the
      # backslashes of "C:\Users\…", Windows reads them as separators.
      if [ -z "$gr_why" ]; then
        gr_bs=; case "$gr_mc" in *\\*) gr_bs=$gr_mc;; esac
        # A backslash at the end of a cut word stood before the character the cut took away (find's \; and {}\;, a
        # quote): the shell's escape of that character, no separator of a path (read as one, \; was the folder /).
        IFS=$gr_i1
        for w in $gr_bs; do IFS=$gr_ifs; w=${w%\\}; case $w in *\\*) gr_q[${#gr_q[@]}]=$gr_bk$T$w;; esac; done
        IFS=$gr_ifs
      fi
    fi
    # The net (maintainer's decision of 2026-12-18) for a home folder whose value holds a blank or a character the shell
    # reads (gr_nv): check_bash drops a quoted text of 3+ words as prose before this rule reads GR_CMD, so `cat "<such
    # a home>/.netrc"` came to stage 2 as `cat ""` (CI: a temp folder named José Pérez), and a backslash before a [ or ]
    # of the value kept it unread. In gr_nu each value followed by / is queued as ~/ and the rest of its word, read
    # below as every word (the same places, public keys and prefixes). Stage 2 leaves out a segment whose program passes
    # a path (test, [, [[, ls when nothing takes its output; mkdir, chmod, touch); stage 1 none. Accepted over-refusal
    # (safe direction, rare): on such a machine a commit message or a note that spells a credential file's full path
    # with the home folder's value is refused too, as prose is not told from a path there (so is ssh-keygen making a
    # new key at such a path).
    if [ -z "$gr_why" ] && [ -n "$gr_nv" ]; then
      gr_y=$gr_nv b=0; [ -z "$gr_s1" ] || b=1
      while [ -n "$gr_y" ]; do
        e=${gr_y%%"$NL"*}; gr_y=${gr_y:$((${#e} + 1))}; e=${e%/} r=$gr_nu pc= ok=
        while :; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          x=${r%%"$e"/*}; [ "$x" != "$r" ] || break
          r=${r:$((${#x} + ${#e} + 1))}
          if [ "$gr_stage" = 2 ]; then
            k=
            case $x in *[\;\&\|\(\)\`$NL]*) gr_z=${x%[\;\&\|\(\)\`$NL]*}; x=${x:$((${#gr_z} + 1))}; k=1;; esac
            if [ -n "$k" ] || [ -z "$pc" ]; then
              pc=1 ok= c0= c1= j=
              for w in $x; do
                case $w in [A-Za-z_]*=*) continue;; esac
                [ -n "$c0" ] || c0=$w
                case ${w##*/} in sudo|doas|env|nice|nohup|time|command|exec|builtin|stdbuf|ionice|timeout) j=1; continue;; esac
                if [ -n "$j" ]; then case $w in -*|[0-9]*) continue;; esac; fi
                c1=${w##*/}; break
              done
              case $c0 in test|'['|'[[') ok=1;; ls) [ -z "$gr_ls" ] || ok=1;; esac
              case $c1 in mkdir|chmod|touch) ok=1;; esac
            fi
            [ -z "$ok" ] || continue
          fi
          w=${r%%[[:space:]\"\'\;\|\&\(\)\<\>\`,]*}
          gr_q[${#gr_q[@]}]="$b$T~/$w"
        done
      done
    fi
    # 3. Pass B: each queued text as paths, matched against the places (letter case ignored).
    [ -n "$gr_why" ] || [ -n "$gr_nc" ] || shopt -s nocasematch
    gr_n=0
    for gr_qx in "${gr_q[@]}"; do
      [ -z "$gr_why" ] || break
      [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
      [ "${#gr_qx}" -le 8194 ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
      t=$gr_qx$NL
      while [ -z "$gr_why" ] && [ -n "$t" ]; do
        [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
        x=${t%%"$NL"*}; t=${t:$((${#x} + 1))}
        case $x in *[~/\\\$%]*) ;; *) continue;; esac
        gr_n=$((gr_n + 1)); [ "$gr_n" -le "$gr_cap" ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
        b=${x%%"$T"*}; w=${x#*"$T"}
        dotok=$gr_dg; case $b in *d) b=${b%d} dotok=1;; esac
        # cmd's home folder: %USERPROFILE%, %HOMEPATH% (%HOMEDRIVE%%HOMEPATH% is then X:~), %HOME% are ~.
        case $w in *%*%*)
          w=${w//%[Uu][Ss][Ee][Rr][Pp][Rr][Oo][Ff][Ii][Ll][Ee]%/$gr_tl}
          w=${w//%[Hh][Oo][Mm][Ee][Pp][Aa][Tt][Hh]%/$gr_tl}; w=${w//%[Hh][Oo][Mm][Ee]%/$gr_tl};;
        esac
        w=${w//\\//}
        # Variables: HOME, USERPROFILE and HOMEPATH (also $env:NAME and ${env:NAME}) are ~, PWD the guard's folder; in
        # stage 2 NAME=VALUE of the command its value, a name set by for, read, select or printf -v, and a substitution,
        # any name (at the start of a word, the home folder too), any other stays as text; in stage 1 any name is any
        # text, and a text that assigns a name sends it to stage 2. Each variable is counted.
        x= r=$w gr_lv= gr_sn=' '
        while case $r in *'$'*) true;; *) false;; esac; do
          gr_k=$((gr_k + 1)); [ "$gr_k" -le $((gr_cap * 32)) ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
          gr_z=${r%%'$'*}; x=$x$gr_z; r=${r:$((${#gr_z} + 1))}
          case $r in
            '{'*)
              r=${r#'{'}
              case $r in env:*) r=${r#????};; esac
              nm=${r%%[!A-Za-z0-9_]*}; case $r in *'}'*) gr_z=${r%%'}'*}; r=${r:$((${#gr_z} + 1))};; *) r=;; esac;;
            *)
              nm=${r%%[!A-Za-z0-9_]*}; r=${r:${#nm}}
              case $nm$r in env:[A-Za-z_]*) r=${r#:}; nm=${r%%[!A-Za-z0-9_]*}; r=${r:${#nm}};; esac;;
          esac
          case $nm in
            HOME|USERPROFILE|HOMEPATH) x=$x'~';;
            '') x=$x'*'; dotok=1;;
            *)
              if [ "$gr_stage" = 1 ]; then
                [ -z "$gr_asg" ] || gr_why=1
                case $nm in PWD) x=$x$PWD;; *) [ -n "$x" ] || gr_lv=1; x=$x'*'; dotok=1;; esac
              else
                # A look reads all the command: one part per 64 characters of it.
                gr_k=$((gr_k + ${#gr_wl} / 64)); [ "$gr_k" -le $((gr_cap * 32)) ] || block "$gr_capwhy"
                # A name looked up again in the same word (PATH=$HOME/bin:$PATH) is any text: its value may name itself.
                case $gr_sn in *" $nm "*) gr_y=1;; *) gr_y= gr_sn="$gr_sn$nm ";; esac
                case $gr_y:$gr_wl in
                  1:*) [ -n "$x" ] || gr_lv=1; x=$x'*'; dotok=1;;
                  *[[:space:]]"$nm="*) val=${gr_wl%%[[:space:]]"$nm="*}; val=${gr_wl:$((${#val} + ${#nm} + 2))}; r=${val%%[[:space:]]*}$r;;
                  *[[:space:]]for[[:space:]]"$nm"[[:space:]]*|*[[:space:]]select[[:space:]]"$nm"[[:space:]]*|*-v[[:space:]]"$nm"[[:space:]]*) [ -n "$x" ] || gr_lv=1; x=$x'*'; dotok=1;;
                  *) if [ -n "$gr_rd" ]; then [ -n "$x" ] || gr_lv=1; x=$x'*'; dotok=1
                     else case $nm in PWD) x=$x$PWD;; *) x=$x'$'$nm;; esac; fi;;
                esac
              fi;;
          esac
        done
        w=$x$r
        if [ -n "$gr_hv" ] && [ "$gr_hv" != / ]; then case $w in *"$gr_hv"*) w=${w//"$gr_hv"/'~'};; esac; fi
        [ -z "$gr_ht" ] || case $w in *"$gr_ht"*) w=${w//"$gr_ht"/'~'};; esac
        # A path read from $PWD (a cd .., a relative word): $PWD may be spelled as the file system spells it while HOME
        # goes through a link (macOS: /var is /private/var), so the home folder is also read in that spelling (one
        # subshell, the first time only).
        case $w in "$PWD"*)
          [ -n "$gr_hpd" ] || { gr_hpd=1; gr_hp=$(cd -P -- "$HOME" 2>/dev/null && pwd -P) || gr_hp=; }
          case $gr_hp in ''|/|"$gr_hv") ;; *) case $w in *"$gr_hp"*) w=${w//"$gr_hp"/'~'};; esac;; esac;;
        esac
        # No / and no ~ left (its variables read, \ and %…% too): it names no path.
        case $w in *[/~]*) ;; *) continue;; esac
        # A brace: the innermost one before the first } with a comma gives its words back to the queue, one per
        # alternative (each counted as it is read); a sequence {a..b} is any text, dot included.
        case $w in *'{'*'}'*)
          x=${w%%'}'*}
          case $x in *'{'*)
            c=${w:$((${#x} + 1))}; r=$x; x=${x%'{'*}; r=${r:$((${#x} + 1))}
            case $r in
              *,*)
                cands= r=$r, k=$b; [ -z "$dotok" ] || k=${b}d
                while [ -n "$r" ]; do gr_z=${r%%,*}; cands=$cands$k$T$x$gr_z$c$NL; r=${r:$((${#gr_z} + 1))}; done
                t=$cands$t; continue;;
              *..*) w=$x'*'$c dotok=1;;
            esac;;
          esac;;
        esac
        # The paths in the word: after each ~ (~NAME too); at each / that follows no letter of a name (the start of the
        # word, an =, @, :, a bracket, a comma, a quote…), and after -X; a variable of any value at its start as the home
        # folder. Each is also read cut where a letter of a name ends (.netrc,r is .netrc), with and without the glob
        # letters.
        cands= r=$w
        while case $r in *'~'*) true;; *) false;; esac; do
          gr_z=${r%%'~'*}; r=${r:$((${#gr_z} + 1))}
          gr_k=$((gr_k + 1 + ${#r} / 64)); [ "$gr_k" -le $((gr_cap * 32)) ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
          case $r in
            ''|/*) cands=$cands$NL/home/u$r;;
            [A-Za-z_]*) nm=${r%%/*}; case $nm in *[!A-Za-z0-9_.-]*) ;; *) cands=$cands$NL/home/$r;; esac;;
          esac
        done
        case $w in -[A-Za-z]/*) cands=$cands$NL${w#-?};; esac
        [ -z "$gr_lv" ] || case $w in '*'/?*) cands=$cands$NL/home/u${w#'*'};; esac
        # (Only the last letter before each / counts: the start of the word, or a part with none, is a /.)
        gr_y= r=$w
        while case $r in */*) true;; *) false;; esac; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          x=${r%%/*}; r=${r:$((${#x} + 1))}
          gr_k=$((gr_k + 1 + ${#r} / 64)); [ "$gr_k" -le $((gr_cap * 32)) ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
          [ -z "$x" ] || gr_y=$x
          case $gr_y in ''|*[!]A-Za-z0-9._~*?\$/-]) cands=$cands$NL/$r;; esac
          gr_y=/
        done
        r= gr_z=$cands$NL
        while [ -n "$gr_z" ]; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          cand=${gr_z%%"$NL"*}; gr_z=${gr_z:$((${#cand} + 1))}
          [ -n "$cand" ] || continue
          r=$r$NL$cand
          # A cut right after a / would name the folder, not a part of the name: not read.
          x=${cand%%[!A-Za-z0-9._/-]*}; case $x in */) x=$cand;; esac; [ "$x" = "$cand" ] || r=$r$NL$x
          c=${cand%%[!]A-Za-z0-9._/*?[-]*}; case $c in */) c=$cand;; esac; [ "$c" = "$cand" ] || [ "$c" = "$x" ] || r=$r$NL$c
          c=${cand%%[!A-Za-z0-9._/*?-]*}; case $c in */) c=$cand;; esac; [ "$c" = "$cand" ] || [ "$c" = "$x" ] || r=$r$NL$c
        done
        r=$r$NL
        while [ -z "$gr_why" ] && [ -n "$r" ]; do
          [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
          cand=${r%%"$NL"*}; r=${r:$((${#cand} + 1))}
          [ -n "$cand" ] || continue
          np=
          IFS=/
          # Each part of each path is counted (gr_k: the parts of paths, each ~ and / read, a path's letters by 64, a
          # variable, a look by the command's letters by 64; at most 32 a path on average).
          set -- $cand; gr_k=$((gr_k + $#)); [ "$gr_k" -le $((gr_cap * 32)) ] || { [ "$gr_stage" = 2 ] || { gr_why=1; break; }; block "$gr_capwhy"; }
          for c in $cand; do
            case $c in ''|.) ;; ..) np=${np%/*};; *) np=$np/$c;; esac
          done
          set -- ${np#/}
          IFS=$gr_ifs
          # The home folders in the path: the number of the part after the user's folder.
          starts= gr_anc= gr_place= gr_ak=
          if [ "$#" -eq 0 ]; then gr_anc=home
          else
            case home in $1) if [ "$#" -ge 2 ]; then starts="$starts 3"; else gr_anc=home; fi;; esac
            case users in $1) if [ "$#" -ge 2 ]; then starts="$starts 3"; else gr_anc=home; fi;; esac
            case root in $1) starts="$starts 2";; esac
            if [ "$#" -ge 2 ]; then
              case var in $1) case root in $2) starts="$starts 3";; esac;; esac
              case $1 in ?|*[*?[]*) case users in $2) if [ "$#" -ge 3 ]; then starts="$starts 4"; else gr_anc=home; fi;; esac;; esac
            fi
            if [ "$#" -ge 3 ]; then
              gr_cc=; case mnt in $1) gr_cc=1;; esac; case cygdrive in $1) gr_cc=1;; esac
              if [ -n "$gr_cc" ]; then
                case $2 in ?|*[*?[]*) case users in $3) if [ "$#" -ge 4 ]; then starts="$starts 5"; else gr_anc=home; fi;; esac;; esac
              fi
            fi
            case proc in $1)
              if [ "$#" -le 2 ]; then
                if [ "$#" = 1 ]; then gr_anc=${gr_anc:-proc}
                else case $2 in self|thread-self|*[0-9]*|*[*?[]*) gr_anc=${gr_anc:-proc};; esac; fi
              else
                gr_i=3
                while [ "$gr_i" -le "$#" ]; do
                  case environ in ${!gr_i}) gr_place='/proc/*/environ' gr_label='the environment of a process, which holds its tokens'; break;; esac
                  gr_i=$((gr_i + 1))
                done
              fi;;
            esac
          fi
          for s in $starts; do
            [ -z "$gr_place" ] || break
            n=$(($# - s + 1))
            if [ "$n" -le 0 ]; then gr_anc=home; continue; fi
            pc=${!s}
            case $pc in *[*?[]*) ;; *) case $gr_first in *" $pc "*) ;; *) continue;; esac;; esac
            for e in $gr_list; do
              kind=${e%%:*}; ep=${e#*:}; k=${kind#?}; kind=${kind%"$k"}
              ok=1 j=0
              IFS=/
              for ec in $ep; do
                [ "$j" -lt "$n" ] || break
                pi=$((s + j)); pc=${!pi}; j=$((j + 1))
                case $ec in .*) case $pc in .*) ;; *) [ -n "$dotok" ] || { ok=; break; };; esac;; esac
                case $ec in $pc) ;; *) ok=; break;; esac
              done
              IFS=$gr_ifs
              [ -n "$ok" ] || continue
              if [ "$n" -ge "$k" ]; then
                # A file of ~/.ssh or ~/.gnupg that holds no secret, named as itself (a glob is none of these names, and
                # *.pub only names public keys): a public key, ssh's known hosts and configuration, gpg's public keyring
                # and configuration. authorized_keys is named apart.
                if [ "$n" -eq 2 ]; then
                  last=${!#}
                  case $ep:$last in
                    .ssh:*.pub) continue;;
                    .ssh:known_hosts|.ssh:known_hosts.old|.ssh:config) continue;;
                    .gnupg:pubring.kbx|.gnupg:pubring.gpg|.gnupg:gpg.conf|.gnupg:gpg-agent.conf|.gnupg:dirmngr.conf|.gnupg:trustdb.gpg) continue;;
                    .ssh:authorized_keys|.ssh:authorized_keys2) gr_ak=1;;
                  esac
                fi
                gr_place="~/$ep"; [ "$kind" = f ] || gr_place=$gr_place/
              else
                [ "$b" = 1 ] || continue
                x= j=0
                IFS=/
                for ec in $ep; do [ "$j" -lt "$n" ] || break; x=$x$ec/; j=$((j + 1)); done
                IFS=$gr_ifs
                gr_anc="~/$x"
              fi
              case $ep in
                .ssh) gr_label='SSH keys';; .aws) gr_label='AWS credentials';; .config/gcloud) gr_label='Google Cloud credentials';;
                .config/gh) gr_label="the GitHub CLI's token";; .docker/config.json) gr_label='Docker registry logins';;
                .kube/config) gr_label='Kubernetes credentials';; .npmrc) gr_label='an npm token';; .pypirc) gr_label='a PyPI token';;
                .netrc) gr_label='logins of hosts';; .git-credentials) gr_label="git's stored passwords and tokens";;
                .claude/.credentials.json) gr_label="Claude Code's login";; .cargo/credentials.toml) gr_label='a Cargo token';;
                .azure) gr_label='Azure credentials';; .vault-token) gr_label='a Vault token';;
                .config/op) gr_label="the 1Password CLI's configuration";; .gnupg) gr_label='GnuPG private keys';;
                *) gr_label='a shell history, which holds what was typed, secrets included';;
              esac
              [ -z "$gr_place" ] || break
              gr_lbl=$gr_label; break
            done
          done
          gr_cc="this command names"; [ "$b" != 2 ] || gr_cc="the code this command runs (python, node, perl, ruby, awk, sed, …) names"
          if [ -n "$gr_ak" ]; then
            gr_why="$gr_cc ~/.ssh/authorized_keys in a home folder, or a path that can be it: it holds public keys, but a key written into it can log in to this machine as the human, and the guard reads the command's text, not whether it reads or writes the file, so it keeps it as a credential from every command, as the kit's settings keep ~/.ssh/ from Claude's file tools. Nothing ran. If the task needs it shown or changed, ask the human to run it."
          elif [ -n "$gr_place" ] && [ -n "$gr_sshi" ] && [ "$gr_place" = '~/.ssh/' ]; then
            gr_why="this command gives ssh a key of ~/.ssh/ (SSH keys) in a home folder (ssh -i, scp -i, GIT_SSH_COMMAND, core.sshCommand or rsync -e), so it would log in to another machine as the human, with the human's key: a credential the kit's settings keep from Claude's file tools, and the guard from every command. Nothing ran. If the task needs that login, ask the human to run it, or to load the key into ssh-agent (ssh-add), after which ssh finds it with no path in the command."
          elif [ -n "$gr_place" ]; then
            x=" in a home folder"; [ "$gr_place" != '/proc/*/environ' ] || x=
            gr_why="$gr_cc $gr_place ($gr_label)$x, or a path that can be it: a credential the kit's settings keep from Claude's file tools, and the guard from every command however the path is written (~, \$HOME, the home folder's full path, quotes, a glob, a brace, a variable set in the command, a cd). The guard reads the command's text, not what a program does with the file, so it refuses every command that names the place but those below. Nothing ran. If the task needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example), or ask the human to run the command. These pass: test and [ ]; mkdir, chmod and touch; ssh-keygen making a new key; a public key (*.pub), ~/.ssh/known_hosts(.old) and ~/.ssh/config, gpg's public keyring, trust database and configuration; and ls passes when nothing in the command takes its output (no pipe, \$( ), backticks, <( ), >( ), xargs, read or mapfile), as does a path in a quoted commit message, pull request title or body, or uak msg."   # kit-lint: ok (words of the sentence, not run)
          elif [ -n "$gr_anc" ] && [ "$b" = 1 ] && [ "$gr_stage" = 1 ]; then
            case $gr_anc in home|proc) [ -z "$gr_s1$gr_s1c" ] || gr_why=1;; *) gr_why=1;; esac
          elif [ -n "$gr_anc" ] && [ "$b" = 1 ]; then
            case $gr_anc in
              home) gr_place='the home folder' gr_lbl="every credential place of the list (~/.ssh/, ~/.aws/, ~/.netrc, …)";;
              proc) gr_place='/proc' gr_lbl='the environment of every process (/proc/*/environ)';;
              *) gr_place=$gr_anc;;
            esac
            gr_why="this command gives $gr_place, a folder that holds $gr_lbl, to a program that can read every file under a folder it is given (tar, zip, 7z, rsync, scp, cp, grep, rg, ag, ack, find -exec), and that is a credential the kit's settings keep from Claude's file tools and the guard keeps from every command. Nothing ran. Name the files or folders the task needs instead; if it needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example)."
          fi
        done
      done
    done
    [ -n "$gr_nc" ] || shopt -u nocasematch
    [ "$gr_stage" = 2 ] || [ -n "$gr_why" ] || break
  done
  case $gr_f in *f*) ;; *) set +f;; esac
  [ -z "$gr_why" ] || block "$gr_why"
  return 0
}
