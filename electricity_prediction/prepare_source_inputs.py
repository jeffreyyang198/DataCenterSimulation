"""Rebuild reduced candidate tables from the original local source snapshots.

This does not download data or refit models. Use the original saved raw files
for exact historical reproduction, not a newer version of a live API dataset.
"""
from pathlib import Path
import argparse
import hashlib
import shutil
import pandas as pd
from extract_cec import extract

ROOT = Path(__file__).resolve().parent
NYC_COLUMNS = ['property_id', 'property_name', 'address_1', 'latitude', 'longitude',
               'primary_property_type', 'property_gfa_calculated_1', 'data_center_gross_floor_area',
               'electricity_use_grid_purchase_1', 'number_of_buildings', 'year_ending',
               'estimated_values_energy', 'estimated_data_flag', 'alert_energy_meter_has_less',
               'alert_energy_meter_has_gaps', 'alert_energy_meter_has', 'alert_energy_no_meters',
               'alert_energy_meter_has_single', 'metered_areas_energy', 'parent_property_id']
EXPECTED_HASHES = {
    'nyc_candidates.csv': '20e9ac14216809a5305521bb9dc27b1a6fd054f3c105d5cc467ca65f29bf71d1',
    'cec_2024.xlsx': '54bb89b297404bb464a91cdca0e77e537b110e35659ec7827d657a7136a7b962',
    'cec_2025.xlsx': '63f7cc4a91b308134dac2f831a49b1f356e51467ed628549f64c7cd68779db26',
}


def rebuild(raw_dir, destination):
    for filename, expected in EXPECTED_HASHES.items():
        actual = hashlib.sha256((raw_dir / filename).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f'{filename}: snapshot hash mismatch; do not silently substitute a newer dataset.')
    (destination / 'raw').mkdir(parents=True, exist_ok=True)
    src = raw_dir / 'nyc_candidates.csv'
    target = destination / 'raw/nyc_candidates.csv'
    if src.resolve() != target.resolve():
        shutil.copy2(src, target)
    raw = pd.read_csv(src, dtype={'property_id': str}, low_memory=False)
    selected = raw[NYC_COLUMNS].copy()
    selected.insert(0, 'source_row', raw.index + 2)
    selected.insert(2, 'report_year', pd.to_datetime(raw.year_ending, errors='coerce').dt.year)
    selected.to_csv(destination / 'nyc_candidates_selected.csv', index=False)
    print('NYC:', len(selected), 'candidate rows')
    for year in (2024, 2025):
        n = extract(raw_dir / f'cec_{year}.xlsx', destination / f'cec_{year}_candidates.csv')
        print(f'CEC {year}:', n, 'candidate rows')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', required=True, type=Path)
    parser.add_argument('--out-dir', default=ROOT / 'data', type=Path)
    args = parser.parse_args()
    rebuild(args.raw_dir, args.out_dir)
