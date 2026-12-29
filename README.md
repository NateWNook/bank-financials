# U.S. Community Bank Financials

A small data pipeline and lookup app for U.S. community banks. Search any bank
by name and see its total assets, income, return on average assets (ROAA) and
return on equity. Selecting a bank also shows a line chart of its total assets
by quarter over the last two years.

**Live app: <https://natewnook.github.io/bank-financials/>**

All figures come from the FDIC BankFind Suite API, which is public. A companion
project covers credit unions: <https://github.com/NateWNook/cu-financials>.

## What counts as a community bank

Active FDIC-insured institutions that carry the FDIC's own community bank
designation (`CB = 1` in BankFind). The FDIC assigns it from a bank's
activities, funding and geographic footprint, not from an asset cut-off alone.

## What is in this repository

| Path | Purpose |
|---|---|
| `pipeline/build_dataset.py` | Calls the FDIC API and writes the dataset |
| `docs/index.html` | The lookup app: a single static page, no build step |
| `docs/data/` | Generated dataset (`community_banks.json` and `.csv`) |
| `tests/test_pipeline.py` | Unit tests on fictional records shaped like the API output |
| `.github/workflows/refresh-data.yml` | Manual workflow that rebuilds the dataset |

## Metric definitions

| Metric | Definition | FDIC field |
|---|---|---|
| Total assets | Balance at the reporting date | `ASSET` |
| Net income (YTD) | Year-to-date net income or loss | `NETINC` |
| Total income (YTD) | Interest income plus non-interest income | `INTINC` + `NONII` |
| Equity capital | Total equity capital | `EQ` |
| ROAA | Annualised net income as a percentage of average assets, as published | `ROA` |
| Return on equity | Annualised net income as a percentage of average equity, as published | `ROE` |
| Asset history | Total assets for the reporting date and the eight quarters before it | `ASSET` |

The FDIC reports dollar amounts in thousands; the pipeline converts them to
dollars. The two ratios are taken as the FDIC publishes them and are not
recalculated here.

## Build the dataset

Requires Python 3.9 or later. No third-party packages.

```bash
# Latest reporting date the FDIC lists
python pipeline/build_dataset.py

# A specific reporting date
python pipeline/build_dataset.py --report-date 20260930
```

## Run the app locally

```bash
python -m http.server --directory docs 8000
```

Then open <http://localhost:8000>.

## Run the tests

```bash
python -m unittest discover tests
```

## Design notes

- The community bank list and the financial figures come from two API
  endpoints and are joined on the FDIC certificate number.
- The pipeline refuses to write output if fewer than 90% of listed banks match
  a financial record, so a partial API response cannot silently replace a good
  dataset.
- The app is a static page that loads one JSON file, so it can be hosted on
  GitHub Pages with nothing to run on a server.
- The test records are fictional. No private or client data is used anywhere
  in this project.

## Data source and disclaimer

Source: Federal Deposit Insurance Corporation, BankFind Suite. Provided for
information only.
