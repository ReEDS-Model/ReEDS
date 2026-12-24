#%% Imports
import os
import sys
import argparse
import pandas as pd
import gdxpds
import subprocess
from glob import glob
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))
import reeds


#%% Main function
def run_reeds(casepath, t, iteration=0, onlygams=False, onlyra=False):
    """
    """
    # #%% Arguments for testing
    # casepath = os.path.expanduser('~/github/ReEDS/runs/v20230512_prasM0_ERCOT')
    # t = 2020
    # iteration = 0
    # onlygams = 0
    # onlyra = 0
    # os.chdir(casepath)

    #%% Get the run settings
    sw = reeds.io.get_switches(casepath)
    years = pd.read_csv(
        os.path.join(casepath,'inputs_case','modeledyears.csv')
    ).columns.astype(int).values
    tprev = {**{years[0]:years[0]}, **dict(zip(years[1:], years))}
    tnext = {**dict(zip(years, years[1:])), **{years[-1]:years[-1]}}

    #%%### Run GAMS optimization
    if not onlyra:
        #%% Get the command to run GAMS for this solve year
        batch_case = os.path.basename(casepath)
        stress_year = f"{t}i{iteration}"
        ### Get the restartfile (last iteration from previous year)
        if t == min(years):
            restartfile = batch_case
        else:
            restartfile = sorted(
                glob(os.path.join(casepath,'g00files',f"{batch_case}_{tprev[t]}i*"))
            )[-1]

        cmd_gams = reeds.inputs.solvestring_sequential(
            batch_case=batch_case,
            caseSwitches=sw,
            cur_year=t,
            next_year=tnext[t],
            prev_year=tprev[t],
            stress_year=stress_year,
            restartfile=restartfile,
            hpc=int(sw['hpc']),
            iteration=iteration,
        )
        print(cmd_gams)

        ### Run GAMS optimization
        result = subprocess.run(cmd_gams, shell=True)
        if result.returncode:
            raise Exception(f'3_solve_oneyear.gms failed with return code {result.returncode}')

        #%% Add solve time to run metadata
        try:
            cmd_log = (
                f"python {os.path.join(casepath, 'reeds', 'log.py')}"
                f" --year={t}\n"
            )
            subprocess.run(cmd_log, shell=True)
        except Exception as err:
            print(err)

        #%% Check to see if the restart file exists
        savefile = f"{batch_case}_{t}i{iteration}"
        if not os.path.isfile(os.path.join("g00files", savefile+".g00")):
            raise Exception(f"Missing {savefile}.g00")


    #%%### Run resource adequacy calculations
    if (not onlygams) and (tnext[t] > int(sw.GSw_SkipRAyear)):
        reeds.resource_adequacy.ra_calcs.main(
            t=t,
            tnext=tnext[t],
            casedir=casepath,
            iteration=iteration,
        )


#%% Driver function
def main(casepath, t, overwrite=False):
    """
    """
    ### Get the run settings
    sw = reeds.io.get_switches(casepath)
    for iteration in range(int(sw.GSw_PRM_StressIterateMax)+1):
        #%% If not overwriting, skip iterations that have already finished
        if (
            (not overwrite)
            ## Check if GAMS finished
            and os.path.isfile(
                os.path.join(
                    sw.casedir, 'g00files',
                    f"{os.path.basename(sw.casedir)}_{t}i{iteration}.g00"))
            ## Check if the output of hourly_writetimeseries.py for this year/iteration
            ## exists, indicating stress period calcluations finished (or that we're not
            ## using stress periods)
            and os.path.isfile(
                os.path.join(
                    sw.casedir, 'inputs_case', f'stress{t}i{iteration+1}', 'cf_vre.csv'))
            ## Check if resource adequacy calculations finished
            and os.path.isfile(
                os.path.join(
                    sw.casedir, 'handoff', 'reeds_data', f'ccdata_{t}.gdx'))
        ):
            print(f'Already ran {t}i{iteration} so continuing to next iteration')
            continue

        #%% Run ReEDS and RA calculations
        run_reeds(casepath, t, iteration=iteration)

        #%% Stop here if there's no stress period data for the next iteration
        ### (either because we're not iterating or because the threshold was met)
        if not os.path.isfile(
            os.path.join(
                sw.casedir, 'inputs_case', f'stress{t}i{iteration+1}', 'set_h.csv')
        ):
            print('No new stress periods to add, so moving to next solve year')
            break
        ### Otherwise continue iterating
        else:
            print(f'NEUE threshold was not met, so performing iteration {iteration+1}')

    ### Delete old restart files if desired
    years = pd.read_csv(
        os.path.join(casepath,'inputs_case','modeledyears.csv')
    ).columns.astype(int).values
    tprev = {**{years[0]:years[0]}, **dict(zip(years[1:], years))}

    if ((not int(sw['keep_g00_files'])) and (not int(sw['debug']))) and (min(years) < t):
        g00files = glob(os.path.join(casepath, 'g00files', f'*{tprev[t]}i*.g00'))
        for i in g00files:
            os.remove(i)


#%% Intertemporal functions
def run_reeds_intertemporal(casepath, iteration=0):
    """
    Solve all years at once for one intertemporal iteration, then run the
    resource adequacy calculations for each solve year
    """
    sw = reeds.io.get_switches(casepath)
    years = pd.read_csv(
        os.path.join(casepath,'inputs_case','modeledyears.csv')
    ).columns.astype(int).tolist()
    tnext = {**dict(zip(years, years[1:])), **{years[-1]:years[-1]}}
    batch_case = os.path.basename(casepath)

    #%% Tax credit phaseout multipliers for all solve years
    result = subprocess.run(
        f"python {Path('reeds','core','solve','1_tc_phaseout.py')} all {casepath}",
        shell=True,
    )
    if result.returncode:
        raise Exception(f'1_tc_phaseout.py failed with return code {result.returncode}')

    #%% Run GAMS optimization, restarting from the previous iteration
    restartfile = batch_case if iteration == 0 else f'{batch_case}_{iteration-1}'
    cmd_gams = reeds.inputs.solvestring_intertemporal(
        batch_case=batch_case,
        caseSwitches=sw,
        niter=iteration,
        restartfile=restartfile,
        hpc=int(sw['hpc']),
        stress_year=f'alli{iteration}',
    )
    print(cmd_gams)
    result = subprocess.run(cmd_gams, shell=True)
    if result.returncode:
        raise Exception(f'3_solve_allyears.gms failed with return code {result.returncode}')

    #%% Add solve time to run metadata
    try:
        subprocess.run(f"python {os.path.join(casepath, 'reeds', 'log.py')}", shell=True)
    except Exception as err:
        print(err)

    savefile = f'{batch_case}_{iteration}'
    if not os.path.isfile(os.path.join('g00files', savefile+'.g00')):
        raise Exception(f'Missing {savefile}.g00')

    #%% Run resource adequacy calculations for each solve year
    for t in years:
        if (tnext[t] > int(sw.GSw_SkipRAyear)) or (t == max(years)):
            reeds.resource_adequacy.ra_calcs.main(
                t=t,
                tnext=tnext[t],
                casedir=casepath,
                iteration=iteration,
            )
    ## TODO: Merge the ccdata handoff files for the capacity credit formulation


def get_state_cap_excess(casepath, iteration, tolerance=0):
    """
    State CO2 cap excess (rounded metric tons) using the latest import emission rates,
    keeping only excesses larger than tolerance [% of the cap]
    """
    fpath = os.path.join(
        casepath, 'handoff', 'reeds_data', f'state_cap_check_{iteration}.gdx')
    if not os.path.isfile(fpath):
        return pd.DataFrame(columns=['s', 'st', 't', 'Value'])
    df = gdxpds.to_dataframes(fpath)['state_cap_excess']
    if df.empty:
        return df
    df = df.loc[df.iloc[:, -1] > 0]
    if df.empty or not tolerance:
        return df
    years = pd.read_csv(
        os.path.join(casepath, 'inputs_case', 'modeledyears.csv')
    ).columns.astype(int)
    cap = pd.read_csv(os.path.join(casepath, 'inputs_case', 'state_cap.csv'))
    cap.columns = ['st', 't', 'cap']
    cap = cap.loc[cap.t.isin(years)].sort_values(['st', 't'])
    ## A zero cap would allow no excess, so use the state's most recent nonzero cap
    cap['cap'] = cap.cap.where(cap.cap > 0).groupby(cap.st).ffill().fillna(0)
    allowed = (
        df.iloc[:, [1, 2]].set_axis(['st', 't'], axis=1).astype({'t': int})
        .merge(cap, on=['st', 't'], how='left')
        .cap.fillna(0).values
        * tolerance / 100
    )
    return df.loc[df.iloc[:, -1].values > allowed]


def main_intertemporal(casepath, overwrite=False):
    """
    Iterate the intertemporal solve until no year adds stress periods or
    GSw_Int_MaxIter is reached
    """
    sw = reeds.io.get_switches(casepath)
    batch_case = os.path.basename(casepath)
    maxiter = int(sw.GSw_Int_MaxIter)
    for iteration in range(maxiter+1):
        #%% If not overwriting, skip iterations that have already finished
        if (
            (not overwrite)
            and os.path.isfile(
                os.path.join(casepath, 'g00files', f'{batch_case}_{iteration}.g00'))
            and (
                (iteration == maxiter)
                or os.path.isfile(
                    os.path.join(
                        casepath, 'inputs_case', f'stressalli{iteration+1}', 'set_h.csv'))
            )
        ):
            print(f'Already ran iteration {iteration} so continuing to next iteration')
            continue

        #%% Run ReEDS and RA calculations
        run_reeds_intertemporal(casepath, iteration=iteration)
        state_cap_excess = get_state_cap_excess(
            casepath, iteration, tolerance=float(sw.GSw_StateCapIntTol))
        if len(state_cap_excess):
            print(
                f'State CO2 caps are exceeded by more than {sw.GSw_StateCapIntTol}% '
                'with updated import emission rates:\n'
                + state_cap_excess.to_string(index=False)
            )
        if iteration == maxiter:
            if len(state_cap_excess):
                print('WARNING: Last intertemporal iteration still exceeds state CO2 caps')
            break

        #%% Combine the years' stress periods and PRM for the next iteration
        reeds.resource_adequacy.stress_periods.merge_intertemporal(casepath, iteration)
        new_stress = os.path.isfile(
            os.path.join(casepath, 'inputs_case', f'stressalli{iteration+1}', 'set_h.csv'))

        #%% Stop here if no year added stress periods or changed PRM and state caps are met
        if new_stress:
            print(f'NEUE threshold was not met, so performing iteration {iteration+1}')
        elif len(state_cap_excess):
            print(f'No new stress periods, but performing iteration {iteration+1} for state CO2 caps')
            reeds.resource_adequacy.stress_periods.copy_intertemporal(casepath, iteration)
        else:
            print('No new stress periods to add, so stopping intertemporal iterations')
            break


#%% Procedure
if __name__ == '__main__':
    #%% Argument inputs
    import argparse
    parser = argparse.ArgumentParser(description='Sequential ReEDS')
    parser.add_argument('casepath', type=str,
                        help='path to ReEDS run folder')
    parser.add_argument('t', type=int, nargs='?', default=None,
                        help='year to run (not used for intertemporal runs)')
    parser.add_argument('--iteration', '-i', type=int, default=0,
                        help='iteration counter for this run')
    parser.add_argument('--overwrite', '-o', action='store_true',
                        help='Overwrite iterations that have already finished')

    args = parser.parse_args()
    casepath = args.casepath
    t = args.t
    iteration = args.iteration
    overwrite = args.overwrite

    #%% Switch to run folder
    os.chdir(casepath)

    #%% Set up logger
    log = reeds.log.makelog(
        scriptname=__file__,
        logpath=os.path.join(casepath,'gamslog.txt'),
    )

    #%% Run it
    if reeds.io.get_switches(casepath).timetype == 'int':
        main_intertemporal(casepath=casepath, overwrite=overwrite)
    else:
        main(casepath=casepath, t=t, overwrite=overwrite)
