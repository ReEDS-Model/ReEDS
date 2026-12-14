import json
import sqlite3
from contextlib import closing

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from reeds.input_processing import writeloadsupplycurves


@pytest.fixture
def sites():
    return pd.DataFrame({
        'site_id': ['a', 'b', 'c', 'd', 'e'],
        'FIPS': ['01001', '01003', '01005', '01007', '01009'],
        'developable_capacity_mw': [1000., 20., 30., 40., 50.],
        'suitability_score': [0.1, 0.3, 0.5, 0.7, 0.9],
        'cost_low_usd2035_per_mw': [1.e6, 2.e6, 1.e6, 3.e6, 4.e6],
        'cost_mid_usd2035_per_mw': [2.e6, 3.e6, 2.e6, 4.e6, 5.e6],
        'cost_high_usd2035_per_mw': [3.e6, 4.e6, 3.e6, 5.e6, 6.e6],
    })


@pytest.fixture
def county2zone(sites):
    return pd.Series(['west', 'west', 'west', 'east', 'east'], index=sites['FIPS'])


def test_default_national_percentile(sites, county2zone):
    curve, cutoff = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=0.5,
    )
    assert cutoff == pytest.approx(0.86)
    expected = pd.DataFrame({
        'r': ['east'],
        'ldbin': ['bin1'],
        'cap_loadsite_dev': [50.],
        'cost_loadsite_dev': [2.5e6],
    })
    pd.testing.assert_frame_equal(curve, expected)


def test_national_percentile_and_cost_bins(sites, county2zone):
    curve, cutoff = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=0.5, min_percentile=5,
    )
    assert cutoff == pytest.approx(0.14)
    expected = pd.DataFrame({
        'r': ['east', 'east', 'west', 'west'],
        'ldbin': ['bin1', 'bin2', 'bin1', 'bin2'],
        'cap_loadsite_dev': [40., 50., 30., 20.],
        'cost_loadsite_dev': [2.e6, 2.5e6, 1.e6, 1.5e6],
    })
    pd.testing.assert_frame_equal(curve, expected)

    west, west_cutoff = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west'], cost_multiplier=0.5, min_percentile=5,
    )
    assert west_cutoff == cutoff
    pd.testing.assert_frame_equal(
        west, curve.loc[curve.r == 'west'].reset_index(drop=True),
    )


def test_grouping_uses_rounded_converted_costs_within_each_region(sites, county2zone):
    sites['cost_mid_usd2035_per_mw'] = [20.001, 20.002, 20.004, 20.001, 20.009]
    curve, _ = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=2, min_percentile=0,
    )
    expected = pd.DataFrame({
        'r': ['east', 'east', 'west', 'west'],
        'ldbin': ['bin1', 'bin2', 'bin1', 'bin2'],
        'cap_loadsite_dev': [40., 50., 1020., 30.],
        'cost_loadsite_dev': [40., 40.02, 40., 40.01],
    })
    pd.testing.assert_frame_equal(curve, expected)


def test_split_cells_are_counted_once_and_equal_cost_capacity_is_preserved(sites, county2zone):
    sites.loc[1, 'cost_mid_usd2035_per_mw'] = 2.e6
    split = sites.iloc[[2]].copy()
    split['FIPS'] = '01003'
    split['developable_capacity_mw'] = 10.
    sites.loc[2, 'developable_capacity_mw'] -= 10.
    split_sites = pd.concat([sites, split], ignore_index=True)

    curve, cutoff = writeloadsupplycurves.build_supply_curve(
        split_sites, county2zone, ['west', 'east'], cost_multiplier=1,
        min_percentile=50,
    )
    assert cutoff == 0.5
    assert curve['cap_loadsite_dev'].sum() == 120.
    west = curve.loc[curve.r == 'west']
    assert west['cap_loadsite_dev'].tolist() == [30.]
    assert west['cost_loadsite_dev'].tolist() == [2.e6]

    curve, _ = writeloadsupplycurves.build_supply_curve(
        split_sites, county2zone, ['west'], cost_multiplier=1,
        min_percentile=0,
    )
    assert curve['cap_loadsite_dev'].tolist() == [1050.]


@pytest.mark.parametrize(
    'percentile,expected_capacity', [(0, 1140.), (25, 1140.), (100, 50.)],
)
def test_percentile_endpoints_and_ties(sites, county2zone, percentile, expected_capacity):
    sites.loc[1, 'suitability_score'] = 0.1
    curve, _ = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=1,
        min_percentile=percentile,
    )
    assert curve['cap_loadsite_dev'].sum() == expected_capacity


@pytest.mark.parametrize('cost_case,expected', [('low', 1.e6), ('mid', 2.e6), ('high', 3.e6)])
def test_cost_case_selection(sites, county2zone, cost_case, expected):
    curve, _ = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west'], cost_multiplier=1, cost_case=cost_case,
        min_percentile=5,
    )
    assert curve.iloc[0]['cost_loadsite_dev'] == expected


def test_zero_capacity_rows_do_not_affect_percentile(sites, county2zone):
    sites.loc[0, ['developable_capacity_mw', 'suitability_score']] = [0, np.nan]
    curve, cutoff = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=1, min_percentile=0,
    )
    assert cutoff == 0.3
    assert curve['cap_loadsite_dev'].sum() == 140.


def test_small_capacities_and_zero_cost_are_preserved(sites, county2zone):
    sites.loc[2, ['developable_capacity_mw', 'cost_mid_usd2035_per_mw']] = [0.0004, 0.]
    curve, _ = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west'], cost_multiplier=0.5, min_percentile=5,
    )
    assert curve['cap_loadsite_dev'].tolist() == [0.0004, 20.]
    assert curve['cost_loadsite_dev'].tolist() == [0., 1.5e6]


@pytest.mark.parametrize(
    'column,value,match',
    [
        ('developable_capacity_mw', -1., 'capacity must be finite'),
        ('developable_capacity_mw', np.nan, 'capacity must be finite'),
        ('suitability_score', np.inf, 'finite suitability'),
        ('FIPS', '1001', 'five-digit'),
        ('site_id', None, 'site IDs'),
        ('cost_mid_usd2035_per_mw', np.nan, 'invalid site IDs'),
        ('cost_mid_usd2035_per_mw', -1., 'invalid site IDs'),
    ],
)
def test_invalid_site_data_is_rejected(sites, county2zone, column, value, match):
    sites.loc[4, column] = value
    with pytest.raises(ValueError, match=match):
        writeloadsupplycurves.build_supply_curve(
            sites, county2zone, ['west', 'east'], cost_multiplier=1,
        )


@pytest.mark.parametrize(
    'column,value', [('suitability_score', 0.6), ('cost_high_usd2035_per_mw', 9.e6)],
)
def test_duplicate_allocations_and_inconsistent_splits_are_rejected(
    sites, county2zone, column, value,
):
    duplicate = pd.concat([sites, sites.iloc[[2]]], ignore_index=True)
    with pytest.raises(ValueError, match='double-count'):
        writeloadsupplycurves.build_supply_curve(
            duplicate, county2zone, ['west'], cost_multiplier=1,
        )
    duplicate.loc[5, 'FIPS'] = '01003'
    duplicate.loc[5, column] = value
    with pytest.raises(ValueError, match='matching scores and costs'):
        writeloadsupplycurves.build_supply_curve(
            duplicate, county2zone, ['west'], cost_multiplier=1,
        )


def test_missing_county_mapping_and_empty_selection_are_rejected(sites, county2zone):
    with pytest.raises(ValueError, match='counties missing'):
        writeloadsupplycurves.build_supply_curve(
            sites, county2zone.drop('01009'), ['west'], cost_multiplier=1,
        )
    with pytest.raises(ValueError, match='No eligible'):
        writeloadsupplycurves.build_supply_curve(
            sites, county2zone, ['west'], cost_multiplier=1, min_percentile=100,
        )


@pytest.mark.parametrize('percentile', [-1, 101, np.nan])
def test_invalid_percentile_is_rejected(sites, county2zone, percentile):
    with pytest.raises(ValueError, match='percentile must be'):
        writeloadsupplycurves.build_supply_curve(
            sites, county2zone, ['west'], cost_multiplier=1, min_percentile=percentile,
        )


def test_hdf_reader_converts_dollars(sites, county2zone, tmp_path, monkeypatch):
    filepath = tmp_path / 'loadsite_development.h5'
    sites.to_hdf(filepath, key='sites', format='table')
    monkeypatch.setattr(writeloadsupplycurves.reeds.io, 'get_inflatable', lambda: {(2035, 2004): 0.5})
    actual, cutoff = writeloadsupplycurves.read_supply_curve(
        filepath, county2zone, ['west', 'east'], dollar_year=2004,
    )
    expected, expected_cutoff = writeloadsupplycurves.build_supply_curve(
        sites, county2zone, ['west', 'east'], cost_multiplier=0.5,
    )
    pd.testing.assert_frame_equal(actual, expected)
    assert cutoff == expected_cutoff
    assert cutoff == pytest.approx(0.86)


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


def test_direct_geopackage_conserves_capacity_and_converts_costs(
    geopackage, tmp_path, monkeypatch, caplog,
):
    filepath, counties = geopackage
    before = filepath.read_bytes()
    cache_path = tmp_path / 'county_allocations.sqlite'
    monkeypatch.setattr(writeloadsupplycurves.reeds.io, 'get_inflatable', lambda: {(2035, 2004): 0.5})
    county2zone = pd.Series(['west', 'east'], index=['01001', '01003'])
    curve, cutoff = writeloadsupplycurves.read_supply_curve(
        filepath, county2zone, ['west', 'east'], dollar_year=2004,
        cache_path=cache_path, counties=counties,
    )
    assert cutoff == pytest.approx(0.86)
    assert curve['cap_loadsite_dev'].tolist() == [50., 50.]
    assert curve['cost_loadsite_dev'].tolist() == [1.5e6, 1.5e6]
    assert filepath.read_bytes() == before
    assert 'preserving their full developable capacity' in caplog.text
    assert 'no county overlap' in caplog.text

    sites = writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=counties)
    assert sites['developable_capacity_mw'].sum() == 300.
    with pytest.raises(ValueError, match='no county overlap'):
        writeloadsupplycurves.build_supply_curve(
            sites, county2zone, ['west', 'east'], cost_multiplier=1, min_percentile=0,
        )


def test_county_allocation_cache_reuses_and_invalidates(geopackage, tmp_path, monkeypatch):
    filepath, counties = geopackage
    cache_path = tmp_path / 'allocations.sqlite'
    builds = []
    real_build = writeloadsupplycurves.build_county_allocations

    def spy(cells, boundaries):
        builds.append(len(cells))
        return real_build(cells, boundaries)

    monkeypatch.setattr(writeloadsupplycurves, 'build_county_allocations', spy)
    for _ in range(2):
        writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=counties)
    assert len(builds) == 1

    changed = counties.copy()
    changed.loc[0, 'geometry'] = box(0, 0, 0.25, 2)
    sites = writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=changed)
    assert len(builds) == 2
    np.testing.assert_allclose(
        sites.loc[sites.site_id == 1, 'developable_capacity_mw'], [100 / 3, 200 / 3],
    )

    updated = gpd.read_file(filepath, layer='grid_combined')
    updated['data_center_costs_mid_2035_dollar_mill_per_mw'] = 7.
    updated.to_file(filepath, layer='grid_combined', driver='GPKG')
    sites = writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=changed)
    assert len(builds) == 3
    assert sites['cost_mid_usd2035_per_mw'].eq(7.e6).all()


def test_invalid_cached_fractions_are_rejected(geopackage, tmp_path):
    filepath, counties = geopackage
    cache_path = tmp_path / 'allocations.sqlite'
    writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=counties)
    with closing(sqlite3.connect(cache_path)) as connection:
        connection.execute('UPDATE allocations SET area_fraction = area_fraction * 0.5')
        connection.commit()
    with pytest.raises(ValueError, match='Invalid county allocation fractions'):
        writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=cache_path, counties=counties)


def test_geopackage_cache_cannot_overwrite_source(geopackage):
    filepath, counties = geopackage
    before = filepath.read_bytes()
    with pytest.raises(ValueError, match='must not overwrite'):
        writeloadsupplycurves.read_geopackage_sites(filepath, cache_path=filepath, counties=counties)
    assert filepath.read_bytes() == before


def test_county_allocation_rejects_overlapping_boundaries(geopackage):
    filepath, counties = geopackage
    cells = gpd.read_file(filepath).rename(columns={'sc_point_gid': 'site_id'})
    counties['geometry'] = [box(0, 0, 2, 2), box(0, 0, 2, 2)]
    with pytest.raises(ValueError, match='overlapping boundaries'):
        writeloadsupplycurves.build_county_allocations(cells, counties)


def test_county_allocation_rejects_missing_crs(geopackage):
    filepath, counties = geopackage
    cells = gpd.read_file(filepath).rename(columns={'sc_point_gid': 'site_id'})
    counties = counties.set_crs(None, allow_override=True)
    with pytest.raises(ValueError, match='must have a CRS'):
        writeloadsupplycurves.build_county_allocations(cells, counties)


@pytest.fixture
def preprocessing_case(tmp_path, monkeypatch):
    case = tmp_path / 'case'
    (case / 'inputs_case').mkdir(parents=True)
    writeloadsupplycurves.reeds.io.write_to_inputs_h5(
        pd.Series(['selected']), 'r', case, gamstype='set',
    )
    sw = pd.Series({
        'GSw_LoadSiteDev': 0,
        'GSw_LoadSiteCF': 1,
        'GSw_LoadSiteDevFile': 'none',
        'GSw_LoadSiteDevCache': 'auto',
        'GSw_LoadSiteDevPercentile': 95,
        'GSw_LoadSiteDevCostCase': 'mid',
        'GSw_ZoneSet': 'test',
        'dollar_year': 2004,
    })
    monkeypatch.setattr(writeloadsupplycurves.reeds.io, 'get_switches', lambda case: sw)
    return case, sw


def test_disabled_preprocessing_does_not_read_source(preprocessing_case, monkeypatch):
    case, _ = preprocessing_case

    def unexpected_read(*args, **kwargs):
        raise AssertionError('Disabled development must not read a source file.')

    monkeypatch.setattr(writeloadsupplycurves, 'read_supply_curve', unexpected_read)
    curve = writeloadsupplycurves.main(case)
    assert curve.empty
    for key in ['ldbin', 'cap_loadsite_dev', 'cost_loadsite_dev']:
        assert writeloadsupplycurves.reeds.io.read_input(case, key).empty
    provenance = json.loads((case / 'inputs_case' / 'loadsite_development_source.json').read_text())
    assert provenance == {'enabled': False}


def test_preprocessing_writes_case_mapped_gams_inputs(
    geopackage, preprocessing_case, monkeypatch,
):
    case, sw = preprocessing_case
    source, counties = geopackage
    sw['GSw_LoadSiteDev'] = 1
    sw['GSw_LoadSiteDevFile'] = str(source)
    national = pd.Series(['west', 'east'], index=['01001', '01003'])
    case_mapping = pd.Series(['selected', 'selected'], index=national.index)
    monkeypatch.setattr(
        writeloadsupplycurves.reeds.io, 'get_county2zone',
        lambda case=None, **kwargs: national if case is None else case_mapping,
    )
    monkeypatch.setattr(
        writeloadsupplycurves.reeds.spatial, 'get_map', lambda *args, **kwargs: counties.set_index('FIPS'),
    )
    monkeypatch.setattr(writeloadsupplycurves.reeds.io, 'get_inflatable', lambda: {(2035, 2004): 0.5})
    curve = writeloadsupplycurves.main(case)
    assert curve['r'].tolist() == ['selected']
    assert curve['cap_loadsite_dev'].tolist() == [100.]
    assert curve['cost_loadsite_dev'].tolist() == [1.5e6]
    assert writeloadsupplycurves.reeds.io.read_input(case, 'cap_loadsite_dev')['Value'].tolist() == [100.]
    assert writeloadsupplycurves.reeds.io.read_input(case, 'cost_loadsite_dev')['Value'].tolist() == [1.5e6]
    provenance = json.loads((case / 'inputs_case' / 'loadsite_development_source.json').read_text())
    assert provenance['suitability_cutoff'] == pytest.approx(0.86)
    assert provenance['signature']['source_md5'] == writeloadsupplycurves.reeds.remote.get_md5sum(source)

    sw['GSw_LoadSiteDev'] = 0
    writeloadsupplycurves.main(case)
    assert writeloadsupplycurves.reeds.io.read_input(case, 'cap_loadsite_dev').empty


@pytest.mark.parametrize('capacity_factor', [0, 1.1])
def test_development_requires_active_valid_load_siting(preprocessing_case, capacity_factor):
    case, sw = preprocessing_case
    sw['GSw_LoadSiteDev'] = 1
    sw['GSw_LoadSiteCF'] = capacity_factor
    with pytest.raises(ValueError, match='requires 0 < GSw_LoadSiteCF <= 1'):
        writeloadsupplycurves.main(case)
