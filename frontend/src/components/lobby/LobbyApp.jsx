import { useEffect, useState } from "react";
import useLobbies from "../../hooks/useLobbies.js";
import { lobbyService } from "../../services/lobbies.js";
import ConnectionLostPage from "../ConnectionLostPage.jsx";
import LobbyPage from "./LobbyPage.jsx";
import CreateLobbyPage from "./CreateLobbyPage.jsx";
import LobbyRoomPage from "./LobbyRoomPage.jsx";
import PlayerProfilePage from "./PlayerProfilePage.jsx";
import RematchWaitingPage from "./RematchWaitingPage.jsx";

function readRoute() {
  if (window.location.hash === "#lobby/new") return { page: "create" };
  const player = window.location.hash.match(/^#lobby\/([A-Z0-9]{6})\/player\/([1-9]\d*)$/);
  if (player) return { page: "player", code: player[1], playerId: player[2] };
  const replay = window.location.hash.match(/^#lobby\/([A-Z0-9]{6})\/rematch(\/new)?$/);
  if (replay) return { page: replay[2] ? "rematch-create" : "rematch", code: replay[1] };
  const match = window.location.hash.match(/^#lobby\/([A-Z0-9]{6})$/);
  return match ? { page: "room", code: match[1] } : { page: "list" };
}

function openRoom(code) {
  window.location.hash = `lobby/${code}`;
}

export default function LobbyApp({ user, onSessionExpired }) {
  const [route, setRoute] = useState(readRoute);
  const query = useLobbies(user.token, route.code, route.page !== "create");
  const room = query.data;
  const destination = room?.rematch?.destinationCode;

  useEffect(() => {
    if (destination) openRoom(destination);
  }, [destination]);

  useEffect(() => {
    const update = () => { setRoute(readRoute()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  const back = () => { window.location.hash = "lobby"; };

  function openRematch(result) {
    if (result.rematch.destinationCode) openRoom(result.rematch.destinationCode);
    else window.location.hash = `lobby/${result.code}/rematch${result.rematch.canCreate ? "/new" : ""}`;
  }

  if (query.error?.status === 401) {
    return <section className="lobby-page">
      <div className="panel missing-lobby">
        <h1>Нужно войти снова</h1>
        <p role="alert">{query.error.message}</p>
        <button className="btn btn-primary" onClick={onSessionExpired}>Войти снова</button>
      </div>
    </section>;
  }

  if (route.page === "create") return <CreateLobbyPage user={user} onBack={back} onCreated={openRoom} />;
  if (route.code) {
    if (query.error && (!query.error.status || query.error.status >= 500)) {
      return <div className="auth-main connection-screen">
        <ConnectionLostPage error={query.error} retrying={query.retrying}
          onRetry={() => query.refresh()} onBack={back} />
      </div>;
    }
    if (destination) return <p className="auth-main" role="status">Подключаемся к новому лобби…</p>;
    if (route.page === "player") {
      return <PlayerProfilePage key={`${route.code}/${route.playerId}`} code={route.code} playerId={route.playerId}
        token={user.token} onBack={() => openRoom(route.code)} />;
    }
    if (route.page === "rematch-create" && room?.rematch?.canCreate) {
      return <CreateLobbyPage key={room.code} user={user} rematchRoom={room} onCreated={openRoom} onBack={async () => {
        query.refresh(await lobbyService.cancelRematch(room.code, user.token));
        openRoom(room.code);
      }} />;
    }
    if ((route.page === "rematch" || route.page === "rematch-create") && room?.rematch?.waiting) {
      return <RematchWaitingPage room={room} token={user.token} onUpdate={query.refresh}
        onCreate={() => { window.location.hash = `lobby/${room.code}/rematch/new`; }}
        onCancel={() => openRoom(room.code)} />;
    }
    return <LobbyRoomPage key={route.code} token={user.token} query={query} onBack={back} onRematch={openRematch} />;
  }
  return <LobbyPage token={user.token} query={query} onCreate={() => { window.location.hash = "lobby/new"; }} onOpen={openRoom} />;
}
