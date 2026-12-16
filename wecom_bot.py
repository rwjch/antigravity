#!/usr/bin/env python3
"""Compliant Method 2: Official WeCom (企业微信) Group Bot Webhook Client.

Zero external dependencies: pure Python 3 standard library (urllib).
Uses only the official documented WeCom Group Bot API:
- https://qyapi.weixin.qq.com/cgi-bin/webhook/send
- https://qyapi.weixin.qq.com/cgi-bin/webhook/upload_media

Webhook URL / Key is loaded from:
1. --webhook CLI argument
2. Environment variable WECOM_BOT_WEBHOOK
3. Local gitignored .env.local (WECOM_BOT_WEBHOOK=...)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import sys
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from wecom_files import discover_files, fmt_size

WEBHOOK_SEND_BASE = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send"
WEBHOOK_UPLOAD_BASE = "https://qyapi.weixin.qq.com/cgi-bin/webhook/upload_media"


def _load_env_local(env_path: Path = Path(".env.local")) -> Optional[str]:
    if not env_path.exists():
        return None
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == "WECOM_BOT_WEBHOOK":
            return v.strip().strip('"').strip("'")
    return None


def resolve_webhook_url(cli_webhook: Optional[str]) -> str:
    raw = (cli_webhook or os.environ.get("WECOM_BOT_WEBHOOK") or _load_env_local() or "").strip()
    if not raw:
        raise ValueError(
            "未配置群机器人 Webhook。请通过 --webhook、环境变量 WECOM_BOT_WEBHOOK 或 .env.local 提供完整的 Webhook URL 或 key。"
        )
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    return f"{WEBHOOK_SEND_BASE}?key={urllib.parse.quote(raw)}"


def extract_key(webhook_url: str) -> str:
    parsed = urllib.parse.urlparse(webhook_url)
    qs = urllib.parse.parse_qs(parsed.query)
    keys = qs.get("key")
    if not keys:
        raise ValueError("Webhook URL 中未找到 key 参数")
    return keys[0]


def post_json(url: str, payload: dict, timeout: int = 15) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def upload_media_file(key: str, file_path: Path, timeout: int = 30) -> dict:
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"文件不存在: {file_path}")
    size = file_path.stat().st_size
    if size > 20 * 1024 * 1024:
        raise ValueError(f"企业微信群机器人单文件上限为 20MB，当前文件为 {fmt_size(size)}")

    boundary = "----WeComBotBoundary" + uuid.uuid4().hex
    ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()

    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        f'Content-Disposition: form-data; name="media"; filename="{file_path.name}"; filelength={size}\r\n'.encode("utf-8"),
        f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"),
        file_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    url = f"{WEBHOOK_UPLOAD_BASE}?key={urllib.parse.quote(key)}&type=file"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_digest_markdown(days: int = 7, limit: int = 15) -> str:
    files, _ = discover_files()
    cutoff = (datetime.now() - timedelta(days=days)).timestamp()
    recent = [f for f in files if f.mtime >= cutoff]
    total_size = sum(f.size for f in recent)

    lines = [
        f"### 企业微信本地文件动态（近 {days} 天）",
        f"> 新增/更新文件：**{len(recent)}** 个，合计 **{fmt_size(total_size)}**",
        "",
    ]
    if not recent:
        lines.append("近期无新增本地缓存文件。")
    else:
        for f in recent[:limit]:
            lines.append(f"- `{f.mtime_str}` **{f.name}** ({fmt_size(f.size)})")
        if len(recent) > limit:
            lines.append(f"- ... 其余 {len(recent) - limit} 个文件已省略")
    return "\n".join(lines)


def _send_or_dry_run(payload: dict, webhook: Optional[str], dry_run: bool) -> int:
    if dry_run:
        print(json.dumps({"dry_run": True, "payload": payload}, ensure_ascii=False, indent=2))
        return 0
    url = resolve_webhook_url(webhook)
    resp = post_json(url, payload)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("errcode") == 0 else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        prog="wecom_bot.py",
        description="合规方案 2：企业微信官方群机器人 Webhook 推送工具（零风控、零外部依赖）",
    )
    parser.add_argument("--webhook", help="群机器人 Webhook URL 或 key（默认读取环境变量 WECOM_BOT_WEBHOOK 或 .env.local）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览即将发送的官方 JSON 报文，不真正发出")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_txt = sub.add_parser("text", help="发送纯文本消息")
    p_txt.add_argument("content", help="消息文本")
    p_txt.add_argument("--mentioned-all", action="store_true", help="@所有人")
    p_txt.add_argument("--mentioned-mobile", nargs="*", default=[], help="按手机号 @指定成员")

    p_md = sub.add_parser("markdown", help="发送 Markdown 报告/卡片")
    p_md.add_argument("content", nargs="?", help="Markdown 文本（若传 --file 则可省略）")
    p_md.add_argument("--file", dest="md_file", help="从本地 Markdown 文件读取内容发送")

    p_img = sub.add_parser("image", help="发送本地图片（上限 2MB）")
    p_img.add_argument("path", help="本地图片路径（jpg/png）")

    p_file = sub.add_parser("file", help="上传并发送本地文件（上限 20MB）")
    p_file.add_argument("path", help="本地文件路径")

    p_dig = sub.add_parser("digest", help="联动方案 1：汇总近期收到的企微本地文件并推送 Markdown 日报/周报")
    p_dig.add_argument("--days", type=int, default=7, help="统计最近 N 天（默认 7）")
    p_dig.add_argument("--limit", type=int, default=12, help="最多列出文件数（默认 12）")

    args = parser.parse_args(argv)

    if args.cmd == "text":
        mobiles: List[str] = list(args.mentioned_mobile or [])
        if args.mentioned_all and "@all" not in mobiles:
            mobiles.append("@all")
        payload = {
            "msgtype": "text",
            "text": {
                "content": args.content,
                **({"mentioned_mobile_list": mobiles} if mobiles else {}),
            },
        }
        return _send_or_dry_run(payload, args.webhook, args.dry_run)

    if args.cmd == "markdown":
        if args.md_file:
            content = Path(args.md_file).read_text(encoding="utf-8")
        elif args.content:
            content = args.content
        else:
            raise ValueError("请提供 Markdown 内容或 --file 参数")
        payload = {"msgtype": "markdown", "markdown": {"content": content[:4096]}}
        return _send_or_dry_run(payload, args.webhook, args.dry_run)

    if args.cmd == "image":
        p = Path(args.path)
        raw = p.read_bytes()
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError(f"群机器人图片上限 2MB，当前图片为 {fmt_size(len(raw))}")
        payload = {
            "msgtype": "image",
            "image": {
                "base64": base64.b64encode(raw).decode("ascii"),
                "md5": hashlib.md5(raw).hexdigest(),
            },
        }
        if args.dry_run:
            preview = {
                "dry_run": True,
                "payload": {
                    "msgtype": "image",
                    "image": {"base64": f"<{len(payload['image']['base64'])} chars>", "md5": payload["image"]["md5"]},
                },
            }
            print(json.dumps(preview, ensure_ascii=False, indent=2))
            return 0
        return _send_or_dry_run(payload, args.webhook, False)

    if args.cmd == "file":
        p = Path(args.path)
        if not p.exists():
            raise FileNotFoundError(f"文件不存在: {p}")
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "dry_run": True,
                        "step1_upload_media": {"filename": p.name, "size": fmt_size(p.stat().st_size)},
                        "step2_send_payload": {"msgtype": "file", "file": {"media_id": "<UPLOADED_MEDIA_ID>"}},
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        url = resolve_webhook_url(args.webhook)
        key = extract_key(url)
        up = upload_media_file(key, p)
        if up.get("errcode") != 0:
            print(json.dumps(up, ensure_ascii=False, indent=2))
            return 1
        payload = {"msgtype": "file", "file": {"media_id": up["media_id"]}}
        return _send_or_dry_run(payload, url, False)

    if args.cmd == "digest":
        md = build_digest_markdown(days=args.days, limit=args.limit)
        payload = {"msgtype": "markdown", "markdown": {"content": md[:4096]}}
        return _send_or_dry_run(payload, args.webhook, args.dry_run)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
