# Network helpers shared by uak and the hooks; Bash 3.2+.
# One SSH connection for all the git round trips of a uak call and the next 3 min (OpenSSH ControlMaster).
# Measured on GitHub: 1.2 s per round trip cold, 0.4 s reused; a `uak next` makes 3-5 of them.
# Skipped on Windows (no Unix sockets in Git Bash's ssh), for https remotes, and when the user set their own ssh
# command. UAK_SSH_MUX=off disables it.
# No call may wait forever: without a terminal, git and ssh never prompt (passphrase, host key, https login) and
# a dead connection drops after ~30 s. Why (MLB hackathon): uak hung on one teammate's machine until 38
# processes piled up; the agent noted that every call fetched with no timeout.
UAK_SSH_SAFE="-o ConnectTimeout=15 -o ServerAliveInterval=10 -o ServerAliveCountMax=3"
net_guard() {
  [ -t 0 ] && return 0
  GIT_TERMINAL_PROMPT=0; GIT_HTTP_LOW_SPEED_LIMIT=${GIT_HTTP_LOW_SPEED_LIMIT:-1000}; GIT_HTTP_LOW_SPEED_TIME=${GIT_HTTP_LOW_SPEED_TIME:-30}
  export GIT_TERMINAL_PROMPT GIT_HTTP_LOW_SPEED_LIMIT GIT_HTTP_LOW_SPEED_TIME
  UAK_SSH_SAFE="-o BatchMode=yes $UAK_SSH_SAFE"
}
# The caller's GIT_SSH_COMMAND and GIT_SSH, kept before uak sets its own: what uak runs for the project (the merge
# gate's smoke and Verify) gets them back with uak_caller_ssh. Saved once: a uak started by a uak keeps the first
# caller's. Why (dogfooding, UAK-010): the gate's smoke inherited uak's SSH command, and a test of the project that
# checks it failed only inside the gate.
uak_save_caller_ssh() {
  [ -z "${UAK_CALLER_SSH_SAVED:-}" ] || return 0
  UAK_CALLER_SSH_SAVED=1 UAK_CALLER_SSH_HAD=${GIT_SSH_COMMAND+c}${GIT_SSH+s}
  UAK_CALLER_GIT_SSH_COMMAND=${GIT_SSH_COMMAND-} UAK_CALLER_GIT_SSH=${GIT_SSH-}
  export UAK_CALLER_SSH_SAVED UAK_CALLER_SSH_HAD UAK_CALLER_GIT_SSH_COMMAND UAK_CALLER_GIT_SSH
}
uak_caller_ssh() {
  [ -n "${UAK_CALLER_SSH_SAVED:-}" ] || return 0
  case "$UAK_CALLER_SSH_HAD" in *c*) GIT_SSH_COMMAND=$UAK_CALLER_GIT_SSH_COMMAND; export GIT_SSH_COMMAND;; *) unset GIT_SSH_COMMAND;; esac
  case "$UAK_CALLER_SSH_HAD" in *s*) GIT_SSH=$UAK_CALLER_GIT_SSH; export GIT_SSH;; *) unset GIT_SSH;; esac
  # The project's commands start clean: a uak they run saves its own caller's settings, not ours (kit-r1, UAK-010).
  unset UAK_CALLER_SSH_SAVED UAK_CALLER_SSH_HAD UAK_CALLER_GIT_SSH_COMMAND UAK_CALLER_GIT_SSH
}
ssh_mux() {
  uak_save_caller_ssh
  net_guard
  [ -z "${GIT_SSH_COMMAND:-}" ] && [ -z "${GIT_SSH:-}" ] || return 0
  git config --get core.sshCommand >/dev/null 2>&1 && return 0
  local url= d=
  url=$(git config --get "remote.${UAK_REMOTE:-origin}.url" 2>/dev/null) || return 0
  case "$url" in ssh://*) ;; *://*) return 0;; *@*:*) ;; *) return 0;; esac
  GIT_SSH_COMMAND="ssh $UAK_SSH_SAFE"; export GIT_SSH_COMMAND
  [ "${UAK_SSH_MUX:-on}" != off ] || return 0
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) return 0;; esac
  d="${HOME:-}/.ssh"
  case "$d" in /*) ;; *) return 0;; esac
  case "$d" in *[!A-Za-z0-9/._-]*) return 0;; esac
  { [ -d "$d" ] || mkdir -m 700 "$d"; } 2>/dev/null && [ -w "$d" ] || return 0
  GIT_SSH_COMMAND="ssh $UAK_SSH_SAFE -o ControlMaster=auto -o ControlPath=$d/uak-%C -o ControlPersist=180"
  export GIT_SSH_COMMAND
}
# What to add to "Remote unreachable (3 tries). <git's first line>" (UAK-271): ERRFILE is what git said, URL the remote's
# address. Prints nothing when git's words are not recognised (the message stays as it was). The caller runs git with
# LC_ALL=C, so the words are English whatever the person's language; under a custom GIT_SSH_COMMAND that prints other
# words nothing is added. Only prints: it never changes anyone's git or ssh config. Why (4 harvested projects, 13 lines): a
# university network closed port 22 and the error never said it was the network, nor how to get around it.
# Nothing of the URL is echoed except what the parsing below positively validated (host, owner, repo): never a remainder of
# the raw string (it may hold a token, a newline or an escape sequence), and a printed command is one line of allow-listed
# characters.
net_unreachable_hint() {
  local err=$1 url=${2:-} shown= class= p22= NET_HOST= NET_OWNER= NET_REPO= rest= auth= path= hostpart= owner= repo=
  local full= dir= main= where=
  local az=abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789
  [ -r "$err" ] || return 0
  # A full disk (UAK-466), before the network: it cuts the connection too. Lines the server wrote are about its own disk.
  # An empty file is what a disk with no byte free leaves of git's words: one byte written next to it tells.
  if [ -s "$err" ]; then full=$(LC_ALL=C grep -Eiv '^(remote:|fatal: remote error:)' "$err" | LC_ALL=C grep -i 'no space left on device') || full=
  else
    full=$({ LC_ALL=C; printf x > "$err.probe"; } 2>&1) || :
    rm -f "$err.probe" 2>/dev/null || :
    case "$full" in *'No space left on device'*) ;; *) full=;; esac
  fi
  if [ -n "$full" ]; then
    # The transaction's folder (hack.XXXXXX) is removed when uak ends: name the one it was made in. A folder whose name has
    # a control character is not printed.
    dir=$(CDPATH= cd -- "$(dirname -- "$err")" 2>/dev/null && pwd -P) || dir=
    case "$dir" in */hack.??????) dir=${dir%/*}; dir=${dir:-/};; esac
    main=$(CDPATH= cd -- "${ROOT:-.}" 2>/dev/null && main=$(git rev-parse --git-common-dir 2>/dev/null) && CDPATH= cd -- "$main" 2>/dev/null && pwd -P) || main=
    case "$main" in */.git) main=${main%/.git}; main=${main:-/};; *) main=${ROOT:-};; esac
    case "$dir" in *[[:cntrl:]]*) ;; *) where=$dir;; esac
    case "$main" in ""|"$where"|*[[:cntrl:]]*) ;; *) where="${where:+$where and }$main";; esac
    printf '%s\n' "the disk is full, not the network: free space${where:+ in $where} (worktrees of integrated tasks: the read digest lists them)"
    return 0
  fi
  if grep -Eqi 'connection refused|timed out|could not resolve host|network is unreachable|no route to host|name or service not known|temporary failure in name resolution|unable to access .*(failed to connect|could(n.t| not) connect|could(n.t| not) resolve|timeout|connection reset|network is unreachable)' "$err"; then class=net
  elif grep -Eqi 'SSL certificate problem|server certificate verification failed|kex_exchange_identification|connection closed by .+ port 22([[:space:]]|$)' "$err"; then class=intercept
  elif grep -Eqi 'permission denied \((publickey|password|keyboard|gssapi)|repository not found|does not appear to be a git repository|authentication failed|could not read username|invalid username or password' "$err"; then class=addr
  else return 0; fi
  # One pass; "break" means: not certain, print no address. A control character (a newline too) or a space: nothing parsed.
  while :; do
    case "$url" in *[[:cntrl:]]*|*" "*|"") break;; esac
    [ "${#url}" -le 400 ] || break
    case "$url" in
      *://*) rest=${url#*://}; auth=${rest%%/*}; path=; [ "$rest" = "$auth" ] || path=${rest#*/}
             case "$auth" in *[?#]*) break;; esac
             hostpart=${auth##*@}; hostpart=${hostpart%%:*};;
      /*|[A-Za-z]:*|.*) break;;
      *:*) hostpart=${url%%:*}; case "$hostpart" in */*) break;; esac; path=${url#*:}; hostpart=${hostpart##*@};;
      *) break;;
    esac
    case "$hostpart" in ""|*[!${az}.-]*|-*) ;; *) [ "${#hostpart}" -gt 253 ] || NET_HOST=$(printf '%s' "$hostpart" | tr '[:upper:]' '[:lower:]');; esac
    path=${path%/}; path=${path%.git}
    case "$path" in */*) ;; *) break;; esac
    owner=${path%%/*}; repo=${path#*/}
    case "$owner" in ""|-*|*[!${az}-]*) break;; esac
    case "$repo" in ""|-*|.|..|*[!${az}._-]*) break;; esac
    [ "${#owner}" -le 39 ] && [ "${#repo}" -le 100 ] && { NET_OWNER=$owner; NET_REPO=$repo; }
    break
  done
  [ -z "$NET_HOST" ] || shown=" ($NET_HOST${NET_OWNER:+, $NET_OWNER/$NET_REPO})"
  if [ "$class" = addr ]; then
    printf '%s\n' "The problem is your credentials or the address of the remote$shown, not the network and not the kit: the remote was reached or its address is wrong, and this command changed nothing." \
      "Next step: check the address with  git remote -v  and your access to it; to correct the address:  git remote set-url origin ADDRESS"
    return 0
  fi
  printf '%s\n' "This is the network, not the kit: this machine cannot reach the remote$shown, and this command changed nothing. Editing, committing and testing in your worktree still work; commands that read or write the team's claims (claim, tick, inbox, checkpoint, done, ...) need the network: run them again when it is back."
  if [ "$class" = intercept ]; then
    printf '%s\n' "A captive portal or proxy may intercept connections on this network. Open a web page to sign in to the portal, or try another network."
  fi
  grep -Eqi 'port 22: (connection refused|connection timed out|operation timed out)' "$err" && p22=yes
  [ -n "$p22" ] || return 0
  if [ "$NET_HOST" != github.com ]; then
    printf '%s\n' "Port 22 (ssh) is closed or silent on this network, common at universities and events. Whoever runs the remote may offer ssh on another port or an https address."
    return 0
  fi
  printf '%s\n' "Port 22 (ssh) is closed or silent on this network, common at universities and events. GitHub also answers ssh on port 443 (GitHub Docs: https://docs.github.com/en/authentication/troubleshooting-ssh/using-ssh-over-the-https-port). The kit changes none of your settings; you paste:" \
    "  1. ssh over port 443 (uses the ssh key you already set up for GitHub): add this to ~/.ssh/config, then test with  ssh -T -p 443 git@ssh.github.com" \
    "       Host github.com" "           Hostname ssh.github.com" "           Port 443" "           User git"
  [ -n "$NET_REPO" ] || return 0
  printf '%s\n' "  2. https, only if you have a credential set up first (GitHub takes no password: a personal access token through a credential helper, or  gh auth login ). Without one, the kit's commands fail asking for a username, because the kit never prompts without a terminal:" \
    "       git remote set-url origin https://github.com/$NET_OWNER/$NET_REPO.git"
}
