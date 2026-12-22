from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import AnalysisResponse
from app.services.export_reader import MAX_UPLOAD_BYTES, read_export
from app.services.formulas import analyze

app = FastAPI(title="Spotify Wrapped Compare API", version="0.2.0")
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
# Allow the deployed frontend even if the Render environment variable is missing
# or was entered with surrounding whitespace.
allowed_origins.append("https://spotify-new-wrapped-app-yj9e.vercel.app")
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins,
                   allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["*"])


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/analyze", response_model=AnalysisResponse)
async def analyze_export(
    year: int = Form(...),
    uploads: list[UploadFile] = File(...),
) -> dict:
    if year < 2015 or year > date.today().year:
        raise HTTPException(status_code=400, detail=f"Choose a Wrapped year from 2015 to {date.today().year}.")
    if not uploads:
        raise HTTPException(status_code=400, detail="Choose your Account Data ZIP or extracted my-account-data folder.")
    sources: list[tuple[str, bytes]] = []
    total = 0
    for upload in uploads:
        filename = upload.filename or ""
        if not (filename.lower().endswith(".zip") or filename.lower().endswith(".json")):
            continue
        payload = await upload.read(MAX_UPLOAD_BYTES + 1)
        total += len(payload)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Combined uploads exceed the 250 MB limit.")
        sources.append((filename, payload))
    if not sources:
        raise HTTPException(status_code=400, detail="No ZIP or JSON files were selected.")
    try:
        rows, catalog, wrapped = read_export(sources, year)
        result = analyze(rows, catalog, wrapped, wrapped.get("minutes"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result.update({"year": year, "window": f"Jan 1–Nov 15, {year} (America/Denver)",
                   "notes": ["Account Data supplied the matching Wrapped summary and recent music history.",
                             "Uploads are processed in memory and are not saved by this API.",
                             "Account Data does not attach album names to every play, so album results may be incomplete.",
                             "Public Spotify artist/album IDs are looked up for display names when absent from the export library; if Spotify is unreachable, IDs remain visible."]})
    return result
