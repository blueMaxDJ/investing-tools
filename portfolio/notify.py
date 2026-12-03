"""Daily notification. Configure in config.yaml under `notify:`.

Nothing is sent unless configured. Supported (add when you're ready):

    notify:
      telegram:                       # message from your own bot
        bot_token_env: PORTFOLIO_TG_TOKEN   # name of the env var holding the token
        chat_id: "123456789"
      email:                          # e.g. Gmail with an app password
        smtp_host: smtp.gmail.com
        smtp_port: 587
        user: you@example.com
        password_env: PORTFOLIO_SMTP_PASSWORD
        to: you@example.com
        attach_dashboard: true

Secrets are read from environment variables (or a file named by *_file),
never stored in the repo.
"""
from __future__ import annotations

import os
from pathlib import Path


def _secret(cfg: dict, name: str) -> str | None:
    if cfg.get(f"{name}_file"):
        return Path(cfg[f"{name}_file"]).expanduser().read_text().strip()
    if cfg.get(f"{name}_env"):
        return os.environ.get(cfg[f"{name}_env"])
    return cfg.get(name)


def send(cfg: dict, text: str, dashboard: Path) -> None:
    if not cfg:
        return
    if "telegram" in cfg:
        _telegram(cfg["telegram"], text)
    if "email" in cfg:
        _email(cfg["email"], text, dashboard)


def _telegram(c: dict, text: str):
    import requests
    token = _secret(c, "bot_token")
    if not token:
        print("telegram: no bot token configured; skipped")
        return
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": c["chat_id"], "text": text}, timeout=20)
    print("telegram:", "sent" if r.ok else f"failed ({r.status_code})")


def _email(c: dict, text: str, dashboard: Path):
    import smtplib
    from email.message import EmailMessage
    pw = _secret(c, "password")
    if not pw:
        print("email: no password configured; skipped")
        return
    msg = EmailMessage()
    msg["Subject"] = text.splitlines()[0]
    msg["From"], msg["To"] = c["user"], c.get("to", c["user"])
    msg.set_content(text + "\n\nFull dashboard attached (open in a browser).")
    if c.get("attach_dashboard", True) and dashboard.exists():
        msg.add_attachment(dashboard.read_bytes(), maintype="text", subtype="html",
                           filename=dashboard.name)
    with smtplib.SMTP(c.get("smtp_host", "smtp.gmail.com"), int(c.get("smtp_port", 587)),
                      timeout=30) as s:
        s.starttls()
        s.login(c["user"], pw)
        s.send_message(msg)
    print("email: sent")
