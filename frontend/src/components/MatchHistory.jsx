import { useEffect, useState } from "react";
import { listMatchReports } from "../services/matchReports.js";
import MatchReportButton from "./MatchReportButton.jsx";

const date = new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" });

export default function MatchHistory({ token }) {
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    listMatchReports(token, offset, controller.signal).then((result) => {
      if (!controller.signal.aborted) setPage(result);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [token, offset, attempt]);

  function go(nextOffset) {
    setPage(null);
    setError("");
    setOffset(nextOffset);
  }

  return (
    <section className="panel" aria-labelledby="match-history-title">
      <h2 id="match-history-title">История партий</h2>
      {error && <>
        <p className="form-error" role="alert">{error}</p>
        <button className="btn" type="button" onClick={() => { setError(""); setAttempt(attempt + 1); }}>
          Повторить
        </button>
      </>}
      {!page && !error && <p role="status">Загрузка истории…</p>}
      {page?.reports.length === 0 && <p className="muted">Сохранённых партий пока нет</p>}
      {page?.reports.length > 0 && <ul className="match-history-list">
        {page.reports.map((report) => <li key={report.id}>
          <div>
            <strong>Партия {report.roomCode}</strong>
            <time className="muted" dateTime={report.completedAt}>{date.format(new Date(report.completedAt))}</time>
          </div>
          <MatchReportButton token={token} matchId={report.id} code={report.roomCode} label="Открыть отчёт" />
        </li>)}
      </ul>}
      {page && (page.previousOffset !== null || page.nextOffset !== null) && <div className="profile-form-actions">
        {page.previousOffset !== null && <button className="btn" type="button" onClick={() => go(page.previousOffset)}>Новее</button>}
        {page.nextOffset !== null && <button className="btn" type="button" onClick={() => go(page.nextOffset)}>Старее</button>}
      </div>}
    </section>
  );
}
