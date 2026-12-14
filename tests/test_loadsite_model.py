"""Small GAMS solves using the production load-site equations and cost terms."""

import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import pandas as pd

import reeds
from reeds.input_processing import h5_to_gdx


ROOT = Path(__file__).resolve().parents[1]


def _match(pattern, text):
    match = re.search(pattern, text, flags=re.MULTILINE | re.DOTALL)
    assert match is not None, pattern
    return match.group(0)


@pytest.fixture
def gams_executable():
    executable = shutil.which('gams')
    if executable is None:
        package = importlib.util.find_spec('gamspy_base')
        assert package is not None, 'These formulation tests require GAMS or gamspy_base.'
        executable = str(Path(package.origin).parent / ('gams.exe' if os.name == 'nt' else 'gams'))
    return executable


@pytest.mark.parametrize(
    'enabled,capacity_factor,grid_cost,mode',
    [(1, 1, 5, 'seq'), (1, 0.5, 5, 'joint'), (1, 1, 100, 'joint'), (0, 1, 5, 'joint')],
)
def test_development_investment_solve(
    tmp_path, gams_executable, enabled, capacity_factor, grid_cost, mode,
):
    model = (ROOT / 'reeds/core/setup/c_model.gms').read_text()
    objective = (ROOT / 'reeds/core/setup/d_objective.gms').read_text()
    inputs = (ROOT / 'reeds/core/setup/b_inputs.gms').read_text()
    reporting = (ROOT / 'reeds/core/terminus/report.gms').read_text()
    data_dump = (ROOT / 'reeds/core/solve/6_data_dump.gms').read_text()
    fixing = (ROOT / 'reeds/core/solve/5_varfix.gms').read_text()
    constraints = model[
        model.index('\neq_loadsite_inv('):model.index('*The following 3 equations')
    ]
    setup = inputs[
        inputs.index('\nset val_loadsite_dev('):inputs.index('\ntable can_growth_rate(')
    ]
    declarations = re.findall(r'^[ \t]+eq_loadsite_[^\n]+', model, flags=re.MULTILINE)
    assert declarations, 'Could not extract production equation declarations.'
    investment = _match(r'\+ sum\{\(r,licbin\)\$lic_bin_feas.*?\}', objective)
    development = _match(r'\+ sum\{\(r,ldbin\)\$\[Sw_LoadSiteDev.*?\}', objective)
    reports = '\n'.join([
        _match(r'^systemcost_ba\("inv_loadsite_development".*?^;', reporting),
        _match(r'^systemcost_ba\("inv_loadsite_interconnection".*?^;', reporting),
        _match(r'^loadsite_dev_inv\(.*?;', reporting),
        _match(r'^loadsite_dev_cap\(.*?^;', reporting),
    ])
    capacity_reports = '\n'.join([
        _match(r'^loadsite_cap\(r,t\).*?;', reporting),
        _match(r'^loadsite_op\(r,h,t\)\$\[\(Sw_LoadSiteCF=1\).*?;', reporting),
        _match(r'^ra_cap_loadsite\(r,t\)\$.*?;', data_dump),
    ])
    fixed_load = _match(
        r'\+ sum\{licbin\$\[\(not Sw_LoadSiteDev\).*?\}\$\[\(Sw_LoadSiteCF=1\)\$val_loadsite\(r\)\]',
        model,
    ).replace('CAP_LOADSITE(', 'CAP_LOADSITE.l(')
    fixed = '\n'.join(re.findall(
        r'^(?:CAP_LOADSITE|INV_LOADSITE|INV_LOADSITE_DEV|OP_LOADSITE)\.fx[^\n]+',
        fixing, flags=re.MULTILINE,
    ))
    preamble = """
sets r /a,b/, licbin /grid,ghost/, ldbin /bin1,bin2/,
     t /2026,2027/, tmodel(t), tmodel_new(t), tfix(t),
     allh /h1/, h(allh) /h1/, loadsitereg /USA/,
     val_loadsite(r) /a,b/, lic_bin_feas(r,licbin),
     r_loadsitereg(r,loadsitereg);
alias(t,tt,solveyear);
scalars Sw_LoadSiteCF /@CF@/, Sw_LoadSiteDev /@DEV@/, Sw_PCM /0/,
        total_objective /0/, expected_development, expected_interconnection;
parameters yeart(t), hours(allh), loadsite_annual(loadsitereg,t),
           cap_lic_bin(r,licbin), cost_lic_bin(r,licbin),
           cap_loadsite_dev(r,ldbin), cost_loadsite_dev(r,ldbin),
           trans_cost_cap_fin_mult(t), pvf_capital(t);
yeart(t) = t.val;
hours(h) = 8760;
loadsite_annual("USA","2026") = 5;
loadsite_annual("USA","2027") = 8;
r_loadsitereg(r,"USA") = yes;
lic_bin_feas(r,"grid") = yes;
cap_lic_bin(r,"grid") = 20;
cost_lic_bin("a","grid") = @GRID@;
cost_lic_bin("b","grid") = 2;
cap_loadsite_dev("a","bin1") = 4;
cap_loadsite_dev("a","bin2") = 10;
cap_loadsite_dev("b","bin1") = 20;
cost_loadsite_dev("a","bin1") = 10;
cost_loadsite_dev("a","bin2") = 100;
cost_loadsite_dev("b","bin1") = 30;
trans_cost_cap_fin_mult(t) = 2;
pvf_capital(t) = 1;
tmodel(t) = no;
tmodel_new(t) = no;
tfix(t) = no;
positive variables CAP_LOADSITE(r,licbin,t), INV_LOADSITE(r,licbin,t),
                   INV_LOADSITE_DEV(r,ldbin,t), OP_LOADSITE(r,allh,t);
variable Z;
equation eq_objective;
"""
    preamble = (
        preamble.replace('@CF@', str(capacity_factor))
        .replace('@DEV@', str(enabled)).replace('@GRID@', str(grid_cost))
    )
    objective_equation = (
        '\neq_objective.. Z =e= sum{t$tmodel(t), pvf_capital(t) * ('
        + investment + development + ')};\nmodel testmodel /all/;\n'
    )
    solve = """
solve testmodel using LP minimizing Z;
abort$[(testmodel.modelstat <> 1) or (testmodel.solvestat <> 1)] "LP solve failed";
"""
    if mode == 'seq':
        execution = (
            'loop(solveyear,\ntmodel(t) = sameas(t,solveyear);\n'
            + solve
            + 'total_objective = total_objective + Z.l;\n'
            + 'tfix(t)$tmodel(t) = yes;\n' + fixed + '\n);\n'
        )
    else:
        execution = 'tmodel(t) = yes;\npvf_capital("2027") = 0.5;\n' + solve
        execution += 'total_objective = Z.l;\n'
    checks = """
tmodel(t) = yes;
tmodel_new(t) = yes;
tfix(t) = no;
sets sys_costs /inv_loadsite_development, inv_loadsite_interconnection/;
parameters systemcost_ba(sys_costs,r,t),
           loadsite_dev_inv(r,ldbin,t), loadsite_dev_cap(r,ldbin,t);
"""
    assertions = """
if(Sw_LoadSiteDev,
    abort$(abs(sum{(r,ldbin), loadsite_dev_inv(r,ldbin,"2026")} - 5) > 1e-6)
        "First year must build five MW";
    abort$(abs(sum{(r,ldbin), loadsite_dev_inv(r,ldbin,"2027")} - 3) > 1e-6)
        "Second year must build only three additional MW";
    abort$(abs(sum{(r,ldbin), loadsite_dev_cap(r,ldbin,"2027")} - 8) > 1e-6)
        "Cumulative development must be eight MW";
    abort$(sum{(r,ldbin,t)$(not val_loadsite_dev(r,ldbin)), INV_LOADSITE_DEV.l(r,ldbin,t)} > 1e-6)
        "Invalid development bins must not be used";
    abort$(abs(sum{r, CAP_LOADSITE.l(r,"grid","2026")} - 5) > 1e-6)
        "Invalid interconnection bins must not satisfy the siting requirement";
    expected_development = 160;
    expected_interconnection = 56;
    if(cost_lic_bin("a","grid") = 100,
        expected_development = 240;
        expected_interconnection = 32;
    );
    abort$(abs(sum{(r,t), systemcost_ba("inv_loadsite_development",r,t)}
        - expected_development) > 1e-6) "Development cost or bin exhaustion incorrect";
    abort$(abs(sum{(r,t), systemcost_ba("inv_loadsite_interconnection",r,t)}
        - expected_interconnection) > 1e-6) "Interconnection cost missing";
else
    abort$(sum{(r,ldbin,t), INV_LOADSITE_DEV.l(r,ldbin,t)} > 1e-6)
        "Disabled option must not build development capacity";
);
abort$(abs(total_objective - sum{(sys_costs,r,t),
    pvf_capital(t) * systemcost_ba(sys_costs,r,t)}) > 1e-6)
    "Reported costs must reconcile with the discounted objective";
"""
    filter_checks = """
parameters loadsite_cap(r,t), loadsite_op(r,allh,t), ra_cap_loadsite(r,t);
scalar expected_capacity;
CAP_LOADSITE.l("a","ghost","2026") = 100;
expected_capacity = CAP_LOADSITE.l("a","grid","2026") + 100 * (1 - Sw_LoadSiteDev);
"""
    filter_assertions = """
abort$(abs(loadsite_cap("a","2026") - expected_capacity) > 1e-6)
    "Capacity report included or excluded the wrong interconnection bin";
abort$(abs(ra_cap_loadsite("a","2026") - expected_capacity) > 1e-6)
    "Resource adequacy included or excluded the wrong interconnection bin";
if(Sw_LoadSiteCF = 1,
    abort$(abs(loadsite_op("a","h1","2026") - expected_capacity) > 1e-6)
        "Load report included or excluded the wrong interconnection bin";
    abort$(abs(sum{(r,t)$(sameas(r,"a") and sameas(t,"2026")),
        @FIXED_LOAD@} - expected_capacity) > 1e-6)
        "Fixed demand included or excluded the wrong interconnection bin";
);
""".replace('@FIXED_LOAD@', fixed_load)
    harness = tmp_path / 'loadsite.gms'
    harness.write_text(
        preamble + setup + '\nequations\n' + '\n'.join(declarations) + ';\n'
        + constraints + objective_equation
        + 'CAP_LOADSITE.fx("a","ghost",t)$Sw_LoadSiteDev = 100;\n'
        + execution + checks + reports + assertions
        + filter_checks + capacity_reports + filter_assertions,
    )
    result = subprocess.run(
        [gams_executable, str(harness), 'lo=2', 'lp=cplex'], cwd=tmp_path, capture_output=True,
        text=True, timeout=90,
    )
    listing = harness.with_suffix('.lst').read_text()
    assert result.returncode == 0, result.stdout + result.stderr + '\n' + listing


@pytest.mark.parametrize('enabled', [0, 1])
def test_development_native_gams_inputs(tmp_path, gams_executable, enabled):
    case = tmp_path / 'case'
    (case / 'inputs_case').mkdir(parents=True)
    (case / 'autocode').mkdir()
    for name, members in [('r', ['a']), ('v', ['new1']), ('ldbin', ['bin1'] if enabled else [])]:
        reeds.io.write_to_inputs_h5(
            pd.Series(members, dtype=str), name, case, gamstype='set',
        )
    for name, value in [('cap_loadsite_dev', 4.), ('cost_loadsite_dev', 0.)]:
        data = pd.DataFrame(
            [('a', 'bin1', value)] if enabled else [], columns=['r', 'ldbin', name],
        )
        reeds.io.write_to_inputs_h5(data, name, case, gamstype='parameter')
    h5_to_gdx.main(case)
    inputs = (ROOT / 'reeds/core/setup/b_inputs.gms').read_text()
    setup = inputs[
        inputs.index('\nset val_loadsite_dev('):inputs.index('\ntable can_growth_rate(')
    ]
    harness = case / 'load.gms'
    harness.write_text(
        '$gdxin inputs_case/inputs_0.gdx\n'
        '$include autocode/b_declare_load_sets.gms\n'
        '$include autocode/b_declare_load_parameters.gms\n'
        f'scalar Sw_LoadSiteDev /{enabled}/;\n'
        'set val_loadsite(r); val_loadsite(r) = yes;\n'
        + setup
        + '\nabort$(card(ldbin) <> Sw_LoadSiteDev) "Development set was not loaded";\n'
        'abort$(sum{(r,ldbin), cap_loadsite_dev(r,ldbin)} <> 4 * Sw_LoadSiteDev)\n'
        '    "Development capacity was not loaded";\n'
    )
    result = subprocess.run(
        [gams_executable, str(harness), 'lo=2'], cwd=case,
        capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, (
        result.stdout + result.stderr + '\n' + harness.with_suffix('.lst').read_text()
    )
