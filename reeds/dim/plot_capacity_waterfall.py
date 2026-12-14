import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker
import pandas as pd

GROUPS = ['nuclear', 'coal', 'gas', 'h2', 'hydro', 'geothermal', 'biomass', 'lfill-gas',
          'wind-ons', 'wind-ofs', 'pv', 'pumped-hydro', 'battery']
LABEL_OF_GROUP = {
    'nuclear': 'Nuclear',
    'coal': 'Coal (incl. CCS)',
    'gas': 'Gas',
    'h2': 'Hydrogen',
    'hydro': 'Hydro',
    'geothermal': 'Geothermal',
    'biomass': 'Biomass',
    'lfill-gas': 'Landfill gas',
    'wind-ons': 'Onshore wind',
    'wind-ofs': 'Offshore wind',
    'pv': 'PV',
    'pumped-hydro': 'Pumped hydro',
    'battery': 'Battery',
}
STYLE_OF_GROUP = {
    'nuclear': 'Nuclear',
    'coal': 'Coal',
    'gas': 'Gas',
    'h2': 'H2-CT',
    'hydro': 'Hydropower',
    'geothermal': 'Geothermal',
    'biomass': 'Biopower',
    'lfill-gas': 'Landfill-Gas',
    'wind-ons': 'Onshore Wind',
    'wind-ofs': 'Offshore Wind',
    'pv': 'UPV',
    'pumped-hydro': 'Pumped-Hydro',
    'battery': 'Battery',
}
TECH_STYLE_FILE = Path(__file__).resolve().parents[2] / 'postprocessing' / 'bokehpivot' / 'in' / 'reeds2' / 'tech_style.csv'
STORAGE_GROUPS = ['pumped-hydro', 'battery']
QUANTITIES = {
    'capacity': {'file': 'reeds_cap_total.csv', 'column': 'MW', 'divisor': 1000.0, 'unit': 'GW'},
    'generation': {'file': 'reeds_gen_total.csv', 'column': 'MWh', 'divisor': 1000000.0, 'unit': 'TWh'},
}
SURFACE = '#ffffff'
TEXT_PRIMARY = '#191919'
TEXT_SECONDARY = '#666666'
GRID = '#e3e3e3'


def group_totals(table, file, zones, column):
    missing = sorted(set(zones) - set(table['r']))
    if missing:
        raise KeyError(f'{file} has no rows for zones {missing}')
    table = table[table['r'].isin(zones)]
    unknown = sorted(set(table['tg']) - set(GROUPS))
    if unknown:
        raise KeyError(f'{file} has tech groups with no figure group: {unknown}')
    return table.groupby('tg')[column].sum().reindex(GROUPS, fill_value=0.0)


def reeds_zones(handoff, iteration):
    table = pd.read_csv(Path(handoff, iteration, 'reeds_cap_total.csv'))
    return sorted(table['r'].unique())


def reeds_groups(handoff, iteration, name, zones, column):
    file = Path(handoff, iteration, name)
    return group_totals(pd.read_csv(file), file, zones, column)


def dim_groups(inputs_case, iteration, zones):
    file = Path(inputs_case, f'dim{iteration}', 'dim_cap_total.csv')
    return group_totals(pd.read_csv(file, header=None, names=['tg', 'r', 'MW']), file, zones, 'MW')


def reeds_colors():
    style = pd.read_csv(TECH_STYLE_FILE, index_col='order')
    missing = sorted(set(STYLE_OF_GROUP.values()) - set(style.index))
    if missing:
        raise KeyError(f'{TECH_STYLE_FILE} has no colour for {missing}')
    return {group: style.loc[STYLE_OF_GROUP[group], 'color'] for group in GROUPS}


def quantity_groups(handoff, quantity, iteration, zones):
    file = QUANTITIES[quantity]['file']
    column = QUANTITIES[quantity]['column']
    values = reeds_groups(handoff, iteration, file, zones, column)
    if quantity == 'generation':
        charging = reeds_groups(handoff, iteration, 'reeds_storage_in_total.csv', zones, 'MWh')
        charged_elsewhere = sorted(set(charging[charging != 0].index) - set(STORAGE_GROUPS))
        if charged_elsewhere:
            raise ValueError(f'{iteration}: storage charging in groups that are not storage: {charged_elsewhere}')
        values = values - charging
    return values


def check_linked_fleet(handoff, inputs_case, fixed_zones, year, final_iteration):
    linked = reeds_groups(handoff, f'{year}i{final_iteration}', 'reeds_cap_total.csv', fixed_zones, 'MW')
    dim = dim_groups(inputs_case, f'{year}i{final_iteration + 1}', fixed_zones)
    if (linked - dim).abs().max() > 0.01:
        raise ValueError(f'{year}: the linked ReEDS fleet differs from the DIM fleet:\n{linked - dim}')


def year_steps(handoff, quantity, scope, fixed_zones, year, final_iteration, previous_linked):
    free_iteration = f'{year}i0'
    linked_iteration = f'{year}i{final_iteration}'
    if scope == 'zone':
        zones = fixed_zones
    else:
        zones = reeds_zones(handoff, free_iteration)
    free = quantity_groups(handoff, quantity, free_iteration, zones)
    linked = quantity_groups(handoff, quantity, linked_iteration, zones)
    steps = []
    if quantity == 'capacity':
        before = reeds_groups(handoff, free_iteration, 'reeds_cap_before_inv.csv', zones, 'MW')
        if previous_linked is None:
            steps.append((f'ReEDS free\n{year} fleet\nbefore additions', 'total', before))
        else:
            steps.append(('ReEDS free:\nretirements\nand other\nchanges', 'change', before - previous_linked))
        steps.append(('ReEDS free:\nadditions', 'change', free - before))
    elif previous_linked is not None:
        steps.append(('ReEDS free:\nchange from\nprevious\nlinked year', 'change', free - previous_linked))
    steps.append((f'ReEDS free\n{year}', 'total', free))
    if scope == 'zone':
        change = linked - free
        if quantity == 'capacity':
            source = 'DIM'
        else:
            source = 'Linked'
        steps.append((f'{source}:\nmore than\nReEDS free', 'change', change.clip(lower=0.0)))
        steps.append((f'{source}:\nless than\nReEDS free', 'change', change.clip(upper=0.0)))
    else:
        free_fixed = quantity_groups(handoff, quantity, free_iteration, fixed_zones)
        linked_fixed = quantity_groups(handoff, quantity, linked_iteration, fixed_zones)
        fixed_change = linked_fixed - free_fixed
        steps.append(('Zones fixed\nto DIM:\nchange', 'detail', fixed_change))
        steps.append(('Other zones:\nchange', 'detail', (linked - free) - fixed_change))
    steps.append((f'Linked\n{year}', 'total', linked))
    return steps, linked


def change_text(values):
    positive_total = values.clip(lower=0.0).sum()
    negative_total = values.clip(upper=0.0).sum()
    parts = []
    if positive_total >= 0.05:
        parts.append(f'+{positive_total:,.1f}')
    if negative_total <= -0.05:
        parts.append(f'\u2212{-negative_total:,.1f}')
    if not parts:
        parts.append('0.0')
    return ' / '.join(parts)


def style_axis(ax, ylabel):
    ax.set_facecolor(SURFACE)
    ax.set_ylabel(ylabel, color=TEXT_PRIMARY)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda value, position: f'{value:,.1f}'))
    ax.tick_params(axis='y', colors=TEXT_SECONDARY)
    ax.tick_params(axis='x', length=0)
    ax.grid(axis='y', color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ['top', 'right', 'left']:
        ax.spines[side].set_visible(False)
    ax.spines['bottom'].set_color(TEXT_SECONDARY)


def draw_change_bar(ax, x, start, values, shown, colors, width):
    level = start
    for group in shown:
        if values[group] > 0:
            ax.bar(x, values[group], width, bottom=level, color=colors[group],
                   edgecolor=SURFACE, linewidth=1.2)
            level += values[group]
    top = level
    for group in shown:
        if values[group] < 0:
            ax.bar(x, values[group], width, bottom=level, color=colors[group],
                   edgecolor=SURFACE, linewidth=1.2)
            level += values[group]
    return top, level


def draw_waterfall(ax, steps, year_spans, shown, below, colors, ylabel):
    width = 0.62
    above = [group for group in shown if group not in below]
    under = [group for group in shown if group in below]
    running = 0.0
    running_below = 0.0
    lowest = 0.0
    texts = []
    for x, (label, kind, values) in enumerate(steps):
        if kind == 'total':
            bottom = 0.0
            for group in above:
                ax.bar(x, values[group], width, bottom=bottom, color=colors[group],
                       edgecolor=SURFACE, linewidth=1.2)
                bottom += values[group]
            running = bottom
            running_below = 0.0
            for group in under:
                ax.bar(x, values[group], width, bottom=running_below, color=colors[group],
                       edgecolor=SURFACE, linewidth=1.2)
                running_below += values[group]
            texts.append((x, running, f'{running + running_below:,.1f}'))
        else:
            start = running
            top, running = draw_change_bar(ax, x, start, values, above, colors, width)
            for group in under:
                if values[group] != 0:
                    ax.bar(x, values[group], width, bottom=running_below, color=colors[group],
                           edgecolor=SURFACE, linewidth=1.2)
                    running_below += values[group]
            texts.append((x, top, change_text(values)))
            ax.plot([x - 1 + width / 2, x - width / 2], [start, start], color=TEXT_SECONDARY, linewidth=0.8)
        lowest = min(lowest, running_below)
        if x + 1 < len(steps) and steps[x + 1][1] == 'total':
            ax.plot([x + width / 2, x + 1 - width / 2], [running, running], color=TEXT_SECONDARY, linewidth=0.8)
    style_axis(ax, ylabel)
    y_top = ax.get_ylim()[1] * 1.17
    if lowest < 0:
        ax.set_ylim(lowest - 0.03 * y_top, y_top)
        ax.axhline(0.0, color=TEXT_SECONDARY, linewidth=0.8)
    else:
        ax.set_ylim(0, y_top)
    for x, top, text in texts:
        ax.text(x, top + 0.008 * y_top, text, ha='center', va='bottom', fontsize=10, color=TEXT_PRIMARY)
    ax.set_xticks(range(len(steps)))
    ax.set_xticklabels([label for label, kind, values in steps], fontsize=9, color=TEXT_PRIMARY)
    for year, first, last in year_spans:
        ax.text((first + last) / 2, y_top * 0.985, f'Solve year {year}', ha='center', va='top',
                fontsize=12, fontweight='bold', color=TEXT_PRIMARY)
    for year, first, last in year_spans[1:]:
        ax.axvline(first - 0.5, color=TEXT_SECONDARY, linewidth=0.8, linestyle=(0, (4, 4)))


def draw_detail(ax, steps, year_spans, shown, colors, unit):
    width = 0.62
    texts = []
    lowest = 0.0
    highest = 0.0
    for x, (label, kind, values) in enumerate(steps):
        if kind != 'detail':
            continue
        positive_total = values.clip(lower=0.0).sum()
        negative_total = values.clip(upper=0.0).sum()
        level = 0.0
        for group in shown:
            if values[group] > 0:
                ax.bar(x, values[group], width, bottom=level, color=colors[group],
                       edgecolor=SURFACE, linewidth=1.2)
                level += values[group]
        level = 0.0
        for group in shown:
            if values[group] < 0:
                ax.bar(x, values[group], width, bottom=level, color=colors[group],
                       edgecolor=SURFACE, linewidth=1.2)
                level += values[group]
        texts.append((x, positive_total, change_text(values)))
        lowest = min(lowest, negative_total)
        highest = max(highest, positive_total)
    style_axis(ax, f'Change from\nReEDS free ({unit})')
    span = highest - lowest
    ax.set_ylim(lowest - 0.08 * span, highest + 0.25 * span)
    ax.axhline(0.0, color=TEXT_SECONDARY, linewidth=0.8)
    for x, top, text in texts:
        ax.text(x, top + 0.03 * span, text, ha='center', va='bottom', fontsize=10, color=TEXT_PRIMARY)
    detail_x = [x for x, (label, kind, values) in enumerate(steps) if kind == 'detail']
    ax.set_xticks(detail_x)
    ax.set_xticklabels([steps[x][0] for x in detail_x], fontsize=9, color=TEXT_PRIMARY)
    for year, first, last in year_spans[1:]:
        ax.axvline(first - 0.5, color=TEXT_SECONDARY, linewidth=0.8, linestyle=(0, (4, 4)))


def draw(steps, year_spans, scope_name, quantity, note, out_png):
    unit = QUANTITIES[quantity]['unit']
    colors = reeds_colors()
    shown = [group for group in GROUPS if any(abs(values[group]) >= 0.005 for label, kind, values in steps)]
    has_detail = any(kind == 'detail' for label, kind, values in steps)
    if has_detail:
        fig, (ax, ax_detail) = plt.subplots(
            2, 1, figsize=(15, 10.5), facecolor=SURFACE, sharex=False,
            gridspec_kw={'height_ratios': [2.2, 1.0], 'hspace': 0.38})
        draw_detail(ax_detail, steps, year_spans, shown, colors, unit)
        ax_detail.set_xlim(-0.6, len(steps) - 0.4)
        ax_detail.set_title('The two change steps at their own scale', loc='left', fontsize=11,
                            color=TEXT_PRIMARY)
        legend_ax = ax_detail
        legend_anchor = (0.5, -0.38)
    else:
        fig, ax = plt.subplots(figsize=(15, 7.6), facecolor=SURFACE)
        legend_ax = ax
        legend_anchor = (0.5, -0.2)
    if quantity == 'generation':
        below = STORAGE_GROUPS
    else:
        below = []
    draw_waterfall(ax, steps, year_spans, shown, below, colors, f'{scope_name} {quantity} ({unit})')
    ax.set_xlim(-0.6, len(steps) - 0.4)
    if len(shown) > 8:
        legend_columns = 7
    else:
        legend_columns = len(shown)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[group]) for group in shown]
    legend_ax.legend(handles, [LABEL_OF_GROUP[group] for group in shown], loc='upper center',
                     bbox_to_anchor=legend_anchor, ncol=legend_columns, frameon=False, fontsize=10)
    if quantity == 'capacity':
        middle = 'DIM changes'
    else:
        middle = 'change in the linked solve'
    ax.set_title(f'{scope_name} {quantity} by solve step: ReEDS free solve, {middle}, linked result',
                 loc='left', fontsize=13, color=TEXT_PRIMARY, pad=14)
    fig.text(0.01, 0.01, note,
             fontsize=8.5, color=TEXT_SECONDARY, ha='left', va='bottom')
    fig.subplots_adjust(left=0.07, right=0.99, top=0.94, bottom=0.2 if has_detail else 0.27)
    fig.savefig(out_png, dpi=200, facecolor=SURFACE)


def final_iterations(handoff):
    convergence = pd.read_csv(Path(handoff, 'convergence.csv'))
    final = {}
    for year, rows in convergence.groupby('t'):
        converged = rows[rows['converged']]
        if len(converged) != 1:
            raise ValueError(f'{year} has {len(converged)} converged iterations in convergence.csv, expected 1')
        final[int(year)] = int(converged['iteration'].iloc[0])
    return final


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--zone', required=True, nargs='+')
    parser.add_argument('--scope', required=True, choices=['zone', 'region'])
    parser.add_argument('--quantity', required=True, choices=sorted(QUANTITIES))
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    handoff = Path(args.run, 'handoff', 'dim')
    inputs_case = Path(args.run, 'inputs_case')
    final = final_iterations(handoff)
    divisor = QUANTITIES[args.quantity]['divisor']
    unit = QUANTITIES[args.quantity]['unit']
    steps_raw = []
    year_spans = []
    year_of_step = []
    previous_linked = None
    for year in sorted(final):
        check_linked_fleet(handoff, inputs_case, args.zone, year, final[year])
        steps_year, previous_linked = year_steps(
            handoff, args.quantity, args.scope, args.zone, year, final[year], previous_linked)
        year_spans.append((year, len(steps_raw), len(steps_raw) + len(steps_year) - 1))
        year_of_step.extend([year] * len(steps_year))
        steps_raw.extend(steps_year)
    steps = [(label, kind, values / divisor) for label, kind, values in steps_raw]
    if args.scope == 'zone':
        scope_name = ' + '.join(args.zone)
        file_stem = '_'.join(args.zone) + f'_{args.quantity}_waterfall'
    else:
        scope_name = 'Whole ReEDS region'
        file_stem = f'region_{args.quantity}_waterfall'
    first_year = year_spans[0][0]
    run_name = Path(args.run).name
    if args.quantity == 'capacity':
        note = (f'ReEDS run {run_name} linked with DIM-v2. Power capacity only (battery in GW). '
                f'The {first_year} series starts at the ReEDS {first_year} fleet before {first_year} additions; '
                f'retirements before {first_year} are not in the hand-off tables.')
    else:
        note = (f'ReEDS run {run_name} linked with DIM-v2. ReEDS generation over representative hours in both the '
                'free and the linked solve; DIM dispatch is not shown.\n'
                'Storage is net (discharge minus charging), drawn below zero; bar labels are totals net of storage. '
                'Distributed PV is not included.')
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for order, (label, kind, values) in enumerate(steps):
        for group in GROUPS:
            rows.append({'order': order, 'year': year_of_step[order], 'step': label.replace('\n', ' '),
                         'kind': kind, 'group': group, unit: values[group]})
    table = pd.DataFrame(rows)
    table.to_csv(Path(out, f'{file_stem}.csv'), index=False)
    draw(steps, year_spans, scope_name, args.quantity, note, Path(out, f'{file_stem}.png'))
    print(table.pivot(index=['order', 'step'], columns='group', values=unit)[GROUPS].round(2).to_string())


if __name__ == '__main__':
    main()
