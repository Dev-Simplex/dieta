"""Envio de e-mail por SMTP com STARTTLS (stdlib). Sem SMTP configurado, só avisa no log."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from ..config import get_settings

log = logging.getLogger("dieta.mail")


def smtp_configured() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def _send_sync(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    nome, endereco = parseaddr(s.smtp_from)
    msg["From"] = formataddr((nome, endereco)) if nome else endereco
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    ctx = ssl.create_default_context()
    if s.smtp_port == 465:
        with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=20, context=ctx) as smtp:
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        smtp.starttls(context=ctx)
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


async def send_mail(to: str, subject: str, body: str) -> bool:
    """Devolve True se o servidor aceitou. Nunca levanta: falha de e-mail não derruba a rota."""
    if not smtp_configured():
        log.warning("SMTP não configurado: e-mail '%s' não foi enviado", subject)
        return False
    try:
        await asyncio.to_thread(_send_sync, to, subject, body)
    except Exception as exc:  # noqa: BLE001 - qualquer falha de rede/SMTP vira aviso no log
        log.error("SMTP recusou o e-mail '%s': %s", subject, type(exc).__name__)
        return False
    log.info("e-mail '%s' aceito pelo SMTP", subject)
    return True


def reset_email(name: str, link: str) -> tuple[str, str]:
    primeiro = (name.split() or [""])[0]
    corpo = (
        f"Olá{', ' + primeiro if primeiro else ''}!\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta no Dieta. "
        "Abra o link abaixo em até 30 minutos:\n\n"
        f"{link}\n\n"
        "Se não foi você, ignore este e-mail: a sua senha continua a mesma.\n\n"
        "Dieta\n"
    )
    return "Redefinir a senha do Dieta", corpo
