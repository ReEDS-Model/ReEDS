$ontext
This file creates a gdx file with all of the data necessary for the resource adequacy calculations:
    - Generator capacities
    - Exogenous retirments (sequential solves only)
    - Wind capacity by build year (because wind CFs change by build year)
    - capacity factors (hydro, wind)
    - transmission capacities
    - technology sets
    - industrial electricity demand from FINITO when running linked model 
$offtext

$if not set start_year $setglobal start_year %startyear%

*===============================
* Set and parameter definitions
*===============================

set
    trange(t)                "range from first year to current year"
    tcur(t)                  "current year"
    tnext(t)                 "next year"
    valcap_iv_filt(i,v)      "subset of valcap"
;

parameter
can_exports_h_filt(r,allh)         "--MW-- Canada exports by region and timeslice filtered for the previous solve year"
cap_converter_filt(r)              "--MW-- VSC AC/DC converter capacity"
cap_exist_iv(i,v)                  "--MW-- technology-vintage combinations with existing capacity in the current solve year"
cap_exist(i,v,r)                   "--MW-- capacity that exists in the current solve year"
cap_ivrt(i,v,r,t)                  "--MW-- generation power capacity"
cap_energy_ivrt(i,v,r,t)           "--MWh-- generation energy capacity"
cap_trans_energy(r,rr,trtype)      "--MW-- transmission capacity for energy trading"
cap_trans_prm(r,rr,trtype)         "--MW-- transmission capacity for PRM trading"
cf_adj_t_filt(i,v,t)               "--fraction-- capacity factor adjustment for wind"
dr_shape_load_mod(s,i,v,r,allh,t)    "--MW-- power consumed or reduced for DR shape"
dr_shift_load_mod(s,i,v,r,allh,t)    "--MW-- power consumed or reduced for DR shift"
gen_h_stress_filt(s,i,r,allh,t)      "--MW-- generation by stress timeslice with charge and production load as negative generation"
inv_ivrt(i,v,r,t)                  "--MW-- investments in power generation capacity"
load_finito_rt(r,allh,t)           "--MW-- total load from industrial sectors and converted fuels modeled by FINITO"
prod_filt(s,i,v,r,allh)              "--MW-- power consumed for PRODUCE.l"
ra_cap_loadsite(r,t)               "--MW-- capacity of flexibly sited load"
;

trange(t) = no ;
loop(t$[(yeart(t)>%start_year%)$(yeart(t)<=%next_year%)],
trange(t) = yes ;
) ;
trange("%next_year%") = no ;
trange("%cur_year%") = yes ;

tcur(t) = no ;
tcur("%cur_year%") = yes ;

tnext(t) = no ;
tnext("%next_year%") = yes ;

*populate reduced-form sets
valcap_iv_filt(i,v) = sum{(r,t)$tcur(t), valcap(i,v,r,t)} ;

*=======================================
* Removing banned technologies from sets
*=======================================

storage_duration(i) = storage_duration(i)$(not ban(i)) ;
storage_eff(i,t) = storage_eff(i,t)$(not ban(i)) ;
storage_standalone(i) = storage_standalone(i)$(not ban(i)) ;

*==============================
* Get ReEDS generation capacity
*==============================

cap_exist(i,v,r)$valcap_ivr(i,v,r) = sum{t$tcur(t), CAP.l(i,v,r,t) } ;
cap_exist_iv(i,v)$valcap_iv_filt(i,v) = sum{r, cap_exist(i,v,r) } ;

cap_ivrt(i,v,r,t)$([not (upv(i) or wind(i) or distpv(i))]$valcap(i,v,r,t)$trange(t)) = CAP.l(i,v,r,t) ;
cap_energy_ivrt(i,v,r,t)$[valcap(i,v,r,t)$trange(t)$battery(i)] = CAP_ENERGY.l(i,v,r,t) ;
cap_ivrt(i,v,r,t)$([upv(i) or wind(i) or distpv(i)]$valcap(i,v,r,t)) =
    m_capacity_exog(i,v,r,t)$trange(t)
    + sum{tt$[inv_cond(i,v,r,t,tt)$trange(tt)],
          INV.l(i,v,r,tt) + INV_REFURB.l(i,v,r,tt)$[refurbtech(i)$Sw_Refurb]} ;
inv_ivrt(i,v,r,t)$[valcap(i,v,r,t)$trange(t)] = [INV.l(i,v,r,t) + INV_REFURB.l(i,v,r,t)]$valinv(i,v,r,t) + UPGRADES.l(i,v,r,t)$[upgrade(i)$valcap(i,v,r,t)$Sw_Upgrades] ;
inv_ivrt("distpv",v,r,t)$([trange(t)$(not tfirst(t))]$valcap("distpv",v,r,t)) = cap_ivrt("distpv",v,r,t) - sum{tt$tprev(t,tt), cap_ivrt("distpv",v,r,tt) } ;
inv_ivrt("distpv","init-1",r,"%next_year%") = inv_distpv(r,"%next_year%") ;

*============================
* Filter necessary input data
*============================

can_exports_h_filt(r,h) = sum{t$tcur(t), can_exports_h(r,h,t)} ;

cf_adj_t_filt(i,v,t)$[cap_exist_iv(i,v)$trange(t)] = sum{c$i_c(i,c), cf_adj_t(i,c,v,t) } ;
cf_adj_t_filt(i,v,"%next_year%") = sum{c$i_c(i,c), cf_adj_t(i,c,v,"%next_year%") }$(vre(i) or pvb(i)) ;

*============================
* Get ReEDS transmission data
*============================

cap_trans_energy(r,rr,trtype) = sum{t$tcur(t), CAPTRAN_ENERGY.l(r,rr,trtype,t) } ;
cap_trans_prm(r,rr,trtype) = sum{t$tcur(t), CAPTRAN_PRM.l(r,rr,trtype,t) } ;

cap_converter_filt(r) = sum{t$tcur(t), CAP_CONVERTER.l(r,t) } ;

*============================
* Load data
*============================

ra_cap_loadsite(r,t)$[Sw_LoadSiteCF$val_loadsite(r)] = CAP_LOADSITE.l(r,t) ;

* FINITO load, converted from enduse to busbar
$ifthene.linked_load Sw_FINITO_Link==1
* limit to representative timeslices since prep_data.py maps these to rep-period timestamps
    load_finito_rt(r,h,t)$h_rep(h) = USE_ELE_FINITO.l(r,h,t) / (1.0 - distloss);
$else.linked_load
    load_finito_rt(r,h,t) = 0 ; 
$endif.linked_load


*============================
* Extra consumption data
*============================

* DR Shape load modification based on net dr shift charging
dr_shape_load_mod(s,i,v,r,h,t)$[tcur(t)$dr_shape(i)$hours(h)] =
    (dr_shape_load(i,r,h,t) - dr_shape_gen(i,r,h,t)) * CAP.l(i,v,r,t);

* DR Shift load modification based on net dr shift charging
dr_shift_load_mod(s,i,v,r,h,t)$[tcur(t)$dr_shift(i)$hours(h)] =
                 STORAGE_IN.l(s,i,v,r,h,t)-GEN.l(s,i,v,r,h,t) ;

* DR Shed load modification 
gen_h_stress_filt(s,i,r,h,t)$[tcur(t)$valgen_irt(i,r,t)$h_stress_t(h,t)] =
                sum{v$valgen(i,v,r,t), GEN.l(s,i,v,r,h,t)};

gen_h_stress_filt(s,i,r,allh,t)$[tcur(t)$valgen_irt(i,r,t)$h_stress_t(allh,t)] =
  sum{v$valgen(i,v,r,t), GEN.l(s,i,v,r,allh,t)};

prod_filt(s,i,v,r,h)$[sum{t$tcur(t), valcap(i,v,r,t)}$consume(i)$hours(h)] =
                sum{(p,t)$[i_p(i,p)$tcur(t)], PRODUCE.l(s,p,i,v,r,h,t) / prod_conversion_rate(i,v,r,t) } ;

*=======================================
* Unload all relevant data to a gdx file
*=======================================

execute_unload 'handoff%ds%reeds_data%ds%reeds_data_%cur_year%.gdx'
    can_exports_h_filt
    cap_converter_filt
    cap_ivrt
    cap_energy_ivrt
    cap_trans_energy
    cap_trans_prm
    cf_adj_t_filt
    degrade_annual
    dr_shape_load_mod
    dr_shift_load_mod
    gen_h_stress_filt
    i_subsets
    inv_ivrt
    load_finito_rt
    prm
    prod_filt
    ra_cap_loadsite
    sdbin
    storage_duration
    storage_eff
    storage_standalone
    tmodel_new
;


*** dump data for tax credit phaseout calculations
execute_unload "outputs%ds%tc_phaseout_data%ds%emit_for_tc_phaseout_calc_%cur_year%.gdx"
  emit_nat_tc, emit_r_tc
;
