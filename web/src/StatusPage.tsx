import type { Status } from "./api";
import { formatCount, formatNumber } from "./format";
import { SpeedChart } from "./SpeedChart";
import { usePolling } from "./usePolling";

export function StatusPage() {
  const { data, error } = usePolling<Status>("/api/status", 1000);
  if (error !== "") {
    return <p className="message" role="alert">{error}</p>;
  }
  if (data === null) {
    return <p className="message">Loading…</p>;
  }

  const counts = data.counts;
  const rows = [
    { name: "Stored", amount: counts.stored, note: "Safe in the database" },
    { name: "Waiting", amount: counts.waiting, note: "In the queue for a worker" },
    { name: "Sent twice", amount: counts.duplicates, note: "Already stored, so ignored" },
    { name: "Set aside", amount: counts.set_aside, note: "Broke a rule and needs a look" },
    { name: "Sharing paused", amount: counts.paused, note: "Turned away before being saved" },
    { name: "Deleted", amount: counts.deleted, note: "Removed because the person asked" },
    { name: "Sent after deletion", amount: counts.after_deletion, note: "Turned away before being saved" },
  ];

  return (
    <>
      <section>
        <h2>
          <Headline received={counts.received} missing={data.missing} />
        </h2>
        <p className="note">
          {formatCount(data.workers, "worker", "workers")} running.{" "}
          {formatCount(counts.fields_dropped, "field", "fields")} we never asked for{" "}
          {counts.fields_dropped === 1 ? "was" : "were"} thrown away.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Where they went</th>
                <th scope="col" className="number">Events</th>
                <th scope="col">What it means</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.name}>
                  <th scope="row">{row.name}</th>
                  <td className="number">{formatNumber(row.amount)}</td>
                  <td className="muted">{row.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section>
        <h2>Events per second, last minute</h2>
        <SpeedChart speed={data.speed} />
      </section>
    </>
  );
}

function Headline({ received, missing }: { received: number; missing: number }) {
  if (received === 0) {
    return <>No events yet. Start the sender to see them arrive.</>;
  }
  if (missing !== 0) {
    return (
      <>
        <span className="dot bad" />
        {formatCount(Math.abs(missing), "event is", "events are")} unaccounted for
      </>
    );
  }
  return (
    <>
      <span className="dot good" />
      All {formatNumber(received)} events are accounted for
    </>
  );
}
