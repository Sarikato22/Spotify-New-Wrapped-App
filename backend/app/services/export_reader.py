from __future__ import annotations

import json
import re
import zipfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from io import BytesIO
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("America/Denver")
AUDIO_FILE = re.compile(r"(?:^|/)Streaming_History_Audio_\d+(?:_\d+)?\.json$")
ACCOUNT_HISTORY_FILE = re.compile(r"(?:^|/)StreamingHistory_music_\d+\.json$")
WRAPPED_FILE = re.compile(r"(?:^|/)Wrapped(\d{4})\.json$")
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_MEMBERS = 5_000
MAX_UPLOAD_BYTES = 250 * 1024 * 1024


def _load_json_documents(sources: list[tuple[str, bytes]]) -> dict[str, object]:
    documents: dict[str, object] = {}
    json_sources: list[tuple[str, bytes]] = []
    archive_expanded_total = 0
    extracted_total = 0
    member_total = 0
    for filename, payload in sources:
        if filename.lower().endswith(".zip"):
            try:
                archive = zipfile.ZipFile(BytesIO(payload))
            except zipfile.BadZipFile as exc:
                raise ValueError(f"{filename} is not a valid ZIP archive.") from exc
            infos = archive.infolist()
            member_total += len(infos)
            archive_expanded_total += sum(info.file_size for info in infos)
            if member_total > MAX_MEMBERS or archive_expanded_total > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("The export is larger than this prototype currently accepts.")
            for info in infos:
                if info.filename.lower().endswith(".json") and (AUDIO_FILE.search(info.filename) or ACCOUNT_HISTORY_FILE.search(info.filename) or WRAPPED_FILE.search(info.filename) or info.filename.endswith("YourLibrary.json")):
                    with archive.open(info) as member:
                        json_sources.append((info.filename, member.read()))
        elif filename.lower().endswith(".json") and (AUDIO_FILE.search(filename) or ACCOUNT_HISTORY_FILE.search(filename) or WRAPPED_FILE.search(filename) or filename.endswith("YourLibrary.json")):
            extracted_total += len(payload)
            json_sources.append((filename, payload))
    if archive_expanded_total + extracted_total > MAX_UNCOMPRESSED_BYTES or len(json_sources) > MAX_MEMBERS:
        raise ValueError("The uploaded export is larger than this prototype currently accepts.")
    for name, payload in json_sources:
        try:
            documents[name] = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read JSON file: {name.rsplit('/', 1)[-1]}") from exc
    return documents


def _spotify_oembed_title(uri: str, kind: str) -> str | None:
    """Resolve a public Spotify artist/album URI to its display title."""
    resource_id = uri.rsplit(":", 1)[-1]
    target = f"https://open.spotify.com/{kind}/{resource_id}"
    endpoint = "https://open.spotify.com/oembed?url=" + urllib.parse.quote(target, safe="")
    request = urllib.request.Request(endpoint, headers={"User-Agent": "SpotifyWrappedCompare/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            title = json.load(response).get("title")
            return title.strip() if isinstance(title, str) and title.strip() else None
    except Exception:
        return None


def _resolve_public_names(artist_uris: list[str], album_uris: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    jobs = {uri: "artist" for uri in artist_uris}
    jobs.update({uri: "album" for uri in album_uris})
    resolved: dict[str, str] = {}
    if not jobs:
        return {}, {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(_spotify_oembed_title, uri, kind): uri for uri, kind in jobs.items()}
        for future in as_completed(futures):
            uri = futures[future]
            title = future.result()
            if title:
                resolved[uri] = title
    return ({uri: resolved[uri] for uri in artist_uris if uri in resolved},
            {uri: resolved[uri] for uri in album_uris if uri in resolved})

def read_export(sources: list[tuple[str, bytes]], year: int) -> tuple[list[dict], dict[str, set[str]], dict]:
    documents = _load_json_documents(sources)
    wrapped_doc = next((doc for name, doc in documents.items()
                        if (m := WRAPPED_FILE.search(name)) and int(m.group(1)) == year), None)
    if not isinstance(wrapped_doc, dict):
        available = sorted({int(m.group(1)) for name in documents if (m := WRAPPED_FILE.search(name))})
        suffix = f" Available Wrapped years: {', '.join(map(str, available))}." if available else ""
        raise ValueError(f"Wrapped{year}.json was not found in the uploaded export.{suffix}")

    track_lookup: dict[str, str] = {}
    album_lookup: dict[str, str] = {}
    artist_lookup: dict[str, str] = {}
    library = next((doc for name, doc in documents.items()
                    if name.endswith("YourLibrary.json") and isinstance(doc, dict)), {})
    library_tracks: dict[tuple[str, str], set[tuple[str | None, str | None]]] = {}
    for item in library.get("tracks", []):
        track = item.get("track")
        artist = item.get("artist")
        album = item.get("album")
        uri = item.get("uri")
        if track and artist:
            key = (artist.strip().casefold(), track.strip().casefold())
            library_tracks.setdefault(key, set()).add((album, uri))
        if uri and track:
            track_lookup[uri] = f"{track} — {artist}" if artist else track
    for artist in library.get("artists", []):
        if artist.get("uri") and artist.get("name"):
            artist_lookup[artist["uri"]] = artist["name"]
    for item in library.get("albums", []):
        if item.get("uri") and item.get("album"):
            album_lookup[item["uri"]] = item["album"]

    history_rows: list[dict] = []
    catalog: dict[str, set[str]] = {}
    audio_docs = [(name, doc) for name, doc in documents.items()
                  if (AUDIO_FILE.search(name) or ACCOUNT_HISTORY_FILE.search(name)) and isinstance(doc, list)]
    if not audio_docs:
        raise ValueError("No Account Data music history JSON files were found.")

    for name, content in audio_docs:
        is_account_history = ACCOUNT_HISTORY_FILE.search(name) is not None
        for row in content:
            if is_account_history:
                track = row.get("trackName")
                artist = row.get("artistName")
                album = row.get("albumName")
                uri = None
                raw_time = row.get("endTime")
                raw_ms = row.get("msPlayed")
                if track and artist and not album:
                    matches = library_tracks.get((artist.strip().casefold(), track.strip().casefold()), set())
                    if len(matches) == 1:
                        album, uri = next(iter(matches))
            else:
                track = row.get("master_metadata_track_name")
                artist = row.get("master_metadata_album_artist_name")
                album = row.get("master_metadata_album_album_name")
                uri = row.get("spotify_track_uri")
                raw_time = row.get("ts")
                raw_ms = row.get("ms_played")
            if not raw_time:
                continue
            try:
                played_at = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
                if played_at.tzinfo is None:
                    played_at = played_at.replace(tzinfo=LOCAL_TZ)
                else:
                    played_at = played_at.astimezone(LOCAL_TZ)
                ms = max(0, int(raw_ms or 0))
            except (ValueError, TypeError):
                continue
            # Minutes use a 3-second floor; ranking inputs use a 15-second floor.
            # Keep album catalog tracks only when they qualify for ranking inputs.
            if album and track and ms >= 15_000:
                catalog.setdefault(album, set()).add(track)
            if uri and track:
                track_lookup[uri] = f"{track} — {artist}" if artist else track
            if not track or not artist:
                continue
            if (ms >= 3_000 and played_at.year == year and played_at.month <= 11
                    and (played_at.month < 11 or played_at.day <= 15)):
                history_rows.append({"track": track, "artist": artist, "album": album,
                                     "track_uri": uri, "ms": ms})
    if not history_rows:
        raise ValueError(f"No recent music history found for {year} through November 15. Account Data only contains a limited recent-history window.")

    top_tracks = wrapped_doc.get("topTracks", {}).get("topTracks", [])
    artist_uris = wrapped_doc.get("topArtists", {}).get("topArtistUris", [])
    album_uris = wrapped_doc.get("topAlbums", {}).get("topAlbums", [])
    missing_artists = [uri for uri in artist_uris if uri not in artist_lookup]
    missing_albums = [uri for uri in album_uris if uri not in album_lookup]
    # Spotify IDs are public catalog identifiers; query oEmbed only for names missing locally.
    remote_artists, remote_albums = _resolve_public_names(missing_artists, missing_albums)
    artist_lookup.update(remote_artists)
    album_lookup.update(remote_albums)
    artists = [artist_lookup.get(uri, f"Artist · {uri.rsplit(':', 1)[-1]}") for uri in artist_uris]
    songs = [{"label": track_lookup.get(item.get("trackUri"), f"Track · {item.get('trackUri', '').rsplit(':', 1)[-1]}"),
              "streams": item.get("count")}
             for item in top_tracks if item.get("trackUri")]
    albums = [album_lookup.get(uri, f"Album · {uri.rsplit(':', 1)[-1]}") for uri in album_uris]
    wrapped = {"artists": artists, "songs": songs, "albums": albums,
               "minutes": wrapped_doc.get("yearlyMetrics", {}).get("totalMsListened", 0) / 60_000}
    return history_rows, catalog, wrapped
