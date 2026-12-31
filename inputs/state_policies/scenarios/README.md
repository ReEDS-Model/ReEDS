## State Policy Override Files

Each `{name}.yaml` file here changes the state policies in `../defaults.yaml` for a scenario. Set `statepolicyscen` in a cases file to `default` (no overrides) or to a period-delimited list of names (e.g. `none` or `nuclear_ban_off`); files are applied in that order, so a later file wins where two change the same entry.

An override file uses the same layout as `defaults.yaml` and lists only what it changes:
- Maps merge key by key (e.g. adding one state to `techs_banned: st` keeps the others)
- A `{year: value}` trajectory, a list (e.g. a state's `techs` under `techs_banned`), or a single value replaces the default entry as a whole
- `null` removes an entry (e.g. `OR: null` under `techs_banned: st`); policies, settings, and parameters themselves cannot be removed
- Unknown policies or parameters and invalid settings raise an error when the run is launched
- Other problems, such as an unknown state or tech, a value out of range, or a bad file name, raise an error during input processing (in `copy_files.py`)
- `acp_disallowed: {default: true}` disallows ACP purchases for every state and RPS/CES category (or `{default: {CES: true}}` for CES only; `{default: {RPS_All: true}}` still allows ACPs for the wind and solar carve-outs); a state's own values replace it for the ones they list, e.g. `NY: {CES: false}` to allow ACPs for NY's CES
- `recstyle: {default: ...}` changes every state's style at once; states listed in `defaults.yaml` (RI and VT) keep their listed categories unless they are also changed or set to `null`
- `fill_missing_values` (in `acp_prices`, `unbundled_limit_ces`, `unbundled_limit_rps`, `rps_fraction`, `ces_fraction`, `offshore_req`, and `storage_mandates`) is a single value, so an override replaces it, e.g. `storage_mandates: {storage_mandates: {fill_missing_values: linear_interpolation}}` to ramp mandates between listed years instead of holding each value; setting it to `null` raises an error
- `rps_fraction`, `ces_fraction`, `acp_prices`, `unbundled_limit_rps`, `unbundled_limit_ces`, `offshore_req`, and `storage_mandates` can also name files relative to `inputs/state_policies` (see `../README.md`): `default_file` (fractions only; required, and `rps_fraction.csv` or `ces_fraction.csv` in the defaults) names the file the requirements start from, and `override_file` replaces the states it lists after all state entries, including those in later override files

Each policy is turned on or off by a setting (`GSw_StateRPS` for `rps_ces`, `GSw_BatteryMandate` for `storage_mandates`, `GSw_OfsWindMandate` for `offshore_wind_mandates`, and `enabled` for the others). Settings that share their names with GAMS switches accept the values given in the comments in `defaults.yaml` (e.g. `GSw_NukeStateBan: 0`, `1`, or `2`), and when a run is launched they set the switch; these switches are not in `cases.csv`, so an override file is the only way to change them. Setting `tech_bans: enabled: false` while `GSw_NukeStateBan` is 1 or 2 raises a warning, because with tech bans off the YAML lists no zones for the nuclear ban to apply to.

The merged result for each run is recorded in `inputs_case/state_policies.yaml`, and the switch values it sets are recorded with the run's other switches in `inputs_case/switches.csv`.

Offshore wind mandate scenarios are written as override files. For example, an override that changes one state's trajectory lists only that state, and its `{year: MW}` map replaces the default trajectory for that state:

```yaml
offshore_wind_mandates:
  offshore_req:
    NJ: {2032: 1222.6, 2035: 5936.8, 2040: 7500}
```

- `example_long_island_nuclear.yaml`: Example of banning new large nuclear (`Nuclear`) in the Long Island, NY, counties while multiplying the capital cost of `Nuclear-SMR` there by 1.25. Since `GSw_NukeStateBan` applies to every `NUCLEAR` group ban, the other states' nuclear bans in `../defaults.yaml` also become a 1.25 cost multiplier on both nuclear techs
- `example_rps_ces_fractions.yaml`: Example of replacing states' RPS and CES fractions with `{year: fraction}` maps, interpolated linearly for the RPS and held with `fill_missing_values: step_fill` for the CES (illustrative values, not a policy scenario)
- `example_storage_targets.yaml`: Example of adding storage targets for some states with an `override_file` (`example_storage_targets.csv`; illustrative values, not a policy scenario)
- `gswitch_policies_off.yaml`: Turns off the policies that have `GSw_` switches (`GSw_StateRPS`, `GSw_NukeStateBan`, `GSw_OfsWindMandate`, and `GSw_BatteryMandate`), keeping the other state tech bans, forced retirements, and nuclear subsidies (state CO2 caps and RGGI have their own switches, `GSw_StateCap` and `GSw_RGGI`)
- `nuclear_ban_off.yaml`: Removes state and county bans on new nuclear
- `nuclear_ban_cost_mult.yaml`: Multiplies the capital cost of nuclear in zones with a nuclear ban instead of banning it (`GSw_NukeStateBan: 2`, with `GSw_NukeStateBanCostMult` from `defaults.yaml`)
- `nuclear_ban_only.yaml`: Keeps the state and county bans on new nuclear and removes the other state tech bans (in NY, OR, and VT)
- `no_interstate_rec_trade.yaml`: Lets each state with an RPS or CES use only its own credits, removing REC trade between states and from non-US regions (non-US and voluntary buyers are unchanged). A state's own credits are listed in `rectable` like any other seller's, so an empty `trade` would leave states no credits at all
- `none.yaml`: Disables every policy in `../defaults.yaml` (state CO2 caps and RGGI have their own switches, `GSw_StateCap` and `GSw_RGGI`)
