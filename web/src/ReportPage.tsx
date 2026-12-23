import type { Report, ReportRow } from "./api";
import { formatNumber } from "./format";
import { usePolling } from "./usePolling";

export function ReportPage() {
  const { data, error } = usePolling<Report>("/api/report", 5000);
  if (error !== "") {
    return <p className="message" role="alert">{error}</p>;
  }
  if (data === null) {
    return <p className="message">Loading…</p>;
  }

  let lengths: string[] = [];
  for (const row of data.rows) {
    if (row.cells !== null) {
      lengths = row.cells.map((cell) => cell.length);
      break;
    }
  }

  return (
    <section>
      <h2>Share of videos watched for a long time</h2>
      <p className="note">
        At least 18 seconds, or to the end if shorter. Groups under {data.smallest_group} people are hidden, and counts are
        rounded to the nearest 10.
      </p>
      {data.rows.length === 0 && <p>No views yet.</p>}
      {data.rows.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Audience</th>
                <th scope="col" className="number">People</th>
                <th scope="col" className="number">Views</th>
                {lengths.map((length) => (
                  <th key={length} scope="col" className="number">{length}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <AudienceRow key={row.audience} row={row} columns={lengths.length} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AudienceRow({ row, columns }: { row: ReportRow; columns: number }) {
  if (row.cells === null || row.people === null || row.views === null) {
    return (
      <tr>
        <th scope="row">{row.audience}</th>
        <td className="muted" colSpan={columns + 2}>Hidden, too few people</td>
      </tr>
    );
  }
  return (
    <tr>
      <th scope="row">{row.audience}</th>
      <td className="number">{formatNumber(row.people)}</td>
      <td className="number">{formatNumber(row.views)}</td>
      {row.cells.map((cell) => (
        <td key={cell.length} className={cell.hidden ? "number muted" : "number"}>
          {cell.hidden ? "Hidden" : cell.long_share + "%"}
        </td>
      ))}
    </tr>
  );
}
