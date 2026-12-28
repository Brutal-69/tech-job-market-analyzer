"""Opt-in email and Telegram alerts, configured via environment variables."""
import os
import smtplib
from email.message import EmailMessage
import requests


def send_telegram(message):
    token, chat = os.getenv("ALERT_TELEGRAM_BOT_TOKEN"), os.getenv("ALERT_TELEGRAM_CHAT_ID")
    if not token or not chat: return False
    response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": message}, timeout=15)
    response.raise_for_status(); return True


def send_email(subject, body):
    host, user, password = os.getenv("ALERT_SMTP_HOST"), os.getenv("ALERT_SMTP_USER"), os.getenv("ALERT_SMTP_PASSWORD")
    sender, target = os.getenv("ALERT_EMAIL_FROM"), os.getenv("ALERT_EMAIL_TO")
    if not all([host, user, password, sender, target]): return False
    msg = EmailMessage(); msg["Subject"] = subject; msg["From"] = sender; msg["To"] = target; msg.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("ALERT_SMTP_PORT", "587")), timeout=20) as smtp:
        smtp.starttls(); smtp.login(user, password); smtp.send_message(msg)
    return True


def notify_matches(records, skills, threshold=2):
    known = {s.lower() for s in skills}
    lines = []
    for job in records:
        matches = [s for s in job.get("skills", []) if s.lower() in known]
        if len(matches) >= threshold:
            lines.append(f"{job['title']} — {job['company']} ({job['location']})\n{job['url']}\nSkills: {', '.join(matches)}")
    if not lines: return 0
    body = "Matching jobs from Tech Job Market Analyzer:\n\n" + "\n\n".join(lines[:10])
    sent = send_telegram(body)
    sent = send_email(f"{len(lines)} matching tech job(s)", body) or sent
    return len(lines) if sent else 0
