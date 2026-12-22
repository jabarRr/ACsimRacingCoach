import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import uPlot from "uplot";
import type { Comparison, Corner } from "./api";
import { gapText } from "./format";

// The part of the track on show, in metres. null means the whole lap.
export type Zoom = { from: number; to: number; corner?: number } | null;

const percent = (value: number) => `${Math.round(value * 100)}%`;

export function Charts({ answer, zoom, onZoom }: {
  answer: Comparison; zoom: Zoom; onZoom: (zoom: Zoom) => void;
}) {
  const [point, setPoint] = useState<number | null>(null); // which of the 1,001 points
  const plots = useRef(new Set<uPlot>());
  const { metres, gap, speed, brake, throttle, corners, is_best } = answer;
  const shared = { metres, corners, zoom, onZoom, plots: plots.current, onPoint: setPoint };
  const topSpeed = Math.ceil(Math.max(...speed.lap, ...speed.best) / 50) * 50;
  const pair = (lines: { lap: number[]; best: number[] }) =>
    is_best ? [lines.lap] : [lines.best, lines.lap]; // yours last, so it is drawn on top

  // Arrow keys move the crosshair, for anyone not using a mouse.
  function onKeyDown(event: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const visible = metres.map((_, i) => i)
      .filter((i) => !zoom || (metres[i] >= zoom.from && metres[i] <= zoom.to));
    const wanted = (point ?? visible[0] - step) + step * (event.shiftKey ? 10 : 1);
    const next = Math.max(visible[0], Math.min(visible.at(-1)!, wanted));
    for (const plot of plots.current) plot.setCursor({ left: plot.valToPos(metres[next], "x"), top: 5 });
    setPoint(next);
  }

  return (
    <section className="card" tabIndex={0} onKeyDown={onKeyDown}
      aria-label="Charts. Use the left and right arrow keys to read values.">
      <div className="readout">
        <table>
          <thead>
            <tr>
              <th scope="col">{point === null ? "Point at a chart"
                : `${Math.round(metres[point]).toLocaleString("en")} m (${percent(metres[point] / metres.at(-1)!)})`}</th>
              <th scope="col">Speed</th><th scope="col">Brake</th><th scope="col">Throttle</th>
              {!is_best && <th scope="col">Gap</th>}
            </tr>
          </thead>
          <tbody>
            {(is_best ? ["lap"] as const : ["lap", "best"] as const).map((which) => (
              <tr key={which}>
                <th scope="row"><i className={`key ${which}`} />{which === "lap" ? "This lap" : "Best lap"}</th>
                <td>{point === null ? "\u00a0" : `${speed[which][point].toFixed(0)} km/h`}</td>
                <td>{point === null ? "" : percent(brake[which][point])}</td>
                <td>{point === null ? "" : percent(throttle[which][point])}</td>
                {!is_best && <td>{point !== null && which === "lap" ? `${gapText(gap[point])} s` : ""}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {zoom
          ? <button className="plain" onClick={() => onZoom(null)}>Show whole lap</button>
          : <span className="quiet">Drag across a chart to zoom in</span>}
      </div>
      <Chart {...shared} title="Speed (km/h)" lines={pair(speed)} height={250}
        range={[0, topSpeed]} format={String} nameCorners />
      {!is_best && <Chart {...shared} title="Time behind your best lap (s)" lines={[gap]} height={150}
        range={gapRange(gap)} format={(value) => gapText(value, 2)} zeroLine />}
      <Chart {...shared} title="Brake" lines={pair(brake)} height={110} range={[0, 1]} format={percent} />
      <Chart {...shared} title="Throttle" lines={pair(throttle)} height={130} range={[0, 1]} format={percent}
        showMetres />
    </section>
  );
}

function gapRange(gap: number[]): [number, number] {
  const low = Math.min(0, ...gap), high = Math.max(0, ...gap);
  const room = Math.max(0.05, (high - low) * 0.1);
  return [low - room, high + room];
}

type ChartProps = {
  title: string; metres: number[]; lines: number[][]; corners: Corner[]; height: number;
  range: [number, number]; format: (value: number) => string;
  zoom: Zoom; onZoom: (zoom: Zoom) => void; onPoint: (point: number | null) => void;
  plots: Set<uPlot>; nameCorners?: boolean; zeroLine?: boolean; showMetres?: boolean;
};

function Chart(props: ChartProps) {
  const { title, metres, lines, zoom, height } = props;
  const box = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const dark = useDarkMode();

  // uPlot draws on a canvas, so build it once per lap and then only nudge it.
  useEffect(() => {
    const element = box.current!;
    const { range, format, corners, nameCorners, zeroLine, showMetres, plots } = latest.current;
    const css = getComputedStyle(element);
    const colour = (name: string) => css.getPropertyValue(name).trim();
    const font = "12px system-ui, 'Segoe UI', sans-serif";
    const axis = {
      stroke: colour("--quiet"), font, ticks: { show: false },
      grid: { stroke: colour("--grid"), width: 1 },
    };

    function drawBehind(u: uPlot) {
      const { ctx, bbox } = u;
      const ratio = uPlot.pxRatio;
      ctx.save();
      ctx.beginPath();
      ctx.rect(bbox.left, 0, bbox.width, bbox.top + bbox.height);
      ctx.clip();
      ctx.strokeStyle = colour("--axis");
      ctx.fillStyle = colour("--quiet");
      ctx.lineWidth = ratio;
      ctx.font = `${12 * ratio}px system-ui, 'Segoe UI', sans-serif`;
      ctx.textAlign = "center";
      for (const corner of corners) {
        const x = Math.round(u.valToPos(corner.slowest, "x", true));
        ctx.beginPath();
        ctx.moveTo(x, bbox.top);
        ctx.lineTo(x, bbox.top + bbox.height);
        ctx.stroke();
        if (nameCorners) ctx.fillText(`Corner ${corner.number}`, x, bbox.top - 6 * ratio);
      }
      if (zeroLine) {
        const y = u.valToPos(0, "y", true);
        ctx.strokeStyle = colour("--quiet");
        ctx.lineWidth = 1.5 * ratio;
        ctx.setLineDash([6 * ratio, 4 * ratio]);
        ctx.beginPath();
        ctx.moveTo(bbox.left, y);
        ctx.lineTo(bbox.left + bbox.width, y);
        ctx.stroke();
      }
      ctx.restore();
    }

    const u = new uPlot({
      width: element.clientWidth, height,
      padding: [nameCorners ? 22 : 8, 28, showMetres ? 0 : 8, 0],
      legend: { show: false },
      scales: { x: { time: false }, y: { range } },
      axes: [
        { ...axis, show: true, size: showMetres ? 28 : 0,
          values: (_, ticks) => ticks.map((tick) => showMetres ? `${tick.toLocaleString("en")} m` : "") },
        { ...axis, size: 56, space: 28, values: (_, ticks) => ticks.map(format) },
      ],
      series: [{}, ...lines.map((_, i) => ({
        stroke: colour(i === lines.length - 1 ? "--lap" : "--best"), width: 2, points: { show: false },
      }))],
      cursor: {
        y: false,
        sync: { key: "lap", scales: ["x", null] },
        drag: { x: true, y: false, setScale: false },
        bind: { dblclick: () => () => { latest.current.onZoom(null); return null; } },
      },
      hooks: {
        drawClear: [drawBehind],
        setCursor: [(self) => latest.current.onPoint(self.cursor.idx ?? null)],
        setSelect: [(self) => {
          if (self.select.width < 5) return;
          latest.current.onZoom({
            from: self.posToVal(self.select.left, "x"),
            to: self.posToVal(self.select.left + self.select.width, "x"),
          });
          self.setSelect({ left: 0, top: 0, width: 0, height: 0 }, false);
        }],
      },
    }, [metres, ...lines], element);

    plot.current = u;
    plots.add(u);
    const watcher = new ResizeObserver(() => u.setSize({ width: element.clientWidth, height }));
    watcher.observe(element);
    return () => { watcher.disconnect(); plots.delete(u); u.destroy(); plot.current = null; };
    // "lines" is rebuilt on every render, but only changes when metres does.
  }, [metres, dark, height]);

  useEffect(() => {
    plot.current?.setScale("x", { min: zoom?.from ?? metres[0], max: zoom?.to ?? metres.at(-1)! });
  }, [zoom, metres, dark, height]);

  return <figure><figcaption>{title}</figcaption><div ref={box} /></figure>;
}

function useDarkMode() {
  const query = useCallback(() => window.matchMedia("(prefers-color-scheme: dark)"), []);
  const [dark, setDark] = useState(() => query().matches);
  useEffect(() => {
    const media = query();
    const change = () => setDark(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, [query]);
  return dark;
}
