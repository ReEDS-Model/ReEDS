import argparse
import shutil
import subprocess
import tarfile
from pathlib import Path

import pandas as pd
import yaml

TOKEN_REEDS = '@REEDS_REPO@'
TOKEN_DIM = '@DIM_REPO@'
TOKEN_PACKAGE = '@PACKAGE@'
SHAPES_NAME = 'cb_2023_us_county_500k.zip'
LINK_FILE_SWITCH = 'GSw_DIM_LinkFile'


def git(repo, *arguments):
    result = subprocess.run(['git', '-C', str(repo), *arguments], capture_output=True)
    if result.returncode:
        raise RuntimeError(f"git {' '.join(arguments)} failed in {repo}:\n{result.stderr.decode()}")
    return result.stdout


def write_repo_state(repo, out, skip_untracked_prefixes):
    out.mkdir(parents=True)
    head = git(repo, 'rev-parse', 'HEAD').decode().strip()
    remote = git(repo, 'remote', 'get-url', 'origin').decode().strip()
    on_remote = git(repo, 'branch', '-r', '--contains', head).decode().split()
    if not on_remote:
        raise RuntimeError(f'{repo}: commit {head} is on no remote branch, so the HPC cannot check it out')
    Path(out, 'base_commit.txt').write_text(head + '\n')
    Path(out, 'remote_url.txt').write_text(remote + '\n')
    Path(out, 'remote_branches.txt').write_text('\n'.join(on_remote) + '\n')
    Path(out, 'tracked_changes.patch').write_bytes(git(repo, 'diff', 'HEAD', '--binary'))
    untracked = git(repo, 'ls-files', '-o', '--exclude-standard').decode().splitlines()
    kept = [name for name in untracked if not name.startswith(tuple(skip_untracked_prefixes))]
    with tarfile.open(Path(out, 'untracked_files.tar.gz'), 'w:gz') as archive:
        for name in kept:
            archive.add(Path(repo, name), arcname=name)
    Path(out, 'untracked_files.txt').write_text('\n'.join(kept) + '\n')
    return head, kept


def tokenised(text, replacements, source):
    for old, new in replacements:
        text = text.replace(old, new)
    for marker in ['C:/', 'C:\\']:
        if marker in text:
            line = [row for row in text.splitlines() if marker in row][0]
            raise ValueError(f'{source} still holds a local path after replacing the known folders: {line}')
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reeds-repo', required=True)
    parser.add_argument('--dim-repo', required=True)
    parser.add_argument('--cases-file', required=True)
    parser.add_argument('--cases', required=True, nargs='+')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()

    reeds_repo = Path(args.reeds_repo).resolve()
    dim_repo = Path(args.dim_repo).resolve()
    out = Path(args.out)
    if out.exists():
        raise FileExistsError(f'{out} exists; name a new folder')
    out.mkdir(parents=True)

    cases = pd.read_csv(Path(reeds_repo, args.cases_file), index_col=0, dtype=str)
    missing = [case for case in args.cases if case not in cases.columns]
    if missing:
        raise KeyError(f'{args.cases_file} has no cases {missing}')
    cases = cases[args.cases]

    replacements = [(reeds_repo.as_posix(), TOKEN_REEDS), (dim_repo.as_posix(), TOKEN_DIM)]
    link_names = []
    systems = {}
    shapes = set()
    for case in args.cases:
        link_path = Path(cases.loc[LINK_FILE_SWITCH, case])
        if link_path.parent != Path(reeds_repo, 'reeds', 'dim', 'links'):
            raise ValueError(f'{case}: link file {link_path} is not in reeds/dim/links of {reeds_repo}')
        with open(link_path) as f:
            link = yaml.safe_load(f)
        template_path = Path(link['config_template'])
        if template_path.parent != link_path.parent:
            raise ValueError(f'{link_path}: config_template {template_path} is not beside the link file')
        with open(template_path) as f:
            template = yaml.safe_load(f)
        system = Path(link['trade_script_args']['system'])
        if Path(template['system']) != system:
            raise ValueError(f"{link_path}: the trade script system {system} differs from the template's {template['system']}")
        if not system.is_dir():
            raise FileNotFoundError(f'{system} does not exist')
        region = system.parent.name
        systems[system] = Path('systems', region, system.name)
        shapes.add(Path(link['trade_script_args']['county-shapes']))
        link_names += [link_path.name, template_path.name]

    for system, relative in systems.items():
        replacements.append((system.as_posix(), f'{TOKEN_PACKAGE}/{relative.as_posix()}'))
        shutil.copytree(system, Path(out, relative))
    Path(out, 'shapes').mkdir()
    shape_sizes = {path.stat().st_size for path in shapes}
    if len(shape_sizes) != 1:
        raise ValueError(f'the county shape files differ in size: {sorted(str(path) for path in shapes)}')
    for path in shapes:
        if path.name != SHAPES_NAME:
            raise ValueError(f'unexpected county shape file name {path}')
        replacements.append((path.as_posix(), f'{TOKEN_PACKAGE}/shapes/{SHAPES_NAME}'))
    shutil.copy2(sorted(shapes)[0], Path(out, 'shapes', SHAPES_NAME))

    Path(out, 'links').mkdir()
    for name in sorted(set(link_names)):
        source = Path(reeds_repo, 'reeds', 'dim', 'links', name)
        Path(out, 'links', name).write_text(tokenised(source.read_text(), replacements, source))

    cases_text = tokenised(cases.to_csv(), replacements, args.cases_file)
    Path(out, Path(args.cases_file).name).write_text(cases_text)

    reeds_head, reeds_untracked = write_repo_state(reeds_repo, Path(out, 'repos', 'ReEDS'), ['reeds/dim/links/'])
    dim_head, dim_untracked = write_repo_state(dim_repo, Path(out, 'repos', 'DIM-v2'), ['configs/reeds_link/'])

    here = Path(__file__).resolve().parent
    for name in ['setup_hpc.sh', 'submit_cases.sh']:
        shutil.copy2(Path(here, name), Path(out, name))
    Path(out, 'cases.txt').write_text('\n'.join(args.cases) + '\n')
    Path(out, 'cases_file_name.txt').write_text(Path(args.cases_file).name + '\n')

    print(f'package written to {out}')
    print(f'ReEDS base commit {reeds_head}, {len(reeds_untracked)} untracked files carried')
    print(f'DIM-v2 base commit {dim_head}, {len(dim_untracked)} untracked files carried')
    for system, relative in systems.items():
        print(f'system {system} -> {relative.as_posix()}')


if __name__ == '__main__':
    main()
