import { useState } from "react";
import useCountdown, { formatTime } from "../../hooks/useCountdown.js";
import { formatCoins } from "../../lib/lobby.js";
import LotHistory from "./LotHistory.jsx";

const LOTS_PER_PAGE = 5;

function BidForm({ lot, available, enabled, onBid, onCancel }) {
  const [draft, setDraft] = useState(null);
  const amount = draft ?? lot.myBid ?? "";
  const value = Number(amount);
  const limit = available + (lot.myBid ?? 0);
  const canEnter = enabled && !lot.closed && limit >= lot.minBid;
  const canSave = canEnter && Number.isInteger(value) && value >= lot.minBid && value <= limit;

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
      <input id="auction-bid-amount" type="number" inputMode="numeric" min={lot.minBid}
        max={Math.max(lot.minBid, limit)} step="1" value={amount}
        onChange={(event) => setDraft(event.target.value)} disabled={!canEnter} />
      <button className="btn btn-primary" type="submit" disabled={!canSave}>Сохранить ставку</button>
      <button className="btn" type="button" disabled={!enabled || lot.closed || lot.myBid === null}
        onClick={cancel}>Отменить ставку</button>
    </form>
  );
}

export default function AuctionPanel({ auction, pending, error, onBid, onCancel, onBack }) {
  const seconds = useCountdown(auction.endsAt, auction.serverTime);
  const [page, setPage] = useState(0);
  const [selectedId, setSelectedId] = useState(null);
  const pageCount = Math.ceil(auction.lots.length / LOTS_PER_PAGE);
  const offset = page * LOTS_PER_PAGE;
  const visibleLots = auction.lots.slice(offset, offset + LOTS_PER_PAGE);
  const selected = visibleLots.find((lot) => lot.id === selectedId)
    ?? visibleLots.find((lot) => !lot.closed) ?? visibleLots[0];
  const range = visibleLots.length === 1 ? `Лот ${offset + 1}` : `Лоты ${offset + 1}-${offset + visibleLots.length}`;

  function showOtherLots() {
    setPage((current) => (current + 1) % pageCount);
    setSelectedId(null);
  }

  return (
    <section className="panel auction-panel" aria-labelledby="auction-title">
      <div className="panel-toolbar">
        <h2 id="auction-title">Аукцион букв</h2>
        <span className="auction-clock" role="timer">Осталось <strong>{formatTime(seconds)}</strong></span>
      </div>
      <p className="auction-hint">Ставки других игроков скрыты до конца торгов.</p>
      <div className="auction-lots" role="group" aria-label="Лоты">
        {visibleLots.map((lot) => (
          <button className="auction-lot" type="button" key={lot.id}
            aria-pressed={selected?.id === lot.id} onClick={() => setSelectedId(lot.id)}>
            <strong className="auction-letter">{lot.letter}</strong>
            <span className="muted">Цена от {lot.minBid}</span>
            <strong>{lot.closed ? "Закрыт" : lot.myBid === null ? "Нет ставки" : formatCoins(lot.myBid)}</strong>
            {lot.myBid !== null && <span className="auction-lot-status">Ставка принята</span>}
          </button>
        ))}
      </div>
      {selected && <BidForm key={selected.id} lot={selected} available={auction.availableCoins}
        enabled={seconds > 0 && !pending} onBid={onBid} onCancel={onCancel} />}
      <p className="auction-bid-status" role="status">
        Доступно {formatCoins(auction.availableCoins)}. Резерв по ставкам: {formatCoins(auction.reservedCoins)}.
      </p>
      {seconds === 0 && <p className="auction-bid-status" role="status">Подводим итоги…</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="auction-pagination">
        <span>{range} из {auction.lots.length}</span>
        {pageCount > 1 && <button className="btn" type="button" onClick={showOtherLots}>Другие лоты</button>}
      </div>
      <LotHistory lots={auction.closedLots} />
      <div className="auction-footer">
        <button className="btn btn-soft" type="button" onClick={onBack}>Вернуться в лобби</button>
      </div>
    </section>
  );
}
