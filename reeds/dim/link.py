import shutil
import traceback
from pathlib import Path

import pandas as pd

import reeds
from reeds.dim import export, ingest, launch


def is_active(sw, t: int) -> bool:
    return bool(int(sw.GSw_DIM)) and t >= int(sw.GSw_DIM_StartYear)


def convergence(casepath: Path, sw, new_capacity: pd.DataFrame, t: int, iteration: int) -> dict:
    status = {'t': t, 'iteration': iteration}
    previous_capacity_path = Path(ingest.dim_folder(casepath, t, iteration), 'dim_cap_total.csv')
    if iteration == 0:
        status['capacity_change_mw'] = float('nan')
        status['flow_change_gwh'] = float('nan')
        status['converged'] = False
        return status
    status['capacity_change_mw'] = ingest.largest_capacity_change(
        new_capacity, previous_capacity_path
    )
    status['flow_change_gwh'] = ingest.largest_flow_change(
        export.export_dir(casepath, t, iteration),
        export.export_dir(casepath, t, iteration - 1),
    )
    status['converged'] = (
        status['capacity_change_mw'] <= float(sw.GSw_DIM_ConvergeMW)
        and status['flow_change_gwh'] <= float(sw.GSw_DIM_ConvergeGWh)
    )
    return status


def main(casepath: Path, t: int, iteration: int) -> bool:
    sw = reeds.io.get_switches(casepath)
    link = launch.read_link_file(Path(sw.GSw_DIM_LinkFile))
    reeds_export_dir = export.main(casepath, t, iteration)
    run_name = f'{Path(casepath).name}_{t}i{iteration}'
    dim_runs = launch.main(link, casepath, reeds_export_dir, run_name, t)
    new_capacity = ingest.main(
        casepath,
        dim_runs,
        Path(link['tech_names']),
        link['reeds_zones'],
        reeds_export_dir,
        t,
        iteration,
    )
    status = convergence(casepath, sw, new_capacity, t, iteration)
    status_path = Path(casepath, 'handoff', 'dim', 'convergence.csv')
    pd.DataFrame([status]).to_csv(
        status_path, mode='a', index=False, header=not status_path.is_file()
    )
    print(f'DIM link: {status}')
    return status['converged']


def record_final_solve(casepath: Path, t: int, iteration: int) -> None:
    if iteration == 0:
        raise ValueError(f'{t}i0 has no DIM capacity to be fixed to, so it cannot be the final linked solve')
    export.main(casepath, t, iteration)
    status = {
        't': t,
        'iteration': iteration,
        'capacity_change_mw': float('nan'),
        'flow_change_gwh': ingest.largest_flow_change(
            export.export_dir(casepath, t, iteration),
            export.export_dir(casepath, t, iteration - 1),
        ),
        'converged': False,
    }
    status_path = Path(casepath, 'handoff', 'dim', 'convergence.csv')
    pd.DataFrame([status]).to_csv(
        status_path, mode='a', index=False, header=not status_path.is_file()
    )
    print(f'DIM link: final linked solve, DIM not run again: {status}')


def write_year_figures(casepath: Path) -> None:
    from reeds.dim import plot_capacity_waterfall

    sw = reeds.io.get_switches(casepath)
    link = launch.read_link_file(Path(sw.GSw_DIM_LinkFile))
    out = Path(casepath, 'outputs', 'dim_figures')
    try:
        plot_capacity_waterfall.write_all_waterfalls(casepath, link['reeds_zones'], out)
    except Exception:
        print(f'ERROR: DIM link: the waterfall figures failed; the run continues\n{traceback.format_exc()}')
        return
    print(f'DIM link: waterfall figures written to {out}')


def reuse_stress_periods(casepath: Path, t: int, iteration: int) -> None:
    source = Path(casepath, 'inputs_case', f'stress{t}i{iteration}')
    target = Path(casepath, 'inputs_case', f'stress{t}i{iteration + 1}')
    shutil.copytree(source, target, dirs_exist_ok=True)
    print(f'DIM link: no new stress periods, so {target.name} is a copy of {source.name}')
