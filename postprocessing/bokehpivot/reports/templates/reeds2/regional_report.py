static_presets = [
    {
        'name': 'Final Total Capacity by BA (GW)',
        'sheet_name': 'capacity_ba',
        'result': 'Capacity BA (GW)',
        'preset': 'PCA Map Final by Tech',
        'config': {'explode_group': 'None'},
    },
    {
        'name': 'Final Transmission Capacity Network (GW)',
        'sheet_name': 'transmission_network',
        'result': 'Transmission Capacity Network (GW)',
        'preset': 'Map Final',
    },
    {
        'name': 'Final Bulk System Electricity Price by BA ($/MWh)',
        'sheet_name': 'bulk_price_ba',
        'result': 'Requirement Prices and Quantities BA Annual',
        'preset': 'Energy Price Final BA Map ($/MWh)',
        'config': {'filter': {'type': ['tot', 'q_load']}},
    },
]
