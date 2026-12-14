# Contributing

Tradebot is alpha, paper-first educational software, **not financial advice** or
an investment service. Passing tests does not establish profitability or live readiness.

## Setup and checks

Use Python 3.11 in a virtual environment, then from the repository root:

```sh
pip install -e ".[dev]"
make test
make lint
```

On Windows PowerShell without Make, run the equivalent commands:

```powershell
python -m pytest
python -m ruff check src tests
python -m mypy src
```

The default tests use local/synthetic data and mocked exchange/alert transports;
no exchange keys are required. Do not enable live trading to test a PR.

## Pull requests

- Keep changes focused, explain why they are needed, and link a roadmap item or issue.
- Add regression tests for behavior changes; include commands and actual results.
- Preserve Decimal accounting, fail-closed safety boundaries and the existing risk gates.
  Never clear holds or relax validation to make a test pass.
- Distinguish local evidence from real exchange/host acceptance. Report failed gates honestly.
- Never commit `.env`, credentials, private keys, runtime databases or private account screenshots.
  Redact logs before attaching them. Report suspected leaked credentials privately to the
  repository owner rather than pasting them into a public issue.

See [remaining work](docs/REMAINING_WORK.md) and [checklist](docs/CHECKLIST.md).
