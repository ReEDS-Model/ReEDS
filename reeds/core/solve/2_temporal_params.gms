*=============================================
* -- Load representative and stress period inputs --
*=============================================

set st_szn_stresspeak(st,allszn) "seasons that are one of the state own peak-load stress periods" ;
parameter peak_ccseason(r,ccseason,allt) "--MW-- busbar peak demand by region, season, year" ;

* Replace last solve year's data with the representative (or PCM) periods
$gdxin inputs_case%ds%%temporal_inputs%.gdx
$loadDCR h_rep=set_h szn_rep=set_szn actualszn
$loadDCR h_preh h_szn h_szn_start h_szn_end nexth
* Inter-seasonal storage level (e.g. H2), which uses h_actualszn and nexth_actualszn,
* is only tracked over actual ("energy") periods, not stress periods
$loadDCR h_actualszn szn_actualszn nexth_actualszn nextpartition
$loadDCR hours numpartitions numhours_nexth frac_h_quarter_weights frac_h_ccseason_weights
$loadDCR canmexload outage_forced_h outage_scheduled_h dr_shed_out
$loadDCR cf_in cf_hyd cap_hyd_szn_adj opres_periods hour_szn_group
$loadDCR flex_frac_load dr_shape_gen dr_shape_load
$loadDCR dr_shift_discharge_frac dr_shift_charge_frac dr_shift_energy_hours
$loadDCR load_allyear h_ccseason_prm peak_ccseason peak_h gasprice_adj_r gasprice_adj_cendiv
$ifthene.canada_load %GSw_Canada% == 1
$loadDCR can_imports_szn_frac can_exports_h_frac
$endif.canada_load
$ifthen.climatewater_load %GSw_ClimateWater% == 1
$loadDCR watsa_climate
$endif.climatewater_load
$gdxin

* Add this solve year's stress periods to the hourly tables
$gdxin inputs_case%ds%stress%stress_year%.gdx
$loadDCR h_stress=set_h szn_stress=set_szn st_szn_stresspeak prm_year
$loadDCM h_preh h_szn h_szn_start h_szn_end nexth
$loadDCM hours frac_h_quarter_weights frac_h_ccseason_weights
$loadDCM outage_forced_h outage_scheduled_h dr_shed_out cf_in cf_hyd cap_hyd_szn_adj
$loadDCM dr_shape_gen dr_shape_load
$loadDCM dr_shift_discharge_frac dr_shift_charge_frac dr_shift_energy_hours load_allyear
$gdxin


*=============================================
* -- Timeslices and seasons --
*=============================================

* The h set contains h_rep and h_stress; the szn set containts szn_rep and szn_stress
h(allh) = no ;
h(allh)$[h_rep(allh)] = yes ;
h(allh)$[h_stress(allh)] = yes ;

h_htype(h,htype) = no ;
h_htype(h,"rep")$h_rep(h) = yes ;
h_htype(h,"stress")$h_stress(h) = yes ;

szn(allszn) = no ;
szn(allszn)$[szn_rep(allszn)] = yes ;
szn(allszn)$[szn_stress(allszn)] = yes ;

Set
nextszn(actualszn,actualszn) "Mapping between one actual period (actualszn) and the next"
/
$offlisting
$ondelim
$include inputs_case%ds%nextszn.csv
$offdelim
$onlisting
/
;

* Record the stress periods for each model year
h_t(allh,t)$[tmodel(t)] = no ;
h_t(h,t)$[tmodel(t)] = yes ;

szn_t(allszn,t)$[tmodel(t)] = no ;
szn_t(szn,t)$[tmodel(t)] = yes ;

h_stress_t(allh,t)$[h_stress(allh)$tmodel(t)] = no ;
h_stress_t(h,t)$[h_stress(h)$tmodel(t)] = yes ;

szn_stress_t(allszn,t)$[szn_stress(allszn)$tmodel(t)] = no ;
szn_stress_t(szn,t)$[szn_stress(szn)$tmodel(t)] = yes ;

h_szn_t(allh,allszn,t)$[h_szn(allh,allszn)$tmodel(t)] = no ;
h_szn_t(h,szn,t)$[h_szn(h,szn)$tmodel(t)] = yes ;

$offOrder
set starting_hour(allh) "starting hour without tz adjustments"
    final_hour(allh)    "final hour without tz adjustments"
;

* find the minimum and maximum ordinal of modeled hours within each season
starting_hour(allh) = no ;
starting_hour(h)$[sum{szn,h_szn(h,szn)$(smin(hh$h_szn(hh,szn),ord(hh))=ord(h)) }] = yes ;

final_hour(allh) = no ;
final_hour(h)$[sum{szn,h_szn(h,szn)$(smax(hh$h_szn(hh,szn),ord(hh))=ord(h)) }] = yes ;

* note summing over szn to find the minimum/maximum ordered hour within that season
starting_hour_nowrap(allh) = no ;
starting_hour_nowrap(h)$[sum{szn, h_szn_start(szn,h) }$(not Sw_HourlyWrap)] = yes ;

final_hour_nowrap(allh) = no ;
final_hour_nowrap(h)$[sum{szn, h_szn_end(szn,h) }$(not Sw_HourlyWrap)] = yes ;

$onOrder


hours_t(allh,t)$tmodel(t) = 0 ;
hours_t(h,t)$tmodel(t) = hours(h) ;

rps_hours(allh,st,htype) = 0 ;
* For representative periods, rps_hours is the same as hours
rps_hours(h,st,"rep")$h_rep(h) = hours(h) ;
* For Sw_StateRPS_Stress=1, all stress hours are equally weighted
rps_hours(h,st,"stress")$[h_stress(h)$(Sw_StateRPS_Stress=1)] = %GSw_HourlyChunkLengthStress% ;
* For Sw_StateRPS_Stress=2, only hours that are in the state's own peak-load stress days are weighted
rps_hours(h,st,"stress")$[h_stress(h)$(Sw_StateRPS_Stress=2)
                          $sum{allszn$h_szn(h,allszn), st_szn_stresspeak(st,allszn) }] = %GSw_HourlyChunkLengthStress% ;

* Store stress-period rps_hours by model year since stress periods change across years (used in report.gms)
rps_hours_t(allh,st,htype,t)$tmodel(t) = 0 ;
rps_hours_t(h,st,"stress",t)$tmodel(t) = rps_hours(h,st,"stress") ;

parameter numdays(allszn) "--number of days-- number of days for each season" ;
numdays(allszn) = 0 ;
numdays(szn) = sum{h$h_szn(h,szn),hours(h) } / 24 ;


szn_quarter_weights(allszn,quarter) = 0 ;
szn_quarter_weights(szn,quarter) =
    sum{h$h_szn(h,szn), frac_h_quarter_weights(h,quarter) }
    / sum{h$h_szn(h,szn), 1} ;

szn_ccseason_weights(allszn,ccseason) = 0 ;
szn_ccseason_weights(szn,ccseason) =
    sum{h$h_szn(h,szn), frac_h_ccseason_weights(h,ccseason) }
    / sum{h$h_szn(h,szn), 1} ;

hours_daily(allh) = 0 ;
hours_daily(h_rep) = %GSw_HourlyChunkLengthRep% ;
hours_daily(h_stress) = %GSw_HourlyChunkLengthStress% ;


*===============================================
* -- Climate Adjustments to Transmission --
*===============================================

trans_cap_delta(allh,t) = 0 ;
trans_cap_delta(h,t) = 
    climate_heuristics_finalyear('trans_summer_cap_delta') * climate_heuristics_yearfrac(t)
    * sum{quarter$sameas(quarter,"summer"), frac_h_quarter_weights(h,quarter) };


*=============================================
* -- Mexico and Canada --
*=============================================

$ifthene.Canada %GSw_Canada% == 1
can_imports_szn(r,allszn,t) = 0 ;
can_imports_szn(r,szn,t) = can_imports(r,t) * can_imports_szn_frac(szn) ;
can_exports_h(r,allh,t) = 0 ;
can_exports_h(r,h,t)$[hours(h)] = can_exports(r,t) * can_exports_h_frac(h) / hours(h) ;

$endif.Canada

* zero Canada exports when Canada is not modeled
can_imports_szn(r,szn,t)$[Sw_Canada=0] = 0 ;
can_exports_h(r,h,t)$[Sw_Canada=0] = 0 ;


*=============================================
* -- Air quality policies --
*=============================================

h_weight_csapr(allh) = 0 ;
h_weight_csapr(h) =
    sum{quarter, frac_h_quarter_weights(h,quarter) * quarter_weight_csapr(quarter) } ;


*==================================================
* -- Availability (forced and scheduled outages) --
*==================================================


* Infer some forced outage rates from parent techs
outage_forced_h(i,r,h)$pvb(i) = outage_forced_h("battery_li",r,h) ;
outage_forced_h(i,r,h)$geo(i) = outage_forced_h("geothermal",r,h) ;

outage_forced_h(i,r,h)$[i_water_cooling(i)$Sw_WaterMain] =
    sum{ii$ctt_i_ii(i,ii), outage_forced_h(ii,r,h) } ;

* Upgrade plants assume the same forced outage rate as what they're upgraded to
outage_forced_h(i,r,h)$upgrade(i) = sum{ii$upgrade_to(i,ii), outage_forced_h(ii,r,h) } ;


* Infer some scheduled outage rates from parent techs
outage_scheduled_h(i,h)$pvb(i) = outage_scheduled_h("battery_li",h) ;
outage_scheduled_h(i,h)$geo(i) = outage_scheduled_h("geothermal",h) ;

outage_scheduled_h(i,h)$[i_water_cooling(i)$Sw_WaterMain] =
    sum{ii$ctt_i_ii(i,ii), outage_scheduled_h(ii,h) } ;

* Upgrade plants assume the same scheduled outage rate as what they're upgraded to
outage_scheduled_h(i,h)$upgrade(i) = sum{ii$upgrade_to(i,ii), outage_scheduled_h(ii,h) } ;

* Calculate availability (includes forced and scheduled outage rates)
avail(i,r,allh) = 0 ;
avail(i,r,h)$valcap_ir(i,r) = 1 ;

avail(i,r,h)$[valcap_ir(i,r)] = (1 - outage_forced_h(i,r,h)) * (1 - outage_scheduled_h(i,h)) ;


*=============================================
* -- DR Shed --
*=============================================

* Written by hourly_writetimeseries.py

* DR Shed resources are only available during stress periods
avail(i,r,h)$[dr_shed(i)$h_rep(h)] = 0 ;
avail(i,r,h)$[dr_shed(i)$h_stress(h)] = dr_shed_out(i,r,h) ;

*upgrade plants assume the same availability of what they are upgraded to
avail(i,r,h)$[upgrade(i)$valcap_i(i)] = sum{ii$upgrade_to(i,ii), avail(ii,r,h) } ;

* In eq_reserve_margin, thermal outages are captured through the PRM rather than through
* forced/scheduled outages. If GSw_PRM_StressOutages is not true,
* set the availability of thermal generator to 1 during stress periods.
avail(i,r,h)
    $[h_stress(h)$valcap_ir(i,r)$(Sw_PRM_StressOutages=0)
    $(not vre(i))$(not hydro(i))$(not storage(i))$(not consume(i))
    ] = 1 ;

* Geothermal is currently the only tech where derate_geo_vintage(i,v) != 1.
* If other techs with a non-unity vintage-dependent derate are added, avail(i,r,h) may need to be
* multiplied by derate_geo_vintage(i,v) in additional locations throughout the model.
* Divide by (1 - outage rate) (i.e. avail) since geothermal_availability is defined
* as the total product of derate_geo_vintage(i,v) * avail(i,r,h).
derate_geo_vintage(i,initv)$[geo(i)$valcap_iv(i,initv)] =
    geothermal_availability
    / (sum{(r,h)$valcap_ir(i,r), avail(i,r,h) * hours(h) }
       / sum{(r,h)$valcap_ir(i,r), hours(h) }) ;

seas_cap_frac_delta(i,v,r,allszn,t) = 0 ;
seas_cap_frac_delta(i,v,r,szn,t)$valcap(i,v,r,t) =
    sum{quarter, szn_quarter_weights(szn,quarter) * quarter_cap_frac_delta(i,v,r,quarter,t) } ;


*=============================================
* -- Hydrogen --
*=============================================

* assign hydrogen demand by region and timeslice
* we assumed demand is flat, i.e., timeslices w/ more hours 
* have more demand in metric tons but the same rate in metric tons/hour
h2_exogenous_demand_regional(r,p,allh,t) = 0 ;
h2_exogenous_demand_regional(r,p,h,t)$[tmodel_new(t)$h2_share(r,t)]
    = h2_share(r,t) * h2_exogenous_demand(p,t) / 8760 ;


*=============================================
* -- Capacity factor --
*=============================================


cf_in(i,c,r,h)$[i_water_cooling(i)$Sw_WaterMain] =
  sum{ii$ctt_i_ii(i,ii), cf_in(ii,c,r,h) } ;

*initial assignment of capacity factors
cf_rsc(i,c,v,r,allh,t)$i_c(i,c) = 0 ;
cf_rsc(i,c,v,r,h,t)$[cf_in(i,c,r,h)$cf_tech(i)$valcap(i,v,r,t)] = cf_in(i,c,r,h) ;

* Written by reeds/input_processing/hourly_writetimeseries.py


*Upgraded hydro parameters:
* By default, capacity factors for upgraded hydro techs use what we upgraded from.
cf_hyd(i,szn,r,t)$[upgrade(i)$(hydro(i) or psh(i))] =
    sum{ii$upgrade_from(i,ii), cf_hyd(ii,szn,r,t) } ;

* dispatchable hydro has a separate constraint for seasonal generation which uses m_cf_szn
cf_rsc(i,c,v,r,h,t)$[hydro(i)$valcap(i,v,r,t)$i_c(i,c)] = sum{szn$h_szn(h,szn), cf_hyd(i,szn,r,t) } ;

cf_rsc(i,c,v,r,h,t)$[rsc_i(i)$(sum{tt, capacity_exog(i,v,r,tt) })] =
        cf_rsc(i,c,"init-1",r,h,t) ;

* For cap_hyd_szn_adj, which only applies to dispatchable hydro or upgraded disp hydro with added pumping, we first try using the from-tech, but if that is
* not available we use to to-tech, and if not that either we just use 1.
cap_hyd_szn_adj(i,szn,r)$[upgrade(i)$(hydro_d(i) or psh(i))] =
    sum{ii$upgrade_from(i,ii), cap_hyd_szn_adj(ii,szn,r) } ;
cap_hyd_szn_adj(i,szn,r)$[upgrade(i)$hydro_d(i)$(not cap_hyd_szn_adj(i,szn,r))] =
    sum{ii$upgrade_to(i,ii), cap_hyd_szn_adj(ii,szn,r) } ;
cap_hyd_szn_adj(i,szn,r)$[upgrade(i)$hydro_d(i)$(not cap_hyd_szn_adj(i,szn,r))] = 1 ;


* do not apply "avail" for hybrid PV+battery because "avail" represents the battery availability
m_cf(i,c,v,r,allh,t)$i_c(i,c) = 0 ;
m_cf(i,c,v,r,h,t)$[i_c(i,c)$cf_tech(i)$valcap(i,v,r,t)$cf_rsc(i,c,v,r,h,t)$cf_adj_t(i,c,v,t)] =
    cf_rsc(i,c,v,r,h,t)
    * cf_adj_t(i,c,v,t)
    * (avail(i,r,h)$[not pvb(i) and not hydro(i)] + 1$(pvb(i) or hydro(i)) );

* can remove capacity factors for new vintages that have not been introduced yet
m_cf(i,c,newv,r,h,t)$[not sum{tt$(yeart(tt) <= yeart(t)), ivt(i,newv,tt ) }$valcap(i,newv,r,t)$m_cf(i,c,newv,r,h,t)] = 0 ;

* doing this before calculating m_cf_szn to make sure
* m_cf_szn does not get populated with very small values
m_cf(i,c,v,r,h,t)$[i_c(i,c)$(not valcap(i,v,r,t))] = 0 ;
m_cf(i,c,v,r,h,t)$[(m_cf(i,c,v,r,h,t)<0.01)$valcap(i,v,r,t)] = 0 ;
m_cf(i,c,v,r,h,t)$[cf_tech(i)$valcap(i,v,r,t)$m_cf(i,c,v,r,h,t)] = round(m_cf(i,c,v,r,h,t),3) ;

* Remove capacity when there is no corresponding capacity factor
m_capacity_exog(i,v,r,t)$[initv(v)$cf_tech(i)$(not sum{(h,c)$i_c(i,c), m_cf(i,c,v,r,h,t) })] = 0 ;

* Average CF by season
m_cf_szn(i,v,r,allszn,t) = 0 ;
m_cf_szn(i,v,r,szn,t)$[cf_tech(i)$valcap(i,v,r,t)$(hydro_d(i) or hyd_add_pump(i))] =
    sum{(h,c)$[h_szn(h,szn)$i_c(i,c)], hours(h) * m_cf(i,c,v,r,h,t) }
    / sum{h$h_szn(h,szn), hours(h) } ;

* adding upgrade techs for hydro
m_cf_szn(i,v,r,szn,t)
    $[cf_tech(i)$upgrade(i)$valcap(i,v,r,t)$(hydro_d(i) or psh(i))]
    = sum{ii$upgrade_from(i,ii), m_cf_szn(ii,v,r,szn,t) } ;

m_cf_szn(i,v,r,szn,t)
    $[cf_tech(i)$upgrade(i)$valcap(i,v,r,t)$hydro_d(i)$(not m_cf_szn(i,v,r,szn,t))]
    = sum{ii$upgrade_to(i,ii), m_cf_szn(ii,v,r,szn,t) } ;

m_cf_szn(i,v,r,szn,t)
    $[cf_tech(i)$upgrade(i)$valcap(i,v,r,t)$hydro_d(i)$(not m_cf_szn(i,v,r,szn,t))]
    = 1 ;

* Calculate daytime hours (for PVB) based on hours with nonzero PV CF
dayhours(allh) = 0 ;
dayhours(h)$[sum{(i,c,v,r,t)$[pv(i)$valgen(i,v,r,t)$i_c(i,c)], m_cf(i,c,v,r,h,t)}] = yes ;


*=====================================================================================
* -- Cooling Water Initialization, Seasonal Distribution, & Climate Adjustment -- 
*=====================================================================================

* Initialize water capacity based on water requirements of existing fleet in base year. 
* We conservatively assume plants have enough water available to operate up to a 
* 100% capacity factor, or to operate at full capacity at any time of the year.
if(%cur_year% = sum{t$tfirst(t), yeart(t) },
    wat_supply_init(wst,r) = sum{(i,v,h,t)$[h_rep(h)$valcap(i,v,r,t)$initv(v)$i_wst(i,wst)$tfirst(t)],
                                hours(h)
                                * (sum{w$i_w(i,w), m_capacity_exog(i,v,r,t) * water_rate(i,w)}) 
                                * (1 + sum{szn, h_szn(h,szn) * seas_cap_frac_delta(i,v,r,szn,t)})
                                } / 1E6 ;

    m_watsc_dat(wst,"cap",r,t)$tmodel_new(t) = wat_supply_new(wst,"cap",r) + wat_supply_init(wst,r) ;

* --- Climate Impacts: Cooling Water Capacity ---
$ifthen.climatewater %GSw_ClimateWater% == 1
* Update water supply curve with annually-varying water supply. Multiplier is applied to (wat_supply_new + wat_supply_init).
* NOTE: Only the capacity changes, not the cost
    m_watsc_dat(wst,"cap",r,t)$[wst_climate(wst)$tmodel_new(t)$(yeart(t)>=Sw_ClimateStartYear)
                               ] $= sum{allt$att(allt,t), 
                                       m_watsc_dat(wst,"cap",r,t) * wat_supply_climate(wst,r,allt) } ;
* If wst is in wst_climate but does not have data in input file, assign its multiplier to the fsu multiplier
    m_watsc_dat(wst,"cap",r,t)$[wst_climate(wst)$tmodel_new(t)$(yeart(t)>=Sw_ClimateStartYear)
                               $sum{allt$att(allt,t), (not wat_supply_climate(wst,r,allt)) }
                               ] $= sum{allt$att(allt,t), 
                                       m_watsc_dat(wst,"cap",r,t) * wat_supply_climate('fsu',r,allt) } ;
$endif.climatewater
) ;

* Initialize seasonal distribution factors for new unappropriated water access
watsa(wst,r,allszn,t) = 0 ;
watsa(wst,r,szn,t)$[tmodel_new(t)$Sw_WaterMain] =
    sum{quarter,
        szn_quarter_weights(szn,quarter) * watsa_temp(wst,r,quarter) } ;

* update seasonal distribution factors for water sources other than fresh surface unappropriated
* and also fsu with missing data
watsa(wst,r,szn,t)$[(not sum{sznn, watsa(wst,r,sznn,t)})$tmodel_new(t)$Sw_WaterMain] = 
    round(numdays(szn)/365 , 4) ;

* --- Climate Impacts: Cooling Water Seasonal Distribution --- 
$ifthen.climatewater %GSw_ClimateWater% == 1
* Update seasonal distribution factors for fsu; other water types are unchanged
* Use the sparse assignment $= to make sure we don't assign zero to wst's not included in watsa_climate
watsa(wst,r,szn,t)$[wst_climate(wst)$tmodel_new(t)$(yeart(t)>=Sw_ClimateStartYear)
                   $Sw_WaterMain
                   ] $= sum{allt$att(allt,t), watsa_climate(wst,r,szn,allt) };
* If wst is in wst_climate but does not have data in input file, assign its multiplier to the fsu multiplier
watsa(wst,r,szn,t)$[wst_climate(wst)$tmodel_new(t)$(yeart(t)>=Sw_ClimateStartYear)
                   $sum{allt$att(allt,t), (not watsa_climate(wst,r,szn,allt)) }
                   $Sw_WaterMain
                   ] $= sum{allt$att(allt,t), watsa_climate('fsu',r,szn,allt) };
$endif.climatewater


*=============================================
* -- Operating reserves and minloading --
*=============================================


opres_h(allh) = 0 ;
opres_h(h) = sum{szn$opres_periods(szn), h_szn(h,szn) } ;


*reducing problem size by removing h-hh combos that are the same
hour_szn_group(h,hh)$sameas(h,hh) = no ;

hydmin(i,r,allszn) = 0 ;
hydmin(i,r,szn) = round(sum{quarter, szn_quarter_weights(szn,quarter) * hydmin_quarter(i,r,quarter) }, 3) ;

minloadfrac(r,i,allh) = 0 ;
minloadfrac(r,i,h) = minloadfrac0(i) ;

* adjust nuclear mingen to minloadfrac_nuclear_flex if running with flexible nuclear
minloadfrac(r,i,h)$[nuclear(i)$Sw_NukeFlex] = minloadfrac_nuclear_flex ;
* CSP and coal use user inputs
minloadfrac(r,i,h)$csp(i) = minloadfrac_csp ;
minloadfrac(r,i,h)$[coal(i)$(not minloadfrac(r,i,h))] = minloadfrac_coal ;
*set seasonal values for minloadfrac for hydro techs
minloadfrac(r,i,h)$[sum{szn$h_szn(h,szn), hydmin(i,r,szn ) }] =
    sum{szn$h_szn(h,szn), hydmin(i,r,szn) } ;
*water tech assignment
minloadfrac(r,i,h)$[i_water_cooling(i)$Sw_WaterMain] =
  sum{ii$ctt_i_ii(i,ii), minloadfrac(r,ii,h) } ;
*upgrade techs get their corresponding upgraded-to minloadfracs
minloadfrac(r,i,h)$upgrade(i) = sum{ii$upgrade_to(i,ii), minloadfrac(r,ii,h) } ;
*remove minloadfrac for non-viable generators
minloadfrac(r,i,h)$[not sum{(v,t), valcap(i,v,r,t) }] = 0 ;

*reduced set of minloading constraints and mingen contributors
minloadfrac(r,i,h)$[(Sw_MinLoadTechs=0)] = 0 ;
minloadfrac(r,i,h)$[(Sw_MinLoadTechs=2)$(geo(i) or csp(i) or lfill(i))] = 0 ;
minloadfrac(r,i,h)$[(Sw_MinLoadTechs=3)$(not nuclear(i))$(not hydro(i))] = 0 ;
minloadfrac(r,i,h)$[(Sw_MinLoadTechs=4)$(not boiler(i))$(not hydro(i))] = 0 ;


*=============================================
* -- Electricity demand --
*=============================================

load_exog(r,allh,t) = 0 ;
load_exog(r,h,t) = load_allyear(r,h,t) ;

prm(r,t)$tmodel(t) = prm_year(r) ;

* Stress-period load is scaled up by PRM
load_exog(r,h,t)$h_stress(h) = load_exog(r,h,t) * (1 + prm(r,t)) ;

* first define mexican growth load then replace canadian with
* province-specific growth factors
load_exog(r,h,t)$canmexload(r,h) = mex_growth_rate(t) * canmexload(r,h) ;

load_exog(r,h,t)$sum{st$r_st(r,st),can_growth_rate(st,t) } =
      canmexload(r,h) * sum{st$r_st(r,st),can_growth_rate(st,t) } ;

* Flexible load doesn't yet work with hourly resolution
flex_h_corr1(flex_type,allh,allh) = no ;
flex_h_corr2(flex_type,allh,allh) = no ;

* assign zero values to avoid unassigned parameter errors
flex_demand_frac(flex_type,r,allh,t) = 0 ;
flex_demand_frac(flex_type,r,h,t)$Sw_EFS_Flex = flex_frac_load(flex_type,r,h,t) ;

*initial values are set here (after SwI_Load has been accounted for)
load_exog0(r,allh,t) = 0 ;
load_exog0(r,h,t) = load_exog(r,h,t) ;


load_exog_flex(flex_type,r,allh,t) = 0 ;
load_exog_flex(flex_type,r,h,t) = load_exog(r,h,t) * flex_demand_frac(flex_type,r,h,t) ;
load_exog_static(r,allh,t) = 0 ;
load_exog_static(r,h,t) = load_exog(r,h,t) - sum{flex_type, load_exog_flex(flex_type,r,h,t) } ;


set maxload_szn(r,allh,t,allszn)   "hour with highest load within each szn" ;
maxload_szn(r,allh,t,allszn) = 0 ;
maxload_szn(r,h,t,szn)
    $[(smax(hh$[h_szn(hh,szn)], load_exog_static(r,hh,t))
       = load_exog_static(r,h,t))
    $h_szn(h,szn)$Sw_OpRes] = yes ;


peak_static_frac(r,ccseason,t) = 1 - sum{(flex_type,h)$h_ccseason_prm(h,ccseason), flex_demand_frac(flex_type,r,h,t) } ;


peakdem_static_ccseason(r,ccseason,t) = peak_ccseason(r,ccseason,t) * peak_static_frac(r,ccseason,t) ;


peakdem_static_h(r,allh,t) = 0 ;
peakdem_static_h(r,h,t) = peak_h(r,h,t) * (1 - sum{flex_type, flex_demand_frac(flex_type,r,h,t) }) ;


*=============================================
* -- Fossil gas supply curve --
*=============================================

gasadder_cd(s,cendiv,t,allh) = 0 ;
gasadder_cd(s,cendiv,t,h) = (gasprice_ref(s,cendiv,t) - gasprice_nat(s,t))/2 ;

* Written by hourly_writetimeseries.py


* If GSw_GasPriceAdjMethod = 1, replace daily regional adjustments with the national wintertime markup
szn_adj_gas(allh) = 0 ;
szn_adj_gas(h) = 1 ;
szn_adj_gas(h)$frac_h_quarter_weights(h,"winter") =
    szn_adj_gas(h) + frac_h_quarter_weights(h,"winter") * szn_adj_gas_winter ;
* Renormalize so hour-weighted average of szn_adj_gas is 1
scalar szn_adj_gas_avg "--unitless-- hour-weighted average of natural gas seasonal adjustment" ;
szn_adj_gas_avg = sum{h, szn_adj_gas(h) * hours(h) } / sum{h, hours(h) } ;
szn_adj_gas(h) = szn_adj_gas(h) / szn_adj_gas_avg ;
gasprice_adj_r(r,h)$(Sw_GasPriceAdjMethod = 1) = szn_adj_gas(h) ;
gasprice_adj_cendiv(cendiv,h)$(Sw_GasPriceAdjMethod = 1) = szn_adj_gas(h) ;

* If GSw_GasPriceAdjMethod = 0, nullify the price adjustments
gasprice_adj_r(r,h)$(Sw_GasPriceAdjMethod = 0) = 1 ;
gasprice_adj_cendiv(cendiv,h)$(Sw_GasPriceAdjMethod = 0) = 1 ;


*=============================================
* ----- ReEDS-FINITO temporal parameters -----
*=============================================
$ifthene.linked_finito_temporal_params %GSw_FINITO_Link% == 1
$include finito%ds%model%ds%linked_finito_temporal_params.gms
$endif.linked_finito_temporal_params


*=============================================
* -- Round parameters for GAMS --
*=============================================

avail(i,r,h)$avail(i,r,h) = round(avail(i,r,h),3) ;
can_imports_szn(r,szn,t)$can_imports_szn(r,szn,t) = round(can_imports_szn(r,szn,t),3) ;
can_exports_h(r,h,t)$can_exports_h(r,h,t) = round(can_exports_h(r,h,t),3) ;
frac_h_ccseason_weights(h,ccseason)$frac_h_ccseason_weights(h,ccseason) = round(frac_h_ccseason_weights(h,ccseason),3) ;
gasadder_cd(s,cendiv,t,h)$gasadder_cd(s,cendiv,t,h) = round(gasadder_cd(s,cendiv,t,h),3) ;
h_weight_csapr(h)$h_weight_csapr(h) = round(h_weight_csapr(h),3) ;
hours(h)$hours(h) = round(hours(h),3) ;
load_exog(r,h,t)$load_exog(r,h,t) = round(load_exog(r,h,t),3) ;
load_exog_static(r,h,t)$load_exog_static(r,h,t) = round(load_exog_static(r,h,t),3) ;
minloadfrac(r,i,h)$minloadfrac(r,i,h) = round(minloadfrac(r,i,h),3) ;
numdays(szn)$numdays(szn) = round(numdays(szn),3) ;
szn_adj_gas(h)$szn_adj_gas(h) = round(szn_adj_gas(h), 3) ;
gasprice_adj_r(r,h)$gasprice_adj_r(r,h) = round(gasprice_adj_r(r,h), 3) ;
gasprice_adj_cendiv(cendiv,h)$gasprice_adj_cendiv(cendiv,h) = round(gasprice_adj_cendiv(cendiv,h), 3) ;
cap_hyd_szn_adj(i,szn,r)$cap_hyd_szn_adj(i,szn,r) = round(cap_hyd_szn_adj(i,szn,r),3) ;
peakdem_static_ccseason(r,ccseason,t)$peakdem_static_ccseason(r,ccseason,t) = round(peakdem_static_ccseason(r,ccseason,t),2) ;
seas_cap_frac_delta(i,v,r,szn,t)$seas_cap_frac_delta(i,v,r,szn,t) = round(seas_cap_frac_delta(i,v,r,szn,t),3) ;


* Write the inputs for debugging purposes
$ifthene.write %cur_year% == %startyear%
execute_unload 'inputs_case%ds%inputs.gdx' ;
$endif.write
