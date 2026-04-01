#!/usr/bin/env python3
"""
CVR Labor Cost Analysis
Query Copenhagen companies from the Danish Central Business Register (CVR),
extract labor cost ratios from financial statements, and export qualifying
companies (ratio >= threshold) to CSV.

Usage:
    python run.py [--municipality 0101] [--threshold 0.70] [--output FILE] [--max-pages N]
"""
import argparse
import logging
import os
import sys

from dotenv import load_dotenv
from tqdm import tqdm

from cvr_analysis.client import CVRClient, get_session, AuthenticationError
from cvr_analysis.paginator import paginate
from cvr_analysis.extractor import extract_company_record
from cvr_analysis.exporter import export_csv

load_dotenv()

logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s %(name)s: %(message)s",
)


def main():
    parser = argparse.ArgumentParser(description="CVR Labor Cost Analysis")
    parser.add_argument("--municipality", default="0101",
                        help="Municipality code (default: 0101 = Copenhagen)")
    parser.add_argument("--threshold", type=float, default=0.70,
                        help="Minimum labor cost ratio (default: 0.70)")
    parser.add_argument("--output", default="output/copenhagen_labor_intensive_companies.csv",
                        help="Output CSV path")
    parser.add_argument("--max-pages", type=int, default=None,
                        help="Limit number of pages (for testing)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable debug logging")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        session = get_session()
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    client = CVRClient(session)
    records = []
    total_checked = 0
    total_no_regnskab = 0
    total_no_labor = 0

    print(f"Querying CVR for municipality {args.municipality}, "
          f"labor ratio threshold {args.threshold:.0%}")
    if args.max_pages:
        print(f"(Test mode: max {args.max_pages} pages)")

    try:
        pages = paginate(client, args.municipality, max_pages=args.max_pages)
        with tqdm(unit="companies", desc="Processing") as pbar:
            for batch in pages:
                for hit in batch:
                    total_checked += 1
                    source = hit.get("_source", {})
                    vr = source.get("Vrvirksomhed", source)
                    if not vr.get("regnskab"):
                        total_no_regnskab += 1
                        pbar.update(1)
                        continue

                    record = extract_company_record(hit, threshold=args.threshold)
                    if record is None:
                        total_no_labor += 1
                    else:
                        records.append(record)
                    pbar.update(1)
                pbar.set_postfix(qualifying=len(records))

    except AuthenticationError as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted — saving partial results...")

    print(f"\nSummary:")
    print(f"  Total companies checked : {total_checked}")
    print(f"  No financial statements : {total_no_regnskab}")
    print(f"  Below threshold         : {total_no_labor}")
    print(f"  Qualifying (>= {args.threshold:.0%})   : {len(records)}")

    if records:
        export_csv(records, args.output)
    else:
        print("No qualifying companies found.")


if __name__ == "__main__":
    main()
