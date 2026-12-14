import argparse
from pathlib import Path

import pandas as pd

MERGED_INTO = {'DC': 'MD'}
NOT_IN_REEDS = ['AK', 'HI']


def to_reeds_states(seds: pd.DataFrame, reeds_states: set[str]) -> pd.DataFrame:
    absent = sorted(set(NOT_IN_REEDS + list(MERGED_INTO)) - set(seds['st']))
    if absent:
        raise ValueError(f'SEDS table has no rows for {absent}')
    kept = seds.loc[~seds['st'].isin(NOT_IN_REEDS)].copy()
    kept['st'] = kept['st'].replace(MERGED_INTO)
    unknown = sorted(set(kept['st']) - reeds_states)
    if unknown:
        raise ValueError(f'SEDS states that are not ReEDS states: {unknown}')
    missing = sorted(reeds_states - set(kept['st']))
    if missing:
        raise ValueError(f'ReEDS states with no SEDS row: {missing}')
    summed = kept.groupby(['st', 'year'], as_index=False)['net_interstate_import_mwh'].sum()
    years = sorted(summed['year'].unique())
    counts = summed.groupby('st')['year'].count()
    incomplete = sorted(counts.index[counts != len(years)])
    if incomplete:
        raise ValueError(f'States that do not have every year in {years}: {incomplete}')
    return summed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('seds_state_net_trade', type=Path)
    parser.add_argument('reeds_hierarchy', type=Path)
    parser.add_argument('out_csv', type=Path)
    args = parser.parse_args()

    if not args.out_csv.parent.is_dir():
        raise NotADirectoryError(args.out_csv.parent)

    seds = pd.read_csv(args.seds_state_net_trade)
    reeds_states = set(pd.read_csv(args.reeds_hierarchy, usecols=['st'])['st'])
    trade = to_reeds_states(seds, reeds_states)
    trade = trade.rename(columns={'year': 't', 'net_interstate_import_mwh': 'net_import_mwh'})
    trade = trade.sort_values(['st', 't'])
    trade.to_csv(args.out_csv, index=False, lineterminator='\n')
    print(f'Wrote {args.out_csv} ({len(trade)} rows)')


if __name__ == '__main__':
    main()
