import secrets
from string import digits

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from app.models import PasswordResetCode


token_generator = PasswordResetTokenGenerator()


def build_password_setup_link(user, request=None):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = token_generator.make_token(user)

    if request is not None:
        base_url = request.build_absolute_uri(reverse("set-password-page"))
    else:
        base_url = settings.PASSWORD_SETUP_URL_BASE.rstrip("/")

    return f"{base_url}?uid={uid}&token={token}", uid, token


def send_password_setup_email(user, request=None):
    setup_link, _, _ = build_password_setup_link(user, request=request)
    subject = "Set your HRMS password"
    message = (
        f"Hello {user.username},\n\n"
        "Your HRMS account has been created.\n"
        "Use the link below to set your password and activate your login:\n\n"
        f"{setup_link}\n\n"
        "If you were not expecting this email, please ignore it."
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )

    return setup_link


def create_password_reset_code(user):
    PasswordResetCode.objects.filter(user=user, used_at__isnull=True).delete()
    code = "".join(secrets.choice(digits) for _ in range(6))
    expires_at = timezone.now() + timezone.timedelta(
        minutes=settings.PASSWORD_RESET_CODE_EXPIRY_MINUTES
    )
    return PasswordResetCode.objects.create(
        user=user,
        code=code,
        expires_at=expires_at,
    )


def send_password_reset_code_email(user):
    reset_code = create_password_reset_code(user)
    subject = "Your HRMS password reset code"
    message = (
        f"Hello {user.username},\n\n"
        "We received a request to reset your HRMS password.\n"
        f"Your verification code is: {reset_code.code}\n\n"
        f"This code will expire in {settings.PASSWORD_RESET_CODE_EXPIRY_MINUTES} minutes.\n"
        "If you did not request a password reset, please ignore this email."
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )

    return reset_code
