* Standalone analytical reference for F-GEN-01.

sets
    v "capacity vintages" / initial, new /
    h "representative periods" / p1*p3 /
;

parameters
    demand(h) "--MW-- demand" / p1 3, p2 7, p3 0 /
    hours(h) "--hours-- represented duration" / p1 2, p2 3, p3 1 /
    variable_cost(v) "--USD per MWh-- dispatch cost" / initial 5, new 11 /
;

table available(v,h) "--fraction-- available capacity"
             p1  p2  p3
    initial  0.5   1   1
    new        1   1   1
;

positive variables
    CAP(v) "--MW-- installed capacity"
    INV "--MW-- new capacity investment"
    GEN(v,h) "--MW-- generation"
    LOAD(h) "--MW-- load"
;

variable Z "--scaled USD-- total cost" ;

equations
    eq_cap_init "--MW-- existing capacity"
    eq_cap_new "--MW-- new capacity accounting"
    eq_capacity_limit(v,h) "--MW-- available generation limit"
    eq_loadcon(h) "--MW-- fixed load"
    eq_balance(h) "--MW-- supply-demand balance"
    eq_objective "--scaled USD-- objective accounting"
;

eq_cap_init.. + CAP('initial') =e= 4 ;

eq_cap_new.. + CAP('new') - INV =e= 0 ;

eq_capacity_limit(v,h).. + available(v,h) * CAP(v) - GEN(v,h) =g= 0 ;

eq_loadcon(h).. + LOAD(h) =e= demand(h) ;

eq_balance(h).. + sum{v, GEN(v,h)} - LOAD(h) =e= 0 ;

eq_objective..
    + Z =e= 0.5 * (13
                   + 20 * INV
                   + sum{(v,h),
                         hours(h) * variable_cost(v) * GEN(v,h)
                        }
                  )
;

file results / 'f_gen_01_cplex.csv' / ;

INV.up = 6 ;
model f_gen_01 / all / ;
option lp = cplex ;
solve f_gen_01 using lp minimizing Z ;

put results ;
put 'metric,vintage,period,value' / ;
put 'modelstat,,,' f_gen_01.modelstat:0:0 / ;
put 'solvestat,,,' f_gen_01.solvestat:0:0 / ;
put 'objective_scaled,,,' Z.l:0:12 / ;
loop(v,
    put 'CAP,' v.tl:0 ',,' CAP.l(v):0:12 / ;
) ;
put 'INV,new,,' INV.l:0:12 / ;
loop(h,
    put 'LOAD,,' h.tl:0 ',' LOAD.l(h):0:12 / ;
) ;
loop((v,h),
    put 'GEN,' v.tl:0 ',' h.tl:0 ',' GEN.l(v,h):0:12 / ;
) ;
putclose results ;
