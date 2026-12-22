"""
Functions relevant to the ReEDS-TEMPO linkage (GSw_TEMPO_Link = 1)

The GSw_LoadProfiles demand profiles already include EV load. Here we replace the
magnitude of that EV load with TEMPO's national transport electricity use, keeping the
hourly and regional shape from the profile:

    load = load + ev_load * (TEMPO national EV load / profile national EV load - 1)

- hourly_load.py writes the EV load in the demand profile (ev_load.h5, ev_load_ref.csv)
- hourly_writetimeseries.py writes it by timeslice (ev_load_allyear.csv)
- 2_temporal_params.gms and prep_data.py apply the adjustment. TEMPO's EV load
  (tempo_ev_loads.csv) changes between ReEDS-TEMPO iterations, so it has to be read there
  instead of during input processing.
"""

### Imports
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent.parent))
import reeds


#%% ===========================================================================
### --- FUNCTIONS ---
### ===========================================================================
def get_ev_load_filepath(sw) -> Path:
    """
    Get the path to the EV load included in the GSw_LoadProfiles demand profile
    (written by {TEMPO_int_dir}/prep_ev_load.py)
    """
    ev_dir = Path(sw['TEMPO_int_dir']) / 'ev_load'
    fpath = ev_dir / f"ev_load_{sw['GSw_LoadProfiles']}.h5"
    if not fpath.is_file():
        available = sorted(i.stem.replace('ev_load_', '') for i in ev_dir.glob('ev_load_*.h5'))
        raise FileNotFoundError(
            'GSw_TEMPO_Link=1 needs the EV load included in the demand profile, but there is '
            f"none for GSw_LoadProfiles={sw['GSw_LoadProfiles']} ({fpath}). "
            f'Available profiles: {available}'
        )
    return fpath


def get_state_ev_load(sw, years) -> pd.DataFrame:
    """
    Get hourly end-use EV load [MW] by state for the given model years, linearly
    interpolated between data years (as is done for total load in hourly_load.py).
    Model years before the first data year are dropped.
    """
    ev = reeds.io.read_file(get_ev_load_filepath(sw))
    data_years = sorted(ev.index.get_level_values('year').unique())
    if max(years) > max(data_years):
        raise ValueError(f'EV load ends in {max(data_years)} but the last model year is {max(years)}')
    dictout = {}
    for year in [y for y in years if y >= min(data_years)]:
        lo = max(y for y in data_years if y <= year)
        hi = min(y for y in data_years if y >= year)
        weight = 0 if hi == lo else (year - lo) / (hi - lo)
        dictout[year] = ev.loc[lo] * (1 - weight) + ev.loc[hi] * weight
    if not dictout:
        raise ValueError(f'No model years at or after the first EV load year ({min(data_years)})')
    return pd.concat(dictout, names=('year',))


def get_ev_load(inputs_case) -> pd.DataFrame:
    """
    Get busbar EV load [MW] in the demand profile, with (year, hour of year) index and
    model region columns
    """
    return reeds.io.read_file(Path(inputs_case, 'ev_load.h5'))


def get_ev_load_ratio(inputs_case) -> pd.Series:
    """
    Get the ratio of TEMPO to demand-profile national EV load by model year. Years without
    TEMPO data are left out.
    """
    totals = {
        key: pd.read_csv(Path(inputs_case, f'{fname}.csv')).set_index('*Year')['Total_MWh']
        for key, fname in [('tempo', 'tempo_ev_loads'), ('ref', 'ev_load_ref')]
    }
    return (totals['tempo'] / totals['ref']).dropna().rename('ratio')


def get_yearhour(index: pd.DatetimeIndex) -> np.ndarray:
    """Hour of year [1-8760] for timestamps; ReEDS weather years start Jan 1 in CST"""
    if index.tz is None:
        index = index.tz_localize('UTC')
    index = index.tz_convert('Etc/GMT+6')
    return np.asarray((index.dayofyear - 1) * 24 + index.hour + 1)


def get_ev_at_peak(load_hourly: pd.DataFrame, ev: pd.DataFrame, rmap: pd.Series) -> pd.Series:
    """
    Busbar EV load [MW] at the peak hour of total load for each aggregated region and year

    Args:
        load_hourly: busbar load with (year, datetime) index and model region columns
        ev: busbar EV load with (year, hour of year) index and model region columns
        rmap: map from model region to aggregated region
    Returns:
        pd.Series with (region, year) index
    """
    load_agg = load_hourly.rename(columns=rmap).T.groupby(level=0).sum().T
    ev_agg = ev.rename(columns=rmap).T.groupby(level=0).sum().T
    out = {}
    for year in ev_agg.index.get_level_values('year').unique():
        peaktime = load_agg.loc[year].idxmax()
        yearhour = get_yearhour(pd.DatetimeIndex(peaktime.tolist()))
        for region, h in zip(peaktime.index, yearhour):
            out[region, year] = ev_agg.loc[(year, h), region]
    return pd.Series(out).rename_axis(['region', 'year']).rename('MW')


def apply_tempo_ev_load(load_year: pd.DataFrame, inputs_case, t: int) -> pd.DataFrame:
    """
    Scale the EV portion of hourly busbar load [MW] (datetime index, model region columns)
    for model year t to TEMPO's EV load. The same EV profile is used for all weather years.
    """
    ratio = get_ev_load_ratio(inputs_case)
    if t not in ratio.index:
        print(f'No TEMPO EV load for {t}, so load is not adjusted')
        return load_year
    yearhour = get_yearhour(load_year.index)
    ev = get_ev_load(inputs_case).loc[t].reindex(columns=load_year.columns, fill_value=0)
    adjustment = ev.loc[yearhour].values * (ratio[t] - 1)
    print(f'Scaled {t} EV load by {ratio[t]:.4f} to match TEMPO')
    return (load_year + adjustment).clip(lower=0)


def aggregate_ev_load(
    load_long: pd.DataFrame,
    inputs_case,
    h2yearhour: pd.Series,
    chunkmap: dict,
    aggmethod: str,
    aggargs: list,
) -> pd.DataFrame:
    """
    Get EV load by timeslice, consistent with the aggregation of total load in
    hourly_writetimeseries.py. If total load is the max (or min) over the timeslice, use the
    EV load in that same hour.

    Args:
        load_long: Total load by actual hour, with columns [t,r,h,MW]
        h2yearhour: Map from actual hour to hour of year
        chunkmap: Map from actual hour to timeslice
    """
    ev = (
        get_ev_load(inputs_case).rename_axis('r', axis=1).stack('r').rename('EV')
        .rename_axis(['t', 'yearhour', 'r'])
    )
    df = load_long.loc[load_long.t.isin(ev.index.get_level_values('t').unique())].copy()
    df['yearhour'] = df.h.map(h2yearhour).astype(int)
    df = df.merge(ev.reset_index(), on=['t', 'yearhour', 'r'], how='left', validate='m:1')
    if df.EV.isnull().any():
        raise ValueError(f'Missing EV load for r={df.loc[df.EV.isnull(), "r"].unique()}')
    df['h'] = df.h.map(chunkmap)
    index = ['t', 'r', 'h']
    if aggmethod in ['max', 'min']:
        df = df.loc[df.groupby(index).MW.agg(f'idx{aggmethod}')]
    else:
        df = df[index + ['EV']].groupby(index, as_index=False).agg(aggmethod, *aggargs)
    return df[['r', 'h', 't', 'EV']].rename(columns={'EV': 'MW'}).reset_index(drop=True)
