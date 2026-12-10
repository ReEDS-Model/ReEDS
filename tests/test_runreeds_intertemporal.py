import io
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import runreeds


def _intertemporal_script(startiter=0, maxiter=2, capcredit=0):
    out = io.StringIO()
    caseSwitches = (
        pd.read_csv(Path(__file__).parents[1] / 'cases.csv', index_col=0)['Default Value']
        .astype(str).to_dict()
    )
    caseSwitches.update({
        'GSw_ValStr': '0',
        'GSw_Int_MaxIter': str(maxiter),
        'GSw_PRM_CapCredit': str(capcredit),
        'startyear': '2010',
        'GSw_FINITO_Link': '0',
    })
    runreeds.setup_intertemporal(
        caseSwitches=caseSwitches,
        startiter=startiter,
        ccworkers=1,
        hpc=0,
        solveyears=[2020],
        casedir='case',
        endyear=2020,
        batch_case='batch',
        toLogGamsString=' ',
        modeledyears='',
        OPATH=out,
    )
    return out.getvalue()


def test_resume_uses_previous_iteration_restart():
    script = _intertemporal_script(startiter=2, maxiter=3)
    first_solve = script.split('gams', 1)[1]
    assert 'r=' + os.path.join('g00files', 'batch_1') in first_solve
    assert 'r=' + os.path.join('g00files', 'batch_2') + ' ' not in first_solve.split('\n', 1)[0]


def test_solve_count_and_path():
    script = _intertemporal_script(maxiter=2)
    solve_path = os.path.join('reeds', 'core', 'solve', '3_solve_allyears.gms')
    # initial solve plus GSw_Int_MaxIter iterations
    assert script.count(f'gams {solve_path}') == 3


def test_ccdata_merge_only_with_capacity_credit():
    assert 'gdxmerge' not in _intertemporal_script(capcredit=0)
    assert _intertemporal_script(maxiter=2, capcredit=1).count('gdxmerge') == 2
