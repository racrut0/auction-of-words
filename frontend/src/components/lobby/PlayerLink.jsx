import PlayerAvatar from "../PlayerAvatar.jsx";

export default function PlayerLink({ code, playerId, nick, avatarUrl }) {
  return <a className="player-link" href={`#lobby/${code}/player/${playerId}`}>
    <PlayerAvatar url={avatarUrl} />
    <span>{nick}</span>
  </a>;
}
