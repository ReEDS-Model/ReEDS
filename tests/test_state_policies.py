import ast
import re
import shutil
import warnings
from pathlib import Path

import pandas as pd
import pytest
import yaml

import reeds
from reeds.input_processing import state_policies


@pytest.fixture
def policy_dir(tmp_path):
    defaults = {
        'rps_ces': {
            'GSw_StateRPS': 1,
            'GSw_StateRPS_Carveouts': 0,
            'acp_disallowed': {'default': False, 'NY': {'RPS_All': False, 'CES': True}},
            'acp_prices': {
                'fill_missing_values': 'step_fill', 'default': 200, 'CA': 50,
                'MA': {2010: 53, 2015: 58},
            },
            'rps_fraction': {
                'default_file': 'rps_fraction.csv', 'fill_missing_values': 'linear_interpolation'},
            'ces_fraction': {
                'default_file': 'ces_fraction.csv', 'fill_missing_values': 'linear_interpolation'},
            'recstyle': {'default': 'end_use'},
            'rectable': {'non_us': ['MEX'], 'groups': {}, 'trade': {'CA': {'unbundled': ['CA']}}},
        },
        'tech_bans': {
            'enabled': True,
            'GSw_NukeStateBan': 1,
            'GSw_NukeStateBanCostMult': 1.5,
            'techs_banned': {
                'st': {'OR': {'techs': ['Gas-CC']}, 'CA': {'tech_groups': ['NUCLEAR']}},
                'county': {36059: {'tech_groups': ['NUCLEAR']}},
            },
        },
        'storage_mandates': {'GSw_BatteryMandate': 1},
        'offshore_wind_mandates': {'GSw_OfsWindMandate': 1},
        'forced_retirements': {'enabled': True},
        'nuclear_subsidies': {'enabled': True},
    }
    tmp_path.joinpath('scenarios').mkdir()
    tmp_path.joinpath('defaults.yaml').write_text(yaml.safe_dump(defaults, sort_keys=False))
    for name in ['rps_fraction.csv', 'ces_fraction.csv']:
        shutil.copy(REPO_POLICY_DIR.joinpath(name), tmp_path.joinpath(name))
    return tmp_path


def write_override(policy_dir, name, override):
    policy_dir.joinpath('scenarios', f'{name}.yaml').write_text(yaml.safe_dump(override))


def blank_cells(cells):
    """Return a regex matching check_blank_cells' message for {column: rows}."""
    return re.escape(f'has blank cells (column: rows): {cells}')


def not_numbers(cells):
    """Return a regex matching check_number_cells' message for {column: rows}."""
    return re.escape(f'has cells that are not finite numbers (column: rows): {cells}')


def not_whole(cells):
    """Return a regex matching check_number_cells' message for whole-number columns."""
    return re.escape(f'has cells that are not whole numbers (column: rows): {cells}')


def test_default_has_no_overrides(policy_dir):
    policies = state_policies.get_policies(policy_dir, 'default')
    assert policies == yaml.safe_load(policy_dir.joinpath('defaults.yaml').read_text())


def test_maps_merge_and_values_replace(policy_dir):
    write_override(policy_dir, 'a', {
        'rps_ces': {'acp_prices': {'CA': 60, 'NJ': 30}},
        'tech_bans': {'techs_banned': {'st': {
            'OR': {'tech_groups': ['GAS_CT']}, 'NY': {'techs': ['biopower']}}}},
    })
    policies = state_policies.get_policies(policy_dir, 'a')
    acp_prices = policies['rps_ces']['acp_prices']
    techs_banned = policies['tech_bans']['techs_banned']
    # Other entries are kept, listed ones replaced or added
    assert acp_prices == {
        'fill_missing_values': 'step_fill', 'default': 200, 'CA': 60,
        'MA': {2010: 53, 2015: 58}, 'NJ': 30,
    }
    # OR's techs are kept because only its tech_groups are listed
    assert techs_banned['st']['OR'] == {'techs': ['Gas-CC'], 'tech_groups': ['GAS_CT']}
    assert techs_banned['st']['NY'] == {'techs': ['biopower']}
    assert techs_banned['st']['CA'] == {'tech_groups': ['NUCLEAR']}
    assert techs_banned['county'] == {36059: {'tech_groups': ['NUCLEAR']}}


def test_trajectory_replaced_as_a_whole(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'MA': {2010: 60}}}})
    policies = state_policies.get_policies(policy_dir, 'a')
    assert policies['rps_ces']['acp_prices']['MA'] == {2010: 60}


def test_null_removes_entry(policy_dir):
    write_override(policy_dir, 'a', {'tech_bans': {'techs_banned': {'st': {'CA': None}}}})
    policies = state_policies.get_policies(policy_dir, 'a')
    assert 'CA' not in policies['tech_bans']['techs_banned']['st']
    assert 'OR' in policies['tech_bans']['techs_banned']['st']


def test_later_override_wins(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'CA': 60}}})
    write_override(policy_dir, 'b', {'rps_ces': {'acp_prices': {'CA': 70}}})
    assert state_policies.get_policies(policy_dir, 'a.b')['rps_ces']['acp_prices']['CA'] == 70
    assert state_policies.get_policies(policy_dir, 'b.a')['rps_ces']['acp_prices']['CA'] == 60


@pytest.mark.parametrize('override, error', [
    ({'not_a_policy': {}}, KeyError),
    ({'rps_ces': {'not_a_parameter': {}}}, KeyError),
    ({'rps_ces': {'acp_prices': None}}, ValueError),
    ({'tech_bans': None}, ValueError),
    ({'tech_bans': {'techs_banned': {'not_in_defaults': None}}}, KeyError),
])
def test_invalid_overrides_raise(policy_dir, override, error):
    write_override(policy_dir, 'a', override)
    with pytest.raises(error):
        state_policies.get_policies(policy_dir, 'a')


def test_missing_override_file_raises(policy_dir):
    with pytest.raises(FileNotFoundError):
        state_policies.get_policies(policy_dir, 'does_not_exist')


@pytest.mark.parametrize('statepolicyscen', ['', 'none..x', 'none.', 'sub/x', 'sub\\x', '/tmp/x'])
def test_override_names_must_be_plain(policy_dir, statepolicyscen):
    with pytest.raises(ValueError, match='without folders'):
        state_policies.get_policies(policy_dir, statepolicyscen)


def test_non_ascii_yaml_loads(policy_dir, tmp_path_factory):
    # YAML is UTF-8, whatever the machine's default encoding; cp1252 can't decode \u00c1 (C3 81)
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(
        '# \u00c1 \u2013 2004$/REC\nrps_ces:\n  acp_prices:\n    CA: 60\n', encoding='utf-8')
    assert state_policies.get_policies(policy_dir, 'a')['rps_ces']['acp_prices']['CA'] == 60
    inputs_case = tmp_path_factory.mktemp('inputs_case')
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    assert state_policies.read_run_policies(inputs_case)['rps_ces']['acp_prices']['CA'] == 60


@pytest.mark.parametrize('text, match', [
    ('rps_ces: {GSw_StateRPS: 1}\nrps_ces: {GSw_StateRPS: 0}\n', "duplicate key 'rps_ces'"),
    ('rps_ces:\n  acp_prices:\n    CA: 60\n    CA: 70\n', "duplicate key 'CA'"),
    ('rps_ces:\n  acp_prices:\n    MA: {2010: 50, 2010: 60}\n', 'duplicate key 2010'),
    ('rps_ces:\n  acp_prices:\n    ? [CA, MA]\n    : 60\n', 'unhashable key'),
])
def test_repeated_or_unhashable_yaml_keys_raise(policy_dir, text, match):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(text)
    with pytest.raises(yaml.constructor.ConstructorError, match=match):
        state_policies.get_policies(policy_dir, 'a')
    # The run record is read with the same loader
    policy_dir.joinpath(state_policies.RUN_FILE).write_text(text)
    with pytest.raises(yaml.constructor.ConstructorError, match=match):
        state_policies.read_run_policies(policy_dir)


@pytest.mark.parametrize('text', ['', '# rps_ces:\n#   acp_prices: {CA: 60}\n'])
def test_empty_override_changes_nothing(policy_dir, text):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(text)
    assert state_policies.get_policies(policy_dir, 'a') == state_policies.get_policies(
        policy_dir, 'default')


@pytest.mark.parametrize('text, kind', [
    ('- rps_ces\n', 'list'), ('rps_ces\n', 'str'), ('0\n', 'int'), ('[]\n', 'list')])
def test_override_that_is_not_a_map_raises(policy_dir, text, kind):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(text)
    with pytest.raises(TypeError, match=f'a.yaml must be a map of policies, not {kind}'):
        state_policies.get_policies(policy_dir, 'a')


def test_run_record_round_trips(policy_dir, tmp_path_factory):
    write_override(policy_dir, 'a', {'tech_bans': {'techs_banned': {'st': {'CA': None}}}})
    inputs_case = tmp_path_factory.mktemp('inputs_case')
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    assert (
        state_policies.read_run_policies(inputs_case)
        == state_policies.get_policies(policy_dir, 'a')
    )


@pytest.mark.parametrize('override', [
    {'tech_bans': {'GSw_NukeStateBan': 3}},
    {'tech_bans': {'GSw_NukeStateBan': 'full'}},
    {'tech_bans': {'GSw_NukeStateBanCostMult': 'high'}},
    # bool is a subclass of int, but true/false aren't switch values
    {'rps_ces': {'GSw_StateRPS': True}},
    {'rps_ces': {'GSw_StateRPS': None}},
    {'tech_bans': {'enabled': 1}},
])
def test_invalid_settings_raise(policy_dir, override):
    write_override(policy_dir, 'a', override)
    with pytest.raises(ValueError):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('text, hint', [
    ('rps_ces:\n  GSw_StateRPS: off\n', True),
    ('tech_bans:\n  GSw_NukeStateBan: no\n', True),
    # A cost multiplier takes any number, so no switch-value hint
    ('tech_bans:\n  GSw_NukeStateBanCostMult: off\n', False),
])
def test_yaml_bool_for_switch_hints(policy_dir, text, hint):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(text)
    with pytest.raises(ValueError, match='but must be one of') as error:
        state_policies.get_policies(policy_dir, 'a')
    assert ('YAML reads unquoted off/on/yes/no as false/true' in str(error.value)) == hint


def test_carveouts_without_rps_ces_warn(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'GSw_StateRPS': 0, 'GSw_StateRPS_Carveouts': 1}})
    with pytest.warns(UserWarning, match='rps_ces:GSw_StateRPS_Carveouts'):
        policies = state_policies.get_policies(policy_dir, 'a')
    assert state_policies.derive_switches(policies)['GSw_StateRPS'] == 0


def test_offshore_mandate_without_rps_ces_does_not_warn(policy_dir, recwarn):
    # GAMS applies the offshore mandate whatever GSw_StateRPS is
    write_override(policy_dir, 'a', {'rps_ces': {'GSw_StateRPS': 0}})
    policies = state_policies.get_policies(policy_dir, 'a')
    assert not [w for w in recwarn if 'GSw_OfsWindMandate' in str(w.message)]
    assert state_policies.derive_switches(policies)['GSw_OfsWindMandate'] == 1


def test_nuclear_ban_without_tech_bans_warns(policy_dir):
    write_override(policy_dir, 'a', {'tech_bans': {'enabled': False}})
    with pytest.warns(UserWarning, match='tech_bans:GSw_NukeStateBan'):
        policies = state_policies.get_policies(policy_dir, 'a')
    # The YAML value is still the value the run gets
    assert state_policies.derive_switches(policies)['GSw_NukeStateBan'] == 1


def test_derived_switches(policy_dir):
    derived = state_policies.derive_switches(state_policies.get_policies(policy_dir))
    assert derived == {
        'GSw_StateRPS': 1, 'GSw_StateRPS_Carveouts': 0, 'GSw_BatteryMandate': 1,
        'GSw_NukeStateBan': 1, 'GSw_NukeStateBanCostMult': 1.5, 'GSw_OfsWindMandate': 1,
    }
    write_override(policy_dir, 'a', {'tech_bans': {'GSw_NukeStateBan': 2}})
    write_override(policy_dir, 'b', {'tech_bans': {'enabled': False, 'GSw_NukeStateBan': 0}})
    assert state_policies.derive_switches(
        state_policies.get_policies(policy_dir, 'a'))['GSw_NukeStateBan'] == 2
    assert state_policies.derive_switches(
        state_policies.get_policies(policy_dir, 'a.b'))['GSw_NukeStateBan'] == 0


REPO_POLICY_DIR = Path(reeds.io.reeds_path, 'inputs', 'state_policies')


def test_repo_defaults_and_scenarios_merge():
    scenarios = sorted(p.stem for p in REPO_POLICY_DIR.joinpath('scenarios').glob('*.yaml'))
    for scenario in ['default'] + scenarios:
        state_policies.get_policies(REPO_POLICY_DIR, scenario)


def test_offshore_req_written_without_rps_ces(tmp_path):
    # The offshore wind mandate applies whether or not the state RPS/CES is on
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', tmp_path)
    default = state_policies.get_offshore_req(REPO_POLICY_DIR, tmp_path)
    assert len(default)
    policies = yaml.safe_load(tmp_path.joinpath(state_policies.RUN_FILE).read_text())
    policies['rps_ces']['GSw_StateRPS'] = 0
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    pd.testing.assert_frame_equal(
        state_policies.get_offshore_req(REPO_POLICY_DIR, tmp_path), default)


@pytest.mark.parametrize('switch, policy', [
    ('GSw_Storage', 'storage_mandates'),
    ('GSw_OfsWind', 'offshore_wind_mandates'),
])
@pytest.mark.parametrize('value, warns', [('0', True), ('1', False)])
def test_mandates_without_techs_warn(switch, policy, value, warns, recwarn):
    from reeds import checks
    cases = pd.read_csv(Path(reeds.io.reeds_path, 'cases.csv'), index_col=0)['Default Value']
    sw = cases.copy().rename('test')
    sw[switch] = value
    checks.check_statepolicyscen(sw)
    messages = [str(w.message) for w in recwarn if policy in str(w.message)]
    assert bool(messages) == warns


def test_repo_none_scenario(tmp_path):
    policies = state_policies.get_policies(REPO_POLICY_DIR, 'none')
    assert not any(
        value for policy in policies.values() for setting, value in policy.items()
        if setting == 'enabled' or (
            setting.startswith('GSw_') and setting != 'GSw_NukeStateBanCostMult'))
    assert set(state_policies.derive_switches(policies).values()) <= {0, 1.5}
    default_dir = tmp_path.joinpath('default')
    default_dir.mkdir()
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', default_dir)
    state_policies.write_run_policies(REPO_POLICY_DIR, 'none', tmp_path)
    # Disabled policies keep their columns but have no rows
    acp_prices = state_policies.get_acp_prices(REPO_POLICY_DIR, tmp_path)
    acp_disallowed = state_policies.get_acp_disallowed(REPO_POLICY_DIR, tmp_path)
    assert acp_prices.empty and acp_prices.columns[0] == 'st' and len(acp_prices.columns) > 1
    assert acp_disallowed.empty and list(acp_disallowed.columns) == ['st', 'RPSCat', 'val']
    # The mandate switches are off, so the mandate data has no rows; the defaults have some
    for param in ['offshore_req', 'storage_mandates']:
        build = state_policies.INPUT_BUILDERS[param]
        assert build(REPO_POLICY_DIR, tmp_path).empty, param
        assert len(build(REPO_POLICY_DIR, default_dir)), param
    forced_retirements = state_policies.get_forced_retirements(REPO_POLICY_DIR, tmp_path)
    assert forced_retirements.empty and list(forced_retirements.columns) == ['i', 'st', 't']
    nuclear_subsidies = state_policies.get_nuclear_subsidies(REPO_POLICY_DIR, tmp_path)
    assert nuclear_subsidies.empty and list(nuclear_subsidies.columns) == ['st', 'year']
    for param in [
        'oosfrac', 'recstyle', 'unbundled_limit_ces', 'unbundled_limit_rps', 'hydrofrac_policy',
        'rps_fraction', 'ces_fraction',
    ]:
        df = state_policies.INPUT_BUILDERS[param](REPO_POLICY_DIR, tmp_path)
        assert df.empty and len(df.columns) > 1, param
    for param in ['techs_banned_rps', 'techs_banned_ces', 'techs_banned_imports_rps']:
        assert state_policies.INPUT_BUILDERS[param](REPO_POLICY_DIR, tmp_path).empty, param


# Leading columns of each input built from defaults.yaml (rectable and techs_banned need the
# run's zones and are checked with their own fixtures)
DEFAULT_INPUT_COLUMNS = {
    'acp_disallowed': ['st', 'RPSCat', 'val'],
    'acp_prices': ['st'],
    'ces_fraction': ['*t', 'st'],
    'forced_retirements': ['i', 'st', 't'],
    'hydrofrac_policy': ['st', 'RPS_All', 'CES'],
    'nuclear_subsidies': ['st', 'year'],
    'offshore_req': ['st'],
    'oosfrac': ['*st', 'value'],
    'recstyle': ['*st', 'RPSCat', 'style'],
    'rps_fraction': ['t', 'st'],
    'storage_mandates': ['*st', 't', 'MW'],
    'techs_banned_ces': ['i'],
    'techs_banned_imports_rps': ['i'],
    'techs_banned_rps': ['i'],
    'unbundled_limit_ces': ['st'],
    'unbundled_limit_rps': ['st'],
}


def test_named_files_are_read_only_by_the_checking_readers():
    # A file the policies name must get the readers' layout, blank-cell and number checks
    readers = {'read_policy_file', 'read_wide_override'}
    tree = ast.parse(Path(state_policies.__file__).read_text(encoding='utf-8'))
    other = []
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef) or function.name in readers:
            continue
        for node in ast.walk(function):
            if (
                isinstance(node, ast.Call) and ast.unparse(node.func) == 'pd.read_csv'
                and 'RUN_FILES_DIR' in ast.unparse(node)
            ):
                other.append(function.name)
    assert not other, f'read a named file without read_policy_file or read_wide_override: {other}'


def test_default_input_columns_cover_policy_inputs():
    expected = set(state_policies.POLICY_INPUTS) - {'rectable', 'techs_banned'}
    assert set(DEFAULT_INPUT_COLUMNS) == expected
    builders = set(state_policies.INPUT_BUILDERS)
    assert builders == set(state_policies.POLICY_INPUTS) - {'techs_banned'}


@pytest.mark.parametrize('param, columns', DEFAULT_INPUT_COLUMNS.items())
def test_repo_defaults_write_every_input(tmp_path, param, columns):
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', tmp_path)
    df = state_policies.INPUT_BUILDERS[param](REPO_POLICY_DIR, tmp_path)
    assert len(df) and list(df.columns[:len(columns)]) == columns


@pytest.mark.parametrize('param, value', [
    ('oosfrac', {'CA': 1.5}),
    ('acp_disallowed', {'default': 'yes'}),
    ('acp_disallowed', {'default': None}),
    ('acp_disallowed', {'default': {'not_a_category': True}}),
    ('acp_disallowed', {'XX': {'CES': True}}),
    ('acp_disallowed', {'NY': {'not_a_category': True}}),
    ('acp_disallowed', {'NY': {'RPS_Bundled': True}}),
    ('acp_disallowed', {'default': {'CES_Bundled': True}}),
    ('acp_disallowed', {'NY': {'CES': 'yes'}}),
    ('acp_disallowed', {'NY': ['CES']}),
    ('recstyle', {'RI': {'RPS_All': 'retail'}}),
    ('recstyle', {'RI': 'retail'}),
    ('recstyle', {'RI': {'not_a_category': 'busbar'}}),
    ('recstyle', {'default': 'retail'}),
    ('recstyle', {'default': {'not_a_category': 'busbar'}}),
    ('recstyle', {'default': None}),
    ('recstyle', {'XX': {'RPS_All': 'busbar'}}),
    ('recstyle', {'RI': {'RPS_Wind': 'busbar'}}),
    ('recstyle', {'RI': {'RPS_Bundled': 'busbar'}}),
    ('recstyle', {'default': {'CES_Bundled': 'busbar'}}),
    ('unbundled_limit_rps', {'CA': {2010: -0.1}}),
    ('unbundled_limit_rps', {'CA': {2060: 0.1}}),
    ('unbundled_limit_rps', {'CA': {2010: 0}}),
    ('unbundled_limit_ces', {'MI': {2024: 0, 2036: 0}}),
    ('hydrofrac_policy', {'XX': {'RPS_All': 1, 'CES': 1}}),
    ('hydrofrac_policy', {'CA': {'RPS_All': 0.1}}),
    ('hydrofrac_policy', {'CA': {'RPS_All': 0.1, 'CES': 1.2}}),
    ('hydrofrac_policy', {'CA': {'RPS_All': 0.1, 'CES': 1, 'RPS_Wind': 1}}),
    ('hydrofrac_policy', {'CA': {'RPS_All': 0.5, 'CES': 0.4}}),
])
def test_invalid_rps_ces_inputs_raise(tmp_path, param, value):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces'][param].update(value)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    # Copy named files as write_run_policies does
    for name in state_policies.get_policy_files(policies):
        tmp_path.joinpath(state_policies.RUN_FILES_DIR).mkdir(exist_ok=True)
        shutil.copy(
            REPO_POLICY_DIR.joinpath(name), tmp_path.joinpath(state_policies.RUN_FILES_DIR, name))
    with pytest.raises(ValueError):
        state_policies.INPUT_BUILDERS[param](REPO_POLICY_DIR, tmp_path)


@pytest.mark.parametrize('change, match', [
    ({'CA': {'RPS_All': 0.1}, 'WA': {'RPS_All': 0.1, 'CES': 1, 'RPS_Wind': 1}},
     r"entries must list exactly \['RPS_All', 'CES'\]; got "
     r"\{'CA': \['RPS_All'\], 'WA': \['CES', 'RPS_All', 'RPS_Wind'\]\}"),
    # A key YAML reads as a bool (e.g., unquoted yes) can't be sorted with the others
    ({'CA': {True: 0.1, 'CES': 1}}, r"entries must list exactly .*; got \{'CA': \['CES', True\]\}"),
    ({'CA': {'RPS_All': 0.1, 'CES': 1.2}, 'WA': {'RPS_All': -1, 'CES': 1}},
     r"must be between 0 and 1: \{'CA CES': 1.2, 'WA RPS_All': -1\}"),
    ({'CA': {'RPS_All': 0.5, 'CES': 0.4}, 'WA': {'RPS_All': 1, 'CES': 0.2}},
     r"CES must be at least RPS_All for \{'CA': .*, 'WA': .*\}"),
    ({'CA': 'high', 'WA': True, 'OR': [0.5]},
     r"entries must be a fraction or a \{RPS_All, CES\} map; got \{.*\}"),
    ({'CA': {'RPS_All': 0.1, 'CES': 'high'}, 'WA': {'RPS_All': True, 'CES': 1}},
     r"fractions must be numbers; got \{'CA CES': 'high', 'WA RPS_All': True\}"),
])
def test_hydrofrac_policy_errors_list_every_state(tmp_path, change, match):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces']['hydrofrac_policy'].update(change)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    with pytest.raises(ValueError, match=f'^hydrofrac_policy:? {match}'):
        state_policies.INPUT_BUILDERS['hydrofrac_policy'](REPO_POLICY_DIR, tmp_path)


def test_hydrofrac_policy_one_fraction_for_both(tmp_path):
    outputs = []
    for entry in [0.5, {'RPS_All': 0.5, 'CES': 0.5}]:
        policies = state_policies.get_policies(REPO_POLICY_DIR)
        policies['rps_ces']['hydrofrac_policy']['CA'] = entry
        with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
            yaml.safe_dump(policies, f)
        outputs.append(state_policies.INPUT_BUILDERS['hydrofrac_policy'](REPO_POLICY_DIR, tmp_path))
    pd.testing.assert_frame_equal(*outputs)
    assert outputs[0].set_index('st').loc['CA'].tolist() == [0.5, 0.5]


def check_oosfrac_raises(tmp_path, change, match):
    """Build oosfrac from the repo defaults updated with change, expecting an error"""
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces']['oosfrac'].update(change)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    with pytest.raises(ValueError, match=match):
        state_policies.INPUT_BUILDERS['oosfrac'](REPO_POLICY_DIR, tmp_path)


@pytest.mark.parametrize('change, match', [
    ({'XX': 0.5, 'YY': 0.5}, r"^oosfrac has unknown states: \['XX', 'YY'\]$"),
    # Unquoted ON is read as true
    ({True: 0.5}, r"^oosfrac has unknown states: \[True\] \(quote 'ON'"),
])
def test_oosfrac_unknown_states_raise(tmp_path, change, match):
    check_oosfrac_raises(tmp_path, change, match)


@pytest.mark.parametrize('change, match', [
    ({'CA': 'high', 'MA': True, 'NJ': None, 'NY': [0.5]},
     r"^oosfrac fractions must be numbers; got "
     r"\{'CA': 'high', 'MA': True, 'NJ': None, 'NY': \[0.5\]\}$"),
    # Text that looks like a number is still not a number
    ({'CA': '0.5'}, r"^oosfrac fractions must be numbers; got \{'CA': '0.5'\}$"),
])
def test_oosfrac_values_must_be_numbers(tmp_path, change, match):
    check_oosfrac_raises(tmp_path, change, match)


@pytest.mark.parametrize('param', ['unbundled_limit_rps', 'unbundled_limit_ces'])
@pytest.mark.parametrize('change, match', [
    ({'MX': {2030: 0.2}, 'XX': {2030: 0.2}}, r" has unknown states: \['MX', 'XX'\]$"),
    # Unquoted ON is read as true
    ({True: {2030: 0.2}}, r" has unknown states: \[True\] \(quote 'ON'"),
])
def test_unbundled_limit_unknown_states_raise(tmp_path, param, change, match):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces'][param].update(change)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    # Copy named files as write_run_policies does
    for name in state_policies.get_policy_files(policies):
        tmp_path.joinpath(state_policies.RUN_FILES_DIR).mkdir(exist_ok=True)
        shutil.copy(
            REPO_POLICY_DIR.joinpath(name), tmp_path.joinpath(state_policies.RUN_FILES_DIR, name))
    with pytest.raises(ValueError, match=f'^{param}{match}'):
        state_policies.INPUT_BUILDERS[param](REPO_POLICY_DIR, tmp_path)


def test_oosfrac_zero_warns(tmp_path):
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', tmp_path)
    with pytest.warns(UserWarning, match=r"^oosfrac is 0 for \['NV', 'NY'\], which sets no "):
        state_policies.INPUT_BUILDERS['oosfrac'](REPO_POLICY_DIR, tmp_path)


def get_rectable(inputs_case, GSw_ZoneSet='z90', scenario='default', policies=None):
    reeds.io.assemble_hierarchy(extra=False, GSw_ZoneSet=GSw_ZoneSet).to_csv(
        inputs_case.joinpath('hierarchy_original.csv'), index=False)
    if policies is None:
        state_policies.write_run_policies(REPO_POLICY_DIR, scenario, inputs_case)
    else:
        with open(inputs_case.joinpath(state_policies.RUN_FILE), 'w') as f:
            yaml.safe_dump(policies, f)
    return state_policies.get_rectable(REPO_POLICY_DIR, inputs_case).set_index('st')



@pytest.mark.parametrize('GSw_ZoneSet', ['z48', 'z54', 'z70', 'z132', 'z134'])
def test_rectable_same_for_zone_sets(tmp_path, GSw_ZoneSet):
    # PJM has fewer states in these zone sets, but the explicitly listed states fill the gap
    tmp_path.joinpath('z90').mkdir()
    pd.testing.assert_frame_equal(
        get_rectable(tmp_path, GSw_ZoneSet), get_rectable(tmp_path.joinpath('z90')))


def test_rectable_disabled(tmp_path):
    assert get_rectable(tmp_path, scenario='none').empty


def test_no_interstate_rec_trade(tmp_path):
    tmp_path.joinpath('default').mkdir()
    default = get_rectable(tmp_path.joinpath('default'))
    df = get_rectable(tmp_path, scenario='no_interstate_rec_trade')
    non_us = state_policies.get_policies(REPO_POLICY_DIR)['rps_ces']['rectable']['non_us']
    states = [st for st in default.index if st not in non_us + ['voluntary']]
    # Each state buyer trades only with itself, as unbundled credits
    for st in states:
        assert df.loc[st].to_dict() == {col: int(col == st) for col in df.columns}
    # Non-US and voluntary buyers keep their default trade
    others = [st for st in default.index if st not in states]
    pd.testing.assert_frame_equal(df.loc[others], default.loc[others])


@pytest.mark.parametrize('trade', [
    {'PA': {'unbundled': ['XX']}},
    {'PA': {'unbundled': ['transreg/not_a_region']}},
    {'PA': {'unbundled': ['not_a_level/PJM']}},
    {'PA': {'unbundled': ['transreg/PJM'], 'bundled': ['OH']}},
    {'XX': {'unbundled': ['PA']}},
])
def test_invalid_rectable_raises(tmp_path, trade):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces']['rectable']['trade'].update(trade)
    with pytest.raises(ValueError):
        get_rectable(tmp_path, policies=policies)




@pytest.mark.parametrize('value', [
    {'CA': {'techs': ['not_a_tech']}},
    {'CA': {'techs': ['GEO_EGS']}},
    {'CA': {'tech_groups': ['upv_1']}},
    {'CA': {'tech': ['distpv']}},
    {'XX': {'techs': ['distpv']}},
])
def test_invalid_rps_ces_techs_banned_raise(tmp_path, value):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces']['techs_banned_rps'].update(value)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    with pytest.raises(ValueError):
        state_policies.INPUT_BUILDERS['techs_banned_rps'](REPO_POLICY_DIR, tmp_path)


@pytest.mark.parametrize('change, match', [
    ({'trade': {'XX': {'unbundled': ['CA']}, 'YY': {'unbundled': ['CA']}}},
     r"^rectable:trade has unknown buyers: \['XX', 'YY'\]"),
    ({'groups': {'west': ['CA', 'XX'], 'east': ['YY']}},
     r"^rectable:groups have unknown states or regions: \{'east': \['YY'\], 'west': \['XX'\]\}"),
    ({'trade': {'CA': {'unbundled': ['OR', 'WA'], 'bundled': ['OR', 'WA']},
                'OR': {'unbundled': ['CA'], 'bundled': ['CA']}}},
     r"^rectable:trade lists sellers as both unbundled and bundled: "
     r"\{'CA': \['OR', 'WA'\], 'OR': \['CA'\]\}"),
])
def test_rectable_errors_list_every_entry(tmp_path, change, match):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['rps_ces']['rectable'].update(change)
    with pytest.raises(ValueError, match=match):
        get_rectable(tmp_path, policies=policies)


def get_techs_banned(inputs_case, policies=None):
    """Tech bans for the default zones, from the repo defaults or the given policies"""
    zones = Path(reeds.io.reeds_path, 'inputs', 'zones', 'z90')
    pd.read_csv(zones.joinpath('hierarchy.csv')).rename(columns={'r': '*r'}).to_csv(
        inputs_case.joinpath('hierarchy.csv'), index=False)
    county2zone = pd.read_csv(zones.joinpath('county2zone.csv'))
    r_county = pd.DataFrame({
        'r': county2zone['r'], 'county': 'p' + county2zone['FIPS'].astype(str).str.zfill(5)})
    if policies is None:
        state_policies.write_run_policies(REPO_POLICY_DIR, 'default', inputs_case)
    else:
        with open(inputs_case.joinpath(state_policies.RUN_FILE), 'w') as f:
            yaml.safe_dump(policies, f)
    return (
        *state_policies.get_techs_banned(REPO_POLICY_DIR, inputs_case, r_county), r_county)


def test_repo_nuclear_ban_only_scenario(tmp_path):
    policies = state_policies.get_policies(REPO_POLICY_DIR, 'nuclear_ban_only')
    dev, dev_nuclear, _ = get_techs_banned(tmp_path, policies)
    default, default_nuclear, _ = get_techs_banned(tmp_path)
    # No other tech is banned anywhere, and the nuclear bans are unchanged
    assert dev.set_index('i').to_numpy().sum() == 0
    assert default.set_index('i').to_numpy().sum() > 0
    assert sorted(dev_nuclear['*r']) == sorted(default_nuclear['*r'])
    assert len(dev_nuclear)


def test_repo_long_island_nuclear_scenario(tmp_path):
    policies = state_policies.get_policies(REPO_POLICY_DIR, 'example_long_island_nuclear')
    dev, dev_nuclear, _ = get_techs_banned(tmp_path, policies)
    default, default_nuclear, _ = get_techs_banned(tmp_path)
    dev, default = dev.set_index('i'), default.set_index('i')
    assert state_policies.derive_switches(policies)['GSw_NukeStateBan'] == 2
    assert state_policies.derive_switches(policies)['GSw_NukeStateBanCostMult'] == 1.25
    # The cost multiplier covers the same zones as the default nuclear bans, and Nuclear is
    # banned by name only on Long Island
    assert sorted(dev_nuclear['*r']) == sorted(default_nuclear['*r'])
    assert dev.columns[dev.loc['Nuclear'] == 1].tolist() == ['NY_LI']
    assert 'Nuclear-SMR' not in dev.index
    pd.testing.assert_frame_equal(dev.drop('Nuclear').sort_index(), default.sort_index())



@pytest.mark.parametrize('GSw_NukeStateBan', [0, 1, 2])
@pytest.mark.parametrize('entry, mode_ban, full_bans', [
    ({'tech_groups': ['NUCLEAR']}, True, []),
    ({'techs': ['Nuclear']}, False, ['Nuclear']),
    ({'techs': ['Nuclear-SMR']}, False, ['Nuclear-SMR']),
    ({'techs': ['Nuclear', 'Nuclear-SMR']}, False, ['Nuclear', 'Nuclear-SMR']),
    ({'techs': ['Nuclear'], 'tech_groups': ['NUCLEAR']}, True, ['Nuclear']),
])
def test_nuclear_bans(tmp_path, GSw_NukeStateBan, entry, mode_ban, full_bans):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['tech_bans']['GSw_NukeStateBan'] = GSw_NukeStateBan
    policies['tech_bans']['techs_banned'] = {'st': {'CA': entry}}
    df, nuclear, _ = get_techs_banned(tmp_path, policies)
    df = df.set_index('i')
    ca_zones = pd.read_csv(tmp_path.joinpath('hierarchy.csv')).query("st == 'CA'")['*r']
    # NUCLEAR bans are listed only in modes 1 and 2; techs listed by name are banned in every mode
    expected = sorted(ca_zones) if mode_ban and GSw_NukeStateBan else []
    assert sorted(nuclear['*r']) == expected
    assert sorted(df.index[df.sum(axis=1) > 0]) == sorted(full_bans)
    for tech in full_bans:
        assert sorted(df.columns[df.loc[tech] == 1]) == sorted(ca_zones)


def test_empty_techs_banned_bans_nothing(tmp_path):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['tech_bans']['techs_banned'] = {}
    df, nuclear, _ = get_techs_banned(tmp_path, policies)
    assert df.empty and nuclear.empty


@pytest.mark.parametrize('techs_banned', [
    {'st': {'XX': {'techs': ['biopower']}}},
    {'st': {'OR': {'techs': ['not_a_tech']}}},
    {'st': {'OR': {'tech_groups': ['biopower']}}},
    {'county': {36059: {'tech': ['nuclear']}}},
    {'zone': {'p1': {'techs': ['nuclear']}}},
    {'st': {'CA': {'techs': ['NUCLEAR']}}},
    {'st': {'CA': {'techs': ['nuclear']}}},
    {'county': {36059: {'techs': ['nuclear']}}},
])
def test_invalid_techs_banned_raise(tmp_path, techs_banned):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['tech_bans']['techs_banned'] = techs_banned
    with pytest.raises(ValueError):
        get_techs_banned(tmp_path, policies)



@pytest.fixture
def fraction_dirs(tmp_path):
    """Copy of the state policy defaults and fraction CSVs, plus an empty inputs_case"""
    policy_dir = tmp_path.joinpath('inputs', 'state_policies')
    policy_dir.joinpath('scenarios').mkdir(parents=True)
    for name in ['defaults.yaml', 'rps_fraction.csv', 'ces_fraction.csv']:
        shutil.copy(REPO_POLICY_DIR.joinpath(name), policy_dir.joinpath(name))
    tmp_path.joinpath('inputs', 'zones').mkdir()
    shutil.copy(
        REPO_POLICY_DIR.parent.joinpath('zones', 'state_groups.csv'),
        tmp_path.joinpath('inputs', 'zones', 'state_groups.csv'))
    inputs_case = tmp_path.joinpath('inputs_case')
    inputs_case.mkdir()
    return policy_dir, inputs_case


def get_fractions(policy_dir, inputs_case, override=None):
    if override is not None:
        write_override(policy_dir, 'a', override)
    state_policies.write_run_policies(policy_dir, 'a' if override else 'default', inputs_case)
    return (
        state_policies.get_rps_fraction(policy_dir, inputs_case).set_index(['t', 'st']),
        state_policies.get_ces_fraction(policy_dir, inputs_case).set_index(['*t', 'st']),
    )


def test_fractions_default_to_existing_inputs(fraction_dirs):
    rps, ces = get_fractions(*fraction_dirs)
    pd.testing.assert_frame_equal(
        rps, pd.read_csv(REPO_POLICY_DIR.joinpath('rps_fraction.csv')).set_index(['t', 'st']))
    pd.testing.assert_frame_equal(
        ces, pd.read_csv(REPO_POLICY_DIR.joinpath('ces_fraction.csv')).set_index(['*t', 'st']))


def test_fraction_maps_interpolate(fraction_dirs):
    existing = pd.read_csv(REPO_POLICY_DIR.joinpath('rps_fraction.csv')).set_index(['t', 'st'])
    rps, ces = get_fractions(*fraction_dirs, {'rps_ces': {
        'rps_fraction': {'NY': {'rps_all': {2025: 0.49, 2030: 0.7}}, 'AL': {'rps_solar': {2030: 0.1}}},
        'ces_fraction': {'VA': {2030: 0.5, 2045: 1}},
    }})
    # Existing values before the first year, linear between years, held after the last
    assert rps.loc[(2024, 'NY'), 'rps_all'] == existing.loc[(2024, 'NY'), 'rps_all']
    assert rps.loc[(2027, 'NY'), 'rps_all'] == pytest.approx(0.574)
    assert rps.loc[(2050, 'NY'), 'rps_all'] == 0.7
    assert rps.loc[(2050, 'NY'), 'rps_solar'] == existing.loc[(2050, 'NY'), 'rps_solar']
    # A state without an existing requirement starts from 0
    assert rps.loc[(2029, 'AL'), 'rps_solar'] == 0 and rps.loc[(2040, 'AL'), 'rps_solar'] == 0.1
    assert (rps.xs('AL', level='st')['rps_all'] == 0).all()
    assert ces.loc[(2035, 'VA'), 'Value'] == pytest.approx(2 / 3, abs=1e-6)
    # Other states are unchanged
    pd.testing.assert_frame_equal(
        rps.drop(index=['NY', 'AL'], level='st'), existing.drop(index='NY', level='st'))


def test_fraction_files_are_copied_and_interpolated(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    policy_dir.joinpath('trajectories').mkdir()
    pd.DataFrame(
        {'t': [2030, 2040], 'st': 'NY', 'rps_all': [0.6, 0.8], 'rps_solar': 0.0, 'rps_wind': 0.0}
    ).to_csv(policy_dir.joinpath('trajectories', 'ny.csv'), index=False)
    rps, _ = get_fractions(
        policy_dir, inputs_case, {'rps_ces': {'rps_fraction': {'NY': {'rps_all': 'trajectories/ny.csv'}}}})
    assert rps.loc[(2035, 'NY'), 'rps_all'] == pytest.approx(0.7)
    # The run reads its own copy, so later edits to the file don't change it
    pd.DataFrame({'t': [2030], 'st': 'NY', 'rps_all': [0.1]}).to_csv(
        policy_dir.joinpath('trajectories', 'ny.csv'), index=False)
    rps = state_policies.get_rps_fraction(policy_dir, inputs_case).set_index(['t', 'st'])
    assert rps.loc[(2035, 'NY'), 'rps_all'] == pytest.approx(0.7)


def test_default_file_replaces_whole_csv(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    policy_dir.joinpath('goals').mkdir()
    years = list(range(2010, 2051))
    pd.DataFrame({'t': years, 'st': 'NY', 'rps_all': 0.5, 'rps_solar': 0.0, 'rps_wind': 0.0}).to_csv(
        policy_dir.joinpath('goals', 'rps.csv'), index=False)
    pd.DataFrame({'*t': years, 'st': 'AZ', 'Value': 0.9}).to_csv(
        policy_dir.joinpath('goals', 'ces.csv'), index=False)
    rps, ces = get_fractions(policy_dir, inputs_case, {'rps_ces': {
        'rps_fraction': {'default_file': 'goals/rps.csv', 'NY': {'rps_all': {2030: 0.7}}},
        'ces_fraction': {'default_file': 'goals/ces.csv'},
    }})
    # States not in the file have no requirement; listed states are replaced on top of it
    assert set(rps.index.get_level_values('st')) == {'NY'}
    assert rps.loc[(2029, 'NY'), 'rps_all'] == 0.5 and rps.loc[(2030, 'NY'), 'rps_all'] == 0.7
    assert set(ces.index.get_level_values('st')) == {'AZ'}
    assert (ces['Value'] == 0.9).all()
    # Both files are copied into the run
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'goals', 'rps.csv').is_file()
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'goals', 'ces.csv').is_file()


def test_default_file_is_required(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    shutil.copy(policy_dir.joinpath('ces_fraction.csv'), policy_dir.joinpath('goals.csv'))
    write_override(policy_dir, 'a', {'rps_ces': {'ces_fraction': {'default_file': 'goals.csv'}}})
    write_override(policy_dir, 'b', {'rps_ces': {'ces_fraction': {'default_file': None}}})
    with pytest.raises(ValueError, match='ces_fraction:default_file must be a file name'):
        state_policies.get_policies(policy_dir, 'a.b')
    # Naming the repo file again restores the defaults
    write_override(
        policy_dir, 'b', {'rps_ces': {'ces_fraction': {'default_file': 'ces_fraction.csv'}}})
    assert (
        state_policies.get_policies(policy_dir, 'a.b')['rps_ces']['ces_fraction']
        == state_policies.get_policies(policy_dir)['rps_ces']['ces_fraction']
    )


@pytest.mark.parametrize('rows, match', [
    ({'*t': [2030], 'st': ['VA'], 'ces': [0.5]},
     r"must have the columns \['\*t', 'st', 'Value'\]"),
    ({'*t': [2030, 2030], 'st': ['VA', 'VA'], 'Value': [0.5, 0.6]}, 'more than once'),
    ({'*t': [2030], 'st': ['VA'], 'Value': [1.5]},
     r'^ces_fraction:default_file: goals.csv column Value must be between'),
    ({'*t': [2030], 'st': ['XX'], 'Value': [0.5]}, 'unknown states'),
    ({'*t': [2030, None], 'st': ['VA', 'VA'], 'Value': [0.5, 0.6]}, blank_cells({'*t': [3]})),
    ({'*t': [2030], 'st': ['VA'], 'Value': [None]}, blank_cells({'Value': [2]})),
    ({'*t': [2030], 'st': ['VA'], 'Value': ['high']}, not_numbers({'Value': [2]})),
    ({'*t': [2030], 'st': ['VA'], 'Value': [float('inf')]}, not_numbers({'Value': [2]})),
    ({'*t': [2030.5], 'st': ['VA'], 'Value': [0.5]}, not_whole({'*t': [2]})),
])
def test_invalid_default_files_raise(fraction_dirs, rows, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame(rows).to_csv(policy_dir.joinpath('goals.csv'), index=False)
    with pytest.raises(ValueError, match=match):
        get_fractions(
            policy_dir, inputs_case, {'rps_ces': {'ces_fraction': {'default_file': 'goals.csv'}}})


def test_default_file_must_be_a_file_name(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    with pytest.raises(ValueError, match='must be a file name'):
        get_fractions(
            policy_dir, inputs_case, {'rps_ces': {'rps_fraction': {'default_file': {2030: 0.5}}}})


def test_fraction_override_file_wins_for_its_states(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    existing = pd.read_csv(REPO_POLICY_DIR.joinpath('rps_fraction.csv')).set_index(['t', 'st'])
    policy_dir.joinpath('goals').mkdir()
    pd.DataFrame({'t': [2030, 2040], 'st': 'NY', 'rps_all': [0.6, 0.8], 'rps_solar': 0.0, 'rps_wind': 0.0}).to_csv(
        policy_dir.joinpath('goals', 'rps.csv'), index=False)
    pd.DataFrame({'*t': [2030], 'st': 'AL', 'Value': [0.4]}).to_csv(
        policy_dir.joinpath('goals', 'ces.csv'), index=False)
    write_override(policy_dir, 'a', {'rps_ces': {
        'rps_fraction': {'override_file': 'goals/rps.csv', 'NY': {'rps_all': {2030: 0.7}}},
        'ces_fraction': {'override_file': 'goals/ces.csv'},
    }})
    # A state entry in a later override still loses to the file
    write_override(policy_dir, 'b', {'rps_ces': {'rps_fraction': {'NY': {'rps_all': {2030: 0.9}}}}})
    state_policies.write_run_policies(policy_dir, 'a.b', inputs_case)
    rps = state_policies.get_rps_fraction(policy_dir, inputs_case).set_index(['t', 'st'])
    ces = state_policies.get_ces_fraction(policy_dir, inputs_case).set_index(['*t', 'st'])
    assert rps.loc[(2035, 'NY'), 'rps_all'] == pytest.approx(0.7)
    assert rps.loc[(2029, 'NY'), 'rps_all'] == existing.loc[(2029, 'NY'), 'rps_all']
    pd.testing.assert_frame_equal(
        rps.drop(index='NY', level='st'), existing.drop(index='NY', level='st'))
    assert ces.loc[(2029, 'AL'), 'Value'] == 0 and ces.loc[(2050, 'AL'), 'Value'] == 0.4
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'goals', 'rps.csv').is_file()
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'goals', 'ces.csv').is_file()


def test_fraction_override_file_applies_on_top_of_default_file(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'*t': range(2010, 2051), 'st': 'AZ', 'Value': 0.9}).to_csv(
        policy_dir.joinpath('base.csv'), index=False)
    pd.DataFrame({'*t': [2040], 'st': 'AZ', 'Value': [0.95]}).to_csv(
        policy_dir.joinpath('goals.csv'), index=False)
    _, ces = get_fractions(policy_dir, inputs_case, {'rps_ces': {'ces_fraction': {
        'default_file': 'base.csv', 'override_file': 'goals.csv'}}})
    assert ces.loc[(2039, 'AZ'), 'Value'] == 0.9 and ces.loc[(2040, 'AZ'), 'Value'] == 0.95


def test_ces_override_below_rps_warns(fraction_dirs):
    # VA's RPS_All is above 0.1 from 2030 on, so a CES of 0.1 would have no effect
    with pytest.warns(UserWarning, match=r'below RPS_All.*VA \(2030-2050\)'):
        get_fractions(*fraction_dirs, {'rps_ces': {'ces_fraction': {'VA': {2030: 0.1}}}})


def test_fraction_errors_name_yaml_path(fraction_dirs):
    # CES has no category level in the YAML, so messages name only the state
    policy_dir, inputs_case = fraction_dirs
    with pytest.raises(ValueError, match=r'^ces_fraction:VA must be between'):
        get_fractions(policy_dir, inputs_case, {'rps_ces': {'ces_fraction': {'VA': {2030: 1.2}}}})
    policy_dir.joinpath('trajectories').mkdir()
    pd.DataFrame({'*t': [2030], 'st': 'VA', 'ces': [0.5]}).to_csv(
        policy_dir.joinpath('trajectories', 'va.csv'), index=False)
    with pytest.raises(ValueError, match=r"^ces_fraction:VA: trajectories/va.csv must have the columns"):
        get_fractions(
            policy_dir, inputs_case, {'rps_ces': {'ces_fraction': {'VA': 'trajectories/va.csv'}}})


RPS_ROW = {'t': [2030], 'st': ['NY'], 'rps_all': [0.6], 'rps_solar': [0.0], 'rps_wind': [0.0]}


@pytest.mark.parametrize('rows, match', [
    ({'t': [2030], 'st': ['NY'], 'rps_all': [0.6]}, 'must have the columns'),
    ({**RPS_ROW, 'rps_solar': [1.5]}, r"column rps_solar must be between 0 and 1: \{'NY 2030': 1.5\}"),
    ({**RPS_ROW, 'rps_all': [None]}, blank_cells({'rps_all': [2]})),
    ({**RPS_ROW, 't': [None]}, blank_cells({'t': [2]})),
    ({**RPS_ROW, 'st': [None]}, blank_cells({'st': [2]})),
    ({**{k: v * 2 for k, v in RPS_ROW.items()}}, 'lists a state and year more than once'),
    ({**{k: v * 2 for k, v in RPS_ROW.items()}, 'st': ['NY', 'XX']}, 'unknown states'),
])
def test_state_fraction_file_is_checked(fraction_dirs, rows, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame(rows).to_csv(policy_dir.joinpath('ny.csv'), index=False)
    with pytest.raises(ValueError, match=rf'^rps_fraction:NY:rps_all: ny.csv .*{match}'):
        get_fractions(
            policy_dir, inputs_case, {'rps_ces': {'rps_fraction': {'NY': {'rps_all': 'ny.csv'}}}})


def test_state_fraction_file_used_by_two_states(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'*t': [2030, 2030], 'st': ['VA', 'NY'], 'Value': [0.5, 0.4]}).to_csv(
        policy_dir.joinpath('goals.csv'), index=False)
    override = {'rps_ces': {'ces_fraction': {'VA': 'goals.csv', 'NY': 'goals.csv'}}}
    _, ces = get_fractions(policy_dir, inputs_case, override)
    assert ces.loc[(2030, 'VA'), 'Value'] == 0.5 and ces.loc[(2030, 'NY'), 'Value'] == 0.4


FILL_OVERRIDES = [
    ('rps_ces', 'acp_prices', 'MA', {'MA': {}}),
    ('rps_ces', 'unbundled_limit_rps', 'MA', {'MA': {}}),
    ('rps_ces', 'unbundled_limit_ces', 'MA', {'MA': {}}),
    ('rps_ces', 'rps_fraction', 'NY:rps_all', {'NY': {'rps_all': {}}}),
    ('rps_ces', 'ces_fraction', 'VA', {'VA': {}}),
    ('offshore_wind_mandates', 'offshore_req', 'MA', {'MA': {}}),
    ('storage_mandates', 'storage_mandates', 'MA', {'MA': {}}),
]


def fill_override(entry, year_map):
    """Return entry with year_map in place of its innermost empty map."""
    return {
        key: fill_override(value, year_map) if value else year_map
        for key, value in entry.items()
    }


@pytest.mark.parametrize('policy, param, path, entry', FILL_OVERRIDES)
@pytest.mark.parametrize('year_map, match', [
    ({'2030': 0.5}, r"has quoted years \['2030'\]; write them without quotes"),
    ({2030: 'high'}, r"must have a number for each year; got \{2030: 'high'\}"),
    ({2030: True}, r'must have a number for each year; got \{2030: True\}'),
    ({2030: float('nan')}, r'must have a number for each year; got \{2030: nan\}'),
    ({2030: 0.5, '2040': 0.6}, r"has quoted years \['2040'\]; write them without quotes"),
])
def test_invalid_fill_values_raise(policy_dir, policy, param, path, entry, year_map, match):
    write_override(policy_dir, 'a', {policy: {param: fill_override(entry, year_map)}})
    with pytest.raises(ValueError, match=rf'^a.yaml: {policy}:{param}:{path} {match}'):
        state_policies.get_policies(policy_dir, 'a')


def test_quoted_year_among_states_raises(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'MA': 50, '2030': 40}}})
    match = r"^a.yaml: rps_ces:acp_prices has quoted years \['2030'\]"
    with pytest.raises(ValueError, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('key', ['default', 'MA'])
@pytest.mark.parametrize('value', ['high', True, float('nan'), [50]])
def test_invalid_acp_prices_for_all_years_raise(policy_dir, key, value):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {key: value}}})
    match = (rf'^a.yaml: rps_ces:acp_prices entries must be a number or a \{{year: price\}} map; '
             rf"got \{{'{key}': ")
    with pytest.raises(ValueError, match=match):
        state_policies.get_policies(policy_dir, 'a')


def test_null_acp_price_removes_state(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'MA': None}}})
    assert 'MA' not in state_policies.get_policies(policy_dir, 'a')['rps_ces']['acp_prices']


@pytest.mark.parametrize('param, good', [('acp_disallowed', False), ('recstyle', 'end_use')])
def test_flag_and_style_defaults_are_required(policy_dir, param, good):
    write_override(policy_dir, 'a', {'rps_ces': {param: {'default': None}}})
    with pytest.raises(ValueError, match=rf'^defaults.yaml \+ a.yaml: rps_ces:{param}:default is'
                                         r' missing'):
        state_policies.get_policies(policy_dir, 'a')
    # A later file can set it again
    write_override(policy_dir, 'b', {'rps_ces': {param: {'default': good}}})
    assert state_policies.get_policies(policy_dir, 'a.b')['rps_ces'][param]['default'] == good


@pytest.mark.parametrize('param, value, match', [
    ('acp_disallowed', 'yes', 'must be true, false, or a'),
    ('acp_disallowed', 1, 'must be true, false, or a'),
    ('acp_disallowed', {'CES_Bundled': True}, r"lists \['CES_Bundled'\]"),
    ('recstyle', 'retail', 'must be one of'),
    ('recstyle', {'RPS_Wind': 'busbar'}, 'RPS_Wind'),
])
def test_invalid_flag_and_style_defaults_raise_at_launch(policy_dir, param, value, match):
    write_override(policy_dir, 'a', {'rps_ces': {param: {'default': value}}})
    with pytest.raises(ValueError, match=rf'^defaults.yaml \+ a.yaml: rps_ces:{param}:default.*'
                                         rf'{match}'):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('styles, match', [
    ('retail', r"^recstyle:RI = 'retail' but must be one of"),
    ({'CES': 'retail'}, r"^recstyle:RI has unknown styles \{'CES': 'retail'\}; each must be"),
    ({'RPS_All': 'retail', 'CES': 'bus'}, r"unknown styles \{'RPS_All': 'retail', 'CES': 'bus'\}"),
    ({'RPS_All': ['busbar']}, r"^recstyle:RI has unknown styles \{'RPS_All': \['busbar'\]\}"),
    ({'RPS_Wind': 'busbar', 'RPS_Solar': 'retail'},
     r"^recstyle:RI lists \['RPS_Solar', 'RPS_Wind'\]"),
])
def test_unknown_recstyle_names_the_entry_as_written(styles, match):
    with pytest.raises(ValueError, match=match):
        state_policies.read_recstyles(styles, 'recstyle:RI')


def test_acp_prices_default_is_required(policy_dir):
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'default': None}}})
    with pytest.raises(ValueError, match='rps_ces:acp_prices:default must be a number'):
        state_policies.get_policies(policy_dir, 'a')
    # A later file can set it again
    write_override(policy_dir, 'b', {'rps_ces': {'acp_prices': {'default': 300}}})
    assert state_policies.get_policies(policy_dir, 'a.b')['rps_ces']['acp_prices']['default'] == 300


FRACTION_MAP = r'must be a \{year: fraction\} map'
MW_MAP = r'must be a \{year: MW\} map'


@pytest.mark.parametrize('policy, param, entry, match', [
    ('rps_ces', 'unbundled_limit_rps', {'MA': 0.5}, f'MA {FRACTION_MAP}; got 0.5'),
    ('rps_ces', 'unbundled_limit_ces', {'MA': 0.5}, f'MA {FRACTION_MAP}; got 0.5'),
    ('offshore_wind_mandates', 'offshore_req', {'MA': 500}, f'MA {MW_MAP}; got 500'),
    ('storage_mandates', 'storage_mandates', {'MA': 500}, f'MA {MW_MAP}; got 500'),
    ('storage_mandates', 'storage_mandates', {'MA': 'a.csv'}, f"MA {MW_MAP}; got 'a.csv'"),
    ('rps_ces', 'ces_fraction', {'VA': 0.5}, f'VA {FRACTION_MAP} or a file name; got 0.5'),
    ('rps_ces', 'rps_fraction', {'NY': 0.5}, r"NY must be a map of \['rps_all', 'rps_solar'"),
    ('rps_ces', 'rps_fraction', {'NY': {'rps_all': 0.5}}, f'NY:rps_all {FRACTION_MAP} or a file'),
])
def test_invalid_state_entries_raise(policy_dir, policy, param, entry, match):
    write_override(policy_dir, 'a', {policy: {param: entry}})
    with pytest.raises(ValueError, match=rf'^a.yaml: {policy}:{param}:{match}'):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('param, entry', [
    ('ces_fraction', {'VA': 'ces_fraction.csv'}),
    ('rps_fraction', {'NY': {'rps_all': 'rps_fraction.csv', 'rps_solar': {2030: 0.1}}}),
])
def test_fraction_state_entries_can_name_files(policy_dir, param, entry):
    write_override(policy_dir, 'a', {'rps_ces': {param: entry}})
    assert state_policies.get_policies(policy_dir, 'a')['rps_ces'][param]


def test_quoted_county_fips_still_loads(policy_dir):
    county = {'06037': {'techs': ['Gas-CT']}}
    write_override(policy_dir, 'a', {'tech_bans': {'techs_banned': {'county': county}}})
    policies = state_policies.get_policies(policy_dir, 'a')
    assert '06037' in policies['tech_bans']['techs_banned']['county']


def test_fractions_without_overrides_do_not_warn(fraction_dirs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        get_fractions(*fraction_dirs)
    # The repo's ces_fraction.csv has a few values below RPS_All, which get their own warning
    assert [str(w.message) for w in caught] == [
        'ces_fraction default_file ces_fraction.csv has values below RPS_All, so the model uses '
        'RPS_All instead: CA (2024-2029), IL (2028-2030)']


def test_low_ces_in_default_file_is_not_called_an_override(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    ces = pd.read_csv(policy_dir.joinpath('ces_fraction.csv'))
    ces.loc[(ces['st'] == 'NY') & (ces['*t'] == 2030), 'Value'] = 0.35
    ces.to_csv(policy_dir.joinpath('my_ces.csv'), index=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        get_fractions(
            policy_dir, inputs_case, {'rps_ces': {'ces_fraction': {'default_file': 'my_ces.csv'}}})
    messages = [str(w.message) for w in caught]
    assert not [m for m in messages if 'overrides' in m]
    assert any(m.startswith('ces_fraction default_file my_ces.csv has values') and 'NY (2030-2030)'
               in m for m in messages)


def test_null_restores_existing_fractions(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    write_override(policy_dir, 'a', {'rps_ces': {'ces_fraction': {'VA': {2030: 0.5}}}})
    write_override(policy_dir, 'b', {'rps_ces': {'ces_fraction': {'VA': None}}})
    assert state_policies.get_policies(policy_dir, 'a.b')['rps_ces']['ces_fraction'] == {
        'fill_missing_values': 'linear_interpolation', 'default_file': 'ces_fraction.csv'}


@pytest.mark.parametrize('name, error', [
    ('trajectories/missing.csv', FileNotFoundError),
    ('../zones/state_groups.csv', ValueError),
    (str(REPO_POLICY_DIR.joinpath('ces_fraction.csv')), ValueError),
])
def test_bad_fraction_file_names_raise_at_launch(fraction_dirs, name, error):
    policy_dir, _ = fraction_dirs
    write_override(policy_dir, 'a', {'rps_ces': {'ces_fraction': {'VA': name}}})
    with pytest.raises(error):
        state_policies.get_policies(policy_dir, 'a')


def test_default_policy_files():
    # fill_missing_values is a setting, not a file name
    assert state_policies.get_policy_files(state_policies.get_policies(REPO_POLICY_DIR)) == {
        'ces_fraction.csv': ['rps_ces:ces_fraction:default_file'],
        'rps_fraction.csv': ['rps_ces:rps_fraction:default_file'],
    }


@pytest.mark.parametrize('names, error, match', [
    (['trajectories/a.csv', 'trajectories/b.csv'], FileNotFoundError,
     r"not in .*: \{'trajectories/a.csv': \['rps_ces:ces_fraction:VA'\], "
     r"'trajectories/b.csv': \['rps_ces:ces_fraction:NY'\]\}"),
    (['../a.csv', '../b.csv'], ValueError,
     r"inside inputs/state_policies: \{'../a.csv': \['rps_ces:ces_fraction:VA'\], "
     r"'../b.csv': \['rps_ces:ces_fraction:NY'\]\}"),
])
def test_bad_file_names_are_all_listed(fraction_dirs, names, error, match):
    policy_dir, _ = fraction_dirs
    write_override(
        policy_dir, 'a', {'rps_ces': {'ces_fraction': {'VA': names[0], 'NY': names[1]}}})
    with pytest.raises(error, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('override', [
    {'rps_fraction': {'NY': {'rps_all': {2030: 1.5}}}},
    {'rps_fraction': {'NY': {'rps_geo': {2030: 0.5}}}},
    {'rps_fraction': {'NY': {2030: 0.5}}},
    {'rps_fraction': {'NY': {'rps_all': [0.5]}}},
    {'rps_fraction': {'XX': {'rps_all': {2030: 0.5}}}},
    {'ces_fraction': {'VA': {2030: -0.1}}},
    {'ces_fraction': {'VA': 'ces_fraction.csv', 'NY': 'rps_fraction.csv'}},
])
def test_invalid_fractions_raise(fraction_dirs, override):
    policy_dir, inputs_case = fraction_dirs
    with pytest.raises(ValueError):
        get_fractions(policy_dir, inputs_case, {'rps_ces': override})


def get_storage(policy_dir, inputs_case, override=None):
    if override is not None:
        write_override(policy_dir, 'a', {'storage_mandates': {'storage_mandates': override}})
    state_policies.write_run_policies(policy_dir, 'a' if override else 'default', inputs_case)
    return state_policies.get_storage_mandates(policy_dir, inputs_case).set_index(['*st', 't'])['MW']


def test_storage_override_file_wins_for_its_states(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    default = get_storage(policy_dir, inputs_case)
    policy_dir.joinpath('goals').mkdir()
    pd.DataFrame({'*st': ['MA', 'CT'], 't': 2030, 'MW': [5000, 1000]}).to_csv(
        policy_dir.joinpath('goals', 'storage.csv'), index=False)
    storage = get_storage(
        policy_dir, inputs_case, {'override_file': 'goals/storage.csv', 'MA': {2030: 9000}})
    # The file replaces each listed state's whole map, and wins over its state entry
    assert storage[('MA', 2030)] == 5000 and ('MA', 2029) not in storage.index
    assert storage[('CT', 2050)] == 1000 and ('CT', 2029) not in storage.index
    pd.testing.assert_series_equal(
        storage.drop(index=['MA', 'CT'], level='*st'), default.drop(index='MA', level='*st'))
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'goals', 'storage.csv').is_file()


def test_repo_example_storage_targets(tmp_path):
    state_policies.write_run_policies(REPO_POLICY_DIR, 'example_storage_targets', tmp_path)
    storage = state_policies.get_storage_mandates(
        REPO_POLICY_DIR, tmp_path).set_index(['*st', 't'])['MW']
    tmp_path.joinpath('default').mkdir()
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', tmp_path.joinpath('default'))
    existing = state_policies.get_storage_mandates(
        REPO_POLICY_DIR, tmp_path.joinpath('default')).set_index(['*st', 't'])['MW']
    targets = pd.read_csv(REPO_POLICY_DIR.joinpath('scenarios', 'example_storage_targets.csv'))
    for row in targets.itertuples():
        assert storage[(row[1], 2050)] == row.MW and (row[1], row.t - 1) not in storage.index
    others = ~storage.index.get_level_values('*st').isin(targets['*st'])
    pd.testing.assert_series_equal(
        storage[others], existing[~existing.index.get_level_values('*st').isin(targets['*st'])],
        check_dtype=False)


def test_storage_override_file_can_reproduce_defaults(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    default = get_storage(policy_dir, inputs_case)
    default.reset_index().to_csv(policy_dir.joinpath('all.csv'), index=False)
    pd.testing.assert_series_equal(
        get_storage(policy_dir, inputs_case, {'override_file': 'all.csv'}), default)


@pytest.mark.parametrize('rows, match', [
    ({'st': ['MA'], 't': [2030], 'MW': [5000]}, r"must have the columns \['\*st', 't', 'MW'\]"),
    ({'*st': ['MA', 'MA'], 't': [2030, 2030], 'MW': [1, 2]}, 'more than once'),
    ({'*st': ['XX'], 't': [2030], 'MW': [5000]}, 'unknown states'),
    ({'*st': ['MA'], 't': [2030], 'MW': [-1]}, 'negative MW'),
    ({'*st': ['MA'], 't': [2060], 'MW': [5000]}, 'lists years after'),
    ({'*st': ['MA', None], 't': [2030, 2035], 'MW': [1, 2]}, blank_cells({'*st': [3]})),
    ({'*st': ['MA', 'MA'], 't': [2030, None], 'MW': [1, 2]}, blank_cells({'t': [3]})),
    ({'*st': ['MA', 'MA'], 't': [2030, 2035], 'MW': [1, None]}, blank_cells({'MW': [3]})),
    # Two blank states are reported as blank, not as a state listed twice
    ({'*st': [None, None], 't': [2030, 2035], 'MW': [1, 2]}, blank_cells({'*st': [2, 3]})),
    ({'*st': ['MA', 'MA'], 't': [2030, 2035], 'MW': [1, 'high']}, not_numbers({'MW': [3]})),
    ({'*st': ['MA', 'MA'], 't': [2030, 2035], 'MW': [1, '1,000']}, not_numbers({'MW': [3]})),
    ({'*st': ['MA'], 't': [2030], 'MW': [True]}, not_numbers({'MW': [2]})),
    ({'*st': ['MA'], 't': ['2030a'], 'MW': [1]}, not_numbers({'t': [2]})),
])
def test_invalid_storage_override_files_raise(fraction_dirs, rows, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame(rows).to_csv(policy_dir.joinpath('goals.csv'), index=False)
    with pytest.raises(ValueError, match=match):
        get_storage(policy_dir, inputs_case, {'override_file': 'goals.csv'})


@pytest.mark.parametrize('override, match', [
    ({'override_file': {2030: 5000}}, 'must be a file name'),
    ({'XX': {2030: 5000}}, 'unknown states'),
    ({'MA': {2030: -1}}, 'negative MW'),
])
def test_invalid_storage_entries_raise(fraction_dirs, override, match):
    with pytest.raises(ValueError, match=match):
        get_storage(*fraction_dirs, override)


def test_decreasing_storage_mandate_warns(fraction_dirs):
    with pytest.warns(UserWarning, match='storage_mandates:MA decreases'):
        get_storage(*fraction_dirs, {'MA': {2030: 3500, 2035: 1000}})


WIDE_OVERRIDES = [
    ('rps_ces', 'acp_prices'),
    ('rps_ces', 'unbundled_limit_rps'),
    ('rps_ces', 'unbundled_limit_ces'),
    ('offshore_wind_mandates', 'offshore_req'),
]


def get_wide(policy_dir, inputs_case, policy, param, override=None):
    if override is not None:
        write_override(policy_dir, 'a', {policy: {param: override}})
    state_policies.write_run_policies(policy_dir, 'a' if override else 'default', inputs_case)
    return state_policies.INPUT_BUILDERS[param](policy_dir, inputs_case).set_index('st')


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
def test_wide_override_file_can_reproduce_defaults(fraction_dirs, policy, param):
    policy_dir, inputs_case = fraction_dirs
    default = get_wide(policy_dir, inputs_case, policy, param)
    default.reset_index().to_csv(policy_dir.joinpath('all.csv'), index=False)
    pd.testing.assert_frame_equal(
        get_wide(policy_dir, inputs_case, policy, param, {'override_file': 'all.csv'}), default)
    assert inputs_case.joinpath(state_policies.RUN_FILES_DIR, 'all.csv').is_file()


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
def test_wide_override_file_unknown_states_raise(fraction_dirs, policy, param):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'st': ['NX'], '2030': [1]}).to_csv(policy_dir.joinpath('bad.csv'), index=False)
    with pytest.raises(ValueError, match=rf"{param}:override_file: bad.csv has unknown states"):
        get_wide(policy_dir, inputs_case, policy, param, {'override_file': 'bad.csv'})


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
def test_wide_override_file_blank_state_raises(fraction_dirs, policy, param):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'st': ['MA', None], '2030': [1, 2]}).to_csv(
        policy_dir.joinpath('bad.csv'), index=False)
    with pytest.raises(ValueError, match='bad.csv ' + blank_cells({'st': [3]})):
        get_wide(policy_dir, inputs_case, policy, param, {'override_file': 'bad.csv'})


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
@pytest.mark.parametrize('value', ['high', float('inf'), True])
def test_wide_override_file_non_numbers_raise(fraction_dirs, policy, param, value):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'st': ['MA', 'CT'], '2030': [1, value], '2040': [None, 1]}).to_csv(
        policy_dir.joinpath('bad.csv'), index=False)
    with pytest.raises(ValueError, match='bad.csv ' + not_numbers({'2030': [3]})):
        get_wide(policy_dir, inputs_case, policy, param, {'override_file': 'bad.csv'})


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
def test_wide_override_file_bool_beside_blank_raises(fraction_dirs, policy, param):
    # With a blank in the column, read_csv keeps TRUE as a bool, which pandas reads as 1
    policy_dir, inputs_case = fraction_dirs
    policy_dir.joinpath('bad.csv').write_text('st,2030,2040\nMA,TRUE,1\nCT,,1\n')
    with pytest.raises(ValueError, match='bad.csv ' + not_numbers({'2030': [2]})):
        get_wide(policy_dir, inputs_case, policy, param, {'override_file': 'bad.csv'})


def test_wide_override_file_wins_for_its_states(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    default = get_wide(policy_dir, inputs_case, 'rps_ces', 'unbundled_limit_rps')
    pd.DataFrame({'st': ['MI'], '2030': [0.2], '2040': [0.1]}).to_csv(
        policy_dir.joinpath('limits.csv'), index=False)
    df = get_wide(
        policy_dir, inputs_case, 'rps_ces', 'unbundled_limit_rps',
        {'override_file': 'limits.csv', 'MI': {2024: 0.5}})
    # The file replaces MI's whole map, so it wins over MI's entry and is blank before 2030
    assert df.loc['MI', '2029':'2030'].isna().tolist() == [True, False]
    assert df.loc['MI', '2030'] == 0.2 and df.loc['MI', '2050'] == 0.1
    pd.testing.assert_frame_equal(df.drop(index='MI'), default.drop(index='MI'))


@pytest.mark.parametrize('override, match', [
    ({'default': -1}, "'default': -1"),
    ({'CA': -5}, "'CA': -5"),
    ({'MA': {2010: 50, 2020: -1}}, "'MA': {2010: 50, 2020: -1}"),
    ({'override_file': 'acp.csv'}, "'MA': {2010: -70.0}"),
])
def test_negative_acp_prices_raise(fraction_dirs, override, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'st': ['MA'], '2010': [-70]}).to_csv(policy_dir.joinpath('acp.csv'), index=False)
    match = r'^acp_prices has negative prices: \{.*' + re.escape(match)
    with pytest.raises(ValueError, match=match):
        get_wide(policy_dir, inputs_case, 'rps_ces', 'acp_prices', override)


@pytest.mark.parametrize('override, match', [
    ({'NX': 50}, '^acp_prices has unknown states'),
    ({'override_file': 'acp.csv'}, 'acp_prices:override_file: acp.csv has unknown states'),
])
def test_acp_prices_unknown_states_raise(fraction_dirs, override, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame({'st': ['NX'], '2010': [50]}).to_csv(policy_dir.joinpath('acp.csv'), index=False)
    with pytest.raises(ValueError, match=rf"{match}: \['NX'\]"):
        get_wide(policy_dir, inputs_case, 'rps_ces', 'acp_prices', override)


def test_unquoted_on_gets_hint(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    # Written as text, not with yaml.safe_dump, so ON is unquoted as a user would type it
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(
        'rps_ces:\n  acp_prices:\n    ON: 50\n    CX: 40\n')
    match = r"unknown states: \['CX', True\] \(quote 'ON', which YAML otherwise reads as true\)"
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    with pytest.raises(ValueError, match=match):
        state_policies.get_acp_prices(policy_dir, inputs_case)


def test_acp_prices_map_starting_late_raises(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    match = (r'^acp_prices maps must start in \d+ or earlier; these start later: '
             r"\{'MA': 2050\}")
    with pytest.raises(ValueError, match=match):
        get_wide(policy_dir, inputs_case, 'rps_ces', 'acp_prices', {'MA': {2050: 50}})


@pytest.mark.parametrize('policy, param, override, names', [
    ('rps_ces', 'acp_prices', {'CA': -5, 'MA': {2010: -1}}, ["'CA': -5", "'MA': {2010: -1}"]),
    ('rps_ces', 'acp_prices', {'CA': {2050: 50}, 'MA': {2040: 60}}, ["'CA': 2050", "'MA': 2040"]),
    ('rps_ces', 'unbundled_limit_rps', {'CA': {2010: -0.1}, 'MA': {2010: 1.5}},
     ["'CA 2010': -0.1", "'MA 2010': 1.5"]),
    ('rps_ces', 'unbundled_limit_rps', {'CA': {2060: 0.1}, 'MA': {2070: 0.1}},
     ["'CA': [2060]", "'MA': [2070]"]),
    ('rps_ces', 'unbundled_limit_rps', {'CA': {2010: 0}, 'MA': {2010: 0}}, ["'CA'", "'MA'"]),
    ('offshore_wind_mandates', 'offshore_req', {'CT': {2030: -1}, 'MA': {2030: -2}},
     ["'CT': {2030: -1}", "'MA': {2030: -2}"]),
])
def test_wide_errors_list_every_state(fraction_dirs, policy, param, override, names):
    with pytest.raises(ValueError) as error:
        get_wide(*fraction_dirs, policy, param, override)
    assert all(name in str(error.value) for name in names), str(error.value)


@pytest.mark.parametrize('override, names', [
    ({'MA': {2030: -1}, 'NY': {2030: -2}}, ["'MA': {2030: -1}", "'NY': {2030: -2}"]),
    ({'MA': {2060: 1}, 'NY': {2070: 1}}, ["'MA': 2060", "'NY': 2070"]),
])
def test_storage_errors_list_every_state(fraction_dirs, override, names):
    with pytest.raises(ValueError) as error:
        get_storage(*fraction_dirs, override)
    assert all(name in str(error.value) for name in names), str(error.value)


def test_acp_prices_override_file_keeps_default(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    default = get_wide(policy_dir, inputs_case, 'rps_ces', 'acp_prices')
    pd.DataFrame({'st': ['MA'], '2010': [70]}).to_csv(policy_dir.joinpath('acp.csv'), index=False)
    df = get_wide(policy_dir, inputs_case, 'rps_ces', 'acp_prices', {'override_file': 'acp.csv'})
    assert (df.loc['MA'] == 70).all()
    pd.testing.assert_frame_equal(df.drop(index='MA'), default.drop(index='MA'))


@pytest.mark.parametrize('rows, match', [
    ({'*st': ['MI'], '2030': [0.2]}, 'a st column and one column per year'),
    ({'st': ['MI'], 'y2030': [0.2]}, 'a st column and one column per year'),
    ({'st': ['MI', 'MI'], '2030': [0.2, 0.3]}, 'more than once'),
    ({'st': ['XX'], '2030': [0.2]}, 'unknown states'),
    ({'st': ['MI', 'CA'], '2030': [None, 0.2]}, r"no values for \['MI'\]"),
    ({'st': ['MI'], '2030': [1.5]}, 'between 0 and 1'),
])
def test_invalid_wide_override_files_raise(fraction_dirs, rows, match):
    policy_dir, inputs_case = fraction_dirs
    pd.DataFrame(rows).to_csv(policy_dir.joinpath('limits.csv'), index=False)
    with pytest.raises(ValueError, match=match):
        get_wide(
            policy_dir, inputs_case, 'rps_ces', 'unbundled_limit_rps',
            {'override_file': 'limits.csv'})


@pytest.mark.parametrize('policy, param', WIDE_OVERRIDES)
def test_wide_override_file_must_be_a_file_name(fraction_dirs, policy, param):
    with pytest.raises(ValueError, match='must be a file name'):
        get_wide(*fraction_dirs, policy, param, {'override_file': {2030: 1}})


def test_forced_retirements_one_year_per_tech_and_state(tmp_path):
    # A state's {year: [techs]} map must not list a tech in two years
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['forced_retirements']['forced_retirements']['VA'][2050] = ['biopower']
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    with pytest.raises(ValueError):
        state_policies.get_forced_retirements(REPO_POLICY_DIR, tmp_path)


def get_forced(tmp_path, by_state):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['forced_retirements']['forced_retirements'].update(by_state)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    return state_policies.get_forced_retirements(REPO_POLICY_DIR, tmp_path)


@pytest.mark.parametrize('by_state, match', [
    ({'VX': {2030: ['coal-new']}}, 'unknown states'),
    ({'CA': {2030: ['coal-nwe']}}, 'unknown techs'),
    ({'CA': {2030: {'tech_groups': ['GASCT']}}}, 'unknown tech groups'),
    ({'CA': {2030: 'coal-new'}}, 'must be a list of techs'),
    # VA retires gas-CT in 2045, and GAMS reads Gas-CT as the same tech
    ({'VA': {2045: ['gas-CT'], 2050: ['Gas-CT']}}, 'more than one year'),
])
def test_invalid_forced_retirements_raise(tmp_path, by_state, match):
    with pytest.raises(ValueError, match=match):
        get_forced(tmp_path, by_state)


def test_forced_retirements_tech_groups(tmp_path):
    df = get_forced(tmp_path, {'CA': {2035: {'tech_groups': ['GAS_CT'], 'techs': ['o-g-s']}}})
    ca = df.loc[df['st'] == 'CA']
    assert sorted(ca['i'].str.lower()) == ['gas-ct', 'gas-ct_aero', 'o-g-s']
    assert (ca['t'] == 2035).all()


def test_forced_retirements_same_tech_in_one_year_is_written_once(tmp_path):
    df = get_forced(tmp_path, {'CA': {2035: {'tech_groups': ['GAS_CT'], 'techs': ['gas-CT']}}})
    assert sorted(df.loc[df['st'] == 'CA', 'i'].str.lower()) == ['gas-ct', 'gas-ct_aero']


@pytest.mark.parametrize('end_years, match', [
    ({'NX': 2030}, 'unknown states'),
    ({'NY': 2030.5}, 'one year'),
    ({'NY': '2030'}, 'one year'),
    ({'NY': True}, 'one year'),
    ({'NY': [2030]}, 'one year'),
])
def test_invalid_nuclear_subsidies_raise(tmp_path, end_years, match):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    policies['nuclear_subsidies']['nuclear_subsidies'].update(end_years)
    with open(tmp_path.joinpath(state_policies.RUN_FILE), 'w') as f:
        yaml.safe_dump(policies, f)
    with pytest.raises(ValueError, match=match):
        state_policies.get_nuclear_subsidies(REPO_POLICY_DIR, tmp_path)


@pytest.mark.parametrize('name, text, error, match', [
    ('defaults.yaml', '', ValueError, 'defaults.yaml is empty'),
    ('defaults.yaml', '# only a comment\n', ValueError, 'defaults.yaml is empty'),
    ('defaults.yaml', '[]', TypeError, 'defaults.yaml must be a map of policies, not list'),
    ('defaults.yaml', 'rps_ces: null', ValueError, 'defaults.yaml: rps_ces cannot be null'),
    ('defaults.yaml', 'rps_ces: {acp_prices: null}', ValueError,
     'defaults.yaml: rps_ces:acp_prices cannot be null'),
    ('defaults.yaml', 'rps_ces: {GSw_StateRPS: null}', ValueError,
     'defaults.yaml: rps_ces:GSw_StateRPS cannot be null'),
    ('scenarios/a.yaml', 'rps_ces: 5', TypeError, 'a.yaml: rps_ces must be a map, not int'),
    ('scenarios/a.yaml', 'rps_ces: step_fill', TypeError,
     'a.yaml: rps_ces must be a map, not str'),
    ('scenarios/a.yaml', 'rps_ces: [GSw_StateRPS]', TypeError,
     'a.yaml: rps_ces must be a map, not list'),
    ('scenarios/a.yaml', 'rps_ces: null', ValueError, 'a.yaml: rps_ces cannot be null'),
    ('scenarios/a.yaml', 'rps_ces: {acp_prices: null}', ValueError,
     'a.yaml: rps_ces:acp_prices cannot be null'),
    ('scenarios/a.yaml', 'rps_ces: {GSw_StateRPS: null}', ValueError,
     'a.yaml: rps_ces:GSw_StateRPS cannot be null'),
])
def test_policy_file_shape_raises(policy_dir, name, text, error, match):
    policy_dir.joinpath(name).write_text(text)
    with pytest.raises(error, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('override, match', [
    ({'rps_ces': {'acp_prices': 5}}, 'a.yaml: rps_ces:acp_prices must be a map, not int'),
    ({'rps_ces': {'acp_prices': 'step_fill'}}, 'a.yaml: rps_ces:acp_prices must be a map, not str'),
    ({'tech_bans': {'techs_banned': ['Gas-CC']}},
     'a.yaml: tech_bans:techs_banned must be a map, not list'),
])
def test_parameter_set_to_non_map_raises(policy_dir, override, match):
    write_override(policy_dir, 'a', override)
    with pytest.raises(TypeError, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('text, name', [
    ('rps_ces:\n  acp_prices: {}\n', 'rps_ces:acp_prices'),
    ('tech_bans:\n  techs_banned:\n    st: {}\n', 'tech_bans:techs_banned:st'),
])
def test_empty_map_in_override_raises(policy_dir, text, name):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(text)
    with pytest.raises(ValueError, match=f'a.yaml: {name} is an empty map, which changes nothing'):
        state_policies.get_policies(policy_dir, 'a')


def test_mixed_year_map_in_override_raises(policy_dir):
    policy_dir.joinpath('scenarios', 'a.yaml').write_text(
        'rps_ces:\n  acp_prices:\n    MA: {2030: 45, default: 50}\n')
    match = r"a.yaml: rps_ces:acp_prices:MA mixes years with other keys: \['default'\]"
    with pytest.raises(ValueError, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('param', ['rps_fraction', 'ces_fraction'])
def test_missing_fraction_parameter_raises(policy_dir, param):
    defaults = yaml.safe_load(policy_dir.joinpath('defaults.yaml').read_text())
    del defaults['rps_ces'][param]
    policy_dir.joinpath('defaults.yaml').write_text(yaml.safe_dump(defaults, sort_keys=False))
    with pytest.raises(KeyError, match=f'defaults.yaml: rps_ces:{param} is missing'):
        state_policies.get_policies(policy_dir, 'default')


def test_missing_rectable_raises(policy_dir):
    defaults = yaml.safe_load(policy_dir.joinpath('defaults.yaml').read_text())
    del defaults['rps_ces']['rectable']
    policy_dir.joinpath('defaults.yaml').write_text(yaml.safe_dump(defaults, sort_keys=False))
    with pytest.raises(KeyError, match='defaults.yaml: rps_ces:rectable is missing'):
        state_policies.get_policies(policy_dir, 'default')


@pytest.mark.parametrize('key', ['non_us', 'groups', 'trade'])
def test_rectable_key_set_to_null_raises(policy_dir, key):
    # null deletes the key, but get_rectable needs all three
    write_override(policy_dir, 'a', {'rps_ces': {'rectable': {key: None}}})
    match = f'defaults.yaml \\+ a.yaml: rps_ces:rectable:{key} is missing'
    with pytest.raises(KeyError, match=match):
        state_policies.get_policies(policy_dir, 'a')


@pytest.mark.parametrize('rectable, error, match', [
    ({'non_us': 5}, TypeError, 'rectable:non_us must be a list of names'),
    ({'non_us': 'MEX'}, TypeError, 'rectable:non_us must be a list of names'),
    # Unquoted ON is read as true
    ({'non_us': ['MEX', True]}, TypeError, "rectable:non_us must be a list of names \\(quote"),
    ({'groups': ['QC']}, TypeError, 'rectable:groups must be a map, not list'),
    ({'groups': {'canada': 'QC'}}, TypeError, 'rectable:groups:canada must be a list of names'),
    ({'trade': ['CA']}, TypeError, 'rectable:trade must be a map, not list'),
    ({'trade': {'CA': ['CA']}}, TypeError, 'rectable:trade:CA must be a map like'),
    ({'trade': {'CA': 5}}, TypeError, 'rectable:trade:CA must be a map like'),
    ({'trade': {'CA': {'unbundled_only': ['CA']}}}, ValueError,
     r"rectable:trade has unknown kinds \{'CA': \['unbundled_only'\]\}"),
    ({'trade': {'CA': {'unbundeld': ['OR']}, 'OR': {'both': ['CA']}}}, ValueError,
     r"rectable:trade has unknown kinds \{'CA': \['unbundeld'\], 'OR': \['both'\]\}"),
    # Unknown kinds are reported before seller lists that aren't lists of names
    ({'trade': {'CA': {'unbundled': 'OR'}, 'OR': {'unbundeld': ['CA']}}}, ValueError,
     r"rectable:trade has unknown kinds \{'OR': \['unbundeld'\]\}"),
    ({'trade': {'CA': {'unbundled': 'NV'}}}, TypeError, 'rectable:trade:CA:unbundled must be'),
    ({'trade': {'CA': {'unbundled': {'NV': 1}}}}, TypeError, 'rectable:trade:CA:unbundled must'),
    ({'trade': {'MN': {'unbundled': [True]}}}, TypeError, 'rectable:trade:MN:unbundled must be'),
])
def test_rectable_wrong_shape_raises(policy_dir, rectable, error, match):
    defaults = yaml.safe_load(policy_dir.joinpath('defaults.yaml').read_text())
    defaults['rps_ces']['rectable'].update(rectable)
    policy_dir.joinpath('defaults.yaml').write_text(yaml.safe_dump(defaults, sort_keys=False))
    with pytest.raises(error, match=f'defaults.yaml: rps_ces:{match}'):
        state_policies.get_policies(policy_dir, 'default')


def test_mixed_year_map_in_defaults_raises(policy_dir):
    defaults = yaml.safe_load(policy_dir.joinpath('defaults.yaml').read_text())
    defaults['rps_ces']['acp_prices']['MA'] = {2030: 45, 'CA': 50}
    policy_dir.joinpath('defaults.yaml').write_text(yaml.safe_dump(defaults, sort_keys=False))
    with pytest.raises(ValueError, match='defaults.yaml: rps_ces:acp_prices:MA mixes years'):
        state_policies.get_policies(policy_dir, 'default')


def test_bool_keys_are_not_years():
    assert state_policies.is_trajectory({2025: 30, 2030: 40})
    assert not state_policies.is_trajectory(yaml.safe_load('{yes: 1, no: 0}'))
    # A map of only bool keys isn't mixed; one with a bool and a year is
    state_policies.check_year_maps({'a': {True: 1, False: 0}}, 'a.yaml')
    with pytest.raises(ValueError, match=r"a.yaml: a mixes years with other keys: \['True'\]"):
        state_policies.check_year_maps({'a': {True: 1, 2030: 5}}, 'a.yaml')


def test_forced_retirements_override_replaces_state(policy_dir):
    # A {year: [techs]} map is a trajectory, so an override replaces the state's whole map
    base = {'forced_retirements': {'enabled': True, 'forced_retirements': {
        'VA': {2024: ['coal-new'], 2028: ['biopower']}}}}
    override = {'forced_retirements': {'forced_retirements': {'VA': {2030: ['coal-new']}}}}
    merged = state_policies.merge_policies(base, override, 'test')
    assert merged['forced_retirements']['forced_retirements']['VA'] == {2030: ['coal-new']}


@pytest.mark.parametrize('override, match', [
    ({'NX': {2030: 100}}, 'unknown states'),
    ({'CT': {2030: -1}}, 'negative MW'),
])
def test_invalid_offshore_req_entries_raise(fraction_dirs, override, match):
    with pytest.raises(ValueError, match=match):
        get_wide(*fraction_dirs, 'offshore_wind_mandates', 'offshore_req', override)


def test_offshore_req_with_no_states_raises(fraction_dirs):
    policies = state_policies.get_policies(REPO_POLICY_DIR)
    states = policies['offshore_wind_mandates']['offshore_req']
    override = {st: None for st in states if st != 'fill_missing_values'}
    with pytest.raises(ValueError, match='lists no states'):
        get_wide(*fraction_dirs, 'offshore_wind_mandates', 'offshore_req', override)


def test_decreasing_offshore_req_warns(fraction_dirs):
    with pytest.warns(UserWarning, match='offshore_req:CT decreases'):
        get_wide(*fraction_dirs, 'offshore_wind_mandates', 'offshore_req',
                 {'CT': {2030: 1000, 2035: 500}})


def test_offshore_req_zero_before_first_year(tmp_path):
    state_policies.write_run_policies(REPO_POLICY_DIR, 'default', tmp_path)
    df = state_policies.get_offshore_req(REPO_POLICY_DIR, tmp_path).set_index('st')
    first = min(state_policies.read_run_policies(tmp_path)
                ['offshore_wind_mandates']['offshore_req']['CA'])
    assert (df.loc['CA', [c for c in df.columns if int(c) < first]] == 0).all()
    assert df.loc['CA', str(first)] > 0


def test_fraction_step_fill(fraction_dirs):
    rps, ces = get_fractions(*fraction_dirs, {'rps_ces': {
        'rps_fraction': {
            'fill_missing_values': 'step_fill', 'NY': {'rps_all': {2025: 0.49, 2030: 0.7}}},
        'ces_fraction': {'fill_missing_values': 'step_fill', 'VA': {2030: 0.5, 2045: 1}},
    }})
    assert rps.loc[(2029, 'NY'), 'rps_all'] == 0.49 and rps.loc[(2030, 'NY'), 'rps_all'] == 0.7
    assert ces.loc[(2044, 'VA'), 'Value'] == 0.5 and ces.loc[(2045, 'VA'), 'Value'] == 1


def test_storage_linear_interpolation(fraction_dirs):
    default = get_storage(*fraction_dirs)
    storage = get_storage(*fraction_dirs, {'fill_missing_values': 'linear_interpolation'})
    # CA lists 2020: 1325 and 2028: 2325
    assert default[('CA', 2024)] == 1325 and storage[('CA', 2024)] == pytest.approx(1825)
    assert ('CA', 2018) not in storage.index and storage[('CA', 2050)] == 2325


@pytest.mark.parametrize('policy, param, entries, st, year, expected', [
    ('rps_ces', 'acp_prices', {}, 'MA', 2014, 57.5),
    ('rps_ces', 'unbundled_limit_rps', {'CA': {2010: 0.1, 2020: 0.3}}, 'CA', 2015, 0.2),
    ('offshore_wind_mandates', 'offshore_req', {}, 'CT', 2028, 784),
])
def test_linear_interpolation_of_step_filled_defaults(
    fraction_dirs, policy, param, entries, st, year, expected,
):
    policy_dir, inputs_case = fraction_dirs
    write_override(policy_dir, 'a', {
        policy: {param: {'fill_missing_values': 'linear_interpolation', **entries}}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    df = state_policies.INPUT_BUILDERS[param](policy_dir, inputs_case).set_index('st')
    assert df.loc[st, str(year)] == pytest.approx(expected)


@pytest.mark.parametrize('value, match', [
    ('linear', "acp_prices:fill_missing_values = 'linear' but must be one of"),
    (None, 'acp_prices:fill_missing_values is missing; set it to one of'),
])
def test_invalid_fill_methods_raise(fraction_dirs, value, match):
    policy_dir, _ = fraction_dirs
    write_override(policy_dir, 'a', {'rps_ces': {'acp_prices': {'fill_missing_values': value}}})
    with pytest.raises(ValueError, match=match):
        state_policies.get_policies(policy_dir, 'a')


def test_repo_example_rps_ces_fractions(tmp_path):
    state_policies.write_run_policies(REPO_POLICY_DIR, 'example_rps_ces_fractions', tmp_path)
    rps = state_policies.get_rps_fraction(REPO_POLICY_DIR, tmp_path).set_index(['t', 'st'])
    with warnings.catch_warnings():
        # VA's CES is below its RPS_All in some years
        warnings.simplefilter('ignore')
        ces = state_policies.get_ces_fraction(REPO_POLICY_DIR, tmp_path).set_index(['*t', 'st'])
    # NY's RPS is interpolated; VA's CES is held until the next listed year
    assert rps.loc[(2035, 'NY'), 'rps_all'] == pytest.approx(0.8)
    assert ces.loc[(2044, 'VA'), 'Value'] == 0.5 and ces.loc[(2045, 'VA'), 'Value'] == 1


def test_requirements_follow_run_fractions(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    for param, year_col in [('rps_fraction', 't'), ('ces_fraction', '*t')]:
        df = pd.read_csv(policy_dir.joinpath(f'{param}.csv'))
        df.loc[df[year_col] <= 2045].to_csv(policy_dir.joinpath(f'{param}_2045.csv'), index=False)
    write_override(policy_dir, 'a', {'rps_ces': {
        'rps_fraction': {'default_file': 'rps_fraction_2045.csv', 'AL': {'rps_solar': {2030: 0.1}}},
        'ces_fraction': {'default_file': 'ces_fraction_2045.csv'},
    }})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    acp_prices = state_policies.get_acp_prices(policy_dir, inputs_case).set_index('st')
    # AL has a requirement only from the override, so it gets the default price
    assert acp_prices.loc['AL'].eq(200).all()
    # Years end with the run's fractions, not the repo CSVs
    assert acp_prices.columns[-1] == '2045'
    storage = state_policies.get_storage_mandates(policy_dir, inputs_case)
    assert storage['t'].max() == 2045


def test_requirement_years_with_rps_ces_disabled(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    write_override(policy_dir, 'a', {
        'rps_ces': {'GSw_StateRPS': 0}, 'offshore_wind_mandates': {'GSw_OfsWindMandate': 0}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    assert state_policies.get_rps_fraction(policy_dir, inputs_case).empty
    # Storage mandates don't depend on GSw_StateRPS
    storage = state_policies.get_storage_mandates(policy_dir, inputs_case)
    assert not storage.empty and storage['t'].max() == 2050


def test_stale_acp_prices_are_dropped_with_a_warning(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    state_policies.write_run_policies(policy_dir, 'default', inputs_case)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        default = state_policies.get_acp_prices(policy_dir, inputs_case).set_index('st')
    assert 'CA' in default.index
    # A default_file without CA leaves its listed price with no requirement
    df = pd.read_csv(policy_dir.joinpath('rps_fraction.csv'))
    df.loc[df['st'] != 'CA'].to_csv(policy_dir.joinpath('rps_no_ca.csv'), index=False)
    df = pd.read_csv(policy_dir.joinpath('ces_fraction.csv'))
    df.loc[df['st'] != 'CA'].to_csv(policy_dir.joinpath('ces_no_ca.csv'), index=False)
    write_override(policy_dir, 'a', {'rps_ces': {
        'rps_fraction': {'default_file': 'rps_no_ca.csv'},
        'ces_fraction': {'default_file': 'ces_no_ca.csv'},
    }})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    with pytest.warns(UserWarning, match=r"no RPS or CES, which are dropped: \['CA'\]"):
        acp_prices = state_policies.get_acp_prices(policy_dir, inputs_case).set_index('st')
    pd.testing.assert_frame_equal(acp_prices, default.drop(index='CA'))


@pytest.mark.parametrize('default, expected', [
    # One style for every category; RI and VT keep busbar for the keys they list
    ('generation', {('AL', 'RPS_All'): 2, ('AL', 'CES'): 2, ('RI', 'RPS_All'): 1, ('RI', 'RPS_Wind'): 1}),
    # A map changes only its keys; carve-outs follow RPS_All, and bundled categories are not written
    ({'RPS_All': 'generation'}, {
        ('AL', 'RPS_All'): 2, ('AL', 'RPS_Wind'): 2, ('AL', 'RPS_Solar'): 2, ('AL', 'CES'): None,
        ('AL', 'RPS_Bundled'): None, ('RI', 'CES'): 1}),
])
def test_recstyle_default_applies_to_every_state(fraction_dirs, default, expected):
    policy_dir, inputs_case = fraction_dirs
    shutil.copytree(REPO_POLICY_DIR.parent.joinpath('sets'), policy_dir.parent.joinpath('sets'))
    write_override(policy_dir, 'a', {'rps_ces': {'recstyle': {'default': default}}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    recstyle = state_policies.get_recstyle(policy_dir, inputs_case).set_index(['*st', 'RPSCat'])['style']
    for key, style in expected.items():
        # end_use is left out of the file
        assert recstyle.get(key) == style, key


@pytest.mark.parametrize('default', [True, {'CES': True}])
def test_acp_disallowed_default_applies_to_every_state(fraction_dirs, default):
    policy_dir, inputs_case = fraction_dirs
    shutil.copytree(REPO_POLICY_DIR.parent.joinpath('sets'), policy_dir.parent.joinpath('sets'))
    write_override(policy_dir, 'a', {'rps_ces': {'acp_disallowed': {'default': default}}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    df = state_policies.get_acp_disallowed(policy_dir, inputs_case)
    rows = set(zip(df['st'], df['RPSCat']))
    us_states = pd.read_csv(REPO_POLICY_DIR.parent.joinpath('zones', 'state_groups.csv'))['st']
    categories = {'CES'} if isinstance(default, dict) else {
        'RPS_All', 'RPS_Wind', 'RPS_Solar', 'CES'}
    # NY lists RPS_All: false in the defaults
    assert rows == {(st, c) for st in us_states for c in categories} - {('NY', 'RPS_All')}
    assert not df.duplicated(['st', 'RPSCat']).any()


def test_acp_disallowed_rps_all_leaves_carveouts_allowed(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    shutil.copytree(REPO_POLICY_DIR.parent.joinpath('sets'), policy_dir.parent.joinpath('sets'))
    write_override(policy_dir, 'a', {'rps_ces': {'acp_disallowed': {
        'default': {'RPS_All': True}, 'NY': {'RPS_All': True}}}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    df = state_policies.get_acp_disallowed(policy_dir, inputs_case)
    assert set(df['RPSCat']) == {'RPS_All', 'CES'}
    assert set(df.loc[df['RPSCat'] == 'CES', 'st']) == {'NY'}


def test_acp_disallowed_listed_state_replaces_default(fraction_dirs):
    policy_dir, inputs_case = fraction_dirs
    shutil.copytree(REPO_POLICY_DIR.parent.joinpath('sets'), policy_dir.parent.joinpath('sets'))
    write_override(policy_dir, 'a', {'rps_ces': {'acp_disallowed': {
        'default': True, 'NY': {'CES': False}, 'MA': False, 'CT': {'RPS_All': False}}}})
    state_policies.write_run_policies(policy_dir, 'a', inputs_case)
    df = state_policies.get_acp_disallowed(policy_dir, inputs_case)
    rows = set(zip(df['st'], df['RPSCat']))
    # NY: RPS_All false from the defaults and CES false from the override; the carve-outs
    # follow the default. MA: false for every key.
    assert {r for r in rows if r[0] == 'NY'} == {('NY', 'RPS_Wind'), ('NY', 'RPS_Solar')}
    assert not any(st == 'MA' for st, _ in rows)
    # CT: RPS_All allowed; the carve-outs and CES follow the default
    assert {r for r in rows if r[0] == 'CT'} == {
        ('CT', 'RPS_Wind'), ('CT', 'RPS_Solar'), ('CT', 'CES')}
    assert not any(c in state_policies.ACP_UNWRITTEN for _, c in rows)
