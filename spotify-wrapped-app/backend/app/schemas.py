from pydantic import BaseModel


class RankedItem(BaseModel):
    rank: int
    label: str
    score: float | None = None
    streams: int | None = None
    minutes: float | None = None
    tracks_used: int | None = None


class CategoryComparison(BaseModel):
    wrapped: list[RankedItem]
    proposed: list[RankedItem]


class AnalysisResponse(BaseModel):
    year: int
    window: str
    minutes: CategoryComparison
    artists: CategoryComparison
    songs: CategoryComparison
    albums: CategoryComparison
    notes: list[str]
