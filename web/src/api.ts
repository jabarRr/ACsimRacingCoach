// The questions the page asks the backend, and the shape of the answers.
// They match coach/api.py.

export type LapRow = {
  id: number; session_id: number; car: string; track: string; layout: string;
  started_at: string; lap_number: number; lap_time: number; is_best: boolean;
};

export type Measured = { braking: number | null; slowest: number; throttle: number | null };

export type Corner = {
  number: number; start: number; slowest: number; faster: number; end: number; // metres
  lost: number; lap: Measured; best: Measured;
  tip: { reason: string; cause: string; lost: number } | null;
};

export type Pair = { lap: number[]; best: number[] };
type Summary = { id: number; number: number; time: number };

export type Comparison = {
  lap: Summary; best: Summary; is_best: boolean;
  metres: number[]; gap: number[]; speed: Pair; brake: Pair; throttle: Pair;
  corners: Corner[];
};

async function ask<T>(path: string, signal: AbortSignal): Promise<T> {
  const reply = await fetch(path, { signal });
  if (!reply.ok) throw new Error(`The backend answered with an error (${reply.status}).`);
  return reply.json();
}

export const getLaps = (signal: AbortSignal) => ask<LapRow[]>("/api/laps", signal);
export const getComparison = (id: number, signal: AbortSignal) =>
  ask<Comparison>(`/api/laps/${id}/comparison`, signal);
