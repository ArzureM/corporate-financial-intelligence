from pathlib import Path

import pandas as pd

from src.financial_processor import FinancialProcessor
from src.ratio_engine import RatioEngine
from src.issuer import DEMO_CIKS

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "research" / "filing_reference.csv"
APPLE_ARCHIVE = ROOT / "research" / "apple_annual_facts.csv"


def load_statement_snapshot(ticker, name):
    rows = pd.read_csv(REFERENCE, keep_default_na=False)
    rows = rows.loc[rows["ticker"].eq(ticker)]
    cik = DEMO_CIKS[ticker]
    prefix = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
    if not rows["filing_url"].str.startswith(prefix, na=False).all():
        raise ValueError("Archived filing does not match the issuer.")
    if ticker == "AAPL" and APPLE_ARCHIVE.exists():
        archive = pd.read_csv(APPLE_ARCHIVE, keep_default_na=False)
        if not (archive["ticker"].eq(ticker) & archive["filing_url"].str.startswith(prefix, na=False)).all():
            raise ValueError("Archived filing does not match the issuer.")
        rows = pd.concat([archive, rows], ignore_index=True).drop_duplicates(
            ["period_end", "metric"], keep="last")
    if rows.empty:
        raise ValueError("No archived statements for this ticker.")

    frame = rows.pivot(index="period_end", columns="metric", values="value_usd")
    frame = frame.reindex(columns=FinancialProcessor.METRICS).sort_index()
    frame.index = pd.DatetimeIndex(frame.index, name="Fiscal Period End")
    provenance = {}
    for row in rows.itertuples(index=False):
        provenance.setdefault(row.period_end, {})[row.metric] = {
            "derived": row.basis != "reported",
            "formula": row.basis if row.basis != "reported" else None,
            "filing_url": row.filing_url, "filed": row.filed or None,
            "tag": getattr(row, "tag", None) if pd.notna(getattr(row, "tag", None)) else None,
        }
    for metric, left, right in (
        ("Gross Profit", "Revenue", "Cost of Revenue"),
        ("Free Cash Flow", "Operating Cash Flow", "Capital Expenditures"),
    ):
        values = frame[left] - frame[right]
        if metric not in frame:
            frame[metric] = float("nan")
        for end in values.index[frame[metric].isna() & values.notna()]:
            provenance[end.date().isoformat()][metric] = {
                "derived": True, "formula": f"{left} minus {right}",
            }
        frame[metric] = frame[metric].fillna(values)
    frame = frame.join(RatioEngine(frame).calculate_ratios())
    frame["Ticker"], frame["Company"] = ticker, name
    frame.attrs.update(cik=cik, source="Offline annual filing snapshot", provenance=provenance,
                       snapshot_basis="Annual filing statement values and comparative columns")
    return frame
