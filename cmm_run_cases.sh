#!/bin/bash
# Runs cmm_custom_report.gms for every run folder listed in
# postprocessing/bokehpivot/reeds_scenarios.csv,
# then merges GDX outputs and dumps two parameters to CSV.
#
# Parallelism: set NJOBS to the number of concurrent GAMS processes allowed
# by your license (default 4).

set -euo pipefail

REEDS=${REEDS:-/projects/finitoreeds/kpitman/ReEDS}
RUNS=${RUNS:-${REEDS}/runs}
CSV=${CSV:-${REEDS}/postprocessing/bokehpivot/reeds_scenarios.csv}
OUTPUT=${OUTPUT:-${RUNS}/cmm_custom_2026_final_runs_10.17.26}
NJOBS=${NJOBS:-4}



# -- merge and dump ------------------------------------------------------
echo "Merging GDX files..."
shopt -s nullglob
GDX_FILES=("${OUTPUT}"/outputs_*.gdx)
if (( ${#GDX_FILES[@]} == 0 )); then
    echo "ERROR: no per-case outputs_*.gdx files found in $OUTPUT" >&2
    exit 1
fi
gdxmerge o="${OUTPUT}/merged_materials.gdx" "${GDX_FILES[@]}"

echo "Dumping material_demand to CSV..."
gdxdump "${OUTPUT}/merged_materials.gdx" \
    output="${OUTPUT}/material_demand.csv" \
    symb=material_demand \
    format=csv \
    header="scen,tcat,material,state,year,value"

echo "Dumping rep_mat to CSV..."
gdxdump "${OUTPUT}/merged_materials.gdx" \
    output="${OUTPUT}/rep_mat.csv" \
    symb=rep_mat \
    format=csv \
    header="scen,material,year,parameter,value"

echo "All done."

if (( worker_status != 0 )); then
    exit "$worker_status"
fi
