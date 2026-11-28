import csv
import json
from pathlib import Path


def main():
    with open('data/payments.csv', newline='', encoding='utf-8') as stream:
        paid = [row for row in csv.DictReader(stream) if row['status'] == 'paid']
    report = {'paid_count': len(paid), 'paid_total': sum(float(row['amount']) for row in paid)}
    Path('report.json').write_text(json.dumps(report), encoding='utf-8')


if __name__ == '__main__':
    main()
