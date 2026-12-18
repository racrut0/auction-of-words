from fastapi import APIRouter, BackgroundTasks

from app.api.deps import DbSession
from app.core.security import create_guest_token
from app.schemas.auth import (
    AuthRequest,
    AuthResponse,
    ConfirmEmailRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    GuestRequest,
    GuestResponse,
    PasswordRecoveryResponse,
    ResetPasswordRequest,
)
from app.services import auth as auth_service
from app.services import mail

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
async def register(request: AuthRequest, session: DbSession) -> AuthResponse:
    return await auth_service.register(session, request)


@router.post("/login", response_model=AuthResponse)
async def login(request: AuthRequest, session: DbSession) -> AuthResponse:
    return await auth_service.login(session, request)


@router.post("/guest", response_model=GuestResponse)
async def guest(request: GuestRequest) -> GuestResponse:
    return GuestResponse(username=request.nick, token=create_guest_token(request.nick))


@router.post("/confirm-email", response_model=ForgotPasswordResponse)
async def confirm_email(
    request: ConfirmEmailRequest, session: DbSession
) -> ForgotPasswordResponse:
    return await auth_service.confirm_email(session, request.token)


@router.post("/resend-confirmation", response_model=ForgotPasswordResponse)
async def resend_confirmation(
    request: ForgotPasswordRequest, session: DbSession
) -> ForgotPasswordResponse:
    return await auth_service.resend_confirmation(session, request.email)


@router.post("/forgot-password", response_model=PasswordRecoveryResponse)
async def forgot_password(
    request: ForgotPasswordRequest, session: DbSession, background_tasks: BackgroundTasks
) -> PasswordRecoveryResponse:
    mail.check_mail_settings()
    delivery = await auth_service.forgot_password(session, request.email)
    if delivery is not None:
        background_tasks.add_task(mail.send_password_reset, *delivery)
    return PasswordRecoveryResponse(
        message="Если такой e-mail зарегистрирован, ссылка для смены пароля отправлена"
    )


@router.post("/reset-password", response_model=PasswordRecoveryResponse)
async def reset_password(
    request: ResetPasswordRequest, session: DbSession
) -> PasswordRecoveryResponse:
    return await auth_service.reset_password(session, request.token, request.password)
