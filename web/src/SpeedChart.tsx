import { useState } from "react";
import type { Second } from "./api";
import { formatNumber } from "./format";

const WIDTH = 720;
const HEIGHT = 200;
const LEFT = 64;
const RIGHT = 12;
const TOP = 10;
const BOTTOM = 26;

// Round the top of the axis up to 1, 2 or 5 followed by zeros.
export function roundUp(value: number): number {
  let step = 10;
  while (true) {
    for (const part of [1, 2, 5]) {
      if (step * part >= value) {
        return step * part;
      }
    }
    step = step * 10;
  }
}

export function SpeedChart({ speed }: { speed: Second[] }) {
  const [hovered, setHovered] = useState<number | null>(null);
  if (speed.length < 2) {
    return null;
  }

  let highest = 0;
  for (const point of speed) {
    highest = Math.max(highest, point.received, point.handled);
  }
  const top = roundUp(highest);
  const last = speed.length - 1;

  function placeX(index: number): number {
    return LEFT + (index / last) * (WIDTH - LEFT - RIGHT);
  }
  function placeY(value: number): number {
    return HEIGHT - BOTTOM - (value / top) * (HEIGHT - TOP - BOTTOM);
  }
  function drawLine(field: "received" | "handled"): string {
    let path = "";
    speed.forEach((point, index) => {
      path = path + (index === 0 ? "M" : "L") + placeX(index).toFixed(1) + " " + placeY(point[field]).toFixed(1);
    });
    return path;
  }

  function handleMove(event: React.PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * WIDTH;
    const index = Math.round(((x - LEFT) / (WIDTH - LEFT - RIGHT)) * last);
    setHovered(Math.min(last, Math.max(0, index)));
  }

  const shown = hovered ?? last;
  const point = speed[shown]!;
  const secondsAgo = last - shown + 1;

  return (
    <div className="chart">
      <div className="legend">
        <span className="first">Received {formatNumber(point.received)}</span>
        <span className="second">Handled {formatNumber(point.handled)}</span>
        <span className="when">{secondsAgo === 1 ? "last second" : secondsAgo + " seconds ago"}</span>
      </div>
      <svg
        viewBox={"0 0 " + WIDTH + " " + HEIGHT}
        role="img"
        aria-label={"Events received and handled each second for the last minute. Highest: " + formatNumber(highest)}
        onPointerMove={handleMove}
        onPointerLeave={() => setHovered(null)}
      >
        {[0, top / 2, top].map((value) => (
          <g key={value}>
            <line className="grid" x1={LEFT} x2={WIDTH - RIGHT} y1={placeY(value)} y2={placeY(value)} />
            <text x={LEFT - 8} y={placeY(value) + 4} textAnchor="end">{formatNumber(value)}</text>
          </g>
        ))}
        <text x={LEFT} y={HEIGHT - 6}>60 seconds ago</text>
        <text x={WIDTH - RIGHT} y={HEIGHT - 6} textAnchor="end">now</text>
        {hovered !== null && (
          <line className="cross" x1={placeX(shown)} x2={placeX(shown)} y1={TOP} y2={HEIGHT - BOTTOM} />
        )}
        <path className="line first" d={drawLine("received")} />
        <path className="line second" d={drawLine("handled")} />
        {hovered !== null && (
          <>
            <circle className="mark first" cx={placeX(shown)} cy={placeY(point.received)} r="4.5" />
            <circle className="mark second" cx={placeX(shown)} cy={placeY(point.handled)} r="4.5" />
          </>
        )}
      </svg>
    </div>
  );
}
