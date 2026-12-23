import { useState } from "react";
import { send, type SetAsideGroup } from "./api";
import { formatCount } from "./format";
import { usePolling } from "./usePolling";

export function SetAsidePage() {
  const { data, error, refresh } = usePolling<SetAsideGroup[]>("/api/set-aside", 3000);
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState("");

  async function sendAgain(reason: string) {
    setSending(reason);
    try {
      const answer = await send<{ moved: number }>("/api/set-aside/send-again", { reason });
      setMessage(formatCount(answer.moved, "event", "events") + " went back to the queue. Any that still break a rule will return here.");
      refresh();
    } catch (problem) {
      setMessage((problem as Error).message);
    }
    setSending("");
  }

  if (error !== "") {
    return <p className="message" role="alert">{error}</p>;
  }
  if (data === null) {
    return <p className="message">Loading…</p>;
  }

  return (
    <section>
      <h2>Events that broke a rule</h2>
      <p className="note">Nothing is thrown away. Fix the cause, then send the events again.</p>
      <p className="message" role="status">{message}</p>
      {data.length === 0 && <p>Nothing is set aside right now.</p>}
      <ul className="groups">
        {data.map((group) => (
          <li key={group.reason}>
            <div className="row">
              <div>
                <h3>{group.reason}</h3>
                <p className="note">{formatCount(group.amount, "event", "events")}</p>
              </div>
              <button disabled={sending !== ""} onClick={() => sendAgain(group.reason)}>
                {sending === group.reason ? "Sending…" : "Send again"}
              </button>
            </div>
            <Hint reason={group.reason} />
            <details>
              <summary>Newest example</summary>
              <pre>{JSON.stringify(group.example, null, 2)}</pre>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Hint({ reason }: { reason: string }) {
  if (!reason.startsWith("Unknown screen: ")) {
    return null;
  }
  const screen = reason.replace("Unknown screen: ", "");
  return (
    <p>
      If this is a real new screen in the app, add {screen} to <code>known_screens</code> in <code>rules.json</code> first.
    </p>
  );
}
