import asyncio
from collections import Counter
from datetime import datetime, timedelta
from io import BytesIO
from itertools import combinations
from random import Random

from PIL import Image
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.services import lobbies, lobby_rounds, match_reports
from app.services.lobby_auction import LOTS_PER_GROUP
from app.services.lobbies import advance_due_rooms
from app.services.statistics import record_match
from app.util.word_bank import DEFAULT_WORDS


async def guest(client, nick):
    response = await client.post("/api/auth/guest", json={"nick": nick})
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def account(client, username):
    response = await client.post("/api/auth/register", json={"username": username, "password": "secret1"})
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def create_lobby(client, headers, max_players=2, rounds=3, auction_group_seconds=None, minimum_bid=None, **fields):
    settings = {
        "maxPlayers": max_players,
        "startingCoins": 100,
        "rounds": rounds,
        "letterPenalty": 2,
        "playerOrder": "join",
    }
    if auction_group_seconds is not None:
        settings["auctionGroupSeconds"] = auction_group_seconds
    if minimum_bid is not None:
        settings["minimumBid"] = minimum_bid
    return await client.post(
        "/api/lobbies",
        headers=headers,
        json={"settings": settings, **fields},
    )


async def ready(client, url, headers, value=True):
    return await client.put(f"{url}/ready", headers=headers, json={"ready": value})


async def test_account_and_guest_can_start_one_round(client):
    registered = await client.post("/api/auth/register", json={"username": "host", "password": "secret1"})
    registered.raise_for_status()
    host = {"Authorization": f"Bearer {registered.json()['token']}"}
    player = await guest(client, "Лис")
    outsider = await guest(client, "Кот")
    created = await create_lobby(client, host)
    assert created.status_code == 201
    room = created.json()
    code = room["code"]
    url = f"/api/lobbies/{code}"
    assert room["wordCount"] == 30 and room["currentRound"] == 0
    assert room["settings"]["auctionGroupSeconds"] == 20
    assert room["settings"]["minimumBid"] == 5
    assert room["myPlayerId"] == room["creatorId"]
    assert (await client.get(url, headers=outsider)).status_code == 403
    assert (await client.get("/api/profile", headers=player)).status_code == 401
    assert (await client.post(f"{url}/start", headers=host)).status_code == 409

    joined = await client.post(f"/api/lobbies/{code.lower()}/join", headers=player)
    repeated = await client.post(f"{url}/join", headers=player)
    assert joined.status_code == 200
    assert repeated.json() == joined.json()
    assert [p["nick"] for p in joined.json()["players"]] == ["host", "Лис"]
    assert (await client.post(f"{url}/start", headers=player)).status_code == 403
    assert (await client.post(f"{url}/start", headers=host)).status_code == 409

    await asyncio.gather(ready(client, url, host), ready(client, url, player))
    starts = await asyncio.gather(
        client.post(f"{url}/start", headers=host),
        client.post(f"{url}/start", headers=host),
    )
    assert all(response.status_code == 200 for response in starts)
    rooms = [response.json() for response in starts]
    for room in rooms:
        room["auction"].pop("serverTime")
    assert rooms[0] == rooms[1]
    current = (await client.get(url, headers=player)).json()
    assert current["status"] == "AUCTION" and current["currentRound"] == 1
    assert [p["turnPosition"] for p in current["players"]] == [1, 2]
    assert all(p["balance"] == 100 for p in current["players"])
    assert (await client.post(f"{url}/join", headers=outsider)).status_code == 409
    assert (await ready(client, url, player, False)).status_code == 409


async def test_one_remaining_seat_cannot_be_taken_twice(client):
    host, first, second = await asyncio.gather(
        guest(client, "Лис"), guest(client, "Кот"), guest(client, "Ёж")
    )
    room = (await create_lobby(client, host)).json()
    url = f"/api/lobbies/{room['code']}"
    replies = await asyncio.gather(*(
        client.post(f"{url}/join", headers=actor) for actor in (first, second)
    ))
    assert sorted(response.status_code for response in replies) == [200, 409]
    assert len((await client.get(url, headers=host)).json()["players"]) == 2


async def test_actor_cannot_create_two_rooms_concurrently(client):
    host = await guest(client, "Лис")
    replies = await asyncio.gather(create_lobby(client, host), create_lobby(client, host))
    assert sorted(response.status_code for response in replies) == [201, 409]
    listed = (await client.get("/api/lobbies", headers=host)).json()
    assert len(listed) == 1 and listed[0]["isMember"]
    assert listed[0]["playerCount"] == 1 and listed[0]["creatorNick"] == "Лис"


async def test_host_can_kick_and_leaving_transfers_host(client):
    host, player, kicked = await asyncio.gather(
        guest(client, "Лис"), guest(client, "Кот"), guest(client, "Ёж")
    )
    room = (await create_lobby(client, host, max_players=3)).json()
    url = f"/api/lobbies/{room['code']}"
    joined = (await client.post(f"{url}/join", headers=player)).json()
    kicked_room = (await client.post(f"{url}/join", headers=kicked)).json()
    kick_url = f"{url}/players/{kicked_room['myPlayerId']}"
    assert (await client.delete(kick_url, headers=player)).status_code == 403
    assert (await client.delete(kick_url, headers=host)).status_code == 200
    assert (await client.get(url, headers=kicked)).status_code == 403
    assert (await client.delete("/api/lobbies/membership", headers=host)).status_code == 200
    updated = (await client.get(url, headers=player)).json()
    assert updated["creatorId"] == joined["myPlayerId"]
    assert (await client.delete(f"{url}/players/me", headers=player)).status_code == 200
    assert (await client.get(url, headers=player)).status_code == 404


async def test_leaving_started_game_keeps_original_player_record(client):
    host, player = await asyncio.gather(guest(client, "Лис"), guest(client, "Кот"))
    room = (await create_lobby(client, host)).json()
    url = f"/api/lobbies/{room['code']}"
    await client.post(f"{url}/join", headers=player)
    await asyncio.gather(ready(client, url, host), ready(client, url, player))
    start = await client.post(f"{url}/start", headers=host)
    start.raise_for_status()
    await client.delete(f"{url}/players/me", headers=player)
    current = (await client.get(url, headers=host)).json()
    assert [p["left"] for p in current["players"]] == [False, True]
    assert (await client.post(f"{url}/join", headers=player)).status_code == 409
    assert (await create_lobby(client, player)).status_code == 201


async def test_validates_guest_bank_and_lobby_code_on_server(client):
    assert (await client.post("/api/auth/guest", json={"nick": " ! "})).status_code == 422
    assert (await client.get("/api/lobbies")).status_code == 401
    host = await guest(client, "Лис")
    assert (await create_lobby(client, host, max_players=7)).status_code == 422
    for invalid_time in (0, 121, "20", 20.5):
        assert (await create_lobby(client, host, auction_group_seconds=invalid_time)).status_code == 422
    for invalid_minimum in (0, 10001, "5", 1.5):
        assert (await create_lobby(client, host, minimum_bid=invalid_minimum)).status_code == 422
    assert (await create_lobby(client, host, words=[])).status_code == 422
    assert (await create_lobby(client, host, words=["word"])).status_code == 422
    assert (await create_lobby(client, host, words=["А" * 17])).status_code == 400
    assert (await client.post("/api/lobbies/12/join", headers=host)).status_code == 400
    assert (await client.post("/api/lobbies/000000/join", headers=host)).status_code == 404
    created = await create_lobby(client, host, words=[" ёж ", "ЕЖ", "КОТ"])
    assert created.status_code == 201
    assert created.json()["wordCount"] == 2


async def start_auction(client, players=None, **options):
    host, player = players or await asyncio.gather(guest(client, "Лис"), guest(client, "Кот"))
    created = await create_lobby(client, host, **options)
    created.raise_for_status()
    url = f"/api/lobbies/{created.json()['code']}"
    (await client.post(f"{url}/join", headers=player)).raise_for_status()
    for response in await asyncio.gather(ready(client, url, host), ready(client, url, player)):
        response.raise_for_status()
    started = await client.post(f"{url}/start", headers=host)
    started.raise_for_status()
    return url, host, player, started.json()


async def bid(client, url, headers, lot_id, amount):
    return await client.put(f"{url}/auction/bid", headers=headers, json={"lotId": lot_id, "amount": amount})


async def cancel_bid(client, url, headers, lot_id):
    return await client.delete(f"{url}/auction/bid/{lot_id}", headers=headers)


async def submit(client, url, headers, words, round_number=1):
    return await client.post(f"{url}/words", headers=headers, json={"roundNumber": round_number, "words": words})


def expire_stage(room):
    lobbies.rooms[room["code"]].round.phase_ends_at = lobbies.server_now()


async def advance_auction(client, url, headers, room):
    expire_stage(room)
    assert await advance_due_rooms()
    return (await client.get(url, headers=headers)).raise_for_status().json()


async def finish_auction(client, url, headers, room):
    while room["status"] == "AUCTION":
        room = await advance_auction(client, url, headers, room)
    return room


async def test_auction_keeps_bids_private_and_charges_winner_once(client):
    url, host, player, room = await start_auction(client, auction_group_seconds=27)
    lots = room["auction"]["lots"]
    lot, second = lots[:2]
    assert lot["number"] == 1 and lot["myBid"] is None
    assert len(lots) == LOTS_PER_GROUP and all(not item["closed"] for item in lots)
    assert room["auction"]["lotCount"] == 16 and room["settings"]["auctionGroupSeconds"] == 27
    outsider = await guest(client, "Ёж")
    assert (await bid(client, url, outsider, lot["id"], 50)).status_code == 403
    assert (await cancel_bid(client, url, outsider, lot["id"])).status_code == 403
    assert (await bid(client, url, host, lot["id"], 101)).status_code == 400
    assert (await bid(client, url, host, lot["id"], 0)).status_code == 422

    for amount in (35, 30):
        saved = await bid(client, url, host, lot["id"], amount)
        saved.raise_for_status()
        assert saved.json()["auction"]["lots"][0]["myBid"] == amount
    held = (await bid(client, url, host, second["id"], 70)).raise_for_status().json()["auction"]
    assert (held["availableCoins"], held["reservedCoins"]) == (0, 100)
    assert (await bid(client, url, host, lot["id"], 31)).status_code == 400
    released = (await cancel_bid(client, url, host, second["id"])).raise_for_status().json()["auction"]
    assert (released["availableCoins"], released["reservedCoins"]) == (70, 30)
    assert released["lots"][1]["myBid"] is None

    (await bid(client, url, host, second["id"], 50)).raise_for_status()
    (await cancel_bid(client, url, player, second["id"])).raise_for_status()
    current = (await client.get(url, headers=player)).json()
    assert all(item["myBid"] is None for item in current["auction"]["lots"])
    saved = (await bid(client, url, player, lot["id"], 40)).raise_for_status().json()
    assert saved["auction"]["lots"][0]["myBid"] == 40
    assert saved["auction"]["closedLots"] == []
    assert [entry["balance"] for entry in saved["players"]] == [100, 100]

    expire_stage(room)
    workers = await asyncio.gather(advance_due_rooms(), advance_due_rooms(), advance_due_rooms())
    assert sorted(workers) == [0, 0, 1]
    assert (await bid(client, url, host, lot["id"], 99)).status_code == 409
    assert (await cancel_bid(client, url, host, second["id"])).status_code == 409

    next_room = (await client.get(url, headers=host)).raise_for_status().json()
    for first in (5, 9, 13):
        assert next_room["status"] == "AUCTION"
        auction = next_room["auction"]
        active = [item["number"] for item in auction["lots"] if not item["closed"]]
        assert active == list(range(first, first + LOTS_PER_GROUP))
        assert len(auction["closedLots"]) == first - 1
        assert auction["availableCoins"] == 50 and auction["reservedCoins"] == 0
        remaining = datetime.fromisoformat(auction["endsAt"]) - datetime.fromisoformat(auction["serverTime"])
        assert 25 < remaining.total_seconds() <= 27
        next_room = await advance_auction(client, url, host, next_room)
    assert next_room["status"] == "BUILDING"

    for headers, letters in ((host, [second["letter"]]), (player, [lot["letter"]])):
        current = (await client.get(url, headers=headers)).json()
        assert current["status"] == "BUILDING" and current["auction"] is None
        result = current["building"]
        assert len(result["closedLots"]) == 16
        assert result["closedLots"][0]["winningAmount"] == 40 and result["closedLots"][0]["winnerNick"] == "Кот"
        assert result["closedLots"][1]["winningAmount"] == 50 and result["closedLots"][1]["winnerNick"] == "Лис"
        assert result["letters"] == letters
        assert [entry["balance"] for entry in current["players"]] == [50, 60]


async def test_simultaneous_bids_cannot_exceed_shared_balance(client):
    url, host, _, room = await start_auction(client)
    first, second = room["auction"]["lots"][:2]
    results = await asyncio.gather(
        bid(client, url, host, first["id"], 60),
        bid(client, url, host, second["id"], 60),
    )
    assert sorted(result.status_code for result in results) == [200, 400]
    room = (await client.get(url, headers=host)).raise_for_status().json()
    assert room["auction"]["reservedCoins"] == 60
    assert room["auction"]["availableCoins"] == 40


async def test_rare_letter_minimum_is_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 2)
    url, host, _, room = await start_auction(client, minimum_bid=8, words=["ЩА"])
    common, rare = sorted(room["auction"]["lots"], key=lambda lot: lot["letter"])
    assert (rare["letter"], rare["minBid"], common["minBid"]) == ("Щ", 16, 8)
    assert (await bid(client, url, host, rare["id"], 15)).status_code == 400
    assert (await bid(client, url, host, rare["id"], 16)).status_code == 200
    assert (await bid(client, url, host, common["id"], 7)).status_code == 400
    assert (await bid(client, url, host, common["id"], 8)).status_code == 200


async def test_tied_bids_use_turn_order_and_late_bid_is_rejected(client):
    url, host, player, room = await start_auction(client)
    lot = room["auction"]["lots"][0]
    for headers in (player, host):
        (await bid(client, url, headers, lot["id"], 20)).raise_for_status()

    expire_stage(room)
    assert (await bid(client, url, player, lot["id"], 21)).status_code == 409
    current = (await client.get(url, headers=host)).json()
    assert current["auction"]["closedLots"][0]["winnerNick"] == "Лис"
    assert current["auction"]["closedLots"][0]["winningAmount"] == 20
    assert [entry["balance"] for entry in current["players"]] == [80, 100]


async def test_reconnecting_reads_current_group_and_own_bid(client):
    url, host, player, room = await start_auction(client)
    first = room["auction"]["lots"][0]
    (await bid(client, url, host, first["id"], 10)).raise_for_status()
    second_group = await advance_auction(client, url, host, room)
    next_lot = second_group["auction"]["lots"][4]
    (await bid(client, url, host, next_lot["id"], 10)).raise_for_status()
    host_room, guest_room = [
        response.raise_for_status().json()
        for response in await asyncio.gather(client.get(url, headers=host), client.get(url, headers=player))
    ]
    assert host_room["id"] == guest_room["id"] == room["id"]
    assert [lot["number"] for lot in host_room["auction"]["lots"] if not lot["closed"]] == [5, 6, 7, 8]
    assert host_room["auction"]["lots"][4]["myBid"] == 10
    assert guest_room["auction"]["lots"][4]["myBid"] is None
    assert host_room["auction"]["closedLots"][0]["winnerPlayerId"] == room["myPlayerId"]


async def test_round_scores_unique_word_unused_letter_and_final_balance(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 4)
    url, host, player, room = await start_auction(client, words=["КОТ", "КО"], rounds=2)
    for lot, amount in zip(room["auction"]["lots"], (5, 5, 5, 6), strict=True):
        (await bid(client, url, host, lot["id"], amount)).raise_for_status()
    expire_stage(room)
    assert await advance_due_rooms()
    room = (await client.get(url, headers=host)).json()
    assert room["status"] == "BUILDING"
    assert set("КОТ") <= set(room["building"]["letters"])
    assert len(room["building"]["closedLots"]) == 4
    assert (await submit(client, url, host, ["ЗАМОК"])).status_code == 400
    assert (await submit(client, url, host, ["КОТ", "КО"])).status_code == 400
    assert (await submit(client, url, host, ["КОТ", "кот"])).status_code == 400
    saved = await submit(client, url, host, [" кот "])
    assert saved.json()["building"]["submittedWords"] == ["КОТ"]
    other = (await client.get(url, headers=player)).json()
    assert other["building"]["submittedWords"] is None
    assert (await submit(client, url, host, [])).status_code == 409

    room = (await submit(client, url, player, [])).json()
    assert room["status"] == "ROUND_RESULTS"
    assert room["results"]["reportId"] is None
    score = room["results"]["players"][0]
    assert score["words"] == [{"word": "КОТ", "points": 18, "unique": True}]
    assert (score["firstBonus"], score["letterPenalty"], score["roundPoints"], score["totalPoints"]) == (10, 2, 26, 26)
    assert (await client.post(f"{url}/round/next", headers=player, json={"roundNumber": 1})).status_code == 403
    expire_stage(room)
    assert await advance_due_rooms()
    room = (await client.get(url, headers=host)).json()
    assert room["currentRound"] == 2 and room["auction"]["closedLots"] == []
    assert [entry["balance"] for entry in room["players"]] == [79, 100]
    assert (await client.post(f"{url}/round/next", headers=host, json={"roundNumber": 1})).status_code == 409

    expire_stage(room)
    assert await advance_due_rooms()
    room = (await client.get(url, headers=host)).json()
    expire_stage(room)
    assert (await submit(client, url, host, [], round_number=2)).status_code == 409
    room = (await client.get(url, headers=host)).json()
    assert room["status"] == "FINISHED"
    assert room["results"]["winnerIds"] == [room["myPlayerId"]]
    assert [entry["totalPoints"] for entry in room["results"]["players"]] == [65.5, 50]
    host_id, player_id = (str(entry["id"]) for entry in room["players"])
    assert room["results"]["roundScores"] == [
        {"number": 1, "points": {host_id: 26, player_id: 0}},
        {"number": 2, "points": {host_id: 0, player_id: 0}},
    ]
    assert not await advance_due_rooms()
    report_id = room["results"]["reportId"]
    report_url = f"/api/match-reports/{report_id}"
    report = (await client.get(report_url, headers=host)).raise_for_status()
    assert report.headers["content-type"].startswith("text/plain")
    assert "Раунд 1" in report.text and "КОТ (+18)" in report.text and "Раунд 2" in report.text
    assert "65.5 очков" in report.text
    assert (settings.match_reports_dir / f"{report_id}.txt").read_bytes() == report.content
    (await client.delete(f"{url}/players/me", headers=host)).raise_for_status()
    assert (await create_lobby(client, host)).status_code == 201
    assert (await client.get(url, headers=player)).raise_for_status().json()["results"] == room["results"]


async def test_shared_word_has_base_score_and_only_first_player_gets_bonus(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 6)
    url, host, player, room = await start_auction(client, words=["КОТ"])
    host_letters = set()
    while room["status"] == "AUCTION":
        for lot in room["auction"]["lots"]:
            if not lot["closed"]:
                bidder = player if lot["letter"] in host_letters else host
                host_letters.add(lot["letter"])
                (await bid(client, url, bidder, lot["id"], 5)).raise_for_status()
        room = await advance_auction(client, url, host, room)

    (await submit(client, url, player, ["КОТ"])).raise_for_status()
    room = (await submit(client, url, host, ["КОТ"])).json()
    scores = room["results"]["players"]
    assert [entry["nick"] for entry in scores] == ["Кот", "Лис"]
    assert [entry["roundPoints"] for entry in scores] == [19, 9]
    assert all(entry["words"] == [{"word": "КОТ", "points": 9, "unique": False}] for entry in scores)
    room = (await client.post(f"{url}/round/next", headers=host, json={"roundNumber": 1})).json()
    assert room["currentRound"] == 2 and room["auction"]["lots"][0]["number"] == 1


async def test_lots_are_shuffled_with_a_complete_word(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 4)
    monkeypatch.setattr(lobby_rounds.random, "shuffle", list.reverse)
    _, _, _, room = await start_auction(client, words=["КРУГ"])
    assert [lot["letter"] for lot in room["auction"]["lots"]] == list("ГУРК")


async def test_default_letters_fit_four_distinct_words_and_vary(monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 16)
    sequences = set()
    for seed in range(12):
        monkeypatch.setattr(lobby_rounds, "random", Random(seed))
        letters = lobby_rounds.round_letters(list(DEFAULT_WORDS), 4)
        sequences.add(tuple(letters))
        assert len(letters) == 16
        supply = Counter(letters)
        possible = [word for word in DEFAULT_WORDS if not Counter(word) - supply]
        assert any(not Counter("".join(words)) - supply for words in combinations(possible, 4))
    assert len(sequences) == 12


async def test_report_available_only_to_participants_after_room_expires(client, monkeypatch):
    host = await account(client, "alice")
    player, outsider = await asyncio.gather(guest(client, "Лис"), guest(client, "Лис"))
    url, room = await finish_match(client, monkeypatch, host, player)
    result = (await client.get(url, headers=host)).raise_for_status().json()
    report_id = result["results"]["reportId"]
    lobbies.rooms[room["code"]].finished_at -= timedelta(seconds=settings.game_summary_seconds + 1)
    assert await advance_due_rooms() == 1
    assert (await client.get(url, headers=host)).status_code == 404
    report_url = f"/api/match-reports/{report_id}"

    for participant in (host, player):
        history = (await client.get("/api/match-reports", headers=participant)).raise_for_status().json()
        assert [report["id"] for report in history["reports"]] == [report_id]
        text = (await client.get(report_url, headers=participant)).raise_for_status().text
        assert "Аукцион слов" in text and "Лис" in text
    assert (await client.get("/api/match-reports", headers=outsider)).json()["reports"] == []
    assert (await client.get(report_url, headers=outsider)).status_code == 404
    assert (await client.get(report_url)).status_code == 401


async def test_report_write_failure_retries_without_duplicate_statistics(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 4)
    host, player = await asyncio.gather(account(client, "alice"), guest(client, "Лис"))
    url, _, _, room = await start_auction(client, players=(host, player), rounds=1)
    await finish_auction(client, url, host, room)
    original_write = match_reports.write_report

    def fail_write(*args):
        raise OSError("test disk outage")

    monkeypatch.setattr(match_reports, "write_report", fail_write)
    (await submit(client, url, host, [])).raise_for_status()
    assert (await submit(client, url, player, [])).raise_for_status().json()["status"] == "BUILDING"
    assert (await client.get("/api/match-reports", headers=host)).json()["reports"] == []
    assert (await client.get("/api/profile", headers=host)).json()["gamesPlayed"] == 0

    monkeypatch.setattr(match_reports, "write_report", original_write)
    lobbies.rooms[room["code"]].round.stats_retry_at = lobbies.server_now()
    assert await advance_due_rooms() == 1
    assert (await client.get("/api/profile", headers=host)).json()["gamesPlayed"] == 1
    assert len(list(settings.match_reports_dir.glob("*.txt"))) == 1


async def test_profile_counts_tie_once_after_room_expires(client, monkeypatch):
    monkeypatch.setattr(settings, "game_letters_per_auction", 4)
    host, player = await asyncio.gather(account(client, "alice"), account(client, "bob"))
    url, _, _, room = await start_auction(client, players=(host, player), words=["КОТ"], rounds=1)
    first, second = room["auction"]["lots"][:2]
    (await bid(client, url, host, first["id"], 5)).raise_for_status()
    (await bid(client, url, player, second["id"], 5)).raise_for_status()
    await finish_auction(client, url, host, room)

    original = lobby_rounds.record_match
    attempts = 0

    async def fail_once(*args):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise SQLAlchemyError("test database outage")
        await original(*args)

    monkeypatch.setattr(lobby_rounds, "record_match", fail_once)
    for response in await asyncio.gather(submit(client, url, host, []), submit(client, url, player, [])):
        assert response.raise_for_status().json()["status"] == "BUILDING"
    memory_room = lobbies.rooms[room["code"]]
    memory_room.round.stats_retry_at = lobbies.server_now()
    assert await advance_due_rooms() == 1
    assert attempts == 2
    result = (await client.get(url, headers=host)).raise_for_status().json()
    assert result["status"] == "FINISHED"
    assert len(result["results"]["winnerIds"]) == 2

    stats_scores = {member.account_id: 999 for member in memory_room.players}
    await record_match(memory_room.match_id, stats_scores, set(stats_scores))
    memory_room.finished_at -= timedelta(seconds=settings.game_summary_seconds + 1)
    assert await advance_due_rooms() == 1
    assert (await client.get(url, headers=host)).status_code == 404
    for headers in (host, player):
        profile = (await client.get("/api/profile", headers=headers)).raise_for_status().json()
        assert (profile["gamesPlayed"], profile["gamesWon"], profile["bestScore"]) == (1, 1, 45.5)


async def test_abandoned_room_expires_and_frees_membership(client):
    host = await account(client, "alice")
    player = await guest(client, "Кот")
    url, _, _, room = await start_auction(client, players=(host, player))
    lobbies.rooms[room["code"]].last_seen_at -= timedelta(seconds=settings.game_idle_seconds + 1)
    assert await advance_due_rooms() == 1
    assert (await client.get(url, headers=host)).status_code == 404
    assert (await create_lobby(client, host)).status_code == 201
    assert (await client.get("/api/profile", headers=host)).json()["gamesPlayed"] == 0


async def finish_match(client, monkeypatch, *players):
    monkeypatch.setattr(settings, "game_letters_per_auction", 4)
    host = players[0]
    room = (await create_lobby(client, host, max_players=len(players), rounds=1)).raise_for_status().json()
    url = f"/api/lobbies/{room['code']}"
    for player in players[1:]:
        (await client.post(f"{url}/join", headers=player)).raise_for_status()
    for player in players:
        (await ready(client, url, player)).raise_for_status()
    started = (await client.post(f"{url}/start", headers=host)).raise_for_status().json()
    await finish_auction(client, url, host, started)
    for player in players:
        final = (await submit(client, url, player, [])).raise_for_status().json()
    assert final["status"] == "FINISHED"
    return url, room


async def test_rematch_transfers_players_who_accept_before_and_after_creation(client, monkeypatch):
    host, early, late = await asyncio.gather(
        guest(client, "Лис"), guest(client, "Кот"), guest(client, "Ёж")
    )
    url, room = await finish_match(client, monkeypatch, host, early, late)
    final = (await client.get(url, headers=host)).json()["rematch"]
    assert datetime.fromisoformat(final["expiresAt"]) - datetime.fromisoformat(final["serverTime"]) <= timedelta(seconds=30)
    waiting = (await client.post(f"{url}/rematch", headers=early)).raise_for_status().json()["rematch"]
    assert waiting["waiting"] and not waiting["canClaim"]
    assert waiting["leaderId"] == room["creatorId"]
    assert datetime.fromisoformat(waiting["waitingEndsAt"]) - datetime.fromisoformat(waiting["serverTime"]) <= timedelta(seconds=30)
    assert [player["status"] for player in waiting["players"]] == ["pending", "accepted", "pending"]

    leader = (await client.post(f"{url}/rematch", headers=host)).raise_for_status().json()["rematch"]
    assert leader["canCreate"]
    created = await client.post(f"{url}/rematch/lobby", headers=host, json={"settings": room["settings"]})
    assert created.status_code == 201
    next_code = created.json()["code"]
    assert next_code != room["code"]
    assert (await client.get(url, headers=early)).json()["rematch"]["destinationCode"] == next_code
    assert (await client.get(url, headers=late)).json()["rematch"]["destinationCode"] is None
    late_reply = (await client.post(f"{url}/rematch", headers=late)).raise_for_status().json()
    assert late_reply["rematch"]["destinationCode"] == next_code
    (await client.delete(f"{url}/players/me", headers=early)).raise_for_status()
    lobbies.rooms[room["code"]].finished_at -= timedelta(seconds=settings.game_summary_seconds + 1)
    assert await advance_due_rooms() == 1
    assert (await create_lobby(client, early)).status_code == 409
    new_room = (await client.get(f"/api/lobbies/{next_code}", headers=late)).raise_for_status().json()
    assert [player["nick"] for player in new_room["players"]] == ["Лис", "Кот", "Ёж"]


async def test_rematch_cancellation_and_timeout_allow_another_player_to_lead(client, monkeypatch):
    host, first, second = await asyncio.gather(
        guest(client, "Лис"), guest(client, "Кот"), guest(client, "Ёж")
    )
    url, room = await finish_match(client, monkeypatch, host, first, second)
    for player in (host, first):
        (await client.post(f"{url}/rematch", headers=player)).raise_for_status()
    cancelled = (await client.delete(f"{url}/rematch", headers=host)).raise_for_status().json()["rematch"]
    assert [player["status"] for player in cancelled["players"]] == ["declined", "accepted", "pending"]
    assert (await client.get(url, headers=first)).json()["rematch"]["canClaim"]
    (await client.post(f"{url}/rematch", headers=second)).raise_for_status()
    claimed = (await client.post(f"{url}/rematch/lead", headers=first)).raise_for_status().json()
    assert claimed["rematch"]["leaderId"] == claimed["myPlayerId"]
    assert claimed["rematch"]["canCreate"]
    assert (await client.post(f"{url}/rematch/lead", headers=second)).status_code == 409

    rematch = lobbies.rooms[room["code"]].rematch
    rematch.expires_at = rematch.waiting_ends_at = lobbies.server_now()
    assert (await client.post(f"{url}/rematch", headers=host)).status_code == 409
    claimed = (await client.post(f"{url}/rematch/lead", headers=second)).raise_for_status().json()
    assert claimed["rematch"]["canCreate"]
    assert [player["status"] for player in claimed["rematch"]["players"]] == ["declined", "accepted", "accepted"]
    next_room = (await client.post(
        f"{url}/rematch/lobby", headers=second, json={"settings": room["settings"]},
    )).raise_for_status().json()
    assert [player["nick"] for player in next_room["players"]] == ["Ёж", "Кот"]
    assert (await client.get(url, headers=first)).json()["rematch"]["destinationCode"] == next_room["code"]
    assert (await client.get(url, headers=host)).json()["rematch"]["destinationCode"] is None


async def test_profile_photo_is_saved_and_visible_to_other_players(client):
    host = await account(client, "alice")
    player, outsider = await asyncio.gather(guest(client, "Кот"), guest(client, "Ёж"))
    room = (await create_lobby(client, host)).raise_for_status().json()
    url = f"/api/lobbies/{room['code']}"
    joined = (await client.post(f"{url}/join", headers=player)).raise_for_status().json()
    image = BytesIO()
    Image.new("RGB", (380, 250), "green").save(image, format="PNG")

    assert (await client.put("/api/avatars/me", headers=player, content=image.getvalue())).status_code == 401
    assert (await client.put("/api/avatars/me", headers=host, content=b"not an image")).status_code == 400
    uploaded = (await client.put("/api/avatars/me", headers=host, content=image.getvalue())).raise_for_status()
    avatar_url = uploaded.json()["avatarUrl"]
    stored = (await client.get(avatar_url)).raise_for_status()
    assert stored.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(stored.content)) as avatar:
        assert avatar.size == (192, 192)
    assert (await client.get("/api/profile", headers=host)).json()["avatarUrl"] == avatar_url
    assert (await client.get(url, headers=player)).json()["players"][0]["avatarUrl"] == avatar_url
    public_url = f"{url}/players/{room['creatorId']}/profile"
    public_profile = (await client.get(public_url, headers=player)).raise_for_status().json()
    assert public_profile["username"] == "alice"
    assert public_profile["avatarUrl"] == avatar_url and "email" not in public_profile
    assert (await client.get(public_url, headers=outsider)).status_code == 403
    guest_profile = (await client.get(f"{url}/players/{joined['myPlayerId']}/profile", headers=host)).json()
    assert guest_profile["guest"] and guest_profile["avatarUrl"] is None
    (await client.delete(f"{url}/players/me", headers=host)).raise_for_status()
    assert (await create_lobby(client, host)).json()["players"][0]["avatarUrl"] == avatar_url
