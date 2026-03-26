#!/usr/bin/env python3
"""
CVR Labor Cost Analysis
-----------------------
Queries the Danish CVR (Central Business Register) API for companies in
Copenhagen (municipality 0101), extracts labor cost ratios from annual
reports, and outputs companies where lønomkostninger >= 70% of total costs.

Requires credentials from https://data.virk.dk (free registration).
Set CVR_USER and CVR_PASS in a .env file or as environment variables.
"""

import csv
import os
import sys
import time
import logging
from typing import Optional

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

CVR_USER = os.getenv("CVR_USER", "")
CVR_PASS = os.getenv("CVR_PASS", "")

BASE_URL = "http://distribution.virk.dk"
COMPANY_INDEX = f"{BASE_URL}/cvr-permanent/virksomhed/_search"
REPORT_INDEX = f"{BASE_URL}/offentliggoerelser/_search"

MUNICIPALITY_CODE = "0101"   # Copenhagen
LABOR_COST_RATIO_THRESHOLD = 0.70
PAGE_SIZE = 100
REQUEST_DELAY = 0.25  # seconds between requests (be polite)

OUTPUT_FILE = "cph_high_labor_cost_companies.csv"

# XBRL concept names for labor/staff costs (Danish GAAP & IFRS variants)
LABOR_COST_CONCEPTS = {
    "EmployeeBenefitsExpense",          # IFRS / Danish GAAP
    "StaffCosts",
    "WagesAndSalaries",
    "LoonomkostningerInklAktiebaseredeOrdninger",
    "Loenomkostninger",
    "PersonaleomkostningerIAlt",
    "PersonaleOmkostninger",
}

# XBRL concepts that represent total operating costs or total expenses
TOTAL_COST_CONCEPTS = {
    "CostsAndExpensesTotal",
    "OperatingExpenses",
    "TotalCosts",
    "OmkostningerIAlt",
    "DriftsomkostningerIAlt",
    "ProfitLossFromOrdinaryActivitiesBeforeTax",  # fallback via revenue - EBIT
}

# Industry codes to include (all if empty)
NACE_FILTER: list[str] = []

CSV_FIELDS = [
    "cvr_number",
    "company_name",
    "status",
    "industry_code",
    "industry_description",
    "employees_interval",
    "address",
    "postal_code",
    "city",
    "phone",
    "email",
    "labor_cost_dkk",
    "total_cost_dkk",
    "labor_cost_ratio_pct",
    "report_year",
]


# ---------------------------------------------------------------------------
# CVR API helpers
# ---------------------------------------------------------------------------

def _session() -> requests.Session:
    s = requests.Session()
    s.auth = (CVR_USER, CVR_PASS)
    s.headers.update({"Content-Type": "application/json"})
    return s


SESSION = _session()


def _post(url: str, body: dict, retries: int = 4) -> dict:
    """POST with exponential backoff on transient failures."""
    delay = 2
    for attempt in range(retries):
        try:
            resp = SESSION.post(url, json=body, timeout=30)
            if resp.status_code == 401:
                log.error("Authentication failed – check CVR_USER / CVR_PASS in .env")
                sys.exit(1)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            if attempt == retries - 1:
                raise
            log.warning("Request failed (%s), retrying in %ds…", exc, delay)
            time.sleep(delay)
            delay *= 2
    return {}


# ---------------------------------------------------------------------------
# Step 1 – Fetch companies in municipality 0101
# ---------------------------------------------------------------------------

def fetch_companies(municipality: str = MUNICIPALITY_CODE) -> list[dict]:
    """Return all active companies in the given municipality."""
    log.info("Fetching companies in municipality %s …", municipality)
    companies: list[dict] = []
    scroll_id: Optional[str] = None
    scroll_url = f"{COMPANY_INDEX}?scroll=1m"

    query = {
        "size": PAGE_SIZE,
        "query": {
            "bool": {
                "must": [
                    {
                        "nested": {
                            "path": "virksomhedMetadata.nyesteBeliggenhedsadresse",
                            "query": {
                                "term": {
                                    "virksomhedMetadata.nyesteBeliggenhedsadresse.kommuneKode": municipality
                                }
                            },
                        }
                    }
                ],
                "filter": [
                    {"term": {"virksomhedsstatus": "NORMAL"}},
                ],
            }
        },
        "_source": [
            "cvrNummer",
            "virksomhedMetadata.nyesteNavn.navn",
            "virksomhedMetadata.nyesteBibranche1.branchekode",
            "virksomhedMetadata.nyesteBibranche1.branchetekst",
            "virksomhedMetadata.nyesteHovedbranche.branchekode",
            "virksomhedMetadata.nyesteHovedbranche.branchetekst",
            "virksomhedMetadata.nyesteAarsbeskaeftigelse.intervalKodeAntalAnsatte",
            "virksomhedMetadata.nyesteBeliggenhedsadresse.vejnavn",
            "virksomhedMetadata.nyesteBeliggenhedsadresse.husnummerFra",
            "virksomhedMetadata.nyesteBeliggenhedsadresse.postnummer",
            "virksomhedMetadata.nyesteBeliggenhedsadresse.postdistrikt",
            "virksomhedMetadata.nyesteKontaktoplysninger",
            "virksomhedsstatus",
        ],
    }

    # Initial request with scroll
    data = _post(scroll_url, query)
    scroll_id = data.get("_scroll_id")
    hits = data.get("hits", {}).get("hits", [])
    total = data.get("hits", {}).get("total", {})
    total_count = total.get("value", 0) if isinstance(total, dict) else total
    log.info("Total companies found: %d", total_count)

    companies.extend(hits)
    time.sleep(REQUEST_DELAY)

    # Scroll through remaining pages
    while scroll_id and len(hits) == PAGE_SIZE:
        scroll_body = {"scroll": "1m", "scroll_id": scroll_id}
        data = _post(f"{BASE_URL}/_search/scroll", scroll_body)
        scroll_id = data.get("_scroll_id")
        hits = data.get("hits", {}).get("hits", [])
        companies.extend(hits)
        log.info("  … fetched %d / %d", len(companies), total_count)
        time.sleep(REQUEST_DELAY)

    log.info("Fetched %d companies total.", len(companies))
    return companies


def parse_company(hit: dict) -> dict:
    """Extract flat company fields from an ES hit."""
    src = hit.get("_source", {})
    meta = src.get("virksomhedMetadata", {})
    addr = meta.get("nyesteBeliggenhedsadresse", {})

    branche = meta.get("nyesteHovedbranche") or meta.get("nyesteBibranche1") or {}
    kontakt = {}
    for k in meta.get("nyesteKontaktoplysninger", []):
        if k.get("kontaktoplysningstype") == "TELEFON":
            kontakt["phone"] = k.get("kontaktoplysning", "")
        elif k.get("kontaktoplysningstype") == "EMAIL":
            kontakt["email"] = k.get("kontaktoplysning", "")

    street = " ".join(
        filter(None, [addr.get("vejnavn"), str(addr.get("husnummerFra", "") or "")])
    )

    return {
        "cvr_number": str(src.get("cvrNummer", "")),
        "company_name": (meta.get("nyesteNavn") or {}).get("navn", ""),
        "status": src.get("virksomhedsstatus", ""),
        "industry_code": branche.get("branchekode", ""),
        "industry_description": branche.get("branchetekst", ""),
        "employees_interval": (meta.get("nyesteAarsbeskaeftigelse") or {}).get(
            "intervalKodeAntalAnsatte", ""
        ),
        "address": street,
        "postal_code": str(addr.get("postnummer", "")),
        "city": addr.get("postdistrikt", ""),
        "phone": kontakt.get("phone", ""),
        "email": kontakt.get("email", ""),
    }


# ---------------------------------------------------------------------------
# Step 2 – Fetch annual reports (offentliggoerelser) for a company
# ---------------------------------------------------------------------------

def fetch_latest_report_financials(cvr: str) -> Optional[dict]:
    """
    Return a dict with labor_cost, total_cost, and report_year for the most
    recent annual report that contains XBRL financial data for this CVR number.
    Returns None if no usable data found.
    """
    query = {
        "size": 5,
        "sort": [{"offentliggoerelsesDato": {"order": "desc"}}],
        "query": {
            "bool": {
                "must": [
                    {"term": {"cvrNummer": int(cvr)}},
                    {"term": {"dokumenter.dokumentType": "AARSRAPPORT"}},
                ]
            }
        },
        "_source": [
            "offentliggoerelsesDato",
            "regnskab",
            "dokumenter",
        ],
    }

    try:
        data = _post(REPORT_INDEX, query)
    except requests.RequestException as exc:
        log.debug("Report fetch failed for CVR %s: %s", cvr, exc)
        return None

    hits = data.get("hits", {}).get("hits", [])
    if not hits:
        return None

    for hit in hits:
        result = _extract_financials(hit.get("_source", {}))
        if result:
            return result

    return None


def _extract_financials(source: dict) -> Optional[dict]:
    """Parse XBRL regnskab block from an offentliggoerelser document."""
    regnskab = source.get("regnskab")
    if not regnskab:
        return None

    report_year = None
    dato = source.get("offentliggoerelsesDato", "")
    if dato:
        report_year = dato[:4]

    # The regnskab field contains a list of XBRL facts
    # Format varies; handle both dict-of-lists and flat-list styles.
    xbrl_facts: dict[str, float] = {}

    if isinstance(regnskab, dict):
        # Nested structure: regnskab -> { conceptName: value } or deeper
        _flatten_regnskab(regnskab, xbrl_facts)
    elif isinstance(regnskab, list):
        for item in regnskab:
            if isinstance(item, dict):
                concept = item.get("xbrlElementNavn") or item.get("concept", "")
                value = item.get("vaerdi") or item.get("value")
                if concept and value is not None:
                    try:
                        xbrl_facts[concept] = float(value)
                    except (TypeError, ValueError):
                        pass

    labor_cost = _find_concept(xbrl_facts, LABOR_COST_CONCEPTS)
    total_cost = _find_concept(xbrl_facts, TOTAL_COST_CONCEPTS)

    if labor_cost is None or total_cost is None or total_cost == 0:
        return None

    # Costs are typically reported as positive expense figures
    labor_cost = abs(labor_cost)
    total_cost = abs(total_cost)

    return {
        "labor_cost_dkk": labor_cost,
        "total_cost_dkk": total_cost,
        "report_year": report_year,
    }


def _flatten_regnskab(node: dict, result: dict[str, float], depth: int = 0) -> None:
    """Recursively extract numeric concept → value pairs from nested regnskab."""
    if depth > 5:
        return
    for key, val in node.items():
        if isinstance(val, (int, float)):
            result[key] = float(val)
        elif isinstance(val, dict):
            _flatten_regnskab(val, result, depth + 1)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    _flatten_regnskab(item, result, depth + 1)
                    # Also handle {xbrlElementNavn, vaerdi} pattern
                    concept = item.get("xbrlElementNavn") or item.get("concept", "")
                    value = item.get("vaerdi") or item.get("value")
                    if concept and value is not None:
                        try:
                            result[concept] = float(value)
                        except (TypeError, ValueError):
                            pass


def _find_concept(facts: dict[str, float], concepts: set[str]) -> Optional[float]:
    """Return the first matching concept value, case-insensitive."""
    lower_facts = {k.lower(): v for k, v in facts.items()}
    for concept in concepts:
        val = lower_facts.get(concept.lower())
        if val is not None:
            return val
    return None


# ---------------------------------------------------------------------------
# Step 3 – Main pipeline
# ---------------------------------------------------------------------------

def main() -> None:
    if not CVR_USER or not CVR_PASS:
        log.error(
            "Missing credentials.\n"
            "Create a .env file with:\n"
            "  CVR_USER=your_username\n"
            "  CVR_PASS=your_password\n"
            "Register for free at https://data.virk.dk"
        )
        sys.exit(1)

    # 1. Fetch company list
    company_hits = fetch_companies(MUNICIPALITY_CODE)

    # 2. Filter by NACE if requested
    companies = [parse_company(h) for h in company_hits]
    if NACE_FILTER:
        before = len(companies)
        companies = [c for c in companies if c["industry_code"] in NACE_FILTER]
        log.info("NACE filter: %d → %d companies", before, len(companies))

    # 3. Enrich with financial data and filter by labor cost ratio
    results: list[dict] = []
    log.info("Fetching annual reports for %d companies …", len(companies))

    for i, company in enumerate(companies, 1):
        cvr = company["cvr_number"]
        if not cvr:
            continue

        financials = fetch_latest_report_financials(cvr)
        time.sleep(REQUEST_DELAY)

        if financials is None:
            continue

        labor = financials["labor_cost_dkk"]
        total = financials["total_cost_dkk"]
        ratio = labor / total if total else 0

        if ratio >= LABOR_COST_RATIO_THRESHOLD:
            row = {**company, **financials, "labor_cost_ratio_pct": round(ratio * 100, 1)}
            results.append(row)
            log.info(
                "[%d/%d] ✓ %s (CVR %s) — labor ratio %.1f%%",
                i, len(companies), company["company_name"], cvr, ratio * 100,
            )
        else:
            if i % 100 == 0:
                log.info("[%d/%d] processed …", i, len(companies))

    # 4. Sort by ratio descending and write CSV
    results.sort(key=lambda r: r["labor_cost_ratio_pct"], reverse=True)

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)

    log.info(
        "\nDone. %d companies with labor cost ratio >= %.0f%% written to %s",
        len(results),
        LABOR_COST_RATIO_THRESHOLD * 100,
        OUTPUT_FILE,
    )


if __name__ == "__main__":
    main()
