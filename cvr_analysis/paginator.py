import time
from typing import Generator

from .client import CVRClient
from .queries import build_query
from .config import PAGE_SIZE


def paginate(client: CVRClient, municipality_code: str, max_pages: int = None) -> Generator[list, None, None]:
    search_after = None
    page = 0

    while True:
        if max_pages is not None and page >= max_pages:
            break

        body = build_query(municipality_code, search_after)
        result = client.search(body)

        if not result:
            break

        hits = result.get("hits", {}).get("hits", [])
        if not hits:
            break

        yield hits

        if len(hits) < PAGE_SIZE:
            break

        search_after = hits[-1].get("sort")
        page += 1
        time.sleep(0.2)
