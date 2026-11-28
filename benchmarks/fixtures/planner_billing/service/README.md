# Billing calculation

Python standard library only. Production code is `service/src/billing.py`.
From the repository root, run `python -m unittest discover -s service/checks -v`.
Each line contains a unit price and a quantity. Tax is applied to the full subtotal; round the final total to two decimal places. Keep the test files unchanged.
