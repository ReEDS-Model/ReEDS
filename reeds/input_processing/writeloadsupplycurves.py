"""Build regional large-load development curves from county-allocated HDF5 sites.

Suitability is screened nationally before selecting study regions. Capacity is
summed only within equal-cost groups so regional cost differences are preserved.
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent.parent.parent))
import reeds


def build_supply_curve(
    sites,
    county2zone,
    regions,
    *,
    cost_multiplier,
    cost_case='mid',
    min_percentile=95,
):
    """Return a regional development curve and its national suitability cutoff.

    ``sites`` follows the site-table schema in inputs/load/README.md.
    ``county2zone`` is a Series mapping five-digit FIPS strings to model zones
    for the full national input domain, not just the study regions.
    ``regions`` selects the active model zones after national screening.
    ``cost_multiplier`` converts constant 2035 USD to the model dollar year.

    The returned DataFrame has columns r, ldbin, cap_loadsite_dev (facility MW),
    and cost_loadsite_dev (model-year USD/facility MW). Bin capacities are
    incremental, not cumulative. Repeated sites may represent county splits;
    their suitability scores and costs must agree.
    """
    if cost_case not in ('low', 'mid', 'high'):
        raise ValueError(f'Invalid data-center cost case: {cost_case!r}')
    if not np.isfinite(min_percentile) or not 0 <= min_percentile <= 100:
        raise ValueError('Data-center suitability percentile must be between 0 and 100.')
    if not np.isfinite(cost_multiplier) or cost_multiplier <= 0:
        raise ValueError('Data-center cost multiplier must be finite and positive.')

    cost_columns = [f'cost_{case}_usd2035_per_mw' for case in ('low', 'mid', 'high')]
    required = [
        'site_id', 'FIPS', 'developable_capacity_mw', 'suitability_score', *cost_columns,
    ]
    missing = sorted(set(required) - set(sites.columns))
    if missing:
        raise ValueError(f'Missing data-center input columns: {missing}')
    df = sites[required].copy()
    capacity = 'developable_capacity_mw'
    score = 'suitability_score'
    cost = f'cost_{cost_case}_usd2035_per_mw'
    for column in (capacity, score, *cost_columns):
        df[column] = pd.to_numeric(df[column], errors='raise').astype(float)
    if (~np.isfinite(df[capacity]) | (df[capacity] < 0)).any():
        raise ValueError('Data-center developable capacity must be finite and nonnegative.')
    df = df.loc[df[capacity] > 0].copy()
    if df.empty:
        raise ValueError('Data-center input has no positive developable capacity.')
    if (
        df['site_id'].isna().any()
        or df['site_id'].astype(str).str.strip().eq('').any()
    ):
        raise ValueError('Positive-capacity data-center rows must have site IDs.')
    if df.duplicated(['site_id', 'FIPS']).any():
        raise ValueError('Duplicate data-center site_id/FIPS pairs would double-count capacity.')
    if (~np.isfinite(df[score]) | ~df[score].between(0, 1)).any():
        raise ValueError('Positive-capacity sites must have finite suitability scores in [0, 1].')
    if df.groupby('site_id')[[score, *cost_columns]].nunique(dropna=False).gt(1).any().any():
        raise ValueError('County splits of a data-center site must have matching scores and costs.')

    # Count each cell once even when upstream spatial processing split it across counties.
    cutoff = float(df.drop_duplicates('site_id')[score].quantile(min_percentile / 100))
    eligible = df.loc[df[score] >= cutoff].copy()
    if not eligible['FIPS'].astype('string').str.fullmatch(r'\d{5}', na=False).all():
        raise ValueError(
            'Eligible data-center FIPS codes must be five-digit strings; '
            'check cells with no county overlap.'
        )
    invalid_cost = ~np.isfinite(eligible[cost]) | (eligible[cost] < 0)
    if invalid_cost.any():
        site_ids = eligible.loc[invalid_cost, 'site_id'].drop_duplicates().head(10).tolist()
        raise ValueError(
            f'Eligible data-center sites need finite nonnegative {cost}; '
            f'invalid site IDs (up to 10): {site_ids}'
        )
    if not county2zone.index.is_unique or county2zone.index.hasnans:
        raise ValueError('The national county-to-zone mapping must have unique nonmissing FIPS.')
    if county2zone.isna().any() or county2zone.astype(str).str.strip().eq('').any():
        raise ValueError('The national county-to-zone mapping must have nonmissing zones.')
    eligible['r'] = eligible['FIPS'].map(county2zone)
    if eligible['r'].isna().any():
        missing_fips = sorted(eligible.loc[eligible['r'].isna(), 'FIPS'].unique())
        raise ValueError(f'Eligible data-center counties missing from national mapping: {missing_fips}')
    eligible = eligible.loc[eligible['r'].isin(regions)].copy()
    if eligible.empty:
        raise ValueError('No eligible data-center development capacity in the study regions.')

    eligible[cost] = (eligible[cost] * cost_multiplier).round(2)
    curve = (
        eligible.groupby(['r', cost], as_index=False)[capacity].sum()
        .sort_values(['r', cost]).reset_index(drop=True)
    )
    curve['ldbin'] = 'bin' + (curve.groupby('r').cumcount() + 1).astype(str)
    curve = curve.rename(columns={capacity: 'cap_loadsite_dev', cost: 'cost_loadsite_dev'})
    return curve[['r', 'ldbin', 'cap_loadsite_dev', 'cost_loadsite_dev']], cutoff


def read_supply_curve(
    filepath,
    county2zone,
    regions,
    *,
    dollar_year,
    cost_case='mid',
    min_percentile=95,
):
    """Read county-allocated HDF5 sites and convert constant 2035 USD costs."""
    filepath = Path(filepath)
    if filepath.suffix.lower() not in ('.h5', '.hdf', '.hdf5'):
        raise ValueError('Large-load development input must be an HDF5 site table.')
    sites = pd.read_hdf(filepath, key='sites')
    multiplier = reeds.io.get_inflatable()[2035, int(dollar_year)]
    return build_supply_curve(
        sites,
        county2zone,
        regions,
        cost_multiplier=multiplier,
        cost_case=cost_case,
        min_percentile=min_percentile,
    )


def main(case):
    """Write opt-in development bins to the standard GAMS input container."""
    case = Path(case)
    sw = reeds.io.get_switches(case)
    enabled = int(sw.GSw_LoadSiteDev)
    curve = pd.DataFrame(columns=['r', 'ldbin', 'cap_loadsite_dev', 'cost_loadsite_dev'])
    provenance = {'enabled': bool(enabled)}
    if enabled:
        if not 0 < float(sw.GSw_LoadSiteCF) <= 1:
            raise ValueError('GSw_LoadSiteDev=1 requires 0 < GSw_LoadSiteCF <= 1.')
        source = Path(sw.GSw_LoadSiteDevFile)
        if not source.is_absolute() or source.suffix.lower() not in ('.h5', '.hdf', '.hdf5'):
            raise ValueError('GSw_LoadSiteDevFile must be an absolute county-allocated HDF5 path.')
        county2zone = reeds.io.get_county2zone(GSw_ZoneSet=sw.GSw_ZoneSet).copy()
        county2zone.update(reeds.io.get_county2zone(case))
        regions = reeds.io.read_input(case, 'r').squeeze(1).tolist()
        curve, cutoff = read_supply_curve(
            source, county2zone, regions,
            dollar_year=int(sw.dollar_year),
            cost_case=sw.GSw_LoadSiteDevCostCase,
            min_percentile=float(sw.GSw_LoadSiteDevPercentile),
        )
        provenance.update({
            'source': str(source.resolve()),
            'source_md5': reeds.remote.get_md5sum(source),
            'percentile': float(sw.GSw_LoadSiteDevPercentile),
            'suitability_cutoff': cutoff,
            'cost_case': sw.GSw_LoadSiteDevCostCase,
            'dollar_year': int(sw.dollar_year),
        })
        print(f'Load-site development: {len(curve)} bins; suitability cutoff {cutoff:.9f}')

    reeds.io.write_to_inputs_h5(
        curve['ldbin'].drop_duplicates().rename(None), 'ldbin', case,
        gamstype='set', comment='data-center development supply curve bins',
    )
    for parameter, units, comment in [
        ('cap_loadsite_dev', 'MW', 'incremental data-center development capacity'),
        ('cost_loadsite_dev', '$/MW', 'upfront non-IT data-center development cost'),
    ]:
        reeds.io.write_to_inputs_h5(
            curve[['r', 'ldbin', parameter]], parameter, case,
            gamstype='parameter', units=units, comment=comment,
        )
    with Path(case, 'inputs_case', 'loadsite_development_source.json').open('w') as stream:
        json.dump(provenance, stream, indent=2)
    return curve


if __name__ == '__main__':
    tic = datetime.datetime.now()
    parser = argparse.ArgumentParser(description='Prepare data-center development supply curves')
    parser.add_argument('reeds_path', help='ReEDS directory')
    parser.add_argument('inputs_case', help='output directory (inputs_case)')
    args = parser.parse_args()
    case = Path(args.inputs_case).parent
    log = reeds.log.makelog(scriptname=__file__, logpath=case / 'gamslog.txt')
    main(case)
    reeds.log.toc(tic=tic, year=0, process='input_processing/writeloadsupplycurves.py', path=case)
