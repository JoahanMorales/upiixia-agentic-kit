# shellcheck shell=bash
# A commit for the branch claims-box made without a checkout (bb and tokens --publish). Bash 3.2+, git and builtins.
# Why (review of UAK-443, 2026-12-24): both programs checked the branch out into a temporary folder and wrote their file
# there. Whoever can push to the branch can put a link in the place of `blackbox`, `metrics`, `tokens` or of one file, and
# the kit then wrote over a person's own file, wherever the link pointed. Here nothing of the branch reaches the disk but
# the bytes of one blob, in a file the caller names: the tree is made in git's index and the rest of it is not touched.
#   box_start REPO [COMMIT]     the index of REPO is the tree of COMMIT; without one it is empty (a new branch)
#   box_old REPO PATH FILE      FOLDER/NAME of the commit into FILE, empty when it has none (BOX_OID empty). 1, with one
#                               line in BOX_WHY, when FOLDER is not a plain folder or NAME not a plain file
#   box_put REPO PATH FILE      FILE is PATH in the index (after box_old of that PATH: it keeps its mode)
#   box_commit REPO MESSAGE     the commit into BOX_COMMIT, by the user.name and user.email of REPO, never signed; 2 when
#                               it would change nothing
BOX_WHY= BOX_OID= BOX_MODE=100644 BOX_COMMIT= BOX_PARENT=
box_start() {
  BOX_WHY= BOX_COMMIT= BOX_PARENT=${2:-}
  if [ -z "$BOX_PARENT" ]; then git -C "$1" read-tree --empty; return; fi
  git -C "$1" read-tree "$BOX_PARENT" 2>/dev/null || { BOX_WHY="git cannot read the files of the branch claims-box"; return 1; }
}
box_old() {
  local at= want=040000 word=folder row= mode= kind= oid= name=
  BOX_OID= BOX_MODE=100644
  : > "$3" || return 1
  [ -n "$BOX_PARENT" ] || return 0
  for at in "${2%%/*}" "$2"; do
    row=$(git -C "$1" ls-tree "$BOX_PARENT" -- "$at") || { BOX_WHY="$at on the branch claims-box could not be read"; return 1; }
    [ -n "$row" ] || return 0
    read -r mode kind oid name <<< "$row"
    case "$want:$mode" in
      040000:040000) want=100 word=file; continue;;
      100:100644|100:100755) BOX_OID=$oid BOX_MODE=$mode; git -C "$1" cat-file blob "$oid" > "$3"; return;;
    esac
    case "$mode" in 120000) kind=link;; 160000) kind=submodule;; 040000) kind=folder;; *) kind=file;; esac
    BOX_WHY="$at on the branch claims-box is a $kind, not a plain $word: nothing was published; remove it from that branch"
    return 1
  done
}
box_put() {
  local oid=
  oid=$(git -C "$1" hash-object -w --stdin < "$3") &&
    printf '%s %s\t%s\n' "$BOX_MODE" "$oid" "$2" | git -C "$1" update-index --index-info
}
box_commit() {
  local tree= old=
  tree=$(git -C "$1" write-tree) || return 1
  if [ -n "$BOX_PARENT" ]; then
    old=$(git -C "$1" rev-parse "$BOX_PARENT^{tree}") || return 1
    [ "$tree" != "$old" ] || return 2
  fi
  BOX_COMMIT=$(git -C "$1" commit-tree "$tree" ${BOX_PARENT:+-p "$BOX_PARENT"} -m "$2")
}
