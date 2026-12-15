"""Prepare county-allocated large-load development sites from a reVeal GeoPackage."""

import argparse
import hashlib
import json
import logging
import sys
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
    """Allocate cells by county shares of covered area in equal-area EPSG:5070."""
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


def read_geopackage_sites(filepath, *, counties=None):
    """Read reVeal cells and return their capacity allocated to intersecting counties."""
    filepath = Path(filepath).resolve()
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
    cells = gpd.read_file(
        filepath, layer='grid_combined', columns=['sc_point_gid'],
        where='developable_capacity_mw > 0',
    ).rename(columns={'sc_point_gid': 'site_id'})
    allocations = build_county_allocations(cells, counties)
    if reeds.remote.get_md5sum(filepath) != source_md5:
        raise RuntimeError('Source GeoPackage changed while building county allocations.')

    fractions = allocations['area_fraction']
    if (
        allocations.duplicated(['site_id', 'FIPS']).any()
        or not allocations['site_id'].isin(sites['site_id']).all()
        or (~np.isfinite(fractions) | (fractions <= 0) | (fractions > 1)).any()
        or not np.isclose(
            allocations.groupby('site_id')['area_fraction'].sum(), 1, rtol=1e-8, atol=1e-8,
        ).all()
    ):
        raise ValueError('Invalid county allocation fractions.')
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
        unmatched['FIPS'] = ''
    result = pd.concat(
        [matched[sites.columns.tolist() + ['FIPS']], unmatched], ignore_index=True,
    )
    logger.info(
        'Read %s positive-capacity cells into %s county-allocation rows.',
        len(sites), len(result),
    )
    return result, signature


def write_site_hdf5(sites, output, provenance):
    """Write county-allocated site rows and provenance to an HDF5 table."""
    output = Path(output).resolve()
    if output.suffix.lower() not in ('.h5', '.hdf', '.hdf5'):
        raise ValueError('Output path must have an HDF5 extension.')
    output.parent.mkdir(parents=True, exist_ok=True)
    sites = sites.copy()
    sites['FIPS'] = sites['FIPS'].fillna('').astype(str)
    with TemporaryDirectory(dir=output.parent, prefix='.loadsite-') as temporary:
        temporary_path = Path(temporary, output.name)
        with pd.HDFStore(temporary_path, mode='w', complevel=9, complib='zlib') as store:
            store.put('sites', sites, format='table', index=False)
            store.get_storer('sites').attrs.provenance = json.dumps(provenance, sort_keys=True)
        temporary_path.replace(output)
    return output


def main(source, output, counties=None):
    source = Path(source).resolve()
    output = Path(output).resolve()
    sites, signature = read_geopackage_sites(source, counties=counties)
    provenance = {
        'source_geopackage': str(source),
        'signature': signature,
        'site_rows': len(sites),
        'capacity_mw': float(sites['developable_capacity_mw'].sum()),
    }
    write_site_hdf5(sites, output, provenance)
    print(f'Wrote {len(sites):,} county-allocated site rows to {output}')
    return sites


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', help='reVeal GeoPackage path')
    parser.add_argument('output', help='output county-allocated HDF5 path')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    main(args.source, args.output)
