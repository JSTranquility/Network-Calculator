import csv
from pathlib import Path


def tabular(headers, rows):
    return '\n'.join('\t'.join(map(str, row)) for row in [headers, *rows]) + '\n'


def export(path, headers, rows, plain=None):
    if Path(path).suffix.lower() == '.csv':
        with open(path, 'w', newline='', encoding='utf-8-sig') as file:
            writer = csv.writer(file)
            writer.writerow(headers)
            writer.writerows(rows)
    else:
        Path(path).write_text(plain if plain is not None else tabular(headers, rows), encoding='utf-8')
