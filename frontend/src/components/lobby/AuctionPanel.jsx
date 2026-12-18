import { useState } from "react";
import useCountdown, { formatTime } from "../../hooks/useCountdown.js";
import { formatCoins } from "../../lib/lobby.js";
import LotHistory from "./LotHistory.jsx";

function BidForm({ lot, available, enabled, onBid, onCancel }) {
  const [draft, setDraft] = useState(null);
  const amount = draft ?? lot.myBid ?? "";
  const value = Number(amount);
  const limit = available + (lot.myBid ?? 0);
  const canEnter = enabled && limit >= lot.minBid;
  const canSave = canEnter && Number.isInteger(value) && value >= lot.minBid && value <= limit;
  const incrementBase = Number.isInteger(value) ? Math.max(value, lot.minBid) : lot.minBid;
  const canIncrease = canEnter && incrementBase < limit;

  async function submit(event) {
    event.preventDefault();
    if (canSave && await onBid(lot.id, value)) setDraft(null);
  }

  async function cancel() {
    if (await onCancel(lot.id)) setDraft(null);
  }

  return (
    <form className="auction-bid" onSubmit={submit}>
      <label htmlFor="auction-bid-amount">Ставка на букву {lot.letter}</label>
      <div className="auction-amount">
        <input id="auction-bid-amount" type="number" inputMode="numeric" min={lot.minBid}
          max={Math.max(lot.minBid, limit)} step="1" value={amount}
          onChange={(event) => setDraft(event.target.value)} disabled={!canEnter} />
        <div className="auction-quick-bids" role="group" aria-label="Быстрые ставки">
          <button type="button" className="btn" disabled={!canEnter}
            onClick={() => setDraft(lot.minBid)}>Минимум</button>
          {[1, 5].map((step) => <button key={step} type="button" className="btn" disabled={!canIncrease}
            onClick={() => setDraft(Math.min(limit, incrementBase + step))}>+{step}</button>)}
        </div>
      </div>
      <button className="btn btn-primary" type="submit" disabled={!canSave}>Сохранить ставку</button>
      <button className="btn" type="button" disabled={!enabled || lot.myBid === null}
        onClick={cancel}>Отменить ставку</button>
    </form>
  );
}

export default function AuctionPanel({ auction, playerId, sound, pending, error, onBid, onCancel, footerActions }) {
  const seconds = useCountdown(auction.endsAt, auction.serverTime);
  const [selectedId, setSelectedId] = useState(null);
  const activeLots = auction.lots.filter((lot) => !lot.closed);
  const firstLot = activeLots[0];
  const lastLot = activeLots.at(-1);
  const selected = activeLots.find((lot) => lot.id === selectedId) ?? firstLot;
  const bought = auction.closedLots.filter((lot) => lot.winnerPlayerId === playerId);
  const ending = seconds > 0 && seconds <= 5;

  return (
    <section className="panel auction-panel" aria-labelledby="auction-title">
      <div className="panel-toolbar">
        <h2 id="auction-title">Аукцион букв</h2>
        <div className="auction-controls">
          {sound.supported && <button className="btn" type="button" aria-label="Звук смены группы"
            aria-pressed={sound.enabled} onClick={sound.toggle}>{sound.enabled ? "Звук вкл" : "Звук выкл"}</button>}
          <span className={`auction-clock${ending ? " auction-clock-ending" : ""}`} role="timer">
            Осталось <strong>{formatTime(seconds)}</strong>
          </span>
        </div>
      </div>
      <p className="auction-hint">Ставки других игроков скрыты до закрытия группы</p>
      <div className="auction-lots" role="group" aria-label="Лоты">
        {activeLots.map((lot) => (
          <button className="auction-lot" type="button" key={lot.id}
            aria-pressed={selected?.id === lot.id} onClick={() => setSelectedId(lot.id)}>
            <strong className="auction-letter">{lot.letter}</strong>
            <span className="muted">Цена от {lot.minBid}</span>
            <strong>{lot.myBid === null ? "Нет ставки" : formatCoins(lot.myBid)}</strong>
            {lot.myBid !== null && <span className="auction-lot-status">Ставка принята</span>}
          </button>
        ))}
      </div>
      {selected && <BidForm key={selected.id} lot={selected} available={auction.availableCoins}
        enabled={seconds > 0 && !pending} onBid={onBid} onCancel={onCancel} />}
      <div className="auction-player-state">
        <section className="auction-purchases" aria-labelledby="auction-purchases-title">
          <h3 id="auction-purchases-title">Купленные буквы</h3>
          {bought.length ? <ul className="letter-tiles">{bought.map((lot) => <li key={lot.number}>{lot.letter}</li>)}</ul>
            : <span className="muted">Пока нет</span>}
        </section>
        <p className="auction-bid-status" role="status">
          <span>Доступно {formatCoins(auction.availableCoins)}</span>
          <span>Резерв по ставкам {formatCoins(auction.reservedCoins)}</span>
        </p>
      </div>
      {seconds === 0 && <p className="auction-bid-status" role="status">Подводим итоги…</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      {firstLot && <p className="auction-progress">
        {firstLot === lastLot ? `Лот ${firstLot.number}` : `Лоты ${firstLot.number}-${lastLot.number}`} из {auction.lotCount}
      </p>}
      <LotHistory lots={auction.closedLots} />
      <div className="auction-footer">{footerActions}</div>
    </section>
  );
}
