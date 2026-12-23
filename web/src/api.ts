// Every type the server sends, and the two functions that talk to it.

export type Counts = {
  received: number;
  stored: number;
  duplicates: number;
  paused: number;
  after_deletion: number;
  deleted: number;
  fields_dropped: number;
  waiting: number;
  set_aside: number;
};

export type Second = { second: number; received: number; handled: number };

export type Status = { counts: Counts; missing: number; workers: number; speed: Second[] };

export type SetAsideGroup = {
  reason: string;
  amount: number;
  example: Record<string, string | number | null>;
};

export type Cell = { length: string; hidden: boolean; views: number | null; long_share: number | null };

export type ReportRow = {
  audience: string;
  people: number | null;
  views: number | null;
  cells: Cell[] | null;
};

export type Report = { smallest_group: number; rows: ReportRow[] };

export type View = { video_id: number; started_at: number; watched_ms: number; video_ms: number };

export type Member =
  | { state: "deleted" }
  | { state: "sharing" | "paused"; code: string; views: number; watched_ms: number; latest: View[] };

async function call<Answer>(address: string, options?: RequestInit): Promise<Answer> {
  let reply: Response;
  try {
    reply = await fetch(address, options);
  } catch {
    throw new Error("The server is not answering. Is run.py still running?");
  }
  const body = await reply.json().catch(() => null);
  if (!reply.ok) {
    throw new Error(body?.error ?? "Something went wrong (" + reply.status + ")");
  }
  return body as Answer;
}

export function read<Answer>(address: string): Promise<Answer> {
  return call<Answer>(address);
}

export function send<Answer>(address: string, body: object): Promise<Answer> {
  return call<Answer>(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
