import logging
from typing import Optional

from .config import (
    LABOR_COST_FIELDS,
    TOTAL_COST_FIELDS,
    REVENUE_FIELDS,
    LABOR_RATIO_THRESHOLD,
)

logger = logging.getLogger(__name__)


def _normalize_field_name(name: str) -> str:
    """Lowercase + strip diacritics for fuzzy matching."""
    replacements = {
        "æ": "ae", "ø": "oe", "å": "aa",
        "Æ": "ae", "Ø": "oe", "Å": "aa",
    }
    for k, v in replacements.items():
        name = name.replace(k, v)
    return name.lower().replace(" ", "").replace("_", "").replace("-", "")


def _find_value(line_items: list, candidate_fields: list) -> Optional[float]:
    """Search resultatOpgoerelse items for the first matching field name."""
    normalized_candidates = [_normalize_field_name(f) for f in candidate_fields]

    for item in line_items:
        raw_type = item.get("type", "") or ""
        norm_type = _normalize_field_name(raw_type)
        if norm_type in normalized_candidates:
            value = item.get("vaerdi")
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    continue
    return None


def _get_most_recent_regnskab(regnskab_list: list) -> Optional[dict]:
    """Return the regnskab entry with the latest slutDato."""
    valid = []
    for r in regnskab_list:
        periode = r.get("regnskabsperiode") or {}
        slut = periode.get("slutDato")
        if slut:
            valid.append((slut, r))
    if not valid:
        return regnskab_list[0] if regnskab_list else None
    return max(valid, key=lambda x: x[0])[1]


def _format_address(addr: dict) -> str:
    if not addr:
        return ""
    parts = []
    road = addr.get("vejnavn", "")
    husnr = addr.get("husnummerFra", "")
    if road:
        parts.append(f"{road} {husnr}".strip())
    postnr = addr.get("postnummer", "")
    by = addr.get("postdistrikt", "")
    if postnr or by:
        parts.append(f"{postnr} {by}".strip())
    return ", ".join(parts)


def _get_contact(kontakt_list) -> tuple[str, str]:
    """Return (telefon, email) from the kontaktoplysninger list."""
    if not kontakt_list:
        return "", ""
    if isinstance(kontakt_list, dict):
        kontakt_list = [kontakt_list]
    telefon, email = "", ""
    for k in kontakt_list:
        if not telefon and k.get("telefonnummer"):
            telefon = str(k["telefonnummer"])
        if not email and k.get("elektroniskPost"):
            email = str(k["elektroniskPost"])
    return telefon, email


def extract_company_record(hit: dict, threshold: float = LABOR_RATIO_THRESHOLD) -> Optional[dict]:
    """
    Parse a CVR Elasticsearch hit. Returns a dict if labor ratio >= threshold, else None.
    """
    source = hit.get("_source", {})
    vr = source.get("Vrvirksomhed", source)  # handle both wrapped and flat responses
    cvr = vr.get("cvrNummer")
    meta = vr.get("virksomhedMetadata", {})

    # Company name
    navn_obj = meta.get("nyesteNavn") or {}
    navn = navn_obj.get("navn", "") if isinstance(navn_obj, dict) else ""

    # Industry
    branche_obj = meta.get("nyestePrimærBranche") or {}
    if isinstance(branche_obj, dict):
        branchekode = branche_obj.get("branchekode", "")
        branchetekst = branche_obj.get("branchetekst", "")
    else:
        branchekode, branchetekst = "", ""

    # Employees
    ansatte_obj = meta.get("nyesteAarsbeskaeftigelse")
    antal_ansatte = ""
    if isinstance(ansatte_obj, dict):
        antal_ansatte = ansatte_obj.get("antalAnsatte", "")

    # Address
    adresse_obj = meta.get("nyesteBeliggenhedsadresse") or {}
    adresse = _format_address(adresse_obj)

    # Contact
    kontakt = meta.get("nyesteKontaktoplysninger") or []
    telefon, email = _get_contact(kontakt)

    # Financial data
    regnskab_list = vr.get("regnskab")
    if not regnskab_list:
        logger.debug("CVR %s: no regnskab, skipping", cvr)
        return None

    regnskab = _get_most_recent_regnskab(regnskab_list)
    if not regnskab:
        logger.debug("CVR %s: empty regnskab list, skipping", cvr)
        return None

    periode = regnskab.get("regnskabsperiode") or {}
    regnskabsaar = (periode.get("slutDato") or "")[:4]

    result_items = regnskab.get("resultatOpgoerelse") or []
    if not result_items:
        logger.debug("CVR %s: no resultatOpgoerelse, skipping", cvr)
        return None

    labor_cost = _find_value(result_items, LABOR_COST_FIELDS)
    if labor_cost is None:
        logger.debug("CVR %s: no labor cost field found, skipping", cvr)
        return None

    labor_cost = abs(labor_cost)

    # Try total costs first, then revenue
    denominator = _find_value(result_items, TOTAL_COST_FIELDS)
    denominator_type = "total_costs"
    if denominator is None:
        denominator = _find_value(result_items, REVENUE_FIELDS)
        denominator_type = "revenue"

    if denominator is None or abs(denominator) == 0:
        logger.debug("CVR %s: denominator is zero or missing, skipping", cvr)
        return None

    denominator = abs(denominator)
    ratio = labor_cost / denominator

    if ratio < threshold:
        return None

    return {
        "cvr_nummer": cvr,
        "virksomhedsnavn": navn,
        "branchekode": branchekode,
        "branchetekst": branchetekst,
        "antal_ansatte": antal_ansatte,
        "loenomkostninger_dkk": labor_cost,
        "denominator_type": denominator_type,
        "denominator_dkk": denominator,
        "loen_ratio": round(ratio, 4),
        "regnskabsaar": regnskabsaar,
        "adresse": adresse,
        "telefon": telefon,
        "email": email,
    }
