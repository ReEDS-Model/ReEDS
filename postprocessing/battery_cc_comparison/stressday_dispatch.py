"""Net load, battery dispatch and reserve-margin price on the stress days behind the stress-day dots,
one figure per ISO with a pair of panels per year.

Usage: python stressday_dispatch.py <run_dir> <stressday_cc csv> <regional cc scenarios csv>
           <scenario> <out dir> <ISO>[,<ISO>...]

Top panel, ISO-wide GW: net load (load less dispatched wind and solar), net load after the whole
battery fleet's net output, shaded where the fleet discharges or charges, and net load less net
imports. Stress-period load includes the planning reserve margin. Net imports are inter-zone flows
after losses; Canadian imports are a generator in ReEDS and are not in them.

Bottom panel, only the ISO's zones that built batteries that year: bars are battery net output
(discharge - charge) as a share of power capacity, and the line is the reserve-margin price, both
weighted by the MW each zone built - the zones and weights behind the dots. The bars are the output
of all batteries in those zones, not of the new units alone, which ReEDS doesn't dispatch
separately. A day's credit is close to the
price-weighted mean of its bars (exact for a single zone); the label gives the exact value from
stressday_cc. Each day is eight 3-hour blocks, in Central Standard Time (ReEDS model time).

Also writes dispatch_corr_<scenario>.csv: by ISO, the median over the days drawn of the within-day
Spearman correlation of the fleet's net output with net load, net load less net imports, and the price drawn.
"""
import os, sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

run, days_csv, scen_csv, scen, out, isos = sys.argv[1:7]
YEARS = list(range(2028, 2051, 2))  # every model year from the first market year (report_switches.battery_start_year is 2027)
MINW = 0.01
BAR, PRICE, CHARGE, AFTER, IMPORTS = '#2a9d8f', '#222222', '#e0a030', '#b5382a', '#3b6fb6'

o = os.path.join(run, 'outputs')
ng = pd.read_csv(os.path.join(o, 'gen_h_stress.csv'), names=['i', 'r', 'h', 't', 'mw'], header=0)
vre = ng[ng.i.str.lower().str.startswith(('upv', 'distpv', 'wind', 'csp'))]
ng = ng[ng.i.str.lower().str.startswith('battery')]
ph = pd.read_csv(os.path.join(o, 'reqt_price.csv'), names=['req', 'na', 'r', 'h', 't', 'price'], header=0)
ph = ph.loc[ph.req == 'res_marg', ['r', 'h', 't', 'price']]
cap = pd.read_csv(os.path.join(o, 'cap_ivrt.csv'), names=['i', 'v', 'r', 't', 'cap'], header=0)
cap = cap[cap.i.str.lower().str.startswith('battery')]
vn = pd.read_csv(os.path.join(run, 'outputs', 'valnew.csv'), names=['metric', 'i', 'r', 't', 'v'], header=0)
vn = vn[vn.i.str.lower().str.startswith('battery')]
mw = vn[vn.metric == 'MW'].groupby(['r', 't']).v.sum()
hier = pd.read_csv(os.path.join(run, 'inputs_case', 'hierarchy.csv'))
hier = hier.rename(columns={hier.columns[0]: 'r'}).set_index('r')['transreg']
# ISO-wide GW by block: net load (load, which includes the planning reserve margin in stress periods,
# less dispatched wind and solar), the whole battery fleet's net output, and net imports
load = pd.read_csv(os.path.join(o, 'load_stress.csv'), names=['r', 'h', 't', 'mw'], header=0)
imp = pd.read_csv(os.path.join(o, 'net_import_h_stress.csv'), names=['r', 'h', 't', 'mw'], header=0)
gw = lambda d: d.assign(iso=d.r.map(hier)).groupby(['iso', 't', 'h']).mw.sum() / 1000
sys_gw = pd.DataFrame({'load': gw(load), 'vre': gw(vre), 'bat': gw(ng), 'imp': gw(imp)}).fillna(0)
sys_gw['net'] = sys_gw.load - sys_gw.vre
corr = []
ann = ph.groupby(['r', 't']).price.sum()
days = pd.read_csv(days_csv)
days = days[(days.scenario == scen) & (days.weight >= MINW)]
sc = pd.read_csv(scen_csv)
sc = sc[sc.scenario == scen].set_index(['transreg', 'year'])

# net output per MW of all of a zone's batteries, which stands in for its new batteries' since all
# after the initial fleet share one vintage (see stressday_cc.py)
ng = ng.merge(cap.groupby(['r', 't']).cap.sum().reset_index(), on=['r', 't'])
ng['share'] = ng.mw / ng.cap

for iso in isos.split(','):
    rows = [t for t in YEARS if ((days.transreg == iso) & (days.year == t)).any()]
    fig = plt.figure(figsize=(12, 3.5 * len(rows) + 1.0))
    outer = fig.add_gridspec(len(rows), 1, hspace=0.42, left=0.075, right=0.925,
                             top=1 - 1.35 / (3.5 * len(rows) + 1.0), bottom=0.35 / (3.5 * len(rows) + 1.0))
    for k_row, t in enumerate(rows):
        inner = outer[k_row].subgridspec(2, 1, hspace=0.08, height_ratios=[1.15, 1])
        axn = fig.add_subplot(inner[0]); ax = fig.add_subplot(inner[1], sharex=axn)
        z = [r for r in hier.index[hier == iso] if mw.get((r, t), 0) > 0 and ann.get((r, t), 0) > 0]
        w = mw.loc[[(r, t) for r in z]].droplevel('t')
        dd = days[(days.transreg == iso) & (days.year == t)].sort_values('date')
        x0, ticks, ticklabels, prices = 0, [], [], []
        for _, day in dd.iterrows():
            hs = [f'{day.day}h{k:03d}' for k in range(3, 25, 3)]
            sh = (ng[(ng.t == t) & ng.h.isin(hs) & ng.r.isin(z)]
                  .assign(wt=lambda x: x.r.map(w)).assign(v=lambda x: x.share * x.wt)
                  .groupby('h').v.sum().reindex(hs, fill_value=0) / w.sum())
            pr = (ph[(ph.t == t) & ph.h.isin(hs) & ph.r.isin(z)]
                  .assign(v=lambda x: x.price * x.r.map(w)).groupby('h').v.sum()
                  .reindex(hs, fill_value=0) / w.sum() / 1000)
            xs = x0 + np.arange(8)
            ax.bar(xs, sh.values, width=0.8, color=BAR, zorder=2)
            prices.append((xs, pr.values))
            q = sys_gw.loc[(iso, t)].reindex(hs)
            n, a = q.net.values, (q.net - q.bat).values
            axn.fill_between(xs, a, n, where=n >= a, interpolate=True, color=BAR, alpha=0.45, lw=0)
            axn.fill_between(xs, a, n, where=n <= a, interpolate=True, color=CHARGE, alpha=0.45, lw=0)
            axn.plot(xs, n, color=PRICE, lw=1.6, zorder=3)
            axn.plot(xs, a, color=AFTER, lw=1.6, ls='--', zorder=3)
            axn.plot(xs, (q.net - q.imp).values, color=IMPORTS, lw=1.3, ls=':', zorder=3)
            corr.append({'iso': iso, 'net_load': q.bat.corr(q.net, method='spearman'),
                         'net_load_less_imports': q.bat.corr(q.net - q.imp, method='spearman'),
                         'price': q.bat.corr(pr, method='spearman')})
            axn.text(x0 + 3.5, 1.03,  f'{day.date}\ncredit {day.credit:.2f} | {day.weight:.0%} of year',
                    ha='center', va='bottom', fontsize=7, color='#444', transform=axn.get_xaxis_transform())
            ticks += [x0, x0 + 4]; ticklabels += ['0', '12']
            if x0:
                for q_ax in (axn, ax): q_ax.axvline(x0 - 1, color='#bbb', lw=0.8)
            x0 += 10
        ax.axhline(0, color='#888', lw=0.8)
        ax.set_ylim(-1.15, 1.15); ax.set_xlim(-1, x0 - 1)
        ax.set_xticks(ticks); ax.set_xticklabels(ticklabels, fontsize=7)
        ax.set_ylabel('net output /\nMW', fontsize=8, color=BAR); ax.tick_params(axis='y', labelsize=7, colors=BAR)
        ax2 = ax.twinx()
        pmax = max(p.max() for _, p in prices) or 1
        for xs, p in prices:
            ax2.plot(xs, p, color=PRICE, lw=1.4, marker='o', ms=3, zorder=3)
        ax2.set_ylim(-1.15 * pmax, 1.15 * pmax)  # zero lines up with the bars' zero
        ax2.set_yticks([0, float(f'{pmax:.2g}')])
        ax2.set_ylabel('price\n($/kW-yr per block)', fontsize=8, color=PRICE); ax2.tick_params(axis='y', labelsize=7)
        cc, pen = sc.loc[(iso, t), 'capacity_credit'], sc.loc[(iso, t), 'penetration'] * 1.12
        axn.set_ylabel('GW', fontsize=8); axn.tick_params(axis='y', labelsize=7)
        axn.tick_params(axis='x', labelbottom=False, length=0); axn.margins(y=0.08)
        axn.grid(axis='y', color='#e3e3e3', lw=0.6); axn.set_axisbelow(True)
        axn.set_title(f'{t}: annual credit {cc:.2f}, batteries {pen:.1%} of peak', loc='left', fontsize=10, pad=24)
    dur = scen.split('_')[-1].replace('h', '-hour')
    H = fig.get_size_inches()[1]
    fig.text(0.01, 1 - 0.12 / H, f'{iso}, {dur} run, stress days: ISO net load before and after batteries (top); '
             f'battery net output and price in zones that built that year (bottom)', ha='left', va='top', fontsize=11)
    handles = [Line2D([], [], color=PRICE, lw=1.6, label='net load (load less wind and solar)'),
               Line2D([], [], color=AFTER, lw=1.6, ls='--', label='net load after batteries'),
               Patch(color=BAR, alpha=0.45, label='fleet discharging'), Patch(color=CHARGE, alpha=0.45, label='fleet charging')]
    handles += [Line2D([], [], color=IMPORTS, lw=1.3, ls=':', label='net load less net imports'),
                Patch(color=BAR, label='battery net output in zones that built (per MW)'),
                Line2D([], [], color=PRICE, lw=1.4, marker='o', ms=3, label='reserve-margin price in zones that built')]
    fig.legend(handles=handles, loc='upper left', bbox_to_anchor=(0.005, 1 - 0.32 / H), ncol=4, fontsize=8, frameon=False)
    fig.savefig(os.path.join(out, f'fig_dispatch_{scen}_{iso}.png'), dpi=150)
    plt.close(fig)
    print('wrote', f'fig_dispatch_{scen}_{iso}.png')
g = pd.DataFrame(corr).groupby('iso', sort=False)
g.median().assign(days=g.size()).to_csv(os.path.join(out, f'dispatch_corr_{scen}.csv'))
