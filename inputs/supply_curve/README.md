## Renewable Energy Supply Curve Input Files

- CSP (concentrated solar thermal power): 
  - The CSP resource classes are defined as follows: 
    - 1: CF < 0.23
    - 2: 0.23 ≤ CF <0.26
    - 3: 0.26 ≤ CF
  - Site-level CSP supply curve costs are copied from the site-level supply curve costs for utility-scale photovoltaics (UPV). The mapping code is available on the [ReEDS input-processing repo](https://github.com/ReEDS-Model/ReEDS_Input_Processing/tree/main/csp).

- Each PSH supply curve filename is formatted as: `supplycurve_psh-{PSH_storage_duration}hr_{exclusion_scenario}.csv`, with the 3 exclusion scenarios defined by the following exclusion layers:
  - `open`: census urbanized and global human settlement layer (GHSL) developed areas, existing waterbodies, permanent, or intermittent streams and 100yr flood plains, PAD-US protected areas, conservation easements, areas of critical environmental concern, state and local protected areas, glaciers national land cover database (NLCD) permanent snow/ice and wetland ecosystems, and airports/airstrips/helipads
  - `reference`: all open exclusions [plus] ephemeral streams, critical habitat for endangered species, railway, pipelines, and major roads with 30m buffer, and National Wetlands Inventory (including small, localized riparian environments around rivers, streams, and lakes)
  - `limited`: all reference exclusions [plus] agricultural easements, farm trust conservation land, and nationally important agricultural land, mature forests on federal lands, **all** building footprints, and Census and BIA-defined "tribal areas" (reservations and off-reservation trust land)

- `bio_supplycurve.csv`: Biomass supply [million dry tons] and cost [$/dry ton] by USDA region and biomass supply curve class
	- Dollar year: 2015

- `dollaryear.csv`: U.S. dollar year for each cost-related input file in this folder

- `classification_geothermal.csv`: Geothermal resource class definitions, giving the reV mean resource temperature range [deg C] spanned by each class for each siting access case

- `dr_shed_cap_demo_data_January_2025.csv`: Available shed demand response capacity [MW] by technology and state
  - Selected by the `dr_shedscen` switch

- `dr_shed_cost_demo_data_January_2025.csv`: Cost [$/MW] of shed demand response supply by technology and state
  - Selected by the `dr_shedscen` switch; deflated to 2004$ during input processing using the `dr_shed` dollar year in `dollaryear.csv`

- `dr_shift_cap_ex_dr1.csv`: Available shift demand response capacity [MW] by technology and state
  - Selected by the `dr_shiftscen` switch
  - Populated with demonstration data based on the top 5% of peak load in each transmission planning region as described in the [zenodo record](https://zenodo.org/records/20821467)

- `dr_shift_cost_ex_dr1.csv`: Cost [$/MW] of shift demand response supply by technology and state
  - Selected by the `dr_shiftscen` switch; deflated to 2004$ during input processing using the `dr_shift` dollar year in `dollaryear.csv`
  - Populated with placeholder data such that demand response shift is a zero cost resource

- `dr_shape_cap_ex_dr1.csv`: Available shape demand response capacity [MW] by technology and state
  - Selected by the `dr_shapescen` switch
  - Populated with demonstration data based on the top 5% of peak load in each transmission planning region as described in the [zenodo record](https://zenodo.org/records/20821467)

- `dr_shape_cost_ex_dr1.csv`: Cost [$/MW] of shape demand response supply by technology and state
  - Selected by the `dr_shapescen` switch; deflated to 2004$ during input processing using the `dr_shape` dollar year in `dollaryear.csv`
  - Populated with placeholder data such that demand response shape is a zero cost resource

- `hyd_add_upg_cap.csv`: Cumulative increase in available hydropower upgrade capacity [MW] relative to the base year, by region, technology, resource bin, and year

- `hydcap.csv`: Available hydropower supply curve capacity [MW] by technology, resource class, and region

- `hydcost.csv`: Hydropower supply curve capital cost [$/kW] by technology, resource class, and region
  - Converted to $/MW when loaded into `rsc_dat`; the dollar year is given in `dollaryear.csv`

- `interconnection_land.h5`: Land-based interconnection characteristics for each reV supply curve point (`sc_point_gid`): site and point-of-interconnection coordinates, FIPS code, transmission line GID and type, spur line and network reinforcement distances [km], and spur, POI, reinforcement, and total transmission costs [$/MW]
  - Written by `hourlize/write_site_parameters.py`; the dollar year is stored as an attribute on the h5 file

- `interconnection_offshore.h5`: Offshore interconnection characteristics for each reV supply curve point, in the same format as `interconnection_land.h5`
  - Written by `hourlize/write_site_parameters.py`

- `metadata/`: Configuration files recording how each supply curve and capacity factor profile was generated
  - One subfolder per technology and siting access case (e.g., `upv_reference/`), each with the hourlize settings (`config.json`) and, for UPV and wind, the reV pipeline configuration files (`config_*.json` / `config_*.json5`) from the underlying reV run; land-based wind folders also include the SAM turbine file (`sam_*.json5`)
  - Written by `hourlize/resource.py` when the hourlize `copy_to_reeds` option is on
  - `distpv_county/` holds the SAM PV system settings for residential and commercial distributed PV

- `rev_paths.csv`: Paths to the reV supply curve and generation runs backing each technology, giving the siting access switch and case, supply curve and capacity factor paths, and the original reV case and supply curve file names

- `supplycurve_egs-reference.csv`: Enhanced geothermal (EGS) supply curve by reV supply curve point: resource class, available capacity [MW], capital cost adder [$/MW], capacity factor, and mean resource temperature [deg C]

- `supplycurve_psh-*.csv`: Pumped storage hydropower supply curve by site: upper and lower reservoir coordinates, available capacity [MW], and capital cost adder [$/MW]; the dollar year is given in `dollaryear.csv`. Citation: [https://www.nlr.gov/gis/psh-supply-curves](https://www.nlr.gov/gis/psh-supply-curves)
  - `supplycurve_psh-8hr_limited.csv`: assuming 8 hour duration for the limited siting scenario
  - `supplycurve_psh-8hr_open.csv`: assuming 8 hour duration for the open siting scenario
  - `supplycurve_psh-8hr_reference.csv`: assuming 8 hour duration for the reference siting scenario
  - `supplycurve_psh-10hr_limited.csv`: assuming 10 hour duration for the limited siting scenario
  - `supplycurve_psh-10hr_open.csv`: assuming 10 hour duration for the open siting scenario
  - `supplycurve_psh-10hr_reference.csv`: assuming 10 hour duration for the reference siting scenario
  - `supplycurve_psh-12hr_limited.csv`: assuming 12 hour duration for the limited siting scenario
  - `supplycurve_psh-12hr_open.csv`: assuming 12 hour duration for the open siting scenario
  - `supplycurve_psh-12hr_reference.csv`: assuming 12 hour duration for the reference siting scenario

- `supplycurve_upv-*.csv`: UPV supply curve from reV. Capacity numbers are in MW_DC and cost numbers are in $/MW_AC. Citation: [https://docs.nlr.gov/docs/fy25osti/91900.pdf](https://docs.nlr.gov/docs/fy25osti/91900.pdf)
  - `supplycurve_upv-limited.csv`: limited siting scenario
  - `supplycurve_upv-open.csv`: open siting scenario
  - `supplycurve_upv-reference.csv`: reference siting scenario

- `supplycurve_wind-ofs-*.csv`: Offshore wind supply curve from reV. Citation: [https://docs.nlr.gov/docs/fy25osti/91900.pdf](https://docs.nlr.gov/docs/fy25osti/91900.pdf)
  - `supplycurve_wind-ofs-limited.csv`: limited siting scenario
  - `supplycurve_wind-ofs-open.csv`: open siting scenario 
  - `supplycurve_wind-ofs-reference.csv`: reference siting scenario

- `supplycurve_wind-ons-*.csv`: Land-based wind supply curve. Citation: [https://docs.nlr.gov/docs/fy25osti/91900.pdf](https://docs.nlr.gov/docs/fy25osti/91900.pdf)
  - `supplycurve_wind-ons-limited.csv`: limited siting scenario
  - `supplycurve_wind-ons-open.csv`: open siting scenario
  - `supplycurve_wind-ons-reference.csv`: reference siting scenario

- `trans_intra_cost_adder.csv`: Intra-zone transmission cost adder [2004$/kW] by technology
