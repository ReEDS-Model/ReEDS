import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

# User-specified technology to plot
TECHNOLOGY = 'dr_shed_1'  # Change to 'dr_shape_1', 'dr_shift_1', etc.
# Read the cases CSV file
cases_df = pd.read_csv('example_partial_EI_1yr.csv', comment='#')
fig_name = f'supply_curve_cap_EI_partial_1yr.png'

def get_dr_type(tech):
    """Extract DR type (dr_shed, dr_shape, dr_shift) from technology name"""
    if tech.startswith('dr_shed'):
        return 'dr_shed'
    elif tech.startswith('dr_shape'):
        return 'dr_shape'
    elif tech.startswith('dr_shift'):
        return 'dr_shift'
    return None

def get_supply_curve_cap(case_path, tech):
    """Get supply curve capacity for a specific DR technology, scaled by capacity scalar"""
    dr_type = get_dr_type(tech)
    if not dr_type:
        return {}

    # Read supply curve capacity
    cap_file = Path(case_path) / 'inputs_case' / f'{dr_type}_cap.csv'
    if not cap_file.exists():
        return {}

    dfcap = pd.read_csv(cap_file)
    dfcap = dfcap[dfcap['tech'] == tech]

    if dfcap.empty:
        return {}

    # Read capacity scalar multipliers
    scalar_file = Path(case_path) / 'inputs_case' / f'{dr_type}_capacity_scalar.csv'
    if not scalar_file.exists():
        return {}

    df_scalar = pd.read_csv(scalar_file)
    df_scalar = df_scalar[df_scalar['tech'] == tech]

    if df_scalar.empty:
        return {}

    # Get region columns (all columns except 'tech' and 'r')
    region_cols = [col for col in dfcap.columns if col not in ['tech']]

    # Get year columns from scalar (all columns except 'tech' and 'r')
    year_cols = [col for col in df_scalar.columns if col not in ['tech', 'r']]
    year_cols = sorted([int(y) for y in year_cols])

    # For each year, sum across regions and multiply by scalar
    dfcap_by_year = {}

    for year in year_cols:
        year_str = str(year)

        # Sum capacity across regions
        total_cap = dfcap[region_cols].sum(axis=1).values[0] / 1000  # Convert to GW

        # Get scalar for this year
        scalar = df_scalar[year_str].values[0]

        # Apply scalar
        scaled_cap = total_cap * scalar
        dfcap_by_year[year] = scaled_cap

    return dfcap_by_year

def get_actual_cap(case_path, tech):
    """Get actual capacity built for a specific technology from cap.csv"""
    cap_file = Path(case_path) / 'outputs' / 'cap.csv'

    if not cap_file.exists():
        return {}

    cap_df = pd.read_csv(cap_file)
    cap_df = cap_df[cap_df['i'] == tech]

    if cap_df.empty:
        return {}

    # Aggregate by year, sum across regions
    cap_by_year = cap_df.groupby('t')['Value'].sum() / 1000  # Convert to GW

    return cap_by_year.to_dict()

def get_retirements(case_path, tech):
    """Get annual retirements for a specific technology from ret_ann.csv"""
    ret_file = Path(case_path) / 'outputs' / 'ret_ann.csv'

    if not ret_file.exists():
        return {}

    ret_df = pd.read_csv(ret_file)
    ret_df = ret_df[ret_df['i'] == tech]

    if ret_df.empty:
        return {}

    # Aggregate by year, sum across regions
    ret_by_year = ret_df.groupby('t')['Value'].sum() / 1000  # Convert to GW

    return ret_by_year.to_dict()

# # Read the cases CSV file
# cases_df = pd.read_csv('example_miso_8vs1yr.csv', comment='#')

# Remove empty rows
cases_df = cases_df.dropna(subset=['casepath'])

# Get unique cases (rows that contain data)
cases = []
for idx, row in cases_df.iterrows():
    casepath = row['casepath'].strip()
    casename = row['casename'].strip()
    if casepath and casename:
        cases.append({'path': casepath, 'name': casename})

print(f"Found {len(cases)} cases")
print(f"Plotting technology: {TECHNOLOGY}")

# Create figure with subplots
n_cases = len(cases)
n_cols = min(3, n_cases)
n_rows = (n_cases + n_cols - 1) // n_cols

fig, axes = plt.subplots(n_rows, n_cols, figsize=(15, 5*n_rows))
if n_cases == 1:
    axes = [axes]
elif n_rows == 1:
    axes = axes.flatten()
elif n_cols == 1:
    axes = axes.flatten()
else:
    axes = axes.flatten()

# Process each case
for idx, case in enumerate(cases):
    ax = axes[idx]
    case_path = case['path']

    # Get supply curve potential capacity (scaled by multiplier for each year)
    sc_cap = get_supply_curve_cap(case_path, TECHNOLOGY)
    # Get actual capacity built
    actual_cap = get_actual_cap(case_path, TECHNOLOGY)
    # Get retirements
    retirements = get_retirements(case_path, TECHNOLOGY)

    if not sc_cap and not actual_cap and not retirements:
        ax.text(0.5, 0.5, f"No data for {TECHNOLOGY}\n{case['name']}",
                ha='center', va='center', transform=ax.transAxes)
        ax.set_title(case['name'])
        continue

    # Get years from all datasets
    years = sorted(set(list(sc_cap.keys()) + list(actual_cap.keys()) + list(retirements.keys())))

    if not years:
        ax.text(0.5, 0.5, f"No data for {TECHNOLOGY}\n{case['name']}",
                ha='center', va='center', transform=ax.transAxes)
        ax.set_title(case['name'])
        continue

    # Prepare data for plotting
    sc_values = [sc_cap.get(year, 0) for year in years]
    actual_values = [actual_cap.get(year, 0) for year in years]
    retirement_values = [retirements.get(year, 0) for year in years]

    # Create line plot with three series
    x = np.arange(len(years))
    width = 0.25

    ax.bar(x - width, sc_values, width, label='Supply Curve Potential', alpha=0.8)
    ax.bar(x, actual_values, width, label='Capacity Built', alpha=0.8)
    ax.bar(x + width, retirement_values, width, label='Retirements', alpha=0.8)

    ax.set_xlabel('Year')
    ax.set_ylabel('Capacity (GW)')
    ax.set_title(f"{case['name']}")
    ax.set_xticks(x)
    ax.set_xticklabels(years, rotation=90, fontsize=7)
    ax.legend(fontsize=7)
    ax.grid(axis='y', alpha=0.3)

# Remove unused subplots
for idx in range(n_cases, len(axes)):
    fig.delaxes(axes[idx])

plt.tight_layout()
plt.savefig(f'supply_curve_capacity_{fig_name}.png', dpi=150, bbox_inches='tight')
print(f"Plot saved to supply_curve_capacity_{fig_name}.png")
