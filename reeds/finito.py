"""
Functions relevant to setting up a linked ReEDS-FINITO run
"""

### Imports
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent.parent))
import reeds


#%% ===========================================================================
### --- FUNCTIONS ---
### ===========================================================================
def update_FINITO_switches(case, sw, new_switches):
    """
    Creates any intermediate switches needed for FINITO
    """
    new_switches[case]['GSw_FINITO_Link'] = str(int(sw['FINITO']))
    ## If the FINITO path is set relative to ReEDS, fill it out here
    if '{reeds_path}' in sw['FINITO_dir']:
        new_switches[case]['FINITO_dir'] = str(
            Path(sw['FINITO_dir'].format(reeds_path=reeds.io.reeds_path)).resolve()
        )
    else:
        new_switches[case]['FINITO_dir'] = sw['FINITO_dir']
    
    return new_switches

def check_FINITO_switch_compatability(sw):
    """
    Checks for switch compatability for linked ReEDS-FINITO runs
    """

    ## natural gas settings
    if int(sw['GSw_GasPriceAdjMethod']) > 0:
        raise ValueError(
            "ReEDS-FINITO runs are only compatible with GSw_GasPriceAdjMethod = 0 "
            f"(current setting = {sw['GSw_GasPriceAdjMethod']})"
        )
    
    ## H2 settings
    if int(sw['GSw_H2']) == 0:
         raise ValueError(
            "GSw_H2 > 0 is required for ReEDS-FINITO runs (FINITO = 1)"
        )
    if int(sw['GSw_H2_SMR']) == 0 or sw['GSw_H2_Demand_Case'] == 'none':
        print(
            "Note: for ReEDS-FINITO runs (FINITO = 1) it is recommended to run with exogenous\n"
            f"H2 demand (GSw_H2_Demand_Case != 'none'; current setting = '{sw['GSw_H2_Demand_Case']}')\n"
            f"and with steam methane reforming (GSw_H2_SMR = 1; current setting = {sw['GSw_H2_SMR']}).\n"
        )
        confirm = str(input('\nProceed? y/[n]: ') or 'n')
        if confirm.lower() not in ['y', 'yes']:
            sys.exit(0)
            

def setup_linked_FINITO_cases(df_cases, case):
    """
    Updates the cases dataframe to include FINITO-specific switches.
    When a switch is duplicated in FINITO and ReEDS, then we default to
    the ReEDS value.

    For the FINITO switches, the combined cases file defaults to the case-specific
    'Default Value' in cases_linked.csv first, before using the universal FINITO
    'Default Value' in cases.csv for any un-assigned switches.
    """
    # check for valid FINITO directory
    finito_model = Path(df_cases[case]['FINITO_dir']) / 'model' / 'finito_model.gms'
    if not (os.path.isdir(df_cases[case]['FINITO_dir']) and finito_model.exists()):
        raise FileNotFoundError(
            f"FINITO_dir = {df_cases[case]['FINITO_dir']} is not a valid path. "
            "Please ensure this path points to a cloned version of the FINITO repository. "
        )    

    # define path to and read the FINITO check_inputs function
    finito_check_inputs_path = os.path.join(
        df_cases[case]['FINITO_dir'], 'input_processing', 'processing')
    sys.path.append(finito_check_inputs_path)
    from check_inputs import check_inputs

    ### load the default values for all FINITO switches from ~\FINITO\cases.csv
    df_cases_finito = pd.read_csv(
        os.path.join(df_cases[case]['FINITO_dir'], 'cases.csv'), dtype=object, index_col=0)
    df_cases_finito = df_cases_finito[['Choices', 'Default Value']]

    ### load the scenario-specific switches from ~\FINITO\cases_linked.csv
    cases_linked_path = os.path.join(
        df_cases[case]['FINITO_dir'], f"cases_{df_cases[case]['FINITO_cases_file']}.csv")
    df_cases_suf_finito = pd.read_csv(cases_linked_path, dtype=object, index_col=0)
    ## check that case names are unique in cases_linked.csv
    # grab the scenario names **exactly** as they appear in the csv file
    header = pd.read_csv(cases_linked_path, header=None).iloc[0].values
    # find the duplicate column names and raise an error if any are found
    duplicate_columns = {x for x in header if list(header).count(x) > 1}
    if duplicate_columns:
        raise ValueError(
            f"The FINITO cases_{df_cases[case]['FINITO_cases_file']}.csv has the "
            f"following duplicate column names: {duplicate_columns}"
        )
    ### identify the FINITO case
    if df_cases[case]['FINITO_case'] == 'same':
        finito_case = case
    else:
        finito_case = df_cases[case]['FINITO_case']
    # ensures **exact** match of names between the ReEDS cases_{}.csv and the FINITO cases_linked.csv
    if finito_case not in (df_cases_suf_finito.columns):
        raise ValueError(
            f"The 'FINITO_case' input '{finito_case}' in the ReEDS cases file does not "
            f"exist in FINITO's cases_{df_cases[case]['FINITO_cases_file']}.csv."
        )

    ### first use 'Default Value' from the FINITO cases_linked.csv to fill missing switches
    if 'Default Value' in df_cases_suf_finito.columns:
        df_cases_suf_finito[finito_case] = (
            df_cases_suf_finito[finito_case].fillna(df_cases_suf_finito['Default Value'])
        )
    ### then, use 'Default Value' from the FINITO cases.csv to fill un-assigned switches
    df_cases_suf_finito.drop(
        ['Choices', 'Default Value'], axis='columns', inplace=True, errors='ignore')
    df_cases_finito = df_cases_finito.join(df_cases_suf_finito, how='outer')
    df_cases_finito[finito_case] = (
        df_cases_finito[finito_case].fillna(df_cases_finito['Default Value'])
    )

    #### create new dataframe for the combined ReEDS and FINITO switches
    # only add FINITO switches that aren't already in ReEDS
    finito_case_merge = df_cases_finito[finito_case].loc[~df_cases_finito.index.isin(df_cases.index)]    
    df_cases_combine = pd.concat([df_cases[case], finito_case_merge])

    #%% Check for incompatibility of FINITO switches
    model_sectors = df_cases_finito['Default Value']['focus_sectors'].split('.')
    model_cf_pathways = df_cases_finito['Default Value']['cf_select'].split('.')
    check_inputs(
        case=case, df_case=df_cases_combine,
        model_sectors=model_sectors, cf_pathways=model_cf_pathways)

    return df_cases_combine


def run_finito_subprocess(command, error_message=None):
    """
    Run FINITO python script as a subprocess, printing captured output
    and raising an error if the script failed.
    """
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.stdout:
        print(result.stdout, end='')
    if result.stderr:
        print(result.stderr, end='', file=sys.stderr)
    if result.returncode != 0:
        if error_message:
            raise RuntimeError(error_message)
        raise subprocess.CalledProcessError(result.returncode, command)


def _copy_plain(src, dst):
    """copy2 without kernel fast-copy, which intermittently raises EIO (Errno 5) on Lustre."""
    if os.path.isdir(dst):
        dst = os.path.join(dst, os.path.basename(src))
    with open(src, 'rb') as fsrc, open(dst, 'wb') as fdst:
        shutil.copyfileobj(fsrc, fdst, 1024 * 1024)
    shutil.copystat(src, dst)
    return dst


def setup_finito(casedir, caseSwitches, BatchName):
    """Copy FINITO files into a case directory and prepare linked-run inputs."""
    #%% Copy FINITO code folders and inputs into [casedir]/finito
    finito_dir = Path(caseSwitches['FINITO_dir'])
    # ... finito directory within the case directory
    casedir_finito = Path(casedir, 'finito')
    # ... define the inputs case directory for FINITO
    inputs_case_finito = Path(casedir, 'finito', 'inputs_case')

    # copy directories
    casedir_finito.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        finito_dir / 'inputs', casedir_finito / 'inputs', copy_function=_copy_plain)
    shutil.copytree(
        finito_dir / 'input_processing', casedir_finito / 'input_processing', copy_function=_copy_plain)
    shutil.copytree(
        finito_dir / 'model', casedir_finito / 'model', copy_function=_copy_plain)
    shutil.copytree(
        finito_dir / 'visualization', casedir_finito / 'visualization', copy_function=_copy_plain)

    # copy over the FINITO cases files
    _copy_plain(finito_dir / 'cases.csv', casedir_finito)
    _copy_plain(finito_dir / f"cases_{caseSwitches['FINITO_cases_file']}.csv", casedir_finito)

    #%% (GSw_Trade_PriceResponse > 0) If doing a price-responsive trade run, retrieve the reference exports/imports prices
    if int(caseSwitches['GSw_Trade_PriceResponse']) > 0:
        initialize_price_response_path = (
            casedir_finito / 'input_processing' / 'processing' / 'initialize_price_response.py'
        )
        run_finito_subprocess(
            [
                'python', str(initialize_price_response_path),
                '-c', str(casedir),
                '-b', str(BatchName),
                '-cr', str(caseSwitches['GSw_Trade_PriceResponse_RefScen']),
                '-l', str(caseSwitches['GSw_FINITO_Link']),
            ]
        )

    #%% Filter and copy all input files for each scenario
    # Call FINITO copy_files.py file before starting the runs
    run_finito_subprocess(
        [
            'python', str(finito_dir / 'input_processing' / 'processing' / 'copy_files.py'),
            '-c', str(casedir_finito),
            '-d', str(inputs_case_finito),
            '--link',
        ],
        error_message=(
            "FINITO copy_files.py encountered an issue and did not complete successfully. "
            "Please check the console output above for details. "
            "The issue could be due to regionality, focus sector filtering, or file reading errors."
        ),
    )

    ## Populate sets for each linked run using autopop_set.py
    run_finito_subprocess(
        [
            'python', str(finito_dir / 'input_processing' / 'processing' / 'autopop_set.py'),
            '-c', str(casedir_finito),
            '-d', str(inputs_case_finito),
            '--link',
        ]
    )

    ## Call read_mecs_heat.py to generate heat/nonheat/feedstock ratios for FINITO Rest of Industry (ROI)
    run_finito_subprocess(
        [
            'python', str(finito_dir / 'input_processing' / 'processing' / 'mecs' / 'read_mecs_heat.py'), 
            '-c', str(casedir_finito),
            '-d', str(inputs_case_finito), 
            '--link'
        ]
    )


def get_hourly_finito_load(
    inputs_case: str,
) -> pd.DataFrame:
    """
    Load FINITO's reference annual industrial demand (load_finito.csv), aggregate it
    to this run's model regions, and spread it evenly across all hours.

    Returns an hourly load dataframe (year index, model-region columns, MW).
    """
    # load reference FINITO load
    inputs_case_finito = Path(inputs_case).parent / 'finito' / Path(inputs_case).name
    load_finito = pd.read_csv(inputs_case_finito / "load_finito.csv")

    # reshape to match load data. with year in index and region in columns
    load_finito = load_finito.melt(id_vars='r', var_name='year', value_name='load_MWh')
    load_finito.year = load_finito.year.astype(int)
    load_finito = load_finito.pivot(index='year', columns='r', values='load_MWh')
    load_finito.columns.name = None

    # load_finito.csv is at z134 (p) resolution, so aggregate to this
    # run's model regions
    county2p = reeds.io.get_county2zone(GSw_ZoneSet='z134')
    county2zone = reeds.io.get_county2zone(case=Path(inputs_case).parent)
    p2zone = (
        pd.concat({'p': county2p, 'zone': county2zone}, axis=1)
        .dropna()
        .drop_duplicates()
    )
    zones_per_p = p2zone.groupby('p')['zone'].nunique()
    if (zones_per_p > 1).any():
        raise ValueError(
            'Cannot aggregate load_finito.csv from z134 to model regions because '
            'these p regions span multiple model regions: '
            f'{zones_per_p.loc[zones_per_p > 1].index.tolist()}'
        )
    p2zone = p2zone.set_index('p')['zone']
    load_finito = load_finito.rename(columns=p2zone).T.groupby(level=0).sum().T

    # allocate annual load to hours, assuming flat demand (see h_weight_finito)
    hours_per_year = 8760
    load_hourly_finito = load_finito / hours_per_year
    load_hourly_finito = load_hourly_finito.astype(np.float32)

    return load_hourly_finito


def remove_finito_load(
    load_hourly: pd.DataFrame,
    inputs_case: str,
    distloss: float,
) -> pd.DataFrame:
    """Subtract the FINITO reference load from hourly ReEDS load data."""

    # get FINITO reference load
    load_hourly_finito = get_hourly_finito_load(inputs_case)

    # Convert to busbar using ReEDS assumption for distribution losses
    load_hourly_finito = load_hourly_finito / (1 - distloss)

    # subtract FINITO reference load from ReEDS load data,
    # aligning by model year (index) and region (columns)
    result = load_hourly - load_hourly_finito

    # any missing region or model year in load_finito.csv shows up as NaN
    if result.isnull().any().any():
        raise ValueError(
            'FINITO reference load is missing regions or years present in the '
            'ReEDS load data; check load_finito.csv'
        )

    # FINITO reference load should not exceed baseline load in ReEDS.
    # Where it does (e.g., small z134 zones with concentrated industrial load),
    # write the mismatches to file, warn, and clip the remaining load at zero
    # (i.e., subtract at most the ReEDS baseline load in each hour).
    negative = result < 0
    if negative.any().any():
        negative_values = (
            result.where(negative)
            .rename_axis(columns='region')
            .reset_index()
            .melt(
                id_vars=['year', 'datetime'],
                var_name='region',
                value_name='value',
            )
            .dropna(subset=['value'])
        )
        negative_values_path = Path(inputs_case) / 'finito_negative_load.csv'
        negative_values.to_csv(negative_values_path, index=False)
        summary = negative_values.groupby('region')['value'].agg(['size', 'min'])
        print(
            'WARNING: FINITO reference load exceeds baseline load in '
            f'{len(negative_values)} region-hours; clipping net load at zero. '
            f'Shortfall by region (hours, min MW):\n{summary.to_string()}\n'
            f'Negative entries were written to {negative_values_path}.'
        )
        result = result.clip(lower=0)

    return result
