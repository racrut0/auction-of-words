import { useState } from "react";
import profileIcon from "../assets/profile-icon.webp";

export default function PlayerAvatar({ url }) {
  const [unavailable, setUnavailable] = useState(null);
  const hasPhoto = url && url !== unavailable;
  return <img className={`player-avatar${hasPhoto ? " has-photo" : ""}`} src={hasPhoto ? url : profileIcon}
    alt="" onError={() => setUnavailable(url)} />;
}
