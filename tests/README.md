# Tests

Python regression tests and saved-result audits live in this directory. Optional end-to-end checks live in `smoke/`. Generated artifacts are kept in the ignored `artifacts/` directory.

Generate recovery results from the repository root:

```sh
python -m benchmarks.run_recovery_ab
python -m unittest discover -s tests -p 'test_recovery_benchmark.py'
```

Run the full Python suite with `python -m unittest discover -s tests`. Some integration tests require a local SearXNG service or saved experiment artifacts. The intentionally failing examples under `benchmarks/fixtures/` are benchmark inputs, not additional project test entry points.

Frontend tests are grouped in `frontend/agentic-seek-front/src/__tests__/`, as react-scripts discovers tests only inside its source tree. Run `npm test -- --watchAll=false` from the frontend app directory. `src/setupTests.js` remains the framework's initialization entry point.

Smoke checks: `python tests/smoke/web_live_smoke.py --help` and `node tests/smoke/web_ui_smoke.cjs`. Live model calls require the existing explicit flags. Smoke output goes to `tests/artifacts/smoke/`.
