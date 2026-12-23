import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { formatDuration } from "./format";
import { MemberPage } from "./MemberPage";
import { ReportPage } from "./ReportPage";
import { roundUp } from "./SpeedChart";
import { StatusPage } from "./StatusPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// Stand in for the server: `answers` maps an address to what it should send back.
function fakeServer(answers: Record<string, unknown>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (address: string, options?: RequestInit) => {
    calls.push((options?.method ?? "GET") + " " + address);
    if (!(address in answers)) {
      return new Response(JSON.stringify({ error: "No member with that ID" }), { status: 404 });
    }
    return new Response(JSON.stringify(answers[address]));
  });
  return calls;
}

function makeStatus(missing: number) {
  return {
    counts: { received: 1200, stored: 1190, duplicates: 10, paused: 0, after_deletion: 0, deleted: 0, fields_dropped: 1, waiting: 0, set_aside: 0 },
    missing,
    workers: 1,
    speed: [],
  };
}

test("status says when every event is accounted for", async () => {
  fakeServer({ "/api/status": makeStatus(0) });
  render(<StatusPage />);
  expect(await screen.findByText("All 1,200 events are accounted for")).toBeTruthy();
  expect(screen.getByText(/1 worker running/)).toBeTruthy();
});

test("status warns when an event is missing", async () => {
  fakeServer({ "/api/status": makeStatus(1) });
  render(<StatusPage />);
  expect(await screen.findByText("1 event is unaccounted for")).toBeTruthy();
});

test("small groups never show a number", async () => {
  fakeServer({
    "/api/report": {
      smallest_group: 20,
      rows: [
        {
          audience: "New", people: 20, views: 900,
          cells: [
            { length: "Short", hidden: true, views: null, long_share: null },
            { length: "Long", hidden: false, views: 700, long_share: 31 },
          ],
        },
        { audience: "Rarely active", people: null, views: null, cells: null },
      ],
    },
  });
  render(<ReportPage />);
  expect(await screen.findByText("Hidden")).toBeTruthy();
  expect(screen.getByText("31%")).toBeTruthy();
  expect(screen.getByText("Hidden, too few people")).toBeTruthy();
});

test("deleting takes two clicks", async () => {
  const person = { state: "sharing", code: "abc", views: 3, watched_ms: 60000, latest: [] };
  const calls = fakeServer({ "/api/members/m1": person, "/api/members/m1/delete": { removed: 3 } });
  render(<MemberPage />);
  await userEvent.type(screen.getByLabelText("Member ID"), " m1 {Enter}");
  await userEvent.click(await screen.findByText("Delete everything"));
  expect(calls).not.toContain("POST /api/members/m1/delete");
  await userEvent.click(screen.getByText("Yes, delete it for good"));
  await waitFor(() => expect(calls).toContain("POST /api/members/m1/delete"));
});

test("an unknown member gets a clear message", async () => {
  fakeServer({});
  render(<MemberPage />);
  await userEvent.type(screen.getByLabelText("Member ID"), "nobody{Enter}");
  expect(await screen.findByText("No member with that ID")).toBeTruthy();
});

test("numbers are easy to read", () => {
  expect(formatDuration(59_400)).toBe("59 sec");
  expect(formatDuration(59_600)).toBe("1 min");
  expect(formatDuration(3_720_000)).toBe("1 hr 2 min");
  expect(roundUp(0)).toBe(10);
  expect(roundUp(1300)).toBe(2000);
});
