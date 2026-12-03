#%% ===========================================================================
### --- IMPORTS ---
### ===========================================================================
import os
import sys
import datetime
import numpy as np
import pandas as pd
import geopandas as gpd
from pathlib import Path
import argparse

# Local Imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)),'..','..')))
import reeds

# Units on standby or out of service still count as operating
OPERATING_STATUS = [
    '(OP) Operating',
    '(OS) Out of service and NOT expected to return to service in next calendar year',
    '(OA) Out of service but expected to return to service in next calendar year',
    '(SB) Standby/Backup: available for service but not normally used',
]
# RetireYear of units without an announced retirement year
NO_RETIRE_YEAR = 9999

#%% ===========================================================================
### --- General Read Functions---
### ===========================================================================
def assign_gids_to_unitdata(sw, unitdata, offland_gdf, land_gdf):
    '''
    Merge NEMS unitdata with interconnection_land/offshore data by 
    mapping each unit in NEMS by lon/lat to its closest sc_point_gid
    '''

    offland_gdf['gid'] = offland_gdf.index
    land_gdf['gid'] = land_gdf.index

    # Technologies to map - pv, wind, and geothermal
    tech_match = {'upv': ['upv','dupv','pvb_pv','csp-wp','csp-ns'],
                  'wind-ons': ['wind-ons'], 
                  'wind-ofs': ['wind-ofs'],
                  'geohydro': ['geohydro_allkm', 'geothermal'],
                  'egs':['egs']}
    
    df_rev_list = []
    for tech in ['upv','wind-ons','wind-ofs','geohydro']:
        print(f'Assigning {tech} classes')
        tech_sub = tech_match[tech]

        df_sub = unitdata[unitdata.tech.isin(tech_sub)]
        # Read supply curves
        usetech = 'egs' if tech == 'geohydro' else tech
        supply_curve = pd.read_csv(Path(inputs_case, f'supplycurve_init_{usetech}.csv'))

        # Only consider the sc_point_gids that are in supply curves
        # (to avoid unmatched units later)
        if tech == 'wind-ofs':
            sc_point_gid_gdf = offland_gdf[offland_gdf['gid'].isin(supply_curve['sc_point_gid'].to_list())]
        else:
            sc_point_gid_gdf = land_gdf[land_gdf['gid'].isin(supply_curve['sc_point_gid'].to_list())]

        # Rename FIPS and lon/lat as nearest FIPS and lon/lat #
        # as after matching them to units in unitdata by distance later 
        # these FIPS and lon/lat are the nearest ones to these units 
        # and not the FIPS and lon/lat these units are located at  
        sc_point_gid_gdf = sc_point_gid_gdf.rename(columns={'FIPS':'FIPS_nearest',
                                                            'latitude':'T_LAT_nearest',
                                                            'longitude':'T_LONG_nearest'})
        sc_point_gid_gdf['FIPS_nearest'] = 'p' + sc_point_gid_gdf['FIPS_nearest']
        
        gdf_joined = gpd.sjoin_nearest(df_sub, sc_point_gid_gdf, distance_col='distance', how='left')
        # Replace lon/lat and FIPS with the ones closest to them with resources
        # (This is to make sure all units are matched to available resources 
        # and their associated FIPS and lon/lat are those of the resources 
        # they are matched to, and not necessarily their actual physical locations) 
        gdf_joined['T_LONG'] = gdf_joined['T_LONG_nearest']
        gdf_joined['T_LAT'] = gdf_joined['T_LAT_nearest']
        gdf_joined['FIPS'] = gdf_joined['FIPS_nearest']

        # Update ReEDS region (r) since FIPS have been updated to FIPS_nearest
        # Load FIPS-r mapping
        county2zone = reeds.io.get_county2zone(GSw_ZoneSet=sw['GSw_ZoneSet'], as_map=False)
        county2zone['FIPS'] = 'p' + county2zone.FIPS
        county2zone = county2zone[['FIPS','r']]
        # Convert r into r_nearest as these are the regions
        # matched with FIPS_nearest of units in unitdata
        county2zone = county2zone.rename(columns={'r':'r_nearest'})

        gdf_joined = gdf_joined.merge(county2zone, on='FIPS', how='left')
        # Assign units' regions as regions with resources they are matched to
        if (tech == 'wind-ofs') and int(sw.GSw_OffshoreZones):
            gdf_joined['r'] = gdf_joined['ba']
        else:
            gdf_joined['r'] = gdf_joined['r_nearest']

        # Merge unit database with VRE supply curves to assign AC capacity factors to VRE units
        # and mean resource temp for geothermal units
        df_rev = gdf_joined[['sc_point_gid'] + unitdata.drop(columns=['geometry']).columns.to_list()]

        if len(df_rev) > 0:
            df_rev.loc[:, ['sc_point_gid']] = df_rev.loc[:, ['sc_point_gid']].fillna(0)
            if (tech == 'geohydro') or (tech == 'egs'):
                df_rev = df_rev.merge(supply_curve[['sc_point_gid','mean_resource_temp']],
                                        on='sc_point_gid',
                                        how='left').rename(columns={'mean_resource_temp':'reV_mean_resource_temp'})
            else:
                df_rev = df_rev.merge(supply_curve[['sc_point_gid','cf']],
                                        on='sc_point_gid',
                                        how='left').rename(columns={'cf':'reV_capacity_factor_ac'})
            df_rev_list = df_rev_list + [df_rev]

    df_rev = pd.concat(df_rev_list, ignore_index=False, sort=False)
    return df_rev


def get_lifetimes(techs, inputs_case):
    """
    Return a dictionary of the lifetime (years) of each tech. Each tech uses the exact name
    in maxage.csv if there is one; otherwise it uses the first name that contains it
    (e.g. 'upv' -> 'upv_1*upv_10').
    """
    maxage = pd.read_csv(
        Path(inputs_case, 'maxage.csv'), header=None, names=['tech','lifetime'])
    maxage['tech'] = maxage['tech'].str.lower()
    # These techs use the lifetime of another tech
    same_lifetime_as = {
        'csp-ns': 'upv',
        'pvb_pv': 'upv',
        'pvb_battery': 'upv',
        'geohydro_allkm': 'geothermal',
    }

    lifetimes = {}
    for tech in techs:
        name = same_lifetime_as.get(tech.lower(), tech.lower())
        match = maxage.loc[maxage['tech'] == name, 'lifetime']
        if match.empty:
            match = maxage.loc[maxage['tech'].str.contains(name, regex=False), 'lifetime']
        if match.empty:
            raise ValueError(f"No lifetime found for tech '{tech}'. Add it to maxage.csv.")
        lifetimes[tech] = match.iloc[0]
    return lifetimes


def fill_retire_years(unitdata, lifetimes, this_year, wait_years, extension_years):
    """
    Return the RetireYear column of unitdata with a year for every unit without an
    announced retire year:
        * Planned and under-construction units retire when their lifetime ends.
        * Operating units do not retire until wait_years after this_year. If their lifetime
          ends before then, it is extended in steps of extension_years until it does not.

    Example with this_year=2026, wait_years=8, extension_years=10: a unit whose lifetime ends
    in 2019 is extended to 2029 and then to 2039.
    """
    if wait_years < 0 or extension_years < 1:
        raise ValueError(
            'GSw_RetireLifetimeWait must be at least 0 and '
            'GSw_RetireLifetimeExtension must be at least 1'
        )
    if 'LifeStartYear' not in unitdata:
        raise ValueError(
            'The unit database has no LifeStartYear column. Use a database built with '
            'a version of ReEDS_Input_Processing that includes it.'
        )

    unannounced = unitdata['RetireYear'] == NO_RETIRE_YEAR
    operating = unitdata['status'].isin(OPERATING_STATUS)
    life_end = unitdata['LifeStartYear'] + unitdata['tech'].map(lifetimes)
    years_short = (this_year + wait_years - life_end).clip(lower=0).where(operating, 0)
    extensions = np.ceil(years_short / extension_years)
    retire_year = unitdata['RetireYear'].where(
        ~unannounced, life_end + extensions * extension_years)

    if retire_year.isna().any() or (retire_year == NO_RETIRE_YEAR).any():
        raise ValueError('Some units in the unit database have no retire year')
    return retire_year.astype(int)


#%% ===========================================================================
### --- PROCEDURE ---
### ===========================================================================
def main(inputs_case):

    # Load switches
    sw = reeds.io.get_switches(inputs_case)

    # Read unitdata
    unitdata = pd.read_csv(os.path.join(inputs_case, 'unitdata_orig.csv'))

    # Set retire years of units without an announced retire year
    unitdata['RetireYear'] = fill_retire_years(
        unitdata=unitdata,
        lifetimes=get_lifetimes(unitdata['tech'].unique(), inputs_case),
        this_year=int(reeds.io.get_scalars(inputs_case)['this_year']),
        wait_years=int(sw.GSw_RetireLifetimeWait),
        extension_years=int(sw.GSw_RetireLifetimeExtension),
    )

    ## Assign sc_point_gids and pv, wind capacity factors, and geothermal resource temperature to NEMS unit
    # Using 'EPSG:5070' projection for nearest distance calculation
    crs = 'EPSG:5070'
    # Convert unitdata to geopandas dataframe by lon/lat
    unitdata = reeds.plots.df2gdf(
        unitdata,
        lat='T_LAT',
        lon='T_LONG',
        crs=crs)
    
    unitdata['temp_id'] = unitdata.index
    
    # Assign sc_point_gids to units based on distance using interconnection_land/offshore data
    land_gdf = reeds.io.get_sitemap(crs=crs)
    offland_gdf = reeds.io.get_sitemap(offshore=True, crs=crs)
    
    # Merge NEMS unitdata with interconnection_land/offshore data by 
    # mapping each unit in NEMS by lon/lat to its closest sc_point_gid  
    df_rev = assign_gids_to_unitdata(sw, unitdata, offland_gdf, land_gdf)
        
    # Clean up merged data
    # Keep the original FIPS, r, and lon/lat data to separate them 
    # from the FIPS, r, and lon/lat (which are the nearest ones) 
    # in df_rev which will be merged in
    unitdata = unitdata.rename(columns={'FIPS':'FIPS_orig',
                                        'T_LONG':'T_LONG_orig',
                                        'T_LAT':'T_LAT_orig',
                                        'r':'r_orig'})   
    if 'reV_mean_resource_temp' in df_rev.columns:
        unitdata = unitdata.merge(df_rev[['sc_point_gid','temp_id',
                                          'reV_capacity_factor_ac',
                                          'reV_mean_resource_temp',
                                          'T_LONG','T_LAT','FIPS',
                                          'r']],
                                          on = 'temp_id',how = 'left') 
    else:
        unitdata = unitdata.merge(df_rev[['sc_point_gid','temp_id',
                                          'reV_capacity_factor_ac',
                                          'T_LONG','T_LAT','FIPS',
                                          'r']],
                                          on = 'temp_id',how = 'left') 
    
    # Return original FIPS, r, and lon/lat to non rsc (pv, wind) and 
    # non-geothermal units since these units are not assigned to nearest 
    # FIPS, r, and lon/lat with resources
    unitdata['FIPS'] = unitdata['FIPS'].fillna(unitdata['FIPS_orig'])
    unitdata['T_LONG'] = unitdata['T_LONG'].fillna(unitdata['T_LONG_orig'])
    unitdata['T_LAT'] = unitdata['T_LAT'].fillna(unitdata['T_LAT_orig'])
    unitdata['r'] = unitdata['r'].fillna(unitdata['r_orig'])

    # Update RetireYear column based on nukeretscen for operating nuclear units
    # (unit Diablo Canyon with PID=6099 is exempted from this rule since its units 
    # are set to retire in 2029 and 2030
    unitdata.loc[(unitdata['tech']=='nuclear') & 
                 (unitdata['status'].isin(OPERATING_STATUS)) &
                 ((unitdata['T_PID']!='6099') & (unitdata['T_PID']!=6099)), 
                 'RetireYear'] = unitdata['StartYear'] + int(sw['nukeretscen'])

    # Add county and state
    county_state = pd.read_csv(Path(reeds.io.reeds_path, 'inputs', 'zones', 'county_state.csv'), dtype=str)
    county_state['FIPS'] = 'p' + county_state['FIPS']
    unitdata = unitdata.merge(county_state, on='FIPS', how='left').rename(columns={'county_name':'county'})
    # Rearrange column orders
    cols = df_rev.columns.to_list()
    cols[cols.index('FIPS') + 1:cols.index('FIPS') + 1] = ['county', 'state']
    unitdata = unitdata[cols].drop(columns=['temp_id'])

    # Make sure sc_point_gid is saved as integer
    unitdata['sc_point_gid'] = unitdata['sc_point_gid'].astype('Int64')

    # Save processed unitdata
    unitdata.to_csv(os.path.join(inputs_case,'unitdata.csv'),index=False)


#%% Procedure
if __name__ == '__main__':
    ### Time the operation of this script
    tic = datetime.datetime.now()
    
    ### Parse arguments
    parser = argparse.ArgumentParser(description="""This file processes NEMS unitdata""")
    parser.add_argument('reeds_path', help="ReEDS directory")
    parser.add_argument('inputs_case', help="path to runs/{case}/inputs_case")

    args = parser.parse_args()
    reeds_path = args.reeds_path
    inputs_case = args.inputs_case
    
    # for testing
    # reeds_path = reeds.io.reeds_path
    # inputs_case = os.path.join(reeds_path,'runs','v20261016_mcM2_MARICTNYNJPAOH_Offshore','inputs_case')

    #%% Set up logger
    log = reeds.log.makelog(
        scriptname=__file__,
        logpath=os.path.join(inputs_case,'..','gamslog.txt'),
    )
    print('Starting process_unitdata.py')
    main(inputs_case)
    print('Finished process_unitdata.py')
