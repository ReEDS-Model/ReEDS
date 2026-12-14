import argparse
from pathlib import Path

import numpy as np
import pandas as pd

REGION_YEAR = ['region_a', 'region_b', 'year']


def read_mapping(path: Path) -> pd.DataFrame:
    mapping = pd.read_csv(path, keep_default_na=False)
    duplicated = mapping.loc[mapping['ba'].duplicated(), 'ba'].tolist()
    if duplicated:
        raise ValueError(f'BAs listed more than once in {path}: {duplicated}')
    usa_without_region = mapping.loc[(mapping['country'] == 'USA') & (mapping['transreg'] == ''), 'ba']
    if len(usa_without_region) > 0:
        raise ValueError(f'USA BAs with no transreg in {path}: {usa_without_region.tolist()}')
    foreign_with_region = mapping.loc[(mapping['country'] != 'USA') & (mapping['transreg'] != ''), 'ba']
    if len(foreign_with_region) > 0:
        raise ValueError(f'Foreign BAs with a transreg in {path}: {foreign_with_region.tolist()}')
    return mapping


def attach_regions(stats: pd.DataFrame, mapping: pd.DataFrame) -> pd.DataFrame:
    known_bas = set(mapping['ba'])
    unmapped = sorted((set(stats['first']) | set(stats['second'])) - known_bas)
    if unmapped:
        raise ValueError(f'BAs in the statistics that are not in the mapping: {unmapped}')
    region_of = mapping.set_index('ba')['transreg']
    with_regions = stats.copy()
    with_regions['first_region'] = with_regions['first'].map(region_of)
    with_regions['second_region'] = with_regions['second'].map(region_of)
    return with_regions


def transreg_year_stats(with_regions: pd.DataFrame) -> pd.DataFrame:
    is_foreign = (with_regions['first_region'] == '') | (with_regions['second_region'] == '')
    is_internal = with_regions['first_region'] == with_regions['second_region']
    crossing = with_regions.loc[~is_foreign & ~is_internal].copy()

    first_is_a = crossing['first_region'] < crossing['second_region']
    crossing['region_a'] = np.where(first_is_a, crossing['first_region'], crossing['second_region'])
    crossing['region_b'] = np.where(first_is_a, crossing['second_region'], crossing['first_region'])
    crossing['mwh_a_to_b'] = np.where(
        first_is_a, crossing['mwh_first_to_second_used'], crossing['mwh_second_to_first_used']
    )
    crossing['mwh_b_to_a'] = np.where(
        first_is_a, crossing['mwh_second_to_first_used'], crossing['mwh_first_to_second_used']
    )
    crossing['ba_pairs'] = 1
    crossing['ba_pairs_no_hours_used'] = (crossing['hours_used'] == 0).astype(int)
    crossing['mwh_gross_average'] = (
        crossing['mwh_first_to_second_average'] + crossing['mwh_second_to_first_average']
    )

    grouped = crossing.groupby(REGION_YEAR, as_index=False).agg(
        mwh_a_to_b=('mwh_a_to_b', 'sum'),
        mwh_b_to_a=('mwh_b_to_a', 'sum'),
        ba_pairs=('ba_pairs', 'sum'),
        ba_pairs_no_hours_used=('ba_pairs_no_hours_used', 'sum'),
        min_share_hours_used=('share_hours_used', 'min'),
        mwh_gross_used_one_report=('mwh_gross_used_one_report', 'sum'),
        mwh_abs_difference=('mwh_abs_difference', 'sum'),
        mwh_gross_average=('mwh_gross_average', 'sum'),
    )
    grouped['share_gross_from_one_report'] = grouped['mwh_gross_used_one_report'] / (
        grouped['mwh_a_to_b'] + grouped['mwh_b_to_a']
    )
    grouped['difference_over_gross'] = grouped['mwh_abs_difference'] / grouped['mwh_gross_average']
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('pair_year_stats', type=Path)
    parser.add_argument('mapping', type=Path)
    parser.add_argument('out_dir', type=Path)
    args = parser.parse_args()

    if not args.out_dir.is_dir():
        raise NotADirectoryError(args.out_dir)

    stats = pd.read_csv(args.pair_year_stats)
    mapping = read_mapping(args.mapping)
    with_regions = attach_regions(stats, mapping)
    grouped = transreg_year_stats(with_regions)

    out_path = args.out_dir / 'eia930_transreg_year_stats.csv'
    grouped.to_csv(out_path, index=False)
    print(f'Wrote {out_path} ({len(grouped)} transreg pair-years)')


if __name__ == '__main__':
    main()
