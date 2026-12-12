"""Reduce the archived CEC workbooks to data-center candidate rows.

The original workbook row numbers and column names are retained. This parser
is specific to the two archived workbook layouts; it is not a universal Excel reader.
"""
from pathlib import Path
import argparse
import csv
import re
import zipfile
from lxml import etree as E

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
ROOT = Path(__file__).resolve().parent


def extract(workbook, destination):
    count = 0
    with zipfile.ZipFile(workbook) as z:
        strings = [''.join(si.itertext()) for si in E.fromstring(z.read('xl/sharedStrings.xml'))]
        with z.open('xl/worksheets/sheet1.xml') as inp, destination.open('w', newline='', encoding='utf-8') as out:
            writer = csv.writer(out)
            columns = None
            for _, row in E.iterparse(inp, events=('end',), tag=NS + 'row'):
                rid = int(row.get('r'))
                values = {}
                for cell in row:
                    value = cell.find(NS + 'v')
                    val = value.text if value is not None else ''
                    values[re.sub(r'\d+', '', cell.get('r'))] = strings[int(val)] if cell.get('t') == 's' and val else val
                if rid == 3:
                    columns = list(values)
                    if 'Portfolio Manager Property ID' not in values.values():
                        raise ValueError('Unexpected workbook header; inspect layout before using.')
                    writer.writerow(['source_row'] + [values[k] for k in columns])
                elif rid > 3 and any('data center' in str(values.get(k, '')).lower() for k in ('I', 'J')):
                    if columns is None:
                        raise ValueError('Missing expected header row.')
                    writer.writerow([rid] + [values.get(k, '') for k in columns])
                    count += 1
                row.clear()
                while row.getprevious() is not None:
                    del row.getparent()[0]
    if count == 0:
        raise ValueError('No candidates found; inspect workbook layout.')
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-dir', type=Path, default=ROOT / 'data/raw')
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'data')
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for year in (2024, 2025):
        target = args.out_dir / f'cec_{year}_candidates.csv'
        count = extract(args.raw_dir / f'cec_{year}.xlsx', target)
        print(year, count, 'candidate rows')
