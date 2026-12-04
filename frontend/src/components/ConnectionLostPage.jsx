export default function ConnectionLostPage({ error, retrying, onRetry, onBack }) {
  return (
    <section className="card connection" aria-labelledby="connection-title">
      <h1 id="connection-title">Соединение прервано</h1>
      <div className="status" role="status" aria-live="polite">
        {retrying ? "Восстанавливаем подключение…" : error.message}
      </div>
      <div className="actions">
        <button className="btn btn-primary" type="button" onClick={onRetry} disabled={retrying}>
          {retrying ? "Подключаемся…" : "Попробовать ещё раз"}
        </button>
        <button className="btn btn-soft" type="button" onClick={onBack}>Вернуться в лобби</button>
      </div>
    </section>
  );
}
