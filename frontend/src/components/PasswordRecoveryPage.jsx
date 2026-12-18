import { useState } from "react";
import Field from "./Field.jsx";
import useAuthSubmit from "../hooks/useAuthSubmit.js";
import { forgotPassword, resetPassword } from "../services/account.js";
import { validateEmail, validatePassword } from "../validation.js";

export default function PasswordRecoveryPage({ token = null, initialEmail = "", onBack, backLabel = "Вернуться ко входу" }) {
  const resetting = token !== null;
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [message, setMessage] = useState("");
  const { submit, pending, error, setError } = useAuthSubmit(
    resetting ? resetPassword : forgotPassword,
    (result) => setMessage(result.message),
  );

  function submitForm(event) {
    event.preventDefault();
    const validationError = resetting
      ? validatePassword(password) || (password !== repeat ? "Пароли не совпадают" : null)
      : validateEmail(email);
    if (validationError) {
      setError(validationError);
      return;
    }
    void submit(resetting ? { token, password } : { email: email.trim() });
  }

  return (
    <section className="card password-recovery">
      <h1>{resetting ? "Новый пароль" : "Восстановление пароля"}</h1>
      {message ? (
        <div className="recovery-result">
          <p role="status">{message}</p>
          <button className="btn btn-primary" type="button" onClick={onBack}>{backLabel}</button>
        </div>
      ) : (
        <>
          {error && <p className="error" role="alert">{error}</p>}
          <form onSubmit={submitForm} noValidate aria-busy={pending}>
            {resetting ? (
              <>
                <Field label="Новый пароль" id="reset-pass" type="password" autoComplete="new-password"
                  value={password} onChange={(event) => setPassword(event.target.value)} disabled={pending} autoFocus />
                <Field label="Повтор пароля" id="reset-repeat" type="password" autoComplete="new-password"
                  value={repeat} onChange={(event) => setRepeat(event.target.value)} disabled={pending} />
              </>
            ) : (
              <>
                <p className="hint">Укажите e-mail, привязанный к аккаунту</p>
                <Field label="E-mail" id="recovery-email" type="email" autoComplete="email" maxLength={128}
                  value={email} onChange={(event) => setEmail(event.target.value)} disabled={pending} autoFocus />
              </>
            )}
            <button className="btn btn-primary" type="submit" disabled={pending}>
              {pending ? "Подождите…" : resetting ? "Изменить пароль" : "Отправить ссылку"}
            </button>
          </form>
          <p className="foot">
            <button className="link" type="button" onClick={onBack}>{backLabel}</button>
          </p>
        </>
      )}
    </section>
  );
}
