# Saved-result audits

These checks consume generated benchmark results rather than exercising the runtime alone.

Generate recovery results from the repository root:

```sh
python -m benchmarks.run_recovery_ab
python -m unittest discover -s benchmarks/audits
```

Generated data stays in the ignored `test_outputs/` directory. Mixed unit/experiment tests remain in `tests/`; some also require locally generated artifacts.
