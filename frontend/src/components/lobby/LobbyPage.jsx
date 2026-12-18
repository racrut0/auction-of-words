import { useState } from "react";
import { lobbyService } from "../../services/lobbies.js";

export default function LobbyPage({ token, query, onCreate, onOpen }) {
  const lobbies = query.data ?? [];
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function join(value) {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const lobby = await lobbyService.join(value, token);
      onOpen(lobby.code);
    } catch (e) {
      setError(e.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="lobby-page" aria-labelledby="lobby-title">
      <div className="page-heading">
        <h1 id="lobby-title">Лобби</h1>
        <p>Подключение к партии по коду или создание нового лобби</p>
      </div>

      <div className="lobby-entry-grid">
        <section className="panel join-panel" aria-labelledby="join-title">
          <h2 id="join-title">Подключение по коду</h2>
          <form className="join-form" noValidate onSubmit={(event) => { event.preventDefault(); join(code); }}>
            <label className="field" htmlFor="invitation-code">
              <span>Код приглашения</span>
              <input id="invitation-code" value={code} maxLength={6} autoComplete="off"
                spellCheck={false} aria-invalid={Boolean(error)} aria-describedby={error ? "join-error" : undefined}
                onChange={(event) => { setCode(event.target.value.toUpperCase()); setError(""); }} />
            </label>
            <button className="btn btn-primary" type="submit" disabled={pending}>Подключиться</button>
          </form>
          {error && <p className="form-error" id="join-error" role="alert">{error}</p>}
        </section>

        <section className="panel new-lobby-panel" aria-labelledby="new-lobby-title">
          <h2 id="new-lobby-title">Новая партия</h2>
          <p>Параметры игры и банк слов</p>
          <button className="btn btn-primary" onClick={onCreate} disabled={pending}>Создать лобби</button>
        </section>
      </div>

      <section className="panel available-lobbies" aria-labelledby="available-title">
        <h2 id="available-title">Доступные лобби</h2>
        {query.error && <p className="form-error" role="alert">{query.error.message}{" "}
          <button className="link" onClick={() => query.refresh()}>Обновить</button>
        </p>}
        <table className="data-table lobby-table" role="table" aria-labelledby="available-title">
          <thead role="rowgroup"><tr role="row">
            <th role="columnheader" scope="col">Код</th>
            <th role="columnheader" scope="col">Создатель</th>
            <th role="columnheader" scope="col">Игроки</th>
            <th role="columnheader" scope="col">Состояние</th>
          </tr></thead>
          <tbody role="rowgroup">
            {query.loading && <tr><td colSpan={4} className="empty-state">Загрузка лобби…</td></tr>}
            {!query.loading && !query.error && lobbies.length === 0 && (
              <tr><td colSpan={4} className="empty-state">Пока нет доступных лобби</td></tr>
            )}
            {lobbies.map((lobby) => {
              const { isMember } = lobby;
              const waiting = lobby.status === "LOBBY";
              const isFull = lobby.playerCount >= lobby.maxPlayers && !isMember;
              return (
                <tr key={lobby.code} role="row" className="lobby-list-row">
                  <td role="cell" className="lobby-code">{lobby.code}</td>
                  <td role="cell">{lobby.creatorNick}</td>
                  <td role="cell" className="lobby-player-count">{lobby.playerCount} из {lobby.maxPlayers}</td>
                  <td role="cell" className="lobby-state-cell">
                    <span className="muted">{waiting ? "Ожидание" : "Идёт игра"}</span>
                    <button className={`btn ${isMember ? "btn-return" : "btn-primary"}`} type="button"
                      disabled={pending || isFull || (!waiting && !isMember)}
                      onClick={() => isMember ? onOpen(lobby.code) : join(lobby.code)}
                      aria-label={`${isMember ? "Вернуться в лобби" : "Подключиться к лобби"} ${lobby.code}`}>
                      {isMember ? "Вернуться в лобби" : isFull ? "Мест нет" : "Подключиться"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </section>
  );
}
