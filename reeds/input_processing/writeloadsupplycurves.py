"""Build regional data-center development curves from reVeal geospatial or tabular sites.

Suitability is screened nationally before selecting study regions. Capacity is
summed only within equal-cost groups so regional cost differences are preserved.
"""

import argparse
import datetime
import hashlib
import json
import logging
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent.parent.parent))
import reeds


logger = logging.getLogger(__name__)


def _validate_polygons(frame, identifier):
    if frame.crs is None:
        raise ValueError(f'{identifier} geometries must have a CRS.')
    if frame[identifier].isna().any() or frame[identifier].duplicated().any():
        raise ValueError(f'{identifier} values must be nonmissing and unique.')
    if (
        frame.geometry.isna().any()
        or frame.geometry.is_empty.any()
        or not frame.geometry.is_valid.all()
        or not frame.geom_type.isin(['Polygon', 'MultiPolygon']).all()
    ):
        raise ValueError(f'{identifier} geometries must be valid nonempty polygons.')
    if identifier == 'FIPS':
        if not frame['FIPS'].astype('string').str.fullmatch(r'\d{5}', na=False).all():
            raise ValueError('County FIPS codes must be five-digit strings.')


def build_county_allocations(cells, counties):
    """Allocate cells by county shares of covered area in equal-area EPSG:5070.

    Return site_id, FIPS, area_fraction, and coverage_fraction. Fractions sum to
    one for each matched cell, preserving its total developable capacity even
    along coasts and national boundaries. Unmatched cells have no rows.
    """
    for frame, identifier in ((cells, 'site_id'), (counties, 'FIPS')):
        _validate_polygons(frame, identifier)
    cells = cells[['site_id', 'geometry']].to_crs('EPSG:5070')
    counties = counties[['FIPS', 'geometry']].to_crs('EPSG:5070')
    areas = cells.set_index('site_id').geometry.area
    if (~np.isfinite(areas) | (areas <= 0)).any():
        raise ValueError('Data-center cells must have finite positive areas.')
    pieces = gpd.overlay(
        cells, counties, how='intersection', keep_geom_type=True, make_valid=False,
    )
    pieces['area'] = pieces.geometry.area
    allocations = (
        pieces.loc[pieces['area'] > 0]
        .groupby(['site_id', 'FIPS'], as_index=False)['area'].sum()
    )
    covered = allocations.groupby('site_id')['area'].transform('sum')
    allocations['area_fraction'] = allocations['area'] / covered
    allocations['coverage_fraction'] = covered / allocations['site_id'].map(areas)
    if (allocations['coverage_fraction'] > 1 + 1e-8).any():
        raise ValueError('County intersections exceed cell areas; check overlapping boundaries.')
    return allocations.drop(columns='area')


def read_geopackage_sites(filepath, *, cache_path, counties=None):
    """Read grid_combined directly, caching only its geometry-to-county allocation.

    ``counties`` optionally supplies a GeoDataFrame with FIPS and geometry;
    otherwise use the standard ReEDS TIGER 2022 county boundaries. The SQLite
    cache is invalidated by source contents, county geometries/FIPS, or method
    changes, not by the percentile, cost case, or study region.
    """
    filepath = Path(filepath).resolve()
    cache_path = Path(cache_path).resolve()
    if filepath == cache_path:
        raise ValueError('The county allocation cache must not overwrite the source GeoPackage.')
    source_md5 = reeds.remote.get_md5sum(filepath)
    rename = {
        'sc_point_gid': 'site_id',
        **{
            f'data_center_costs_{case}_2035_dollar_mill_per_mw': f'cost_{case}_usd2035_per_mw'
            for case in ('low', 'mid', 'high')
        },
    }
    columns = [*rename, 'developable_capacity_mw', 'suitability_score']
    sites = gpd.read_file(
        filepath, layer='grid_combined', columns=columns, read_geometry=False,
        where='developable_capacity_mw <> 0 OR developable_capacity_mw IS NULL',
    )
    missing = sorted(set(columns) - set(sites.columns))
    if missing:
        raise ValueError(f'Missing GeoPackage columns: {missing}')
    sites = sites.rename(columns=rename)
    capacity = 'developable_capacity_mw'
    if (~np.isfinite(sites[capacity]) | (sites[capacity] < 0)).any():
        raise ValueError('Developable capacity must be finite and nonnegative.')
    sites = sites.loc[sites[capacity] > 0].copy()
    if sites.empty:
        raise ValueError('GeoPackage has no positive developable capacity.')
    if sites['site_id'].isna().any() or sites['site_id'].duplicated().any():
        raise ValueError('GeoPackage sc_point_gid values must be nonmissing and unique.')
    for case in ('low', 'mid', 'high'):
        sites[f'cost_{case}_usd2035_per_mw'] *= 1e6

    if counties is None:
        counties = (
            reeds.spatial.get_map('county', source='tiger', crs='EPSG:5070')
            .rename_axis('FIPS').reset_index()
        )
    _validate_polygons(counties, 'FIPS')
    counties = counties[['FIPS', 'geometry']].to_crs('EPSG:5070')
    boundary_hash = hashlib.sha256()
    for fips, geometry in counties.sort_values('FIPS').itertuples(index=False, name=None):
        boundary_hash.update(str(fips).encode())
        boundary_hash.update(geometry.wkb)
    signature = {
        'source_md5': source_md5,
        'county_sha256': boundary_hash.hexdigest(),
        'method': 'covered_area_fraction_epsg5070_v1',
    }
    allocations = None
    if cache_path.exists():
        with closing(sqlite3.connect(cache_path.as_uri() + '?mode=ro', uri=True)) as connection:
            record = connection.execute('SELECT signature FROM metadata').fetchone()
            if record is None:
                raise ValueError(f'County allocation cache has no signature: {cache_path}')
            if json.loads(record[0]) == signature:
                allocations = pd.read_sql_query('SELECT * FROM allocations', connection)
                logger.info('Reusing county allocation cache: %s', cache_path)
            else:
                logger.info('County allocation cache signature changed; rebuilding: %s', cache_path)
    if allocations is None:
        cells = gpd.read_file(
            filepath, layer='grid_combined', columns=['sc_point_gid'],
            where='developable_capacity_mw > 0',
        ).rename(columns={'sc_point_gid': 'site_id'})
        allocations = build_county_allocations(cells, counties)
        if reeds.remote.get_md5sum(filepath) != source_md5:
            raise RuntimeError('Source GeoPackage changed while building county allocations.')
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache_path.parent, prefix='.loadsite-') as temporary:
            temporary_path = Path(temporary, 'allocations.sqlite')
            with closing(sqlite3.connect(temporary_path)) as connection:
                allocations.to_sql('allocations', connection, index=False)
                pd.DataFrame({'signature': [json.dumps(signature)]}).to_sql(
                    'metadata', connection, index=False,
                )
            temporary_path.replace(cache_path)
        logger.info('Wrote county allocation cache: %s', cache_path)

    fractions = allocations['area_fraction']
    if (
        allocations.duplicated(['site_id', 'FIPS']).any()
        or not allocations['site_id'].isin(sites['site_id']).all()
        or (~np.isfinite(fractions) | (fractions <= 0) | (fractions > 1)).any()
        or not np.isclose(
            allocations.groupby('site_id')['area_fraction'].sum(), 1, rtol=1e-8, atol=1e-8,
        ).all()
    ):
        raise ValueError(f'Invalid county allocation fractions in cache: {cache_path}')
    matched = sites.merge(allocations, on='site_id', how='inner', validate='one_to_many')
    matched[capacity] *= matched['area_fraction']
    partial = matched.loc[matched['coverage_fraction'] < 1 - 1e-8, 'site_id'].nunique()
    if partial:
        logger.warning(
            '%s partially county-covered cells: preserving their full developable capacity '
            'using shares of covered area.', partial,
        )
    unmatched = sites.loc[~sites['site_id'].isin(allocations['site_id'])].copy()
    if not unmatched.empty:
        logger.warning(
            '%s cells (%g MW) have no county overlap; retaining them in the national '
            'percentile population. Supply-curve construction will reject them if eligible.',
            len(unmatched), unmatched[capacity].sum(),
        )
        unmatched['FIPS'] = pd.NA
    result = pd.concat(
        [matched[sites.columns.tolist() + ['FIPS']], unmatched], ignore_index=True,
    )
    logger.info(
        'Read %s positive-capacity cells into %s county-allocation rows.',
        len(sites), len(result),
    )
    return result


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
    cache_path=None,
    counties=None,
):
    """Read GeoPackage or legacy HDF sites and convert constant 2035 USD costs.

    GeoPackage input requires an explicit SQLite ``cache_path``. Optional
    ``counties`` supplies FIPS polygons instead of the standard ReEDS boundaries.
    """
    if Path(filepath).suffix.lower() == '.gpkg':
        if cache_path is None:
            raise ValueError('Direct GeoPackage ingestion requires an explicit cache_path.')
        sites = read_geopackage_sites(filepath, cache_path=cache_path, counties=counties)
    else:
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
        if not source.is_absolute() or source.suffix.lower() != '.gpkg':
            raise ValueError('GSw_LoadSiteDevFile must be an absolute GeoPackage path.')
        cache = (
            source.parent / 'reeds_inputs' / 'loadsite_county_allocations.sqlite'
            if sw.GSw_LoadSiteDevCache == 'auto' else Path(sw.GSw_LoadSiteDevCache)
        )
        if not cache.is_absolute():
            raise ValueError('GSw_LoadSiteDevCache must be auto or an absolute path.')
        county2zone = reeds.io.get_county2zone(GSw_ZoneSet=sw.GSw_ZoneSet).copy()
        county2zone.update(reeds.io.get_county2zone(case))
        regions = reeds.io.read_input(case, 'r').squeeze(1).tolist()
        curve, cutoff = read_supply_curve(
            source, county2zone, regions,
            dollar_year=int(sw.dollar_year),
            cost_case=sw.GSw_LoadSiteDevCostCase,
            min_percentile=float(sw.GSw_LoadSiteDevPercentile),
            cache_path=cache,
        )
        with closing(sqlite3.connect(cache.resolve().as_uri() + '?mode=ro', uri=True)) as connection:
            signature = json.loads(connection.execute('SELECT signature FROM metadata').fetchone()[0])
        provenance.update({
            'source': str(source.resolve()),
            'cache': str(cache.resolve()),
            'signature': signature,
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
