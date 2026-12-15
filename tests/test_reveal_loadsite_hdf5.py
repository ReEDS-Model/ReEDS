import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from hourlize.reveal2reeds import write_loadsite_development_hdf5 as prepare
from reeds.input_processing import writeloadsupplycurves


@pytest.fixture
def geopackage(tmp_path):
    cells = gpd.GeoDataFrame({
        'sc_point_gid': [1, 2],
        'developable_capacity_mw': [100., 200.],
        'suitability_score': [0.9, 0.1],
        **{
            f'data_center_costs_{case}_2035_dollar_mill_per_mw': [cost, cost + 1]
            for case, cost in [('low', 2.), ('mid', 3.), ('high', 4.)]
        },
    }, geometry=[box(0, 0, 2, 2), box(10, 0, 12, 2)], crs='EPSG:5070')
    counties = gpd.GeoDataFrame(
        {'FIPS': ['01001', '01003']},
        geometry=[box(0, 0, 0.5, 2), box(0.5, 0, 1, 2)], crs='EPSG:5070',
    )
    filepath = tmp_path / 'grid_combined.gpkg'
    cells.to_file(filepath, layer='grid_combined', driver='GPKG')
    return filepath, counties


def test_preparation_writes_county_allocated_hdf5(
    geopackage, tmp_path, caplog, monkeypatch,
):
    source, counties = geopackage
    before = source.read_bytes()
    output = tmp_path / 'sites.h5'
    sites = prepare.main(source, output, counties=counties)
    loaded = pd.read_hdf(output, key='sites')

    assert sites['developable_capacity_mw'].sum() == pytest.approx(300)
    assert loaded['developable_capacity_mw'].sum() == pytest.approx(300)
    assert loaded.loc[loaded.site_id == 1, 'FIPS'].tolist() == ['01001', '01003']
    assert loaded.loc[loaded.site_id == 1, 'developable_capacity_mw'].tolist() == [50, 50]
    assert loaded.loc[loaded.site_id == 2, 'FIPS'].tolist() == ['']
    assert loaded.loc[loaded.site_id == 1, 'cost_mid_usd2035_per_mw'].eq(3e6).all()
    assert 'preserving their full developable capacity' in caplog.text
    assert 'no county overlap' in caplog.text
    assert source.read_bytes() == before
    with pd.HDFStore(output, mode='r') as store:
        metadata = json.loads(store.get_storer('sites').attrs.provenance)
    assert metadata['source_geopackage'] == str(source.resolve())
    assert metadata['site_rows'] == 3
    assert not list(tmp_path.glob('*.sqlite'))
    monkeypatch.setattr(
        writeloadsupplycurves.reeds.io, 'get_inflatable',
        lambda: {(2035, 2004): 0.5},
    )
    county2zone = pd.Series(['west', 'east'], index=['01001', '01003'])
    curve, cutoff = writeloadsupplycurves.read_supply_curve(
        output, county2zone, ['west', 'east'], dollar_year=2004,
    )
    assert cutoff == pytest.approx(0.86)
    assert curve['cap_loadsite_dev'].tolist() == [50., 50.]
    assert curve['cost_loadsite_dev'].tolist() == [1.5e6, 1.5e6]


def test_county_allocations_are_recomputed_for_each_read(geopackage, monkeypatch):
    filepath, counties = geopackage
    builds = []
    real_build = prepare.build_county_allocations

    def spy(cells, boundaries):
        builds.append(len(cells))
        return real_build(cells, boundaries)

    monkeypatch.setattr(prepare, 'build_county_allocations', spy)
    for _ in range(2):
        prepare.read_geopackage_sites(filepath, counties=counties)
    assert len(builds) == 2

    changed = counties.copy()
    changed.loc[0, 'geometry'] = box(0, 0, 0.25, 2)
    sites, _ = prepare.read_geopackage_sites(filepath, counties=changed)
    assert len(builds) == 3
    np.testing.assert_allclose(
        sites.loc[sites.site_id == 1, 'developable_capacity_mw'], [100 / 3, 200 / 3],
    )

    updated = gpd.read_file(filepath, layer='grid_combined')
    updated['data_center_costs_mid_2035_dollar_mill_per_mw'] = 7.
    updated.to_file(filepath, layer='grid_combined', driver='GPKG')
    sites, _ = prepare.read_geopackage_sites(filepath, counties=changed)
    assert len(builds) == 4
    assert sites['cost_mid_usd2035_per_mw'].eq(7.e6).all()


def test_county_allocation_rejects_overlapping_boundaries(geopackage):
    filepath, counties = geopackage
    cells = gpd.read_file(filepath).rename(columns={'sc_point_gid': 'site_id'})
    counties['geometry'] = [box(0, 0, 2, 2), box(0, 0, 2, 2)]
    with pytest.raises(ValueError, match='overlapping boundaries'):
        prepare.build_county_allocations(cells, counties)


def test_county_allocation_rejects_missing_crs(geopackage):
    filepath, counties = geopackage
    cells = gpd.read_file(filepath).rename(columns={'sc_point_gid': 'site_id'})
    counties = counties.set_crs(None, allow_override=True)
    with pytest.raises(ValueError, match='must have a CRS'):
        prepare.build_county_allocations(cells, counties)
