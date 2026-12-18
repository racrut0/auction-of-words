import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings
from app.core.errors import ServiceError


logger = logging.getLogger(__name__)


def check_mail_settings() -> None:
    if not settings.smtp_host or not settings.smtp_from:
        raise ServiceError("Отправка писем пока не настроена", status_code=503)
    if settings.smtp_username and not settings.smtp_password.get_secret_value():
        raise ServiceError("Отправка писем пока не настроена", status_code=503)


def send_password_reset(email: str, token: str) -> None:
    reset_url = f"{str(settings.frontend_url).rstrip('/')}/#reset-password/{token}"
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    message["Subject"] = "Аукцион слов: восстановление пароля"
    message.set_content(
        "Чтобы сменить пароль, откройте ссылку:\n"
        f"{reset_url}\n\n"
        "Ссылка действует 15 минут. Если вы не запрашивали смену пароля, "
        "проигнорируйте это письмо."
    )

    try:
        if settings.smtp_security == "ssl":
            client = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=10,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)

        with client:
            if settings.smtp_security == "starttls":
                client.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            client.send_message(message)
    except (OSError, smtplib.SMTPException):
        logger.warning("Не удалось отправить письмо для восстановления пароля")
