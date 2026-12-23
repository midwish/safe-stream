import { useCallback, useEffect, useState } from "react";
import { read } from "./api";

// Ask the server for the same thing again and again, and keep the newest answer.
export function usePolling<Answer>(address: string, everyMs: number) {
  const [data, setData] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;

    async function ask() {
      try {
        const answer = await read<Answer>(address);
        if (!stopped) {
          setData(answer);
          setError("");
        }
      } catch (problem) {
        if (!stopped) {
          setError((problem as Error).message);
        }
      }
      // Wait for the answer before asking again, so slow replies never pile up.
      if (!stopped) {
        timer = window.setTimeout(ask, everyMs);
      }
    }

    ask();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [address, everyMs, round]);

  const refresh = useCallback(() => setRound((old) => old + 1), []);
  return { data, error, refresh };
}
