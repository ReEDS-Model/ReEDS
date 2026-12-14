import argparse
import calendar
from pathlib import Path

import numpy as np
import pandas as pd

RAW_COLUMNS = {
    'Balancing Authority': 'ba',
    'Directly Interconnected Balancing Authority': 'diba',
    'Interchange (MW)': 'mw',
    'UTC Time at End of Hour': 'time_utc_end',
}
PAIR_YEAR = ['first', 'second', 'rule', 'year']
SUM_COLUMNS = [
    'hours_used',
    'mwh_first_to_second_used',
    'mwh_second_to_first_used',
    'hours_used_one_report',
    'mwh_gross_used_one_report',
    'hours_both',
    'hours_first_only',
    'hours_second_only',
    'mwh_net_first_report',
    'mwh_net_second_report',
    'mwh_abs_difference',
    'mwh_first_to_second_average',
    'mwh_second_to_first_average',
]


def read_interchange(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=list(RAW_COLUMNS), thousands=',')
    df = df.rename(columns=RAW_COLUMNS)
    df['time_utc_end'] = pd.to_datetime(df['time_utc_end'], format='%m/%d/%Y %I:%M:%S %p')
    return df


def find_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    is_duplicate = df.duplicated(['ba', 'diba', 'time_utc_end'], keep=False)
    return df.loc[is_duplicate]


def hourly_pair_table(df: pd.DataFrame) -> pd.DataFrame:
    reported = df.dropna(subset=['mw']).copy()
    reported['first'] = reported[['ba', 'diba']].min(axis=1)
    reported['second'] = reported[['ba', 'diba']].max(axis=1)
    reporter_is_first = reported['ba'] == reported['first']
    reported['reporter'] = np.where(reporter_is_first, 'first_report', 'second_report')
    reported['mw_first_to_second'] = np.where(reporter_is_first, reported['mw'], -reported['mw'])
    hourly = reported.pivot(
        index=['first', 'second', 'time_utc_end'],
        columns='reporter',
        values='mw_first_to_second',
    )
    for column in ['first_report', 'second_report']:
        if column not in hourly.columns:
            raise ValueError(f'No rows at all for {column}')
    return hourly.reset_index()


def pair_year_stats(hourly: pd.DataFrame, neighbour_report_only: list[str]) -> pd.DataFrame:
    hour_start = hourly['time_utc_end'] - pd.Timedelta(hours=1)
    has_first = hourly['first_report'].notna()
    has_second = hourly['second_report'].notna()
    has_both = has_first & has_second
    average = (hourly['first_report'] + hourly['second_report']) / 2

    first_ignored = hourly['first'].isin(neighbour_report_only)
    second_ignored = hourly['second'].isin(neighbour_report_only)
    both_ignored = first_ignored & second_ignored
    if both_ignored.any():
        pairs = hourly.loc[both_ignored, ['first', 'second']].drop_duplicates()
        raise ValueError(
            'Both BAs of a pair are listed as neighbour-report-only, so no report is left: '
            f'{pairs.values.tolist()}'
        )
    rule = np.select(
        [first_ignored, second_ignored],
        ['second_report_only', 'first_report_only'],
        default='average',
    )
    single_report = hourly['first_report'].where(has_first, hourly['second_report'])
    used = average.where(has_both, single_report)
    used = used.where(~first_ignored, hourly['second_report'])
    used = used.where(~second_ignored, hourly['first_report'])
    has_used = used.notna()
    used_one_report = has_used & ~has_both

    stats = pd.DataFrame({
        'first': hourly['first'],
        'second': hourly['second'],
        'rule': rule,
        'year': hour_start.dt.year,
        'hours_used': has_used.astype(int),
        'mwh_first_to_second_used': used.clip(lower=0).where(has_used, 0),
        'mwh_second_to_first_used': (-used).clip(lower=0).where(has_used, 0),
        'hours_used_one_report': used_one_report.astype(int),
        'mwh_gross_used_one_report': used.abs().where(used_one_report, 0),
        'hours_both': has_both.astype(int),
        'hours_first_only': (has_first & ~has_second).astype(int),
        'hours_second_only': (has_second & ~has_first).astype(int),
        'mwh_net_first_report': hourly['first_report'].where(has_both, 0),
        'mwh_net_second_report': hourly['second_report'].where(has_both, 0),
        'mwh_abs_difference': (hourly['first_report'] - hourly['second_report']).abs().where(has_both, 0),
        'mwh_first_to_second_average': average.clip(lower=0).where(has_both, 0),
        'mwh_second_to_first_average': (-average).clip(lower=0).where(has_both, 0),
    })
    return stats.groupby(PAIR_YEAR, as_index=False)[SUM_COLUMNS].sum()


def hours_in_year(year: int) -> int:
    if calendar.isleap(year):
        return 8784
    return 8760


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('raw_dir', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--neighbour-report-only', nargs='*', required=True, metavar='BA')
    args = parser.parse_args()

    paths = sorted(args.raw_dir.glob('EIA930_INTERCHANGE_*.csv'))
    if not paths:
        raise FileNotFoundError(f'No EIA930_INTERCHANGE_*.csv files in {args.raw_dir}')
    if not args.out_dir.is_dir():
        raise NotADirectoryError(args.out_dir)

    per_file_rows = []
    for path in paths:
        print(f'Reading {path.name}')
        per_file_rows.append(read_interchange(path).assign(file=path.name))
    all_rows = pd.concat(per_file_rows, ignore_index=True)

    duplicates = find_duplicates(all_rows)
    if len(duplicates) > 0:
        duplicates_path = args.out_dir / 'eia930_duplicate_rows.csv'
        duplicates.to_csv(duplicates_path, index=False)
        raise ValueError(
            f'{len(duplicates)} rows share a BA, neighbour and UTC hour with another row. '
            f'Rows written to {duplicates_path}. No statistics were written.'
        )

    known_bas = set(all_rows['ba']) | set(all_rows['diba'])
    unknown_bas = sorted(set(args.neighbour_report_only) - known_bas)
    if unknown_bas:
        raise ValueError(f'--neighbour-report-only names BAs that are not in the data: {unknown_bas}')

    stats = pair_year_stats(hourly_pair_table(all_rows), args.neighbour_report_only)
    stats['hours_in_year'] = stats['year'].map(hours_in_year)
    stats['share_hours_used'] = stats['hours_used'] / stats['hours_in_year']
    stats['share_hours_both'] = stats['hours_both'] / stats['hours_in_year']
    gross_average = stats['mwh_first_to_second_average'] + stats['mwh_second_to_first_average']
    stats['difference_over_gross'] = stats['mwh_abs_difference'] / gross_average

    stats_path = args.out_dir / 'eia930_pair_year_stats.csv'
    stats.to_csv(stats_path, index=False)
    print(f'Wrote {stats_path} ({len(stats)} pair-years)')


if __name__ == '__main__':
    main()
