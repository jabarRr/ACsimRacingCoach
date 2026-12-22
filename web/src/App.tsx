import { useCallback, useEffect, useState } from "react";
import { type Comparison, type Corner, type LapRow, getComparison, getLaps } from "./api";
import { Charts, type Zoom } from "./Charts";
import { LivePanel } from "./LivePanel";
import { capitalise, gameName, gapText, lapTime, metres } from "./format";

export function App() {
  const [laps, setLaps] = useState<LapRow[] | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [problem, setProblem] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [zoom, setZoom] = useState<Zoom>(null);

  // Get the lap list at the start, and again when you come back to this tab.
  useEffect(() => {
    const again = () => setRefresh((n) => n + 1);
    window.addEventListener("focus", again);
    return () => window.removeEventListener("focus", again);
  }, []);

  useEffect(() => {
    const stop = new AbortController();
    getLaps(stop.signal).then((rows) => {
      setLaps(rows);
      setProblem("");
      setChosen((id) => id ?? rows.at(-1)?.id ?? null);
    }).catch((error) => { if (!stop.signal.aborted) setProblem(explain(error)); });
    return () => stop.abort();
  }, [refresh]);

  // Steps 2 to 5 of the diagram: ask for the chosen lap, get one answer back.
  useEffect(() => {
    if (chosen === null) return;
    const stop = new AbortController();
    getComparison(chosen, stop.signal).then((answer) => {
      setComparison(answer);
      setProblem("");
    }).catch((error) => { if (!stop.signal.aborted) setProblem(explain(error)); });
    return () => stop.abort();
  }, [chosen, refresh]);

  const reload = useCallback(() => setRefresh((n) => n + 1), []);
  const choose = useCallback((id: number) => { setChosen(id); setZoom(null); }, []);

  return (
    <div className="app">
      <nav aria-label="Laps">
        <h1>Sim racing coach</h1>
        <button className="plain" onClick={reload}>Refresh laps</button>
        {laps && <LapList laps={laps} chosen={chosen} onChoose={choose} />}
      </nav>
      <main>
        <LivePanel onLapSaved={reload} />
        {problem && <p className="problem" role="alert">{problem}</p>}
        {laps?.length === 0 && (
          <p>No laps saved yet. Start the collector and drive a full lap. It will appear here when you cross the line.</p>
        )}
        {comparison && (
          <div className={comparison.lap.id === chosen ? "" : "loading"}>
            <Report answer={comparison} zoom={zoom} onZoom={setZoom} />
          </div>
        )}
      </main>
    </div>
  );
}

function explain(error: unknown) {
  return error instanceof TypeError
    ? "Can't reach the backend. Check that coach.receiver is running, then press Refresh laps."
    : String(error instanceof Error ? error.message : error);
}

function LapList({ laps, chosen, onChoose }: {
  laps: LapRow[]; chosen: number | null; onChoose: (id: number) => void;
}) {
  const sessions = Map.groupBy(laps, (lap) => lap.session_id);
  return [...sessions.values()].reverse().map((rows) => (
    <section key={rows[0].session_id}>
      <h2>{gameName(rows[0].track)}{rows[0].layout && ` (${gameName(rows[0].layout)})`}</h2>
      <p className="quiet">{gameName(rows[0].car)}<br />
        {new Date(rows[0].started_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
      </p>
      <ul>
        {rows.map((lap) => (
          <li key={lap.id}>
            <button className="lap" aria-pressed={lap.id === chosen} onClick={() => onChoose(lap.id)}>
              <span>Lap {lap.lap_number}</span>
              <span className="quiet">{lap.is_best && "★ Best"}</span>
              <span className="number">{lapTime(lap.lap_time)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  ));
}

function Report({ answer, zoom, onZoom }: {
  answer: Comparison; zoom: Zoom; onZoom: (zoom: Zoom) => void;
}) {
  const { lap, best, is_best } = answer;
  const tips = answer.corners.filter((corner) => corner.tip)
    .sort((a, b) => b.lost - a.lost);
  return (
    <>
      <header>
        <h2>Lap {lap.number}: {lapTime(lap.time)}</h2>
        <p className="quiet">{is_best
          ? "This is your best lap here. Choose another lap to compare with it."
          : `${((Math.round(lap.time * 1000) - Math.round(best.time * 1000)) / 1000).toFixed(3)} s slower than your best, ${lapTime(best.time)}`}</p>
      </header>
      {!is_best && (
        <section aria-label="Tips" className="tips">
          {tips.map((corner) => <TipCard key={corner.number} corner={corner} zoom={zoom} onZoom={onZoom} />)}
          {tips.length === 0 && <p>No single corner cost you enough time for a tip.</p>}
        </section>
      )}
      <Charts answer={answer} zoom={zoom} onZoom={onZoom} />
      {!is_best && answer.corners.length > 0 && <CornerTable corners={answer.corners} />}
    </>
  );
}

function TipCard({ corner, zoom, onZoom }: {
  corner: Corner; zoom: Zoom; onZoom: (zoom: Zoom) => void;
}) {
  const open = zoom?.corner === corner.number;
  // Show the corner and the start of the straight after it.
  const show = () => onZoom(open ? null : {
    corner: corner.number, from: corner.start, to: Math.min(corner.end, corner.faster + 150),
  });
  return (
    <button className="tip" aria-pressed={open} onClick={show}>
      <span className="quiet">Corner {corner.number}</span>
      <strong>{capitalise(corner.tip!.reason)}</strong>
      <span>Lost {corner.lost.toFixed(2)} s</span>
    </button>
  );
}

function CornerTable({ corners }: { corners: Corner[] }) {
  return (
    <section className="card">
      <h3>Corner by corner</h3>
      <p className="quiet">Distances are from the start line. Time includes the straight after the corner.</p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th rowSpan={2} scope="col">Corner</th>
              <th colSpan={2} scope="colgroup">Starts braking</th>
              <th colSpan={2} scope="colgroup">Slowest speed</th>
              <th colSpan={2} scope="colgroup">Back on throttle</th>
              <th rowSpan={2} scope="col">Time (s)</th>
            </tr>
            <tr>{[1, 2, 3].flatMap((n) => [
              <th key={`${n}a`} scope="col">This lap</th>, <th key={`${n}b`} scope="col">Best</th>])}</tr>
          </thead>
          <tbody>
            {corners.map(({ number, lap, best, lost }) => (
              <tr key={number}>
                <th scope="row">{number}</th>
                <td>{metres(lap.braking)}</td><td>{metres(best.braking)}</td>
                <td>{lap.slowest.toFixed(0)} km/h</td><td>{best.slowest.toFixed(0)} km/h</td>
                <td>{metres(lap.throttle)}</td><td>{metres(best.throttle)}</td>
                <td>{gapText(lost)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
