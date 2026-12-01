'''
This file allows reports to be run directly from this python script (without need for the bokeh server and bokehpivot UI).

Easiest process:
1. Update bokehpivot/reeds_scenarios.csv with desired scenario names and paths.
2. If a different report is desired (other than standard_report_reduced), update 'report_path' (below).
3. Run this file. If you haven't updated 'output_dir', you'll find the results in bokehpivot/out.

If you run this file from another location, update 'bokehpivot_dir' below.
'''
import os
import sys
import pandas as pd
import scipy
import shutil
import importlib
import copy
from pdb import set_trace as b
#EDIT: Manually set bokehpivot_dir to another path if this file is in a different location.
bokehpivot_dir = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(1, bokehpivot_dir)
import reeds_bokeh as rb

#EDIT THE FOLLOWING FIELDS
report_path = f'{bokehpivot_dir}/reports/templates/reeds2/value_factor_report.py' #Path to report that is to be run
diff = 'No' #Use 'Yes' if adding differences to a base case, specified below (default base case is first scenario in reeds_scenarios.csv)

data_source = f'{bokehpivot_dir}/reeds_scenarios_valcostfac.csv' #either a scenarios.csv file or ReEDS run directory (or directories separated by pipe symbols). Edit this file with your valcostfac run names/paths.
base = pd.read_csv(data_source)['name'][0] #Name of base case for when diff='Yes'. Defaults to first case in reeds_scenarios.csv.
output_dir = f'{bokehpivot_dir}/out/reeds_report' #This is the directory that will be created to contain the report. If it already exists, the existing directory will be archived with a date.
data_type = 'ReEDS 2.0'
scenario_filter = 'all' #'all' or string of comma-separated names.
html_num = 'one' #'one' or 'multiple'. 'one' will create one html file with all sections, and 'multiple' will create a separate html file for each section
report_format = 'html,excel' #'html', 'excel', or 'csv', or any combination separated by commas
auto_open = 'Yes' #'Yes' or 'No'. Automatically open the resulting report excel and html files when they are created.

#DON'T EDIT THIS SECTION
report_dir = os.path.dirname(report_path)
sys.path.insert(1, report_dir)
report_name = os.path.basename(report_path)[:-3]
report = importlib.import_module(report_name)
#Comment these two lines if the bokehpivot report is already made and you just want to run the custom post-processing below.
rb.reeds_static(data_type, data_source, scenario_filter, diff, base, report.static_presets, report_path, report_format, html_num, output_dir, auto_open)
#Copy this script and everything downstream of it that carries settings or figure code, so the
#configuration and plotting behind a given report stay recorded alongside the report itself.
shutil.copy2(os.path.realpath(__file__), output_dir)
for fname in ['report_switches.py', 'plcoe_pitch.py', 'reeds_vs_rev.py', 'lvoe_vs_lcoe.py',
              'spatial_value.py', 'valcostfac_report.py', 'battery_report.py']:
    shutil.copy2(f'{bokehpivot_dir}/{fname}', output_dir)

#CUSTOM POSTPROCESSING
#Any post-processing of the excel data that was produced. you can read excel data into dataframes by importing pandas and using pandas.read_excel()

#USER SWITCHES
#Edit these in report_switches.py, which plcoe_pitch.py, reeds_vs_rev.py and lvoe_vs_lcoe.py import
#as well so the figures and the data they plot cannot drift apart.
from report_switches import (
    dollar_year, lcoe_base_dollar_year, first_year, share_basis, gen_frac_max, vcf_min,
    stor_report_techs, storage_techs, metrics_subreg,
)

out_txt = f'{output_dir}/out.txt'
with open(out_txt, 'w') as f:
    print("Results:", file=f)

print('Set up dollar year conversions')
#bokehpivot inflates every $ result from ReEDS' native 2004$ into DEFAULT_DOLLAR_YEAR (defaults.py),
#so that is the dollar year of everything read from report.xlsx. LCOE_base.csv is in 2022$ and the
#PTC below is quoted in 2004$, so all three arrive on different bases and are converted to
#dollar_year here. Without this, lcoe_adder and the other differences between a report value and
#LCOE base would subtract one dollar year from another.
from defaults import DEFAULT_DOLLAR_YEAR
df_deflator = pd.read_csv(f'{bokehpivot_dir}/../../inputs/financials/deflator.csv', index_col='*Dollar.Year')['Deflator']
def usd_mult(from_year, to_year=dollar_year):
    """Multiplier converting from_year dollars into to_year dollars."""
    return df_deflator.loc[from_year] / df_deflator.loc[to_year]
report_usd_mult = usd_mult(DEFAULT_DOLLAR_YEAR) #Applied to each $ column read from report.xlsx.
lcoe_base_usd_mult = usd_mult(lcoe_base_dollar_year) #LCOE_base.csv is in 2022$ (2024 ATB).
usd_label = f'{dollar_year}$/MWh' #Axis label suffix for the $/MWh plots.
print(f'  report.xlsx is in {DEFAULT_DOLLAR_YEAR}$; converting to {dollar_year}$ by {report_usd_mult:.6f}')

print('Read in custom files')
df_lcoe_base = pd.read_csv(f'{bokehpivot_dir}/LCOE_base.csv')
df_forcetech_map = pd.read_csv(f'{bokehpivot_dir}/forcetech_map.csv')
df_core = pd.read_csv(f'{bokehpivot_dir}/core_tech_scen.csv')

print('Read in value factors')
df = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf')
df = df.rename(columns={'vf_num': 'value_factor'})
df = df[df['tech'].isin(df_forcetech_map['tech'])].copy()
df = df[df['year']>=df['scenario'].map(first_year)].copy() #First year of results for each scenario (report_switches.first_year).

print('Merge with vf components')
df_vf_energy = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_energy').rename(columns={'vf_load_num':'vf_energy'})
df = df.merge(df_vf_energy, on=['scenario','tech','year'], how='left')
df_vf_resmarg = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_resmarg').rename(columns={'vf_resmarg_num':'vf_resmarg'})
df = df.merge(df_vf_resmarg, on=['scenario','tech','year'], how='left')
df_vf_resmarg_permw = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_resmarg_permw')
df = df.merge(df_vf_resmarg_permw, on=['scenario','tech','year'], how='left')
df_vf_spatial = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_spatial')
df = df.merge(df_vf_spatial, on=['scenario','tech','year'], how='left')
df_vf_temporal = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_temporal').rename(columns={'vf_temporal_num':'vf_temporal'})
df = df.merge(df_vf_temporal, on=['scenario','tech','year'], how='left')
df_vf_permw = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_permw').rename(columns={'vf_permw_num':'value_factor_perkw'})
df = df.merge(df_vf_permw, on=['scenario','tech','year'], how='left')
#Interaction is the residual, so value factor = spatial * temporal * interaction exactly. Value factor,
#temporal and spatial are national ratios of sums, which makes interaction one too: (value at local
#prices / value at system prices) over (the tech's MWh at local / national load-weighted prices). The
#'vf_interaction' sheet, an MWh-weighted mean of zonal ratios of ratios, does not multiply back.
df['vf_interaction'] = df['value_factor'] / (df['vf_spatial'] * df['vf_temporal'])
df['vf_temporal_local'] = df['vf_temporal'] * df['vf_interaction']
df['vf_spatial_simultaneous'] = df['vf_spatial'] * df['vf_interaction']

print('Merge with benchmark price and calculate LVOE')
df_bench = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='bench_price')
df_bench = df_bench.rename(columns={'val_tot':'benchmark_price'})
df_bench['benchmark_price'] = df_bench['benchmark_price'] * report_usd_mult
df = df.merge(df_bench, on=['scenario','year'], how='left')
df['lvoe'] = df['value_factor'] * df['benchmark_price']
#Per-kW benchmark: benchmark value per MW of reserve-margin requirement, in $/kW-yr.
df_bench_permw = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='bench_price_permw')
df_bench_permw = df_bench_permw.rename(columns={'val_tot':'benchmark_price_perkw'})
df_bench_permw['benchmark_price_perkw'] = df_bench_permw['benchmark_price_perkw'] * report_usd_mult / 1000
df = df.merge(df_bench_permw, on=['scenario','year'], how='left')
df['lvoe_perkw'] = df['value_factor_perkw'] * df['benchmark_price_perkw']

print('Merge with LVOE components')
df_lvoe_energy = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='lvoe_energy').rename(columns={'val_load':'lvoe_energy'})
df_lvoe_energy['lvoe_energy'] = df_lvoe_energy['lvoe_energy'] * report_usd_mult
df = df.merge(df_lvoe_energy, on=['scenario','tech','year'], how='left')
df_lvoe_resmarg = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='lvoe_resmarg').rename(columns={'val_resmarg':'lvoe_resmarg'})
df_lvoe_resmarg['lvoe_resmarg'] = df_lvoe_resmarg['lvoe_resmarg'] * report_usd_mult
df = df.merge(df_lvoe_resmarg, on=['scenario','tech','year'], how='left')
df['vf_comp_energy'] = df['lvoe_energy'] / df['benchmark_price']
df['vf_comp_resmarg'] = df['lvoe_resmarg'] / df['benchmark_price']

print('Merge with LCOE_base')
#LCOE_base.csv (in 2022$/MWh) uses default ATB Moderate 2024 techs: Tech 1 class 4 land-based wind, Fixed-bottom class 3 offshore wind, class 5 utility PV, 2-on-1 f-frame  gas-cc, large nuclear, and coal-new. LCOE for gas and coal were calculated, as they aren't in the ATB. Gas prices were taken from ng_AEO_2023_reference.csv and ng_demand_AEO_2023_reference.csv (weighted average), and coal was taken from coal_AEO_2023_reference.csv (all in 2022$)
df_lcoe_base['lcoe_base'] = df_lcoe_base['lcoe_base'] * lcoe_base_usd_mult #Converted to dollar_year from 2022$ (2024 ATB)
df = df.merge(df_lcoe_base, on=['tech','year'], how='left')
df['lcoe_base_orig'] = df['lcoe_base']
#If "_IRA" is in the scenario name, subtract the PTC from LCOE
ptc = 11.36 / df_deflator.loc[dollar_year] #11.36 2004$/MWh (taken from ReEDS run ptc_value_scaled), converted to dollar_year.
#If "_IRA" is in the scenario name, subtract the ptc from lcoe
df.loc[df['scenario'].str.contains('_IRA'), 'lcoe_base'] = df['lcoe_base'] - ptc

print('Add cost multipliers')
df_scens = pd.read_csv(data_source)
for i, scen in df_scens.iterrows():
    sw = pd.read_csv(f'{scen["path"]}/inputs_case/switches.csv', index_col=0).iloc[:,0]
    if sw['ForceMandate']=='1':
        df_scens.loc[i,'forcetech'] = sw['ForceTech']
        df_scens.loc[i,'y0'] = int(sw['ForceStartYear'])
        df_scens.loc[i,'y1'] = int(sw['endyear'])
        df_scens.loc[i,'m0'] = float(sw['ForceStartLevel'])
        df_scens.loc[i,'m1'] = float(sw['ForceEndLevel'])
df_force = df_scens.merge(df_forcetech_map, on='forcetech', how='left')
df_force = df_force.rename(columns={'name':'scenario'})[['tech','scenario','y0','y1','m0','m1']].copy()
df_force['frc'] = 1
df = df.merge(df_force, on=['tech','scenario'], how='left')
df['force_mult'] = 1.0 #Initialized to 1.
mult_cond = (df['y0']<=df['year'])&(df['y1']>=df['year'])
df.loc[mult_cond, 'force_mult'] = df['m0'] + (df['year']-df['y0'])*(df['m1']-df['m0'])/(df['y1']-df['y0'])
df = df.drop(columns=['y0','y1','m0','m1']).copy()
df['frc'] = df['frc'].fillna(0)
df['lcoe_base'] = df['lcoe_base'] * df['force_mult']

print('Add core tech-scenario combinations')
df_core['core'] = 1
df = df.merge(df_core, on=['tech','scenario'], how='left')
df['core'] = df['core'].fillna(0)

print('Calculate metrics')
df['value_cost_factor'] = df['lcoe_base'] / df['benchmark_price']
df['cost_value_factor'] = 1 / df['value_cost_factor']
df['cost_factor'] = df['lvoe'] / df['lcoe_base'] #Here we assume lcoe = lvoe, which is true on the margin.
df['lcoe_adder'] = (df['lvoe'] - df['lcoe_base']) / df['force_mult'] #Here we unadjust by force_mult to get the real adder.
df['integration_cost'] = df['benchmark_price'] - df['lvoe']
df['relative_cost'] = df['lvoe'] / df['force_mult'] - df['benchmark_price']
df['relative_cost_ratio'] = (df['lvoe'] / df['force_mult']) / df['benchmark_price']
df['net_cost'] = df['relative_cost'] + df['integration_cost']
df['BCR'] = df['lvoe'] / (df['lvoe'] / df['force_mult'])
df['value_cost_adder'] = df['lcoe_adder'] + df['integration_cost']
#Per-kW cost and value-cost factors, for storage only: its LCOE_base.csv entry is a four-hour battery
#cycling once a day, so a capacity factor of 4/24 converts it to $/kW-yr. The other techs have no
#per-kW base cost.
stor_base_cf = 4/24
df.loc[df['tech'].isin(stor_report_techs), 'lcoe_base_perkw'] = df['lcoe_base'] * stor_base_cf * 8760 / 1000
df['cost_factor_perkw'] = df['lvoe_perkw'] / df['lcoe_base_perkw']
df['value_cost_factor_perkw'] = df['lcoe_base_perkw'] / df['benchmark_price_perkw']

print('Merge with generation')
df_gen = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='gen')
df_gen = df_gen.rename(columns={'Generation (TWh)': 'gen_twh'})
df_gen = df_gen[['scenario','tech','year','gen_twh']].copy()
df = df.merge(df_gen, on=['scenario','tech','year'], how='left')

print('Override gen_twh for storage using discharge')
#The 'gen' sheet reports storage as net generation (negative round-trip losses), so storage
#gen_twh is overridden with gross discharge.
df_dis = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='stor_discharge')
df_dis = df_dis.rename(columns={'TWh': 'discharge_twh'})[['scenario','tech','year','discharge_twh']]
df = df.merge(df_dis, on=['scenario','tech','year'], how='left')
stor_cond = df['tech'].isin(stor_report_techs)
df.loc[stor_cond, 'gen_twh'] = df.loc[stor_cond, 'discharge_twh']
df = df.drop(columns=['discharge_twh'])

print('Calculate market share on both load and total-generation bases')
#Load basis comes from the gen_frac sheet (generation / load; already gross discharge for storage
#since that sheet is built from gen_ivrt).
df_gen_frac = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='gen_frac')
df_gen_frac = df_gen_frac.rename(columns={'Gen Frac of Load': 'gen_frac_load'})
df_gen_frac = df_gen_frac[['scenario','tech','year','gen_frac_load']].copy()
df = df.merge(df_gen_frac, on=['scenario','tech','year'], how='left')
#Generation basis divides gen_twh (discharge for storage) by total generation excluding storage.
df_totgen = df_gen[~df_gen['tech'].isin(storage_techs)].groupby(
    ['scenario','year'], as_index=False)['gen_twh'].sum().rename(columns={'gen_twh':'total_gen_twh'})
df = df.merge(df_totgen, on=['scenario','year'], how='left')
df['gen_frac_gen'] = df['gen_twh'] / df['total_gen_twh']
df = df.drop(columns=['total_gen_twh'])
df['gen_frac'] = df[f'gen_frac_{share_basis}']

print('output valcostfac.csv')
df.to_csv(f'{output_dir}/valcostfac.csv', index=False)

print('Make plots and line fits')
import plotly.express as px #I needed to run "pip install plotly statsmodels"
os.makedirs(f'{output_dir}/plots')

print('Restrict to just those scenarios with "frc" == 1 or other specified scenario-tech combinations')
plot_cond = (
    (df['frc']==1) |
    ((df['tech'].isin(['UPV','Onshore Wind'])) & (df['scenario'].isin(['ref','ref_IRA','tax']))) |
    ((df['tech']=='Gas-CC') & (df['scenario'].isin(['upv','onswind','ref','ref_IRA','tax']))) |
    ((df['tech']=='Gas-CC-CCS') & (df['scenario'].isin(['tax'])))
)
df_plot = df[plot_cond].copy()
df_plot['tech scenario'] = df_plot['tech'] + ' ' + df_plot['scenario']
plots = [
    {'x':'gen_frac','y':'value_factor'},
    {'x':'gen_frac','y':'value_cost_factor'},
    {'x':'gen_frac','y':'cost_value_factor'},
    {'x':'gen_frac','y':'cost_factor'},
    {'x':'gen_frac','y':'value_factor_perkw'},
    {'x':'gen_frac','y':'cost_factor_perkw'},
    {'x':'gen_frac','y':'value_cost_factor_perkw'},
    {'x':'gen_frac','y':'vf_energy'},
    {'x':'gen_frac','y':'vf_resmarg'},
    {'x':'gen_frac','y':'vf_resmarg_permw'},
    {'x':'gen_frac','y':'vf_comp_energy'},
    {'x':'gen_frac','y':'vf_comp_resmarg'},
    {'x':'gen_frac','y':'vf_temporal'},
    {'x':'gen_frac','y':'vf_spatial'},
    {'x':'gen_frac','y':'vf_interaction'},
    {'x':'gen_frac','y':'vf_temporal_local'},
    {'x':'gen_frac','y':'vf_spatial_simultaneous'},
    {'x':'gen_twh','y':'lcoe_adder'},
    {'x':'gen_frac','y':'value_cost_adder'},
    {'x':'gen_frac','y':'integration_cost'},
    {'x':'gen_frac','y':'relative_cost'},
    {'x':'gen_frac','y':'relative_cost_ratio'},
    {'x':'gen_frac','y':'net_cost'},
    {'x':'gen_frac','y':'BCR'},
]

#Axis labels carrying units. Everything not listed here is a dimensionless factor or ratio and keeps
#its bare column name. The $/MWh entries are all differences or sums involving both report values and
#LCOE base, which is why they are only meaningful now that both are on the dollar_year basis.
axis_labels = {
    'gen_twh': 'gen_twh (TWh)',
    'lcoe_adder': f'lcoe_adder ({usd_label})',
    'value_cost_adder': f'value_cost_adder ({usd_label})',
    'integration_cost': f'integration_cost ({usd_label})',
    'relative_cost': f'relative_cost ({usd_label})',
    'net_cost': f'net_cost ({usd_label})',
}

print('Add an upper limit on gen_frac and add intermediary "lim" plots, if desired') #We probably should also have a lower limit for value factors
df_plot_lim = df_plot[(df_plot['gen_frac'] <= gen_frac_max)].copy()
plots_lim = copy.deepcopy(plots)
for p in plots_lim:
    p['lim'] = 'yes'

print('Limit further to just the core tech-scenario combinations')
df_plot_core = df_plot_lim[df_plot_lim['core']==1].copy()
conv_techs = ['Gas-CC','Gas-CC-CCS','Nuclear','Coal']
re_techs = ['Onshore Wind','Offshore Wind','Geothermal','UPV']
stor_techs = ['Battery'] #Storage value declines with penetration like RE, so use the same intercept normalization.

print('Add cost_factor_adj') #For conv_techs this is equal to cost_factor divided by average cost_factor. For re_techs and stor_techs, this is equal to cost_factor divided by the intercept of the ols line fit.
for tech in df_plot_core['tech'].unique():
    df_tech = df_plot_core[df_plot_core['tech']==tech].copy()
    if tech in conv_techs:
        scale = df_tech['cost_factor'].mean()
    elif tech in re_techs + stor_techs:
        #Get the intercept of the ols line fit
        lg = scipy.stats.linregress(df_tech['gen_frac'], df_tech['cost_factor'])
        scale = lg.intercept
    else:
        raise ValueError(f'tech {tech} is not in conv_techs, re_techs, or stor_techs, so cost_factor_adj cannot be calculated.')
    df_plot_core.loc[df_plot_core['tech']==tech, 'cost_factor_adj'] = df_plot_core['cost_factor'] / scale
    df_plot_core.loc[df_plot_core['tech']==tech, 'lcoe_base_adj'] = df_plot_core['lcoe_base'] * scale
    df_plot_core.loc[df_plot_core['tech']==tech, 'lcoe_base_orig_adj'] = df_plot_core['lcoe_base_orig'] * scale

print('Recalculate VCF')
df_plot_core['value_cost_factor_adj'] = df_plot_core['value_factor'] / df_plot_core['cost_factor_adj']
#Find average VCF for all conv_techs, and use that to scale the VCF for all techs
VCF_adj = df_plot_core[df_plot_core['tech'].isin(conv_techs)]['value_cost_factor_adj'].mean()
if pd.isna(VCF_adj):
    print('WARNING: no conv_techs core runs present, so VCF_adj is NaN')
df_plot_core['value_cost_factor_adj2'] = df_plot_core['value_cost_factor_adj'] / VCF_adj
#Apply minimum vcf to df_plot_core, if desired. Use ~(< vcf_min) rather than (>= vcf_min) so that NaN value_cost_factor_adj2 rows are retained rather than silently dropped.
df_plot_core = df_plot_core[~(df_plot_core['value_cost_factor_adj2'] < vcf_min)].copy()
with open(out_txt, 'a') as f:
    print(f'VCF_adj: {VCF_adj}', file=f)

print('Find average VF for all conv_techs, and use that to scale the VF for all techs (old method)')
VF_adj = df_plot_core[df_plot_core['tech'].isin(conv_techs)]['value_factor'].mean()
df_plot_core['value_factor_adj_old'] = df_plot_core['value_factor'] / VF_adj
with open(out_txt, 'a') as f:
    print(f'VF_adj (old): {VF_adj}', file=f)

print('output valcostfac_core.csv')
df_plot_core.to_csv(f'{output_dir}/valcostfac_core.csv', index=False)
plots_core = [
    {'x':'gen_frac','y':'value_factor', 'core': 'yes'},
    {'x':'gen_frac','y':'value_factor_adj_old', 'core': 'yes'},
    {'x':'gen_frac','y':'cost_factor', 'core': 'yes'},
    {'x':'gen_frac','y':'cost_factor_adj', 'core': 'yes'},
    {'x':'gen_frac','y':'value_cost_factor', 'core': 'yes'},
    {'x':'gen_frac','y':'value_cost_factor_adj', 'core': 'yes'},
    {'x':'gen_frac','y':'value_cost_factor_adj2', 'core': 'yes'},
]

print('Include plots_lim for all plots with gen_frac <= gen_frac_max')
for plot in plots + plots_core:
    if 'lim' in plot:
        df_plt = df_plot_lim
        lim_str = f'_ms-{gen_frac_max}'
    elif 'core' in plot:
        df_plt = df_plot_core
        lim_str = f'_core'
    else:
        df_plt = df_plot
        lim_str = ''
    df_plt = df_plt[df_plt[plot['y']].notna()] #Per-kW cost factors exist for storage only.
    if df_plt.empty:
        print(f'Skipping plot {plot["y"]}-vs-{plot["x"]}{lim_str}: no non-NaN data.')
        continue
    fig = px.scatter(df_plt, x=plot['x'], y=plot['y'], color='tech scenario',
        hover_data=['tech scenario', 'year', 'gen_frac', plot['y']], trendline='ols',
        labels=axis_labels, template='plotly_white', width=950, height=630)
    # fig.update_xaxes(range=[0, 1.005])
    # fig.update_yaxes(range=[0, 1.205])
    fig.update_layout(font=dict(size=13))
    fig.update_traces(mode='lines+markers', marker=dict(size=10), selector=dict(mode='markers'))
    fig.update_traces(line=dict(dash='dash', width=2), selector=dict(mode='lines'))
    fig.write_html(f'{output_dir}/plots/{plot["y"]}-vs-{plot["x"]}{lim_str}.html')

print('Read in vf_full for transreg and interconnect calcs') #Eventually I should use vf_full for everything I think
df_full = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name='vf_full')
df_full = df_full[df_full['tech'].isin(df_forcetech_map['tech'].tolist() + ['benchmark'])].copy()
df_full = df_full[df_full['year']>=df_full['scenario'].map(first_year)].copy() #First year of results for each scenario (report_switches.first_year).
df_full['val_tot'] = df_full['val_tot'] * report_usd_mult #Into dollar_year, so vcf below is comparable to lcoe_base.
subregs = ['transreg','interconnect']
dfs_subreg = {}
for subreg in subregs:
    df_sub = df_full.groupby(['tech','scenario','year',subreg], as_index=False)[['mwh','val_tot']].sum()
    df_sub['lvoe'] = df_sub['val_tot'] / df_sub['mwh']
    df_sub_bench = df_sub[df_sub['tech']=='benchmark'].copy().drop(columns=['tech']).rename(columns={'lvoe':'lvoe_bench','mwh':'mwh_bench','val_tot':'val_tot_bench'})
    df_sub = df_sub[df_sub['tech']!='benchmark'].copy()
    #Restrict to only core tech-scenario combinations
    df_sub = df_sub.merge(df_core[['tech','scenario']], on=['tech','scenario'], how='inner')
    df_sub = df_sub.merge(df_sub_bench, on=['scenario','year',subreg], how='left')
    df_sub['vf'] = df_sub['lvoe'] / df_sub['lvoe_bench']
    df_gen_sub = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name=f'gen_{subreg}')
    df_sub = df_sub.merge(df_gen_sub, on=['scenario','tech','year',subreg], how='left')
    #Use gross discharge rather than (negative) net generation for storage
    df_dis_sub = pd.read_excel(f'{output_dir}/report.xlsx', sheet_name=f'stor_discharge_{subreg}')
    df_dis_sub = df_dis_sub.rename(columns={'TWh': 'discharge_twh'})[['scenario','tech','year',subreg,'discharge_twh']]
    df_sub = df_sub.merge(df_dis_sub, on=['scenario','tech','year',subreg], how='left')
    stor_cond_sub = df_sub['tech'].isin(stor_report_techs)
    df_sub.loc[stor_cond_sub, 'Generation (TWh)'] = df_sub.loc[stor_cond_sub, 'discharge_twh']
    df_sub = df_sub.drop(columns=['discharge_twh'])
    #Market share on both bases, with gen_frac set by share_basis (same convention as national)
    df_totgen_sub = df_gen_sub[~df_gen_sub['tech'].isin(storage_techs)].groupby(
        ['scenario','year',subreg], as_index=False)['Generation (TWh)'].sum().rename(columns={'Generation (TWh)':'total_gen_twh'})
    df_sub = df_sub.merge(df_totgen_sub, on=['scenario','year',subreg], how='left')
    df_sub['gen_frac_load'] = df_sub['Generation (TWh)']*1e6 / df_sub['mwh_bench']
    df_sub['gen_frac_gen'] = df_sub['Generation (TWh)'] / df_sub['total_gen_twh']
    df_sub = df_sub.drop(columns=['total_gen_twh'])
    df_sub['gen_frac'] = df_sub[f'gen_frac_{share_basis}']
    #Merge in lcoe_base and use to calculate vcf.
    df_sub = df_sub.merge(df[['scenario','tech','year','lcoe_base']], on=['scenario','tech','year'], how='left')
    df_sub['vcf'] = df_sub['lcoe_base'] / df_sub['lvoe_bench']
    dfs_subreg[subreg] = df_sub.copy()

print('Make subregion plots')
for subreg in subregs:
    df_sub = dfs_subreg[subreg]
    for scenario in df_sub['scenario'].unique():
        df_plt = df_sub[df_sub['scenario']==scenario]
        for metric in metrics_subreg:
            fig = px.scatter(df_plt, x='gen_frac', y=metric, color=subreg,
                hover_data=[subreg, 'year', 'gen_frac', metric], trendline='ols',
                template='plotly_white', width=950, height=630)
            fig.update_layout(font=dict(size=13))
            fig.update_traces(mode='lines+markers', marker=dict(size=10), selector=dict(mode='markers'))
            fig.update_traces(line=dict(dash='dash', width=2), selector=dict(mode='lines'))
            fig.write_html(f'{output_dir}/plots/{metric}-vs-gen_frac_{subreg}_{scenario}.html')

print('Make PLCOE pitch figures')
#Writes plcoe_pitch_cost-value-factor.png, plcoe_pitch_value-cost-factor.png, and plcoe_pitch_df.csv
#into output_dir. plcoe_pitch.py can also be run standalone against an existing valcostfac_core.csv.
import plcoe_pitch
plcoe_pitch.make_figs(f'{output_dir}/valcostfac_core.csv')

print('Make ReEDS vs reV supply curve figure')
#Writes reeds_vs_rev.png and reeds_vs_rev.csv into output_dir.
import reeds_vs_rev
try:
    reeds_vs_rev.make_figs(f'{output_dir}/valcostfac_core.csv', scenarios_path=data_source)
except Exception as e:
    msg = f'WARNING: reeds_vs_rev figure skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)

print('Make LVOE vs LCOE figure')
#Writes lvoe_vs_lcoe.png and lvoe_vs_lcoe.csv into output_dir, checking the assumption that marginal
#LCOE equals weighted-average LVOE. Like reeds_vs_rev this reaches into each tech's run directory
#rather than reading report.xlsx - here for outputs/lcoe.csv, cap_avail.csv and cap_new_bin_out.csv -
#so it is guarded the same way and cannot discard a finished report.
import lvoe_vs_lcoe
try:
    lvoe_vs_lcoe.make_figs(f'{output_dir}/valcostfac_core.csv', scenarios_path=data_source)
except Exception as e:
    msg = f'WARNING: lvoe_vs_lcoe figure skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)

print('Make spatial value figures')
#Writes spatial_value_map_<tech>.png, spatial_value_suppression.png, spatial_value_cost_decomp.png
#and their csvs into output_dir, testing whether local build-out suppresses local value and how much
#of the cost rise that relocation explains. Like reeds_vs_rev and lvoe_vs_lcoe this reaches into each
#tech's run directory - here for outputs/revenue.csv, gen_ivrt_uncurt.csv, valnew.csv, lcoe.csv and
#cap_new_bin_out.csv, plus inputs_case for the zone geometries - so it is guarded the same way and
#cannot discard a finished report.
import spatial_value
try:
    spatial_value.make_figs(f'{output_dir}/valcostfac_core.csv', scenarios_path=data_source)
except Exception as e:
    msg = f'WARNING: spatial_value figures skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)

print('Make the gas supply-curve estimate')
#Writes gas_supply_curve.png and .csv into output_dir: Gas-CC's cost factor re-estimated with the
#national term of the model's default gas supply curve, which these runs switch off (GSw_GasCurve=2).
#Reaches into the gas run for its burn, heat rates and gas scalars, so it is guarded like the others.
#usd_mult converts the run's 2004$ into the report's dollar year, matching how lcoe is converted.
import gas_supply_curve
try:
    gas_run = pd.read_csv(data_source).set_index('name')['path'].get(gas_supply_curve.gas_scenario)
    if gas_run is None:
        print(f'WARNING: no "{gas_supply_curve.gas_scenario}" scenario; gas supply-curve figure skipped.')
    else:
        gas_supply_curve.make_fig(f'{output_dir}/valcostfac_core.csv', gas_run,
                                  usd_mult=usd_mult(2004))
except Exception as e:
    msg = f'WARNING: gas supply-curve figure skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)

print('Build the html report')
#Writes valcostfac_report.html into output_dir: the figures above with the text and tables that
#carry the argument. Runs last because it reads what the other modules wrote - both their pngs, by
#relative filename, and their csvs, from which every number in the page is computed. Guarded like
#the others, and it skips any section whose inputs are missing rather than failing, so a partial
#report still renders if one of the figure modules was skipped.
import valcostfac_report
try:
    valcostfac_report.make_report(f'{output_dir}/valcostfac_core.csv')
except Exception as e:
    msg = f'WARNING: html report skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)
#The storage figures, on their own page beside it. Same inputs and the same guard.
import battery_report
try:
    battery_report.make_report(f'{output_dir}/valcostfac_core.csv')
except Exception as e:
    msg = f'WARNING: battery report skipped ({type(e).__name__}: {e}). Everything else is complete.'
    print(msg)
    with open(out_txt, 'a') as f:
        print(msg, file=f)
