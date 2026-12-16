parameter
    dim_flow_ann(r,rr,trtype)     "--MWh-- annual flow from r to rr over representative hours in the current solve year"
    dim_flow_stress(r,rr,allh,trtype) "--MW-- flow from r to rr in each stress timeslice of the current solve year"
    dim_trancap(r,rr,trtype)      "--MW-- transmission capacity for energy from r to rr in the current solve year"
    dim_energy_price(r,allh)      "--2004$/MWh-- energy price in the current solve year"
    dim_hours(allh)               "--hours-- hours represented by each representative timeslice"
    dim_capacity_price(r,allh)    "--2004$/MW-- resource adequacy price in each stress timeslice of the current solve year"
    dim_inv(i,r)                  "--MW-- generation capacity additions in the current solve year"
    dim_inv_cumulative(dimtg,r)      "--MW-- generation capacity additions by tech group from Sw_DIM_StartYear through the current solve year"
    dim_cap_total_reeds(dimtg,r)     "--MW-- total capacity by tech group in the current solve year"
    dim_cap_before_inv(dimtg,r)      "--MW-- total capacity by tech group in the current solve year without the additions of that year"
    dim_can_invest(dimtg,r)          "--binary-- 1 if any technology of the tech group can be added in the current solve year"
    dim_energy_total_reeds(r)     "--MWh-- total battery energy capacity in the current solve year"
    dim_energy_before_inv(r)      "--MWh-- total battery energy capacity in the current solve year without the additions of that year"
    dim_trade_flow(tradereg,traderegg)        "--GWh-- modeled annual AC trade in the current solve year"
    dim_trade_ref(tradereg,traderegg)         "--GWh-- trade-limit reference in the current solve year"
    dim_trade_band(tradereg,traderegg)        "--GWh-- trade-limit band in the current solve year"
    dim_trade_price_upper(tradereg,traderegg) "--2004$/MWh-- marginal of the upper trade limit in the current solve year"
    dim_trade_price_lower(tradereg,traderegg) "--2004$/MWh-- marginal of the lower trade limit in the current solve year"
    dim_hurdle(r,rr)              "--2004$/MWh-- hurdle rate from r to rr in the current solve year"
    dim_h2_price(r)               "--2004$/MMBtu-- hour-weighted annual average marginal cost of hydrogen for H2-CT/CC fuel in the current solve year"
    dim_rsc_excess(i,r,rscbin)    "--MW-- cumulative investment above the resource supply curve bin in a zone fixed to the DIM result in the current solve year"
    dim_gen_reeds(dimtg,r)        "--MWh-- annual generation by tech group over representative hours in the current solve year"
    dim_stor_in_reeds(dimtg,r)    "--MWh-- annual charging of standalone storage by tech group over representative hours in the current solve year"
    dim_can_import(r)             "--MWh-- annual imports from Canada over representative hours in the current solve year"
    dim_can_export(r)             "--MWh-- annual exports to Canada over representative hours in the current solve year"
    dim_can_import_stress(r,allh) "--MW-- imports from Canada in each stress timeslice of the current solve year"
    dim_can_export_stress(r,allh) "--MW-- exports to Canada in each stress timeslice of the current solve year"
    dim_can_cap(r)                "--MW-- Canadian import capacity in the current solve year"
;

dim_flow_ann(r,rr,trtype) = 0 ;
dim_flow_stress(r,rr,allh,trtype) = 0 ;
dim_trancap(r,rr,trtype) = 0 ;
dim_energy_price(r,allh) = 0 ;
dim_hours(allh) = 0 ;
dim_capacity_price(r,allh) = 0 ;
dim_inv(i,r) = 0 ;
dim_inv_cumulative(dimtg,r) = 0 ;
dim_cap_total_reeds(dimtg,r) = 0 ;
dim_cap_before_inv(dimtg,r) = 0 ;
dim_can_invest(dimtg,r) = 0 ;
dim_energy_total_reeds(r) = 0 ;
dim_energy_before_inv(r) = 0 ;
dim_trade_flow(tradereg,traderegg) = 0 ;
dim_trade_ref(tradereg,traderegg) = 0 ;
dim_trade_band(tradereg,traderegg) = 0 ;
dim_trade_price_upper(tradereg,traderegg) = 0 ;
dim_trade_price_lower(tradereg,traderegg) = 0 ;
dim_hurdle(r,rr) = 0 ;
dim_h2_price(r) = 0 ;
dim_rsc_excess(i,r,rscbin) = 0 ;
dim_gen_reeds(dimtg,r) = 0 ;
dim_stor_in_reeds(dimtg,r) = 0 ;
dim_can_import(r) = 0 ;
dim_can_export(r) = 0 ;
dim_can_import_stress(r,allh) = 0 ;
dim_can_export_stress(r,allh) = 0 ;
dim_can_cap(r) = 0 ;

dim_flow_ann(r,rr,trtype) =
    sum{(h,t)$[tmodel(t)$routes(r,rr,trtype,t)$h_rep(h)], hours(h) * FLOW.l(r,rr,h,t,trtype) } ;

dim_flow_stress(r,rr,h,trtype)$h_stress(h) =
    sum{t$[tmodel(t)$routes(r,rr,trtype,t)], FLOW.l(r,rr,h,t,trtype) } ;

dim_trancap(r,rr,trtype) =
    sum{t$[tmodel(t)$routes(r,rr,trtype,t)], CAPTRAN_ENERGY.l(r,rr,trtype,t) } ;

dim_energy_price(r,h)$[h_rep(h)$hours(h)] =
    sum{t$tmodel(t),
        (1 / cost_scale) * (1 / pvf_onm(t)) * eq_supply_demand_balance.m(r,h,t) / hours(h) } ;

dim_hours(h)$h_rep(h) = hours(h) ;

dim_capacity_price(r,h)$[h_stress(h)$(Sw_PRM_CapCredit=0)] =
    sum{t$tmodel(t),
        (1 / cost_scale) * (1 / pvf_onm(t)) * eq_supply_demand_balance.m(r,h,t) } ;

dim_inv(i,r) = sum{(v,t)$[tmodel(t)$valinv(i,v,r,t)], INV.l(i,v,r,t) } ;

dim_inv_cumulative(dimtg,r) =
    sum{(i,v,tt)$[dimtg_i(dimtg,i)$valinv(i,v,r,tt)
                  $(tmodel(tt) or tfix(tt))
                  $(yeart(tt) >= Sw_DIM_StartYear)],
        INV.l(i,v,r,tt) } ;

dim_cap_total_reeds(dimtg,r) =
    sum{(i,v,t)$[tmodel(t)$dimtg_i(dimtg,i)$valcap(i,v,r,t)], CAP.l(i,v,r,t) } ;

dim_cap_before_inv(dimtg,r) =
    dim_cap_total_reeds(dimtg,r)
    - sum{(i,v,t)$[tmodel(t)$dimtg_i(dimtg,i)$valinv(i,v,r,t)], INV.l(i,v,r,t) } ;

dim_can_invest(dimtg,r)$sum{(i,v,t)$[tmodel(t)$dimtg_i(dimtg,i)$valinv(i,v,r,t)], 1 } = 1 ;

dim_energy_total_reeds(r) =
    sum{(i,v,t)$[tmodel(t)$battery(i)$valcap(i,v,r,t)], CAP_ENERGY.l(i,v,r,t) } ;

dim_energy_before_inv(r) =
    dim_energy_total_reeds(r)
    - sum{(i,v,t)$[tmodel(t)$battery(i)$valinv(i,v,r,t)], INV_ENERGY.l(i,v,r,t) } ;

dim_trade_flow(tradereg,traderegg) = sum{t$tmodel(t), trade_flow_ann(tradereg,traderegg,t) } ;
dim_trade_ref(tradereg,traderegg) =
    sum{t$[tmodel(t)$trade_limit(tradereg,traderegg,t)], trade_ref(tradereg,traderegg,t) } ;
dim_trade_band(tradereg,traderegg) =
    sum{t$[tmodel(t)$trade_limit(tradereg,traderegg,t)], trade_band(tradereg,traderegg,t) } ;
dim_trade_price_upper(tradereg,traderegg) =
    sum{t$[tmodel(t)$trade_limit(tradereg,traderegg,t)],
        (1 / cost_scale) * (1 / pvf_onm(t)) * eq_trade_limit_upper.m(tradereg,traderegg,t) / 1000 } ;
dim_trade_price_lower(tradereg,traderegg) =
    sum{t$[tmodel(t)$trade_limit(tradereg,traderegg,t)],
        (1 / cost_scale) * (1 / pvf_onm(t)) * eq_trade_limit_lower.m(tradereg,traderegg,t) / 1000 } ;

dim_hurdle(r,rr) = sum{t$tmodel(t), cost_hurdle(r,rr,t) } ;

dim_h2_price(r)$[Sw_H2=1] =
    h2_combustion_intensity
    * sum{t$tmodel(t), (1 / cost_scale) * (1 / pvf_onm(t)) * eq_h2_demand.m("H2",t) } ;

dim_h2_price(r)$[Sw_H2=2] =
    h2_combustion_intensity
    * sum{(h,t)$[tmodel(t)$h_rep(h)],
          (1 / cost_scale) * (1 / pvf_onm(t)) * eq_h2_demand_regional.m(r,h,t) }
    / sum{h$h_rep(h), hours(h) } ;

dim_rsc_excess(i,r,rscbin)$[rsc_i(i)$m_rscfeas(r,i,rscbin)$m_rsc_con(r,i)
                            $sum{t$tmodel(t), dim_fix_i(i,r,t) }] =
    sum{t$tmodel(t),
        sum{(ii,v,tt)$[valinv(ii,v,r,tt)$(yeart(tt) <= yeart(t))$rsc_agg(i,ii)],
            INV_RSC.l(ii,v,r,rscbin,tt) * resourcescaler(ii) }
        - (m_rsc_dat(r,i,rscbin,"cap")
           - sum{(ii,v,tt)$[tfirst(tt)$rsc_agg(i,ii)$exog_rsc(i)],
                 capacity_exog_rsc(ii,v,r,rscbin,tt) } )
          * (1$[not rsc_capacity_scalar_i(i)]
             + rsc_capacity_scalar(i,r,t)$rsc_capacity_scalar_i(i))
        - hyd_add_upg_cap(r,i,rscbin,t)$(Sw_HydroCapEnerUpgradeType=1)
    } ;
dim_rsc_excess(i,r,rscbin)$[dim_rsc_excess(i,r,rscbin) < 1e-3] = 0 ;

dim_gen_reeds(dimtg,r) =
    sum{(i,v,h,t)$[tmodel(t)$dimtg_i(dimtg,i)$valgen(i,v,r,t)$h_rep(h)],
        hours(h) * GEN.l(i,v,r,h,t) } ;

dim_stor_in_reeds(dimtg,r) =
    sum{(i,v,h,t)$[tmodel(t)$dimtg_i(dimtg,i)$valcap(i,v,r,t)$storage_standalone(i)$h_rep(h)],
        hours(h) * STORAGE_IN.l(i,v,r,h,t) } ;

dim_can_import(r) =
    sum{(i,v,h,t)$[tmodel(t)$canada(i)$valgen(i,v,r,t)$h_rep(h)], hours(h) * GEN.l(i,v,r,h,t) } ;

dim_can_export(r) =
    sum{(h,t)$[tmodel(t)$h_rep(h)], hours(h) * can_exports_h(r,h,t) } ;

dim_can_import_stress(r,h)$h_stress(h) =
    sum{(i,v,t)$[tmodel(t)$canada(i)$valgen(i,v,r,t)], GEN.l(i,v,r,h,t) } ;

dim_can_export_stress(r,h)$h_stress(h) =
    sum{t$tmodel(t), can_exports_h(r,h,t) } ;

dim_can_cap(r) = sum{t$tmodel(t), can_imports_capacity(r,t) } ;

if(Sw_DIM and (%cur_year% >= Sw_DIM_StartYear),
    execute_unload 'handoff%ds%dim%ds%reeds_to_dim_%stress_year%.gdx'
        dim_flow_ann
        dim_flow_stress
        dim_trancap
        dim_energy_price
        dim_hours
        dim_capacity_price
        dim_inv
        dim_inv_cumulative
        dim_cap_total_reeds
        dim_cap_before_inv
        dim_can_invest
        dim_energy_total_reeds
        dim_energy_before_inv
        dim_trade_flow
        dim_trade_ref
        dim_trade_band
        dim_trade_price_upper
        dim_trade_price_lower
        dim_hurdle
        dim_h2_price
        dim_rsc_excess
        dim_gen_reeds
        dim_stor_in_reeds
        dim_can_import
        dim_can_export
        dim_can_import_stress
        dim_can_export_stress
        dim_can_cap
    ;
) ;
