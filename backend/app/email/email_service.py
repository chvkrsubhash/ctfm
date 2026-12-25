"""Emails, sent through Resend."""
import html
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_PAGE = """<!doctype html><html lang="en"><body style="margin:0;background:#f3f5f6;padding:32px 16px;font:16px/1.6 Arial,sans-serif;color:#101820">
<table role="presentation" width="100%" style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #d9dee2"><tr><td style="height:6px;background:#ffc800"></td></tr>
<tr><td style="padding:32px"><p style="margin:0 0 24px;font-weight:bold">{app}</p><h1 style="margin:0 0 16px;font-size:24px;line-height:1.25">{title}</h1>{body}{button}</td></tr></table></body></html>"""


async def send(to: str, subject: str, title: str, lines: list[str], button: tuple[str, str] | None = None) -> bool:
    """Every value is escaped here, so a player's name can never add a link or a picture to an email."""
    if not settings.email_enabled:
        logger.warning("No RESEND_API_KEY, so this email was not sent: %s", subject)
        return False
    body = "".join(f'<p style="margin:0 0 14px">{html.escape(line)}</p>' for line in lines)
    link = ""
    if button:
        text, url = html.escape(button[0]), html.escape(button[1], quote=True)
        link = (f'<p style="margin:24px 0"><a href="{url}" style="background:#101820;color:#ffffff;padding:13px 22px;'
                f'text-decoration:none;font-weight:bold;display:inline-block">{text}</a></p>'
                f'<p style="margin:0;font-size:13px;color:#56616b;word-break:break-all">{url}</p>')
    page = _PAGE.format(app=html.escape(settings.APP_NAME), title=html.escape(title), body=body, button=link)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            reply = await client.post(
                "https://api.resend.com/emails", headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json={"from": f"{settings.APP_NAME} <{settings.RESEND_FROM_EMAIL}>", "to": [to],
                      "subject": " ".join(subject.split()), "html": page})
        if reply.status_code >= 400:
            logger.error("Resend refused an email (%s): %s", reply.status_code, reply.text[:300])
        return reply.status_code < 400
    except httpx.HTTPError as e:
        logger.error("An email could not be sent: %s", type(e).__name__)
        return False


def page(path: str) -> str:
    return settings.FRONTEND_URL.rstrip("/") + path


async def verification(to: str, name: str, token: str) -> bool:
    return await send(to, f"Confirm your email for {settings.APP_NAME}", "Confirm your email",
                      [f"Hi {name},", "Press the button to confirm this is your address. The link works for 24 hours."],
                      ("Confirm email", page(f"/verify-email?token={token}")))


async def password_reset(to: str, name: str, token: str) -> bool:
    return await send(to, "Choose a new password", "Choose a new password",
                      [f"Hi {name},", "The link works once, for one hour. If you did not ask for it, ignore this email."],
                      ("Choose a password", page(f"/reset-password?token={token}")))


async def registered(to: str, name: str, event: str, slug: str, pending: bool) -> bool:
    line = "An organiser will look at your request soon." if pending else "Next, make a team or join one."
    return await send(to, f"{event}: {'request received' if pending else 'you are in'}", event, [f"Hi {name},", line],
                      ("Open the event", page(f"/events/{slug}")))


async def team_invitation(to: str, name: str, inviter: str, team: str, event: str, token: str) -> bool:
    return await send(to, f"Join {team} for {event}", f"{inviter} invited you to {team}",
                      [f"Hi {name},", f"They want you on their team for {event}. The invitation lasts two days."],
                      ("See the invitation", page(f"/teams/invite/{token}")))


async def certificate(to: str, name: str, event: str, rank: int, uid: str) -> bool:
    return await send(to, f"Your certificate for {event}", "Your certificate is ready",
                      [f"Hi {name},", f"Your team finished in place {rank}."],
                      ("Open certificate", page(f"/certificates/{uid}")))
