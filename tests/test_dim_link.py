from pathlib import Path

import pandas as pd
import pytest
import yaml

from reeds.dim import export, ingest, launch

REGIONS = ['AA', 'BB']


def write_yaml(path: Path, content: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w') as f:
        yaml.safe_dump(content, f, sort_keys=False)
    return path


def joined_template() -> dict:
    return {
        'model_year': 2030,
        'credit_hours': 'rep_stress',
        'name': 'TEST',
        'days_from': 'AA',
        'drop_ties': [],
        'border_trade': {
            'series': 'trade/export_series_mw.csv',
            'bus_shares': 'trade/export_bus_shares.csv',
        },
        'parts': {'AA': {'system': 'systems/aa_v1'}, 'BB': {'system': 'systems/bb_v1'}},
    }


def single_template() -> dict:
    return {
        'system': 'systems/aa_v1',
        'model_year': 2030,
        'credit_hours': 'rep_stress',
        'scope': {'level': 'zone'},
    }


def joined_link_content() -> dict:
    return {
        'dim_repo': 'dim_repo',
        'conda_env': 'dim',
        'runner': 'run_county_steps.py',
        'runner_args': ['--transmission', 'on'],
        'config_template': 'template.yaml',
        'run_folder_glob': 'runs/TEST/{year}/county_steps_tx_on/*',
        'neighbour_trade': 'border_trade_in_template',
        'trade_script_args': {'county-shapes': 'shapes.zip'},
        'reeds_zones': list(REGIONS),
        'case_zones': [list(REGIONS)],
        'tech_names': 'tech_names.csv',
    }


def single_link_content() -> dict:
    return {
        'dim_repo': 'dim_repo',
        'conda_env': 'dim',
        'runner': 'run_county_steps.py',
        'runner_args': ['--transmission', 'on'],
        'config_template': 'template.yaml',
        'run_folder_glob': 'runs/AA/{year}/county_steps_tx_on/*',
        'trade_script': 'input_processing/reeds_neighbour_trade.py',
        'trade_script_args': {
            'system': 'systems/aa_v1',
            'county-shapes': 'shapes.zip',
            'county-zones': 'county2zone.csv',
        },
        'zone_trade_script_args': {'AA': {'dc-neighbours': 'none'}},
        'reeds_zones': ['AA'],
        'tech_names': 'tech_names.csv',
    }


@pytest.fixture
def link_dir(tmp_path: Path) -> Path:
    folder = Path(tmp_path, 'links')
    Path(folder, 'dim_repo').mkdir(parents=True)
    Path(folder, 'systems', 'aa_v1').mkdir(parents=True)
    Path(folder, 'systems', 'bb_v1').mkdir(parents=True)
    Path(folder, 'trade').mkdir()
    for name in ['shapes.zip', 'tech_names.csv', 'county2zone.csv']:
        Path(folder, name).write_text('')
    Path(folder, 'trade', 'export_series_mw.csv').write_text('')
    Path(folder, 'trade', 'export_bus_shares.csv').write_text('')
    return folder


@pytest.fixture
def reeds_export_dir(tmp_path: Path) -> Path:
    folder = Path(tmp_path, 'handoff', '2030i0')
    folder.mkdir(parents=True)
    for name in [
        export.ZONE_LOAD_FILE,
        export.PRM_FILE,
        export.STRESS_AVAILABILITY_FILE,
        export.ENERGY_PRICE_FILE,
        export.CAPACITY_PRICE_FILE,
        export.HYDROGEN_PRICE_FILE,
    ]:
        Path(folder, name).write_text('')
    return folder


def read_joined_link(link_dir: Path, template: dict, link_content: dict) -> dict:
    write_yaml(Path(link_dir, 'template.yaml'), template)
    return launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), link_content))


def write_joined(link: dict, tmp_path: Path, reeds_export_dir: Path, previous_run, trade_dir=None):
    return launch.write_config(
        link,
        Path(tmp_path, 'case'),
        'case_2030i0_AA-BB',
        2030,
        list(REGIONS),
        trade_dir,
        previous_run,
        Path(reeds_export_dir, export.HYDROGEN_PRICE_FILE),
        reeds_export_dir,
    )


def test_joined_link_file_is_read(link_dir):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    assert link['neighbour_trade'] == 'border_trade_in_template'
    assert 'trade_script' not in link
    assert link['trade_script_args'] == {
        'county-shapes': Path(link_dir, 'shapes.zip').resolve().as_posix()
    }
    assert launch.cases_of(link) == [REGIONS]


def test_single_link_file_defaults_to_trade_script(link_dir):
    write_yaml(Path(link_dir, 'template.yaml'), single_template())
    link = launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), single_link_content()))
    assert link['neighbour_trade'] == 'reeds_trade_script'
    assert link['trade_script_args']['system'] == Path(link_dir, 'systems', 'aa_v1').as_posix()


def test_unknown_neighbour_trade_is_refused(link_dir):
    content = joined_link_content()
    content['neighbour_trade'] = 'something_else'
    with pytest.raises(ValueError, match='neighbour_trade'):
        read_joined_link(link_dir, joined_template(), content)


@pytest.mark.parametrize('key', ['trade_script', 'zone_trade_script_args'])
def test_border_trade_link_refuses_trade_script_keys(link_dir, key):
    content = joined_link_content()
    content[key] = single_link_content()[key]
    with pytest.raises(KeyError, match='the trade script is not run'):
        read_joined_link(link_dir, joined_template(), content)


def test_border_trade_link_refuses_unused_trade_script_args(link_dir):
    content = joined_link_content()
    content['trade_script_args']['system'] = 'systems/aa_v1'
    with pytest.raises(KeyError, match='only .* is used'):
        read_joined_link(link_dir, joined_template(), content)


def test_border_trade_link_needs_county_shapes(link_dir):
    content = joined_link_content()
    content['trade_script_args'] = {}
    with pytest.raises(KeyError, match='trade_script_args has no county-shapes'):
        read_joined_link(link_dir, joined_template(), content)


def test_trade_script_link_needs_system(link_dir):
    content = single_link_content()
    del content['trade_script_args']['system']
    write_yaml(Path(link_dir, 'template.yaml'), single_template())
    with pytest.raises(KeyError, match='trade_script_args has no system'):
        launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), content))


def test_trade_script_link_needs_trade_script_keys(link_dir):
    content = single_link_content()
    del content['trade_script']
    del content['zone_trade_script_args']
    write_yaml(Path(link_dir, 'template.yaml'), single_template())
    with pytest.raises(KeyError, match='missing keys'):
        launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), content))


def test_joined_template_without_border_trade_is_refused(link_dir):
    template = joined_template()
    del template['border_trade']
    with pytest.raises(KeyError, match="no 'border_trade' entry"):
        read_joined_link(link_dir, template, joined_link_content())


def test_joined_template_with_trade_script_is_refused(link_dir):
    content = single_link_content()
    content['reeds_zones'] = list(REGIONS)
    content['zone_trade_script_args'] = {region: {} for region in REGIONS}
    write_yaml(Path(link_dir, 'template.yaml'), joined_template())
    with pytest.raises(KeyError, match='not built for joined cases'):
        launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), content))


def test_single_template_with_border_trade_link_is_refused(link_dir):
    with pytest.raises(KeyError, match='not a joined case'):
        read_joined_link(link_dir, single_template(), joined_link_content())


def test_single_template_with_border_trade_entry_is_refused(link_dir):
    template = single_template()
    template['border_trade'] = joined_template()['border_trade']
    write_yaml(Path(link_dir, 'template.yaml'), template)
    with pytest.raises(KeyError, match='sets border_trade'):
        launch.read_link_file(write_yaml(Path(link_dir, 'link.yaml'), single_link_content()))


def test_joined_template_paths_are_checked_when_the_link_is_read(link_dir):
    template = joined_template()
    template['border_trade']['series'] = 'trade/REPLACE_ME/export_series_mw.csv'
    with pytest.raises(FileNotFoundError, match='border_trade series'):
        read_joined_link(link_dir, template, joined_link_content())
    template = joined_template()
    template['parts']['BB']['system'] = 'systems/bb_v2'
    with pytest.raises(FileNotFoundError, match='parts BB system'):
        read_joined_link(link_dir, template, joined_link_content())


def test_joined_config_is_written(link_dir, tmp_path, reeds_export_dir):
    template = joined_template()
    link = read_joined_link(link_dir, template, joined_link_content())
    config_path = write_joined(link, tmp_path, reeds_export_dir, None)
    assert config_path == Path(link['dim_repo'], 'configs', 'reeds_link', 'case_2030i0_AA-BB.yaml')
    with open(config_path) as f:
        written = yaml.safe_load(f)

    expected = joined_template()
    expected['parts'] = {
        'AA': {'system': Path(link_dir, 'systems', 'aa_v1').resolve().as_posix()},
        'BB': {'system': Path(link_dir, 'systems', 'bb_v1').resolve().as_posix()},
    }
    expected['border_trade'] = {
        'series': Path(link_dir, 'trade', 'export_series_mw.csv').resolve().as_posix(),
        'bus_shares': Path(link_dir, 'trade', 'export_bus_shares.csv').resolve().as_posix(),
    }
    expected['hydrogen_price'] = str(Path(reeds_export_dir, export.HYDROGEN_PRICE_FILE))
    expected['reeds_handoff'] = {
        'periods': str(reeds_export_dir.resolve()),
        'zone_load': str(Path(reeds_export_dir, export.ZONE_LOAD_FILE).resolve()),
        'prm': str(Path(reeds_export_dir, export.PRM_FILE).resolve()),
        'stress_availability': str(
            Path(reeds_export_dir, export.STRESS_AVAILABILITY_FILE).resolve()
        ),
        'energy_price': str(Path(reeds_export_dir, export.ENERGY_PRICE_FILE).resolve()),
        'capacity_price': str(Path(reeds_export_dir, export.CAPACITY_PRICE_FILE).resolve()),
    }
    expected['figures'] = {'county_shapes': Path(link_dir, 'shapes.zip').resolve().as_posix()}
    assert written == expected
    assert 'scope' not in written
    assert 'previous_run' not in written
    assert 'system' not in written


def test_joined_config_sets_the_model_year(link_dir, tmp_path, reeds_export_dir):
    template = joined_template()
    template['model_year'] = 2026
    link = read_joined_link(link_dir, template, joined_link_content())
    with open(write_joined(link, tmp_path, reeds_export_dir, None)) as f:
        assert yaml.safe_load(f)['model_year'] == 2030


@pytest.mark.parametrize(
    'key, value',
    [
        ('previous_run', 'runs/earlier'),
        ('hydrogen_price', 'hydrogen_price.csv'),
        ('reeds_handoff', {'periods': 'somewhere'}),
        ('figures', {'county_shapes': 'shapes.zip'}),
    ],
)
def test_joined_template_refuses_keys_the_link_sets(
    link_dir, tmp_path, reeds_export_dir, key, value
):
    template = joined_template()
    template[key] = value
    link = read_joined_link(link_dir, template, joined_link_content())
    with pytest.raises(KeyError, match=f'sets {key}; the link sets it'):
        write_joined(link, tmp_path, reeds_export_dir, None)


@pytest.mark.parametrize('key', ['scope', 'footprint_trade'])
def test_joined_template_refuses_other_trade_entries(link_dir, tmp_path, reeds_export_dir, key):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    template = joined_template()
    template[key] = {'level': 'zone'}
    write_yaml(Path(link_dir, 'template.yaml'), template)
    with pytest.raises(KeyError, match=f'sets {key}'):
        write_joined(link, tmp_path, reeds_export_dir, None)


def test_joined_template_refuses_a_part_scope(link_dir):
    template = joined_template()
    template['parts']['AA']['scope'] = {'level': 'zone', 'members': ['AA']}
    with pytest.raises(KeyError, match='parts AA has keys'):
        read_joined_link(link_dir, template, joined_link_content())


def test_joined_config_refuses_a_previous_run(link_dir, tmp_path, reeds_export_dir):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    previous_run = Path(tmp_path, 'earlier_run')
    previous_run.mkdir()
    with pytest.raises(NotImplementedError, match='one linked year'):
        write_joined(link, tmp_path, reeds_export_dir, previous_run)
    assert not Path(link['dim_repo'], 'configs').exists()


def test_joined_config_refuses_a_trade_folder(link_dir, tmp_path, reeds_export_dir):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    with pytest.raises(ValueError, match='neighbour trade folder'):
        write_joined(link, tmp_path, reeds_export_dir, None, Path(tmp_path, 'trade'))


def test_joined_config_needs_the_handoff_files(link_dir, tmp_path, reeds_export_dir):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    Path(reeds_export_dir, export.PRM_FILE).unlink()
    with pytest.raises(FileNotFoundError, match=export.PRM_FILE):
        write_joined(link, tmp_path, reeds_export_dir, None)


def test_run_case_skips_the_trade_script_for_border_trade(
    link_dir, tmp_path, reeds_export_dir, monkeypatch
):
    link = read_joined_link(link_dir, joined_template(), joined_link_content())
    casepath = Path(tmp_path, 'case')
    Path(casepath, 'inputs_case').mkdir(parents=True)
    hydrogen_dir = export.export_dir(casepath, 2030, 0)
    hydrogen_dir.mkdir(parents=True)
    Path(hydrogen_dir, export.HYDROGEN_PRICE_FILE).write_text('')
    commands = []

    def record_runner(link, arguments, log_path):
        commands.append(arguments)
        run_folder = Path(link['dim_repo'], 'runs', 'TEST', '2030', 'county_steps_tx_on', 'stamp')
        run_folder.mkdir(parents=True)
        Path(run_folder, Path(arguments[2]).name).write_text('')

    monkeypatch.setattr(launch, 'run_in_dim_env', record_runner)
    dim_runs = launch.main(link, casepath, reeds_export_dir, 'case_2030i0', 2030)

    assert len(commands) == 1
    assert commands[0] == [
        'run_county_steps.py',
        '--config',
        'configs/reeds_link/case_2030i0_AA-BB.yaml',
        '--transmission',
        'on',
    ]
    assert sorted(dim_runs) == REGIONS
    assert dim_runs['AA'] == dim_runs['BB']


def write_system(system_dir: Path, buses: dict[str, str], unit_zones: dict[str, str]) -> None:
    system_dir.mkdir(parents=True)
    pd.DataFrame({'bus': list(buses), 'unit': list(buses.values())}).to_csv(
        Path(system_dir, 'buses.csv'), index=False
    )
    pd.DataFrame({'unit': list(unit_zones), 'zone': list(unit_zones.values())}).to_csv(
        Path(system_dir, 'hierarchy.csv'), index=False
    )


def test_bus_zones_of_a_single_system_run(tmp_path):
    write_system(
        Path(tmp_path, 'inputs_case', 'system'),
        {'b1': '001', 'b2': '002'},
        {'001': 'AA', '002': 'AA2'},
    )
    bus_zones = ingest.read_bus_zones(tmp_path)
    assert bus_zones.to_dict() == {'b1': 'AA', 'b2': 'AA2'}


def test_bus_zones_of_a_joined_run(tmp_path):
    write_system(
        Path(tmp_path, 'parts', 'AA', 'inputs_case', 'system'), {'b1': '001'}, {'001': 'AA'}
    )
    write_system(
        Path(tmp_path, 'parts', 'BB', 'inputs_case', 'system'),
        {'b1': '001', 'b2': '002'},
        {'001': 'BB', '002': 'BB'},
    )
    bus_zones = ingest.read_bus_zones(tmp_path)
    assert bus_zones.to_dict() == {'AA_b1': 'AA', 'BB_b1': 'BB', 'BB_b2': 'BB'}

    fleet = pd.DataFrame(
        {
            'tech': ['gas-cc', 'gas-cc', 'gas-cc'],
            'bus': ['AA_b1', 'BB_b1', 'BB_b2'],
            'status': ['kept', 'built', 'kept'],
            'mw': [10.0, 20.0, 30.0],
            'mwh': [0.0, 0.0, 0.0],
        }
    )
    totals = ingest.fleet_in_service_by_group_and_zone(
        fleet, pd.Series({'gas-cc': 'gas'}), bus_zones, REGIONS, 'BB'
    )
    assert totals.to_dict('records') == [{'tg': 'gas', 'r': 'BB', 'mw': 50.0, 'mwh': 0.0}]


def test_bus_zones_refuses_both_layouts(tmp_path):
    write_system(Path(tmp_path, 'inputs_case', 'system'), {'b1': '001'}, {'001': 'AA'})
    write_system(
        Path(tmp_path, 'parts', 'AA', 'inputs_case', 'system'), {'b1': '001'}, {'001': 'AA'}
    )
    with pytest.raises(ValueError, match='has both'):
        ingest.read_bus_zones(tmp_path)


def test_bus_zones_refuses_neither_layout(tmp_path):
    with pytest.raises(FileNotFoundError, match='has neither'):
        ingest.read_bus_zones(tmp_path)


def test_bus_zones_refuses_empty_parts(tmp_path):
    Path(tmp_path, 'parts').mkdir()
    with pytest.raises(FileNotFoundError, match='no part folders'):
        ingest.read_bus_zones(tmp_path)


def test_bus_zones_refuses_a_part_without_a_system(tmp_path):
    Path(tmp_path, 'parts', 'AA').mkdir(parents=True)
    with pytest.raises(FileNotFoundError):
        ingest.read_bus_zones(tmp_path)


def test_bus_zones_refuses_a_bus_without_a_zone(tmp_path):
    write_system(
        Path(tmp_path, 'parts', 'AA', 'inputs_case', 'system'), {'b1': '009'}, {'001': 'AA'}
    )
    with pytest.raises(ValueError, match='no zone'):
        ingest.read_bus_zones(tmp_path)
