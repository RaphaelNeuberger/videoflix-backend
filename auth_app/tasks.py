"""Background jobs that send the account e-mails."""

from email.message import MIMEPart

import django_rq
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .tokens import account_activation_token
from .utils import build_frontend_link, encode_user_id

LOGO_PATH = settings.BASE_DIR / "templates" / "emails" / "logo.png"
LOGO_CONTENT_ID = "videoflix_logo"


def attach_logo(message):
    """Attach the Videoflix logo as inline image for the HTML mail."""
    logo = MIMEPart()
    logo.set_content(
        LOGO_PATH.read_bytes(), maintype="image", subtype="png",
        disposition="inline", filename="logo.png",
        cid=f"<{LOGO_CONTENT_ID}>",
    )
    message.attach(logo)


def send_html_mail(subject, template_name, context, recipient):
    """Render a template and send it as HTML mail with text fallback."""
    context = {**context, "logo_cid": LOGO_CONTENT_ID}
    html_body = render_to_string(f"emails/{template_name}.html", context)
    text_body = render_to_string(f"emails/{template_name}.txt", context)
    message = EmailMultiAlternatives(
        subject, text_body, settings.DEFAULT_FROM_EMAIL, [recipient]
    )
    message.attach_alternative(html_body, "text/html")
    attach_logo(message)
    message.send()


def send_activation_email(user_id, uidb64, token):
    """Send the link that activates a newly registered account."""
    user = User.objects.get(pk=user_id)
    context = {
        "user_name": user.email,
        "link": build_frontend_link("activate.html", uidb64, token),
    }
    send_html_mail("Confirm your email", "activation", context, user.email)


def send_password_reset_email(user_id, uidb64, token):
    """Send the link that lets a user choose a new password."""
    user = User.objects.get(pk=user_id)
    context = {
        "link": build_frontend_link("confirm_password.html", uidb64, token),
    }
    send_html_mail(
        "Reset your Password", "password_reset", context, user.email
    )


def queue_activation_email(user):
    """Create the activation token and queue the mail; return the token."""
    token = account_activation_token.make_token(user)
    django_rq.enqueue(
        send_activation_email, user.pk, encode_user_id(user), token
    )
    return token


def queue_password_reset_email(user):
    """Create the reset token and queue the password reset mail."""
    token = default_token_generator.make_token(user)
    django_rq.enqueue(
        send_password_reset_email, user.pk, encode_user_id(user), token
    )
