import { useEffect, useId, useRef, useState } from "react";
import { getMatchReport } from "../services/matchReports.js";

export default function MatchReportButton({ token, matchId, code, label = "Отчёт партии" }) {
  const titleId = useId();
  const dialog = useRef(null);
  const controller = useRef(null);
  const [text, setText] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => () => controller.current?.abort(), []);

  async function load() {
    dialog.current.showModal();
    if (text !== null) return;
    setError("");
    const request = new AbortController();
    controller.current = request;
    try {
      const report = await getMatchReport(token, matchId, request.signal);
      if (!request.signal.aborted) setText(report);
    } catch (failure) {
      if (!request.signal.aborted) setError(failure.message);
    }
  }

  function download() {
    const report = new Blob(["\uFEFF", text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(report);
    const link = document.createElement("a");
    link.href = url;
    link.download = `auction-${code}-${matchId.slice(0, 8)}.txt`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <>
      <button className="btn btn-return" type="button" onClick={load}>{label}</button>
      <dialog className="card match-report-dialog" ref={dialog} aria-labelledby={titleId}
        onClose={() => controller.current?.abort()}>
        <h2 id={titleId}>Отчёт партии {code}</h2>
        {error ? <p className="form-error" role="alert">{error}</p>
          : text !== null ? <pre className="match-report-text" tabIndex={0}>{text}</pre>
          : <p role="status">Загрузка отчёта…</p>}
        <div className="profile-form-actions">
          {text !== null && <button className="btn btn-primary" type="button" onClick={download}>Скачать TXT</button>}
          <button className="btn" type="button" onClick={() => dialog.current.close()}>Закрыть</button>
        </div>
      </dialog>
    </>
  );
}
