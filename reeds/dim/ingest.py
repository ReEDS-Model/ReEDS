from pathlib import Path

import pandas as pd

GROUP_COLUMN = 'reeds_group'
FIX_KEYS = ['tg', 'r']
BATTERY_GROUP = 'battery'
IN_SERVICE = ['kept', 'built']
FLEET_STATUSES = ['kept', 'built', 'retired_scheduled', 'retired_endogenous', 'upgraded_away']
TOLERANCE = 0.01
DIM_RUNS_FILE = 'dim_runs.csv'


def dim_folder(casepath: Path, t: int, iteration: int) -> Path:
    return Path(casepath, 'inputs_case', f'dim{t}i{iteration}')


def read_tech_groups(tech_names_path: Path) -> pd.Series:
    tech_names = pd.read_csv(
        tech_names_path, usecols=['tech', GROUP_COLUMN], dtype=str, keep_default_na=False
    )
    tech_names['tech'] = tech_names['tech'].str.lower()
    duplicated = tech_names.loc[tech_names['tech'].duplicated(), 'tech'].tolist()
    if duplicated:
        raise ValueError(f'{tech_names_path} lists these techs more than once: {duplicated}')
    unmapped = tech_names.loc[tech_names[GROUP_COLUMN] == '', 'tech'].tolist()
    if unmapped:
        raise ValueError(
            f'{tech_names_path} gives no {GROUP_COLUMN} for these techs: {unmapped}. '
            'Every DIM technology must map to a ReEDS technology group.'
        )
    return tech_names.set_index('tech')[GROUP_COLUMN]


def read_system_bus_zones(system_dir: Path) -> pd.Series:
    buses = pd.read_csv(Path(system_dir, 'buses.csv'), usecols=['bus', 'unit'], dtype=str)
    hierarchy = pd.read_csv(Path(system_dir, 'hierarchy.csv'), usecols=['unit', 'zone'], dtype=str)
    merged = buses.merge(hierarchy, on='unit', how='left')
    if merged['zone'].isna().any():
        raise ValueError(f'Some buses in {system_dir} have a unit with no zone in hierarchy.csv')
    return merged.set_index('bus')['zone']


def read_bus_zones(dim_run: Path) -> pd.Series:
    system_dir = Path(dim_run, 'inputs_case', 'system')
    parts_dir = Path(dim_run, 'parts')
    if system_dir.is_dir() and parts_dir.is_dir():
        raise ValueError(
            f'{dim_run} has both {system_dir} (a single-system run) and {parts_dir} (a joined '
            'run); expected one of them'
        )
    if system_dir.is_dir():
        return read_system_bus_zones(system_dir)
    if not parts_dir.is_dir():
        raise FileNotFoundError(
            f'{dim_run} has neither {system_dir} (a single-system run) nor {parts_dir} (a '
            'joined run)'
        )
    regions = sorted(folder.name for folder in parts_dir.iterdir() if folder.is_dir())
    if not regions:
        raise FileNotFoundError(f'{parts_dir} has no part folders')
    part_zones = []
    for region in regions:
        zones = read_system_bus_zones(Path(parts_dir, region, 'inputs_case', 'system'))
        zones.index = f'{region}_' + zones.index
        part_zones.append(zones)
    bus_zones = pd.concat(part_zones)
    repeated = sorted(set(bus_zones.index[bus_zones.index.duplicated()]))
    if repeated:
        raise ValueError(
            f'{len(repeated)} bus names are in more than one part of {parts_dir}, for example '
            f'{repeated[:5]}'
        )
    return bus_zones


def read_fleet(dim_run: Path) -> pd.DataFrame:
    path = Path(dim_run, 'for_next_year', 'fleet_summary.csv')
    fleet = pd.read_csv(path, usecols=['tech', 'bus', 'status', 'mw', 'mwh'], dtype={'bus': str})
    unknown = sorted(set(fleet['status']) - set(FLEET_STATUSES))
    if unknown:
        raise ValueError(f'{path} has statuses {unknown}; expected only {FLEET_STATUSES}')
    if fleet[['mw', 'mwh']].isna().any().any():
        raise ValueError(f'{path} has empty mw or mwh values')
    fleet['tech'] = fleet['tech'].str.lower()
    return fleet


def fleet_in_service_by_group_and_zone(
    fleet: pd.DataFrame,
    tech_groups: pd.Series,
    bus_zones: pd.Series,
    case_zones: list[str],
    zone: str,
) -> pd.DataFrame:
    in_service = fleet.loc[fleet['status'].isin(IN_SERVICE)].copy()
    unknown_techs = sorted(set(in_service['tech']) - set(tech_groups.index))
    if unknown_techs:
        raise ValueError(f'DIM fleet techs with no entry in the tech names file: {unknown_techs}')
    in_service['tg'] = in_service['tech'].map(tech_groups)

    unknown_buses = sorted(set(in_service['bus']) - set(bus_zones.index))
    if unknown_buses:
        raise ValueError(f'{len(unknown_buses)} DIM fleet buses are not in the DIM system buses')
    in_service['r'] = in_service['bus'].map(bus_zones)
    outside = sorted(set(in_service['r']) - set(case_zones))
    if outside:
        raise ValueError(
            f'The DIM run for {case_zones} has fleet capacity in other zones: {outside}'
        )
    in_zone = in_service.loc[in_service['r'] == zone]
    return in_zone.groupby(FIX_KEYS, as_index=False)[['mw', 'mwh']].sum()


def fixed_pairs(tech_groups: pd.Series, reeds_zones: list[str]) -> pd.DataFrame:
    groups = sorted(set(tech_groups))
    return pd.DataFrame(
        [(group, zone) for group in groups for zone in reeds_zones], columns=FIX_KEYS
    )


def check_reeds_groups_in_dim(
    tech_groups: pd.Series, reeds_zones: list[str], reeds_export_dir: Path
) -> None:
    reeds = pd.read_csv(Path(reeds_export_dir, 'reeds_cap_total.csv'))
    held = reeds.loc[reeds['r'].isin(reeds_zones) & (reeds['MW'] > TOLERANCE)]
    not_in_dim = held.loc[~held['tg'].isin(set(tech_groups))]
    if len(not_in_dim):
        raise ValueError(
            'ReEDS has capacity in the DIM zones in technology groups that no DIM technology '
            'maps to. Add these technologies to DIM and to its tech names file:\n'
            + not_in_dim.to_string(index=False)
        )


def check_capacity_reachable(
    totals: pd.DataFrame, pairs: pd.DataFrame, reeds_export_dir: Path
) -> None:
    before = pd.read_csv(Path(reeds_export_dir, 'reeds_cap_before_inv.csv'))
    can_invest = pd.read_csv(Path(reeds_export_dir, 'reeds_can_invest.csv'))
    merged = pairs.merge(totals[FIX_KEYS + ['mw']], on=FIX_KEYS, how='left')
    merged = merged.merge(before, on=FIX_KEYS, how='left')
    merged = merged.merge(can_invest, on=FIX_KEYS, how='left')
    merged = merged.fillna({'mw': 0, 'MW': 0, 'can_invest': 0})
    merged = merged.rename(columns={'mw': 'MW_dim', 'MW': 'MW_reeds_without_additions'})
    too_high = merged.loc[
        (merged['can_invest'] == 0)
        & (merged['MW_dim'] > merged['MW_reeds_without_additions'] + TOLERANCE)
    ]
    if len(too_high):
        raise ValueError(
            'DIM has more capacity than ReEDS has, in tech groups and zones where ReEDS '
            'cannot add capacity, so the capacity fix would be infeasible:\n'
            + too_high.to_string(index=False)
        )


def check_energy_reachable(
    energy: pd.DataFrame, reeds_zones: list[str], reeds_export_dir: Path
) -> None:
    before = pd.read_csv(Path(reeds_export_dir, 'reeds_energy_before_inv.csv'))
    can_invest = pd.read_csv(Path(reeds_export_dir, 'reeds_can_invest.csv'))
    can_invest = can_invest.loc[can_invest['tg'] == BATTERY_GROUP, ['r', 'can_invest']]
    merged = pd.DataFrame({'r': reeds_zones}).merge(energy, on='r', how='left')
    merged = merged.merge(before, on='r', how='left').merge(can_invest, on='r', how='left')
    merged = merged.fillna({'mwh': 0, 'MWh': 0, 'can_invest': 0})
    merged = merged.rename(columns={'mwh': 'MWh_dim', 'MWh': 'MWh_reeds_without_additions'})
    too_low = merged.loc[merged['MWh_dim'] < merged['MWh_reeds_without_additions'] - TOLERANCE]
    if len(too_low):
        raise ValueError(
            'DIM has less battery energy capacity than ReEDS has before the additions of '
            'this solve year. ReEDS only retires battery energy capacity on schedule, so '
            'the energy fix would be infeasible:\n' + too_low.to_string(index=False)
        )
    too_high = merged.loc[
        (merged['can_invest'] == 0)
        & (merged['MWh_dim'] > merged['MWh_reeds_without_additions'] + TOLERANCE)
    ]
    if len(too_high):
        raise ValueError(
            'DIM has more battery energy capacity than ReEDS has, in zones where ReEDS '
            'cannot add batteries, so the energy fix would be infeasible:\n'
            + too_high.to_string(index=False)
        )


def largest_capacity_change(new: pd.DataFrame, previous_path: Path) -> float:
    previous = pd.read_csv(previous_path, header=None, names=FIX_KEYS + ['MW'])
    merged = new.merge(previous, on=FIX_KEYS, how='outer', suffixes=('_new', '_previous'))
    merged = merged.fillna({'MW_new': 0, 'MW_previous': 0})
    if len(merged) == 0:
        return 0.0
    return float((merged['MW_new'] - merged['MW_previous']).abs().max())


def largest_flow_change(export_dir: Path, previous_export_dir: Path) -> float:
    keys = ['r', 'rr', 'trtype']
    name = Path('outputs', 'tran_flow_rep_ann.csv')
    new = pd.read_csv(Path(export_dir, name))
    previous = pd.read_csv(Path(previous_export_dir, name))
    merged = new.merge(previous, on=keys, how='outer', suffixes=('_new', '_previous'))
    merged = merged.fillna({'Value_new': 0, 'Value_previous': 0})
    if len(merged) == 0:
        return 0.0
    return float((merged['Value_new'] - merged['Value_previous']).abs().max()) / 1000


def main(
    casepath: Path,
    dim_runs: dict[str, Path],
    tech_names_path: Path,
    reeds_zones: list[str],
    reeds_export_dir: Path,
    t: int,
    iteration: int,
) -> pd.DataFrame:
    tech_groups = read_tech_groups(tech_names_path)
    check_reeds_groups_in_dim(tech_groups, reeds_zones, reeds_export_dir)
    if sorted(dim_runs) != sorted(reeds_zones):
        raise KeyError(f'DIM runs for {sorted(dim_runs)}, expected one for each of {reeds_zones}')
    zone_totals = []
    for zone in reeds_zones:
        case_zones = [other for other in reeds_zones if dim_runs[other] == dim_runs[zone]]
        zone_totals.append(
            fleet_in_service_by_group_and_zone(
                read_fleet(dim_runs[zone]),
                tech_groups,
                read_bus_zones(dim_runs[zone]),
                case_zones,
                zone,
            )
        )
    totals = pd.concat(zone_totals, ignore_index=True)
    pairs = fixed_pairs(tech_groups, reeds_zones)
    capacity = totals[FIX_KEYS + ['mw']].rename(columns={'mw': 'MW'})
    energy = totals.loc[totals['tg'] == BATTERY_GROUP, ['r', 'mwh']]
    check_capacity_reachable(totals, pairs, reeds_export_dir)
    check_energy_reachable(energy, reeds_zones, reeds_export_dir)

    out_dir = dim_folder(casepath, t, iteration + 1)
    out_dir.mkdir(parents=True)
    pairs.to_csv(Path(out_dir, 'dim_fix.csv'), index=False, header=False)
    capacity.to_csv(Path(out_dir, 'dim_cap_total.csv'), index=False, header=False)
    pd.DataFrame({'r': reeds_zones}).to_csv(
        Path(out_dir, 'dim_energy_fix.csv'), index=False, header=False
    )
    energy.to_csv(Path(out_dir, 'dim_energy_total.csv'), index=False, header=False)
    pd.DataFrame(
        {'r': reeds_zones, 'dim_run': [str(dim_runs[zone]) for zone in reeds_zones]}
    ).to_csv(Path(out_dir, DIM_RUNS_FILE), index=False)
    print(f'DIM link: wrote DIM capacity for {t}i{iteration + 1} to {out_dir}')
    return capacity
