import argparse
from pathlib import Path

import pandas as pd

NET_INTERSTATE_FLOW = 'ELISP'
MWH_PER_MILLION_KWH = 1000


def read_net_interstate_flow(path: Path, first_year: int, last_year: int) -> pd.DataFrame:
    seds = pd.read_csv(path)
    year_columns = [str(year) for year in range(first_year, last_year + 1)]
    missing_columns = [column for column in year_columns if column not in seds.columns]
    if missing_columns:
        raise ValueError(f'Years not in {path}: {missing_columns}')

    is_state_row = (seds['MSN'] == NET_INTERSTATE_FLOW) & (seds['State'] != 'US')
    wide = seds.loc[is_state_row, ['State'] + year_columns]
    if len(wide) == 0:
        raise ValueError(f'No {NET_INTERSTATE_FLOW} rows in {path}')
    duplicated = wide.loc[wide['State'].duplicated(), 'State'].tolist()
    if duplicated:
        raise ValueError(f'States with more than one {NET_INTERSTATE_FLOW} row: {duplicated}')

    long = wide.melt(id_vars='State', var_name='year', value_name='million_kwh')
    missing_values = long.loc[long['million_kwh'].isna(), ['State', 'year']]
    if len(missing_values) > 0:
        raise ValueError(f'Missing {NET_INTERSTATE_FLOW} values: {missing_values.values.tolist()}')

    long['year'] = long['year'].astype(int)
    long['net_interstate_import_mwh'] = long['million_kwh'] * MWH_PER_MILLION_KWH
    long = long.rename(columns={'State': 'st'})
    return long[['st', 'year', 'net_interstate_import_mwh']].sort_values(['st', 'year'])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('seds_csv', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('first_year', type=int)
    parser.add_argument('last_year', type=int)
    args = parser.parse_args()

    if not args.out_dir.is_dir():
        raise NotADirectoryError(args.out_dir)

    net_trade = read_net_interstate_flow(args.seds_csv, args.first_year, args.last_year)
    out_path = args.out_dir / 'seds_state_net_interstate_trade.csv'
    net_trade.to_csv(out_path, index=False)
    print(f'Wrote {out_path} ({len(net_trade)} state-years)')


if __name__ == '__main__':
    main()
