import argparse
from pathlib import Path

import pandas as pd

BOUNDARY = ['region_a', 'region_b']
OUT_COLUMNS = {
    'region_a': 'transreg_a',
    'region_b': 'transreg_b',
    'year': 't',
    'mwh_a_to_b': 'mwh_a_to_b',
    'mwh_b_to_a': 'mwh_b_to_a',
}


def select_years(stats: pd.DataFrame, first_year: int, last_year: int) -> pd.DataFrame:
    in_range = stats.loc[stats['year'].between(first_year, last_year)]
    expected_years = set(range(first_year, last_year + 1))
    for boundary, rows in in_range.groupby(BOUNDARY):
        missing_years = sorted(expected_years - set(rows['year']))
        if missing_years:
            raise ValueError(f'Boundary {boundary} has no row for years {missing_years}')
    boundaries_in_range = set(map(tuple, in_range[BOUNDARY].drop_duplicates().values))
    all_boundaries = set(map(tuple, stats[BOUNDARY].drop_duplicates().values))
    outside_only = sorted(all_boundaries - boundaries_in_range)
    if outside_only:
        raise ValueError(f'Boundaries with data only outside {first_year}-{last_year}: {outside_only}')
    return in_range


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('transreg_year_stats', type=Path)
    parser.add_argument('out_csv', type=Path)
    parser.add_argument('first_year', type=int)
    parser.add_argument('last_year', type=int)
    args = parser.parse_args()

    if not args.out_csv.parent.is_dir():
        raise NotADirectoryError(args.out_csv.parent)

    stats = pd.read_csv(args.transreg_year_stats)
    selected = select_years(stats, args.first_year, args.last_year)
    trade = selected[list(OUT_COLUMNS)].rename(columns=OUT_COLUMNS)
    trade = trade.sort_values(['transreg_a', 'transreg_b', 't'])
    trade.to_csv(args.out_csv, index=False)
    print(f'Wrote {args.out_csv} ({len(trade)} rows)')


if __name__ == '__main__':
    main()
