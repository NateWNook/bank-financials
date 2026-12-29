#!/usr/bin/env python3
"""Build the community bank dataset used by the lookup app.

Source: FDIC BankFind Suite API (public), https://api.fdic.gov/banks/docs/

Two calls are joined on the FDIC certificate number:
  institutions  active banks carrying the FDIC community bank designation (CB = 1)
  financials    Call Report figures for one reporting date

Output
  docs/data/community_banks.json   one record per bank
  docs/data/community_banks.csv    same data, flat

Fields (FDIC reports dollar amounts in thousands; this script converts to USD)
  total_assets     ASSET
  net_income_ytd   NETINC, year to date
  total_income_ytd INTINC (interest income) + NONII (non-interest income)
  equity           EQ, total equity capital
  roaa             ROA as published by the FDIC: annualised year-to-date net
                   income as a percentage of average total assets
  roe              ROE as published by the FDIC: annualised year-to-date net
                   income as a percentage of average equity
  assets_history   ASSET for each quarter listed in history_periods (the eight
                   quarters before the reporting date, then the reporting date)

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.fdic.gov/banks"
PAGE = 10000
INSTITUTION_FIELDS = "CERT,NAME,CITY,STALP,REPDTE"
FINANCIAL_FIELDS = "CERT,REPDTE,ASSET,NETINC,INTINC,NONII,EQ,ROA,ROE"


def fetch_all(endpoint: str, filters: str, fields: str) -> list[dict]:
    """Page through an FDIC endpoint and return the bare records."""
    records, offset = [], 0
    while True:
        query = urllib.parse.urlencode({
            "filters": filters, "fields": fields, "limit": PAGE, "offset": offset,
            "sort_by": "CERT", "sort_order": "ASC", "format": "json",
        })
        request = urllib.request.Request(f"{API}/{endpoint}?{query}",
                                         headers={"User-Agent": "bank-financials-pipeline"})
        with urllib.request.urlopen(request) as response:
            payload = json.load(response)
        page = [unwrap(item) for item in payload.get("data", [])]
        records.extend(page)
        total = payload.get("meta", {}).get("total", len(records))
        offset += PAGE
        if not page or len(records) >= total:
            return records


def unwrap(item: dict) -> dict:
    """The API wraps each record as {"data": {...}, "score": n}."""
    return item["data"] if isinstance(item.get("data"), dict) else item


def normalise_date(value) -> str:
    """Return YYYYMMDD from either 09/30/2026 or 20260930."""
    text = str(value)
    if "/" in text:
        month, day, year = text.split("/")
        return f"{year}{int(month):02d}{int(day):02d}"
    return text


def previous_quarter_ends(report_date: str, count: int) -> list[str]:
    """Return the `count` quarter-end dates (YYYYMMDD) before report_date, oldest first."""
    year, month = int(report_date[:4]), int(report_date[4:6])
    last_day = {3: 31, 6: 30, 9: 30, 12: 31}
    dates = []
    for _ in range(count):
        month -= 3
        if month <= 0:
            month += 12
            year -= 1
        dates.append(f"{year}{month:02d}{last_day[month]}")
    return dates[::-1]


def _usd(thousands):
    return None if thousands is None else round(float(thousands) * 1000)


def _pct(value):
    return None if value is None else round(float(value), 2)


def build(institutions: list[dict], financials: list[dict], report_date: str, history=None) -> dict:
    """history maps an earlier report date (YYYYMMDD) to a list of {CERT, ASSET} rows."""
    by_cert = {str(row["CERT"]): row for row in financials}
    earlier = sorted((date, {str(r["CERT"]): r.get("ASSET") for r in rows})
                     for date, rows in (history or {}).items() if date < report_date)
    history_periods = [f"{d[:4]}-{d[4:6]}" for d, _ in earlier] + [f"{report_date[:4]}-{report_date[4:6]}"]
    records = []
    for bank in institutions:
        cert = str(bank["CERT"])
        fin = by_cert.get(cert)
        if not fin or fin.get("ASSET") is None:
            continue
        interest, non_interest = fin.get("INTINC"), fin.get("NONII")
        total_income = None
        if interest is not None or non_interest is not None:
            total_income = (interest or 0) + (non_interest or 0)
        records.append({
            "cert": cert,
            "name": bank.get("NAME", "").strip(),
            "city": bank.get("CITY", "").strip(),
            "state": bank.get("STALP", "").strip(),
            "total_assets": _usd(fin["ASSET"]),
            "net_income_ytd": _usd(fin.get("NETINC")),
            "total_income_ytd": _usd(total_income),
            "equity": _usd(fin.get("EQ")),
            "roaa": _pct(fin.get("ROA")),
            "roe": _pct(fin.get("ROE")),
            "assets_history": [_usd(assets.get(cert)) for _, assets in earlier] + [_usd(fin["ASSET"])],
        })
    records.sort(key=lambda r: r["total_assets"], reverse=True)
    return {
        "source": "FDIC BankFind Suite",
        "source_url": "https://banks.data.fdic.gov/",
        "definition": "Active FDIC-insured institutions with the FDIC community bank designation",
        "as_of": f"{report_date[:4]}-{report_date[4:6]}",
        "history_periods": history_periods,
        "count": len(records),
        "banks": records,
    }


def write_outputs(dataset: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "community_banks.json", "w", encoding="utf-8") as fh:
        json.dump(dataset, fh, separators=(",", ":"))
    fields = list(dataset["banks"][0].keys()) if dataset["banks"] else []
    with open(out_dir / "community_banks.csv", "w", encoding="utf-8", newline="") as fh:
        fields = [f for f in fields if f != "assets_history"]
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(dataset["banks"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report-date", help="YYYYMMDD; defaults to the latest date the FDIC lists")
    parser.add_argument("--history-quarters", type=int, default=8,
                        help="earlier quarters to fetch for the asset history chart (default 8)")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "docs" / "data"))
    args = parser.parse_args(argv)

    institutions = fetch_all("institutions", "ACTIVE:1 AND CB:1", INSTITUTION_FIELDS)
    if not institutions:
        raise SystemExit("The FDIC returned no community banks; check the API.")
    report_date = args.report_date or max(normalise_date(b["REPDTE"]) for b in institutions if b.get("REPDTE"))
    financials = fetch_all("financials", f"REPDTE:{report_date}", FINANCIAL_FIELDS)
    if not financials:
        raise SystemExit(f"The FDIC returned no financials for {report_date}.")

    history = {date: fetch_all("financials", f"REPDTE:{date}", "CERT,REPDTE,ASSET")
               for date in previous_quarter_ends(report_date, args.history_quarters)}

    dataset = build(institutions, financials, report_date, history)
    if dataset["count"] < len(institutions) * 0.9:
        raise SystemExit(f"Only {dataset['count']} of {len(institutions)} banks matched financials; not writing output.")
    write_outputs(dataset, Path(args.out))
    print(f"Wrote {dataset['count']} community banks as of {dataset['as_of']} to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
