import { useRef, useState } from "react";
import { uploadProfilePhoto } from "../services/account.js";
import PlayerAvatar from "./PlayerAvatar.jsx";

export default function ProfilePhoto({ profile, user }) {
  const [updated, setUpdated] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const dialog = useRef(null);
  const input = useRef(null);
  const avatarUrl = updated ?? profile.avatarUrl;

  function choosePhoto() {
    if (user.guest) dialog.current.showModal();
    else input.current.click();
  }

  async function upload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    if (file.size > 5 * 1024 * 1024) {
      setError("Фото должно быть не больше 5 МБ");
      return;
    }
    setUploading(true);
    try {
      const result = await uploadProfilePhoto(user.token, file);
      setUpdated(result.avatarUrl);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="profile-photo">
      <PlayerAvatar url={avatarUrl} />
      <div>
        <button className="btn" type="button" onClick={choosePhoto} disabled={uploading}>
          {uploading ? "Загрузка…" : avatarUrl ? "Изменить фото" : "Установить фото"}
        </button>
        {error && <p className="form-error" role="alert">{error}</p>}
      </div>
      {user.guest
        ? <dialog className="card profile-photo-dialog" ref={dialog} aria-labelledby="photo-dialog-title">
          <h2 id="photo-dialog-title">Фото профиля</h2>
          <p>Чтобы установить фото профиля, нужно зарегистрироваться</p>
          <form method="dialog"><button className="btn btn-primary" type="submit">Понятно</button></form>
        </dialog>
        : <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={upload} />}
    </div>
  );
}
