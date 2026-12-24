* global needed for this file:
* case : name of case you're running
* niter : current iteration

$setglobal ds %ds%

$ifthen.unix %system.filesys% == UNIX
$setglobal ds /
$endif.unix

$log 'Running intertemporal solve for...'
$log ' case == %case%'
$log ' iteration == %niter%'

*remove any load years
tload(t) = no ;

*** Define the h- and szn-dependent parameters
$onMultiR
$include reeds%ds%core%ds%solve%ds%2_temporal_params.gms
$offMulti

*** Calculate financial multipliers
$include reeds%ds%core%ds%solve%ds%2_financials.gms

$if not set niter $setglobal niter 0
$eval previter %niter%-1

*if this isn't the first iteration
$ifthene.notfirstiter %niter%>0

$if not set load_ref_dem $setglobal load_ref_dem 0

$ifthene.loadref %load_ref_dem% == 0
* need to load psupply0 and load_exog0...
* should also set load_exog to load_exog0


$endif.loadref

*============================
* --- CC and Curtailment ---
*============================

*indicate we're loading data
tload(t)$tmodel(t) = yes ;

* The ccdata handoff is only written for the capacity credit formulation
$ifthen.ccdata exist handoff%ds%reeds_data%ds%ccdata_merged_%niter%.gdx

$gdxin handoff%ds%reeds_data%ds%ccdata_merged_%niter%.gdx
$loaddcr cc_old_load2 = cc_old
$loaddcr cc_mar_load2 = cc_mar
$loaddcr sdbin_size_load2 = sdbin_size
$gdxin

cc_old_load(i,r,ccseason,t) = sum{loadset, sum{ccreg$r_ccreg(r,ccreg), cc_old_load2(loadset,i,r,ccreg,ccseason,t) } } ;
cc_mar_load(i,r,ccseason,t) = sum{loadset, sum{ccreg$r_ccreg(r,ccreg), cc_mar_load2(loadset,i,r,ccreg,ccseason,t) } } ;


sdbin_size_load(ccreg,ccseason,sdbin,t) = sum{loadset, sdbin_size_load2(loadset,ccreg,ccseason,sdbin,t) } ;

*===============================
* --- Begin Capacity Credit ---
*===============================

*Clear params before calculation
cc_int(i,v,r,ccseason,t) = 0 ;
cc_totmarg(i,r,ccseason,t) = 0 ;
cc_excess(i,r,ccseason,t) = 0 ;
cc_scale(i,r,ccseason,t) = 0 ;
sdbin_size(ccreg,ccseason,sdbin,t) = 0 ;

*Storage duration bin sizes by year
sdbin_size(ccreg,ccseason,sdbin,t)$tload(t) = sdbin_size_load(ccreg,ccseason,sdbin,t) ;

*Sw_Int_CC=0 means use average capacity credit for each tech, and don't differentiate vintages
*If there is no existing capacity to calculate average, use marginal capacity credit instead.
if(Sw_Int_CC=0,
    cc_int(i,v,r,ccseason,t)$[tload(t)$vre(i)$valcap(i,v,r,t)$sum{(vv)$(valcap(i,vv,r,t)), CAP.l(i,vv,r,t) }] =
        cc_old_load(i,r,ccseason,t) / sum{(vv)$(valcap(i,vv,r,t)), CAP.l(i,vv,r,t) } ;
    cc_int(i,v,r,ccseason,t)$[tload(t)$vre(i)$valcap(i,v,r,t)$(cc_old_load(i,r,ccseason,t)=0)] = m_cc_mar(i,r,ccseason,t) ;
) ;

*For the remaining options we initially use marginal values for cc_int, differentiated by vintage based on seasonal capacity factors.
if(Sw_Int_CC=1 or Sw_Int_CC=2,
    cc_int(i,v,r,szn,t)$[tload(t)$vre(i)$valcap(i,v,r,t)$sum{vv$ivt(i,vv,t), m_cf_szn(i,vv,r,szn,t) }] =
        m_cc_mar(i,r,szn,t) * m_cf_szn(i,v,r,szn,t) / sum{vv$ivt(i,vv,t), m_cf_szn(i,vv,r,szn,t) } ;
    cc_totmarg(i,r,ccseason,t)$[tload(t)$vre(i)] = sum{v$valcap(i,v,r,t), cc_int(i,v,r,ccseason,t) * CAP.l(i,v,r,t) } ;
) ;

*Sw_Int_CC=1 means use average capacity credit for each tech, but differentiate based on vintage.
*Start with marginal capacity credit with seasonal vintage-based capacity factor adjustment,
*and scale with cc_old_load to result in the correct total capacity credit.
if(Sw_Int_CC=1,
    cc_scale(i,r,ccseason,t)$[tload(t)$vre(i)] = 1 ;
    cc_scale(i,r,ccseason,t)$[tload(t)$vre(i)$cc_totmarg(i,r,ccseason,t)] = cc_old_load(i,r,ccseason,t) / cc_totmarg(i,r,ccseason,t) ;
    cc_int(i,v,r,ccseason,t)$[tload(t)$vre(i)$valcap(i,v,r,t)] = cc_int(i,v,r,ccseason,t) * cc_scale(i,r,ccseason,t) ;
) ;

*Sw_Int_CC=2 means use marginal capacity credit, adjusted by seasonal capacity factors by vintage
if(Sw_Int_CC=2,
    cc_excess(i,r,ccseason,t)$[tload(t)$cc_totmarg(i,r,ccseason,t)] = cc_old_load(i,r,ccseason,t) - cc_totmarg(i,r,ccseason,t) ;
) ;


*no longer want m_cc_mar since it should not enter the planning reserve margin constraint
m_cc_mar(i,r,ccseason,t) = 0 ;

cc_int(i,v,r,ccseason,t)$[cc_int(i,v,r,ccseason,t) > 1] = 1 ;
cc_int(i,v,r,ccseason,t)$[tload(t)$csp_storage(i)$valcap(i,v,r,t)] = 1 ;

*=======================================
* --- Begin Averaging of CC/Curt ---
*=======================================

$ifthene.afterseconditer %niter%>1

*when set to 1 - it will take the average over all previous iterations
if(Sw_AVG_iter=1,
        cc_int(i,v,r,ccseason,t)$[tload(t)$vre(i)$valcap(i,v,r,t)] =
          (cc_int(i,v,r,ccseason,t) + cc_iter(i,v,r,ccseason,t,"%previter%")) / 2 ;
    ) ;

$endif.afterseconditer

*Remove very small numbers to make it easier for the solver
cc_int(i,v,r,ccseason,t)$[cc_int(i,v,r,ccseason,t) < 0.001] = 0 ;

cc_iter(i,v,r,ccseason,t,"%niter%")$cc_int(i,v,r,ccseason,t) = cc_int(i,v,r,ccseason,t) ;

execute_unload 'handoff%ds%reeds_data%ds%curtout_%case%_%niter%.gdx' cc_int ;

$else.ccdata

$log 'No ccdata handoff for iteration %niter%; capacity credit is not updated'
abort$Sw_PRM_CapCredit "Missing handoff/reeds_data/ccdata_merged_%niter%.gdx with GSw_PRM_CapCredit=1" ;

$endif.ccdata

*following line will load in the level values if the switch is enabled
*note that this is still within the conditional that we are now past the first iteration
*and thus a loadpoint is enabled
if(Sw_Loadpoint = 1,
execute_loadpoint 'gdxfiles%ds%%case%_load.gdx' ;
ReEDSmodel.optfile = 8 ;
) ;

$endif.notfirstiter


* rounding of all cc and curt parameters
* used in the intertemporal case

cc_int(i,v,r,ccseason,t) = round(cc_int(i,v,r,ccseason,t), 4) ;
cc_totmarg(i,r,ccseason,t) = round(cc_totmarg(i,r,ccseason,t), 4) ;
cc_excess(i,r,ccseason,t) = round(cc_excess(i,r,ccseason,t), 4) ;
cc_scale(i,r,ccseason,t) = round(cc_scale(i,r,ccseason,t), 4) ;


*==============================
* --- Solve Supply Side ---
*==============================

solve ReEDSmodel using %GSw_ModelType% minimizing z ;

* record objective function values 
z_rep_inv(t)$tmodel(t) = Z_inv.l(t) ;
z_rep_op(s,t)$tmodel(t) = Z_op.l(s,t) ;
$ifthene.linked_objective Sw_FINITO_Link==1
z_rep_finito(t)$tfinito(t) = deflator('%FINITO_dollaryear%') / cost_scale_finito * Z_finito.l(t) ;
$endif.linked_objective
* Z.l is the total across all years, so build each year's value from its components
z_rep(t)$tmodel(t) =
    cost_scale * (
        z_rep_inv(t)
        + sum{s, z_rep_op(s,t) * scenario_probability(s) }
        + z_rep_finito(t)
    ) ;

if(Sw_Loadpoint = 1,
execute_unload 'gdxfiles%ds%%case%_load.gdx' ;
) ;

*** Emission rates from this solve set import emissions in state CO2 caps in the next iteration
$include reeds%ds%core%ds%solve%ds%4_post_solve_adjustments.gms

* Recheck state CO2 caps with the updated import emission rates to decide whether to iterate
state_cap_excess(s,st,t) = 0 ;
state_cap_excess(s,st,t)
    $[tmodel(t)
    $(yeart(t)>=state_cap_start_yr)
    $sum{tt, state_cap(st,tt) }
    $Sw_StateCap] =
    max(0, round(
        sum{r$r_st(r,st), EMIT.l(s,"process","CO2",r,t) }
        + sum{(h,r,rr,trtype)
              $[r_st(r,st)$(not r_st(rr,st))$routes(rr,r,trtype,t)
              $h_rep(h)
              $(not (sum{e, emit_capped(s,e)} and not emit_cap(s,"CO2",t) and not emit_cap(s,"CO2e",t)))],
              hours(h) * FLOW.l(s,rr,r,h,t,trtype)
              * sum{tt$tprev(t,tt), co2_emit_rate_r(s,rr,tt) }
        }
        - state_cap(st,t)
    )) ;
execute_unload 'handoff%ds%reeds_data%ds%state_cap_check_%niter%.gdx' state_cap_excess ;

*============================
* --- Iteration Tracking ---
*============================

cap_iter(i,v,r,t,"%niter%")$valcap(i,v,r,t) = CAP.l(i,v,r,t) ;
cap_energy_iter(i,v,r,t,"%niter%")$valcap(i,v,r,t) = CAP_ENERGY.l(i,v,r,t) ;
gen_iter(s,i,v,r,t,"%niter%")$valcap(i,v,r,t) = sum{h, GEN.l(s,i,v,r,h,t) * hours_t(h,t) } ;
gen_iter(s,i,v,r,t,"%niter%")$[vre(i)$valcap(i,v,r,t)] = sum{(h,c)$i_c(i,c), m_cf(i,c,v,r,h,t) * CAP.l(i,v,r,t) * hours_t(h,t) } ;
cap_firm_iter(i,v,r,ccseason,t,"%niter%")$cc_int(i,v,r,ccseason,t) = cc_int(i,v,r,ccseason,t) * CAP.l(i,v,r,t) ;
cap_firm_iter(i,v,r,ccseason,t,"%niter%")$storage(i) = sum{sdbin, CAP_SDBIN.l(i,v,r,ccseason,sdbin,t) * cc_storage(i,sdbin) } ;
cap_energy_firm_iter(i,v,r,ccseason,t,"%niter%")$storage(i) = sum{sdbin, CAP_SDBIN_ENERGY.l(i,v,r,ccseason,sdbin,t) } ;


*** Dump data for each solve year, used in resource adequacy calculations and reporting
* 6_data_dump_allyears.gms is written into the run folder by runreeds.py
$include reeds%ds%core%ds%solve%ds%6_data_dump_allyears.gms

*** Abort if the solver returns an error
if (ReEDSmodel.modelStat > 1,
    abort "Model did not solve to optimality",
    ReEDSmodel.modelStat) ;
