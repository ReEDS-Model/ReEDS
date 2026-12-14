import argparse
import urllib.request
from pathlib import Path

EIA930_URL = (
    'https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/'
    'EIA930_INTERCHANGE_{year}_{half}.csv'
)
SEDS_URL = 'https://www.eia.gov/state/seds/sep_use/total/csv/use_all_phy.csv'
HALVES = ['Jan_Jun', 'Jul_Dec']


def list_periods(first_period: str, last_period: str) -> list[tuple[int, str]]:
    first_year, first_half = split_period(first_period)
    last_year, last_half = split_period(last_period)
    periods = []
    for year in range(first_year, last_year + 1):
        for half in HALVES:
            before_first = year == first_year and HALVES.index(half) < HALVES.index(first_half)
            after_last = year == last_year and HALVES.index(half) > HALVES.index(last_half)
            if before_first or after_last:
                continue
            periods.append((year, half))
    return periods


def split_period(period: str) -> tuple[int, str]:
    year_text, half = period.split('_', maxsplit=1)
    if half not in HALVES:
        raise ValueError(f'Period {period} must end in one of {HALVES}')
    return int(year_text), half


def download(url: str, path: Path) -> None:
    if path.exists():
        print(f'Already present, not downloaded again: {path.name}')
        return
    partial_path = path.with_name(path.name + '.part')
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(request, timeout=600) as response:
        reported_length = response.headers['Content-Length']
        with open(partial_path, 'wb') as partial_file:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                partial_file.write(block)
    written_bytes = partial_path.stat().st_size
    if written_bytes == 0:
        raise IOError(f'{path.name}: the server sent no data')
    if reported_length is None:
        size_note = 'server reported no size, so the size was not checked'
    elif written_bytes != int(reported_length):
        raise IOError(
            f'{path.name}: wrote {written_bytes} bytes but the server reported {reported_length}'
        )
    else:
        size_note = 'size matches the server'
    partial_path.rename(path)
    print(f'Downloaded {path.name} ({written_bytes} bytes; {size_note})')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('raw_dir', type=Path)
    parser.add_argument('first_period')
    parser.add_argument('last_period')
    args = parser.parse_args()

    if not args.raw_dir.is_dir():
        raise NotADirectoryError(args.raw_dir)

    for year, half in list_periods(args.first_period, args.last_period):
        url = EIA930_URL.format(year=year, half=half)
        download(url, args.raw_dir / url.rsplit('/', maxsplit=1)[1])
    download(SEDS_URL, args.raw_dir / 'seds_use_all_phy.csv')


if __name__ == '__main__':
    main()
