# SoNAR API

A FastAPI service that queries the SoNAR QLever (SPARQL) endpoint.
Work in progress.

## Endpoints

- `/health` – returns `{"status": "ok"}` if the API is running
- `/relations` – relations of one actor (`source`), with filters and pages
- `/agents` – name search for actors (persons and organisations)
- `/network` – the ego network of one actor: one row per pair, with the number of letters

All answers (except `/health`) use QLever's SPARQL JSON format.
`/docs` shows every endpoint with its parameters and lets you try them out.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

1. Copy `.env.example` to `.env` and fill in the values:
   - `SPARQL_ENDPOINT`: the QLever address
   - `CORS_ORIGINS`: the address(es) of the frontend allowed to call the API,
     separated by commas without spaces
2. Install the packages:

   ```
   uv sync
   ```

## Start

On your own computer (restarts when a file changes):

```
uv run --env-file .env fastapi dev src/sonar_api/main.py
```

On a server (port 8000 by default; add `--port` to change it):

```
uv run --env-file .env fastapi run src/sonar_api/main.py
```

After changing `.env`, restart the API.
