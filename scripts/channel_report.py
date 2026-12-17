"""Build and email the UK NOW channel performance report.

The report combines the growth agent's best/weak video diagnosis with the
comment agent's conversation analysis. It is written to the dashboard data and
emailed to the operator. If anything needs a human, the subject is marked
ACTION NEEDED and the reason is listed first.
"""

import html
import json
import os
import pathlib
import sys
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from notify_approval import parse_recipients, send_message, smtp_settings

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend" / "data"
OUT = ROOT / "output"


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


def read_json(path, default):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, payload):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def compact_number(value):
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return "0"
    if abs(number) >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if abs(number) >= 1_000:
        return f"{number / 1_000:.1f}K"
    return f"{number:.0f}"


def video_row(video):
    diagnosis = video.get("diagnosis") or {}
    metrics = diagnosis.get("metrics") or {}
    return {
        "id": video.get("id", ""),
        "title": video.get("title", ""),
        "url": video.get("url") or f"https://youtu.be/{video.get('id', '')}",
        "format": video.get("format", ""),
        "topic": video.get("topic", ""),
        "views": metrics.get("views", video.get("views", 0)),
        "retention": metrics.get("retention", 0),
        "engagement_rate": metrics.get("engagement_rate", 0),
        "why": diagnosis.get("why") or [],
        "try": diagnosis.get("try") or [],
    }


def comment_row(comment):
    return {
        "comment_id": comment.get("comment_id", ""),
        "video_id": comment.get("video_id", ""),
        "video_title": comment.get("video_title", ""),
        "author": comment.get("author", ""),
        "text": comment.get("text", ""),
        "url": comment.get("url", ""),
        "sentiment": comment.get("sentiment", ""),
        "intent": comment.get("intent", ""),
        "why": comment.get("why", ""),
        "suggested_reply": comment.get("reply", ""),
        "human_reason": comment.get("human_reason", ""),
    }


def build_report(growth, comments, now=None):
    now = now or datetime.now(timezone.utc)
    growth = growth if isinstance(growth, dict) else {}
    comments = comments if isinstance(comments, dict) else {}
    performance = growth.get("performance") or {}
    channel = growth.get("channel") or {}
    best = [video_row(row) for row in (performance.get("best_videos") or [])[:4]]
    weakest = [video_row(row) for row in (performance.get("weakest_videos") or [])[:4]]
    needs_human = [
        comment_row(row) for row in (comments.get("needs_human") or [])[:20]
    ]
    intervention = []
    if growth.get("status") and growth.get("status") != "ok":
        intervention.append(
            growth.get("error") or "The growth agent could not read the channel."
        )
    if not (growth.get("insights") or {}).get("analytics_available"):
        intervention.append(
            "YouTube Analytics is unavailable. Re-authorise the token with "
            "yt-analytics.readonly."
        )
    if not comments:
        intervention.append(
            "Comment insights are missing. Run the comment agent to analyse replies."
        )
    elif comments.get("status") and comments.get("status") != "ok":
        intervention.append(
            comments.get("reply_error") or "The comment agent could not read comments."
        )
    for row in needs_human:
        reason = row.get("human_reason") or "A comment needs a human reply."
        intervention.append(f"{row.get('author') or 'A viewer'}: {reason}")
    if not intervention and not best and not weakest:
        intervention.append("No video performance data is available yet.")
    return {
        "generated_at": now.isoformat(),
        "status": "action_needed" if intervention else "ok",
        "channel": {
            "title": channel.get("title", ""),
            "subscribers": channel.get("subscribers", 0),
            "views": channel.get("views", 0),
            "videos": channel.get("videos", 0),
        },
        "monetisation": growth.get("monetisation") or {},
        "performance": {
            "best_videos": best,
            "weakest_videos": weakest,
            "lessons": performance.get("performance_lessons") or [],
            "traffic_sources": performance.get("traffic_sources") or [],
            "recent_cohort": performance.get("recent_cohort") or {},
        },
        "comments": {
            "checked": comments.get("comments_checked", 0),
            "posted": comments.get("replies_posted", 0),
            "pending": comments.get("replies_pending", 0),
            "needs_human": needs_human,
        },
        "human_intervention": intervention,
    }


def subject_for(report):
    date = datetime.fromisoformat(report["generated_at"]).strftime("%d %B %Y").lstrip("0")
    flag = " [ACTION NEEDED]" if report["human_intervention"] else ""
    return f"[UK NOW] Channel report - {date}{flag}"


def text_body(report):
    channel = report.get("channel") or {}
    performance = report.get("performance") or {}
    comments = report.get("comments") or {}
    lines = [
        "UK NOW channel report",
        "",
        f"Channel: {channel.get('title') or 'UK NOW'}",
        f"Subscribers: {channel.get('subscribers', 0)}",
        f"Lifetime views: {channel.get('views', 0)}",
        f"Videos: {channel.get('videos', 0)}",
        "",
    ]
    monetisation = report.get("monetisation") or {}
    if monetisation:
        lines.append(
            f"Monetisation progress: {round(float(monetisation.get('progress') or 0) * 100)}% "
            f"(best path: {monetisation.get('best_path') or 'watch_hours'})"
        )
        lines.append("")
    if report.get("human_intervention"):
        lines.extend(["ACTION NEEDED", *[f"- {item}" for item in report["human_intervention"]], ""])
    lines.append("What worked")
    for row in performance.get("best_videos") or []:
        lines.append(f"- {row['title']}")
        lines.append(f"  Views: {row['views']} | Retention: {row['retention']}% | Engagement: {row['engagement_rate'] * 100:.1f}%")
        for reason in row.get("why") or []:
            lines.append(f"  Why: {reason}")
        for action in row.get("try") or []:
            lines.append(f"  Try: {action}")
    lines.append("")
    lines.append("What underperformed")
    for row in performance.get("weakest_videos") or []:
        lines.append(f"- {row['title']}")
        lines.append(f"  Views: {row['views']} | Retention: {row['retention']}% | Engagement: {row['engagement_rate'] * 100:.1f}%")
        for reason in row.get("why") or []:
            lines.append(f"  Why: {reason}")
        for action in row.get("try") or []:
            lines.append(f"  Try: {action}")
    lines.append("")
    lines.append("Lessons for the next video")
    for lesson in performance.get("lessons") or []:
        lines.append(f"- {lesson}")
    traffic = performance.get("traffic_sources") or []
    if traffic:
        lines.append("")
        lines.append("Traffic sources")
        for row in traffic[:5]:
            lines.append(f"- {row.get('source')}: {row.get('views', 0)} views")
    lines.append("")
    lines.append(
        f"Comments: {comments.get('checked', 0)} checked, {comments.get('posted', 0)} replies posted, "
        f"{comments.get('pending', 0)} waiting, {len(comments.get('needs_human') or [])} need a human."
    )
    for row in comments.get("needs_human") or []:
        lines.extend(
            [
                f"- {row['author']} on {row['video_title'] or row['video_id']}: {row['text'][:240]}",
                f"  Intent: {row['intent']} | Why: {row['why']}",
                f"  Suggested reply: {row['suggested_reply'] or 'Write a careful reply in Studio.'}",
            ]
        )
    dashboard = env("UKNOW_DASHBOARD_URL") or env("RENDER_EXTERNAL_URL")
    if dashboard:
        lines.extend(["", f"Dashboard: {dashboard.rstrip('/')}/#growthPanel"])
    lines.extend(["", "This report was generated automatically by the UK NOW channel agent."])
    return "\n".join(lines)


def html_body(report):
    channel = report.get("channel") or {}
    performance = report.get("performance") or {}
    comments = report.get("comments") or {}

    def cards(rows, accent):
        blocks = []
        for row in rows:
            why = "".join(f"<li>{html.escape(item)}</li>" for item in row.get("why") or [])
            action = "".join(
                f"<li>{html.escape(item)}</li>" for item in row.get("try") or []
            )
            blocks.append(
                f"""
                <tr><td style="padding:0 0 12px">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e4e7ec;border-radius:10px;background:#fff">
                    <tr><td style="padding:16px 18px">
                      <div style="font-size:12px;letter-spacing:1.4px;text-transform:uppercase;color:{accent};font-weight:700">{html.escape(row.get('format') or 'video')} · {html.escape(str(row.get('topic') or ''))}</div>
                      <div style="font-size:17px;line-height:1.35;color:#101828;font-weight:700;margin:6px 0 8px">
                        <a href="{html.escape(row.get('url') or '#', quote=True)}" style="color:#101828;text-decoration:none">{html.escape(row.get('title') or 'UK NOW video')}</a>
                      </div>
                      <div style="font-size:13px;color:#475467;margin-bottom:8px">
                        Views {compact_number(row.get('views'))} · Retention {row.get('retention')}% · Engagement {(row.get('engagement_rate') or 0) * 100:.1f}%
                      </div>
                      <ul style="margin:0;padding-left:18px;color:#475467;font-size:13px;line-height:1.5">{why}</ul>
                      <ul style="margin:6px 0 0;padding-left:18px;color:#b42318;font-size:13px;line-height:1.5">{action}</ul>
                    </td></tr>
                  </table>
                </td></tr>"""
            )
        return "".join(blocks)

    intervention = "".join(
        f"<li>{html.escape(item)}</li>" for item in report.get("human_intervention") or []
    )
    needs = "".join(
        f"""
        <tr><td style="padding:10px 0;border-top:1px solid #e4e7ec">
          <div style="font-size:13px;color:#101828;font-weight:700">{html.escape(row.get('author') or 'A viewer')} · {html.escape(row.get('intent') or '')}</div>
          <div style="font-size:13px;color:#475467;line-height:1.5">{html.escape((row.get('text') or '')[:300])}</div>
          <div style="font-size:12px;color:#b42318;line-height:1.5;margin-top:4px">{html.escape(row.get('human_reason') or '')}</div>
          <div style="font-size:12px;color:#475467;line-height:1.5;margin-top:4px">Suggested: {html.escape(row.get('suggested_reply') or 'Write a careful reply in Studio.')}</div>
        </td></tr>"""
        for row in comments.get("needs_human") or []
    )
    dashboard = env("UKNOW_DASHBOARD_URL") or env("RENDER_EXTERNAL_URL")
    action = ""
    if dashboard:
        action = f'<p><a href="{html.escape(dashboard.rstrip("/") + "/#growthPanel", quote=True)}" style="color:#b42318;font-weight:700">Open the channel dashboard</a></p>'
    return f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#f4f0e8;font-family:Arial,Helvetica,sans-serif;color:#101828">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f0e8"><tr><td align="center" style="padding:28px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:680px">
<tr><td style="padding:0 0 18px">
  <div style="font-size:13px;letter-spacing:2px;color:#b42318;font-weight:700">UK NOW</div>
  <h1 style="margin:8px 0 6px;font-size:28px;line-height:1.2;color:#0c1734">Channel report</h1>
  <p style="margin:0;font-size:15px;line-height:1.6;color:#475467">
    {html.escape(channel.get('title') or 'UK NOW')} · {channel.get('subscribers', 0)} subscribers · {channel.get('videos', 0)} videos
  </p>
</td></tr>
{('<tr><td style="padding:0 0 18px"><div style="border:1px solid #f5c2c0;background:#fff5f4;border-radius:10px;padding:16px 18px"><div style="color:#b42318;font-weight:700;margin-bottom:6px">ACTION NEEDED</div><ul style="margin:0;padding-left:18px;color:#475467;font-size:13px;line-height:1.5">' + intervention + '</ul></div></td></tr>') if intervention else ''}
<tr><td><h2 style="font-size:18px;color:#0c1734;margin:0 0 10px">What worked</h2>{cards(performance.get('best_videos') or [], '#067647')}</td></tr>
<tr><td><h2 style="font-size:18px;color:#0c1734;margin:18px 0 10px">What underperformed</h2>{cards(performance.get('weakest_videos') or [], '#b42318')}</td></tr>
<tr><td style="padding:18px 0 0"><h2 style="font-size:18px;color:#0c1734;margin:0 0 10px">Lessons for the next video</h2>
<ul style="margin:0;padding-left:18px;color:#475467;font-size:14px;line-height:1.6">{''.join(f'<li>{html.escape(item)}</li>' for item in performance.get('lessons') or [])}</ul></td></tr>
<tr><td style="padding:18px 0 0"><h2 style="font-size:18px;color:#0c1734;margin:0 0 10px">Comments</h2>
<p style="font-size:14px;color:#475467;line-height:1.6;margin:0 0 8px">{comments.get('checked', 0)} checked · {comments.get('posted', 0)} replies posted · {comments.get('pending', 0)} waiting · {len(comments.get('needs_human') or [])} need a human</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{needs}</table></td></tr>
<tr><td style="padding:18px 0 0;font-size:13px;line-height:1.6;color:#667085">{action}This report was generated automatically by the UK NOW channel agent.</td></tr>
</table></td></tr></table></body></html>"""


def report_settings():
    settings = smtp_settings("REPORT_EMAIL_TO") or smtp_settings()
    if not settings:
        return None
    recipients = parse_recipients(env("REPORT_EMAIL_TO") or env("APPROVAL_EMAIL_TO"))
    if recipients:
        settings["recipients"] = recipients
    return settings


def send_report(report):
    mode = (env("REPORT_EMAIL_MODE") or "always").lower()
    if mode == "never":
        return "disabled"
    if mode == "intervention" and not report.get("human_intervention"):
        return "not_needed"
    dry_run = env("REPORT_EMAIL_DRY_RUN").lower() in {"1", "true", "yes"}
    message = EmailMessage()
    message["Subject"] = subject_for(report)
    message.set_content(text_body(report))
    message.add_alternative(html_body(report), subtype="html")
    if dry_run:
        print(message.as_string())
        return "dry_run"
    settings = report_settings()
    if not settings:
        return "no_smtp"
    message["From"] = settings["sender"]
    message["To"] = ", ".join(settings["recipients"])
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid()
    try:
        send_message(message, settings)
    except Exception as ex:
        print(f"Channel report email failed: {ex}", file=sys.stderr)
        return f"error: {ex}"
    return "sent"


def main():
    growth = read_json(DATA / "youtube-performance.json", {})
    comments = read_json(DATA / "comment-insights.json", {})
    report = build_report(growth, comments)
    report["email"] = send_report(report)
    if report["email"] not in {"sent", "disabled", "not_needed", "dry_run"}:
        reason = (
            "SMTP is not configured; the report is on the dashboard only."
            if report["email"] == "no_smtp"
            else f"The report email was not sent: {report['email']}"
        )
        report["human_intervention"].append(reason)
        report["status"] = "action_needed"
    write_json(DATA / "channel-report.json", report)
    OUT.mkdir(exist_ok=True)
    write_json(OUT / "channel-report.json", report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "human_intervention": len(report["human_intervention"]),
                "best": len(report["performance"]["best_videos"]),
                "weakest": len(report["performance"]["weakest_videos"]),
                "comments": report["comments"]["checked"],
                "email": report["email"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
