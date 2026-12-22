export type RankedItem = { rank: number; label: string; score?: number | null; streams?: number | null; minutes?: number | null; tracks_used?: number | null };
export type CategoryComparison = { wrapped: RankedItem[]; proposed: RankedItem[] };
export type Analysis = {
  year: number;
  window: string;
  minutes: CategoryComparison;
  artists: CategoryComparison;
  songs: CategoryComparison;
  albums: CategoryComparison;
  notes: string[];
};
