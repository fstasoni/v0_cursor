from .config import PAGE_SIZE, SOURCE_FIELDS


def build_query(municipality_code: str, search_after=None) -> dict:
    query = {
        "size": PAGE_SIZE,
        "_source": SOURCE_FIELDS,
        "query": {
            "bool": {
                "must": [
                    {
                        "term": {
                            "Vrvirksomhed.virksomhedMetadata.nyesteBeliggenhedsadresse.kommune.kommuneKode": municipality_code
                        }
                    }
                ]
            }
        },
        "sort": [
            {"cvrNummer": "asc"}
        ]
    }

    if search_after is not None:
        query["search_after"] = search_after

    return query
