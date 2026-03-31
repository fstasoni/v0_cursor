BASE_URL = "https://distribution.virk.dk"
INDEX = "cvr-permanent/virksomhed"

MUNICIPALITY_COPENHAGEN = "0101"

LABOR_RATIO_THRESHOLD = 0.70
PAGE_SIZE = 100

# Labor cost field names to try in order (XBRL taxonomy variants)
LABOR_COST_FIELDS = [
    "lønomkostninger",
    "loenomkostninger",
    "personaleomkostninger",
    "lønninger",
    "loenomkostninger",
]

# Total cost field names to try as denominator
TOTAL_COST_FIELDS = [
    "samlededriftsomkostninger",
    "driftsomkostningerifalt",
    "omkostningerifalt",
    "samlede_driftsomkostninger",
    "omkostninger_i_alt",
]

# Revenue/turnover field names as fallback denominator
REVENUE_FIELDS = [
    "nettoomsaetning",
    "omsaetning",
    "bruttofortjeneste",
    "nettomsætning",
]

SOURCE_FIELDS = [
    "cvrNummer",
    "virksomhedMetadata.nyesteNavn",
    "virksomhedMetadata.nyestePrimærBranche",
    "virksomhedMetadata.nyesteAarsbeskaeftigelse",
    "virksomhedMetadata.nyesteBeliggenhedsadresse",
    "virksomhedMetadata.nyesteKontaktoplysninger",
    "regnskab",
]
