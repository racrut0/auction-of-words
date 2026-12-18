import { plural } from "../lib/lobby.js";

const numberFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

export default function ProfileStatistics({ profile }) {
  return (
    <section className="panel profile-results" aria-labelledby="profile-results-title">
      <h2 id="profile-results-title">Статистика партий</h2>
      <dl className="profile-statistics">
        <div><dt>Сыграно партий</dt><dd>{numberFormat.format(profile.gamesPlayed)}</dd></div>
        <div className="profile-wins"><dt>Выиграно партий</dt><dd>{numberFormat.format(profile.gamesWon)}</dd></div>
        <div><dt>Процент побед</dt><dd>{numberFormat.format(profile.winRate)}<span className="profile-stat-unit">%</span></dd></div>
        <div><dt>Лучший результат</dt><dd>{numberFormat.format(profile.bestScore)} <span className="profile-stat-unit">
          {Number.isInteger(profile.bestScore) ? plural(profile.bestScore, ["очко", "очка", "очков"]) : "очка"}
        </span></dd></div>
      </dl>
    </section>
  );
}
