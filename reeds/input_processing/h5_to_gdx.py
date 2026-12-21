#%% Imports
import sys
import h5py
import gdxpds
import argparse
import datetime
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Literal
sys.path.append(str(Path(__file__).parent.parent.parent))
import reeds


#%% Functions
def read_inputs(case:str|Path) -> tuple:
    """
    Read a ReEDS-formatted inputs.h5 file

    Args:
        case: Path to a ReEDS case
    
    Returns:
        tuple of 3 dictionaries, where the keys of each are the names of the elements
        read from the inputs.h5 file:
        - dictin (first element of tuple): pd.DataFrame of contents
        - gamstypes (second element of tuple): 'set' or 'parameter'
        - comments (third element of tuple): string to be used as comment in GAMS
    """
    ## Allow either a ReEDS case or a .h5 path to be provided
    if Path(case).suffix == '.h5':
        h5path = case
    else:
        h5path = Path(case, 'inputs_case', 'inputs.h5')
    dictin = {}
    gamstypes = {}
    comments = {}
    with h5py.File(h5path, 'r') as f:
        keys = list(f)
        for key in keys:
            gamstypes[key] = f[key].attrs['gamstype']
            if 'comment' in f[key].attrs:
                comments[key] = f[key].attrs['comment']
                if isinstance(comments[key], np.float64):
                    comments[key] = ''
            columns = [i.decode() for i in list(f[key]['columns'])]
            try:
                df = pd.DataFrame({col: f[key][col] for col in columns})
            except KeyError:
                df = pd.DataFrame(columns=columns)
            for col in df:
                if pd.api.types.is_string_dtype(df[col].dtype):
                    df[col] = df[col].str.decode('utf-8')
            dictin[key] = df
    return dictin, gamstypes, comments


def get_declaration(df):
    """
    For everything except primary sets, return the domain as "(dim1,dim2,...)"
    """
    columns = [i for i in df.columns if i != 'Value']
    if (len(columns) == 1) and (columns[0] == '*'):
        out = ''
    else:
        out = '(' + ','.join(columns) + ')'
    return out


def sort_primary_first(declarations:list):
    """Put primary sets before subsetes"""
    writelist = (
        [i for i in declarations if '(' not in i]
        + [i for i in declarations if '(' in i]
    )
    return writelist


def write_declare_and_load(
    case:str|Path,
    declarations:list,
    gamstype:Literal['set','parameter'],
):
    """
    Write GAMS code to declare sets/parameters and load them from a .gdx file
    """
    ## Get aliases so we can define them after the parent is defined
    aliases = pd.read_csv(
        Path(reeds.io.reeds_path, 'inputs', 'sets', '_aliases.csv'),
        header=0, index_col=0,
    ).squeeze()
    ## Need to write primary sets before subsets
    if gamstype == 'set':
        writelist = sort_primary_first(declarations)
    else:
        writelist = declarations
    fpath = Path(case, 'autocode', f'b_declare_load_{gamstype}s.gms')
    with open(fpath, 'w') as f:
        for line in writelist:
            ## Declare
            f.write(f'{gamstype} {line} ;\n')
            name = line.split('(')[0]
            for alias in aliases.get([name], []):
                f.write(f'alias({name},{alias}) ;\n')
            ## Load
            key = line.split('(')[0]
            f.write(f'$loadDCR {key} = {key}\n')
    print(f'Wrote {fpath}')


def main(
    case,
    overwrite=True,
    verbose=1,
    h5path=None,
    gdxpath=None,
    write_autocode=None,
):
    """
    Write the sets and parameters in a ReEDS-formatted .h5 file to a .gdx file

    Args:
        case: Path to a ReEDS case
        overwrite: If True, overwrite gdxpath if it already exists
        h5path: .h5 file to read (default: {case}/inputs_case/inputs.h5)
        gdxpath: .gdx file to write (default: inputs_0.gdx for inputs.h5; otherwise
            the .h5 file name with .gdx, e.g. inputs_case/rep.h5 -> inputs_case/rep.gdx)
        write_autocode: If True, write {case}/autocode/b_declare_load_{sets,parameters}.gms
            to declare and load every set and parameter in the .h5 file.
            If None (default), only write them when converting inputs.h5; other .h5 files
            (such as rep.h5 and stress{t}i{n}.h5) are loaded in 2_temporal_params.gms.
    """
    case = reeds.io.standardize_case(case)
    ## Defaults for h5path, gdxpath, and write_autocode 
    if h5path is None:
        h5path = Path(case, 'inputs_case', 'inputs.h5')
        if gdxpath is None:
            gdxpath = Path(case, 'inputs_case', 'inputs_0.gdx')
        if write_autocode is None:
            write_autocode = True
    else:
        if gdxpath is None:
            gdxpath = Path(h5path).with_suffix('.gdx')
        if write_autocode is None:
            write_autocode = False
    gdxpath = Path(gdxpath)
    dictin, gamstypes, comments = read_inputs(h5path)
    ## Tables with gamstype 'none' are kept in the .h5 file for Python but not used by GAMS
    keys_in = [i for i in dictin if gamstypes[i] != 'none']
    ## Some sets need to be defined first to conserve ordering
    special_keys = [i for i in ['r', 'v'] if i in keys_in]
    keys = special_keys + [i for i in keys_in if i not in special_keys]
    ## Load each h5 key and write it to gdx
    declare_sets = []
    declare_parameters = []
    if gdxpath.is_file():
        if overwrite:
            gdxpath.unlink()
        else:
            raise FileExistsError(gdxpath)
    with gdxpds.gdx.GdxFile() as gdx:
        for key in keys:
            df = dictin[key]
            if gamstypes[key] == 'set':
                gdxpds.gdx.append_set(
                    gdx_file=gdx,
                    set_name=key,
                    df=df,
                    description=comments.get(key, None),
                )
                declare_sets.append(f'{key}{get_declaration(df)}')
            elif gamstypes[key] == 'parameter':
                gdxpds.gdx.append_parameter(
                    gdx_file=gdx,
                    param_name=key,
                    df=df,
                    description=comments.get(key, None),
                )
                declare_parameters.append(f'{key}{get_declaration(df)}')
            else:
                raise NotImplementedError(gamstypes[key])
        gdx.write(gdxpath)
        print(f'Wrote {Path(h5path).name} to {gdxpath}')
    ## Write GAMS code to declare and load the sets/parameters
    if write_autocode:
        write_declare_and_load(case, declare_sets, 'set')
        write_declare_and_load(case, declare_parameters, 'parameter')


#%% Procedure
if __name__ == '__main__':
    #%% Time the operation of this script
    tic = datetime.datetime.now()

    #%% Parse arguments
    parser = argparse.ArgumentParser(
        description='Convert a ReEDS-formatted .h5 file to .gdx',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument('reeds_path', help='ReEDS directory')
    parser.add_argument('inputs_case', help='ReEDS/runs/{case}/inputs_case directory')
    parser.add_argument(
        '--h5path', '-i', type=str, default=None,
        help=(
            '.h5 file to convert. A file name with no folder (e.g. rep.h5) is taken '
            'from inputs_case. If not provided, use inputs_case/inputs.h5.'
        ),
    )
    parser.add_argument(
        '--gdxpath', '-o', type=str, default=None,
        help=(
            '.gdx file to write. A file name with no folder (e.g. rep.gdx) is written '
            'to inputs_case. If not provided, use inputs_case/inputs_0.gdx for inputs.h5 '
            'or the .h5 file name with a .gdx extension otherwise.'
        ),
    )
    parser.add_argument(
        '--autocode', action=argparse.BooleanOptionalAction, default=None,
        help=(
            'Write autocode/b_declare_load_{sets,parameters}.gms. If not provided, '
            'only write them when converting inputs.h5.'
        ),
    )

    args = parser.parse_args()
    case = reeds.io.standardize_case(Path(args.inputs_case))
    ## File names without a folder are in inputs_case
    h5path, gdxpath = [
        None if fpath is None
        else Path(case, 'inputs_case', fpath) if Path(fpath).name == fpath
        else Path(fpath)
        for fpath in [args.h5path, args.gdxpath]
    ]

    # #%% Inputs for testing
    # case = Path(reeds.io.reeds_path, 'runs', 'v20260708_inputsM1_Pacific')

    #%% Set up logger
    log = reeds.log.makelog(
        scriptname=__file__,
        logpath=Path(case, 'gamslog.txt'),
    )

    #%% Run it
    main(case, h5path=h5path, gdxpath=gdxpath, write_autocode=args.autocode)

    #%% Record the runtime
    reeds.log.toc(tic=tic, year=0, process='input_processing/h5_to_gdx.py', path=case)
