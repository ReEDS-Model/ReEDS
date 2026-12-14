#!/bin/bash
set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "usage: bash submit_cases.sh <ReEDS clone> <batch name>" >&2
    exit 1
fi

PACKAGE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REEDS_REPO="$(cd "$1" && pwd)"
BATCH="$2"
CASES_FILE="$(cat "$PACKAGE/cases_file_name.txt")"
SUFFIX="${CASES_FILE#cases_}"
SUFFIX="${SUFFIX%.csv}"

if [ -z "${CONDA_EXE:-}" ]; then
    echo "CONDA_EXE is not set; activate the reeds conda environment first" >&2
    exit 1
fi
"$CONDA_EXE" run -n dim python -c "import xpress" 

cd "$REEDS_REPO"
while read -r CASE; do
    python runreeds.py -b "$BATCH" -c "$SUFFIX" -s "$CASE" -r 1
done < "$PACKAGE/cases.txt"
