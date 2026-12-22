import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Live } from "./api";
import { gapText, lapTime } from "./format";

// Listen to the backend, and reconnect if it goes away.
function useLive() {
  const [live, setLive] = useState<Live | null>(null);
  useEffect(() => {
    let socket: WebSocket, retry: number, stopped = false;
    const connect = () => {
      socket = new WebSocket(`ws://${location.host}/ws/live`);
      socket.onmessage = (event) => setLive(JSON.parse(event.data));
      socket.onclose = () => {
        if (stopped) return;
        setLive(null);
        retry = window.setTimeout(connect, 1000);
      };
    };
    connect();
    return () => { stopped = true; clearTimeout(retry); socket.close(); };
  }, []);
  return live;
}

// Live values change 15 times a second, so they stay in this component:
// the charts below don't redraw each time.
export function LivePanel({ onLapSaved }: { onLapSaved: () => void }) {
  const live = useLive();
  const [small, setSmall] = useState<Window | null>(null);

  const saved = live?.laps_saved;
  const before = useRef(saved);
  useEffect(() => {
    if (saved === undefined) return;
    if (before.current !== undefined && saved !== before.current) onLapSaved();
    before.current = saved;
  }, [saved, onLapSaved]);

  useEffect(() => () => small?.close(), [small]);

  async function open() {
    const opened = await openSmallWindow();
    if (!opened) return;
    opened.addEventListener("pagehide", () => setSmall(null));
    setSmall(opened);
  }

  return (
    <section className="card live" aria-label="Live">
      <div className="live-top">
        <h3>Live</h3>
        {small
          ? <button className="plain" onClick={() => small.close()}>Close small window</button>
          : <button className="plain" onClick={open}>
              {"documentPictureInPicture" in window ? "Keep on top" : "Open small window"}
            </button>}
      </div>
      <Values live={live} />
      {small && createPortal(<Values live={live} />, small.document.body)}
    </section>
  );
}

function Values({ live }: { live: Live | null }) {
  if (!live) return <p className="quiet">Can't reach the backend. Trying again...</p>;
  if (!live.connected) return <p className="quiet">Waiting for the collector.</p>;
  const { car, last_lap } = live;
  if (!car) return <p className="quiet">Waiting for the car.</p>;
  const { gap } = car;
  const side = gap === null || Math.abs(gap) < 0.005 ? "" : gap > 0 ? "behind" : "ahead";
  return (
    <div className="live-values">
      <div className={`live-gap ${side}`}>
        <strong>{gap === null ? "–" : gapText(gap)}</strong>
        <span className="quiet">{gap === null ? whyNoGap(live) : `seconds ${side || "level"}`}</span>
      </div>
      <div className="live-numbers">
        <Number label="Lap time" value={car.lap_time === null ? "–" : lapTime(car.lap_time).slice(0, -2)} />
        <Number label="km/h" value={car.speed.toFixed(0)} />
        <Number label="Gear" value={car.gear < 0 ? "R" : car.gear === 0 ? "N" : String(car.gear)} />
        {last_lap && <Number label={last_lap.new_best ? "Last lap ★ new best" : "Last lap"}
          value={lapTime(last_lap.time)} />}
      </div>
      <div className="pedals">
        <Pedal label="Throttle" value={car.throttle} />
        <Pedal label="Brake" value={car.brake} />
      </div>
    </div>
  );
}

function whyNoGap({ car, has_best }: Live) {
  if (car!.status !== "live") return `The game is ${car!.status}`;
  if (car!.in_pit) return "In the pits";
  if (car!.lap_time === null) return "Starts at the line";
  return has_best ? "" : "No best lap here yet";
}

function Number({ label, value }: { label: string; value: string }) {
  return <div><strong>{value}</strong><span className="quiet">{label}</span></div>;
}

function Pedal({ label, value }: { label: string; value: number }) {
  return (
    <>
      <span className="quiet">{label}</span>
      <div className="meter"><i style={{ width: `${value * 100}%` }} /></div>
    </>
  );
}

type OnTop = { requestWindow(size: { width: number; height: number }): Promise<Window> };

// Chrome and Edge can make a window that stays above others, even the game.
// Other browsers get an ordinary small window.
async function openSmallWindow() {
  const size = { width: 440, height: 240 };
  const onTop = (window as { documentPictureInPicture?: OnTop }).documentPictureInPicture;
  const opened = onTop
    ? await onTop.requestWindow(size)
    : window.open("", "live", `popup,width=${size.width},height=${size.height}`);
  if (!opened) return null;
  opened.document.title = "Live";
  opened.document.body.className = "small-window";
  opened.document.head.replaceChildren(
    ...[...document.querySelectorAll("style, link[rel=stylesheet]")].map((node) => {
      const copy = node.cloneNode(true) as HTMLElement;
      if (node instanceof HTMLLinkElement) (copy as HTMLLinkElement).href = node.href; // full address
      return copy;
    }));
  return opened;
}
