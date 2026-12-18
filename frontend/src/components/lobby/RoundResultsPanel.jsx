import useCountdown, { formatTime } from "../../hooks/useCountdown.js";
import MatchReportButton from "../MatchReportButton.jsx";
import PlayerLink from "./PlayerLink.jsx";

const score = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

function FinalActions({ rematch, playerId, pending, onReplay, onExit }) {
  const seconds = useCountdown(rematch?.expiresAt, rematch?.serverTime);
  const waitingCount = rematch?.players.filter((player) => player.id !== playerId && player.status === "accepted").length ?? 0;

  return (
    <div className="round-section final-actions">
      {rematch?.leaderId === playerId && waitingCount > 0 && <p className="rematch-notice" role="status">
        Ожидают сыграть ещё раз: <strong>{waitingCount}</strong>
      </p>}
      <div className="actions">
        <button className="btn btn-primary replay-button" type="button" onClick={onReplay} disabled={pending || !seconds}>
          Сыграть ещё
        </button>
        <button className="btn btn-soft" type="button" onClick={onExit} disabled={pending}>Выйти в лобби</button>
      </div>
      {rematch && <p className="stage-caption" role="timer">
        {seconds === 0 ? "Время для повтора вышло" : <>На повтор <strong>{formatTime(seconds)}</strong></>}
      </p>}
    </div>
  );
}

export default function RoundResultsPanel({ results, players, code, token, playerId, finished, pending, rematch, onNext, onReplay, onExit }) {
  const seconds = useCountdown(results.endsAt, results.serverTime);
  const own = results.players.find((player) => player.playerId === playerId);
  const winners = results.players.filter((player) => results.winnerIds.includes(player.playerId));
  const first = results.players.find((player) => player.firstBonus > 0);
  const rounds = finished ? results.roundScores ?? [] : [];

  return (
    <section className="panel" aria-labelledby="results-title">
      <div className="panel-toolbar">
        <h2 id="results-title">{finished ? "Итоги партии" : "Результаты раунда"}</h2>
        {finished && results.reportId && <MatchReportButton token={token} matchId={results.reportId} code={code} />}
        {!finished && <span className="auction-clock" role="timer">
          Следующий раунд через <strong>{formatTime(seconds)}</strong>
        </span>}
      </div>
      {finished && winners.length > 0 && <p className="auction-result">
        <strong>{winners.length === 1 ? "Победитель" : "Победители"}: {winners.map((player) => player.nick).join(", ")}</strong>
      </p>}
      {!finished && first && <p className="stage-caption">Первое завершение: {first.nick} (+10)</p>}
      {finished && <p className="stage-caption">Итог включает очки за раунды и бонус за оставшиеся монеты</p>}
      <div className="table-scroll results-table-scroll" role="region" aria-label="Таблица очков" tabIndex={0}>
        <table className={`data-table results-table${finished ? " final-scores-table" : ""}`}>
          <thead><tr>
            <th>Игрок</th>{!finished && <th>Слова</th>}
            {rounds.length ? rounds.map((round) => <th className="result-points" key={round.number}>Раунд {round.number}</th>)
              : <th className="result-points">За раунд</th>}
            {finished && <th className="result-points">Бонус за монеты</th>}
            <th className="result-points">{finished ? "Итог" : "Всего"}</th>
          </tr></thead>
          <tbody>{results.players.map((player) => (
            <tr key={player.playerId}>
              <td className={player.playerId === playerId ? "current-player" : ""}>
                <PlayerLink code={code} playerId={player.playerId} nick={player.nick}
                  avatarUrl={players.find((member) => member.id === player.playerId)?.avatarUrl} />
              </td>
              {!finished && <td>{player.words.map((word) => word.word).join(", ") || "Нет слов"}</td>}
              {rounds.length ? rounds.map((round) => <td className="result-points" key={round.number}>
                {score.format(round.points[player.playerId] ?? 0)}
              </td>) : <td className="result-points">{score.format(player.roundPoints)}</td>}
              {finished && <td className="result-points">{score.format(player.coinBonus)}</td>}
              <td className="result-points">{score.format(player.totalPoints)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      {own && <div className="round-score round-section">
        <h3>{finished ? "Ваш результат в последнем раунде" : "Ваш результат"}</h3>
        <dl>
          {own.words.map((word) => <div key={word.word}>
            <dt>{word.word}{word.unique && " (уникальное)"}</dt><dd>+{word.points}</dd>
          </div>)}
          <div><dt>Первое завершение</dt><dd>{own.firstBonus ? `+${own.firstBonus}` : "0"}</dd></div>
          <div><dt>Штраф за буквы ({own.unusedLetters})</dt><dd>{own.letterPenalty ? `−${own.letterPenalty}` : "0"}</dd></div>
          {finished && <div><dt>Бонус за монеты</dt><dd>+{score.format(own.coinBonus)}</dd></div>}
        </dl>
      </div>}
      {onNext && <button className="btn btn-primary round-section" onClick={onNext} disabled={pending || seconds === 0}>
        Следующий раунд
      </button>}
      {finished && <FinalActions rematch={rematch} playerId={playerId} pending={pending} onReplay={onReplay} onExit={onExit} />}
    </section>
  );
}
