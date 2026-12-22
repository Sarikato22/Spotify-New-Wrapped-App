# Spotify Wrapped Compare

A separate, movable app prototype. The frontend is React + TypeScript; the backend is Python + FastAPI.

## Current flow

1. Request Spotify **Account Data**. It should include a `WrappedYYYY.json` summary and recent music history.
2. Upload the Account Data ZIP, or select the extracted `my-account-data` folder.
3. Select the Wrapped year to compare Spotify's supplied lists with Proposed-Wrapped.

The app reads the `WrappedYYYY.json` summary and `StreamingHistory_music_*.json` files from Account Data. The selected Wrapped year must match a Wrapped file, and the account history must include that year's listening window. Artist and album IDs missing from library metadata are resolved through Spotify's public oEmbed metadata when available; only public Spotify IDs are sent, and the app falls back to IDs if lookup fails. Account history does not include an album name with every play, so played tracks are matched to your library where possible; album results may be incomplete.

Our version adds listening time from plays lasting at least 3 seconds, which leaves out very brief taps while you skip songs. In Proposed-Wrapped, plays lasting at least 15 seconds add time, while a play must last longer than 30 seconds to count as a stream. Each song is scored half by streams and half by listening time. An artist’s score averages its five strongest song scores; missing slots count as zero and songs beyond five do not add to the score. This limits the advantage of a long catalog while letting intentional rewinds add time without treating them as another stream.

For albums, the app counts listening time from plays lasting at least 15 seconds. To qualify, an album needs at least 7 different tracks in your history and at least 5 different tracks with a play longer than 30 seconds. We chose five because we assume a typical album has about seven tracks. That gives musicals with longer tracklists a fair chance. Qualifying albums are ranked using an even mix of listening time and the number of tracks heard. Account Data does not include album names with every play, so we match played songs to your library where possible; some album details may be missing.

## Run locally

Backend (Python 3.11+):

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev
```

The frontend uses `http://127.0.0.1:8000` by default; set `VITE_API_URL` to override it.

## Data handling

Uploads are read in memory, never written to disk by the API. The API only reads matching Spotify JSON files from the ZIPs or extracted folder. For a public deployment, add explicit retention/privacy copy, request limits at the hosting layer (local API limit: 250 MB compressed, 500 MB uncompressed), and review hosting logs before accepting real exports.
