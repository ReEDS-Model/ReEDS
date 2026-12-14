#!/bin/bash
set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "usage: bash setup_hpc.sh <ReEDS clone> <DIM-v2 clone>" >&2
    exit 1
fi

PACKAGE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REEDS_REPO="$(cd "$1" && pwd)"
DIM_REPO="$(cd "$2" && pwd)"

apply_repo_state () {
    local repo="$1"
    local state="$2"
    local base
    base="$(cat "$state/base_commit.txt")"
    local head
    head="$(git -C "$repo" rev-parse HEAD)"
    if [ "$head" != "$base" ]; then
        echo "$repo is at $head; check out $base (remote $(cat "$state/remote_url.txt"), branches $(tr '\n' ' ' < "$state/remote_branches.txt")) first" >&2
        exit 1
    fi
    if [ -n "$(git -C "$repo" status --porcelain)" ]; then
        echo "$repo has changes or untracked files; setup_hpc.sh needs a clean clone at $base" >&2
        exit 1
    fi
    if [ -s "$state/tracked_changes.patch" ]; then
        git -C "$repo" apply --whitespace=nowarn "$state/tracked_changes.patch"
    fi
    tar -xzf "$state/untracked_files.tar.gz" -C "$repo"
}

apply_repo_state "$REEDS_REPO" "$PACKAGE/repos/ReEDS"
apply_repo_state "$DIM_REPO" "$PACKAGE/repos/DIM-v2"

fill_paths () {
    sed -e "s#@REEDS_REPO@#$REEDS_REPO#g" -e "s#@DIM_REPO@#$DIM_REPO#g" -e "s#@PACKAGE@#$PACKAGE#g" "$1" > "$2"
    if grep -q '@[A-Z_]*@' "$2"; then
        echo "$2 still holds an unfilled path token" >&2
        exit 1
    fi
}

mkdir -p "$REEDS_REPO/reeds/dim/links"
for file in "$PACKAGE"/links/*.yaml; do
    fill_paths "$file" "$REEDS_REPO/reeds/dim/links/$(basename "$file")"
done
CASES_FILE="$(cat "$PACKAGE/cases_file_name.txt")"
fill_paths "$PACKAGE/$CASES_FILE" "$REEDS_REPO/$CASES_FILE"

echo "ReEDS and DIM-v2 are set up; cases file $REEDS_REPO/$CASES_FILE"
echo "still to do by hand: create the conda environments reeds and dim, give the dim environment a full Xpress licence, and fill in reeds/hpc/srun_template.sh"
