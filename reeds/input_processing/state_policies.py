"""
Build state policy inputs from inputs/state_policies/defaults.yaml and the override files
named by statepolicyscen.

runreeds.py merges the overrides onto defaults.yaml and records the result in
inputs_case/state_policies.yaml. Each `get_` function reads that record and returns a
dataframe in the format of the run input it builds, so copy_files.py can filter and write
it like any other region-indexed input.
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
            names of scenarios/{name}.yaml, applied in order (e.g. 'none.nuclear_ban_only').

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
    hold other values (e.g. forced_retirements' techs), and their keys can be digit strings
    (e.g. quoted county FIPS codes like '06037' in techs_banned). acp_prices also takes one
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
    for key, value in policies.get('rps_ces', {}).get('acp_prices', {}).items():
        if key in (FILL_KEY, OVERRIDE_FILE) or value is None or isinstance(value, dict):
            continue
        if not is_number(value):
            raise ValueError(
                f'{source}: rps_ces:acp_prices:{key} must be a number or a {{year: price}} map; '
                f'got {value!r}')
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
        name (str): The path to entry in the policies, e.g. 'storage_mandates:storage_mandates:MA'.
        unit (str): What the map's values are, for the message (e.g. 'fraction' or 'MW').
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
        name (str): The path to value in the policies, e.g. 'rps_ces:acp_prices'.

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
    """
    Merge override into base (in place): maps merge key by key; trajectories, lists, and
    other values replace the base value; null deletes the base entry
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
    """Make sure every setting is present with an allowed value, and settings agree"""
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
                f'{source}: rps_ces:{param}:{DEFAULT_FILE} must be a file name (e.g. '
                f'{param}.csv); got {value!r}')
    # get_acp_prices gives this price to every state with a requirement that isn't listed
    value = policies['rps_ces']['acp_prices'].get('default')
    if not is_number(value):
        raise ValueError(
            f'{source}: rps_ces:acp_prices:default must be a number (the price for states '
            f'not listed); got {value!r}')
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
        source (str): Names of the files merged, for messages (e.g. 'defaults.yaml + none.yaml').

    Raises:
        KeyError: non_us, groups, or trade is missing.
        TypeError: non_us, a group, or a seller list is not a list of names, or groups, trade,
            or a buyer's entry is not a map.
        ValueError: A buyer uses a trade kind other than unbundled or bundled.

    Examples:
        >>> rectable = {'non_us': [], 'groups': {}, 'trade': {'CA': {'unbundled': ['CA']}}}
        >>> check_rectable(rectable, 'a')
        >>> check_rectable({'non_us': [], 'groups': {}, 'trade': {'CA': {'unbundled': 'CA'}}}, 'a')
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
            value: The entry to check, e.g. non_us or a buyer's unbundled sellers.
            path (str): The entry's place in rectable, for the message (e.g. 'trade:CA:bundled').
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
    for buyer, trade in rectable['trade'].items():
        if not isinstance(trade, dict):
            raise TypeError(
                f'{name}:trade:{buyer} must be a map like {{unbundled: [sellers]}}, not '
                f'{type(trade).__name__}')
        unknown = sorted(set(trade) - set(REC_TRADE))
        if unknown:
            raise ValueError(f'{name}:trade:{buyer} has {unknown} but must use {list(REC_TRADE)}')
        for kind, sellers in trade.items():
            check_names(sellers, f'trade:{buyer}:{kind}')


def split_fill_method(entries, name):
    """A parameter's fill method, and its entries without it"""
    entries = dict(entries)
    method = entries.pop(FILL_KEY, None)
    if method is None:
        raise ValueError(f'{name}:{FILL_KEY} is missing; set it to one of {FILL_METHODS}')
    if method not in FILL_METHODS:
        raise ValueError(f'{name}:{FILL_KEY} = {method!r} but must be one of {FILL_METHODS}')
    return method, entries


def fill_years(points, years, method):
    """
    Values for years from a {year: value} map: held (step_fill) or interpolated linearly
    (linear_interpolation) between listed years and held after the last; NaN before the first
    """
    points = pd.Series({int(y): float(v) for y, v in points.items()}).sort_index()
    years = np.asarray(years)
    if method == 'step_fill':
        values = points.reindex(sorted(set(points.index) | set(years))).ffill().reindex(years)
    else:
        values = pd.Series(np.interp(years, points.index, points.values), index=years)
    return values.where(years >= points.index[0])


def get_policies(policy_dir, statepolicyscen='default'):
    """Merge the override files named by statepolicyscen onto defaults.yaml"""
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
    """Files named by default_file or override_file keys or in place of {year: value} maps,
    relative to inputs/state_policies"""
    rps_fraction = policies['rps_ces'].get('rps_fraction', {})
    specs = [
        spec for columns in rps_fraction.values()
        if isinstance(columns, dict) for spec in columns.values()
    ]
    # Includes ces_fraction's default_file and override_file
    specs += [
        spec for key, spec in policies['rps_ces'].get('ces_fraction', {}).items()
        if key != FILL_KEY
    ]
    specs += [
        rps_fraction.get(DEFAULT_FILE),
        rps_fraction.get(OVERRIDE_FILE),
        policies.get('storage_mandates', {}).get('storage_mandates', {}).get(OVERRIDE_FILE),
    ]
    specs += [
        policies.get(policy, {}).get(param, {}).get(OVERRIDE_FILE)
        for policy, params in WIDE_OVERRIDE_PARAMETERS.items() for param in params
    ]
    return sorted({spec for spec in specs if isinstance(spec, str)})


def check_policy_files(policy_dir, policies):
    """Named files must exist inside inputs/state_policies, so every run can copy them"""
    policy_dir = Path(policy_dir).resolve()
    for name in get_policy_files(policies):
        path = policy_dir.joinpath(name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(policy_dir):
            raise ValueError(f'{name} must be a path inside inputs/state_policies')
        if not path.is_file():
            raise FileNotFoundError(f'State policies name {name}, which is not in {policy_dir}')


def derive_switches(policies):
    """Values of the GAMS switches set in the policies"""
    return {
        setting: policies[policy][setting]
        for policy, settings in SETTINGS.items() for setting in settings
        if setting.startswith('GSw_')
    }


def write_run_policies(policy_dir, statepolicyscen, inputs_case):
    """Record the merged policies for a run in inputs_case"""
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
    """Return the merged policies recorded for a run"""
    with open(Path(inputs_case, RUN_FILE), encoding='utf-8') as f:
        return yaml.load(f, Loader=UniqueKeyLoader)


#%% Inputs
def read_model_states(policy_dir):
    """Return the two-letter codes of the states ReEDS models, sorted.

    These are the 48 contiguous states, without AK, HI or DC, as listed in
    inputs/zones/state_groups.csv.

    Args:
        policy_dir (str | Path): The inputs/state_policies folder; state_groups.csv is found
            from its parent.

    Returns:
        list: The state codes, e.g. ['AL', 'AR', 'AZ', ...].
    """
    return sorted(pd.read_csv(Path(policy_dir).parent.joinpath('zones', 'state_groups.csv'))['st'])


def check_states(states, allowed, name): #TODO: add docstring
    # key=str so a YAML key read as true or false (e.g. ON) can be sorted with the strings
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


def check_scopes(scopes, allowed, name):
    if not set(scopes).issubset(allowed):
        raise ValueError(
            f'The regional scope of {name} must be one of {allowed}; got {sorted(scopes)}'
        )


def read_acp_flags(flags, name):
    """{ACP_CATEGORIES key: true/false} from a map, or from one value for every key"""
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
    """Flag RPS/CES categories for which ACP purchases are disallowed, by state"""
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
    """
    The run's RPS and CES fractions (from its default_file and overrides, whether or not
    rps_ces is enabled), and the years they cover
    """
    rps = get_fraction_overrides(policy_dir, inputs_case, 'rps_fraction', RPS_FRACTION_COLUMNS)
    ces = get_fraction_overrides(policy_dir, inputs_case, 'ces_fraction', ['Value'])
    years = range(
        min(rps.t.min(), ces['*t'].min()),
        max(rps.t.max(), ces['*t'].max()) + 1,
    )
    return rps, ces, years


def read_wide_override(entries, inputs_case, param, states=None):
    """
    Apply the file named by an override_file entry (a st column and one column per year) after
    the state entries, so the file's {year: value} maps win for the states it lists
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
    """
    ACP prices by state (rows) and year (columns) for every state with an RPS or CES,
    over the years covered by the RPS/CES requirements
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, acp_prices = split_fill_method(rps_ces['acp_prices'], 'rps_ces:acp_prices')
    default = float(acp_prices.pop('default'))
    # Real states without a requirement are dropped below, so catch misspelled ones here
    states = read_model_states(policy_dir) + list(rps_ces['rectable']['non_us']) + ['voluntary']
    acp_prices = read_wide_override(acp_prices, inputs_case, 'acp_prices', states)
    check_states(acp_prices, states, 'rps_ces:acp_prices')
    # A negative price would pay a state for not meeting its requirement
    for st, prices in {'default': default, **acp_prices}.items():
        values = prices.values() if isinstance(prices, dict) else [prices]
        if min(float(v) for v in values) < 0:
            raise ValueError(f'rps_ces:acp_prices:{st} has a negative price: {prices}')
    rps, ces, years = read_requirements(policy_dir, inputs_case)
    # A state has a requirement if any of its RPS or CES fractions is nonzero in any year
    policy_st = sorted(
        set(rps.loc[rps[['rps_all', 'rps_solar', 'rps_wind']].gt(0).any(axis=1), 'st'])
        | set(ces.loc[ces['Value'] > 0, 'st'])
    )
    # Prices for states without a requirement (e.g. one a scenario removed) have no effect
    stale = sorted(set(acp_prices) - set(policy_st))
    if stale:
        warnings.warn(f'acp_prices lists states with no RPS or CES, which are dropped: {stale}')
        acp_prices = {st: v for st, v in acp_prices.items() if st not in stale}

    df = pd.DataFrame(default, index=pd.Index(policy_st, name='st'), columns=years)
    for st, prices in acp_prices.items():
        if isinstance(prices, dict):
            if min(prices) > years[0]:
                raise ValueError(
                    f'rps_ces:acp_prices:{st} starts in {min(prices)}; the first year must be '
                    f'{years[0]} or earlier'
                )
            df.loc[st] = fill_years(prices, years, method).values
        else:
            df.loc[st] = float(prices)
    df.columns = df.columns.astype(str)
    # Validated above either way, so a disabled policy still has well-formed data
    return (df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]).reset_index()


def check_fractions(values, name):
    bad = {k: v for k, v in values.items() if not 0 <= float(v) <= 1}
    if bad:
        raise ValueError(f'{name} must be between 0 and 1: {bad}')


def read_rpscats(policy_dir):
    rpscat_path = Path(policy_dir).parent.joinpath('sets', 'RPSCat.csv')
    return pd.read_csv(rpscat_path, header=None)[0].tolist()


def get_oosfrac(policy_dir, inputs_case):
    """Fraction of RPS/CES credits that can come from out of state, by state"""
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    check_fractions(rps_ces['oosfrac'], 'oosfrac')
    df = pd.DataFrame(
        [(st, float(v)) for st, v in rps_ces['oosfrac'].items()], columns=['*st', 'value'])
    if not rps_ces['GSw_StateRPS']:
        df = df.iloc[0:0]
    return df


def get_hydrofrac_policy(policy_dir, inputs_case):
    """Fraction of hydro credits that count toward each state's RPS and CES, for every state"""
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    hydrofrac = rps_ces['hydrofrac_policy']
    model_states = read_model_states(policy_dir)
    check_states(hydrofrac, model_states, 'hydrofrac_policy')
    rpscats = ['RPS_All', 'CES']
    for st, fracs in hydrofrac.items():
        # Both are required, since a missing category would silently count no hydro
        if set(fracs) != set(rpscats):
            raise ValueError(f'hydrofrac_policy:{st} must list {rpscats}; got {sorted(fracs)}')
        check_fractions(fracs, f'hydrofrac_policy:{st}')
        # Hydro that counts toward the RPS also counts toward the CES
        if fracs['CES'] < fracs['RPS_All']:
            raise ValueError(f'hydrofrac_policy:{st}: CES must be at least RPS_All; got {fracs}')
    df = pd.DataFrame(
        [[st] + [float(hydrofrac.get(st, {}).get(c, 0)) for c in rpscats] for st in model_states],
        columns=['st'] + rpscats,
    )
    if not rps_ces['GSw_StateRPS']:
        df = df.iloc[0:0]
    return df


def read_fraction_points(entry, files, column, st, name):
    """{year: fraction} from a map, or from a named file's rows for st in the given column"""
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


def fill_fractions(years, values, points, method):
    """Values filled from points (see fill_years); values before the first point are kept"""
    filled = fill_years(points, years, method).to_numpy()
    if method == 'linear_interpolation':
        filled = filled.round(6)
    return np.where(np.isnan(filled), values, filled)


def read_policy_file(filename, inputs_case, param, key, columns, keys, states=None): #TODO
    """The file named by a default_file or override_file key, with the given columns"""
    name = f'{param}:{key}'
    if not isinstance(filename, str):
        raise ValueError(f'{name} must be a file name; got {filename!r}')
    df = pd.read_csv(Path(inputs_case, RUN_FILES_DIR, filename))
    if list(df.columns) != list(columns):
        raise ValueError(
            f'{name}: {filename} must have the columns {list(columns)}; got {list(df.columns)}')
    check_blank_cells(df, df.columns, f'{name}: {filename}')
    duplicates = df.loc[df.duplicated(keys), keys]
    if not duplicates.empty:
        raise ValueError(
            f'{name}: {filename} lists a state and year more than once: '
            f'{duplicates.values.tolist()}')
    if states is not None:
        check_states(df['*st' if '*st' in df else 'st'], states, f'{name}: {filename}')
    return df


def read_fraction_file(filename, inputs_case, param, key, existing, model_states): #TODO
    year_col = existing.columns[0]
    df = read_policy_file(
        filename, inputs_case, param, key, existing.columns, [year_col, 'st'],
        states=set(model_states) | set(existing['st']))
    name = f'{param}:{key}'
    for column in df.columns[2:]:
        check_fractions(
            dict(zip(df['st'] + ' ' + df[year_col].astype(str), df[column])), f'{name}:{column}')
    return df


def get_fraction_overrides(policy_dir, inputs_case, param, columns):
    """The file named by default_file, with states' series replaced by maps or named files"""
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, overrides = split_fill_method(rps_ces[param], f'rps_ces:{param}')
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
            key (str): Where the file is named, for messages (e.g. 'default_file' or 'NY:rps_all').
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
    df = get_fraction_overrides(policy_dir, inputs_case, 'rps_fraction', RPS_FRACTION_COLUMNS)
    if not read_run_policies(inputs_case)['rps_ces']['GSw_StateRPS']:
        df = df.iloc[0:0]
    return df


def get_ces_fraction(policy_dir, inputs_case):
    df = get_fraction_overrides(policy_dir, inputs_case, 'ces_fraction', ['Value'])
    if not read_run_policies(inputs_case)['rps_ces']['GSw_StateRPS']:
        return df.iloc[0:0]
    # GAMS raises each CES requirement to at least RPS_All, so a lower override has no effect
    existing = pd.read_csv(Path(policy_dir, 'ces_fraction.csv'))
    rps = get_rps_fraction(policy_dir, inputs_case).rename(columns={'t': '*t'})
    merged = (
        df.merge(existing, on=['*t', 'st'], how='left', suffixes=('', '_existing'))
        .merge(rps[['*t', 'st', 'rps_all']], on=['*t', 'st'], how='left')
    )
    below = merged.loc[
        (merged.Value != merged.Value_existing) & (merged.Value < merged.rps_all - 1e-9)]
    if not below.empty:
        years = below.groupby('st')['*t'].agg(['min', 'max'])
        warnings.warn(
            'ces_fraction overrides are below RPS_All, so the model uses RPS_All instead: '
            + ', '.join(f'{st} ({r["min"]}-{r["max"]})' for st, r in years.iterrows())
        )
    return df


def read_recstyles(styles, name):
    """{REC_STYLE_CATEGORIES key: style} from a map or from one style for every key"""
    keys = ' | '.join(REC_STYLE_CATEGORIES)
    if isinstance(styles, str):
        styles = dict.fromkeys(REC_STYLE_CATEGORIES, styles)
    if not isinstance(styles, dict):
        raise ValueError(f'{name} must be a style or a {{{keys}: style}} map')
    for key, style in styles.items():
        if key not in REC_STYLE_CATEGORIES:
            raise ValueError(
                f'{name} lists {key}, but only {keys} can be set; RPS_Wind and RPS_Solar follow '
                'RPS_All, and bundled categories have no requirement of their own')
        if style not in REC_STYLES:
            raise ValueError(f'{name}:{key} = {style!r} but must be one of {list(REC_STYLES)}')
    return styles


def get_recstyle(policy_dir, inputs_case):
    """
    Sales each state requirement applies to (as RecStyle codes), by state and RPS/CES category.
    end_use (0) is left out, since GAMS reads missing entries as 0.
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
        styles = {c: style for key, style in styles.items() for c in REC_STYLE_CATEGORIES[key]}
        rows.extend(
            (st, rpscat, REC_STYLES[styles[rpscat]]) for rpscat in rpscats
            if styles.get(rpscat, 'end_use') != 'end_use'
        )
    df = pd.DataFrame(rows, columns=['*st', 'RPSCat', 'style'])
    if not rps_ces['GSw_StateRPS']:
        df = df.iloc[0:0]
    return df


def get_unbundled_limit(policy_dir, inputs_case, param):
    """
    Largest fraction of each state's requirement that can be met with unbundled credits, by
    state (rows) and year (columns) over the RPS/CES years; years before a state's first
    listed year are left blank
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    method, entries = split_fill_method(rps_ces[param], f'rps_ces:{param}')
    entries = read_wide_override(entries, inputs_case, param, read_model_states(policy_dir))
    _, _, years = read_requirements(policy_dir, inputs_case)
    rows = {}
    for st, limits in entries.items():
        check_fractions(limits, f'{param}:{st}')
        if min(limits) < years[0] or max(limits) > years[-1]:
            raise ValueError(f'{param}:{st} lists years outside {years[0]}-{years[-1]}')
        rows[st] = fill_years(limits, years, method)
        # GAMS applies a state's limit only if it is nonzero in some year, so all zeros would
        # allow unlimited unbundled credits
        if not rows[st].fillna(0).any():
            raise ValueError(
                f'{param}:{st} is 0 in every year, which the model reads as no limit; '
                'list a nonzero limit in at least one year')
    df = pd.DataFrame(rows, index=years, dtype=float).T.rename_axis('st')
    df.columns = df.columns.astype(str)
    if not rps_ces['GSw_StateRPS']:
        df = df.iloc[0:0]
    return df.reset_index()


def get_unbundled_limit_ces(policy_dir, inputs_case):
    return get_unbundled_limit(policy_dir, inputs_case, 'unbundled_limit_ces')


def get_unbundled_limit_rps(policy_dir, inputs_case):
    return get_unbundled_limit(policy_dir, inputs_case, 'unbundled_limit_rps')


def get_rectable(policy_dir, inputs_case):
    """
    Allowed credit trade from each seller (columns) to each buyer (rows): 1 for unbundled,
    2 for bundled only, 0 for none
    """
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    rectable = rps_ces['rectable']
    hierarchy = pd.read_csv(Path(inputs_case, 'hierarchy_original.csv'))
    model_states = read_model_states(policy_dir)
    non_us = rectable['non_us']
    groups = rectable['groups']
    for group, members in groups.items():
        unknown = sorted(set(members) - set(model_states) - set(non_us))
        if unknown:
            raise ValueError(f'rectable:groups:{group} has unknown states or regions: {unknown}')
    # Regional runs (e.g. Pacific) and partial zone sets (e.g. PJMcounty) don't include every region
    national = set(model_states) <= set(hierarchy['st'])

    def expand(seller, name):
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

    rows = {}
    for buyer, trade in rectable['trade'].items():
        if buyer not in model_states + non_us + ['voluntary']:
            raise ValueError(f'rectable:trade has an unknown buyer: {buyer}')
        row = {}
        for kind, sellers in trade.items():
            for seller in sellers:
                for st in expand(seller, f'rectable:trade:{buyer}:{kind}'):
                    if row.get(st, REC_TRADE[kind]) != REC_TRADE[kind]:
                        raise ValueError(
                            f'rectable:trade:{buyer} lists {st} as both unbundled and bundled')
                    row[st] = REC_TRADE[kind]
        rows[buyer] = row
    df = (
        pd.DataFrame.from_dict(rows, orient='index')
        .reindex(columns=model_states + non_us + ['voluntary'])
        .fillna(0).astype(int)
        .rename_axis('st')
    )
    return (df if rps_ces['GSw_StateRPS'] else df.iloc[0:0]).reset_index()


def read_techs(policy_dir):
    """Tech names and {tech group: [techs]}"""
    inputs = Path(policy_dir).parent
    techs = pd.read_csv(inputs.joinpath('sets', 'i.csv'), header=None)[0].tolist()
    tech_groups = reeds.techs.import_tech_groups(inputs.joinpath('tech-subset-table.csv'))
    return techs, tech_groups


def expand_techs(kinds, techs, tech_groups, name):
    """Techs listed by name (techs) or by tech group (tech_groups), in the order listed"""
    unknown = sorted(set(kinds) - {'tech_groups', 'techs'})
    if unknown:
        raise ValueError(f"{name} has {unknown} but must use ['tech_groups', 'techs']")
    unknown = sorted(set(kinds.get('tech_groups', [])) - set(tech_groups))
    if unknown:
        raise ValueError(f'{name} has unknown tech groups: {unknown}')
    # GAMS ignores case in set elements (e.g. nuclear for Nuclear)
    known = {i.lower() for i in techs}
    unknown = sorted(i for i in kinds.get('techs', []) if i.lower() not in known)
    if unknown:
        raise ValueError(f'{name} has unknown techs: {unknown}')
    expanded = list(kinds.get('techs', []))
    for group in kinds.get('tech_groups', []):
        expanded.extend(tech_groups[group])
    return list(dict.fromkeys(expanded))


def get_rps_ces_techs_banned(policy_dir, inputs_case, param):
    """1 for techs (rows) that are banned from the given policy in each state (columns)"""
    rps_ces = read_run_policies(inputs_case)['rps_ces']
    techs_banned = rps_ces[param] if rps_ces['GSw_StateRPS'] else {}
    techs, tech_groups = read_techs(policy_dir)
    check_states(techs_banned, read_model_states(policy_dir), param)
    banned = {
        st: expand_techs(kinds, techs, tech_groups, f'{param}:{st}')
        for st, kinds in sorted(techs_banned.items())
    }
    rows = list(dict.fromkeys(i for st_techs in banned.values() for i in st_techs))
    df = pd.DataFrame(
        {st: [1 if i in banned[st] else pd.NA for i in rows] for st in sorted(banned)},
        index=pd.Index(rows, name='i'), dtype='Int64',
    )
    return df.reset_index()


def get_techs_banned_rps(policy_dir, inputs_case):
    return get_rps_ces_techs_banned(policy_dir, inputs_case, 'techs_banned_rps')


def get_techs_banned_ces(policy_dir, inputs_case):
    return get_rps_ces_techs_banned(policy_dir, inputs_case, 'techs_banned_ces')


def get_techs_banned_imports_rps(policy_dir, inputs_case):
    return get_rps_ces_techs_banned(policy_dir, inputs_case, 'techs_banned_imports_rps')


def check_mandate_values(mandates, name): #TODO
    """Make sure cumulative mandates are not negative, and warn if one decreases"""
    for st, mandate in mandates.items():
        values = [float(mandate[y]) for y in sorted(mandate)]
        if min(values) < 0:
            raise ValueError(f'{name}:{st} has negative MW: {mandate}')
        # A drop is most likely a typo, but GAMS can still solve with it
        if any(later < earlier for earlier, later in zip(values, values[1:])):
            warnings.warn(f'{name}:{st} decreases, though it is cumulative: {mandate}')


def get_offshore_req(policy_dir, inputs_case):
    """
    Cumulative offshore wind capacity requirement [MW] by state (rows) and year (columns),
    from the first year any state has a requirement through the last RPS/CES year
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
    # Write whole-number requirements without decimals
    df = df.astype({y: int for y in years if (df[y] % 1 == 0).all()})
    df.columns = df.columns.astype(str)
    return (df if offshore['GSw_OfsWindMandate'] else df.iloc[0:0]).reset_index()


def get_storage_mandates(policy_dir, inputs_case):
    """
    Cumulative battery storage mandate [MW] by state and year, from each state's first
    mandate year through the last RPS/CES year (the last year of the state policy inputs)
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
            st: dict(zip(rows.t.astype(int), rows.MW.astype(float)))
            for st, rows in override.groupby('*st')
        })
    check_states(mandates, model_states, 'storage_mandates')
    check_mandate_values(mandates, 'storage_mandates')
    rows = []
    for st, mandate in mandates.items():
        if max(mandate) > last_year:
            raise ValueError(f'storage_mandates for {st} lists years after {last_year}')
        # There is no mandate before a state's first listed year
        years = range(min(mandate), last_year + 1)
        mw = fill_years(mandate, years, method)
        rows.extend(zip([st] * len(years), years, mw.values))
    df = pd.DataFrame(rows, columns=['*st', 't', 'MW'])
    if not storage['GSw_BatteryMandate']:
        df = df.iloc[0:0]
    return df


def get_forced_retirements(policy_dir, inputs_case):
    """Year by which each tech must be retired, by tech and state"""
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
    if not retirements['enabled']:
        df = df.iloc[0:0]
    return df


def get_nuclear_subsidies(policy_dir, inputs_case):
    """Year an existing nuclear subsidy ends, by state"""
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
    if not subsidies['enabled']:
        df = df.iloc[0:0]
    return df


def get_ban_regions(scopes, hierarchy, r_county, name):
    """Zones covered by state-wide bans or by bans in all of a zone's counties"""
    check_scopes(scopes, ['st', 'county'], name)
    ban_regions = []
    if 'st' in scopes:
        ban_regions.extend(hierarchy.loc[hierarchy.st.isin(scopes['st']), '*r'])
    if 'county' in scopes:
        ban_counties = ['p' + str(fips).zfill(5) for fips in scopes['county']]
        num_counties = r_county.r.value_counts()
        num_bans = r_county.loc[r_county.county.isin(ban_counties)].r.value_counts()
        ban_regions.extend(num_counties.loc[num_counties - num_bans == 0].index)
    return ban_regions


def get_techs_banned(policy_dir, inputs_case, r_county):
    """
    Tech bans as a tech (rows) by zone (columns) table of 0/1 flags, plus the list of
    zones that ban new nuclear (which has its own switches and so is written separately)
    """
    tech_bans = read_run_policies(inputs_case)['tech_bans']
    techs_banned = tech_bans['techs_banned'] if tech_bans['enabled'] else {}
    check_scopes(techs_banned, ['st', 'county'], 'techs_banned')
    check_states(techs_banned.get('st', {}), read_model_states(policy_dir), 'techs_banned:st')
    techs, tech_groups = read_techs(policy_dir)
    # {tech: {scope: [regions]}}, since county bans are mapped to zones tech by tech
    scopes_by_tech = {}
    for scope, regions in techs_banned.items():
        for region, kinds in regions.items():
            name = f'techs_banned:{scope}:{region}'
            # The NUCLEAR group follows GSw_NukeStateBan for every nuclear tech, while Nuclear or
            # Nuclear-SMR listed by name get a ban on new investment in that tech only
            ambiguous = [
                i for i in kinds.get('techs', []) if i.lower() == 'nuclear' and i != 'Nuclear']
            if ambiguous:
                raise ValueError(
                    f'{name} has {ambiguous} in techs; use tech_groups: [{NUCLEAR_BAN_GROUP}] '
                    '(every nuclear tech, following GSw_NukeStateBan) or techs: [Nuclear] (only '
                    'Nuclear, always banned)')
            groups = kinds.get('tech_groups', [])
            kinds = {**kinds, 'tech_groups': [g for g in groups if g != NUCLEAR_BAN_GROUP]}
            banned = expand_techs(kinds, techs, tech_groups, name)
            if NUCLEAR_BAN_GROUP in groups:
                banned.append(NUCLEAR_BAN)
            for tech in banned:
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
