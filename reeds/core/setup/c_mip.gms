$ifthen.unitinv %GSw_UnitInv% == '1'

Integer Variables
    UNITS_INV(i,v,r,t) "--int-- Number of generation units added"
;

Equation eq_discrete_investments(i,v,r,t) "--MW-- Capacity must be added in discrete units" ;
eq_discrete_investments(i,v,r,t)
    $[tmodel(t)
    $(not Sw_PCM)
    $unitsize(i)
    $valinv(i,v,r,t)
    $(not prescribed_build(i,v,r,t))]..

    INV(i,v,r,t) =e= UNITS_INV(i,v,r,t) * unitsize(i)
;

$endif.unitinv
