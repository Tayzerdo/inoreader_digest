"""Render the digest email (plain text + HTML)."""
from __future__ import annotations

import html
from datetime import datetime, timezone


def format_period(start: datetime | None, end: datetime | None) -> str:
    """'Fri 28 Nov → Mon 01 Dec 2026' (UTC), or today's date if no window is known."""
    end = end or datetime.now(timezone.utc)
    if not start:
        return end.strftime("%a %d %b %Y")
    return f"{start.strftime('%a %d %b %H:%M')} → {end.strftime('%a %d %b %Y %H:%M')} UTC"


def render(
    sections: dict[str, list[dict]],
    title: str,
    period: tuple[datetime | None, datetime | None] = (None, None),
) -> tuple[str, str]:
    """`sections` maps section name -> list of {title, source, url, summary, keywords}."""
    when = format_period(*period)
    total = sum(len(v) for v in sections.values())
    e = html.escape

    text = [f"{title} — {when} ({total} articles)", ""]
    parts = [
        "<div style='font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:680px;margin:auto;color:#222'>",
        f"<h1 style='font-size:22px;margin-bottom:4px'>{e(title)}</h1>",
        f"<p style='color:#777;margin-top:0'>{e(when)} · {total} articles</p>",
    ]
    for name, items in sections.items():
        if not items:
            continue
        text += [f"## {name}", ""]
        parts.append("<h2 style='font-size:17px;border-bottom:1px solid #eee;"
                     f"padding-bottom:4px;margin-top:28px'>{e(name)}</h2>")
        for a in items:
            url = e(a["url"] or "", quote=True)
            meta = a["source"] or ""
            if a.get("keywords"):
                meta += f" · matched: {a['keywords']}"
            text += [f"- {a['title']} ({meta})", f"  {a['summary']}", f"  {a['url']}", ""]
            parts.append(
                "<div style='margin:16px 0'>"
                f"<a href='{url}' style='font-size:15px;font-weight:600;color:#1a56db;text-decoration:none'>{e(a['title'] or '')}</a>"
                f"<div style='font-size:12px;color:#888;margin:2px 0 6px'>{e(meta)}</div>"
                f"<div style='font-size:14px;line-height:1.5'>{e(a['summary'] or '')}</div>"
                f"<a href='{url}' style='font-size:13px;color:#1a56db'>Read full article →</a>"
                "</div>"
            )
    parts.append("</div>")
    return "\n".join(text), "\n".join(parts)
