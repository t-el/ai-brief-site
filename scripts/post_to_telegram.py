#!/usr/bin/env python3
"""Post a Hugo AI Brief report markdown file to a Telegram channel or chat."""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path


def get_base_url() -> str:
    env_url = os.environ.get("SITE_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    hugo_toml = Path("hugo.toml")
    if hugo_toml.exists():
        m = re.search(r'^baseURL\s*=\s*"([^"]+)"', hugo_toml.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).rstrip("/")
    return "https://t-el.github.io/ai-brief-site"


def parse_report(path: Path) -> tuple[str, str, list[str]]:
    text = path.read_text(encoding="utf-8")
    title = path.stem
    description = ""

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    body = text[fm_match.end() :] if fm_match else text
    if fm_match:
        fm = fm_match.group(1)
        tm = re.search(r'^title:\s*"(.*)"\s*$', fm, re.M)
        if tm:
            title = tm.group(1).replace('\\"', '"')
        dm = re.search(r'^description:\s*"(.*)"\s*$', fm, re.M)
        if dm:
            description = dm.group(1).replace('\\"', '"')

    bullets: list[str] = []
    tldr = re.search(r"^##\s+TL;DR\s*\n(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    if tldr:
        for line in tldr.group(1).splitlines():
            line = line.strip()
            if line.startswith("- ") or line.startswith("* "):
                bullets.append(line[2:].strip())

    return title, description, bullets


def md_inline_to_html(s: str) -> str:
    escaped = html.escape(s)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
    return escaped


def build_message(report_path: Path) -> str:
    title, description, bullets = parse_report(report_path)
    base_url = get_base_url()
    post_url = f"{base_url}/reports/{report_path.stem}/"

    lines = [f"<b>{html.escape(title)}</b>", ""]
    if bullets:
        for b in bullets[:6]:
            lines.append(f"• {md_inline_to_html(b)}")
    elif description:
        lines.append(html.escape(description))

    lines.extend(["", f'Read full brief: <a href="{html.escape(post_url)}">{html.escape(post_url)}</a>'])
    msg = "\n".join(lines)
    if len(msg) > 4000:
        msg = msg[:3950] + f'…\n\n<a href="{html.escape(post_url)}">Read full brief</a>'
    return msg


def send_telegram(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not data.get("ok"):
                raise RuntimeError(f"Telegram API error: {data}")
            print(f"Posted to Telegram (message_id={data['result']['message_id']})")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram HTTP {e.code}: {body}") from e


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: post_to_telegram.py <content/reports/YYYY-MM-DD.md>")

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        sys.exit("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID secret.")

    report_path = Path(sys.argv[1])
    if not report_path.exists():
        sys.exit(f"Report not found: {report_path}")

    msg = build_message(report_path)
    send_telegram(token, chat_id, msg)


if __name__ == "__main__":
    main()
