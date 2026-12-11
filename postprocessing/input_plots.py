#%% Imports
import os
import sys
import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib import patheffects as pe
import geopandas as gpd
import shapely
import argparse
import traceback
import cmocean

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import reeds
from reeds import plots

plots.plotparams()


#%% Fixed inputs
interactive = False


#%% Globals
fuel_price_scenarios = {
    'Gas': {
        'low': 'ng_AEO_{datayear}_HOG.csv',
        'mid': 'ng_AEO_{datayear}_reference.csv',
        'high': 'ng_AEO_{datayear}_LOG.csv',
    },
    'Coal': {'mid': 'coal_AEO_{datayear}_reference.csv'},
    'Uranium': {'mid': 'uranium_AEO_{datayear}_reference.csv'},
}


#%% Plotting functions
def get_bokeh_colors():
    bokehcolors = pd.read_csv(
        os.path.join(
            reeds.io.reeds_path,'postprocessing','bokehpivot','in','reeds2','tech_style.csv',
        ),
        index_col='order',
    ).color
    return bokehcolors


def plot_outage_scheduled(case, f=None, ax=None, color='C0', aspect=1):
    """Plot scheduled outage rate by month, one subplot for each tech"""
    sw = reeds.io.get_switches(case)

    outage_scheduled = reeds.io.get_outage_hourly(case, 'scheduled')

    techs = reeds.techs.get_techlist_after_bans(case)
    techs = [i.split('*')[0] for i in techs if i not in reeds.techs.ignore_techs]

    dfplot = outage_scheduled.loc[
        sw.GSw_HourlyWeatherYears.split('_')[0],
        [c for c in outage_scheduled if c in techs]
    ] * 100

    if (f is None) and (ax is None):
        nrows, ncols, coords = plots.get_coordinates(dfplot.columns, aspect=aspect)

        plt.close()
        f,ax = plt.subplots(
            nrows, ncols, figsize=(ncols*1.7, nrows*1.25), sharex=True, sharey=True,
            gridspec_kw={'hspace':0.5},
        )
    else:
        nrows = ax.shape[0]
        ncols = ax.shape[1]
        _, _, coords = plots.get_coordinates(dfplot.columns, nrows=nrows, ncols=ncols)

    for tech in dfplot:
        ax[coords[tech]].plot(dfplot.index, dfplot[tech], color=color)
        ax[coords[tech]].set_title(
            tech, y=1,
            path_effects=[pe.withStroke(linewidth=2.0, foreground='w', alpha=0.8)]
        )

    ax[-1,0].set_ylabel('Scheduled outage rate [%]', va='bottom', ha='left', y=0)
    ax[-1,0].yaxis.set_major_locator(mpl.ticker.MultipleLocator(10))
    ax[-1,0].yaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(2))
    ax[-1,0].xaxis.set_major_locator(mpl.dates.MonthLocator(bymonth=[1,4,7,10]))
    ax[-1,0].xaxis.set_major_formatter(mpl.dates.DateFormatter('%b'))
    ax[-1,0].xaxis.set_minor_locator(mpl.dates.MonthLocator())
    ax[-1,0].set_xlim(dfplot.index[0]-pd.Timedelta('1D'), dfplot.index[-1])
    ax[-1,0].set_ylim(0)
    plots.despine(ax)
    plots.trim_subplots(ax, nrows, ncols, dfplot.shape[1])

    return f, ax, dfplot


def plot_profile(
    case,
    datum='demand',
    year=0,
    weatheryears=None,
    reg_sub=None,
    color='k',
    hourly=False,
    f=None,
    ax=None,
    figsize=(6,4),
    yscale_zero=True,
    label=None,
):
    """
    Plot daily electricity demand over all weather years.
    Dark line shows daily mean; filled area shows range from daily min to daily max.
    If `hourly == True`, also show the hourly demand (need to increase the figure width
    using the `figsize` parameter and set `weatheryears` to a single year to be able to
    discern the hourly values).
    """
    ## Parse inputs
    sw = reeds.io.get_switches(case)
    t = reeds.io.get_years(case)[-1] if year in [0, None, 'last'] else year
    if t not in reeds.io.get_years(case):
        raise KeyError("Year {} not in the data.".format(t))
    rs = reeds.inputs.parse_regions(case)
    if weatheryears is None:
        weatheryears = sw.resource_adequacy_years_list
    elif isinstance(weatheryears, int):
        weatheryears = [weatheryears]

    ## Data
    if datum in ['demand', 'load']:
        ylabel = 'Electricity demand [GW]'
        dfprofile = reeds.io.read_file(
            os.path.join(case, 'inputs_case', 'load.h5'),
        ## Convert to GW
        ) / 1e3
        if reg_sub is not None:
            if not all(reg in dfprofile.columns for reg in reg_sub):
                raise KeyError("Region(s) {} not in the data.".format(
                    " ".join([reg for reg in reg_sub if reg not in dfprofile.columns])))
            dfprofile = (
                dfprofile
                .loc[t, reg_sub]
                .sum(axis=1)
            )
        else:
            dfprofile = (
                dfprofile
                .loc[t, [r for r in dfprofile if r in rs]]
                .sum(axis=1)
            )
    elif datum in ['temperature']:
        ylabel = 'Temperature [°C]'
        ...
    else:
        recf = reeds.io.get_available_capacity_weighted_cf(case, level='country') * 100
        if datum in ['wind', 'wind-ons']:
            ylabel = 'Wind CF [%]'
            dfprofile = recf['wind-ons'].squeeze(1)
        elif datum in ['upv', 'pv', 'solar']:
            ylabel = 'PV CF [%]'
            dfprofile = recf['upv'].squeeze(1)

    if not all(wy in dfprofile.index.year.unique() for wy in weatheryears):
                    raise KeyError("Weather year(s) {} not in the data.".format(
                        " ".join([str(wy) for wy in weatheryears if wy not in dfprofile.index.year.unique()])))
    dfprofile = dfprofile.loc[str(min(weatheryears)):str(max(weatheryears))].copy()
    ## Use a continuous set of datetimes to avoid interpolating over missing years
    full_timeseries = pd.date_range(dfprofile.index[0], dfprofile.index[-1], freq='h')
    dfprofile = dfprofile.reindex(full_timeseries)

    dayindex = pd.date_range(
        f'{min(weatheryears)}-01-01', f'{max(weatheryears)}-12-31', freq='D',
    )
    dfday = {
        agg: dfprofile.groupby(
            [dfprofile.index.year, dfprofile.index.month, dfprofile.index.day]
        ).agg(agg)
        for agg in ['min', 'max', 'mean']
    }
    ## Drop Dec 31 when plotting a single year to match recf data
    dfday = {k: v.set_axis(dayindex[:len(v)]) for k,v in dfday.items()}

    ## Plot it
    if (f is None) and (ax is None):
        plt.close()
        f,ax = plt.subplots(figsize=figsize)
    dfday['mean'].plot(ax=ax, lw=0.5, color=color)
    if hourly:
        dfprofile.plot(ax=ax, lw=0.1, color=color)
    ax.fill_between(
        dfday['mean'].index, dfday['max'], dfday['min'],
        lw=0, alpha=0.25, color=color, label=label,
    )
    ax.yaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(2))
    ax.set_ylabel(ylabel)
    ax.set_xlabel(None)
    if yscale_zero:
        ax.set_ylim(0)
    if len(weatheryears) > 1:
        ax.set_xlim(str(weatheryears[0]), str(weatheryears[-1]+1))
    if 1 < len(weatheryears) <= 7:
        ax.xaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(4))
    elif len(weatheryears) > 7:
        ax.xaxis.set_minor_locator(mpl.dates.YearLocator())
    reeds.plots.despine(ax)

    return f, ax, dfday


def plot_modelyears_weatheryears(case, startyear=2020, year_buffer=1):
    """
    Plot annual demand by model year for each weather year.
    """
    ## Parse inputs
    sw = reeds.io.get_switches(case)
    modelyears = [y for y in reeds.io.get_years(case) if y >= startyear]
    year_spacing = int(pd.Series(modelyears).diff().min())
    weatheryears = sw.resource_adequacy_years_list
    colors = {'demand':'k', 'upv':'C1', 'wind-ons':'C0'}
    ylabels = {'demand':'Electricity demand [GW]', 'upv':'PV', 'wind-ons':'Wind'}

    ## Data
    dfdemand_profile = reeds.io.read_file(
        os.path.join(case, 'inputs_case', 'load.h5'),
    ## Sum over country and convert to GW
    ).sum(axis=1) / 1e3

    recf = (
        reeds.io.get_available_capacity_weighted_cf(case, level='country')
        .xs('USA', 1, 'r')
        [['upv', 'wind-ons']]
    ) * 100

    ## Get the min, mean, and max by model year and weather year
    dfdemand = pd.concat({
        agg: (
            dfdemand_profile
            .groupby(['year', dfdemand_profile.index.get_level_values('datetime').year])
            .agg(agg)
            .rename_axis(['modelyear', 'weatheryear'])
        )
        for agg in ['min', 'mean', 'max']
    }, axis=1).loc[modelyears]
    ## For VRE, get the min/mean/max of the daily average CF
    dfvre = pd.concat({
        agg: (
            recf
            .groupby([recf.index.year, recf.index.month, recf.index.day]).mean()
            .rename_axis(['y','m','d'])
            .groupby('y').agg(agg)
            .rename_axis('weatheryear')
        )
        for agg in ['min', 'mean', 'max']
    }, axis=1, names=('agg','i'))

    ## Get weather year spacing for plots
    allweather = np.arange(min(weatheryears), max(weatheryears)+1, 1)
    weatherspan = max(weatheryears) - min(weatheryears)
    weathermid = (max(weatheryears) + min(weatheryears)) / 2
    xspan = (year_spacing - year_buffer) / weatherspan

    ### Plot it
    plt.close()
    f,ax = plt.subplots(
        1, 2, figsize=(7, 3.75),
        gridspec_kw={'width_ratios': [len(modelyears)+1, 2], 'wspace':0.3},
    )
    ## Demand
    _ax = ax[0]
    for modelyear in modelyears:
        df = dfdemand.loc[modelyear].copy()
        ## Use the next line if you want to include the gap (harder to interpret)
        # df = df.reindex(allweather)
        ## Plot the weather years centered around the model year
        x = {y: modelyear + (y - weathermid) * xspan for y in allweather}
        df.index = df.index.map(x)
        ## Plot it
        _ax.plot(
            df.index, df['mean'], lw=0, color=colors['demand'],
            marker='o', markersize=3, markeredgewidth=0,
        )
        _ax.fill_between(
            df.index, df['max'], df['min'],
            lw=0, alpha=0.25, color=colors['demand'],
        )
        for agg in ['min', 'max']:
            _ax.plot(
                df.index, df[agg], lw=0, color=colors['demand'],
                marker='o', markersize=1.5, markeredgewidth=0,
            )
        ## Label the min/mean/max and weather years
        if modelyear == modelyears[-1]:
            for i in [0, -1]:
                _ax.annotate(
                    weatheryears[i],
                    (df.index[i], df['min'].mean()),
                    xytext=(0, -20), textcoords='offset points',
                    ha='center', va='top', annotation_clip=False,
                    arrowprops={'arrowstyle':'-|>', 'color':colors['demand'], 'shrinkB':-3},
                )
            _ax.annotate(
                'weather year',
                (modelyear, df['min'].mean()),
                xytext=(0, -30), textcoords='offset points',
                ha='center', va='top', annotation_clip=False,
            )
        if modelyear == modelyears[-1]:
            for agg in df:
                _ax.annotate(
                    ('Annual\n'+agg if agg=='max' else agg),
                    (df.index.max(), df[agg].mean()),
                    xytext=(4, 0), textcoords='offset points',
                    ha='left', va='center', annotation_clip=False,
                )

    _ax.set_xlabel('Model year')
    _ax.xaxis.set_minor_locator(mpl.ticker.MultipleLocator(year_spacing))
    _ax.yaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(2))
    _ax.set_ylim(0)
    _ax.set_title(ylabels['demand'], x=0, ha='left', weight='bold', fontsize='x-large')
    ## PV and wind
    _ax = ax[1]
    for col, tech in enumerate(['upv', 'wind-ons']):
        x = {y: col*year_spacing + (y - weathermid) * xspan for y in allweather}
        df = dfvre.xs(tech, 1, 'i')
        df.index = df.index.map(x)
        _ax.plot(
            df.index, df['mean'], lw=0, color=colors[tech],
            marker='o', markersize=3, markeredgewidth=0,
        )
        _ax.fill_between(
            df.index, df['max'], df['min'],
            lw=0, alpha=0.25, color=colors[tech],
        )
        for agg in ['min', 'max']:
            _ax.plot(
                df.index, df[agg], lw=0, color=colors[tech],
                marker='o', markersize=1.5, markeredgewidth=0,
            )
        _ax.annotate(
            ylabels[tech],
            (col*year_spacing, 0),
            xytext=(0, 1), textcoords='offset points',
            ha='center', va='bottom', color=colors[tech],
            weight='bold', fontsize='x-large',
        )
    _ax.set_title(
        'Daily CF [%]', weight='bold', fontsize='x-large',
    )
    _ax.set_xticks([])
    _ax.set_ylim(0)
    _ax.yaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(2))

    reeds.plots.despine(ax)

    return f, ax, {'demand': dfdemand, 'vre': dfvre}


def plot_units_existing(
    case=None,
    year=None,
    markers=None,
    scale=0.07,
    alpha=0.8,
    f=None,
    ax=None,
    figsize=(12,9),
    drawstates=0.75,
    drawzones=0.,
    onlytechs=None,
    gw_label=True,
    scalemw=[200, 500, 1000],
):
    """
    Scatter map of existing units, with marker size proportional to unit capacity.
    If case == None, use EIA-NEMS database from inputs/ folder.
    """
    ### Data cleaning (20250508: Offshore PV units)
    bad_locations = ['Hendry Isles', 'Georges Lake', 'Laurel Oaks Solar', 'Norton Creek']
    ### Get data
    if case is None:
        fpath = os.path.join(
            reeds.io.reeds_path, 'inputs', 'capacity_exogenous',
            'ReEDS_generator_database_final_EIA-NEMS.csv',
        )
    else:
        fpath = os.path.join(case, 'inputs_case', 'unitdata.csv')

    dfunits = pd.read_csv(fpath)
    dfunits = reeds.plots.df2gdf(dfunits, lat='T_LAT', lon='T_LONG')
    rename = {
        **{'dupv':'upv'},
        **{f'battery_{i}':'battery' for i in range(101)},
    }
    dfunits.tech = dfunits.tech.map(lambda x: rename.get(x,x))
    dfunits.tech = reeds.reedsplots.simplify_techs(dfunits.tech)
    ## Downselect to specified year
    if year is None:
        if case is None:
            year = int(
                pd.read_csv(
                    os.path.join(reeds.io.reeds_path, 'cases.csv'),
                    index_col=0,
                )['Default Value'].GSw_StartMarkets
            )
        else:
            year = int(reeds.io.get_switches(case).GSw_StartMarkets)
    dfunits = dfunits.loc[
        (dfunits.StartYear <= year)
        & (dfunits.RetireYear > year)
        & ~dfunits.T_PNM.isin(bad_locations)
    ].copy()
    ## Sort techs by installed capacity
    techs = dfunits.groupby('tech').summer_power_capacity_MW.sum().sort_values(ascending=False).index
    if onlytechs:
        if isinstance(onlytechs, str):
            techs = [onlytechs]
        elif isinstance(onlytechs, list):
            techs = [i for i in techs if i in onlytechs]

    ### Parse inputs
    plot_settings = reeds.io.get_plot_formatting()
    colors = plot_settings['tech_color'].squeeze(1)

    if markers is None:
        techmarkers = plot_settings['tech_marker'].squeeze(1)
    elif isinstance(markers, str):
        techmarkers = dict(zip(techs, markers(len(techs))))
    elif isinstance(markers, dict):
        techmarkers = markers
    else:
        raise ValueError(f'Invalid markers ({type(markers)}): {markers}')

    dfmap = reeds.io.get_dfmap(case)

    ## Create scale
    dfscale = pd.DataFrame({'cap': scalemw}).sort_values('cap')
    dfscale['x'] = -0.8e6
    dfscale['y'] = -1.4e6 - np.arange(0, 0.1e6*len(dfscale), 0.1e6)
    dfscale['geometry'] = dfscale.apply(lambda row: shapely.geometry.Point(row.x, row.y), axis=1)
    dfscale = gpd.GeoDataFrame(dfscale)

    ### Plot it
    if (f is None) and (ax is None):
        plt.close()
        f,ax = plt.subplots(figsize=figsize)
    ## Region outlines
    if drawzones:
        dfmap['r'].plot(ax=ax, facecolor='none', edgecolor='k', lw=drawzones, zorder=1e6)
    if drawstates:
        dfmap['st'].plot(ax=ax, facecolor='none', edgecolor='k', lw=drawstates, zorder=1e7)
    ## Units
    for tech in techs:
        df = dfunits.loc[dfunits.tech==tech]
        label = f'{tech} ({df.summer_power_capacity_MW.sum()/1e3:.0f})' if gw_label else tech
        df.plot(
            ax=ax, color=colors.get(tech,'k'), marker=techmarkers.get(tech,'o'),
            markersize=df.summer_power_capacity_MW*scale, lw=0, label=label, alpha=alpha,
        )
    ## Legend
    leg = ax.legend(
        loc='lower left', bbox_to_anchor=(0.04,0.04), ncol=2, frameon=False,
        handletextpad=0.3, handlelength=0.7, columnspacing=0.6, labelspacing=0.3,
        title=('Tech (GW)' if gw_label else 'Tech'), fontsize=6.5,
        alignment='left', title_fontproperties={'weight':'bold', 'size':9},
    )
    for handle in leg.legend_handles:
        handle.set_sizes([20])
        handle.set_alpha(1)
    ## Scale
    if len(scalemw):
        dfscale.plot(ax=ax, color='k', marker='o', markersize=dfscale.cap*scale, lw=0)
        for i, row in dfscale.iterrows():
            ax.annotate(
                f'{row.cap/1e3:.1f}'+(' GW' if i == len(dfscale) - 1 else ''),
                (row.x+1e5, row.y), va='center', annotation_clip=False,
            )
    ## Formatting
    ax.axis('off')
    return f, ax, dfunits


def plot_exog_prescribed_cap(
    case=None, year=None, crs='EPSG:5070',
    markerscale=20, colors={'wind-ons':'C0', 'upv':'C1'},
    **kwargs,
):
    """Plot exogenous and prescribed capacity (only applies to upv and wind-ons)"""
    sw = reeds.io.get_switches(case=case, **kwargs)
    if year is None:
        scalars = reeds.io.get_scalars(case=case)
        year = int(scalars.this_year)
    sitemap = reeds.io.get_sitemap().to_crs(crs)
    dfmap = reeds.io.get_dfmap(case=case, **kwargs)
    for key, val in dfmap.items():
        dfmap[key] = val.to_crs(crs)
    
    tech_access = [
        ('wind-ons', sw.GSw_SitingWindOns),
        ('upv', sw.GSw_SitingUPV),
    ]
    infiles = ['exog_cap', 'prescribed_builds']
    ncols = len(tech_access)
    nrows = len(infiles)

    dfin = {}
    plt.close()
    f,ax = plt.subplots(
        nrows, ncols, figsize=(4*ncols, 2.5*nrows), sharex=True, sharey=True,
        gridspec_kw={'hspace':0, 'wspace':0},
    )
    for row, infile in enumerate(infiles):
        for col, (tech, access) in enumerate(tech_access):
            fpath = Path(
                reeds.io.reeds_path, 'inputs', 'capacity_exogenous',
                f'{infile}_{tech}_{access}.csv'
            )
            if fpath.is_file():
                dfin[tech] = pd.read_csv(fpath)
            else:
                continue
            _ax = ax[row,col]
            _ax.set_title(f'{infile} {tech} ({access})', y=0.92)
            dfplot = (
                dfin[tech].loc[dfin[tech].year==year].groupby('sc_point_gid').capacity.sum()
                .to_frame()
            )
            dfplot = sitemap.merge(dfplot, on='sc_point_gid', how='right')
            dfmap['st'].plot(ax=_ax, facecolor='none', edgecolor='k', lw=0.2, zorder=1e6)
            dfmap['r'].plot(ax=_ax, facecolor='none', edgecolor='0.5', lw=0.1, zorder=1e5)
            dfplot.plot(
                ax=_ax, color=colors[tech], lw=0,
                markersize=(dfplot.capacity/dfplot.capacity.max()*markerscale),
            )
    for row in range(nrows):
        for col in range(ncols):
            ax[row,col].axis('off')
    return f, ax, dfin


def plot_existing_unitsize(
    case=None,
    level='transreg',
    techs=['gas-ct', 'gas-cc', 'nuclear'],
    year=2025,
    scale=1.5,
    binwidth=None,
    numbins=41,
):
    """
    """
    ### Parse inputs
    sw = reeds.io.get_switches(case)
    hierarchy = reeds.io.get_hierarchy(case)
    county2zone = reeds.io.get_county2zone(case)
    unitsize = pd.read_csv(
        os.path.join(
            reeds.io.reeds_path, 'inputs', 'plant_characteristics',
            f'unitsize_{sw.pras_unitsize_source}.csv'
        ),
        index_col='tech'
    ).MW.map(lambda x: [x])
    capcol = 'summer_power_capacity_MW'
    if case is None:
        dfunits = pd.read_csv(
            os.path.join(
                reeds.io.reeds_path, 'inputs', 'capacity_exogenous',
                'ReEDS_generator_database_final_EIA-NEMS.csv',
            )
        )
    else:
        dfunits = pd.read_csv(os.path.join(case, 'inputs_case', 'unitdata.csv'))
    dfunits['r'] = dfunits.FIPS.str.strip('p').map(county2zone)

    ### Subset to year, techs, and regions
    dfplot = dfunits.loc[
        (dfunits.StartYear <= year)
        & (dfunits.RetireYear > year)
        & (dfunits.tech.isin(techs))
    ].copy()
    dfplot['region'] = dfplot.r.map(hierarchy[level])

    ### Set up plot
    regions = hierarchy[level].unique()
    nrows, ncols, coords = reeds.reedsplots.layout_subplots(
        row_list=regions, col_list=techs,
    )
    ### Plot it
    plt.close()
    f,ax = plt.subplots(
        nrows, ncols, figsize=(ncols*scale*1.5, nrows*scale*0.5), sharex='col',
        gridspec_kw={'wspace':0.4, 'hspace':0.3}
    )
    for tech in techs:
        xmax = dfplot.loc[dfplot.tech==tech][capcol].max()
        for region in regions:
            _ax = ax[coords[region, tech]]
            df = dfplot.loc[(dfplot.tech==tech)&(dfplot.region==region), capcol]
            if not len(df):
                continue
            if binwidth is not None:
                bins = np.arange(0, xmax+0.00001, binwidth)
            elif numbins is not None:
                bins = np.linspace(0, xmax+0.00001, numbins)
            else:
                raise ValueError('Only one of binwidth and numbins should be provided')
            _ax.hist(df, bins=bins, color='C0')
            ## ATB
            for x in unitsize[tech]:
                _ax.axvline(x, c='C3', ls='--', lw=0.75)
            ymax = max(_ax.get_ylim()[1], 1)
            _ax.set_ylim(0, ymax)
            # ymax = max(_ax.get_ylim()[1], 10)
            # _ax.set_yscale('log')
            # _ax.set_ylim(0.5, ymax)
            if len(coords[region, tech]) == 2:
                if coords[region, tech][0] == 0:
                    x = max(unitsize[tech])
                    _ax.annotate(
                        f"ATB: {', '.join(sorted(set([str(i) for i in unitsize[tech]])))}",
                        xy=(x, ymax),
                        xytext=(2,-2), textcoords='offset points',
                        ha='left', va='top', color='C3',
                    )
            ## Median
            mean = df.agg('mean')
            _ax.axvline(mean, c='k', ls=':', lw=0.75)
            if len(coords[region, tech]) == 2:
                _ax.annotate(
                    f'{mean:.0f}',
                    xy=(mean, 0),
                    # xy=(mean, 0.5),
                    xytext=(2,2), textcoords='offset points',
                    ha='left', va='bottom', color='k',
                    path_effects=[pe.withStroke(linewidth=2.0, foreground='w', alpha=0.95)]
                )
    ## Formatting
    if (nrows == 1) and (ncols == 1):
        ax.set_title(tech, fontsize='x-large', weight='bold')
        ax.set_xlim(0)
        ax.xaxis.set_minor_locator(mpl.ticker.MultipleLocator(100))
        ax.set_ylabel(region, rotation=0, ha='right', va='center')
    elif (nrows > 1) and (ncols > 1):
        for col, tech in enumerate(techs):
            ax[0,col].set_title(tech, fontsize='x-large', weight='bold')
            ax[0,col].set_xlim(0)
            ax[0,col].xaxis.set_minor_locator(mpl.ticker.MultipleLocator(100))
        for row, region in enumerate(regions):
            ax[row,0].set_ylabel(region, rotation=0, ha='right', va='center')
        ax[-1,0].set_xlabel('Capacity [MW]', x=0, ha='left')
    else:
        ...
    reeds.plots.despine(ax)
    return f, ax, dfplot


def plot_regional_cost_difference(
    case=None,
    nicelabels={
        'CONSUME': 'Electrolyzer, DAC, steam methane reforming',
        'OGS': 'Oil-gas-steam',
        'LFILL': 'Landfill gas',
        'CSP': 'CSP',
        'PVB': '(including in PV/battery hybrid)',
        'GEO': 'Geothermal',
        'H2_FUEL_CELL': 'H2 Fuel Cell',
        'NG_FUEL_CELL': 'NG Fuel Cell'
    },
    cmap=plt.cm.RdBu_r,
    scale=4,
    vlim=50,
):
    dfmap = reeds.io.get_dfmap(case)
    ### Get data
    fpath = os.path.join(
        reeds.io.reeds_path, 'inputs', 'financials', 'reg_cap_cost_diff_default.csv',
    )
    dfin = pd.read_csv(fpath, index_col='r') * 100
    dfin.index = dfin.index.str.strip('p')
    if case is None:
        dfcounty = reeds.spatial.get_map('county', source='census')
        dfplot = dfcounty.merge(dfin, left_index=True, right_index=True)
    else:
        county2zone = reeds.io.get_county2zone(case)
        dfmean = dfin.copy()
        dfmean.index = dfmean.index.map(county2zone)
        dfmean = dfmean.groupby(level=0).mean()
        dfplot = dfmap['r'].merge(dfmean, left_index=True, right_index=True)
    ### Set up plot
    if vlim in [None, 0]:
        vlim = max(abs(dfin.min().min()), dfin.max().max())
    nrows, ncols, coords = reeds.plots.get_coordinates(dfin.columns, ncols=4)
    ### Plot it
    plt.close()
    f,ax = plt.subplots(
        nrows, ncols, figsize=(ncols*scale, nrows*scale*0.8),
        sharex=True, sharey=True, gridspec_kw={'wspace':0},
    )
    for column in dfin:
        _ax = ax[coords[column]]
        ## Data
        dfplot.plot(
            ax=_ax, column=column, vmin=-vlim, vmax=vlim, cmap=cmap,
        )
        ## States
        dfmap['st'].plot(ax=_ax, facecolor='none', edgecolor='k', lw=0.3)
        ## Formatting
        _ax.axis('off')
        _ax.set_title(
            '\n'.join([nicelabels.get(i, i.title()).replace('_',' ') for i in column.split('|')]),
            y=0.92,
        )
    reeds.plots.trim_subplots(ax, nrows, ncols, len(dfin.columns))
    ## center the maps in the bottom row
    nempty = nrows * ncols - len(dfin.columns)
    if nempty and nrows > 1:
        width = ax[0,0].get_position().width
        for col in range(ncols - nempty):
            pos = ax[-1,col].get_position()
            ax[-1,col].set_position(
                [pos.x0 + nempty * width / 2, pos.y0, pos.width, pos.height]
            )
    ## Colorbar
    cax, _, _ = reeds.plots.addcolorbarhist(
        f=f, ax0=ax[-1,1], data=dfplot[column].values,
        histcolor='w', histratio=0.01, vmin=-vlim, vmax=vlim,
        orientation='horizontal', cbarwidth=0.05, cbarheight=0.9, cbarhoffset=10,
        cbarbottom=-0.075, labelpad=2,
        title='Cost difference [%]',
        cmap=cmap,
    )
    return f, ax, dfplot


def plot_fuel_prices(tstart=2010, tend=2050, figsize=(9, 3.75), datayear=2025, alpha=0.4):
    dollaryear = datayear - 1
    bokehcolors = get_bokeh_colors()
    colors = {
        'Gas': bokehcolors['Gas-CC'],
        'Coal': bokehcolors['Coal'],
        'Uranium': bokehcolors['Nuclear'],
    }
    ## Get data
    dictin = {}
    for label in fuel_price_scenarios:
        for scen in fuel_price_scenarios[label]:
            dictin[label,scen] = pd.read_csv(
                os.path.join(
                    reeds.io.reeds_path, 'inputs', 'fuelprices',
                    fuel_price_scenarios[label][scen].format(datayear=datayear),
                ),
                index_col='year',
            ).mean(axis=1)

    ## Plot it
    plt.close()
    f,ax = plt.subplots(1, 3, figsize=figsize, sharex=True, sharey=True)
    for col, label in enumerate(fuel_price_scenarios.keys()):
        _ax = ax[col]
        scens = fuel_price_scenarios[label]
        if 'low' in scens and 'high' in scens:
            _ax.fill_between(
                dictin[label,'low'].index,
                dictin[label,'high'],
                dictin[label,'low'],
                lw=0, alpha=alpha, color=colors[label],
            )
        _ax.plot(
            dictin[label,'mid'].index,
            dictin[label,'mid'],
            color=colors[label],
        )
        ## Formatting
        _ax.annotate(
            label, (0.05, 0.98), xycoords='axes fraction', ha='left', va='top',
            weight='bold', color=colors[label], fontsize=14,
        )
        _ax.axvspan(tstart, datayear-1, color='0.95', zorder=-1)
        # _ax.axvline(datayear-1, c='C7', ls='--', lw=0.75)
    ## Formatting
    ax[0].set_ylabel(f'Fuel price [{dollaryear}$/MMBtu]')
    ax[0].set_ylim(0)
    ax[0].set_xlim(tstart, tend)
    ax[0].xaxis.set_major_locator(mpl.ticker.MultipleLocator(10))
    ax[0].xaxis.set_minor_locator(mpl.ticker.MultipleLocator(5))
    ax[0].yaxis.set_minor_locator(mpl.ticker.AutoMinorLocator(2))
    reeds.plots.despine(ax)
    return f, ax, dictin


def map_gas_price(
    plotyear=2035, datayear=2025, scale=3, cmap=cmocean.cm.rain,
    labelsize=8,
):
    dfmap = reeds.io.get_dfmap()
    ## Get data
    dictin = {}
    for scen in fuel_price_scenarios['Gas']:
        dictin[scen] = pd.read_csv(
            os.path.join(
                reeds.io.reeds_path, 'inputs', 'fuelprices',
                fuel_price_scenarios['Gas'][scen].format(datayear=datayear),
            ),
            index_col='year',
        ).loc[plotyear]
    vmin = min([df.min() for df in dictin.values()])
    vmax = max([df.max() for df in dictin.values()])

    ## Plot it
    plt.close()
    f,ax = plt.subplots(
        3, 1, figsize=(scale, scale*3*0.7), sharex=True, sharey=True,
        gridspec_kw={'hspace':-0.05},
    )
    for row, scen in enumerate(['high', 'mid', 'low']):
        _ax = ax[row]
        df = dfmap['cendiv'].copy()
        df['price'] = dictin[scen]
        dfmap['country'].plot(ax=_ax, facecolor='none', edgecolor='k', lw=0.8, zorder=1e7)
        df.plot(ax=_ax, facecolor='none', edgecolor='k', lw=0.2, zorder=1e6)
        df.plot(ax=_ax, column='price', vmin=vmin, vmax=vmax, cmap=cmap)
        ## Annotations
        for r, ds in df.iterrows():
            _ax.annotate(
                f'{ds.price:.1f}',
                (ds.geometry.centroid.x, ds.geometry.centroid.y),
                ha='center', va='center',
                fontsize=labelsize,
                # color=('k' if ds.price < vmid else 'w'),
                color='k',
                path_effects=[pe.withStroke(linewidth=1.8, foreground='w', alpha=0.8)],
                zorder=1e9,
            )
        _ax.annotate(
            f'{plotyear} {scen.title()}',
            (0.07, 0.1), xycoords='axes fraction',
            fontsize=labelsize*1.25,
        )
        ## Formatting
        _ax.axis('off')

    return f, ax, dictin


def plot_hvdc(case=None, crs='EPSG:5070', **kwargs):
    """Plot existing/planned HVDC lines and B2B converters"""
    ### Get maps for plot
    dfstates = reeds.spatial.get_map('state', source='census', crs=crs)
    dfmap = reeds.io.get_dfmap(case=case, **kwargs)

    ### Get HVDC lines
    hvdc = pd.concat({
        'existing': reeds.inputs.get_hvdc_lines('hvdc_existing.csv').set_index('name'),
        'planned': reeds.inputs.get_hvdc_lines('hvdc_planned-baseline.csv').set_index('name'),
    }, names=('group',)).to_crs(crs)
    hvdc.geometry = hvdc.buffer(hvdc.MW * 15)
    nicelabels = {
        'pacific_dc_intertie': 'Pacific DC Intertie',
        'square_butte': 'Square Butte',
        'cu': 'CU',
        'path_27': 'Path 27',
        'cross_sound_cable': 'Cross Sound Cable',
        'neptune_cable': 'Neptune Cable',
        'trans_bay_cable': 'Trans Bay Cable',
        'sunzia': 'SunZia',
        'transwestexpress': 'TransWestExpress',
    }
    offset = {
        'pacific_dc_intertie': (-10, 30),
        'square_butte': (0, 5),
        'cu': (-5, -5),
        'path_27': (5, -5),
        'cross_sound_cable': (10, 0),
        'neptune_cable': (5, -5),
        'trans_bay_cable': (-1, 5),
        'sunzia': (1, -10),
        'transwestexpress': (1, -10),
    }
    colors = {'existing': 'C3', 'planned': 'C1'}

    ### Get B2B converters
    fpath = Path(reeds.io.reeds_path, 'inputs', 'transmission', 'b2b_converters.csv')
    b2b = reeds.plots.df2gdf(pd.read_csv(fpath), crs=crs)
    ## Rotated half-filled marker for B2B
    t = mpl.transforms.Affine2D().rotate_deg(45)
    markerstyle = {
        'marker':mpl.markers.MarkerStyle('o', 'top', t),
        'markersize':10,
        'markerfacecolor':'0.9',
        'markerfacecoloralt':'0.7',
        'markeredgecolor':'k',
    }

    ### Plot it
    plt.close()
    f,ax = plt.subplots(figsize=(12,9))
    ## Background
    if (case is None) and ('GSw_ZoneSet' not in kwargs):
        dfstates.plot(ax=ax, facecolor='none', edgecolor='k', lw=0.5)
    else:
        dfmap['r'].to_crs(crs).plot(ax=ax, facecolor='none', edgecolor='0.7', lw=0.5)
        dfstates.plot(ax=ax, facecolor='none', edgecolor='k', lw=0.8)
        icolors = {
            'western': plt.cm.Pastel2(0),
            'eastern': plt.cm.Pastel2(1),
            'texas': plt.cm.Pastel2(2),
        }
        for interconnection, color in icolors.items():
            dfmap['interconnect'].loc[[interconnection]].to_crs(crs).plot(
                ax=ax, facecolor=color, edgecolor='none', zorder=-10, alpha=0.2,
            )
    ## HVDC
    for group, color in colors.items():
        hvdc.loc[group].plot(
            ax=ax, color=color, zorder=1e6,
            path_effects=[pe.withStroke(linewidth=0.7, foreground='w', alpha=1)],
        )
    for i, row in hvdc.iterrows():
        group, name = i
        label = f'{nicelabels.get(name,name)}\n{row.MW} MW'
        x, y = offset.get(name, (0, 0))
        ha = 'right' if x < 0 else ('left' if x > 0 else 'center')
        va = 'top' if y < 0 else ('bottom' if y > 0 else 'center')
        ax.annotate(
            label, (row.geometry.centroid.x, row.geometry.centroid.y),
            xytext=(x, y), textcoords='offset points', ha=ha, va=va,
            color=colors[group], fontsize=12, zorder=1e7,
            path_effects=[pe.withStroke(linewidth=4, foreground='w', alpha=1)],
        )
    ## B2B
    ax.plot(
        b2b.geometry.x.values, b2b.geometry.y.values,
        lw=0, alpha=1.0, **markerstyle,
    )
    ax.annotate(
        'B2B\nconverter', (b2b.iloc[0].geometry.x, b2b.iloc[0].geometry.y),
        xytext=(-7, 0), textcoords='offset points', ha='right', va='center',
        color='0.5', fontsize=12, zorder=1e7,
        path_effects=[pe.withStroke(linewidth=4, foreground='w', alpha=1)],
    )
    ax.axis('off')

    return f, ax, {'hvdc': hvdc, 'b2b': b2b}


def plot_voltage(case=None, crs='EPSG:5070', lw=1.5, legend=True, **kwargs):
    """Plot AC voltage between zones"""
    dfmap = reeds.io.get_dfmap(case=case, **kwargs)
    for key in ['r', 'st', 'country']:
        dfmap[key] = dfmap[key].to_crs(crs)

    hierarchy = reeds.io.get_hierarchy(case, **kwargs)
    dfplot = reeds.inputs.get_distances(case, **kwargs)
    dfplot = dfplot.loc[
        (dfplot.polarity == 'ac')
        & (dfplot.r.map(hierarchy.interconnect) == dfplot.rr.map(hierarchy.interconnect))
    ].copy()
    def _make_line(row):
        return shapely.LineString([[row.start_lon, row.start_lat], [row.end_lon, row.end_lat]])
    dfplot['geometry'] = dfplot.apply(_make_line, axis=1)
    dfplot = gpd.GeoDataFrame(dfplot, crs='EPSG:4326').to_crs(crs)

    colors = {138:'C3', 161:'C1', 230:'C8', 345:'C2', 500:'C0', 765:'C4'}
    ## Optional lighter version
    # colors = {
    #     138:'#e25856', 161:'#ff9a50', 230:'#caca5a',
    #     345:'#5fb45b', 500:'#5393c4', 765:'#aa87cb',
    # }

    plt.close()
    f,ax = plt.subplots()
    dfmap['r'].plot(ax=ax, facecolor='none', edgecolor='0.5', lw=0.15)
    dfmap['st'].plot(ax=ax, facecolor='none', edgecolor='k', lw=0.2)
    dfmap['country'].plot(ax=ax, facecolor='none', edgecolor='k', lw=0.3)
    for kv, color in colors.items():
        dfplot.loc[dfplot.voltage==kv].plot(ax=ax, lw=lw, color=color, alpha=1)
    ax.set_title(f"{len(dfmap['r'])} zones", y=0.9)
    ## Legend
    if legend:
        handles = [
            mpl.patches.Patch(facecolor=c, edgecolor='none', label=f'{kv} kV')
            for kv, c in colors.items()
        ]
        ax.legend(
            handles=handles,
            loc='lower left', ncol=2, bbox_to_anchor=(0.03, 0.03),
            frameon=False, fontsize=9,
            handletextpad=0.2, handlelength=0.4,
            columnspacing=0.6, labelspacing=0.2,
            labelcolor='linecolor',
        )
    ax.axis('off')

    return f, ax, dfplot


def map_supplycurves(
    case=None,
    tech=None,
    access='reference',
    cmap=cmocean.cm.rain,
    crs='EPSG:5070',
    include_techneutral_adder=True,
    dollaryear=2023,
    figsize=(12,9),
    f=None,
    ax=None,
    draw_lakes=True,
    draw_stats=True,
    dpi=None,
    markers=False,
    cols_out=[],
    title="",
    title_fontsize=None,
    title_fontweight=None,
    cbar_ticklabel_fontsize=20,
    cbar_title_fontsize=24,
    cbar_labelpad=2.1,
    draw_colorbar=True,
    vmax_default=1000.,
    plot_ac=True,
):
    """
    Returns an iterator over supply-curve columns. Use as follows:
        ```python
        plot_generator = map_supplycurves()
        while True:
            try:
                f, ax, df, setting = next(plot_generator)
                plt.savefig(figpath)
            except StopIteration:
                break
        ```

    Inputs:
    - case: If None, read defaults and use access; otherwise read from ReEDS case
    - tech: If None, read tech-neutral interconnection parameters
    - include_technuetral_adder: Adds inflation-adjusted GSw_TransIntraCost
    - draw_lakes: Include Great Lakes
    - draw_stats: Include supply-curve filepath and descriptive statistics
    - markers: Scatter plot if True (faster but looks worse, especially for sub-US)
    """
    ### Get inputs
    sw = reeds.io.get_switches(case)
    dfmap = reeds.io.get_dfmap(case=case)
    for key in dfmap:
        if dfmap[key].crs != crs:
            dfmap[key] = dfmap[key].to_crs(crs)
    ## If no tech, just plot transmission
    if tech in [None, 'land']:
        scpath = os.path.join(
            reeds.io.reeds_path, 'inputs', 'supply_curve',
            'interconnection_land.h5'
        )
        dfsc = reeds.io.read_h5_groups(scpath)
    elif tech == 'offshore':
        scpath = os.path.join(
            reeds.io.reeds_path, 'inputs', 'supply_curve',
            'interconnection_offshore.h5'
        )
        dfsc = reeds.io.read_h5_groups(scpath)
    else:
        if case is None:
            scpath = os.path.join(
                reeds.io.reeds_path, 'inputs', 'supply_curve',
                f'supplycurve_{tech}-{access}.csv'
            )
        else:
            scpath = os.path.join(case, 'inputs_case', f'supplycurve_{tech}.csv')
        dfsc = reeds.io.assemble_supplycurve(scpath, case=case, drop_extra=False)
        # convert upv capacity from dc to ac
        if plot_ac and tech == 'upv':
            scalars = reeds.io.get_scalars(case=case)
            dfsc['capacity'] /= float(scalars.ilr_utility)
        if 'latitude' not in dfsc:
            sitemap = reeds.io.get_sitemap(geo=True).to_crs(crs)
            dfsc = gpd.GeoDataFrame(
                dfsc.merge(sitemap, left_index=True, right_index=True, how='left'),
                crs=crs,
            )
        # dfsc = reeds.plots.df2gdf(
        #     reeds.io.assemble_supplycurve(scpath, case=case, drop_extra=False),
        #     crs=crs,
        # )
    if 'geometry' not in dfsc:
        dfsc = reeds.plots.df2gdf(dfsc, crs=crs)
    ## Extra plot settings
    if draw_lakes:
        greatlakes = gpd.read_file(
            os.path.join(reeds.io.reeds_path, 'inputs', 'shapefiles', 'greatlakes.gpkg'),
        ).to_crs(crs)
    if include_techneutral_adder:
        inflatable = reeds.io.get_inflatable()
        costadder = float(sw.GSw_TransIntraCost) * inflatable[2004, dollaryear]
    else:
        costadder = 0
    ## Convert from points to polygons if desired
    if not markers:
        dfsc = reeds.spatial.site2poly_buffer(dfsc)

    ###### Format inputs
    ## Use 4.5 for limited access wind-ofs
    ms = {
        ('wind-ofs', 'open'): 4.1,
        ('wind-ofs', 'reference'): 4.1,
        ('wind-ofs', 'limited'): 4.5,
    }.get((tech, access), 2.65)

    defaults = {'vmin':0., 'vmax':2000., 'scale':1, 'background':True, 'nbins':101, 'costadder':0}
    settings = {
        'capacity': {
            'label':'Capacity [MW]',
            'vmax':{
                'upv':5000., 'wind-ons':342., 'wind-ofs':530.,
                'geohydro':700., 'egs':2000., 'csp':4900.,
            }.get(tech, vmax_default),
            'background':False,
            ## For onshore wind, align nbins with number of 6 MW turbines
            'nbins': {'wind-ons':342 // 6 + 1}.get(tech, 101),
        },
        'capital_adder_per_mw': {'label':'Site cost adder [$/kW]', 'scale':1e-3},
        'cf': {'label':'Capacity factor (AC) [%]', 'scale':100, 'vmax':55},
        'class': {'label':'Resource class [.]', 'vmax':10.},
        'cost_poi_usd_per_mw': {'label':'Substation cost [$/kW]', 'scale':1e-3},
        'cost_reinforcement_usd_per_mw': {'label':'Reinforcement cost [$/kW]', 'scale':1e-3},
        'cost_spur_usd_per_mw': {'label':'Spur cost [$/kW]', 'scale':1e-3},
        'cost_total_trans_usd_per_mw': {
            'label':'Interconnection cost [$/kW]',
            'scale':1e-3,
            'costadder':costadder,
        },
        'supply_curve_cost_per_mw': {
            'label':'Supply-curve cost [$/kW]',
            'scale':1e-3,
            'costadder':costadder,
        },
        'dist_reinforcement_km': {'label':'Reinforcement distance [km]', 'vmax':900.},
        'dist_spur_km': {'label':'Spur distance [km]', 'vmax':900.},
        ## Specific to offshore
        'cost_export_usd_per_mw': {'label':'Export cable cost [$/kW]', 'scale':1e-3},
        'dist-export_km': {'label':'Export cable distance [km]'},
    }

    if isinstance(cols_out, str):
        cols_out = [cols_out]
    if cols_out:
        settings = {k: settings[k] for k in cols_out if k in settings}

    for col in settings:
        setting = {**defaults, **settings[col]}
        if col not in dfsc:
            print(f"{col} is not in the supply curve table")
            continue
        ## Scale if necessary
        dfplot = dfsc.copy()
        dfplot[col] = dfplot[col] * setting['scale'] + setting['costadder']
        ### Plot it
        if ax is None:
            plt.close()
            f,ax = plt.subplots(figsize=figsize, dpi=dpi)
        elif f is None:
            f = ax.figure
        ## Background
        if setting['background']:
            dfmap['r'].plot(ax=ax, facecolor='C7', edgecolor='none', lw=0.3, zorder=-1e6)
        dfmap['r'].plot(ax=ax, facecolor='none', edgecolor='k', lw=0.3, zorder=1e6)
        dfmap['st'].plot(ax=ax, facecolor='none', edgecolor='k', lw=0.5, zorder=2e6)
        if draw_lakes:
            greatlakes.plot(ax=ax, edgecolor='#2CA8E7', facecolor='#D3EFFA', lw=0.2, zorder=-1)
        ## Map of data
        dfplot.plot(
            ax=ax,
            column=col,
            cmap=cmap,
            marker=('s' if markers else None),
            markersize=(ms if markers else None),
            lw=0,
            legend=False,
            vmin=setting['vmin'],
            vmax=setting['vmax'],
        )
        ## Annotation
        if draw_stats:
            ax.set_title(scpath, fontsize='small', y=0.97)
            note = str(dfplot[col].describe().round(1))
            note = note[:note.index('\nName')]
            ax.annotate(
                note, (0.06, 0.06), xycoords='axes fraction',
                ha='left', va='bottom', fontsize=10, fontfamily='monospace',
            )
        if title:
            ax.set_title(
                title, y=0.97, fontsize=title_fontsize, fontweight=title_fontweight,
            )
        ## Colorbar-histogram
        if draw_colorbar:
            plots.addcolorbarhist(
                f=f, ax0=ax, data=dfplot[col].values,
                title=setting['label'], cmap=cmap,
                vmin=setting['vmin'], vmax=setting['vmax'],
                orientation='horizontal', labelpad=cbar_labelpad, cbarbottom=-0.06,
                cbarheight=0.7, log=False,
                nbins=setting['nbins'],
                histratio=2,
                ticklabel_fontsize=cbar_ticklabel_fontsize,
                title_fontsize=cbar_title_fontsize,
                extend='neither',
            )
        ## Formatting
        ax.axis('off')
        yield f, ax, dfplot, col


#%%### Procedure
if __name__ == '__main__':
    #%% Argument inputs
    parser = argparse.ArgumentParser(
        description='Check inputs.gdx parameters against objective_function_params.yaml',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument('case', help='ReEDS/runs/{case} directory')
    parser.add_argument(
        '--write', '-w', choices=['pdf', 'png', 'ppt', 'pptx'], default='png',
        help='Output format (png or pptx)')
    args = parser.parse_args()
    case = args.case
    write = args.write

    # #%% Inputs for testing
    # case = os.path.join(reeds.io.reeds_path, 'runs', 'v20260624_raM0_USA_fast')
    # interactive = True
    # write = 'png'

    #%% Create output container
    suffix = write.strip('.')
    if suffix in ['pdf', 'png']:
        savepath = os.path.join(case, 'outputs', 'figures', 'inputs')
        os.makedirs(savepath, exist_ok=True)

        def saveit(savename):
            outpath = os.path.join(savepath, savename.lower().replace(' ', '-') + f'.{suffix}')
            plt.savefig(outpath)
            print(outpath)
            if interactive:
                plt.show()

    elif suffix in ['ppt', 'pptx']:
        savepath = os.path.join(case, 'outputs', 'figures', 'inputs.pptx')
        prs = reeds.report_utils.init_pptx()
        def saveit(savename, **kwargs):
            reeds.report_utils.add_to_pptx(savename, prs=prs, **kwargs)
            if interactive:
                plt.show()


    #%% Plots
    sw = reeds.io.get_switches(case)

    ### Scheduled outage rates
    try:
        f, ax, df = plot_outage_scheduled(case)
        saveit('outage_scheduled')
    except Exception:
        print(traceback.format_exc())

    ### Demand, PV, and wind profiles
    colors = {'demand':'k', 'pv':'C1', 'wind':'C0'}
    for datum in colors:
        ## Daily max/mean/min for all RA weather years for a single datum
        try:
            f, ax, df = plot_profile(case, datum=datum, color=colors[datum])
            saveit(f"{datum}{'_lastyear' if datum in ['demand','load'] else ''}_ra")
        except Exception:
            print(traceback.format_exc())

        ## Daily max/mean/min plus hourly squiggle for the representative year(s)
        try:
            f, ax, df = plot_profile(
                case,
                datum=datum,
                color=colors[datum],
                hourly=True,
                weatheryears=[int(y) for y in sw.GSw_HourlyWeatherYears.split('_')],
                figsize=(13.33, 4),
            )
            saveit(f"{datum}{'_lastyear' if datum in ['demand','load'] else ''}_rep")
        except Exception:
            print(traceback.format_exc())

    ## Daily max/mean/min for all RA weather years for demand, PV, and wind
    try:
        plt.close()
        f,ax = plt.subplots(len(colors), 1, figsize=(5, 3.75), sharex=True)
        for row, (datum, color) in enumerate(colors.items()):
            plot_profile(case, datum=datum, color=color, ax=ax[row], yscale_zero=False)
        ## Formatting
        ax[0].set_ylabel('Demand\n[GW]', color=colors['demand'])
        ax[1].set_ylabel('PV CF\n[%]', color=colors['pv'])
        ax[2].set_ylabel('Wind CF\n[%]', color=colors['wind'])
        cfmax = max(ax[1].get_ylim()[1], ax[2].get_ylim()[1])
        for row in [1, 2]:
            ax[row].set_ylim(0, cfmax)
        saveit(f"{','.join(colors.keys())}_ra")
    except Exception:
        print(traceback.format_exc())

    ## Weather years and model years for demand
    try:
        f, ax, df = plot_modelyears_weatheryears(case)
        saveit('demand,pv,wind_modelyears_weatheryears')
    except Exception:
        print(traceback.format_exc())

    ### Existing units
    ## Scatter map
    try:
        f, ax, df = plot_units_existing(case=case)
        saveit('Existing capacity')
    except Exception:
        print(traceback.format_exc())

    try:
        f, ax, df = plot_exog_prescribed_cap(case=case)
        saveit('Exog and prescribed capacity')
    except Exception:
        print(traceback.format_exc())

    ## Size distribution
    try:
        f, ax, df = plot_existing_unitsize(case=case)
        saveit('Unit size distribution')
    except Exception:
        print(traceback.format_exc())

    ### Regional cost differences
    try:
        f, ax, df = plot_regional_cost_difference(case=case)
        saveit('Regional cost differences')
    except Exception:
        print(traceback.format_exc())

    ### Fuel prices
    try:
        f, ax, df = plot_fuel_prices()
        saveit('Fuel prices')
    except Exception:
        print(traceback.format_exc())

    try:
        f, ax, df = map_gas_price()
        saveit('Gas prices')
    except Exception:
        print(traceback.format_exc())

    ### Existing/planned HVDC lines and B2B converters
    try:
        f, ax, df = plot_hvdc(case)
        saveit('HVDC and B2B')
    except Exception:
        print(traceback.format_exc())

    ### Interzonal AC transmission voltage
    try:
        f, ax, df = plot_voltage(case)
        saveit('AC voltage')
    except Exception:
        print(traceback.format_exc())

    ### Supply curves
    extras = (True if 'usa' in sw.GSw_Region.lower() else False)
    try:
        for tech in [None, 'upv', 'wind-ons', 'wind-ofs', 'egs']:
            plot_generator = map_supplycurves(
                case=case,
                tech=tech,
                draw_lakes=extras,
                draw_stats=extras,
            )
            while True:
                try:
                    f, ax, df, col = next(plot_generator)
                    saveit(f"Supplycurve {tech} {col}")
                except StopIteration:
                    break
    except Exception:
        print(traceback.format_exc())


    #%% Save the powerpoint file if necessary
    if write.strip('.') in ['ppt', 'pptx']:
        print(f'\ninput_plots.py results saved to:\n{savepath}')
        prs.save(savepath)
