"""
Build state policy inputs from inputs/state_policies/defaults.yaml and the override files
named by statepolicyscen.

runreeds.py merges the overrides onto defaults.yaml and records the result in
inputs_case/state_policies.yaml. Each input builder (the functions in INPUT_BUILDERS, and
get_techs_banned) reads that record and returns a dataframe in the format of the run input it
builds (get_techs_banned returns two), so copy_files.py can filter and write it like any other
region-indexed input.

Files the policies name are read only through read_policy_file (fixed columns) or
read_wide_override (a st column and one column per year), which check their layout, blank cells,
and numbers; a new input that names a file should use one of them.
"""

#%% Imports
import copy
import math
import warnings
from collections.abc import Hashable
from functools import partial
from pathlib import Path, PureWindowsPath

import numpy as np
import pandas as pd
import yaml

import reeds


#%% Constants
### Settings within each policy and their allowed values; settings named after a GAMS switch
### take that switch's values and set it for the run
SETTINGS = {
    'rps_ces': {'GSw_StateRPS': [0, 1], 'GSw_StateRPS_Carveouts': [0, 1]},
    'tech_bans': {
        'enabled': [True, False],
        'GSw_NukeStateBan': [0, 1, 2],
        'GSw_NukeStateBanCostMult': (int, float),
    },
    'storage_mandates': {'GSw_BatteryMandate': [0, 1]},
    'offshore_wind_mandates': {'GSw_OfsWindMandate': [0, 1]},
    'forced_retirements': {'enabled': [True, False]},
    'nuclear_subsidies': {'enabled': [True, False]},
}
### Parameters within each policy
PARAMETERS = {
    'rps_ces': [
        'acp_disallowed', 'acp_prices', 'oosfrac', 'recstyle',
        'unbundled_limit_ces', 'unbundled_limit_rps', 'rectable',
        'techs_banned_rps', 'techs_banned_ces', 'techs_banned_imports_rps', 'hydrofrac_policy',
        'rps_fraction', 'ces_fraction',
    ],
    'tech_bans': ['techs_banned'],
    'offshore_wind_mandates': ['offshore_req'],
    'storage_mandates': ['storage_mandates'],
    'forced_retirements': ['forced_retirements'],
    'nuclear_subsidies': ['nuclear_subsidies'],
}
POLICIES = {
    policy: list(SETTINGS[policy]) + PARAMETERS.get(policy, []) for policy in SETTINGS
}
### Inputs (runfiles.csv filename stems) built from the YAML, one per parameter
POLICY_INPUTS = [param for params in PARAMETERS.values() for param in params]
### Parameters with {year: value} maps, which set how years between listed years are filled
FILL_KEY = 'fill_missing_values'
FILL_METHODS = ['linear_interpolation', 'step_fill']
FILL_PARAMETERS = {
    'rps_ces': [
        'acp_prices', 'unbundled_limit_ces', 'unbundled_limit_rps', 'rps_fraction', 'ces_fraction',
    ],
    'offshore_wind_mandates': ['offshore_req'],
    'storage_mandates': ['storage_mandates'],
}
### acp_disallowed keys and the RPS/CES categories each one sets; bundled categories follow
### the requirement their credits count toward
ACP_CATEGORIES = {
    'RPS_All': ['RPS_All', 'RPS_Bundled'],
    'RPS_Wind': ['RPS_Wind'],
    'RPS_Solar': ['RPS_Solar'],
    'CES': ['CES', 'CES_Bundled'],
}
### GAMS has no independent bundled RPS/CES requirement equation, so ACP flags for these are
### not written
ACP_UNWRITTEN = ['RPS_Bundled', 'CES_Bundled']
### techs_banned tech group whose bans follow GSw_NukeStateBan, and the techs_banned row it
### is written as (all zeros, since the nuclear ban is applied with the zone list)
NUCLEAR_BAN_GROUP = 'NUCLEAR'
NUCLEAR_BAN = 'nuclear'
### rectable values for each kind of credit trade
REC_TRADE = {'unbundled': 1, 'bundled': 2}
### Values of RecStyle for each recstyle name
REC_STYLES = {'end_use': 0, 'busbar': 1, 'generation': 2}
### recstyle keys and the RPS/CES categories each one sets; carve-outs are measured like the
### overall RPS, and bundled categories have no requirement of their own
REC_STYLE_CATEGORIES = {'RPS_All': ['RPS_All', 'RPS_Wind', 'RPS_Solar'], 'CES': ['CES']}
### Merged policies for a run, written to inputs_case
RUN_FILE = 'state_policies.yaml'
### Folder in inputs_case for copies of the files named in the merged policies
RUN_FILES_DIR = 'state_policy_files'
### RPS categories in rps_fraction.csv
RPS_FRACTION_COLUMNS = ['rps_all', 'rps_solar', 'rps_wind']
# Key under rps_fraction and ces_fraction that names a file to use in place of the CSV
DEFAULT_FILE = 'default_file'
# Key that names a file applied after the state entries, replacing the states it lists
OVERRIDE_FILE = 'override_file'
# What a state's {year: value} map holds in each fill parameter but acp_prices, for messages
ENTRY_VALUES = {
    'unbundled_limit_rps': 'fraction', 'unbundled_limit_ces': 'fraction',
    'rps_fraction': 'fraction', 'ces_fraction': 'fraction',
    'offshore_req': 'MW', 'storage_mandates': 'MW',
}
# Parameters whose override_file has a st column and one column per year, as {param}.csv does
WIDE_OVERRIDE_PARAMETERS = {
    'rps_ces': ['acp_prices', 'unbundled_limit_ces', 'unbundled_limit_rps'],
    'offshore_wind_mandates': ['offshore_req'],
}


#%% Merging defaults and overrides
class UniqueKeyLoader(yaml.SafeLoader):
    r"""Load YAML safely, raising on a key repeated in one mapping, which safe_load would drop.

    Use it as yaml.load(f, Loader=UniqueKeyLoader). Every mapping is checked, at any depth.

    Raises:
        yaml.constructor.ConstructorError: A mapping repeats a key or has an unhashable key.
            The message gives the line and column of the mapping and of the key.

    Examples:
        >>> yaml.load('CA: 60\nMA: {2010: 50, 2020: 60}', Loader=UniqueKeyLoader)
        {'CA': 60, 'MA': {2010: 50, 2020: 60}}
        >>> yaml.load('CA: 60\nCA: 70', Loader=UniqueKeyLoader)
        Traceback (most recent call last):
            ...
        yaml.constructor.ConstructorError: while constructing a mapping
          in "<unicode string>", line 1, column 1:
            CA: 60
            ^
        found duplicate key 'CA'
          in "<unicode string>", line 2, column 1:
            CA: 70
            ^
        >>> yaml.load('MA: {2010: 50, 2010: 60}', Loader=UniqueKeyLoader)
        Traceback (most recent call last):
            ...
        yaml.constructor.ConstructorError: while constructing a mapping
          in "<unicode string>", line 1, column 5:
            MA: {2010: 50, 2010: 60}
                ^
        found duplicate key 2010
          in "<unicode string>", line 1, column 16:
            MA: {2010: 50, 2010: 60}
                           ^
        >>> yaml.load('? [CA, MA]\n: 60', Loader=UniqueKeyLoader)
        Traceback (most recent call last):
            ...
        yaml.constructor.ConstructorError: while constructing a mapping
          in "<unicode string>", line 1, column 1:
            ? [CA, MA]
            ^
        found unhashable key
          in "<unicode string>", line 1, column 3:
            ? [CA, MA]
              ^
    """

    def construct_mapping(self, node, deep=False):
        # Checked before SafeLoader resolves merge keys (<<), so a key can override a merged one
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, Hashable):
                raise yaml.constructor.ConstructorError(
                    'while constructing a mapping', node.start_mark,
                    'found unhashable key', key_node.start_mark)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    'while constructing a mapping', node.start_mark,
                    f'found duplicate key {key!r}', key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def get_override_paths(policy_dir, statepolicyscen):
    """Return the override files named by statepolicyscen, in the order they are applied.

    Each name in the list becomes scenarios/{name}.yaml; paths to YAML files are not allowed;
    later files replace earlier ones' values when merged. 'default' alone means no overrides; 
    in a list it is just a file name.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        statepolicyscen (str): 'default' for defaults.yaml alone, or a period-delimited list of
            names of scenarios/{name}.yaml, applied in order (e.g., 'none.nuclear_ban_only').

    Returns:
        list: The override file paths, empty for 'default'.

    Raises:
        FileNotFoundError: A named scenario file does not exist; the error lists all instances.
        ValueError: A name is empty or has folder parts, as determined by PureWindowsPath.
    """
    if statepolicyscen == 'default':
        return []
    names = statepolicyscen.split('.')
    # Windows rules treat / and \ as separators on every system, so folders are caught anywhere
    bad = [name for name in names if not name or PureWindowsPath(name).name != name]
    if bad:
        raise ValueError(
            f'statepolicyscen={statepolicyscen}: {bad} must be names of files in '
            'inputs/state_policies/scenarios, without folders')
    paths = [Path(policy_dir, 'scenarios', f'{name}.yaml') for name in names]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f'statepolicyscen={statepolicyscen} but missing: {missing}')
    return paths


def is_year(key):
    """Return whether a map key is a year"""
    # bool is a subclass of int, and YAML reads yes/no/true/false/on/off as bools
    return isinstance(key, int) and not isinstance(key, bool)


def is_trajectory(value):
    """Return whether value is a {year: value} map, which an override replaces as a whole"""
    return isinstance(value, dict) and len(value) > 0 and all(is_year(k) for k in value)


def check_year_maps(value, source, _name=''):
    """Make sure no map in value mixes year keys with other keys.

    A mixed map isn't a {year: value} map, so an override would merge it key by key and mix
    its year:value pairs with the defaults' year:value pairs.

    Args:
        value: One file's policies or a value within them.
        source (str): Name of the file, for the error message.
        _name (str): The path to value in the policies, e.g., 'rps_ces:acp_prices'. Internal;
            the function passes it when it calls itself on a nested map.

    Raises:
        ValueError: A map has both year keys and other keys.

    Examples:
        >>> check_year_maps({'rps_ces': {'acp_prices': {'NY': {2030: 45}}}}, 'a.yaml')
        >>> check_year_maps({'rps_ces': {'acp_prices': {'NY': {2030: 45, 'CA': 50}}}}, 'a.yaml')
        Traceback (most recent call last):
            ...
        ValueError: a.yaml: rps_ces:acp_prices:NY mixes years with other keys: ['CA']
    """
    if not isinstance(value, dict):
        return
    years = [k for k in value if is_year(k)]
    if years and len(years) < len(value):
        others = sorted(str(k) for k in value if not is_year(k))
        raise ValueError(f'{source}: {_name} mixes years with other keys: {others}')
    for key, item in value.items():
        check_year_maps(item, source, f'{_name}:{key}' if _name else str(key))


def is_number(value):
    """Return whether value is a finite int or float (not a bool, which YAML reads from yes/no)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_fill_values(policies, source):
    """Raise a ValueError if a year map in a parameter with fill_missing_values is not valid.

    These parameters' year maps hold numbers (fractions, prices, or MW), so each year must be
    unquoted and each value a finite number. Other parameters are skipped; their year maps can
    hold other values (e.g., forced_retirements' techs), and their keys can be digit strings
    (e.g., quoted county FIPS codes like '06037' in techs_banned). acp_prices also takes one
    price for all years, for its default and for each state, which must be a finite number too.
    In the other parameters, each state's entry must be a {year: value} map; in ces_fraction it
    can also be a file name, and in rps_fraction it is a map of categories, each a map or a file
    name.

    Args:
        policies (dict): One file's policies, e.g., from defaults.yaml or an override file.
        source (str): Name of the file, for the error message.

    Raises:
        ValueError: A map in FILL_PARAMETERS has a quoted year, a year map there has a value
            that is not a finite number, an acp_prices price for all years is not one, or a
            state's entry in another parameter does not have the shape above.

    Examples:
        >>> check_fill_values({'rps_ces': {'acp_prices': {'MA': {2030: 50}}}}, 'a')
        >>> check_fill_values({'rps_ces': {'acp_prices': {'MA': {'2030': 50}}}}, 'a')
        Traceback (most recent call last):
            ...
        ValueError: a: rps_ces:acp_prices:MA has quoted years ['2030']; write them without quotes
        >>> check_fill_values({'rps_ces': {'acp_prices': {'MA': {2030: 'high'}}}}, 'a')
        Traceback (most recent call last):
            ...
        ValueError: a: rps_ces:acp_prices:MA must have a number for each year; got {2030: 'high'}
    """
    for policy, params in FILL_PARAMETERS.items():
        for param in params:
            check_year_values(policies.get(policy, {}).get(param), source, f'{policy}:{param}')
    # acp_prices also takes one price for all years, for its default and for each state
    bad = {
        key: value for key, value in policies.get('rps_ces', {}).get('acp_prices', {}).items()
        if key not in (FILL_KEY, OVERRIDE_FILE) and value is not None
        and not isinstance(value, dict) and not is_number(value)
    }
    if bad:
        raise ValueError(
            f'{source}: rps_ces:acp_prices entries must be a number or a {{year: price}} map; '
            f'got {bad}')
    for policy, params in FILL_PARAMETERS.items():
        for param in params:
            if param not in ENTRY_VALUES:
                continue
            unit = ENTRY_VALUES[param]
            for st, entry in policies.get(policy, {}).get(param, {}).items():
                if st in (FILL_KEY, DEFAULT_FILE, OVERRIDE_FILE) or entry is None:
                    continue
                name = f'{policy}:{param}:{st}'
                if param != 'rps_fraction':
                    check_state_entry(entry, source, name, unit, param == 'ces_fraction')
                    continue
                if not isinstance(entry, dict):
                    raise ValueError(
                        f'{source}: {name} must be a map of {RPS_FRACTION_COLUMNS}; got {entry!r}')
                for column, item in entry.items():
                    check_state_entry(item, source, f'{name}:{column}', unit, True)


def check_state_entry(entry, source, name, unit, file_ok):
    """Raise a ValueError unless entry is null, a {year: value} map, or (if file_ok) a file name.

    Checks only the entry's shape. The years and values inside a map are checked by
    check_year_values, and a named file by the parameter's builder.

    Args:
        entry: One state's entry in a fill parameter (or one category's, for rps_fraction).
        source (str): Name of the file, for the error message.
        name (str): The path to entry in the policies, e.g., 'storage_mandates:storage_mandates:MA'.
        unit (str): What the map's values are, for the message (e.g., 'fraction' or 'MW').
        file_ok (bool): Whether entry can also be a file name, as in rps_fraction and
            ces_fraction.

    Raises:
        ValueError: entry is not null, a {year: value} map, or (if file_ok) a string.

    Examples:
        >>> check_state_entry({2030: 500}, 'a', 'storage_mandates:MA', 'MW', False)
        >>> check_state_entry('ny.csv', 'a', 'ces_fraction:NY', 'fraction', True)
        >>> check_state_entry(500, 'a', 'storage_mandates:MA', 'MW', False)
        Traceback (most recent call last):
            ...
        ValueError: a: storage_mandates:MA must be a {year: MW} map; got 500
        >>> check_state_entry(0.5, 'a', 'ces_fraction:VA', 'fraction', True)
        Traceback (most recent call last):
            ...
        ValueError: a: ces_fraction:VA must be a {year: fraction} map or a file name; got 0.5
    """
    if entry is None or is_trajectory(entry) or (file_ok and isinstance(entry, str)):
        return
    shape = f'{{year: {unit}}} map' + (' or a file name' if file_ok else '')
    raise ValueError(f'{source}: {name} must be a {shape}; got {entry!r}')


def check_year_values(value, source, name):
    """Raise a ValueError for quoted years or a non-number in any year map within value.

    Args:
        value: A parameter or an entry within it; only maps are checked.
        source (str): Name of the file, for the error message.
        name (str): The path to value in the policies, e.g., 'rps_ces:acp_prices'.

    Raises:
        ValueError: A map has a quoted year, or a year map has a value that is not a finite
            number (a bool, string, list, null, .nan, or .inf).
    """
    if not isinstance(value, dict):
        return
    # Quoted years aren't years, so they'd be read as states or mixed in with real years
    quoted = sorted(key for key in value if isinstance(key, str) and key.isdigit())
    if quoted:
        raise ValueError(
            f'{source}: {name} has quoted years {quoted}; write them without quotes')
    if is_trajectory(value):
        bad = {year: v for year, v in value.items() if not is_number(v)}
        if bad:
            raise ValueError(f'{source}: {name} must have a number for each year; got {bad}')
        return
    for key, item in value.items():
        check_year_values(item, source, f'{name}:{key}')


def merge_policies(base, override, source, _keys=()):
    """Merge override into base, changing base in place.

    Maps merge key by key. A {year: value} map, a list, or any other value replaces the base
    value as a whole, so an override's years never mix with the defaults'. null deletes the
    base entry.

    Args:
        base (dict): Policies to merge into, e.g., from defaults.yaml.
        override (dict): Policies from one override file.
        source (str): Name of the override file, for error messages.
        _keys (tuple): The path to base in the nested policies, e.g., ('rps_ces', 'acp_prices').
            Used to name entries in errors.
            Internal; the function passes it when it calls itself on a nested map.

    Returns:
        dict: base, after the merge.

    Raises:
        ValueError: A map is empty.
        KeyError: An entry is set to null but is not in base.

    Examples:
        >>> base = {'rps_ces': {'acp_prices': {'default': 50, 'NY': {2025: 30, 2030: 40}}}}
        >>> override = {'rps_ces': {'acp_prices': {'default': 60, 'NY': {2030: 45}}}}
        >>> merge_policies(base, override, 'example.yaml')
        {'rps_ces': {'acp_prices': {'default': 60, 'NY': {2030: 45}}}}
        >>> merge_policies(base, {'rps_ces': {'acp_prices': {'NY': None}}}, 'example.yaml')
        {'rps_ces': {'acp_prices': {'default': 60}}}
    """
    for key, value in override.items():
        keys = _keys + (key,)
        name = ':'.join(str(k) for k in keys)
        if value is None:
            if key not in base:
                raise KeyError(f'{source}: {name} is set to null but is not in the defaults')
            del base[key]
        elif isinstance(value, dict) and not value:
            # Merging an empty map changes nothing, which a user expecting it to clear would miss
            raise ValueError(
                f'{source}: {name} is an empty map, which changes nothing; set its entries to '
                'null to remove them, or use the policy switch to turn it off')
        elif (
            isinstance(value, dict) and isinstance(base.get(key), dict)
            and not is_trajectory(value) and not is_trajectory(base[key])
        ):
            merge_policies(base[key], value, source, keys)
        else:
            base[key] = copy.deepcopy(value)
    return base


def check_policies(policies, source):
    """Make sure a policies file has the right shape and uses only known names.

    The file, each policy, and each parameter must be a map, and no policy, setting, or parameter
    may be null; only entries within parameters can be removed. Only the top two levels' names
    are checked; the builders check the keys inside parameters. No map at any level may mix
    year keys with other keys, and the year maps of parameters with fill_missing_values must
    have unquoted years and numbers (see check_fill_values).

    Args:
        policies (dict): One file's policies, e.g., from defaults.yaml or an override file.
        source (str): Name of the file, for the error message.

    Raises:
        TypeError: The file, a policy, or a parameter is not a map.
        KeyError: The file has unknown policies or parameters; all are listed.
        ValueError: The file is empty, a policy, setting, or parameter is null, a map mixes
            year keys with other keys, or an entry of a parameter with fill_missing_values is
            not valid (see check_fill_values).

    Examples:
        >>> check_policies({'tech_bans': {'GSw_NukeStateBan': 0}}, 'test.yaml')
        >>> check_policies({'tech_ban': {'GSw_NukeStateBan': 0}}, 'test.yaml')
        Traceback (most recent call last):
            ...
        KeyError: "Unknown policies or parameters in test.yaml: {'tech_ban': ['GSw_NukeStateBan']}"
        >>> check_policies({'rps_ces': {'acp_price': {'NY': 30}}}, 'test.yaml')
        Traceback (most recent call last):
            ...
        KeyError: "Unknown policies or parameters in test.yaml: {'rps_ces': ['acp_price']}"
    """
    # get_policies turns an empty override file into {}, so only an empty defaults.yaml is None
    if policies is None:
        raise ValueError(f'{source} is empty')
    if not isinstance(policies, dict):
        raise TypeError(f'{source} must be a map of policies, not {type(policies).__name__}')
    unknown = {}
    for policy, params in policies.items():
        if params is None:
            raise ValueError(f'{source}: {policy} cannot be null')
        if not isinstance(params, dict):
            raise TypeError(f'{source}: {policy} must be a map, not {type(params).__name__}')
        extra = sorted(set(params) - set(POLICIES.get(policy, [])))
        if (policy not in POLICIES) or extra:
            unknown[policy] = extra
        for key, value in params.items():
            name = f'{policy}:{key}'
            if value is None:
                raise ValueError(f'{source}: {name} cannot be null')
            if key in PARAMETERS.get(policy, []) and not isinstance(value, dict):
                raise TypeError(f'{source}: {name} must be a map, not {type(value).__name__}')
    # Raise after the loop so the error lists every unknown name in the file
    if unknown:
        raise KeyError(f'Unknown policies or parameters in {source}: {unknown}')
    check_fill_values(policies, source)
    check_year_maps(policies, source)


def check_settings(policies, source):
    """Make sure the merged policies have every setting, each with an allowed value.

    Checks, in order: every setting in SETTINGS is present and has one of its allowed values (a
    listed value of the same type, so 1 doesn't match true; or a number for a numeric setting);
    each parameter that takes a fill method has a valid one; rps_fraction and ces_fraction
    each name a default_file; acp_prices has a numeric default; acp_disallowed and recstyle
    each have a valid default (see read_acp_flags and read_recstyles); and rectable has the
    shape get_rectable needs (see check_rectable). Settings that have no effect together are warned
    about, not rejected.

    Args:
        policies (dict): Merged policies, as from get_policies.
        source (str): Names of the files merged, for messages (e.g., 'defaults.yaml + none.yaml').

    Raises:
        KeyError: A setting, rps_fraction, ces_fraction, rectable, or one of its keys is missing.
        TypeError: An entry in rectable has the wrong type.
        ValueError: A setting, fill method, default_file, or acp_prices' default has a value it
            cannot take; acp_disallowed's or recstyle's default is missing or invalid; or a
            rectable buyer uses a trade kind other than unbundled or bundled.
            For a switch set to an unquoted off/on/yes/no, which YAML reads as a bool, the
            message says so.

    Warns:
        UserWarning: GSw_StateRPS_Carveouts is on with GSw_StateRPS off, or GSw_NukeStateBan is
            on with tech_bans:enabled false.

    Examples:
        >>> check_settings({}, 'a.yaml')
        Traceback (most recent call last):
            ...
        KeyError: 'a.yaml: rps_ces:GSw_StateRPS is missing'
    """
    for policy, settings in SETTINGS.items():
        for setting, allowed in settings.items():
            name = f'{policy}:{setting}'
            if setting not in policies.get(policy, {}):
                raise KeyError(f'{source}: {name} is missing')
            value = policies[policy][setting]
            if isinstance(allowed, tuple):
                ok = isinstance(value, allowed) and not isinstance(value, bool)
            else:
                # bool is a subclass of int, so 1 would otherwise match True
                ok = any(value == a and type(value) is type(a) for a in allowed)
            if not ok:
                hint = (
                    ' (YAML reads unquoted off/on/yes/no as false/true)'
                    if isinstance(value, bool) and not isinstance(allowed, tuple)
                    and not any(isinstance(a, bool) for a in allowed) else ''
                )
                raise ValueError(
                    f'{source}: {name} = {value!r} but must be one of {allowed}{hint}')
    # GAMS applies the carveouts only with the state RPS/CES on
    if policies['rps_ces']['GSw_StateRPS_Carveouts'] and not policies['rps_ces']['GSw_StateRPS']:
        warnings.warn(
            f'{source}: rps_ces:GSw_StateRPS_Carveouts = '
            f"{policies['rps_ces']['GSw_StateRPS_Carveouts']} has no effect "
            'with rps_ces:GSw_StateRPS = 0')
    # The switch is still passed to GAMS, but the YAML then bans nuclear in no zone
    if (not policies['tech_bans']['enabled']) and policies['tech_bans']['GSw_NukeStateBan']:
        warnings.warn(
            f"{source}: tech_bans:GSw_NukeStateBan = {policies['tech_bans']['GSw_NukeStateBan']} "
            'has no effect with tech_bans:enabled = false, since no zone is then on the nuclear '
            'ban list')
    for policy, params in FILL_PARAMETERS.items():
        for param in params:
            if param in policies.get(policy, {}):
                split_fill_method(policies[policy][param], f'{source}: {policy}:{param}')
    for param in ['rps_fraction', 'ces_fraction']:
        if param not in policies['rps_ces']:
            raise KeyError(f'{source}: rps_ces:{param} is missing')
        value = policies['rps_ces'][param].get(DEFAULT_FILE)
        if not isinstance(value, str):
            raise ValueError(
                f'{source}: rps_ces:{param}:{DEFAULT_FILE} must be a file name (e.g., '
                f'{param}.csv); got {value!r}')
    # get_acp_prices gives this price to every state with a requirement that isn't listed
    value = policies['rps_ces']['acp_prices'].get('default')
    if not is_number(value):
        raise ValueError(
            f'{source}: rps_ces:acp_prices:default must be a number (the price for states '
            f'not listed); got {value!r}')
    # get_acp_disallowed and get_recstyle fill each state's unlisted keys from these defaults
    for param, read in [('acp_disallowed', read_acp_flags), ('recstyle', read_recstyles)]:
        name = f'rps_ces:{param}:default'
        value = policies['rps_ces'].get(param, {}).get('default')
        if value is None:
            raise ValueError(
                f'{source}: {name} is missing (the value for states and keys not listed)')
        read(value, f'{source}: {name}')
    if 'rectable' not in policies['rps_ces']:
        raise KeyError(f'{source}: rps_ces:rectable is missing')
    check_rectable(policies['rps_ces']['rectable'], source)


def check_rectable(rectable, source):
    """Make sure rectable has the shape get_rectable needs.

    rectable needs non_us (a list of names), groups ({group: [members]}), and trade
    ({buyer: {unbundled: [sellers], bundled: [sellers]}}, either kind optional). An override can
    delete any of the three with null or replace it with another type. Whether the names are
    known depends on the run's states and zone hierarchy, so that check is left to get_rectable.

    Args:
        rectable (dict): The merged rps_ces:rectable.
        source (str): Names of the files merged, for messages (e.g., 'defaults.yaml + none.yaml').

    Raises:
        KeyError: non_us, groups, or trade is missing.
        TypeError: non_us, a group, or a seller list is not a list of names, or groups, trade,
            or a buyer's entry is not a map.
        ValueError: A buyer uses a trade kind other than unbundled or bundled.

    Examples:
        >>> rectable = {'non_us': [], 'groups': {}, 'trade': {'CA': {'unbundled': ['CA']}}}
        >>> check_rectable(rectable, 'a')
        >>> rectable['trade']['CA']['unbundled'] = 'CA'
        >>> check_rectable(rectable, 'a')  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        TypeError: a: rps_ces:rectable:trade:CA:unbundled must be a list of names (...); got 'CA'
    """
    name = f'{source}: rps_ces:rectable'
    # An override can delete these with null, but the builders need all three
    for key in ['non_us', 'groups', 'trade']:
        if key not in rectable:
            raise KeyError(f'{name}:{key} is missing')

    def check_names(value, path):
        """Raise a TypeError unless value is a list of strings.

        Args:
            value: The entry to check, e.g., non_us or a buyer's unbundled sellers.
            path (str): The entry's place in rectable, for the message (e.g., 'trade:CA:bundled').
        """
        if not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            raise TypeError(
                f"{name}:{path} must be a list of names (quote 'ON', which YAML otherwise reads "
                f'as true); got {value!r}')

    check_names(rectable['non_us'], 'non_us')
    for key in ['groups', 'trade']:
        if not isinstance(rectable[key], dict):
            raise TypeError(f'{name}:{key} must be a map, not {type(rectable[key]).__name__}')
    for group, members in rectable['groups'].items():
        check_names(members, f'groups:{group}')
    # A buyer that isn't a map can't be checked further, so this check stops at the first error
    for buyer, trade in rectable['trade'].items():
        if not isinstance(trade, dict):
            raise TypeError(
                f'{name}:trade:{buyer} must be a map like {{unbundled: [sellers]}}, not '
                f'{type(trade).__name__}')
    unknown = {
        buyer: sorted(set(trade) - set(REC_TRADE), key=str)
        for buyer, trade in rectable['trade'].items()
    }
    unknown = {buyer: kinds for buyer, kinds in unknown.items() if kinds}
    if unknown:
        raise ValueError(
            f'{name}:trade has unknown kinds {unknown}; each must be one of {list(REC_TRADE)}')
    for buyer, trade in rectable['trade'].items():
        for kind, sellers in trade.items():
            check_names(sellers, f'trade:{buyer}:{kind}')


def split_fill_method(entries, name):
    """Return a parameter's fill method, and its entries without it.

    The fill method is kept in the same map as the parameter's data, under fill_missing_values.
    The entries are copied, so the caller's policies keep the key.

    Args:
        entries (dict): The parameter's map, e.g., the acp_prices map from the policies.
        name (str): The parameter's path in the policies, for the error message (e.g.,
            'rps_ces:acp_prices').

    Returns:
        tuple: The fill method ('linear_interpolation' or 'step_fill'), and a copy of entries
            without fill_missing_values.

    Raises:
        ValueError: fill_missing_values is missing or isn't one of the fill methods.

    Examples:
        >>> split_fill_method({'fill_missing_values': 'step_fill', 'CA': 50}, 'rps_ces:acp_prices')
        ('step_fill', {'CA': 50})
        >>> split_fill_method({'CA': 50}, 'rps_ces:acp_prices')  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        ValueError: rps_ces:acp_prices:fill_missing_values is missing; set it to one of [...]
    """
    entries = dict(entries)
    method = entries.pop(FILL_KEY, None)
    if method is None:
        raise ValueError(f'{name}:{FILL_KEY} is missing; set it to one of {FILL_METHODS}')
    if method not in FILL_METHODS:
        raise ValueError(f'{name}:{FILL_KEY} = {method!r} but must be one of {FILL_METHODS}')
    return method, entries


def fill_years(points, years, method):
    """Return values for years from a {year: value} map, held or interpolated between listed years.

    Values are held after the last listed year and are NaN before the first.

    Args:
        points (dict): Values by year, e.g., {2025: 0.2, 2030: 0.5}.
        years (list[int] | np.ndarray): Years to return values for.
        method (str): 'step_fill' holds each listed value until the next listed year;
            'linear_interpolation' interpolates linearly between listed years.

    Returns:
        pd.Series: One value per year in the years argument, indexed by year.

    Examples:
        >>> points = {2025: 0.2, 2030: 0.5}
        >>> years = [2020, 2025, 2027, 2030, 2035]
        >>> fill_years(points, years, 'step_fill').tolist()
        [nan, 0.2, 0.2, 0.5, 0.5]
        >>> fill_years(points, years, 'linear_interpolation').round(2).tolist()
        [nan, 0.2, 0.32, 0.5, 0.5]
    """
    points = pd.Series({int(y): float(v) for y, v in points.items()}).sort_index()
    years = np.asarray(years)
    if method == 'step_fill':
        values = points.reindex(sorted(set(points.index) | set(years))).ffill().reindex(years)
    else:
        values = pd.Series(np.interp(years, points.index, points.values), index=years)
    return values.where(years >= points.index[0])


def get_policies(policy_dir, statepolicyscen='default'):
    """Merge the override files named by statepolicyscen onto defaults.yaml and check the result.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        statepolicyscen (str): 'default' for defaults.yaml alone, or a period-delimited list of
            names of scenarios/{name}.yaml, applied in order (e.g., 'none.nuclear_ban_only').

    Returns:
        dict: The merged policies.

    Raises:
        FileNotFoundError, KeyError, TypeError, ValueError: The errors of get_override_paths,
            check_policies, merge_policies, check_settings, and check_policy_files.
        yaml.YAMLError: A file is not valid YAML, or a map in it repeats a key or has a key
            that is a list or map.
    """
    defaults_path = Path(policy_dir, 'defaults.yaml')
    with open(defaults_path, encoding='utf-8') as f:
        policies = yaml.load(f, Loader=UniqueKeyLoader)
    check_policies(policies, defaults_path.name)
    sources = [defaults_path.name]
    for path in get_override_paths(policy_dir, statepolicyscen):
        with open(path, encoding='utf-8') as f:
            override = yaml.load(f, Loader=UniqueKeyLoader)
        # An empty file, or one with only comments, loads as None and changes nothing
        if override is None:
            override = {}
        check_policies(override, path.name)
        merge_policies(policies, override, path.name)
        sources.append(path.name)
    check_settings(policies, ' + '.join(sources))
    check_policy_files(policy_dir, policies)
    return policies


def get_policy_files(policies):
    """Return the files the policies name, each with the entries that name it.

    File names are relative to inputs/state_policies. Files can be named by rps_fraction's and
    ces_fraction's default_file and override_file, by a state entry in either one in place of
    a {year: value} map, and by the override_file of storage_mandates and of each parameter in
    WIDE_OVERRIDE_PARAMETERS. check_policy_files checks these at launch, and
    write_run_policies copies them into the run.

    Args:
        policies (dict): The merged policies, as get_policies returns them.

    Returns:
        dict: {file name: [entries that name it]}, sorted by file name; an entry is its place
        in the policies (e.g., 'rps_ces:rps_fraction:NY:rps_all').

    Examples:
        >>> rps_ces = {
        ...     'rps_fraction': {
        ...         'default_file': 'rps_fraction.csv',
        ...         'NY': {'rps_all': 'trajectories/ny.csv', 'rps_solar': {2030: 0.1}},
        ...     },
        ...     'ces_fraction': {'fill_missing_values': 'step_fill', 'VA': {2030: 0.5}},
        ... }
        >>> for name, entries in get_policy_files({'rps_ces': rps_ces}).items():
        ...     print(name, entries)
        rps_fraction.csv ['rps_ces:rps_fraction:default_file']
        trajectories/ny.csv ['rps_ces:rps_fraction:NY:rps_all']
    """
    where = {}

    def add(name, entry):
        """Record that entry names the file name, if name is a file name."""
        if isinstance(name, str):
            where.setdefault(name, []).append(entry)

    rps_fraction = policies['rps_ces'].get('rps_fraction', {})
    for key in [DEFAULT_FILE, OVERRIDE_FILE]:
        add(rps_fraction.get(key), f'rps_ces:rps_fraction:{key}')
    # Include rps_fraction (state, RPS category)-specific files
    for st, columns in rps_fraction.items():
        if isinstance(columns, dict):
            for column, name in columns.items():
                add(name, f'rps_ces:rps_fraction:{st}:{column}')
    # Include ces_fraction files; its state entries have no RPS category level, so take all values
    for key, name in policies['rps_ces'].get('ces_fraction', {}).items():
        if key != FILL_KEY:
            add(name, f'rps_ces:ces_fraction:{key}')
    # Include remaining override files
    params = [('storage_mandates', 'storage_mandates')] + [
        (policy, param) for policy, params in WIDE_OVERRIDE_PARAMETERS.items() for param in params
    ]
    for policy, param in params:
        add(policies.get(policy, {}).get(param, {}).get(OVERRIDE_FILE),
            f'{policy}:{param}:{OVERRIDE_FILE}')
    return {name: where[name] for name in sorted(where)}


def check_policy_files(policy_dir, policies):
    """Raise an error unless every file the policies name is inside policy_dir and exists.

    This runs at launch so a bad file name stops the run before input processing and so
    write_run_policies can copy every file into the run. The files are listed by
    get_policy_files. Each check names every file that fails it, with the entries that name it.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        policies (dict): The merged policies, as get_policies returns them.

    Raises:
        ValueError: A file name is an absolute path or leads outside policy_dir
            (e.g., '../rps_fraction.csv').
        FileNotFoundError: A named file does not exist in policy_dir.

    Examples:
        >>> def rps_default(name):
        ...     return {'rps_ces': {'rps_fraction': {'default_file': name}}}
        >>> policy_dir = 'inputs/state_policies'
        >>> check_policy_files(policy_dir, rps_default('../a.csv'))  # doctest: +ELLIPSIS
        Traceback (most recent call last):
        ValueError: State policy files must be paths inside ...: {'../a.csv': [...]}
        >>> check_policy_files(policy_dir, rps_default('rps_fractoin.csv'))  # doctest: +ELLIPSIS
        Traceback (most recent call last):
        FileNotFoundError: State policies name files that are not in ...: {'rps_fractoin.csv': ...}
    """
    policy_dir = Path(policy_dir).resolve()
    files = get_policy_files(policies)
    outside = {
        name: entries for name, entries in files.items()
        if Path(name).is_absolute()
        or not policy_dir.joinpath(name).resolve().is_relative_to(policy_dir)
    }
    if outside:
        raise ValueError(
            f'State policy files must be paths inside inputs/state_policies: {outside}')
    missing = {
        name: entries for name, entries in files.items()
        if not policy_dir.joinpath(name).is_file()
    }
    if missing:
        raise FileNotFoundError(
            f'State policies name files that are not in {policy_dir}: {missing}')


def derive_switches(policies):
    """Return the GAMS switches (the GSw_* settings) set in the policies, with their values.

    These switches have no rows in the cases files, so runreeds.py adds them to each case to pass
    to GAMS.

    Args:
        policies (dict): Merged policies, as from get_policies.

    Returns:
        dict: {switch: value} for every setting named after a GAMS switch (GSw_*).

    Examples:
        >>> policies = {policy: dict.fromkeys(settings, 1) for policy, settings in SETTINGS.items()}
        >>> policies['tech_bans']['GSw_NukeStateBan'] = 2
        >>> for switch, value in derive_switches(policies).items():
        ...     print(switch, value)
        GSw_StateRPS 1
        GSw_StateRPS_Carveouts 1
        GSw_NukeStateBan 2
        GSw_NukeStateBanCostMult 1
        GSw_BatteryMandate 1
        GSw_OfsWindMandate 1
    """
    return {
        setting: policies[policy][setting]
        for policy, settings in SETTINGS.items() for setting in settings
        if setting.startswith('GSw_')
    }


def write_run_policies(policy_dir, statepolicyscen, inputs_case):
    """Record the merged policies for a run so later edits to the repo's files don't change it.

    Writes inputs_case/state_policies.yaml, with a first-line comment naming the files merged,
    and copies every file the policies name to inputs_case/state_policy_files/, under the same
    path relative to policy_dir. The input builders read these copies.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        statepolicyscen (str): 'default' for defaults.yaml alone or a period-delimited list of
            names of scenarios/{name}.yaml, applied in order (e.g., 'none.nuclear_ban_only').
        inputs_case (str | Path): The run's inputs_case folder, which must already exist.

    Raises:
        FileNotFoundError: inputs_case does not exist.

    Also raises any error get_policies raises for statepolicyscen or the policy files.
    """
    policies = get_policies(policy_dir, statepolicyscen)
    sources = ['defaults.yaml'] + [
        f'scenarios/{p.name}' for p in get_override_paths(policy_dir, statepolicyscen)]
    with open(Path(inputs_case, RUN_FILE), 'w', encoding='utf-8') as f:
        f.write(
            f'# Merged from inputs/state_policies/: {", ".join(sources)} '
            f'(statepolicyscen={statepolicyscen})\n'
        )
        yaml.safe_dump(policies, f, sort_keys=False, default_flow_style=None, width=100)
    # Copy named files so later edits to them don't change what the run used
    for name in get_policy_files(policies):
        dest = Path(inputs_case, RUN_FILES_DIR, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        Path(policy_dir, name).copy(dest)


def read_run_policies(inputs_case):
    """Return the merged policies recorded for a run.

    Args:
        inputs_case (str | Path): The run's inputs_case folder.

    Returns:
        dict: The merged policies, as written by write_run_policies.

    Raises:
        FileNotFoundError: The run has no state policies record.
        yaml.YAMLError: The record is not valid YAML, or a map in it repeats a key or has a key
            that is a list or map.
    """
    with open(Path(inputs_case, RUN_FILE), encoding='utf-8') as f:
        return yaml.load(f, Loader=UniqueKeyLoader)


#%% Inputs
def read_model_states(policy_dir):
    """Return the two-letter codes of the states ReEDS models, sorted.

    These are the 48 contiguous states, without AK, HI, or DC, as listed in
    inputs/zones/state_groups.csv.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder; state_groups.csv is found
            from its parent.

    Returns:
        list: The state codes, e.g., ['AL', 'AR', 'AZ', ...].
    """
    return sorted(pd.read_csv(Path(policy_dir).parent.joinpath('zones', 'state_groups.csv'))['st'])


def check_states(states, allowed, name):
    """Raise a ValueError if states includes any not in allowed.

    Args:
        states: The states to check; a dict's keys, a list, or a column (e.g., df['st']).
        allowed: The states that are valid here, e.g., read_model_states(policy_dir).
        name (str): Where the states come from, to start the message (e.g., 'storage_mandates').

    Raises:
        ValueError: A state is not in allowed; the message lists each one, sorted, with a hint
            if one is true or false (e.g., from an unquoted ON).

    Examples:
        >>> check_states({'CA': 1, 'NY': 1}, ['CA', 'NY', 'TX'], 'storage_mandates')
        >>> check_states({'CA': 1, 'CX': 1}, ['CA', 'NY', 'TX'], 'storage_mandates')
        Traceback (most recent call last):
            ...
        ValueError: storage_mandates has unknown states: ['CX']
    """
    # key=str so a YAML key read as true or false (e.g., ON) can be sorted with the strings
    unknown = sorted(set(states) - set(allowed), key=str)
    if unknown:
        hint = ''
        if any(isinstance(state, bool) for state in unknown):
            hint = " (quote 'ON', which YAML otherwise reads as true)"
        raise ValueError(f'{name} has unknown states: {unknown}{hint}')


def check_blank_cells(df, columns, name):
    """Raise a ValueError if any of the given columns of a named file has a blank cell.

    Rows are numbered as in a spreadsheet, with the header as row 1, assuming the file has no
    empty lines.

    Args:
        df (pd.DataFrame): The file as read by pd.read_csv.
        columns (list): The columns that must be filled.
        name (str): Where the file is named and its name, to start the message.

    Raises:
        ValueError: A cell is blank; the message lists the rows for each column.

    Examples:
        >>> df = pd.DataFrame({'*st': ['MA', 'MA'], 't': [2030, 2035], 'MW': [1000, None]})
        >>> check_blank_cells(df, ['*st', 't'], 'goals.csv')
        >>> check_blank_cells(df, df.columns, 'goals.csv')
        Traceback (most recent call last):
            ...
        ValueError: goals.csv has blank cells (column: rows): {'MW': [3]}
    """
    blank = {c: list(df.index[df[c].isna()] + 2) for c in columns if df[c].isna().any()}
    if blank:
        raise ValueError(f'{name} has blank cells (column: rows): {blank}')


def check_number_cells(df, columns, name, whole=()):
    """Raise a ValueError if a filled cell in the given columns of a named file is not a number.

    Blank cells are skipped (check_blank_cells reports those where they aren't allowed). A cell
    must be a finite number: text such as high or 1,000, inf, and TRUE or FALSE are not. Rows are
    numbered as in check_blank_cells.

    Args:
        df (pd.DataFrame): The file as read by pd.read_csv.
        columns (list): The columns that must hold numbers.
        name (str): Where the file is named and its name, to start the message.
        whole (iterable): Columns whose numbers must also be whole, such as a year column.

    Raises:
        ValueError: A cell is not a finite number, or not a whole number in a whole column; the
            message lists the rows for each column.

    Examples:
        >>> df = pd.DataFrame({'*st': ['MA', 'MA'], 't': [2030, 2035.5], 'MW': ['1000', 'high']})
        >>> check_number_cells(df, ['MW'], 'goals.csv')
        Traceback (most recent call last):
            ...
        ValueError: goals.csv has cells that are not finite numbers (column: rows): {'MW': [3]}
        >>> check_number_cells(df, ['t'], 'goals.csv', whole=['t'])
        Traceback (most recent call last):
            ...
        ValueError: goals.csv has cells that are not whole numbers (column: rows): {'t': [3]}
    """
    bad, not_whole = {}, {}
    for column in columns:
        filled = df[column].notna()
        values = pd.to_numeric(df[column], errors='coerce')
        # read_csv reads TRUE and FALSE as bools, which pandas would otherwise count as numbers
        is_bool = df[column].map(lambda v: isinstance(v, (bool, np.bool_)))
        wrong = filled & (is_bool | ~np.isfinite(values.astype(float)))
        if wrong.any():
            bad[column] = list(df.index[wrong] + 2)
        elif column in whole and (filled & (values % 1 != 0)).any():
            not_whole[column] = list(df.index[filled & (values % 1 != 0)] + 2)
    if bad:
        raise ValueError(f'{name} has cells that are not finite numbers (column: rows): {bad}')
    if not_whole:
        raise ValueError(f'{name} has cells that are not whole numbers (column: rows): {not_whole}')


def check_scopes(scopes, allowed, name):
    """Raise a ValueError if scopes includes any key not in allowed.

    A ban can be given by state (st) or by county, so its keys must be among those.

    Args:
        scopes (dict): A ban, e.g., {'st': ['CA'], 'county': [36059]}; only its keys are checked.
        allowed (list): The scopes that are valid, e.g., ['st', 'county'].
        name (str): Where the ban comes from, for the message (e.g., 'techs_banned').

    Raises:
        ValueError: A scope is not in allowed; the message lists every scope given, sorted.

    Examples:
        >>> check_scopes({'st': ['CA'], 'county': [36059]}, ['st', 'county'], 'ban')
        >>> check_scopes({'st': ['CA'], 'zone': ['p1']}, ['st', 'county'], 'ban')
        Traceback (most recent call last):
            ...
        ValueError: The regional scope of ban must be one of ['st', 'county']; got ['st', 'zone']
    """
    if not set(scopes).issubset(allowed):
        raise ValueError(
            f'The regional scope of {name} must be one of {allowed}; got {sorted(scopes)}'
        )


def read_acp_flags(flags, name):
    """Check an acp_disallowed entry and return it as {ACP_CATEGORIES key: true/false}.

    An entry is true or false for all four keys (RPS_All, RPS_Wind, RPS_Solar, CES) or a map of
    some of them. The result can be partial or empty; the caller fills the rest from the
    default. The bundled categories can't be set; they follow RPS_All and CES.

    Args:
        flags (bool | dict): The entry from the YAML.
        name (str): Where the entry is, for messages (e.g., 'acp_disallowed:NY').

    Returns:
        dict: {key: bool} for the keys given, or for all four keys if flags is a bool.

    Raises:
        ValueError: flags is not a bool or a map of bools (1 and 0 are not accepted), or a map
            has a key other than the four.

    Examples:
        >>> read_acp_flags(True, 'acp_disallowed:MA')
        {'RPS_All': True, 'RPS_Wind': True, 'RPS_Solar': True, 'CES': True}
        >>> read_acp_flags({'CES': True}, 'acp_disallowed:NY')
        {'CES': True}
        >>> read_acp_flags({'CES': 1}, 'acp_disallowed:NY')  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        ValueError: acp_disallowed:NY must be true, false, or a {...} map; got {'CES': 1}
        >>> read_acp_flags({'CES_Bundled': True}, 'acp_disallowed:NY')  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        ValueError: acp_disallowed:NY lists ['CES_Bundled'], but only ... can be set; ...
    """
    keys = ' | '.join(ACP_CATEGORIES)
    if isinstance(flags, bool):
        flags = dict.fromkeys(ACP_CATEGORIES, flags)
    if not isinstance(flags, dict) or not all(isinstance(v, bool) for v in flags.values()):
        raise ValueError(
            f'{name} must be true, false, or a {{{keys}: true/false}} map; got {flags!r}')
    unknown = sorted(set(flags) - set(ACP_CATEGORIES))
    if unknown:
        raise ValueError(
            f'{name} lists {unknown}, but only {keys} can be set; the other '
            f'categories follow them ({ACP_CATEGORIES})')
    return flags


def get_acp_disallowed(policy_dir, inputs_case):
    """Return the RPS/CES categories for which each state can't buy ACPs.

    Each model state's flags are its acp_disallowed entry over the default (see read_acp_flags).
    A true key disallows its categories in ACP_CATEGORIES, e.g., RPS_All also disallows
    RPS_Bundled; the bundled categories are not written since GAMS has no separate bundled
    requirement. A key left out of both the state's entry and the default is allowed.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder, for the model states and
            inputs/sets/RPSCat.csv.
        inputs_case (str | Path): The run's inputs_case folder, for the merged policies.

    Returns:
        pd.DataFrame: A row (st, RPSCat, val=1) for each disallowed state and category, in the
            order of the model states and RPSCat.csv; empty if GSw_StateRPS is 0.

    Raises:
        ValueError: acp_disallowed has no default; ACP_CATEGORIES doesn't list each category in
            RPSCat.csv once (a code error); an entry is invalid (see read_acp_flags); or a state
            is not a model state.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    acp_disallowed = dict(rps_ces['acp_disallowed'])
    if 'default' not in acp_disallowed:
        raise ValueError('acp_disallowed:default is missing')
    rpscats = read_rpscats(policy_dir)
    if sorted(c for cats in ACP_CATEGORIES.values() for c in cats) != sorted(rpscats):
        raise ValueError(f'ACP_CATEGORIES must cover each RPS/CES category once: {rpscats}')
    default = read_acp_flags(acp_disallowed.pop('default'), 'acp_disallowed:default')
    model_states = read_model_states(policy_dir)
    check_states(acp_disallowed, model_states, 'acp_disallowed')
    rows = []
    for st in model_states:
        # A listed state's values replace the default's; its others use the default
        flags = {**default, **read_acp_flags(acp_disallowed.get(st, {}), f'acp_disallowed:{st}')}
        disallowed = {c for key, flag in flags.items() if flag for c in ACP_CATEGORIES[key]}
        rows.extend(
            (st, rpscat, 1) for rpscat in rpscats
            if rpscat in disallowed and rpscat not in ACP_UNWRITTEN)
    df = pd.DataFrame(rows, columns=['st', 'RPSCat', 'val'])
    return df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]


def read_requirements(policy_dir, inputs_case):
    """Return the run's RPS and CES fractions and the span of years they cover.

    Both tables are built by get_fraction_overrides from the run's default_file and overrides,
    even when GSw_StateRPS is 0, because callers use the policies' years and states rather than
    what GAMS uses. offshore_req and storage_mandates have their own switches and are bounded by
    the last year here, and the builders that use these check their inputs even when their
    policy is off.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml and
            the files the policies name.

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, range]: The rps_fraction table (columns t, st,
        rps_all, rps_solar, and rps_wind), the ces_fraction table (columns *t, st, and Value),
        and the years from the earliest to the latest in either table.

    Raises:
        ValueError: The errors of get_fraction_overrides, for either table.
    """
    rps = get_fraction_overrides(policy_dir, inputs_case, 'rps_fraction', RPS_FRACTION_COLUMNS)
    ces = get_fraction_overrides(policy_dir, inputs_case, 'ces_fraction', ['Value'])
    years = range(
        min(rps['t'].min(), ces['*t'].min()),
        max(rps['t'].max(), ces['*t'].max()) + 1,
    )
    return rps, ces, years


def read_wide_override(entries, inputs_case, param, states=None):
    """Apply a parameter's override_file, whose states replace their entries in the YAML.

    The file, from the run's copy, has a st column and one column per year, as {param}.csv
    does. Each state's row becomes a {year: value} map from its filled cells; blank cells are
    years without a value. A state in the file replaces its whole entry (years are not merged),
    other entries are kept, and filling the years is left to the caller. Used for acp_prices,
    unbundled_limit_rps, unbundled_limit_ces, and offshore_req.

    Args:
        entries (dict): The parameter's entries without fill_missing_values, e.g.,
            {'MA': {2030: 50}, 'override_file': 'acp.csv'}.
        inputs_case (str | Path): The run's inputs_case folder.
        param (str): The parameter, for messages (e.g., 'acp_prices').
        states (iterable, optional): The allowed states. If None, states are not checked.

    Returns:
        dict: The entries, copied so the original entries are not changed, without
            override_file, and updated with the states in the override_file, if provided. A
            state in the file replaces its original entry.

    Raises:
        ValueError: override_file is not a string; the file's first column is not st or another
            header is not a year; a st cell is blank; a filled year cell is not a finite number;
            a state is listed more than once; a state is not in states; or a state has no
            values.
    """
    entries = dict(entries)
    filename = entries.pop(OVERRIDE_FILE, None)
    if filename is None:
        return entries
    name = f'{param}:{OVERRIDE_FILE}'
    if not isinstance(filename, str):
        raise ValueError(f'{name} must be a file name; got {filename!r}')
    df = pd.read_csv(Path(inputs_case, RUN_FILES_DIR, filename), dtype={'st': str})
    if (df.columns[0] != 'st') or not all(c.isdigit() for c in df.columns[1:]):
        raise ValueError(
            f'{name}: {filename} must have a st column and one column per year; '
            f'got {list(df.columns)}')
    # Blank year cells are allowed (years without a value), but every row needs a state
    check_blank_cells(df, ['st'], f'{name}: {filename}')
    check_number_cells(df, df.columns[1:], f'{name}: {filename}')
    duplicates = sorted(df.loc[df['st'].duplicated(), 'st'])
    if duplicates:
        raise ValueError(f'{name}: {filename} lists a state more than once: {duplicates}')
    if states is not None:
        check_states(df['st'], states, f'{name}: {filename}')
    # Blank cells are years without a value, as before a state's first year
    overrides = {
        st: {int(y): float(v) for y, v in row.dropna().items()}
        for st, row in df.set_index('st').iterrows()
    }
    empty = sorted(st for st, values in overrides.items() if not values)
    if empty:
        raise ValueError(f'{name}: {filename} has no values for {empty}')
    entries.update(overrides)
    return entries


def get_acp_prices(policy_dir, inputs_case):
    """Return the ACP price [2004$/REC] by state and year for each state with an RPS or CES.

    Prices cover the years the RPS/CES requirements cover. A state with a nonzero RPS or CES
    fraction in any year gets a row; unlisted ones get the default price. A listed price is one
    value for every year or a {year: price} map filled by fill_missing_values. The
    override_file, if named, replaces the states it lists. Prices for states with no
    requirement are dropped with a warning.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: A st column and one column per year; empty when GSw_StateRPS is 0.

    Raises:
        ValueError: The fill method or override_file is invalid or has a blank state cell, a name
            is not a US state, a non_us region, or voluntary, a price is negative, or a
            {year: price} map starts after the first RPS/CES year.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, acp_prices = split_fill_method(rps_ces['acp_prices'], 'acp_prices')
    default = float(acp_prices.pop('default'))
    # Real states without a requirement are dropped below, so catch misspelled ones here
    states = read_model_states(policy_dir) + list(rps_ces['rectable']['non_us']) + ['voluntary']
    acp_prices = read_wide_override(acp_prices, inputs_case, 'acp_prices', states)
    check_states(acp_prices, states, 'acp_prices')
    # A negative price would pay a state for not meeting its requirement
    negative = {
        st: prices for st, prices in {'default': default, **acp_prices}.items()
        if min(float(v) for v in (prices.values() if isinstance(prices, dict) else [prices])) < 0
    }
    if negative:
        raise ValueError(f'acp_prices has negative prices: {negative}')
    rps, ces, years = read_requirements(policy_dir, inputs_case)
    # A state has a requirement if any of its RPS or CES fractions is nonzero in any year
    policy_st = sorted(
        set(rps.loc[rps[['rps_all', 'rps_solar', 'rps_wind']].gt(0).any(axis=1), 'st'])
        | set(ces.loc[ces['Value'] > 0, 'st'])
    )
    # Prices for states without a requirement (e.g., one a scenario removed) have no effect
    stale = sorted(set(acp_prices) - set(policy_st))
    if stale:
        warnings.warn(f'acp_prices lists states with no RPS or CES, which are dropped: {stale}')
        acp_prices = {st: v for st, v in acp_prices.items() if st not in stale}
    # A state could have free ACPs if its prices start after the first RPS/CES year
    late = {
        st: min(prices) for st, prices in acp_prices.items()
        if isinstance(prices, dict) and min(prices) > years[0]
    }
    if late:
        raise ValueError(
            f'acp_prices maps must start in {years[0]} or earlier; these start later: '
            f'{late}')
    df = pd.DataFrame(default, index=pd.Index(policy_st, name='st'), columns=years)
    for st, prices in acp_prices.items():
        if isinstance(prices, dict):
            df.loc[st] = fill_years(prices, years, method).values
        else:
            df.loc[st] = float(prices)
    df.columns = df.columns.astype(str)
    # Validated above either way, so a disabled policy still has well-formed data
    return (df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]).reset_index()


def check_fractions(fractions, name):
    """Check that every value is a fraction from 0 to 1, naming all that aren't.

    Only the range is checked. Callers check first that the values are numbers, since float()
    accepts text like '0.5' and True and gives Python's own error for other values. The keys
    of fractions are used only in the message, so callers choose them to say where each value is
    (e.g., 'CA 2030' or 'CA CES').

    Args:
        fractions (dict): {key: value} for the values to check.
        name (str): The parameter or file the values came from, for the message.

    Raises:
        ValueError: A value is outside 0 to 1 or is NaN.

    Examples:
        >>> check_fractions({'CA 2030': 0.5, 'NY 2030': 1}, 'unbundled_limit_rps')
        >>> check_fractions({'CA': 1.5, 'NY': -0.1, 'TX': 0.2}, 'oosfrac')
        Traceback (most recent call last):
        ...
        ValueError: oosfrac must be between 0 and 1: {'CA': 1.5, 'NY': -0.1}
    """
    bad = {k: v for k, v in fractions.items() if not 0 <= float(v) <= 1}
    if bad:
        raise ValueError(f'{name} must be between 0 and 1: {bad}')


def read_rpscats(policy_dir):
    """Return the RPS/CES categories, in the order of the RPSCat set GAMS reads.

    The categories are read from inputs/sets/RPSCat.csv, next to policy_dir, so builders that
    write a row per category use the same names as GAMS. A run's inputs_case keeps this set in
    inputs.h5 rather than as a CSV, so the repo's copy is read; it is copied unchanged.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.

    Returns:
        list: The category names.

    Examples:
        >>> read_rpscats('inputs/state_policies')
        ['RPS_All', 'RPS_Bundled', 'CES', 'CES_Bundled', 'RPS_Wind', 'RPS_Solar']
    """
    rpscat_path = Path(policy_dir).parent.joinpath('sets', 'RPSCat.csv')
    return pd.read_csv(rpscat_path, header=None)[0].tolist()


def get_oosfrac(policy_dir, inputs_case):
    """Return the fraction of each state's RPS/CES credits that can come from out of state.

    GAMS limits credits from other states to this fraction of the requirement only where it
    is above 0, so a state that is listed as 0 or not listed has no out-of-state limit. Which
    states it can buy from at all is set by rectable, so a state listed as 0 gets a warning
    pointing there. Buyers can also be voluntary and non-US regions (e.g., NS), as in rectable.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns *st and value, one row per listed state or region; empty when
        GSw_StateRPS is 0.

    Raises:
        ValueError: A state or region is unknown, or a fraction is not a number or is outside
            0 to 1.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    # Buyers in rectable can be non-US regions and voluntary as well as states
    states = read_model_states(policy_dir) + list(rps_ces['rectable']['non_us']) + ['voluntary']
    check_states(rps_ces['oosfrac'], states, 'oosfrac')
    wrong = {st: value for st, value in rps_ces['oosfrac'].items() if not is_number(value)}
    if wrong:
        raise ValueError(f'oosfrac fractions must be numbers; got {wrong}')
    check_fractions(rps_ces['oosfrac'], 'oosfrac')
    zeros = [st for st, value in rps_ces['oosfrac'].items() if value == 0]
    if zeros and rps_ces['GSw_StateRPS']:
        warnings.warn(
            f'oosfrac is 0 for {zeros}, which sets no out-of-state limit; their rectable entries '
            'determine whether they can buy credits from other states')
    df = pd.DataFrame(
        [(st, float(v)) for st, v in rps_ces['oosfrac'].items()], columns=['*st', 'value'])
    return df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]


def get_hydrofrac_policy(policy_dir, inputs_case):
    """Return the fraction of each state's hydro credits that can count toward its RPS and CES.

    Each listed state gives both RPS_All and CES, each a fraction from 0 to 1, with CES at least
    RPS_All, since hydro that counts toward the RPS also counts toward the CES. A state can give
    one fraction for both. A state that isn't listed gets 0 for both, so its hydro earns no
    credits. Each check names every state that fails it.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns st, RPS_All, and CES, one row per model state; empty when
        GSw_StateRPS is 0.

    Raises:
        ValueError: A state is unknown; its entry is not a fraction or a map; its map doesn't
            list exactly RPS_All and CES; a fraction is not a number or is outside 0 to 1; or
            CES is below RPS_All.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    hydrofrac = rps_ces['hydrofrac_policy']
    model_states = read_model_states(policy_dir)
    check_states(hydrofrac, model_states, 'hydrofrac_policy')
    rpscats = ['RPS_All', 'CES']
    # One fraction applies to both, as one flag does in acp_disallowed
    hydrofrac = {
        st: dict.fromkeys(rpscats, fracs) if is_number(fracs) else fracs
        for st, fracs in hydrofrac.items()
    }
    wrong = {st: fracs for st, fracs in hydrofrac.items() if not isinstance(fracs, dict)}
    if wrong:
        raise ValueError(
            f'hydrofrac_policy entries must be a fraction or a {{RPS_All, CES}} map; got {wrong}')
    # Both rpscats are required, since a missing category would silently count no hydro
    wrong = {
        st: sorted(fracs, key=str) for st, fracs in hydrofrac.items()
        if set(fracs) != set(rpscats)
    }
    if wrong:
        raise ValueError(f'hydrofrac_policy entries must list exactly {rpscats}; got {wrong}')
    fracs = {f'{st} {c}': fracs[c] for st, fracs in hydrofrac.items() for c in rpscats}
    wrong = {key: value for key, value in fracs.items() if not is_number(value)}
    if wrong:
        raise ValueError(f'hydrofrac_policy fractions must be numbers; got {wrong}')
    check_fractions(fracs, 'hydrofrac_policy')
    # Hydro that counts toward the RPS also counts toward the CES
    low = {st: fracs for st, fracs in hydrofrac.items() if fracs['CES'] < fracs['RPS_All']}
    if low:
        raise ValueError(f'hydrofrac_policy: CES must be at least RPS_All for {low}')
    df = pd.DataFrame(
        [[st] + [float(hydrofrac.get(st, {}).get(c, 0)) for c in rpscats] for st in model_states],
        columns=['st'] + rpscats,
    )
    return df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]


def read_fraction_points(entry, files, column, st, name):
    """Return one state's {year: fraction} points for one column, from a map or a named file.

    A file's points are its rows for st, with its first column as the year (t or *t, as in
    rps_fraction.csv and ces_fraction.csv). The points are not filled here; fill_fractions does
    that.

    Args:
        entry (dict | str): A {year: fraction} map, or the name of a file in files.
        files (dict): {file name: table} of the named files, already read and checked by
            read_fraction_file.
        column (str): The column to read, e.g., 'rps_all' or 'Value'.
        st (str): The state whose points to return.
        name (str): Where the points come from, to start messages
            (e.g., 'rps_fraction:NY:rps_all').

    Returns:
        dict: {year: fraction}, with the fractions as floats.

    Raises:
        ValueError: entry is neither a {year: fraction} map nor a file name, the file has no
            rows for st, or a fraction in the map is not between 0 and 1.

    Examples:
        >>> rest = ({}, 'rps_all', 'NY', 'rps_fraction:NY:rps_all')
        >>> read_fraction_points({2030: 0.7, 2040: 1}, *rest)
        {2030: 0.7, 2040: 1.0}
        >>> read_fraction_points({2030: 1.5}, *rest)
        Traceback (most recent call last):
            ...
        ValueError: rps_fraction:NY:rps_all must be between 0 and 1: {2030: 1.5}
        >>> read_fraction_points({'2030': 0.7}, *rest)  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        ValueError: rps_fraction:NY:rps_all must be a {year: fraction} map or a file name; got ...
    """
    if isinstance(entry, str):
        df = files[entry]
        rows = df.loc[df['st'] == st]
        if rows.empty:
            raise ValueError(f'{name}: {entry} has no rows for {st}')
        # The year column is first, as in rps_fraction.csv (t) and ces_fraction.csv (*t)
        return dict(zip(rows.iloc[:, 0].astype(int), rows[column].astype(float)))
    if not is_trajectory(entry):
        raise ValueError(f'{name} must be a {{year: fraction}} map or a file name; got {entry!r}')
    points = {year: float(value) for year, value in entry.items()}
    check_fractions(points, name)
    return points


def fill_fractions(years, current, points, method):
    """Return one state's fractions with points laid over its existing values.

    Years from the first point on take values from fill_years, which are held or interpolated
    between points and held constant after the last. Years before the first point keep their
    existing values. Values from the points are rounded to 6 decimals.

    Args:
        years (np.ndarray): The table's years for the state.
        current (np.ndarray): The state's existing fractions for one column, one per year.
        points (dict): The state's fractions by year, e.g., {2027: 0.3, 2030: 0.5}.
        method (str): 'linear_interpolation' or 'step_fill' (see fill_years).

    Returns:
        np.ndarray: One fraction per year.

    Examples:
        >>> years = np.arange(2025, 2032)
        >>> current = np.full(7, 0.1)
        >>> points = {2027: 0.3, 2030: 0.5}
        >>> fill_fractions(years, current, points, 'step_fill').tolist()
        [0.1, 0.1, 0.3, 0.3, 0.3, 0.5, 0.5]
        >>> fill_fractions(years, current, points, 'linear_interpolation').tolist()
        [0.1, 0.1, 0.3, 0.366667, 0.433333, 0.5, 0.5]
    """
    filled = fill_years(points, years, method).to_numpy().round(6)
    return np.where(np.isnan(filled), current, filled)


def read_policy_file(filename, inputs_case, param, key, columns, keys, states=None):
    """Read a file the policies name, from the run's copy, and check its layout.

    Used for rps_fraction's and ces_fraction's files (default_file, override_file, and files named
    for one state) and for storage_mandates' override_file. The checks run in the order listed
    under Raises. The values are checked by the callers: read_fraction_file (fractions between
    0 and 1) and get_storage_mandates (MW).

    Args:
        filename (str): The file name from the YAML, relative to the run's state_policy_files
            folder (e.g., 'goals/ces.csv').
        inputs_case (str | Path): The run's inputs_case folder.
        param (str): The parameter that names the file, for messages (e.g., 'ces_fraction').
        key (str): Where in the parameter the file is named, for messages (e.g., 'override_file').
        columns (list): The columns the file must have, in this order.
        keys (list): The columns that must be unique together, e.g., the state and year.
        states (iterable, optional): The allowed states. If None, states are not checked.

    Returns:
        pd.DataFrame: The file as read.

    Raises:
        ValueError: filename is not a string; the file's columns are not columns, in order; a
            cell is blank (including NA); a cell other than the state is not a finite number,
            or a year is not a whole number; a state and year are listed more than once; or a
            state is not in states.
    """
    name = f'{param}:{key}'
    if not isinstance(filename, str):
        raise ValueError(f'{name} must be a file name; got {filename!r}')
    df = pd.read_csv(Path(inputs_case, RUN_FILES_DIR, filename))
    if list(df.columns) != list(columns):
        raise ValueError(
            f'{name}: {filename} must have the columns {list(columns)}; got {list(df.columns)}')
    check_blank_cells(df, df.columns, f'{name}: {filename}')
    st_col = '*st' if '*st' in df else 'st'
    # Every column but the state holds numbers; the year (the other key) must be whole
    check_number_cells(
        df, df.columns.drop(st_col), f'{name}: {filename}',
        whole=[c for c in keys if c != st_col])
    duplicates = df.loc[df.duplicated(keys), keys]
    if not duplicates.empty:
        raise ValueError(
            f'{name}: {filename} lists a state and year more than once: '
            f'{duplicates.values.tolist()}')
    if states is not None:
        check_states(df[st_col], states, f'{name}: {filename}')
    return df


def read_fraction_file(filename, inputs_case, param, key, existing, model_states):
    """Read a fraction file the policies name and check its layout and fractions.

    The file must have the layout of the repo's {param}.csv (existing): the same columns in the
    same order, with the year first. read_policy_file checks the layout, blank cells, numbers,
    repeated states and years, and states; this function then checks that every fraction is
    between 0 and 1. Every row is checked, including rows for states the caller won't use.

    Args:
        filename (str): The file name from the YAML, relative to the run's state_policy_files
            folder.
        inputs_case (str | Path): The run's inputs_case folder.
        param (str): 'rps_fraction' or 'ces_fraction'.
        key (str): Where in the parameter the file is named, for messages: default_file,
            override_file, or a state's entry (e.g., 'NY:rps_all' or 'VA').
        existing (pd.DataFrame): The repo's {param}.csv, for its columns and states.
        model_states (list): The model's states. States in existing are also allowed, so a
            copy of the repo file always passes.

    Returns:
        pd.DataFrame: The file as read.

    Raises:
        ValueError: The errors of read_policy_file, or a fraction is not between 0 and 1.
    """
    year_col = existing.columns[0]
    df = read_policy_file(
        filename, inputs_case, param, key, existing.columns, [year_col, 'st'],
        states=set(model_states) | set(existing['st']))
    name = f'{param}:{key}: {filename}'
    for column in df.columns[2:]:
        check_fractions(
            dict(zip(df['st'] + ' ' + df[year_col].astype(str), df[column])),
            f'{name} column {column}')
    return df


def get_fraction_overrides(policy_dir, inputs_case, param, columns):
    """Return rps_fraction or ces_fraction after its default_file and overrides.

    The table starts from default_file. Each state listed in the YAML has its series replaced,
    by category for rps_fraction, with a {year: fraction} map or a file in the same layout, and
    override_file is applied last, so it wins for the states it lists. A state not in
    default_file starts from 0. Years between the listed years are filled by
    fill_missing_values; years before a state's first listed year keep their earlier values,
    from default_file or, for override_file, from a state entry.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder; {param}.csv there sets the
            columns that named files must have.
        inputs_case (str | Path): The run's inputs_case folder.
        param (str): 'rps_fraction' or 'ces_fraction'.
        columns (list): The fraction columns, e.g., ['rps_all', 'rps_solar', 'rps_wind'].

    Returns:
        pd.DataFrame: The year column, st, and the fraction columns, one row per state and year.

    Raises:
        ValueError: fill_missing_values is missing or invalid; default_file, override_file, or
            a state's file is not a file name, has the wrong columns, has a blank cell or a cell
            that is not a number, has a year that is not whole, lists a state and year twice, or
            has an unknown state; a listed state is unknown or its entry is not a map of those
            columns (rps_fraction); a state's file has no rows for it; or a fraction is not
            between 0 and 1.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, overrides = split_fill_method(rps_ces[param], param)
    default_file = overrides.pop(DEFAULT_FILE, None)
    override_file = overrides.pop(OVERRIDE_FILE, None)
    # The repo's {param}.csv sets the layout that named files must follow
    existing = pd.read_csv(Path(policy_dir, f'{param}.csv'))
    model_states = read_model_states(policy_dir)
    # Each named file is read and checked once, however many states and columns name it
    files = {}

    def read_named_file(filename, key):
        """Return the table for filename, reading and checking it the first time only.

        Args:
            filename (str): A named file, relative to the run's state_policy_files folder.
            key (str): Where the file is named, for messages (e.g., 'default_file' or 'NY:rps_all').
        """
        if filename not in files:
            files[filename] = read_fraction_file(
                filename, inputs_case, param, key, existing, model_states)
        return files[filename]

    # Copy the default since the loop below changes df and a state's entry could name default_file
    df = read_named_file(default_file, DEFAULT_FILE).copy()
    year_col = df.columns[0]
    check_states(overrides, set(model_states) | set(df['st']), param)
    replacements = []
    for st, entries in overrides.items():
        if len(columns) == 1:
            entries = {columns[0]: entries}
        elif not isinstance(entries, dict) or set(entries) - set(columns):
            raise ValueError(
                f'{param}:{st} must be a map with keys from {columns}; got {entries!r}')
        for column, entry in entries.items():
            if isinstance(entry, str):
                read_named_file(entry, st if len(columns) == 1 else f'{st}:{column}')
        replacements.append((st, entries, f'{param}:{st}'))
    if override_file is not None:
        # Apply the override last so it wins over state entries for the states it lists
        override = read_named_file(override_file, OVERRIDE_FILE)
        replacements += [
            (st, dict.fromkeys(columns, override_file), f'{param}:{OVERRIDE_FILE}:{st}')
            for st in override['st'].unique()
        ]
    years = np.array(sorted(df[year_col].unique()))
    for st, entries, prefix in replacements:
        if st not in set(df['st']):
            # A state with no existing requirement starts from 0
            df = pd.concat(
                [df, pd.DataFrame({year_col: years, 'st': st, **{c: 0.0 for c in columns}})]
            )
        rows = df['st'] == st
        for column, entry in entries.items():
            # Only rps_fraction's YAML has categories (rps_all, ...), so only its names include them
            name = prefix if len(columns) == 1 else f'{prefix}:{column}'
            points = read_fraction_points(entry, files, column, st, name)
            df.loc[rows, column] = fill_fractions(
                df.loc[rows, year_col].to_numpy(), df.loc[rows, column].to_numpy(float), points,
                method)
    return df.reset_index(drop=True)


def get_rps_fraction(policy_dir, inputs_case):
    """Return the RPS fractions by year and state, overall and for the solar and wind carve-outs.

    The table starts from the run's default_file; the YAML's state entries, then override_file,
    replace the series of the states they list (see get_fraction_overrides). GAMS uses
    rps_solar and rps_wind only when GSw_StateRPS_Carveouts is 1 and raises each state's CES
    requirement to at least its rps_all (see get_ces_fraction).

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml and
            the files the policies name.

    Returns:
        pd.DataFrame: Columns t, st, rps_all, rps_solar, and rps_wind, one row per state and
        year; empty when GSw_StateRPS is 0.

    Raises:
        ValueError: The errors of get_fraction_overrides.
    """
    df = get_fraction_overrides(policy_dir, inputs_case, 'rps_fraction', RPS_FRACTION_COLUMNS)
    return df if read_run_policies(inputs_case)['rps_ces']['GSw_StateRPS'] else df.iloc[0:0]


def get_ces_fraction(policy_dir, inputs_case):
    """Return the CES fractions by year and state.

    The table starts from the run's default_file; the YAML's state entries, then override_file,
    replace the series of the states they list (see get_fraction_overrides). GAMS raises each
    CES requirement to at least the state's rps_all, so a value below it has no effect and gets
    a warning naming the states and years. Values set by an override (a state entry or
    override_file) and values from the run's default_file are warned about separately. Note: the
    repo's current ces_fraction.csv has a few values below rps_all, so its warning shows up in all
    runs using the default input file.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml and
            the files the policies name.

    Returns:
        pd.DataFrame: Columns *t, st, and Value, one row per state and year; empty when
        GSw_StateRPS is 0.

    Raises:
        ValueError: The errors of get_fraction_overrides, for ces_fraction and for
            rps_fraction (whose rps_all the values are compared with).
    """
    df = get_fraction_overrides(policy_dir, inputs_case, 'ces_fraction', ['Value'])
    if not read_run_policies(inputs_case)['rps_ces']['GSw_StateRPS']:
        return df.iloc[0:0]
    # Compare with the run's default_file, to tell overridden values from the file's own
    default_file = read_run_policies(inputs_case)['rps_ces']['ces_fraction'][DEFAULT_FILE]
    existing = read_fraction_file(
        default_file, inputs_case, 'ces_fraction', DEFAULT_FILE,
        pd.read_csv(Path(policy_dir, 'ces_fraction.csv')), read_model_states(policy_dir))
    rps = get_rps_fraction(policy_dir, inputs_case).rename(columns={'t': '*t'})
    merged = (
        df.merge(existing, on=['*t', 'st'], how='left', suffixes=('', '_existing'))
        .merge(rps[['*t', 'st', 'rps_all']], on=['*t', 'st'], how='left')
    )
    # GAMS raises each CES requirement to at least RPS_All, so a lower value has no effect
    low = merged['Value'] < merged['rps_all'] - 1e-9
    changed = merged['Value'] != merged['Value_existing']
    for rows, source in [
        (low & changed, 'overrides are'),
        (low & ~changed, f'default_file {default_file} has values'),
    ]:
        if rows.any():
            years = merged.loc[rows].groupby('st')['*t'].agg(['min', 'max'])
            warnings.warn(
                f'ces_fraction {source} below RPS_All, so the model uses RPS_All instead: '
                + ', '.join(f'{st} ({r["min"]}-{r["max"]})' for st, r in years.iterrows())
            )
    return df


def read_recstyles(styles, name):
    """Check one recstyle entry and return it as a {key: style} map.

    Only RPS_All and CES can be set (the keys of REC_STYLE_CATEGORIES); RPS_Wind and RPS_Solar
    follow RPS_All, and bundled categories have no requirement of their own.

    Args:
        styles (str | dict): One style for both keys (e.g., 'busbar'), or a map of the keys to
            set (e.g., {'RPS_All': 'busbar'}). Styles are end_use, busbar, or generation.
        name (str): Where the entry came from, for error messages (e.g., 'recstyle:RI').

    Returns:
        dict: {key: style} for the keys given; one style becomes a map with both keys.

    Raises:
        ValueError: styles is not a style or a map, lists a key other than RPS_All or CES, or
            has an unknown style.

    Examples:
        >>> read_recstyles('busbar', 'recstyle:default')
        {'RPS_All': 'busbar', 'CES': 'busbar'}
        >>> read_recstyles({'RPS_All': 'busbar'}, 'recstyle:RI')
        {'RPS_All': 'busbar'}
        >>> read_recstyles({'RPS_Wind': 'busbar'}, 'recstyle:RI')  # doctest: +ELLIPSIS
        Traceback (most recent call last):
            ...
        ValueError: recstyle:RI lists ['RPS_Wind'], but only RPS_All | CES can be set; ...
    """
    keys = ' | '.join(REC_STYLE_CATEGORIES)
    if isinstance(styles, str):
        if styles not in REC_STYLES:
            raise ValueError(f'{name} = {styles!r} but must be one of {list(REC_STYLES)}')
        styles = dict.fromkeys(REC_STYLE_CATEGORIES, styles)
    if not isinstance(styles, dict):
        raise ValueError(f'{name} must be a style or a {{{keys}: style}} map')
    unknown = sorted(set(styles) - set(REC_STYLE_CATEGORIES), key=str)
    if unknown:
        raise ValueError(
            f'{name} lists {unknown}, but only {keys} can be set; RPS_Wind and RPS_Solar follow '
            'RPS_All, and bundled categories have no requirement of their own')
    bad = {
        key: style for key, style in styles.items()
        if not isinstance(style, str) or style not in REC_STYLES
    }
    if bad:
        raise ValueError(f'{name} has unknown styles {bad}; each must be one of {list(REC_STYLES)}')
    return styles


def get_recstyle(policy_dir, inputs_case):
    """Return the sales each state requirement applies to, by state and RPS/CES category.

    The sales are given as RecStyle codes: 1 for busbar and 2 for generation; end_use (0) is
    left out, since GAMS reads missing entries as 0. Each state's recstyle entry replaces the
    default's keys. RPS_All's style also applies to RPS_Wind and RPS_Solar; bundled categories
    are not written, since they have no requirement of their own.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns *st, RPSCat, and style (1 = busbar, 2 = generation); empty when
        GSw_StateRPS is 0.

    Raises:
        ValueError: recstyle has no default, lists an unknown state, or has an entry that
            read_recstyles rejects.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    rpscats = read_rpscats(policy_dir)
    recstyle = dict(rps_ces['recstyle'])
    if 'default' not in recstyle:
        raise ValueError('recstyle:default is missing')
    default = read_recstyles(recstyle.pop('default'), 'recstyle:default')
    model_states = read_model_states(policy_dir)
    check_states(recstyle, model_states, 'recstyle')
    rows = []
    for st in model_states:
        # A listed state's keys replace the default's; its others use the default
        styles = {**default, **read_recstyles(recstyle.get(st, {}), f'recstyle:{st}')}
        by_rpscat = {
            cat: style for key, style in styles.items() for cat in REC_STYLE_CATEGORIES[key]}
        rows.extend(
            (st, rpscat, REC_STYLES[by_rpscat[rpscat]]) for rpscat in rpscats
            if by_rpscat.get(rpscat, 'end_use') != 'end_use'
        )
    df = pd.DataFrame(rows, columns=['*st', 'RPSCat', 'style'])
    return df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]


def get_unbundled_limit(policy_dir, inputs_case, param):
    """Return each state's limit on unbundled credits, as a share of its requirement, by year.

    The limit is on the RPS or the CES, depending on param. Values are filled over the years
    the RPS and CES fractions cover by the parameter's fill_missing_values. Years before a
    state's first listed year are left blank, which GAMS reads as 0 (no unbundled credits).
    States not listed have no limit. The override_file, if named, replaces the states it lists.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.
        param (str): 'unbundled_limit_rps' or 'unbundled_limit_ces'.

    Returns:
        pd.DataFrame: A st column and one column per year; empty when GSw_StateRPS is 0.

    Raises:
        ValueError: The fill method or override_file is invalid or has a blank state cell, a state
            is unknown, a limit is outside 0-1 or lists a year outside the RPS/CES years, or a
            state's limit is 0 in every year (which GAMS would read as no limit).
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, entries = split_fill_method(rps_ces[param], param)
    model_states = read_model_states(policy_dir)
    entries = read_wide_override(entries, inputs_case, param, model_states)
    check_states(entries, model_states, param)
    _, _, years = read_requirements(policy_dir, inputs_case)
    check_fractions(
        {f'{st} {year}': v for st, limits in entries.items() for year, v in limits.items()},
        param)
    outside = {
        st: [year for year in limits if not years[0] <= year <= years[-1]]
        for st, limits in entries.items()
    }
    outside = {st: bad for st, bad in outside.items() if bad}
    if outside:
        raise ValueError(f'{param} lists years outside {years[0]}-{years[-1]}: {outside}')
    rows = {st: fill_years(limits, years, method) for st, limits in entries.items()}
    # GAMS applies a state's limit only if it is nonzero in some year, so all zeros would
    # allow unlimited unbundled credits
    zeros = [st for st, row in rows.items() if not row.fillna(0).any()]
    if zeros:
        raise ValueError(
            f'{param} is 0 in every year for {zeros}, which the model reads as no limit; '
            'list a nonzero limit in at least one year')
    df = pd.DataFrame(rows, index=years, dtype=float).T.rename_axis('st')
    df.columns = df.columns.astype(str)
    return (df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]).reset_index()


def get_rectable(policy_dir, inputs_case):
    """Return the credit trade each buyer (rows) allows from each seller (columns).

    Each value is 1 for unbundled, 2 for bundled only, or 0 for none. Buyers are US states,
    non_us regions, or voluntary; buyers not listed have no row, which GAMS reads as no trade.
    Sellers are states, non_us regions, groups, or level/region from the run's zone hierarchy
    (e.g., transreg/PJM), which expands to every state with at least one zone in that region, so
    the result depends on the run's zone set.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml and
            hierarchy_original.csv.

    Returns:
        pd.DataFrame: A st column of buyers and one column per seller (every state, the
        non_us regions, and voluntary); empty when GSw_StateRPS is 0.

    Raises:
        ValueError: A buyer, seller, group member, or hierarchy level is unknown, or a seller is
            listed for a buyer as both unbundled and bundled. check_rectable checks the shape
            when the run is launched.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    rectable = rps_ces['rectable']
    hierarchy = pd.read_csv(Path(inputs_case, 'hierarchy_original.csv'))
    model_states = read_model_states(policy_dir)
    non_us = rectable['non_us']
    groups = rectable['groups']
    unknown = {
        group: sorted(set(members) - set(model_states) - set(non_us), key=str)
        for group, members in groups.items()
    }
    unknown = {group: names for group, names in unknown.items() if names}
    if unknown:
        raise ValueError(f'rectable:groups have unknown states or regions: {unknown}')
    # Regional runs (e.g., Pacific) and partial zone sets (e.g., PJMcounty) don't include every
    # region
    national = set(model_states) <= set(hierarchy['st'])

    def expand(seller, name):
        """Return the states or non-US regions a seller stands for.

        A level/region (e.g., transreg/PJM) stands for the run's states with a zone in that
        region, a group for its members, and a state or non-US region for itself. In a run that
        doesn't cover every state (e.g., Pacific), a region with none of the run's states
        expands to an empty list.

        Args:
            seller (str): A seller from a buyer's unbundled or bundled list.
            name (str): The seller list's place in rectable, for messages
                (e.g., 'rectable:trade:CA:unbundled').

        Returns:
            list: The states or non-US regions; empty if a region has none of the run's states.

        Raises:
            ValueError: The level is not in the zone hierarchy, the region is not in that level
                (in a national run), or the seller is not a state, non-US region, or group.
        """
        if '/' in seller:
            level, region = seller.split('/', 1)
            if level not in hierarchy:
                raise ValueError(
                    f'{name}: {level} is not a hierarchy level; use one of {list(hierarchy)}')
            members = sorted(hierarchy.loc[hierarchy[level] == region, 'st'].unique())
            if national and not members:
                raise ValueError(f'{name}: {region} is not a {level} region')
            return members
        if seller in groups:
            return groups[seller]
        if seller not in model_states + non_us:
            raise ValueError(f'{name}: unknown state, region, or group {seller}')
        return [seller]

    # Every state and region that can buy credits, which are also the seller columns
    traders = model_states + non_us + ['voluntary']
    unknown = sorted((b for b in rectable['trade'] if b not in traders), key=str)
    if unknown:
        raise ValueError(f'rectable:trade has unknown buyers: {unknown}')
    rows = {}
    both = {}
    for buyer, trade in rectable['trade'].items():
        row = {}
        for kind, sellers in trade.items():
            for seller in sellers:
                for st in expand(seller, f'rectable:trade:{buyer}:{kind}'):
                    if row.get(st, REC_TRADE[kind]) != REC_TRADE[kind]:
                        both.setdefault(buyer, []).append(st)
                    row[st] = REC_TRADE[kind]
        rows[buyer] = row
    if both:
        raise ValueError(f'rectable:trade lists sellers as both unbundled and bundled: {both}')
    df = (
        pd.DataFrame.from_dict(rows, orient='index')
        .reindex(columns=traders)
        .fillna(0).astype(int)
        .rename_axis('st')
    )
    return (df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]).reset_index()


def read_techs(policy_dir):
    """Return every tech name and the techs in each tech group, for checking and expanding bans.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder; the files are read from
            its parent (inputs/sets/i.csv and inputs/tech-subset-table.csv).

    Returns:
        tuple[list, dict]: Tech names, and {tech group: [techs]} for the techs marked YES in
        each group's column.
    """
    inputs = Path(policy_dir).parent
    techs = pd.read_csv(inputs.joinpath('sets', 'i.csv'), header=None)[0].tolist()
    tech_groups = reeds.techs.import_tech_groups(inputs.joinpath('tech-subset-table.csv'))
    return techs, tech_groups


def expand_techs(entry, techs, tech_groups, name):
    """Return the techs a ban entry lists: techs by name, then each tech group's members.

    Tech names are matched ignoring case, as in GAMS, and keep the case they are written in.
    A tech listed more than once, by name or through a group, appears once.

    Args:
        entry (dict): The ban entry, with techs, tech_groups, or both (e.g.,
            {'tech_groups': ['PSH'], 'techs': ['hydSD']}).
        techs (list): Every tech name, from read_techs.
        tech_groups (dict): {tech group: [techs]}, from read_techs.
        name (str): Where the entry came from, for error messages (e.g., 'techs_banned_rps:MD').

    Returns:
        list: The techs, without duplicates.

    Raises:
        ValueError: The entry has a key other than techs or tech_groups, or an unknown tech
            or tech group.

    Examples:
        >>> techs = ['Nuclear', 'hydSD', 'pumped-hydro', 'pumped-hydro-flex']
        >>> tech_groups = {'PSH': ['pumped-hydro', 'pumped-hydro-flex']}
        >>> expand_techs({'tech_groups': ['PSH'], 'techs': ['hydSD', 'pumped-hydro']},
        ...              techs, tech_groups, 'example')
        ['hydSD', 'pumped-hydro', 'pumped-hydro-flex']
        >>> expand_techs({'techs': ['nuclear']}, techs, tech_groups, 'example')
        ['nuclear']
        >>> expand_techs({'techs': ['hydro']}, techs, tech_groups, 'example')
        Traceback (most recent call last):
            ...
        ValueError: example has unknown techs: ['hydro']
    """
    unknown = sorted(set(entry) - {'tech_groups', 'techs'})
    if unknown:
        raise ValueError(f"{name} has {unknown} but must use ['tech_groups', 'techs']")
    unknown = sorted(set(entry.get('tech_groups', [])) - set(tech_groups))
    if unknown:
        raise ValueError(f'{name} has unknown tech groups: {unknown}')
    # GAMS ignores case in set elements (e.g., nuclear for Nuclear)
    known = {i.lower() for i in techs}
    unknown = sorted(i for i in entry.get('techs', []) if i.lower() not in known)
    if unknown:
        raise ValueError(f'{name} has unknown techs: {unknown}')
    expanded = list(entry.get('techs', []))
    for group in entry.get('tech_groups', []):
        expanded.extend(tech_groups[group])
    return list(dict.fromkeys(expanded))


def get_rps_ces_techs_banned(policy_dir, inputs_case, param):
    """Return the techs each state excludes from its RPS or CES, by tech (rows) and state (columns).

    techs_banned_rps and techs_banned_ces keep a tech from counting toward the state's RPS
    or CES; techs_banned_imports_rps lets it count toward the RPS only when generated in the
    state. Only listed states get a column. With GSw_StateRPS = 0, the table is empty and
    the entries are not checked.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.
        param (str): 'techs_banned_rps', 'techs_banned_ces', or 'techs_banned_imports_rps'.

    Returns:
        pd.DataFrame: An i column of techs and one column per listed state, with 1 where the
        state excludes the tech and blank (read by GAMS as 0) elsewhere.

    Raises:
        ValueError: An entry lists an unknown state, tech, or tech group, or a key other than
            techs or tech_groups.
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    techs_banned = rps_ces[param] if rps_ces['GSw_StateRPS'] else {}
    techs, tech_groups = read_techs(policy_dir)
    check_states(techs_banned, read_model_states(policy_dir), param)
    banned = {
        st: expand_techs(entry, techs, tech_groups, f'{param}:{st}')
        for st, entry in sorted(techs_banned.items())
    }
    rows = list(dict.fromkeys(i for st_techs in banned.values() for i in st_techs))
    df = pd.DataFrame(
        {st: [1 if i in banned[st] else pd.NA for i in rows] for st in sorted(banned)},
        index=pd.Index(rows, name='i'), dtype='Int64',
    )
    return df.reset_index()


def check_mandate_values(mandates, name):
    """Check that cumulative MW mandates are not negative and warn if one decreases.

    A negative value is an error: every state with one is named in a single message.
    A decrease is only a warning, since the mandates are cumulative and a drop is most
    likely a typo, but the model can still solve with it.

    Args:
        mandates (dict): {state: {year: MW}}, as listed in the YAML and override_file, before
            the years between are filled.
        name (str): The parameter name to use in messages, e.g., 'offshore_req'.

    Raises:
        ValueError: A state has a negative value in any year.

    Examples:
        >>> check_mandate_values({'MA': {2030: 500, 2035: 1000}}, 'storage_mandates')
        >>> check_mandate_values({'MA': {2030: -5}, 'NY': {2035: -1}}, 'storage_mandates')
        Traceback (most recent call last):
        ...
        ValueError: storage_mandates has negative MW: {'MA': {2030: -5}, 'NY': {2035: -1}}
    """
    values = {st: [float(mandate[y]) for y in sorted(mandate)] for st, mandate in mandates.items()}
    negative = {st: mandates[st] for st, v in values.items() if min(v) < 0}
    if negative:
        raise ValueError(f'{name} has negative MW: {negative}')
    for st, mandate in mandates.items():
        # A drop is most likely a typo, but GAMS can still solve with it
        if any(later < earlier for earlier, later in zip(values[st], values[st][1:])):
            warnings.warn(f'{name}:{st} decreases, though it is cumulative: {mandate}')


def get_offshore_req(policy_dir, inputs_case):
    """Return the cumulative offshore wind requirement [MW] by state and year.

    The years run from the first year any state has a requirement through the last RPS/CES
    year. Values are filled by fill_missing_values and are 0 before a state's first listed
    year. The override_file, if named, replaces the states it lists. GAMS also uses the
    requirement to allow offshore wind before its first year in the states that have one.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: A st column and one column per year; empty when GSw_OfsWindMandate is 0.

    Raises:
        ValueError: The fill method or override_file is invalid or has a blank state cell, a state
            is unknown, no state is listed, a value is negative, or a state lists a year after the
            last RPS/CES year. A state whose requirement decreases raises a warning.
    """
    offshore = read_run_policies(inputs_case)['offshore_wind_mandates']
    method, offshore_req = split_fill_method(
        offshore['offshore_req'], 'offshore_wind_mandates:offshore_req')
    model_states = read_model_states(policy_dir)
    offshore_req = read_wide_override(offshore_req, inputs_case, 'offshore_req', model_states)
    check_states(offshore_req, model_states, 'offshore_req')
    if not offshore_req:
        raise ValueError(
            'offshore_req lists no states; set GSw_OfsWindMandate: 0 to turn off the mandates')
    check_mandate_values(offshore_req, 'offshore_req')
    _, _, requirement_years = read_requirements(policy_dir, inputs_case)
    years = range(min(min(req) for req in offshore_req.values()), requirement_years[-1] + 1)
    late = {st: max(req) for st, req in offshore_req.items() if max(req) > years[-1]}
    if late:
        raise ValueError(f'offshore_req lists years after {years[-1]}: {late}')

    # The requirement is 0 before a state's first listed year
    df = pd.DataFrame(
        {st: fill_years(req, years, method).fillna(0) for st, req in offshore_req.items()}
    ).T.rename_axis('st')
    df.columns = df.columns.astype(str)
    return (df if offshore['GSw_OfsWindMandate'] else df.iloc[0:0]).reset_index()


def get_storage_mandates(policy_dir, inputs_case):
    """Return the cumulative battery storage mandate [MW] by state and year.

    Each state's rows run from its first mandate year through the last RPS/CES year (the last
    year of the state policy inputs); there are no rows before its first listed year, which
    GAMS reads as no mandate. Values are filled by fill_missing_values. The override_file, if
    named, has one row per state and year (columns *st, t, MW) and replaces the states it
    lists. GAMS also uses the mandate to allow batteries before their first year in the states
    that have one.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns *st, t, and MW, one row per state and year; empty when
        GSw_BatteryMandate is 0.

    Raises:
        ValueError: The fill method or override_file is invalid or has a blank cell, a state is
            unknown, a value is negative, or a state lists a year after the last RPS/CES year.
            A mandate that decreases raises a warning.
    """
    storage = read_run_policies(inputs_case)['storage_mandates']
    _, _, requirement_years = read_requirements(policy_dir, inputs_case)
    last_year = requirement_years[-1]
    model_states = read_model_states(policy_dir)
    method, mandates = split_fill_method(
        storage['storage_mandates'], 'storage_mandates:storage_mandates')
    override_file = mandates.pop(OVERRIDE_FILE, None)
    if override_file is not None:
        override = read_policy_file(
            override_file, inputs_case, 'storage_mandates', OVERRIDE_FILE,
            ['*st', 't', 'MW'], ['*st', 't'], states=model_states)
        # Applied after the state entries, so the file wins for the states it lists
        mandates.update({
            st: dict(zip(rows['t'].astype(int), rows['MW'].astype(float)))
            for st, rows in override.groupby('*st')
        })
    check_states(mandates, model_states, 'storage_mandates')
    check_mandate_values(mandates, 'storage_mandates')
    late = {st: max(mandate) for st, mandate in mandates.items() if max(mandate) > last_year}
    if late:
        raise ValueError(f'storage_mandates lists years after {last_year}: {late}')
    rows = []
    for st, mandate in mandates.items():
        # There is no mandate before a state's first listed year
        years = range(min(mandate), last_year + 1)
        mw = fill_years(mandate, years, method)
        rows.extend(zip([st] * len(years), years, mw.values))
    df = pd.DataFrame(rows, columns=['*st', 't', 'MW'])
    return df if storage['GSw_BatteryMandate'] else df.iloc[0:0]


def get_forced_retirements(policy_dir, inputs_case):
    """Return the year by which each tech must be retired, by tech and state.

    Each year lists techs by name, or a {techs, tech_groups} map as in the tech bans. From that
    year on, GAMS retires the tech's capacity in the state's zones and allows no new investment
    in it. An override replaces a state's whole {year: techs} map.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns i, st, and t, one row per tech and state, sorted by tech and
        state; empty when forced_retirements is not enabled.

    Raises:
        ValueError: A state, tech, or tech group is unknown, a year's entry is not a list or a
            map, or a tech is listed in more than one year for the same state.
    """
    retirements = read_run_policies(inputs_case)['forced_retirements']
    by_state = retirements['forced_retirements']
    check_states(by_state, read_model_states(policy_dir), 'forced_retirements')
    techs, tech_groups = read_techs(policy_dir)
    rows = []
    for st, by_year in by_state.items():
        for t, entry in by_year.items():
            name = f'forced_retirements:{st}:{t}'
            # A list names techs; a map can also name tech groups
            entry = {'techs': entry} if isinstance(entry, list) else entry
            if not isinstance(entry, dict):
                raise ValueError(f'{name} must be a list of techs or a {{techs, tech_groups}} map')
            rows.extend((i, st, int(t)) for i in expand_techs(entry, techs, tech_groups, name))
    df = pd.DataFrame(rows, columns=['i', 'st', 't'])
    # GAMS ignores case, so gas-CC (by name) and Gas-CC (from a group) are the same tech
    df = df.assign(i_lower=df['i'].str.lower()).drop_duplicates(['i_lower', 'st', 't'])
    duplicated = df.loc[df.duplicated(['i_lower', 'st'], keep=False), ['i', 'st', 't']]
    if len(duplicated):
        raise ValueError(
            f'forced_retirements lists a tech in more than one year for a state:\n{duplicated}')
    df = df.drop(columns='i_lower').sort_values(['i', 'st']).reset_index(drop=True)
    return df if retirements['enabled'] else df.iloc[0:0]


def get_nuclear_subsidies(policy_dir, inputs_case):
    """Return the year each existing nuclear subsidy ends, by state.

    Before that year, GAMS keeps existing nuclear capacity in the state's zones from retiring.
    Each state has one year, so an override changes the states it lists and keeps the others;
    null removes a state's subsidy.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml.

    Returns:
        pd.DataFrame: Columns st and year, sorted by state; empty when nuclear_subsidies is not
        enabled.

    Raises:
        ValueError: A state is unknown or a state's value is not a whole-number year.
    """
    subsidies = read_run_policies(inputs_case)['nuclear_subsidies']
    end_years = subsidies['nuclear_subsidies']
    check_states(end_years, read_model_states(policy_dir), 'nuclear_subsidies')
    # bool is a subclass of int, so true would otherwise pass as 1
    bad = {
        st: year for st, year in end_years.items()
        if not isinstance(year, int) or isinstance(year, bool)
    }
    if bad:
        raise ValueError(f'nuclear_subsidies must give each state one year: {bad}')
    df = pd.DataFrame(sorted(end_years.items()), columns=['st', 'year'])
    return df if subsidies['enabled'] else df.iloc[0:0]


def get_ban_regions(scopes, hierarchy, r_county, name):
    """Return the zones covered by one tech's bans.

    A zone is covered if it is in a banned state or all of its counties are banned. A zone
    with only some of its counties banned is not covered, so county bans depend on the
    run's zone set. Counties not in the run match nothing.

    Args:
        scopes (dict): Where the tech is banned: {'st': [states], 'county': [FIPS codes]}.
        hierarchy (pd.DataFrame): The run's zones (*r) and their states (st).
        r_county (pd.DataFrame): The run's zone (r) of each county (county, as p + 5-digit FIPS).
        name (str): Where the bans came from, for error messages (e.g., 'techs_banned:nuclear').

    Returns:
        list: The zones covered; a zone covered by both a state and county ban appears twice.

    Raises:
        ValueError: scopes has a key other than st or county.

    Examples:
        >>> hierarchy = pd.DataFrame({'*r': ['p1', 'p2', 'p3'], 'st': ['CA', 'NY', 'NY']})
        >>> r_county = pd.DataFrame({
        ...     'r': ['p1', 'p2', 'p2', 'p3', 'p3'],
        ...     'county': ['p06037', 'p36059', 'p36103', 'p36061', 'p36047']})
        >>> get_ban_regions({'st': ['CA']}, hierarchy, r_county, 'example')
        ['p1']
        >>> get_ban_regions({'county': [36059, 36103]}, hierarchy, r_county, 'example')
        ['p2']
        >>> get_ban_regions({'county': [36059, 36061]}, hierarchy, r_county, 'example')
        []
    """
    check_scopes(scopes, ['st', 'county'], name)
    ban_regions = []
    if 'st' in scopes:
        ban_regions.extend(hierarchy.loc[hierarchy['st'].isin(scopes['st']), '*r'])
    if 'county' in scopes:
        ban_counties = ['p' + str(fips).zfill(5) for fips in scopes['county']]
        num_counties = r_county['r'].value_counts()
        num_bans = r_county.loc[r_county['county'].isin(ban_counties), 'r'].value_counts()
        ban_regions.extend(num_counties.loc[num_counties - num_bans == 0].index)
    return ban_regions


def get_techs_banned(policy_dir, inputs_case, r_county):
    """Return tech bans by zone and the zones that ban new nuclear.

    A state-wide ban covers every zone in the state. A county ban covers a zone only if
    every county in the zone bans the tech. Nuclear can be banned two ways: the NUCLEAR tech
    group follows GSw_NukeStateBan (no ban, no new nuclear, or a capital cost penalty), so
    its zones form the second table, which is empty when GSw_NukeStateBan is 0; Nuclear or
    Nuclear-SMR listed by name are always banned and in the first table. With tech_bans
    enabled: false, both tables are empty.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder.
        inputs_case (str | Path): The run's inputs_case folder, with state_policies.yaml and
            hierarchy.csv.
        r_county (pd.DataFrame): The run's zone (r) of each county (county, as p + 5-digit FIPS).

    Returns:
        tuple[pd.DataFrame, pd.DataFrame]: A table with an i column of banned techs and one
        column of 0/1 flags per zone, and a table with a *r column of the zones that ban new 
        nuclear.

    Raises:
        ValueError: A ban lists an unknown scope, state, tech, or tech group or lists
            nuclear in techs spelled other than Nuclear (use the NUCLEAR group or Nuclear).
    """
    tech_bans = read_run_policies(inputs_case)['tech_bans']
    techs_banned = tech_bans['techs_banned'] if tech_bans['enabled'] else {}
    check_scopes(techs_banned, ['st', 'county'], 'techs_banned')
    check_states(techs_banned.get('st', {}), read_model_states(policy_dir), 'techs_banned:st')
    techs, tech_groups = read_techs(policy_dir)
    # {tech: {scope: [regions]}}, since county bans are mapped to zones tech by tech
    scopes_by_tech = {}
    for scope, regions in techs_banned.items():
        for region, entry in regions.items():
            name = f'techs_banned:{scope}:{region}'
            # The NUCLEAR group follows GSw_NukeStateBan for every nuclear tech, while Nuclear or
            # Nuclear-SMR listed by name get a ban on new investment in that tech only
            ambiguous = [
                i for i in entry.get('techs', []) if i.lower() == 'nuclear' and i != 'Nuclear']
            if ambiguous:
                raise ValueError(
                    f'{name} has {ambiguous} in techs; use tech_groups: [{NUCLEAR_BAN_GROUP}] '
                    '(every nuclear tech, following GSw_NukeStateBan) or techs: [Nuclear] (only '
                    'Nuclear, always banned)')
            groups = entry.get('tech_groups', [])
            entry = {**entry, 'tech_groups': [g for g in groups if g != NUCLEAR_BAN_GROUP]}
            banned = expand_techs(entry, techs, tech_groups, name)
            if NUCLEAR_BAN_GROUP in groups:
                banned.append(NUCLEAR_BAN)
            for tech in banned:
                # Build a nested dict as {tech: {scope: [regions]}}
                scopes_by_tech.setdefault(tech, {}).setdefault(scope, []).append(region)
    hierarchy = pd.read_csv(Path(inputs_case, 'hierarchy.csv'))
    df = pd.DataFrame(0, columns=hierarchy['*r'], index=list(scopes_by_tech))
    nuclear_ban_regions = pd.DataFrame(columns=['*r'])
    for tech, scopes in scopes_by_tech.items():
        ban_regions = get_ban_regions(scopes, hierarchy, r_county, f'techs_banned:{tech}')
        if tech == NUCLEAR_BAN:
            if tech_bans['GSw_NukeStateBan']:
                nuclear_ban_regions['*r'] = ban_regions
        else:
            df.loc[tech, ban_regions] = 1
    return df.reset_index(names=['i']), nuclear_ban_regions


### Builder of each input made from the YAML except techs_banned, which also returns the
### nuclear ban zones and needs the run's counties
INPUT_BUILDERS = {
    'acp_disallowed': get_acp_disallowed,
    'acp_prices': get_acp_prices,
    'ces_fraction': get_ces_fraction,
    'forced_retirements': get_forced_retirements,
    'hydrofrac_policy': get_hydrofrac_policy,
    'nuclear_subsidies': get_nuclear_subsidies,
    'offshore_req': get_offshore_req,
    'oosfrac': get_oosfrac,
    'recstyle': get_recstyle,
    'rectable': get_rectable,
    'rps_fraction': get_rps_fraction,
    'storage_mandates': get_storage_mandates,
    **{
        param: partial(get_rps_ces_techs_banned, param=param)
        for param in ['techs_banned_ces', 'techs_banned_imports_rps', 'techs_banned_rps']
    },
    **{
        param: partial(get_unbundled_limit, param=param)
        for param in ['unbundled_limit_ces', 'unbundled_limit_rps']
    },
}
