export type Interval = { start: number; end: number };
export type Transition = { label: string; seconds: number; target: number };

declare global {
  interface Window {
    SvitloSchedule: {
      normalize(items: unknown): Interval[];
      getTransition(items: Interval[], now: Date, selectedDay: number): Transition;
      formatDuration(seconds: number): string;
    };
  }
}

const DAY = 1440;
const validMinute = (n: unknown): n is number =>
  Number.isInteger(n) && Number(n) >= 0 && Number(n) <= DAY;

function normalize(items: unknown): Interval[] {
  if (!Array.isArray(items)) return [];
  return items
    .filter((p): p is Interval =>
      !!p && typeof p === "object" &&
      validMinute((p as Interval).start) &&
      validMinute((p as Interval).end) &&
      (p as Interval).start < DAY &&
      (p as Interval).start !== (p as Interval).end)
    .map(p => ({ start: p.start, end: p.end }))
    .sort((a, b) => a.start - b.start);
}

function getTransition(items: Interval[], now: Date, selectedDay: number): Transition {
  const intervals = normalize(items);
  if (!intervals.length) {
    return { label: "Графік ще не оприлюднено", seconds: 0, target: -1 };
  }

  if (selectedDay === 1) {
    const first = intervals[0];
    const midnight = new Date(now);
    midnight.setDate(midnight.getDate() + 1);
    midnight.setHours(0, 0, 0, 0);
    const seconds = Math.max(0, Math.floor((midnight.getTime() - now.getTime()) / 1000) + first.start * 60);
    return { label: "До першого вимкнення завтра", seconds, target: first.start };
  }

  const minute = now.getHours() * 60 + now.getMinutes();
  const second = now.getSeconds();
  const active = intervals.find(p =>
    p.end > p.start ? minute >= p.start && minute < p.end : minute >= p.start || minute < p.end
  );

  let target = -1;
  let label = "";
  if (active) {
    target = active.end;
    label = "До увімкнення світла";
  } else {
    const next = intervals.find(p => p.start > minute);
    if (next) {
      target = next.start;
      label = "До вимкнення світла";
    }
  }
  if (target < 0) return { label: "За графіком перемикань більше немає", seconds: 0, target: -1 };

  let seconds = (target - minute) * 60 - second;
  if (seconds <= 0) seconds += DAY * 60;
  return { label, seconds, target };
}

function formatDuration(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const h = Math.floor(safe / 3600);
  const m = Math.floor((safe % 3600) / 60);
  const s = safe % 60;
  return [h, m, s].map(v => String(v).padStart(2, "0")).join(":");
}

window.SvitloSchedule = { normalize, getTransition, formatDuration };
