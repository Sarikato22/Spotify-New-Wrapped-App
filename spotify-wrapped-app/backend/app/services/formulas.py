from __future__ import annotations

from collections import defaultdict
from typing import Any


def _percentiles(values: list[float]) -> list[float]:
    """Average-tie ranks on a 0..1 scale."""
    n = len(values)
    if n == 1:
        return [1.0]
    ordered = sorted(enumerate(values), key=lambda pair: pair[1])
    out = [0.0] * n
    i = 0
    while i < n:
        j = i + 1
        while j < n and ordered[j][1] == ordered[i][1]:
            j += 1
        rank = ((i + 1) + j) / 2
        for k in range(i, j):
            out[ordered[k][0]] = rank / n
        i = j
    return out


def _ranked_labels(labels: list[str]) -> list[dict[str, Any]]:
    return [{"rank": index, "label": label} for index, label in enumerate(labels[:5], 1)]


def _score_items(items: list[dict], stream_key: str, minute_key: str) -> list[dict]:
    if not items:
        return []
    stream_pct = _percentiles([float(x[stream_key]) for x in items])
    minute_pct = _percentiles([float(x[minute_key]) for x in items])
    for item, p_stream, p_minute in zip(items, stream_pct, minute_pct):
        item["score"] = round((p_stream + p_minute) / 2, 4)
    return items


def _rank_top_five(items: list[dict], stream_key: str | None = None,
                   minute_key: str | None = None) -> list[dict]:
    def tie_break(item: dict) -> tuple:
        return (item["score"], item.get(stream_key, 0) if stream_key else 0,
                item.get(minute_key, 0) if minute_key else 0)

    ranked = sorted(items, key=tie_break, reverse=True)[:5]
    for rank, item in enumerate(ranked, 1):
        item["rank"] = rank
    return ranked


def _weighted_rank(items: list[dict], stream_key: str, minute_key: str) -> list[dict]:
    return _rank_top_five(_score_items(items, stream_key, minute_key), stream_key, minute_key)


def analyze(rows: list[dict], catalog: dict[str, set[str]], wrapped: dict[str, Any] | None,
            wrapped_minutes: float | None) -> dict:
    # Minutes and ranking formulas intentionally use different play-duration floors.
    minute_rows = [row for row in rows if int(row.get("ms") or 0) >= 3_000]
    listened = [row for row in rows if int(row.get("ms") or 0) >= 15_000]
    song_data: dict[tuple[str, str], dict] = {}
    album_track_minutes: dict[tuple[str, str], float] = defaultdict(float)
    album_tracks_with_stream: set[tuple[str, str]] = set()
    for row in listened:
        key = (row["track"], row["artist"])
        song = song_data.setdefault(key, {"label": f"{row['track']} — {row['artist']}",
                                          "artist": row["artist"], "streams": 0, "minutes": 0.0})
        song["minutes"] += row["ms"] / 60_000
        if row["ms"] > 30_000:
            song["streams"] += 1
        if row["album"]:
            album_track = (row["album"], row["track"])
            album_track_minutes[album_track] += row["ms"] / 60_000
            if row["ms"] > 30_000:
                album_tracks_with_stream.add(album_track)

    scored_tracks = _score_items(list(song_data.values()), "streams", "minutes")
    track_scores_by_artist: dict[str, list[float]] = defaultdict(list)
    for track in scored_tracks:
        track_scores_by_artist[track["artist"]].append(float(track["score"]))
    artist_items = []
    for artist, scores in track_scores_by_artist.items():
        best_five = sorted(scores, reverse=True)[:5]
        # Divide by five even if fewer tracks exist: absent slots contribute zero.
        artist_items.append({"label": artist, "score": round(sum(best_five) / 5, 4),
                             "tracks_used": len(best_five)})
    proposed_artists = _rank_top_five(artist_items)
    proposed_songs = _rank_top_five(scored_tracks, "streams", "minutes")

    albums: dict[str, dict] = {}
    for (album, track), minutes in album_track_minutes.items():
        entry = albums.setdefault(album, {"label": album, "minutes": 0.0, "tracks_heard": 0})
        entry["minutes"] += minutes
        entry["tracks_heard"] += int((album, track) in album_tracks_with_stream)
    albums = {name: item for name, item in albums.items()
              if len(catalog.get(name, set())) >= 7 and item["tracks_heard"] >= 5}
    if albums:
        names = list(albums)
        minute_pct = _percentiles([albums[name]["minutes"] for name in names])
        breadth_pct = _percentiles([albums[name]["tracks_heard"] for name in names])
        for name, mp, bp in zip(names, minute_pct, breadth_pct):
            albums[name]["score"] = round((mp + bp) / 2, 4)
    proposed_albums = sorted(albums.values(), key=lambda x: (x["score"], x["tracks_heard"], x["minutes"]), reverse=True)[:5]
    for rank, item in enumerate(proposed_albums, 1):
        item["rank"] = rank

    wrapped = wrapped or {}
    wrapped_artists = _ranked_labels(wrapped.get("artists", []))
    wrapped_songs = []
    for rank, item in enumerate(wrapped.get("songs", []), 1):
        if isinstance(item, dict):
            wrapped_songs.append({"rank": rank, "label": item.get("label", "Unknown track"),
                                  "streams": item.get("streams")})
        else:
            wrapped_songs.append({"rank": rank, "label": str(item)})
    wrapped_albums = _ranked_labels(wrapped.get("albums", []))
    history_minutes = sum(row["ms"] for row in minute_rows) / 60_000
    return {
        "minutes": {"wrapped": _ranked_labels([f"{wrapped_minutes:,.0f} minutes"] if wrapped_minutes is not None else []),
                    "proposed": _ranked_labels([f"{history_minutes:,.0f} minutes"])},
        "artists": {"wrapped": wrapped_artists, "proposed": proposed_artists},
        "songs": {"wrapped": wrapped_songs, "proposed": proposed_songs},
        "albums": {"wrapped": wrapped_albums, "proposed": proposed_albums},
    }
