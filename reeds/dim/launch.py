import os
import re
import subprocess
from pathlib import Path

import pandas as pd
import yaml

from reeds.dim.export import (
    CAPACITY_PRICE_FILE,
    ENERGY_PRICE_FILE,
    HYDROGEN_PRICE_FILE,
    PRM_FILE,
    STRESS_AVAILABILITY_FILE,
    ZONE_LOAD_FILE,
    export_dir,
)
from reeds.dim.ingest import DIM_RUNS_FILE

LINK_KEYS = [
    'dim_repo',
    'conda_env',
    'runner',
    'runner_args',
    'config_template',
    'run_folder_glob',
    'trade_script',
    'trade_script_args',
    'zone_trade_script_args',
    'reeds_zones',
    'tech_names',
]
OPTIONAL_LINK_KEYS = ['case_zones']
LIST_TRADE_ARGS = [
    'dc-neighbours',
    'canada-landing',
    'no-trade-border-counties',
    'no-trade-neighbours',
]
NO_VALUE = 'none'
LOG_TAIL_LINES = 60
PATH_LINK_KEYS = ['dim_repo', 'config_template', 'tech_names']
PATH_TRADE_ARGS = ['system', 'county-shapes', 'county-zones']


def absolute_path(value: str, base_dir: Path, described_as: str) -> str:
    path = Path(value)
    if not path.is_absolute():
        path = Path(base_dir, path)
    path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(f'{described_as} is {value}, which gives {path}; it does not exist')
    return path.as_posix()


def read_link_file(path: Path) -> dict:
    with open(path) as f:
        link = yaml.safe_load(f)
    missing = [key for key in LINK_KEYS if key not in link]
    if missing:
        raise KeyError(f'{path} is missing keys {missing}')
    unknown = [key for key in link if key not in LINK_KEYS + OPTIONAL_LINK_KEYS]
    if unknown:
        raise KeyError(f'{path} has unknown keys {unknown}')
    if 'zone' in link['trade_script_args']:
        raise KeyError(
            f'{path} sets zone in trade_script_args; the link runs the trade script once for '
            'each DIM case'
        )
    if 'case_zones' in link:
        listed = [zone for case in link['case_zones'] for zone in case]
        if sorted(listed) != sorted(link['reeds_zones']) or [] in link['case_zones']:
            raise KeyError(
                f"{path}: case_zones must place each zone of reeds_zones {link['reeds_zones']} "
                f"in exactly one case, got {link['case_zones']}"
            )
    if sorted(link['zone_trade_script_args']) != sorted(link['reeds_zones']):
        raise KeyError(
            f"{path}: zone_trade_script_args must have one entry for each zone of reeds_zones "
            f"{link['reeds_zones']}, got {sorted(link['zone_trade_script_args'])}"
        )
    for zone, zone_arguments in link['zone_trade_script_args'].items():
        repeated = sorted(set(zone_arguments) & set(link['trade_script_args']))
        if repeated:
            raise KeyError(
                f'{path}: zone_trade_script_args for {zone} repeats the trade_script_args {repeated}'
            )
    link_dir = Path(path).resolve().parent
    for key in PATH_LINK_KEYS:
        link[key] = absolute_path(link[key], link_dir, f'{path}: {key}')
    for name in PATH_TRADE_ARGS:
        if name not in link['trade_script_args']:
            raise KeyError(f'{path}: trade_script_args has no {name}')
        link['trade_script_args'][name] = absolute_path(
            link['trade_script_args'][name], link_dir, f'{path}: trade_script_args {name}'
        )
    return link


def run_in_dim_env(link: dict, arguments: list[str], log_path: Path) -> None:
    conda = os.environ['CONDA_EXE']
    command = [conda, 'run', '-n', link['conda_env'], '--no-capture-output', 'python'] + arguments
    print('DIM link: ' + ' '.join(command), flush=True)
    print(f'DIM link: the output of this command is written to {log_path}', flush=True)
    with open(log_path, 'a') as log:
        log.write('DIM link: ' + ' '.join(command) + '\n')
        log.flush()
        result = subprocess.run(
            command,
            cwd=link['dim_repo'],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, 'PYTHONUNBUFFERED': '1'},
        )
    if result.returncode:
        with open(log_path) as log:
            last_lines = log.readlines()[-LOG_TAIL_LINES:]
        raise RuntimeError(
            f'{arguments[0]} failed with return code {result.returncode}; the full output is in '
            f'{log_path} and its last {LOG_TAIL_LINES} lines are:\n' + ''.join(last_lines)
        )


def cases_of(link: dict) -> list[list[str]]:
    if 'case_zones' in link:
        return [list(case) for case in link['case_zones']]
    return [[zone] for zone in link['reeds_zones']]


def case_name(zones: list[str]) -> str:
    return '-'.join(zones)


def case_log_path(reeds_export_dir: Path, zones: list[str]) -> Path:
    return Path(reeds_export_dir, f'dim_{case_name(zones)}.log').resolve()


def case_trade_script_args(link: dict, zones: list[str]) -> dict[str, str]:
    names = []
    for zone in zones:
        for name in link['zone_trade_script_args'][zone]:
            if name not in names:
                names.append(name)
    combined = {}
    for name in names:
        values = []
        for zone in zones:
            zone_arguments = link['zone_trade_script_args'][zone]
            if name in zone_arguments and str(zone_arguments[name]) != NO_VALUE:
                values.append(str(zone_arguments[name]))
        if name in LIST_TRADE_ARGS:
            combined[name] = ','.join(values) if values else NO_VALUE
        elif len(set(values)) == 1:
            combined[name] = values[0]
        else:
            raise KeyError(
                f'zone_trade_script_args {name} is not a list option, so the zones {zones} of one '
                f'DIM case must give it the same value, got {values}'
            )
    return combined


def write_neighbour_trade(link: dict, reeds_export_dir: Path, t: int, zones: list[str]) -> Path:
    trade_dir = Path(reeds_export_dir, f'neighbour_trade_{case_name(zones)}')
    arguments = [link['trade_script'], '--year', str(t), '--reeds-run', str(reeds_export_dir)]
    arguments += ['--zone', ','.join(zones)]
    for name, value in link['trade_script_args'].items():
        arguments += [f'--{name}', str(value)]
    for name, value in case_trade_script_args(link, zones).items():
        arguments += [f'--{name}', value]
    arguments += ['--out', str(trade_dir)]
    run_in_dim_env(link, arguments, case_log_path(reeds_export_dir, zones))
    return trade_dir


def previous_year_dim_run(casepath: Path, t: int, zone: str) -> Path | None:
    latest_key = None
    latest_folder = None
    for folder in Path(casepath, 'inputs_case').glob('dim*i*'):
        match = re.fullmatch(r'dim(\d{4})i(\d+)', folder.name)
        if match is None:
            continue
        key = (int(match.group(1)), int(match.group(2)))
        if key[0] >= t:
            continue
        if latest_key is None or key > latest_key:
            latest_key = key
            latest_folder = folder
    if latest_folder is None:
        return None
    dim_runs = pd.read_csv(Path(latest_folder, DIM_RUNS_FILE)).set_index('r')['dim_run']
    if zone not in dim_runs.index:
        raise KeyError(f'{Path(latest_folder, DIM_RUNS_FILE)} has no DIM run for {zone}')
    dim_run = Path(dim_runs[zone])
    if not dim_run.is_dir():
        raise FileNotFoundError(f'{latest_folder} names DIM run {dim_run}, which does not exist')
    return dim_run


def previous_year_case_run(casepath: Path, t: int, zones: list[str]) -> Path | None:
    runs = [previous_year_dim_run(casepath, t, zone) for zone in zones]
    if len(set(runs)) != 1:
        raise ValueError(
            f'The zones {zones} of one DIM case have different DIM runs of the previous solve '
            f'year: {[str(run) for run in runs]}'
        )
    return runs[0]


def reeds_queue_years(casepath: Path) -> list[int]:
    queue_file = Path(casepath, 'inputs_case', 'interconnection_queues.csv')
    columns = pd.read_csv(queue_file, nrows=0).columns.tolist()
    for index_column in ['r', 'tg']:
        if index_column not in columns:
            raise KeyError(f'{queue_file} has no {index_column} column')
    return [int(column) for column in columns if column not in ('r', 'tg')]


def write_config(
    link: dict,
    casepath: Path,
    run_name: str,
    t: int,
    zones: list[str],
    trade_dir: Path,
    previous_run: Path | None,
    hydrogen_price: Path,
    reeds_export_dir: Path,
) -> Path:
    with open(link['config_template']) as f:
        config = yaml.safe_load(f)
    for key in ['system', 'model_year', 'scope']:
        if key not in config:
            raise KeyError(f"{link['config_template']} has no '{key}' entry")
    config['system'] = absolute_path(
        config['system'], Path(link['config_template']).parent, f"{link['config_template']}: system"
    )
    if 'previous_run' in config:
        raise KeyError(
            f"{link['config_template']} sets previous_run; the link sets it from the "
            'DIM run of the previous solve year'
        )
    if 'hydrogen_price' in config:
        raise KeyError(
            f"{link['config_template']} sets hydrogen_price; the link sets it from the "
            'ReEDS results of the current solve'
        )
    if not hydrogen_price.is_file():
        raise FileNotFoundError(f'{hydrogen_price} does not exist')
    config['hydrogen_price'] = str(hydrogen_price)
    if 'reeds_handoff' in config:
        raise KeyError(
            f"{link['config_template']} sets reeds_handoff; the link sets it from the "
            'ReEDS results of the current iteration'
        )
    handoff = {
        'periods': Path(reeds_export_dir).resolve(),
        'zone_load': Path(reeds_export_dir, ZONE_LOAD_FILE).resolve(),
        'prm': Path(reeds_export_dir, PRM_FILE).resolve(),
        'stress_availability': Path(reeds_export_dir, STRESS_AVAILABILITY_FILE).resolve(),
        'energy_price': Path(reeds_export_dir, ENERGY_PRICE_FILE).resolve(),
        'capacity_price': Path(reeds_export_dir, CAPACITY_PRICE_FILE).resolve(),
    }
    for path in handoff.values():
        if not path.exists():
            raise FileNotFoundError(f'{path} does not exist')
    config['reeds_handoff'] = {key: str(path) for key, path in handoff.items()}
    config['model_year'] = t
    queue_years = reeds_queue_years(casepath)
    if 'invest' in config and 'queue_limit' in config['invest']:
        if config['invest']['queue_limit'] == 'zone' and t not in queue_years:
            config['invest']['queue_limit'] = 'none'
            print(
                f'DIM link: ReEDS has interconnection queue limits for {queue_years} only, '
                f'so the DIM run for {t} has no queue limit',
                flush=True,
            )
    if 'members' in config['scope']:
        raise KeyError(
            f"{link['config_template']} sets scope members; the link sets them to the zones "
            'of each DIM case'
        )
    if 'figures' in config:
        raise KeyError(
            f"{link['config_template']} sets figures; the link turns figures on for every DIM "
            'case with the county shapes of trade_script_args'
        )
    config['figures'] = {'county_shapes': link['trade_script_args']['county-shapes']}
    config['scope']['members'] = list(zones)
    config['scope']['neighbour_trade'] = str(trade_dir)
    if previous_run is not None:
        config['previous_run'] = str(previous_run)
    config_dir = Path(link['dim_repo'], 'configs', 'reeds_link')
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = Path(config_dir, f'{run_name}.yaml')
    with open(config_path, 'w') as f:
        yaml.safe_dump(config, f, sort_keys=False)
    return config_path


def run_folders(link: dict, t: int) -> set[Path]:
    pattern = link['run_folder_glob'].format(year=t)
    return {path for path in Path(link['dim_repo']).glob(pattern) if path.is_dir()}


def run_case(
    link: dict, casepath: Path, reeds_export_dir: Path, run_name: str, t: int, zones: list[str]
) -> Path:
    trade_dir = write_neighbour_trade(link, reeds_export_dir, t, zones)
    previous_run = previous_year_case_run(casepath, t, zones)
    print(
        f'DIM link: {case_name(zones)}: DIM run of the previous solve year: {previous_run}',
        flush=True,
    )
    hydrogen_price = Path(export_dir(casepath, t, 0), HYDROGEN_PRICE_FILE).resolve()
    config_path = write_config(
        link,
        casepath,
        run_name,
        t,
        zones,
        trade_dir,
        previous_run,
        hydrogen_price,
        reeds_export_dir,
    )
    config_in_repo = config_path.relative_to(link['dim_repo']).as_posix()

    folders_before = run_folders(link, t)
    runner_args = [str(argument).format(run_name=run_name) for argument in link['runner_args']]
    run_in_dim_env(
        link,
        [link['runner'], '--config', config_in_repo] + runner_args,
        case_log_path(reeds_export_dir, zones),
    )
    new_folders = sorted(run_folders(link, t) - folders_before)
    own_folders = [folder for folder in new_folders if Path(folder, config_path.name).is_file()]
    if len(own_folders) != 1:
        raise RuntimeError(
            f"Expected one new DIM run folder matching {link['run_folder_glob']} that holds "
            f'a copy of {config_path.name}, found {[str(folder) for folder in own_folders]} '
            f'among the new folders {[str(folder) for folder in new_folders]}'
        )
    return own_folders[0]


def main(
    link: dict, casepath: Path, reeds_export_dir: Path, run_name: str, t: int
) -> dict[str, Path]:
    dim_runs = {}
    for zones in cases_of(link):
        dim_run = run_case(
            link, casepath, reeds_export_dir, f'{run_name}_{case_name(zones)}', t, zones
        )
        for zone in zones:
            dim_runs[zone] = dim_run
    return dim_runs
