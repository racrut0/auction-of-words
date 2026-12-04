import { useEffect, useState } from "react";
import { lobbyService } from "../../services/lobbies.js";
import PlayerAvatar from "../PlayerAvatar.jsx";
import ProfileStatistics from "../ProfileStatistics.jsx";

export default function PlayerProfilePage({ code, playerId, token, onBack }) {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const request = new AbortController();
    lobbyService.playerProfile(code, playerId, token, request.signal).then((data) => {
      if (!request.signal.aborted) setProfile(data);
    }).catch((failure) => {
      if (!request.signal.aborted) setError(failure.message);
    });
    return () => request.abort();
  }, [code, playerId, token]);

  return (
    <section className="lobby-page profile-page" aria-labelledby="public-profile-title">
      <div className="page-heading"><h1 id="public-profile-title">Профиль игрока</h1></div>
      {profile ? <div className="profile-grid">
        <section className="panel public-profile-identity" aria-label="Данные игрока">
          <PlayerAvatar url={profile.avatarUrl} />
          <div><h2>{profile.username}</h2><p>{profile.guest ? "Гость" : "Аккаунт"}</p></div>
        </section>
        <ProfileStatistics profile={profile} />
      </div> : <p role={error ? "alert" : "status"}>{error || "Загрузка профиля…"}</p>}
      <div className="page-footer-actions">
        <button className="btn btn-soft" type="button" onClick={onBack}>Вернуться в партию</button>
      </div>
    </section>
  );
}
