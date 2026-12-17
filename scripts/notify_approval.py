#!/usr/bin/env python3
"""Email the review queue when a new UK NOW edition is published."""

import html
import json
import os
import pathlib
import smtplib
import ssl
import sys
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend" / "data"


def env(name, default=""):
    return os.environ.get(name, default).strip()


def parse_recipients(value):
    return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]


def new_videos(videos, run_id):
    if not isinstance(videos, list):
        return []
    if run_id and run_id != "local":
        matching = [
            video
            for video in videos
            if isinstance(video, dict) and str(video.get("id", "")).endswith(f"-{run_id}")
        ]
        if matching:
            return matching
    pending = [
        video
        for video in videos
        if isinstance(video, dict) and video.get("status") == "pending"
    ]
    return pending or [video for video in videos if isinstance(video, dict)]


def edition_date(videos):
    for video in videos:
        value = str(video.get("created_at") or "")
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return f"{when.day} {when.strftime('%B %Y')}"
        except ValueError:
            continue
    return datetime.now(timezone.utc).strftime("%d %B %Y").lstrip("0")


def format_label(video):
    return "Short" if video.get("format") == "vertical" else "Landscape"


def email_due(now=None, manual=False, dry_run=False, hours=None):
    scheduled = env("UKNOW_SCHEDULED_DISPATCH") == "1"
    if dry_run or (manual and not scheduled):
        return True
    now = now or datetime.now(timezone.utc)
    raw = hours if hours is not None else (env("APPROVAL_EMAIL_HOURS") or "6,18")
    if raw.strip() == "*":
        return True
    allowed = {int(item) for item in raw.split(",") if item.strip().isdigit()}
    edition_hour = env("UKNOW_EDITION_HOUR")
    target_hour = int(edition_hour) if scheduled and edition_hour.isdigit() else now.hour
    return not allowed or target_hour in allowed


def subject_for(videos):
    count = len(videos)
    label = "video" if count == 1 else "videos"
    return f"[UK NOW] New {label} published - {edition_date(videos)}"


def text_body(videos, dashboard_url, run_url):
    lines = [
        "A new UK NOW edition has been published to YouTube.",
        "",
    ]
    for index, video in enumerate(videos, 1):
        lines.extend(
            [
                f"{index}. {video.get('title') or 'UK NOW edition'}",
                f"   Format: {format_label(video)}",
                f"   Status: {video.get('status') or 'pending'}",
            ]
        )
        if video.get("media_url"):
            lines.append(f"   Watch / download: {video['media_url']}")
        if video.get("metadata_url"):
            lines.append(f"   Metadata: {video['metadata_url']}")
        lines.append("")
    if dashboard_url:
        lines.extend([f"Review or correct: {dashboard_url}", ""])
    if run_url:
        lines.extend([f"Production run: {run_url}", ""])
    lines.extend(
        [
            "Sign in with ADMIN_TOKEN, review the published edition and record a post-publish decision.",
            "Use the dashboard to re-upload if a correction is needed.",
            "",
            "This message was sent automatically by the UK NOW production workflow.",
        ]
    )
    return "\n".join(lines)


def html_body(videos, dashboard_url, run_url):
    cards = []
    for video in videos:
        media = html.escape(str(video.get("media_url") or ""), quote=True)
        metadata = html.escape(str(video.get("metadata_url") or ""), quote=True)
        title = html.escape(str(video.get("title") or "UK NOW edition"))
        links = []
        if media:
            links.append(
                f'<a href="{media}" style="color:#b42318;font-weight:700;text-decoration:none">Watch / download</a>'
            )
        if metadata:
            links.append(
                f'<a href="{metadata}" style="color:#475467;text-decoration:none">Metadata</a>'
            )
        cards.append(
            f"""
            <tr>
              <td style="padding:0 0 14px">
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e4e7ec;border-radius:10px;background:#ffffff">
                  <tr>
                    <td style="padding:18px 20px">
                      <div style="font-size:12px;letter-spacing:1.5px;text-transform:uppercase;color:#b42318;font-weight:700;margin-bottom:6px">
                        {html.escape(format_label(video))} · {html.escape(str(video.get("status") or "pending"))}
                      </div>
                      <div style="font-size:18px;line-height:1.35;color:#101828;font-weight:700;margin-bottom:12px">
                        {title}
                      </div>
                      <div style="font-size:14px;line-height:1.6;color:#475467">
                        {" &nbsp;·&nbsp; ".join(links)}
                      </div>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            """
        )
    action = ""
    if dashboard_url:
        action = f"""
        <table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 22px">
          <tr>
            <td style="border-radius:8px;background:#b42318">
              <a href="{html.escape(dashboard_url, quote=True)}" style="display:inline-block;padding:14px 22px;color:#ffffff;font-size:15px;font-weight:700;text-decoration:none">
                Open review queue
              </a>
            </td>
          </tr>
        </table>
        """
    run = ""
    if run_url:
        run = (
            f'<p style="font-size:13px;color:#667085;margin:0 0 18px">'
            f'<a href="{html.escape(run_url, quote=True)}" style="color:#475467">View the production run</a></p>'
        )
    return f"""<!doctype html>
<html>
  <body style="margin:0;padding:0;background:#f4f0e8;font-family:Arial,Helvetica,sans-serif;color:#101828">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f0e8">
      <tr>
        <td align="center" style="padding:28px 16px">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px">
            <tr>
              <td style="padding:0 0 18px">
                <div style="font-size:13px;letter-spacing:2px;color:#b42318;font-weight:700">UK NOW</div>
                <h1 style="margin:8px 0 6px;font-size:28px;line-height:1.2;color:#0c1734">New edition published</h1>
                <p style="margin:0;font-size:15px;line-height:1.6;color:#475467">
                  The new edition has been published to YouTube. Review it in Studio or the dashboard.
                </p>
              </td>
            </tr>
            {''.join(cards)}
            <tr><td>{action}{run}</td></tr>
            <tr>
              <td style="padding:8px 0 0;font-size:13px;line-height:1.6;color:#667085">
                Sign in with <strong>ADMIN_TOKEN</strong>, review the published edition and record a post-publish decision.
                Use the dashboard to re-upload if a correction is needed.
              </td>
            </tr>
            <tr>
              <td style="padding:18px 0 0;font-size:12px;line-height:1.5;color:#98a2b3">
                This message was sent automatically by the UK NOW production workflow.
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""


def build_message(videos, dashboard_url="", run_url=""):
    message = EmailMessage()
    message["Subject"] = subject_for(videos)
    message.set_content(text_body(videos, dashboard_url, run_url))
    message.add_alternative(html_body(videos, dashboard_url, run_url), subtype="html")
    return message


def dashboard_link():
    base = env("UKNOW_DASHBOARD_URL") or env("RENDER_EXTERNAL_URL")
    return base.rstrip("/") + "/#videos" if base else ""


def run_link():
    repo = env("GITHUB_REPOSITORY")
    run_id = env("GITHUB_RUN_ID")
    if not repo or not run_id:
        return ""
    server = env("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    return f"{server}/{repo}/actions/runs/{run_id}"


def smtp_settings(recipients_env="APPROVAL_EMAIL_TO"):
    host = env("SMTP_HOST")
    recipients = parse_recipients(env(recipients_env))
    if not host or not recipients:
        return None
    try:
        port = int(env("SMTP_PORT", "587"))
    except ValueError:
        port = 587
    security = env("SMTP_SECURITY").lower()
    if security not in {"ssl", "starttls", "none"}:
        security = "ssl" if port == 465 else "starttls"
    username = env("SMTP_USERNAME")
    sender = env("SMTP_FROM") or username
    if not sender:
        return None
    try:
        timeout = float(env("SMTP_TIMEOUT", "30"))
    except ValueError:
        timeout = 30.0
    return {
        "host": host,
        "port": port,
        "security": security,
        "username": username,
        "password": env("SMTP_PASSWORD"),
        "sender": sender,
        "recipients": recipients,
        "timeout": timeout,
    }


def send_message(message, settings):
    context = ssl.create_default_context()
    if settings["security"] == "ssl":
        client = smtplib.SMTP_SSL(
            settings["host"], settings["port"], timeout=settings["timeout"], context=context
        )
    else:
        client = smtplib.SMTP(
            settings["host"], settings["port"], timeout=settings["timeout"]
        )
    with client:
        client.ehlo()
        if settings["security"] == "starttls":
            client.starttls(context=context)
            client.ehlo()
        if settings["username"] and settings["password"]:
            client.login(settings["username"], settings["password"])
        client.send_message(message)


def main():
    run_id = env("GITHUB_RUN_ID", "local")
    dry_run = env("APPROVAL_EMAIL_DRY_RUN").lower() in {"1", "true", "yes"}
    manual = env("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if not email_due(manual=manual, dry_run=dry_run):
        print(
            f"Approval email skipped: UTC hour {datetime.now(timezone.utc).hour} "
            f"is not in {env('APPROVAL_EMAIL_HOURS') or '6,18'}"
        )
        return
    try:
        videos = json.loads((DATA / "videos.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError) as ex:
        print(f"Approval email skipped: could not read videos.json ({ex})")
        return
    videos = new_videos(videos, run_id)
    if not videos:
        print("Approval email skipped: no new videos found")
        return

    message = build_message(videos, dashboard_link(), run_link())
    settings = smtp_settings()
    if dry_run:
        print(message.as_string())
        return
    if not settings:
        print(
            "Approval email skipped: set SMTP_HOST and APPROVAL_EMAIL_TO "
            "(plus SMTP_USERNAME/SMTP_PASSWORD/SMTP_FROM as needed)"
        )
        return

    message["From"] = settings["sender"]
    message["To"] = ", ".join(settings["recipients"])
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid()
    try:
        send_message(message, settings)
    except Exception as ex:
        print(f"Approval email failed: {ex}", file=sys.stderr)
        sys.exit(1)
    print(f"Approval email sent to {len(settings['recipients'])} recipient(s)")


if __name__ == "__main__":
    main()
