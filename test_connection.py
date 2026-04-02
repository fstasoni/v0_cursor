import requests

r = requests.post(
    "http://distribution.virk.dk/cvr-permanent/virksomhed/_search",
    auth=("Bononia_CVR_IN_THE_SKY", "0e090b19-92c7-4a04-9e95-b38ed4493665"),
    json={"size": 1, "query": {"match_all": {}}},
    timeout=30
)
print(r.status_code)
print(r.text[:500])
