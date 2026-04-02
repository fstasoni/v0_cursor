BASE_URL = "http://distribution.virk.dk"
INDEX = "cvr-permanent"

MUNICIPALITY_COPENHAGEN = 101  # integer in the API, not string

LABOR_RATIO_THRESHOLD = 0.70
PAGE_SIZE = 100

# Labor cost field names to try in order (XBRL taxonomy variants)
LABOR_COST_FIELDS = [
    "lønomkostninger",
    "loenomkostninger",
    "personaleomkostninger",
    "lønninger",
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
    "Vrvirksomhed.cvrNummer",
    "Vrvirksomhed.virksomhedMetadata.nyesteNavn",
    "Vrvirksomhed.virksomhedMetadata.nyesteHovedbranche",
    "Vrvirksomhed.virksomhedMetadata.nyesteAarsbeskaeftigelse",
    "Vrvirksomhed.virksomhedMetadata.nyesteBeliggenhedsadresse",
    "Vrvirksomhed.telefonNummer",
    "Vrvirksomhed.elektroniskPost",
    "Vrvirksomhed.regnskab",
]
