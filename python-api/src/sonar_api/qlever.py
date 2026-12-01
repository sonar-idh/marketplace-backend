import httpx
from fastapi import HTTPException

from sonar_api.config import SPARQL_ENDPOINT


# POST version, same result as GET
# the query goes in the body (no length limit, works if the queries will grow):
def run_query(query: str) -> dict:
    try:
        response = httpx.post(
            SPARQL_ENDPOINT,
            data={"query": query},
            headers={"Accept": "application/sparql-results+json"},
            timeout=30,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Could not reach QLever")
    if response.is_error:
        raise HTTPException(
            status_code=502, detail="QLever returned an error: " + response.text
        )
    return response.json()
