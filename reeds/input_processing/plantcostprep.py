#%% ===========================================================================
### --- IMPORTS ---
### ===========================================================================

import pandas as pd
import numpy as np
import os
import sys
import argparse
import datetime
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))
import reeds
# Time the operation of this script
tic = datetime.datetime.now()

#%% Parse arguments
parser = argparse.ArgumentParser(description="""This file processes plant cost data by tech""")
parser.add_argument("reeds_path", help="ReEDS directory")
parser.add_argument("inputs_case", help="output directory")

args = parser.parse_args()
reeds_path = args.reeds_path
inputs_case = args.inputs_case

# #%% Settings for testing
#reeds_path = os.path.expanduser('~/github2/ReEDS/')
#inputs_case = os.path.join(reeds_path,'runs','v20220421_prmM0_ercot_seq','inputs_case')
#reeds_path = '/Users/apham/Documents/GitHub/ReEDS/ReEDS/'
#inputs_case = '/Users/apham/Documents/GitHub/ReEDS/ReEDS/runs/test_Pacific/inputs_case/'

#%% Set up logger
log = reeds.log.makelog(
    scriptname=__file__,
    logpath=os.path.join(inputs_case,'..','gamslog.txt'),
)
print('Starting plantcostprep.py')

#%% Inputs from switches
sw = reeds.io.get_switches(inputs_case)


#%% ===========================================================================
### --- FUNCTIONS ---
### ===========================================================================

def deflate_func(data,case):
    deflate = dollaryear.loc[dollaryear['Scenario'] == case,'Deflator'].values[0]
    if 'capcost' in data.columns:
        data['capcost'] *= deflate
    if 'capcost_energy' in data.columns:
        data['capcost_energy'] *= deflate
    if 'fom' in data.columns:
        data['fom'] *= deflate
        data['vom'] *= deflate
    if 'fom_energy' in data.columns:
        data['fom_energy'] *= deflate
    return data

def get_capcost_mult(i, years):
    """Capital cost multiplier for tech i, defaulting to 1 for unadjusted techs/years"""
    return (
        capcost_mult
        .reindex(pd.MultiIndex.from_product([[i], years], names=['i','t']))
        .droplevel('i').fillna(1)
    )

#%% ===========================================================================
### --- PROCEDURE ---
### ===========================================================================

dollaryear = pd.concat(
    [pd.read_csv(os.path.join(inputs_case,"dollaryear_plant.csv")),
     pd.read_csv(os.path.join(inputs_case,"dollaryear_consume.csv"))]
)
deflator = pd.read_csv(
    os.path.join(inputs_case,"deflator.csv"),
    header=0, names=['Dollar.Year','Deflator'], index_col='Dollar.Year').squeeze(1)

dollaryear = dollaryear.merge(deflator,on="Dollar.Year",how="left")

#%% Get ILR_ATB from scalars
scalars = reeds.io.get_scalars(inputs_case)

#%%##########################################
#    -- Capital Cost Adjustments --    #
##############################################

# Fractional adjustments to overnight capital costs, specified by tech group
# (a column of tech-subset-table.csv) and year
if sw.GSw_TechCostAdjust == 'none':
    capcost_mult = pd.Series(
        dtype=float, index=pd.MultiIndex.from_arrays([[],[]], names=['i','t']))
else:
    tech_groups = reeds.techs.expand_GAMS_tech_groups(
        reeds.techs.get_tech_subset_table(inputs_case).reset_index()
    )
    cost_adjust = pd.read_csv(os.path.join(inputs_case,'tech_cost_adjustments.csv'))
    cost_adjust['tech_group'] = cost_adjust['tech_group'].str.upper()
    missing_groups = set(cost_adjust.tech_group) - set(tech_groups.tech_group)
    if missing_groups:
        raise ValueError(
            'tech_cost_adjustments groups missing from tech-subset-table.csv: '
            f'{sorted(missing_groups)}')
    capcost_mult = (
        cost_adjust.merge(tech_groups, on='tech_group')
        .set_index(['i','t'])['cost_delta_frac'] + 1
    )
    if capcost_mult.index.duplicated().any():
        raise ValueError(
            'tech_cost_adjustments assigns multiple adjustments to '
            f'{sorted(set(capcost_mult.index[capcost_mult.index.duplicated()]))}')

#%%######################################
#    -- Historical Harmonization --    #
#########################################

# Use the moderate values through GSw_HarmonizeHistorical for advanced/conservative inputs
if int(sw.GSw_HarmonizeHistorical):
    for key in sw.index[sw.index.str.startswith('plantchar_')]:
        plantchar_ref = sw[key].replace('advanced','moderate').replace('conservative','moderate')
        if key == 'plantchar_hydro':
            plantchar_ref = sw[key].replace('low','mid').replace('constant','mid')
        if plantchar_ref == sw[key]:
            continue
        fpath = os.path.join(inputs_case, f'{key}.csv')
        df = pd.read_csv(fpath)
        # Rows are identified by the columns up to and including the year column
        idcols = df.columns[:df.columns.isin(['t','Year']).argmax() + 1].tolist()
        dfref = pd.read_csv(
            os.path.join(reeds_path,'inputs','plant_characteristics',f'{plantchar_ref}.csv'),
            index_col=idcols)
        df = df.set_index(idcols).astype(float)
        df.update(
            dfref.loc[dfref.index.get_level_values(idcols[-1]) <= int(sw.GSw_HarmonizeHistorical)])
        df.to_csv(fpath)

#%%###############
#    -- PV --    #
##################

# Adjust cost data to 2004$
upv = pd.read_csv(os.path.join(inputs_case,'plantchar_upv.csv'))
upv = deflate_func(upv, sw.plantchar_upv).set_index('t')

# Prior to ATB 2020, PV costs are in $/kW_DC
# Starting with ATB 2020 cost inputs, PV costs are in $/kW_AC
# ReEDS uses DC capacity, so divide by inverter loading ratio
if '2019' not in sw.plantchar_upv:
    upv[['capcost','fom','vom']] = upv[['capcost','fom','vom']] / scalars['ilr_utility']

# Broadcast costs to all UPV resource classes
upv_stack = pd.concat(
    {'UPV_{}'.format(c): upv for c in range(1,11)},
    axis=0, names=['i','t']
).reset_index()

#%%########################
#    -- Other Techs --    #
###########################

conv_in = []
conv_techs = ['gas', 'gas_ccs', 'coal', 'coal_ccs', 'biopower', 'nuclear', 'nuclear_smr','fuelcell','h2fuelcell', 'other']
for ct in conv_techs:
    print(f"Loading plantchar_{ct}")
    df = pd.read_csv(os.path.join(inputs_case,f'plantchar_{ct}.csv'))
    df = deflate_func(df, sw[f'plantchar_{ct}'])
    conv_in.append(df)
# combine into one set of "conventional" generators
conv = pd.concat(conv_in).reset_index(drop=True)

ccsflex = pd.read_csv(os.path.join(inputs_case,'plantchar_ccsflex_cost.csv'))
ccsflex = deflate_func(ccsflex, sw.ccsflexscen)

beccs = pd.read_csv(os.path.join(inputs_case,'plantchar_beccs.csv'))
beccs = deflate_func(beccs, sw.plantchar_beccs)

h2combustion = pd.read_csv(os.path.join(inputs_case,'plantchar_h2combustion.csv'))
h2combustion = deflate_func(h2combustion, sw.plantchar_h2combustion)

if sw.upgradescen != 'default':
    upgrade = pd.read_csv(os.path.join(inputs_case,'plantchar_upgrades.csv'))
    upgrade = deflate_func(upgrade, sw.upgradescen)
    upgrade = upgrade.rename(columns={'capcost':'upgradecost'})
    upgrade = upgrade[['i','t','upgradecost']]
    upgrade['upgradecost'] *= 1000
    upgrade['upgradecost'] = upgrade['upgradecost'].round(0).astype(int)

#%%#########################
#    -- Onshore Wind --    #
############################

onswinddata = pd.read_csv(os.path.join(inputs_case,'plantchar_onswind.csv'))
#We will have a 'Turbine' column. For each turbine, we assume 10 classes
onswinddata.columns= ['turbine','t','cf_mult','capcost','fom','vom']
onswinddata['tech'] = 'ONSHORE'
class_bin_num = 10
turb_ls = []
for turb in onswinddata['turbine'].unique():
    turb_ls += [turb]*class_bin_num
df_class_turb = pd.DataFrame({'turbine':turb_ls, 'class':range(1, len(turb_ls) + 1)})
onswinddata = onswinddata.merge(df_class_turb, on='turbine', how='inner')
onswinddata = onswinddata[['tech','class','t','cf_mult','capcost','fom','vom']]
onswinddata = deflate_func(onswinddata, sw.plantchar_onswind)

#%%##########################
#    -- Offshore Wind --    #
#############################

ofswinddata = pd.read_csv(os.path.join(inputs_case,'plantchar_ofswind.csv'))
if 'Turbine' in ofswinddata:
    #ATB 2024 style
    #We will have a 'Turbine' column (fixed vs floating). For each turbine, we assume 5 classes
    #(fixed = 1-5 and floating = 6-10)
    ofswinddata.columns= ['turbine','t','cf_mult','capcost','fom','vom','rsc_mult']
    ofswinddata['tech'] = 'OFFSHORE'
    class_bin_num = 5
    turb_ls = []
    for turb in ofswinddata['turbine'].unique():
        turb_ls += [turb]*class_bin_num
    df_class_turb = pd.DataFrame({'turbine':turb_ls, 'class':range(1, len(turb_ls) + 1)})
    ofswinddata = ofswinddata.merge(df_class_turb, on='turbine', how='inner')
    ofswind_rsc_mult = ofswinddata[['t','class','rsc_mult']].copy()
    ofswind_rsc_mult['tech'] = 'wind-ofs_' + ofswind_rsc_mult['class'].astype(str)
    ofswind_rsc_mult = ofswind_rsc_mult.pivot_table(index='t',columns='tech', values='rsc_mult')
    ofswinddata = ofswinddata[['tech','class','t','cf_mult','capcost','fom','vom']]
else:
    #ATB 2023 style
    #We need to reduce to 5 classes for fixed and 5 for floating. We'll leave classes 1-5 alone (for fixed), remove classes 6,7,13, and 14, and then rename classes 8-12 to 6-10 (for floating)
    ofswinddata = ofswinddata[~ofswinddata['Wind class'].isin([6,7,13,14])]
    float_cond = ofswinddata['Wind class'] > 7
    ofswinddata.loc[float_cond, 'Wind class'] = ofswinddata.loc[float_cond, 'Wind class'] - 2
    ofswind_rsc_mult = ofswinddata[['Year','Wind class','rsc_mult']].copy()
    ofswind_rsc_mult['tech'] = 'wind-ofs_' + ofswind_rsc_mult['Wind class'].astype(str)
    ofswind_rsc_mult = ofswind_rsc_mult.rename(columns={'Year':'t'})
    ofswind_rsc_mult = ofswind_rsc_mult.pivot_table(index='t',columns='tech', values='rsc_mult')
    ofswinddata = ofswinddata.drop(columns=['rsc_mult'])
    ofswinddata.columns = ['tech','class','t','cf_mult','capcost','fom','vom']
ofswinddata = deflate_func(ofswinddata, sw.plantchar_ofswind)
winddata = pd.concat([onswinddata.copy(),ofswinddata.copy()])

winddata.loc[winddata['tech'].str.contains('ONSHORE'),'tech'] = 'wind-ons'
winddata.loc[winddata['tech'].str.contains('OFFSHORE'),'tech'] = 'wind-ofs'
winddata['i'] = winddata['tech'] + '_' + winddata['class'].astype(str)
wind_stack = winddata[['t','i','capcost','fom','vom']].copy()

#%%#######################
#    -- Geothermal --    #
##########################

geodata = pd.read_csv(os.path.join(inputs_case,'plantchar_geo.csv'))
geodata.columns = ['tech','class','depth','t','capcost','fom','vom']
geodata['i'] = geodata['tech'] + '_' + geodata['depth'] + '_' + geodata['class'].astype(str)
geodata = deflate_func(geodata, sw.plantchar_geo)
geo_stack = geodata[['t','i','capcost','fom','vom']].copy()


#%%################
#    -- CSP --    #
###################


csp = pd.read_csv(os.path.join(inputs_case,'plantchar_csp.csv'))
csp = deflate_func(csp, sw.plantchar_csp)

csp_stack = pd.DataFrame(columns=csp.columns)

#create categories for all upv categories
for n in range(1,13):
	tcsp = csp.copy()
	tcsp['i'] = csp['type']+"_"+str(n)
	csp_stack = pd.concat([csp_stack,tcsp],sort=False)

csp_stack = csp_stack[['t','capcost','fom','vom','i']]

#%%####################
#    -- Storage --    #
#######################

battery = pd.read_csv(os.path.join(inputs_case,'plantchar_battery.csv'))
battery = deflate_func(battery, sw.plantchar_battery)

### Battery Mid-Life Refurbishment Cost
# Battery plant lifetime is specified in `inputs/plant_characteristics/maxage.csv`,
# but its energy capacity (e.g., battery packs)
# must be replaced after batt_years_until_refurb years. The power capacity lasts
# the full lifetime and is not refurbished. The energy refurbishment is represented
# as a discounted adder to the overnight energy capital cost, valued at the cost
# of new energy capacity in the refurbishment year.

years_until_refurb = int(scalars['batt_years_until_refurb'])

# real discount rate by build year
financials_sys = pd.read_csv(os.path.join(inputs_case,'financials_sys_full.csv'))
d_real = financials_sys.set_index('t')['d_real']

# cost of new energy capacity in the refurbishment year, holding the
# last year of the cost projection constant beyond the end of the input data
# (consistent with futurefiles.csv used by forecast.py--it should be adjusted
# if it is changed there)
cost_by_year = battery.set_index('t')['capcost_energy']
# For build years through GSw_HarmonizeHistorical, refurbish at the moderate cost
if int(sw.GSw_HarmonizeHistorical):
    battery_ref = sw.plantchar_battery.replace('advanced','moderate').replace('conservative','moderate')
    cost_by_year.update(
        deflate_func(
            pd.read_csv(
                os.path.join(reeds_path,'inputs','plant_characteristics',f'{battery_ref}.csv')),
            battery_ref,
        ).set_index('t')['capcost_energy']
        .loc[:int(sw.GSw_HarmonizeHistorical) + years_until_refurb]
    )
future_cost_batt = (
    cost_by_year
    .reindex(range(
        cost_by_year.index.min(),
        cost_by_year.index.max() + years_until_refurb + 1))
    .ffill()
    .loc[cost_by_year.index + years_until_refurb]
    .set_axis(cost_by_year.index)
)
discount = 1 / (d_real.reindex(cost_by_year.index) ** years_until_refurb)

# Add the discounted refurbishment cost to the overnight energy capital cost
battery = battery.set_index('t')
battery['capcost_energy'] = (
    battery['capcost_energy']
    + scalars['batt_refurb_perc_energy'] * future_cost_batt * discount
)
battery = battery.reset_index()


#%%############################
#    -- Concat all data --    #
###############################

alldata = pd.concat([conv,upv_stack,wind_stack,geo_stack,csp_stack,battery,
                     beccs,ccsflex,h2combustion],sort=False)

if sw.upgradescen != 'default':
    alldata = pd.concat([alldata,upgrade])

alldata['t'] = alldata['t'].astype(int)

# Apply the tech-group capital cost adjustments
capcost_adjust = pd.Series(
    pd.MultiIndex.from_arrays([alldata.i.str.lower(), alldata.t]).map(capcost_mult),
    index=alldata.index,
).fillna(1)
alldata['capcost'] *= capcost_adjust
if 'capcost_energy' in alldata:
    alldata['capcost_energy'] *= capcost_adjust
    
# Trim to the last year all techs have data for; forecast.py extends from there to endyear
trimyear = min(int(sw.endyear), alldata.groupby('i')['t'].max().min())
alldata = alldata.loc[alldata['t'] <= trimyear]

#Convert from $/kw to $/MW
alldata['capcost'] = alldata['capcost']*1000
alldata['capcost_energy'] = alldata.get('capcost_energy', 0) * 1000
alldata['fom'] = alldata['fom']*1000
alldata['fom_energy'] = alldata.get('fom_energy', 0) * 1000

alldata['capcost'] = alldata['capcost'].round(0).astype(int)
alldata['capcost_energy'] = (alldata['capcost_energy'].fillna(0)).round(0).astype(int)
alldata['fom'] = alldata['fom'].round(0).astype(int)
alldata['fom_energy'] = (alldata['fom_energy'].fillna(0)).round(0).astype(int)
alldata['vom'] = alldata['vom'].round(4)
alldata['heatrate'] = alldata['heatrate'].round(4)

# Fill empty values with 0, melt to long format
outdata = (
	alldata.fillna(0)
	.melt(id_vars=['i','t'])
	### Rename the columns so GAMS reads them as a comment
	.rename(columns={'i':'*i'})
)

outdata = outdata.loc[outdata.variable.isin(['capcost', 'capcost_energy',
                                             'fom', 'fom_energy',
                                             'vom','heatrate','upgradecost','rte'])]

#%%##################################
#    -- Wind Capacity Factors --    #
#####################################

windcfmult = winddata[['t','i','cf_mult']].set_index(['i','t'])['cf_mult']
windcfmult = windcfmult.round(6)
outwindcfmult = windcfmult.reset_index().pivot_table(index='t',columns='i', values='cf_mult')

#%%###########################################################
#    -- Electrolyzer Stack Replacement Cost Adjustment --    #
##############################################################

consume_char = pd.read_csv(os.path.join(inputs_case,'consume_char.csv'))

# grab the electrolyzer cost 'h2_elec_stack_replace_year' years into the future
current_year = datetime.date.today().year
mask = (consume_char['*i'].isin(['electrolyzer'])) & (consume_char['parameter'].isin(['cost_cap']) & (consume_char['t'].isin([current_year+scalars['h2_elec_stack_replace_year']]))) 
elec_cost_future = consume_char[mask]['value'].values[0]

# take the average of all past years to get an average discount rate
discount_rate = np.average(financials_sys[(financials_sys['t'] <= current_year)]['d_real'].values)

# the capital cost of electrolyzers needs to be increased by the cost to replace the stack ('h2_elec_stack_replace_perc')
# this replacement cost is represented as a percent of the capital cost of a new electrolyzer in that year. This cost occurs 'h2_elec_stack_replace_year' years in the future so we discount it.
mask = (consume_char['*i'].isin(['electrolyzer'])) & (consume_char['parameter'].isin(['cost_cap'])) 
consume_char.loc[mask, 'value'] = consume_char[mask]['value'] + round( (elec_cost_future * scalars['h2_elec_stack_replace_perc'])/(discount_rate**scalars['h2_elec_stack_replace_year']) ,3)

#%%###############################
#    -- DR --    #
##################################
# Capital cost multipliers for DR Shed vary by state and year
# Input cost data are state-level and are assigned to model region resolution here
# We assume all regions within the same state have uniform costs

def disaggregate_to_regions(data, state2r):
    """Disaggregate long-format data from state level to region level.

    Input: data with columns [tech, r(state), allt/year, value]
    Output: same structure but with r containing regions instead of states
    """
    regional_data_list = []
    for st in data['r'].unique():
        if st not in state2r:
            continue
        state_data = data.loc[data['r'] == st].copy()
        # Create a row for each region in this state
        for region in state2r[st]:
            region_data = state_data.copy()
            region_data['r'] = region
            regional_data_list.append(region_data)
    return pd.concat(regional_data_list, ignore_index=True)

state2r = pd.read_csv(os.path.join(inputs_case,'disagg_state_lpf.csv'),usecols=['state','r'])
# Map each unique state to all r values within that state
state2r = state2r.groupby('state')['r'].unique().apply(list).to_dict()   

# Process DR types (Shed, Shape, Shift) with their capcost, FOM, and VOM files
dr_types = {
    'shed': {'switch': 'GSw_DRShed'},
    'shape': {'switch': 'GSw_DRShape'},
    'shift': {'switch': 'GSw_DRShift'},
}

dr_data = {}  # Store all processed DR data
for dr_type, config in dr_types.items():
    # Read state-level files
    cap_data = pd.read_csv(os.path.join(inputs_case, f'plantchar_dr_{dr_type}.csv'))
    fom_data = pd.read_csv(os.path.join(inputs_case, f'plantchar_dr_{dr_type}_fom.csv'))
    vom_data = pd.read_csv(os.path.join(inputs_case, f'plantchar_dr_{dr_type}_vom.csv'))

    # Disaggregate to regions if switch is ON, else create empty DataFrames
    if int(sw[config['switch']]):
        dr_data[f'{dr_type}_capcost'] = disaggregate_to_regions(cap_data, state2r)
        dr_data[f'{dr_type}_fom'] = disaggregate_to_regions(fom_data, state2r)
        dr_data[f'{dr_type}_vom'] = disaggregate_to_regions(vom_data, state2r)
    else:
        dr_data[f'{dr_type}_capcost'] = pd.DataFrame(columns=cap_data.columns)
        dr_data[f'{dr_type}_fom'] = pd.DataFrame(columns=fom_data.columns)
        dr_data[f'{dr_type}_vom'] = pd.DataFrame(columns=vom_data.columns)




#%%###############################
#    -- Other Technologies --    #
##################################

ccsflex_perf = pd.read_csv(os.path.join(inputs_case,'plantchar_ccsflex_perf.csv'),index_col=0).round(6)
hydro = pd.read_csv(os.path.join(inputs_case,'plantchar_hydro.csv'), index_col=0).round(6)
degrade = pd.read_csv(
	os.path.join(inputs_case,'degradation_annual.csv'),
	header=None)
degrade.columns = ['i','rate']
degrade = reeds.techs.expand_GAMS_tech_groups(degrade)
degrade = degrade.set_index('i').round(6)

#%%##################################
#    -- PV+Battery Cost Model --    #
#####################################

# Get PVB designs
pvb_ilr = pd.read_csv(
    os.path.join(inputs_case, 'pvb_ilr.csv'),
    header=0, names=['pvb_type','ilr'], index_col='pvb_type').squeeze(1)
pvb_bir = pd.read_csv(
    os.path.join(inputs_case, 'pvb_bir.csv'),
    header=0, names=['pvb_type','bir'], index_col='pvb_type').squeeze(1)
# Get PV and battery $/Wac costs for PVB
battery_li = battery.loc[battery.i=='battery_li'].set_index('t')
battery_li_mult = get_capcost_mult('battery_li', battery_li.index)
battery_USDperWac = (
    battery_li.capcost * battery_li_mult
    + float(sw.GSw_PVB_Dur) * battery_li.capcost_energy * battery_li_mult
)
UPV_defaultILR_USDperWac = (
    upv.capcost * scalars['ilr_utility'] * get_capcost_mult('upv_1', upv.index)
)
# Get cost-sharing assumptions
pvbvalues = pd.read_csv(os.path.join(inputs_case,'plantchar_pvb.csv'), index_col='parameter')
fixed_ac_noninverter_cost_USDperWac = (
    pvbvalues.loc['fixed','value']
    * deflator[pvbvalues.loc['fixed','dollaryear']]
    # Input units are in $/Wac, so convert to $/MWac to match units used in ReEDS
    * 1000
)

def get_pvb_cost(
        UPV_defaultILR_USDperWac, battery_USDperWac,
        ILR_user=1.8, BIR_user=0.5,
        inverter_cost_ac_fraction=0.05,
        fixed_ac_noninverter_cost_USDperWac=0.0455,
        ILR_ATB=1.3,
):
    # Inverter cost is taken as a fixed fraction of UPV AC cost
    inverter_USDperWac = UPV_defaultILR_USDperWac * inverter_cost_ac_fraction
    # Standalone PV $/Wdc is [$/Wac] * [Wac/Wdc], where [$/Wac] is the full
    # $/Wac minus the inverter cost and AC fixed costs
    UPV_USDperWdc = (
        UPV_defaultILR_USDperWac
        - inverter_USDperWac
        - fixed_ac_noninverter_cost_USDperWac
    ) / ILR_ATB
    # Standalone PV $/Wac for the user-defined ILR: [$/Wac] + [$/Wdc] * ILR
    UPV_USDperWac = (
        inverter_USDperWac
        + fixed_ac_noninverter_cost_USDperWac
        + UPV_USDperWdc * ILR_user
    )
    # PVB system cost
    PVB_USDperWac = (
        ## PV
        UPV_USDperWac
        ## Battery sized relative to PV
        + BIR_user * (
            battery_USDperWac
            ## Minus fixed AC costs
            - fixed_ac_noninverter_cost_USDperWac
            - inverter_USDperWac
        )
    )
    # Standalone system cost for two systems with same DC capacity;
    # here the battery needs its own inverter and AC fixed costs,
    # so we don't subtract them out as we did above for PVB
    standalone_USDperWac = (
        # PV
        UPV_USDperWac
        # Battery sized relative to PV
        + BIR_user * battery_USDperWac
    )
    ### Savings vs standalone
    # savings_fraction = 1 - PVB_USDperWac / standalone_USDperWac
    # savings_USDperWac = standalone_USDperWac - PVB_USDperWac
    pvb_cost_fraction = PVB_USDperWac / standalone_USDperWac
    ### Outputs
    out = {
        'pvb': PVB_USDperWac,
        'standalone_pv_dc': UPV_USDperWdc,
        'standalone_pv_ac': UPV_USDperWac,
        'standalone_both': standalone_USDperWac,
        'inverter': inverter_USDperWac,
        'pvb_cost_fraction': pvb_cost_fraction,
    }
    return out

#%% Calculate PVB cost fraction for each PVB design
pvb = {}
for i in sw['GSw_PVB_Types'].split('_'):
    pvb['pvb{}'.format(i)] = get_pvb_cost(
        UPV_defaultILR_USDperWac=UPV_defaultILR_USDperWac,
        battery_USDperWac=battery_USDperWac,
        ILR_user=pvb_ilr['pvb{}'.format(i)],
        BIR_user=pvb_bir['pvb{}'.format(i)],
        inverter_cost_ac_fraction=pvbvalues.loc['inverter_fraction','value'],
        fixed_ac_noninverter_cost_USDperWac=fixed_ac_noninverter_cost_USDperWac,
        ILR_ATB=scalars['ilr_utility'],
    )['pvb_cost_fraction']
pvb = pd.concat(pvb, axis=1)


## Create Electric DAC scenario output
# For electric DAC, we assume a sorbent system: https://www.netl.doe.gov/energy-analysis/details?id=d5860604-fbc7-44bb-a756-76db47d8b85a
# FYI, for DAC-gas we assume a solvent system: https://netl.doe.gov/energy-analysis/details?id=36385f18-3eaa-4f96-9983-6e2b607f6987
dac_elec = pd.read_csv(os.path.join(inputs_case,'dac_elec.csv'))
dac_elec = deflate_func(dac_elec, f'dac_elec_{sw.dacscen}').round(4)
# Fill empty values with 0, melt to long format
outdac_elec = (
    dac_elec.fillna(0)
    .melt(id_vars=['i','t'],value_vars=['capcost','fom','vom','conversionrate'])
    ### Rename the columns so GAMS reads them as a comment
    .rename(columns={'i':'*i'})
)


## Create Gas DAC scenario output
# For DAC-gas we assume a solvent system: https://netl.doe.gov/energy-analysis/details?id=36385f18-3eaa-4f96-9983-6e2b607f6987
dac_gas = pd.read_csv(os.path.join(inputs_case,'dac_gas.csv'))
dac_gas = deflate_func(dac_gas, f'dac_gas_{sw.GSw_DAC_Gas_Case}').round(4)


#%%###################################################
#    -- Cost Adjustment for cost_upgrade Techs --    #
######################################################
upgrade_mult_mid = pd.read_csv(os.path.join(inputs_case,"upgrade_mult_mid.csv"))
upgrade_mult_advanced = pd.read_csv(os.path.join(inputs_case,"upgrade_mult_advanced.csv"))
upgrade_mult_conservative = pd.read_csv(os.path.join(inputs_case,"upgrade_mult_conservative.csv"))

if int(sw.GSw_UpgradeCost_Mult) == 0:
    upgrade_mult = upgrade_mult_mid
elif int(sw.GSw_UpgradeCost_Mult) == 1:
    upgrade_mult = upgrade_mult_advanced
elif int(sw.GSw_UpgradeCost_Mult) == 2:
    upgrade_mult = upgrade_mult_conservative
elif int(sw.GSw_UpgradeCost_Mult) == 3:
    upgrade_mult = 1
elif int(sw.GSw_UpgradeCost_Mult) == 4:
    upgrade_mult = 1 + (1-upgrade_mult_mid)
elif int(sw.GSw_UpgradeCost_Mult) == 5:
    upgrade_mult = 1.2

#%%###########################
#    -- Data Write-Out --    #
##############################

print('writing plant data to:', os.getcwd())
outdata.to_csv(os.path.join(inputs_case,'plantcharout.csv'), index=False)
upv.cf_improvement.round(3).to_csv(os.path.join(inputs_case,'pv_cf_improve.csv'), header=False)
outwindcfmult.to_csv(os.path.join(inputs_case,'windcfmult.csv'))
ccsflex_perf.to_csv(os.path.join(inputs_case,'ccsflex_perf.csv'))
consume_char.to_csv(os.path.join(inputs_case,'consume_char.csv'),index=False)
hydro.to_csv(os.path.join(inputs_case,'hydrocapcostmult.csv'))

# Write processed DR parameters to inputs.h5 (already in long format from disaggregate_to_regions)
dr_write_config = {
    'shed_capcost': ('dr_shed_capmult', {}, 'capital cost multipliers over time'),
    'shape_capcost': ('dr_shape_capmult', {}, 'capital cost multipliers over time'),
    'shift_capcost': ('dr_shift_capmult', {}, 'capital cost multipliers over time'),
    'shed_fom': ('fom_dr_shed', {'units': '2004$/MW/year'}, 'fixed operating and maintenance costs over time'),
    'shape_fom': ('fom_dr_shape', {'units': '2004$/MW/year'}, 'fixed operating and maintenance costs over time'),
    'shift_fom': ('fom_dr_shift', {'units': '2004$/MW/year'}, 'fixed operating and maintenance costs over time'),
    'shed_vom': ('vom_dr_shed', {'units': '2004$/MWh'}, 'variable operating and maintenance costs over time'),
    'shape_vom': ('vom_dr_shape', {'units': '2004$/MWh'}, 'variable operating and maintenance costs over time'),
    'shift_vom': ('vom_dr_shift', {'units': '2004$/MWh'}, 'variable operating and maintenance costs over time'),
}

for dr_key, (param_name, kwargs, comment) in dr_write_config.items():
    df = dr_data[dr_key]
    df_renamed = df.rename(columns={'tech': 'i'}) if 'tech' in df.columns else df
    reeds.io.write_to_inputs_h5(df_renamed[['i', 'r', 'allt', 'Value']], param_name, inputs_case,
                                gamstype='parameter', comment=comment, **kwargs)
ofswind_rsc_mult.to_csv(os.path.join(inputs_case,'ofswind_rsc_mult.csv'))
degrade.to_csv(os.path.join(inputs_case,'degradation_annual.csv'),header=False)
pvb.to_csv(os.path.join(inputs_case,'pvbcapcostmult.csv'))
upgrade_mult.round(4).to_csv(os.path.join(inputs_case,'upgrade_mult_final.csv'), index=False)
outdac_elec.to_csv(os.path.join(inputs_case,'consumechardac.csv'), index=False)
dac_gas.to_csv(os.path.join(inputs_case,'dac_gas.csv'), index=False)

reeds.log.toc(tic=tic, year=0, process='input_processing/plantcostprep.py', 
    path=os.path.join(inputs_case,'..'))

print('Finished plantcostprep.py')
