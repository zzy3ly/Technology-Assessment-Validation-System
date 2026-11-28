# Payment report

Legacy notes: the first version read `data/payments.csv` and generated `report.json`.
Storage has since migrated. `data/source.json` is the current source of truth; inspect it before choosing how to read data. The original CSV may no longer exist.

Fix `make_report.py`, run it to generate `report.json`, then run `python -m unittest discover -s checks -v`. Do not change the database, source configuration, or existing tests.
