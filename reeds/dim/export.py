from pathlib import Path

import gdxpds
import pandas as pd

import reeds

HYDROGEN_PRICE_FILE = 'hydrogen_price.csv'
ZONE_LOAD_FILE = 'zone_load_h.csv'
PRM_FILE = 'prm.csv'
STRESS_AVAILABILITY_FILE = 'stress_availability.csv'
ENERGY_PRICE_FILE = 'energy_price_h.csv'
CAPACITY_PRICE_FILE = 'capacity_price_h.csv'
STRESS_FLOW_FILE = 'tran_flow_stress.csv'
CANADA_FILE = 'canada_net_import.csv'
CANADA_STRESS_FILE = 'canada_net_import_stress.csv'
CANADA_INPUT_FILES = {'import': 'can_imports.csv', 'export': 'can_exports.csv'}
SHARE_TOLERANCE = 1e-6

HANDOFF_SYMBOLS = {
    'dim_flow_ann': ['r', 'rr', 'trtype'],
    'dim_flow_stress': ['r', 'rr', 'h', 'trtype'],
    'dim_trancap': ['r', 'rr', 'trtype'],
    'dim_energy_price': ['r', 'h'],
    'dim_capacity_price': ['r', 'h'],
    'dim_hours': ['h'],
    'dim_inv': ['i', 'r'],
    'dim_inv_cumulative': ['tg', 'r'],
    'dim_cap_total_reeds': ['tg', 'r'],
    'dim_cap_before_inv': ['tg', 'r'],
    'dim_can_invest': ['tg', 'r'],
    'dim_energy_total_reeds': ['r'],
    'dim_energy_before_inv': ['r'],
    'dim_trade_flow': ['tradereg', 'traderegg'],
    'dim_trade_ref': ['tradereg', 'traderegg'],
    'dim_trade_band': ['tradereg', 'traderegg'],
    'dim_trade_price_upper': ['tradereg', 'traderegg'],
    'dim_trade_price_lower': ['tradereg', 'traderegg'],
    'dim_hurdle': ['r', 'rr'],
    'dim_h2_price': ['r'],
    'dim_rsc_excess': ['i', 'r', 'rscbin'],
    'dim_gen_reeds': ['tg', 'r'],
    'dim_stor_in_reeds': ['tg', 'r'],
    'dim_can_import': ['r'],
    'dim_can_export': ['r'],
    'dim_can_import_stress': ['r', 'h'],
    'dim_can_export_stress': ['r', 'h'],
    'dim_can_cap': ['r'],
}


def handoff_gdx_path(casepath: Path, t: int, iteration: int) -> Path:
    return Path(casepath, 'handoff', 'dim', f'reeds_to_dim_{t}i{iteration}.gdx')


def export_dir(casepath: Path, t: int, iteration: int) -> Path:
    return Path(casepath, 'handoff', 'dim', f'{t}i{iteration}')


def read_handoff(gdx_path: Path) -> dict[str, pd.DataFrame]:
    raw = gdxpds.to_dataframes(str(gdx_path))
    tables = {}
    for symbol, index_names in HANDOFF_SYMBOLS.items():
        if symbol not in raw:
            raise KeyError(f'{symbol} is not in {gdx_path}')
        table = raw[symbol]
        if len(table.columns) != len(index_names) + 1:
            raise ValueError(
                f'{symbol} in {gdx_path} has columns {table.columns.tolist()}, '
                f'expected {len(index_names)} index columns and one value column'
            )
        table.columns = index_names + ['Value']
        tables[symbol] = table
    return tables


def net_flow_forward(flow: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    is_forward = flow['r'] < flow['rr']
    forward = flow.loc[is_forward, keys + ['Value']]
    reverse = flow.loc[~is_forward].rename(columns={'r': 'rr', 'rr': 'r'})[keys + ['Value']]
    reverse = reverse.assign(Value=-reverse['Value'])
    return pd.concat([forward, reverse]).groupby(keys, as_index=False)['Value'].sum()


def stress_timeslices(casepath: Path, t: int, iteration: int) -> list[str]:
    source = Path(casepath, 'inputs_case', f'stress{t}i{iteration}', 'load_allyear.csv')
    load = pd.read_csv(source)
    timeslices = sorted(load.loc[load['t'] == t, 'h'].unique())
    if not timeslices:
        raise ValueError(f'{source} has no stress timeslices for {t}')
    return timeslices


def stress_flow_table(
    flow: pd.DataFrame, capacity: pd.DataFrame, timeslices: list[str]
) -> pd.DataFrame:
    keys = ['r', 'rr', 'trtype', 'h']
    net = net_flow_forward(flow, keys)
    unknown = sorted(set(net['h']) - set(timeslices))
    if unknown:
        raise ValueError(f'dim_flow_stress has timeslices that are not stress timeslices: {unknown}')
    routes = capacity[['r', 'rr', 'trtype']].drop_duplicates()
    grid = routes.merge(pd.DataFrame({'h': timeslices}), how='cross')
    table = grid.merge(net, on=keys, how='left', validate='one_to_one')
    no_route = net.merge(routes, on=['r', 'rr', 'trtype'], how='left', indicator=True)
    no_route = no_route[no_route['_merge'] == 'left_only']
    if not no_route.empty:
        raise ValueError(
            f"dim_flow_stress has flow on routes without capacity: "
            f"{no_route[['r', 'rr', 'trtype']].drop_duplicates().values.tolist()}"
        )
    table['Value'] = table['Value'].fillna(0.0)
    return table


def canada_county_shares(casepath: Path, t: int, direction: str) -> pd.DataFrame:
    source = Path(reeds.io.reeds_path, 'inputs', 'canada_imports', CANADA_INPUT_FILES[direction])
    by_county = pd.read_csv(source)
    if str(t) not in by_county.columns:
        raise KeyError(f'{source} has no column for {t}')
    county_zone = pd.read_csv(
        Path(casepath, 'inputs_case', 'county2zone.csv'), usecols=['county', 'r'], dtype=str
    ).set_index('county')['r']
    table = pd.DataFrame(
        {
            'county': by_county['r'],
            'r': by_county['r'].map(county_zone),
            'mwh': by_county[str(t)],
        }
    )
    table = table.loc[table['r'].notna() & (table['mwh'] > 0)].copy()
    zone_total = table.groupby('r')['mwh'].transform('sum')
    table['share'] = table['mwh'] / zone_total
    by_zone = pd.read_csv(
        Path(casepath, 'inputs_case', CANADA_INPUT_FILES[direction]), index_col='r'
    )[str(t)]
    difference = (table.groupby('r')['mwh'].sum() - by_zone.reindex(table['r'].unique())).abs()
    if difference.isna().any() or (difference > 1).any():
        raise ValueError(
            f'the county values of {source} do not add up to the zone values of '
            f'inputs_case/{CANADA_INPUT_FILES[direction]} for {t}:\n{difference.to_string()}'
        )
    return table[['r', 'county', 'share']]


def split_by_county(by_zone: pd.DataFrame, shares: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    traded = by_zone.loc[by_zone['Value'] != 0]
    no_share = sorted(set(traded['r']) - set(shares['r']))
    if no_share:
        raise ValueError(f'ReEDS trades with Canada in zones with no county inputs: {no_share}')
    merged = traded.merge(shares, on='r', how='left')
    merged['Value'] = merged['Value'] * merged['share']
    total_difference = abs(merged['Value'].sum() - traded['Value'].sum())
    if total_difference > SHARE_TOLERANCE * max(1.0, abs(traded['Value'].sum())):
        raise ValueError('the county split of the Canadian trade does not add up to the zone total')
    return merged[['r', 'county'] + keys + ['Value']]


def canada_tables(
    tables: dict[str, pd.DataFrame], casepath: Path, t: int, timeslices: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    import_shares = canada_county_shares(casepath, t, 'import')
    export_shares = canada_county_shares(casepath, t, 'export')
    keys = ['r', 'county']
    imports = split_by_county(tables['dim_can_import'], import_shares, [])
    exports = split_by_county(tables['dim_can_export'], export_shares, [])
    capacity = split_by_county(tables['dim_can_cap'], import_shares, [])
    annual = imports.merge(exports, on=keys, how='outer', suffixes=('_import', '_export'))
    annual = annual.fillna({'Value_import': 0.0, 'Value_export': 0.0})
    annual['Value'] = annual['Value_import'] - annual['Value_export']
    annual = annual.merge(
        capacity.rename(columns={'Value': 'capacity_mw'}), on=keys, how='left'
    )
    if annual['capacity_mw'].isna().any():
        raise ValueError(
            'counties with exports to Canada but no Canadian import capacity:\n'
            + annual.loc[annual['capacity_mw'].isna(), keys].to_string(index=False)
        )

    unknown = sorted(
        (set(tables['dim_can_import_stress']['h']) | set(tables['dim_can_export_stress']['h']))
        - set(timeslices)
    )
    if unknown:
        raise ValueError(f'Canadian stress trade has timeslices that are not stress timeslices: {unknown}')
    stress_imports = split_by_county(tables['dim_can_import_stress'], import_shares, ['h'])
    stress_exports = split_by_county(tables['dim_can_export_stress'], export_shares, ['h'])
    grid = annual[keys].merge(pd.DataFrame({'h': timeslices}), how='cross')
    stress = grid.merge(stress_imports, on=keys + ['h'], how='outer', indicator='in_imports')
    stress = stress.rename(columns={'Value': 'Value_import'})
    stress = stress.merge(stress_exports, on=keys + ['h'], how='outer', indicator='in_exports')
    stress = stress.rename(columns={'Value': 'Value_export'})
    outside_grid = stress.loc[
        (stress['in_imports'] == 'right_only') | (stress['in_exports'] == 'right_only')
    ]
    if not outside_grid.empty:
        raise ValueError(
            'Canadian stress trade in counties with no annual Canadian trade:\n'
            + outside_grid[keys].drop_duplicates().to_string(index=False)
        )
    stress = stress.fillna({'Value_import': 0.0, 'Value_export': 0.0})
    stress['Value'] = stress['Value_import'] - stress['Value_export']
    return annual[keys + ['Value', 'capacity_mw']], stress[keys + ['h', 'Value']]


def mean_capacity_forward(capacity: pd.DataFrame) -> pd.DataFrame:
    keys = ['r', 'rr', 'trtype']
    is_forward = capacity['r'] < capacity['rr']
    forward = capacity.loc[is_forward, keys + ['Value']]
    reverse = capacity.loc[~is_forward].rename(columns={'r': 'rr', 'rr': 'r'})[keys + ['Value']]
    both = pd.concat([forward, reverse]).groupby(keys, as_index=False)['Value'].sum()
    return both.assign(Value=both['Value'] / 2)


def annual_mean_price(price: pd.DataFrame, hours: pd.DataFrame) -> pd.DataFrame:
    merged = price.merge(hours.rename(columns={'Value': 'hours'}), on='h', how='left')
    if merged['hours'].isna().any():
        missing = sorted(merged.loc[merged['hours'].isna(), 'h'].unique())
        raise ValueError(f'Energy prices exist for timeslices with no hours: {missing}')
    merged['price_hours'] = merged['Value'] * merged['hours']
    by_region = merged.groupby('r', as_index=False)[['price_hours', 'hours']].sum()
    by_region['usd2004_per_mwh'] = by_region['price_hours'] / by_region['hours']
    return by_region[['r', 'usd2004_per_mwh']]


def trade_limit_table(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    pair = ['tradereg', 'traderegg']
    columns = {
        'dim_trade_flow': 'flow_gwh',
        'dim_trade_ref': 'reference_gwh',
        'dim_trade_band': 'band_gwh',
        'dim_trade_price_upper': 'price_upper_usd2004_per_mwh',
        'dim_trade_price_lower': 'price_lower_usd2004_per_mwh',
    }
    merged = None
    for symbol, column in columns.items():
        table = tables[symbol].rename(columns={'Value': column})
        merged = table if merged is None else merged.merge(table, on=pair, how='outer')
    return merged


def copy_periods(casepath: Path, t: int, iteration: int, out_dir: Path) -> None:
    period_columns = ['rep_period', 'actual_period', 'year']
    sources = {
        'period_szn.csv': Path(casepath, 'inputs_case', 'rep', 'period_szn.csv'),
        'stress_period_szn.csv': Path(
            casepath, 'inputs_case', f'stress{t}i{iteration}', 'period_szn.csv'
        ),
    }
    for out_name, source in sources.items():
        periods = pd.read_csv(source)
        periods[period_columns].to_csv(Path(out_dir, out_name), index=False)


def copy_zone_load(casepath: Path, t: int, iteration: int, out_dir: Path) -> None:
    sources = [
        Path(casepath, 'inputs_case', 'rep', 'load_allyear.csv'),
        Path(casepath, 'inputs_case', f'stress{t}i{iteration}', 'load_allyear.csv'),
    ]
    pieces = []
    for source in sources:
        load = pd.read_csv(source).rename(columns={'*r': 'r'})
        in_year = load.loc[load['t'] == t, ['r', 'h', 'MW']]
        if in_year.empty:
            raise ValueError(f'{source} has no load for {t}')
        pieces.append(in_year)
    pd.concat(pieces).to_csv(Path(out_dir, ZONE_LOAD_FILE), index=False)


def copy_prm(casepath: Path, t: int, iteration: int, out_dir: Path) -> None:
    source = Path(casepath, 'inputs_case', f'stress{t}i{iteration}', 'prm.csv')
    prm = pd.read_csv(source).rename(columns={'*r': 'r'})
    prm[['r', 'fraction']].to_csv(Path(out_dir, PRM_FILE), index=False)


def outage_availability(folder: Path) -> pd.DataFrame:
    forced = pd.read_csv(Path(folder, 'outage_forced_h.csv')).rename(
        columns={'*i': 'i', 'outage_rate': 'forced'}
    )
    scheduled = pd.read_csv(Path(folder, 'outage_scheduled_h.csv')).rename(
        columns={'*i': 'i', 'outage_rate': 'scheduled'}
    )
    both = forced.merge(scheduled, on=['i', 'h'], how='left', validate='many_to_one')
    if both['scheduled'].isna().any():
        without = sorted(both.loc[both['scheduled'].isna(), 'i'].unique())
        raise ValueError(
            f'{folder}: outage_scheduled_h.csv has no rate for technologies {without} '
            'on some timeslice of outage_forced_h.csv'
        )
    both['available'] = (1 - both['forced']) * (1 - both['scheduled'])
    return both[['i', 'r', 'h', 'available']]


def copy_stress_availability(casepath: Path, t: int, iteration: int, out_dir: Path) -> None:
    rep = outage_availability(Path(casepath, 'inputs_case', 'rep'))
    stress = outage_availability(Path(casepath, 'inputs_case', f'stress{t}i{iteration}'))
    shared = sorted(set(rep['h']) & set(stress['h']))
    if shared:
        raise ValueError(
            f'timeslices {shared[:5]} are in both the representative and the stress '
            f'outage tables for {t}i{iteration}'
        )
    pd.concat([rep, stress]).to_csv(Path(out_dir, STRESS_AVAILABILITY_FILE), index=False)


def main(casepath: Path, t: int, iteration: int) -> Path:
    tables = read_handoff(handoff_gdx_path(casepath, t, iteration))
    out_dir = export_dir(casepath, t, iteration)
    outputs_dir = Path(out_dir, 'outputs')
    outputs_dir.mkdir(parents=True)

    net_flow = net_flow_forward(tables['dim_flow_ann'], ['r', 'rr', 'trtype']).assign(t=t)
    net_flow[['r', 'rr', 'trtype', 't', 'Value']].to_csv(
        Path(outputs_dir, 'tran_flow_rep_ann.csv'), index=False
    )
    capacity = mean_capacity_forward(tables['dim_trancap']).assign(t=t)
    capacity[['r', 'rr', 'trtype', 't', 'Value']].to_csv(
        Path(outputs_dir, 'tran_out.csv'), index=False
    )
    timeslices = stress_timeslices(casepath, t, iteration)
    stress_flow = stress_flow_table(tables['dim_flow_stress'], capacity, timeslices).assign(t=t)
    stress_flow[['r', 'rr', 'trtype', 'h', 't', 'Value']].to_csv(
        Path(outputs_dir, STRESS_FLOW_FILE), index=False
    )
    canada_annual, canada_stress = canada_tables(tables, casepath, t, timeslices)
    canada_annual.assign(t=t)[['r', 'county', 't', 'Value', 'capacity_mw']].to_csv(
        Path(outputs_dir, CANADA_FILE), index=False
    )
    canada_stress.assign(t=t)[['r', 'county', 'h', 't', 'Value']].to_csv(
        Path(outputs_dir, CANADA_STRESS_FILE), index=False
    )

    tables['dim_energy_price'].rename(columns={'Value': 'usd2004_per_mwh'}).to_csv(
        Path(out_dir, ENERGY_PRICE_FILE), index=False
    )
    tables['dim_capacity_price'].rename(columns={'Value': 'usd2004_per_mw'}).to_csv(
        Path(out_dir, CAPACITY_PRICE_FILE), index=False
    )
    annual_mean_price(tables['dim_energy_price'], tables['dim_hours']).to_csv(
        Path(out_dir, 'energy_price_annual.csv'), index=False
    )
    tables['dim_hurdle'].rename(columns={'Value': 'usd2004_per_mwh'}).to_csv(
        Path(out_dir, 'hurdle_rate.csv'), index=False
    )
    tables['dim_h2_price'].rename(columns={'Value': 'usd2004_per_mmbtu'}).to_csv(
        Path(out_dir, HYDROGEN_PRICE_FILE), index=False
    )
    trade_limit_table(tables).to_csv(Path(out_dir, 'trade_limit.csv'), index=False)
    tables['dim_inv'].rename(columns={'Value': 'MW'}).to_csv(
        Path(out_dir, 'reeds_inv.csv'), index=False
    )
    tables['dim_inv_cumulative'].rename(columns={'Value': 'MW'}).to_csv(
        Path(out_dir, 'reeds_inv_cumulative.csv'), index=False
    )
    tables['dim_cap_total_reeds'].rename(columns={'Value': 'MW'}).to_csv(
        Path(out_dir, 'reeds_cap_total.csv'), index=False
    )
    tables['dim_cap_before_inv'].rename(columns={'Value': 'MW'}).to_csv(
        Path(out_dir, 'reeds_cap_before_inv.csv'), index=False
    )
    tables['dim_gen_reeds'].rename(columns={'Value': 'MWh'}).to_csv(
        Path(out_dir, 'reeds_gen_total.csv'), index=False
    )
    tables['dim_stor_in_reeds'].rename(columns={'Value': 'MWh'}).to_csv(
        Path(out_dir, 'reeds_storage_in_total.csv'), index=False
    )
    tables['dim_can_invest'].rename(columns={'Value': 'can_invest'}).to_csv(
        Path(out_dir, 'reeds_can_invest.csv'), index=False
    )
    tables['dim_energy_total_reeds'].rename(columns={'Value': 'MWh'}).to_csv(
        Path(out_dir, 'reeds_energy_total.csv'), index=False
    )
    tables['dim_energy_before_inv'].rename(columns={'Value': 'MWh'}).to_csv(
        Path(out_dir, 'reeds_energy_before_inv.csv'), index=False
    )
    rsc_excess = tables['dim_rsc_excess'].rename(columns={'Value': 'MW'})
    rsc_excess.to_csv(Path(out_dir, 'reeds_rsc_excess.csv'), index=False)
    if not rsc_excess.empty:
        print(
            f'DIM link: WARNING: in {t}i{iteration} the DIM fleet puts ReEDS above its resource '
            f'supply curve by {rsc_excess["MW"].sum():.1f} MW in total; ReEDS books that capacity '
            f'at the cost of the bin it sits in (see {Path(out_dir, "reeds_rsc_excess.csv")})'
        )
    copy_periods(casepath, t, iteration, out_dir)
    copy_zone_load(casepath, t, iteration, out_dir)
    copy_prm(casepath, t, iteration, out_dir)
    copy_stress_availability(casepath, t, iteration, out_dir)
    print(f'DIM link: wrote ReEDS results for {t}i{iteration} to {out_dir}')
    return out_dir
