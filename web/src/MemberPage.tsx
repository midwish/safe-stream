import { useState, type FormEvent } from "react";
import { read, send, type Member } from "./api";
import { formatCount, formatDate, formatDuration } from "./format";

export function MemberPage() {
  const [typed, setTyped] = useState("");
  const [memberId, setMemberId] = useState("");
  const [member, setMember] = useState<Member | null>(null);
  const [message, setMessage] = useState("");
  const [isSure, setIsSure] = useState(false);
  const [busy, setBusy] = useState(false);

  // Every button does the same three things: run a step, reload the person, show any problem.
  async function run(id: string, step: (address: string) => Promise<unknown>) {
    const address = "/api/members/" + encodeURIComponent(id);
    setBusy(true);
    setMessage("");
    setIsSure(false);
    try {
      await step(address);
      setMember(await read<Member>(address));
      setMemberId(id);
    } catch (problem) {
      setMember(null);
      setMessage((problem as Error).message);
    }
    setBusy(false);
  }

  function lookUp(event: FormEvent) {
    event.preventDefault();
    const id = typed.trim();
    if (id !== "") {
      run(id, async () => {});
    }
  }

  return (
    <section>
      <h2>See, pause or delete your data</h2>
      <form onSubmit={lookUp}>
        <label htmlFor="member">Member ID</label>
        <div className="field">
          <input id="member" value={typed} onChange={(event) => setTyped(event.target.value)} placeholder="m20" autoComplete="off" />
          <button className="primary" disabled={busy}>Look up</button>
        </div>
      </form>
      <p className="message" role="status">{message}</p>

      {member?.state === "deleted" && (
        <p>Everything about {memberId} has been deleted. New events from this person are turned away.</p>
      )}

      {member !== null && member.state !== "deleted" && (
        <>
          <h3>{memberId} is {member.state === "sharing" ? "sharing data" : "paused"}</h3>
          <p>
            {formatCount(member.views, "view", "views")} stored, {formatDuration(member.watched_ms)} of watching. In the
            database this person is only known as <code>{member.code}</code>.
          </p>
          {member.latest.length > 0 && (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Latest views (UTC)</th>
                    <th scope="col" className="number">Video</th>
                    <th scope="col" className="number">Watched</th>
                    <th scope="col" className="number">Length</th>
                  </tr>
                </thead>
                <tbody>
                  {member.latest.map((view) => (
                    <tr key={view.video_id + "-" + view.started_at}>
                      <td>{formatDate(view.started_at)}</td>
                      <td className="number">{view.video_id}</td>
                      <td className="number">{formatDuration(view.watched_ms)}</td>
                      <td className="number">{formatDuration(view.video_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="buttons">
            <button
              disabled={busy}
              onClick={() => run(memberId, (address) => send(address + "/sharing", { sharing: member.state === "paused" }))}
            >
              {member.state === "sharing" ? "Pause sharing" : "Share again"}
            </button>
            {!isSure && <button disabled={busy} onClick={() => setIsSure(true)}>Delete everything</button>}
            {isSure && (
              <>
                <button className="danger" disabled={busy} onClick={() => run(memberId, (address) => send(address + "/delete", {}))}>
                  Yes, delete it for good
                </button>
                <button disabled={busy} onClick={() => setIsSure(false)}>Keep it</button>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}
