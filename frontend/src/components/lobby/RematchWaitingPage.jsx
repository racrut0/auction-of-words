import { useState } from "react";
import useCountdown, { formatTime } from "../../hooks/useCountdown.js";
import { lobbyService } from "../../services/lobbies.js";
import PlayerAvatar from "../PlayerAvatar.jsx";

const STATUSES = {
  pending: { icon: "●", text: "Не ответил" },
  accepted: { icon: "✓", text: "Принял" },
  declined: { icon: "×", text: "Отклонил" },
};

export default function RematchWaitingPage({ room, token, onUpdate, onCreate, onCancel }) {
  const { rematch } = room;
  const seconds = useCountdown(rematch.waitingEndsAt, rematch.serverTime);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const leader = rematch.players.find((player) => player.id === rematch.leaderId);

  async function act(action, next) {
    setPending(true);
    setError("");
    try {
      onUpdate(await action(room.code, token));
      next();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="auth-main connection-screen">
      <section className="card rematch-waiting" aria-labelledby="rematch-waiting-title">
        <h1 id="rematch-waiting-title">Повторная партия</h1>
        <p>{rematch.canClaim ? "Можно стать лидером и создать новое лобби"
          : leader ? `Ожидайте принятия и создания лобби игроком ${leader.nick}`
          : "Ожидайте создания нового лобби"}</p>
        {rematch.waitingEndsAt && <p className="rematch-time" role="timer">{formatTime(seconds)}</p>}
        <ul className="rematch-players" aria-label="Ответы игроков">
          {rematch.players.map((player) => (
            <li key={player.id} title={`${player.nick} · ${STATUSES[player.status].text}`}>
              <span className="rematch-avatar">
                <PlayerAvatar url={player.avatarUrl} />
                <span className={`rematch-badge ${player.status}`} aria-hidden="true">{STATUSES[player.status].icon}</span>
              </span>
              <span className="rematch-nick">{player.nick}</span>
              <span className="visually-hidden">{STATUSES[player.status].text}</span>
            </li>
          ))}
        </ul>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="actions">
          {rematch.canClaim && <button className="btn btn-primary" type="button" disabled={pending}
            onClick={() => act(lobbyService.claimRematch, onCreate)}>Стать лидером</button>}
          <button className="btn btn-soft" type="button" disabled={pending}
            onClick={() => act(lobbyService.cancelRematch, onCancel)}>Отмена</button>
        </div>
      </section>
    </div>
  );
}
