#!/usr/bin/env python3
"""
COOP-MODE Architect Email Sender (Cross-Platform SMTP_SSL).

- Pure Python 3 standard library (zero external dependencies).
- Windows local mode: reads .coop_mail_config.json + Windows DPAPI encrypted .coop_mail_secret.dpapi.
- Linux / Antigravity Cloud mode: reads COOP_SMTP_FROM, COOP_SMTP_TO, COOP_SMTP_SECRET
  (plus optional COOP_SMTP_HOST / COOP_SMTP_PORT) from environment variables.
- Never prints secrets to stdout/stderr or logs.

Usage:
  python coop_mailer.py init --from sender@example.com --to recipient@company.com --secret-file <path>
  python coop_mailer.py status
  python coop_mailer.py login-check
  python coop_mailer.py send --subject "[COOP-CMD | TASK-001 | 第1轮] ..." --body-file msg.txt
  python coop_mailer.py test
"""

from __future__ import annotations

import argparse
import ctypes
import email.utils
import json
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / ".coop_mail_config.json"
SECRET_PATH = BASE_DIR / ".coop_mail_secret.dpapi"

DEFAULT_SMTP_HOST = "smtp.qq.com"
DEFAULT_SMTP_PORT = 465

if IS_WINDOWS:
    import ctypes.wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]


def dpapi_encrypt(plaintext: bytes) -> bytes:
    if not IS_WINDOWS:
        raise RuntimeError("Windows DPAPI 仅支持 Windows 本地环境；Linux/云端请使用环境变量 COOP_SMTP_SECRET")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(plaintext, len(plaintext))
    in_blob = DATA_BLOB(len(plaintext), buf)
    out_blob = DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x01
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "coop_mailer_smtp_secret",
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError(f"CryptProtectData failed: {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def dpapi_decrypt(ciphertext: bytes) -> bytes:
    if not IS_WINDOWS:
        raise RuntimeError("Windows DPAPI 仅支持 Windows 本地环境；Linux/云端请使用环境变量 COOP_SMTP_SECRET")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
    in_blob = DATA_BLOB(len(ciphertext), buf)
    out_blob = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError(f"CryptUnprotectData failed: {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def load_config() -> dict:
    cfg: dict = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    # Environment variables take precedence (seamless for Linux / Antigravity Cloud containers)
    env_from = os.environ.get("COOP_SMTP_FROM", "").strip()
    env_to = os.environ.get("COOP_SMTP_TO", "").strip()
    env_host = os.environ.get("COOP_SMTP_HOST", "").strip()
    env_port = os.environ.get("COOP_SMTP_PORT", "").strip()

    if env_from:
        cfg["from"] = env_from
    if env_to:
        cfg["to"] = env_to
    if env_host:
        cfg["smtp_host"] = env_host
    if env_port:
        cfg["smtp_port"] = int(env_port)

    cfg.setdefault("smtp_host", DEFAULT_SMTP_HOST)
    cfg.setdefault("smtp_port", DEFAULT_SMTP_PORT)
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_secret() -> tuple[str, str]:
    env_secret = os.environ.get("COOP_SMTP_SECRET", "").strip()
    if env_secret:
        return env_secret, "env:COOP_SMTP_SECRET"
    if IS_WINDOWS and SECRET_PATH.exists():
        raw = dpapi_decrypt(SECRET_PATH.read_bytes())
        cleaned = raw.decode("utf-8").strip()
        if cleaned:
            return cleaned, "windows-dpapi"
    raise FileNotFoundError(
        "未找到 SMTP 授权码：Windows 本地请执行 init，Linux/云端请配置环境变量 COOP_SMTP_SECRET"
    )


def save_secret(secret: str) -> None:
    cleaned = secret.strip()
    if not cleaned:
        raise ValueError("SMTP 授权码不能为空")
    SECRET_PATH.write_bytes(dpapi_encrypt(cleaned.encode("utf-8")))


def cmd_init(args: argparse.Namespace) -> int:
    sender = args.from_addr.strip()
    recipient = args.to_addr.strip()
    if "@" not in sender:
        raise ValueError("发件人邮箱格式不正确")
    if "@" not in recipient or recipient.endswith("."):
        raise ValueError(f"收件人邮箱格式不完整: {recipient}")

    if args.secret_file:
        secret = Path(args.secret_file).read_text(encoding="utf-8").strip()
    elif args.secret_env:
        secret = os.environ.get(args.secret_env, "").strip()
    else:
        raise ValueError("必须提供 --secret-file 或 --secret-env")

    save_secret(secret)
    cfg = {
        "from": sender,
        "to": recipient,
        "smtp_host": args.smtp_host or DEFAULT_SMTP_HOST,
        "smtp_port": int(args.smtp_port or DEFAULT_SMTP_PORT),
    }
    save_config(cfg)
    print(json.dumps({"ok": True, "config": cfg, "secret_stored": True}, ensure_ascii=False, indent=2))
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    cfg = load_config()
    has_secret = False
    secret_source = None
    try:
        secret_val, secret_source = load_secret()
        has_secret = bool(secret_val)
    except Exception:
        has_secret = False
    print(
        json.dumps(
            {
                "platform": sys.platform,
                "configured": bool(cfg.get("from") and cfg.get("to") and has_secret),
                "from": cfg.get("from"),
                "to": cfg.get("to"),
                "smtp_host": cfg.get("smtp_host", DEFAULT_SMTP_HOST),
                "smtp_port": cfg.get("smtp_port", DEFAULT_SMTP_PORT),
                "secret_available": has_secret,
                "secret_source": secret_source,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def connect_smtp(cfg: dict, secret: str) -> smtplib.SMTP_SSL:
    host = cfg.get("smtp_host", DEFAULT_SMTP_HOST)
    port = int(cfg.get("smtp_port", DEFAULT_SMTP_PORT))
    ctx = ssl.create_default_context()
    server = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    server.login(cfg["from"], secret)
    return server


def cmd_login_check(_args: argparse.Namespace) -> int:
    cfg = load_config()
    if not cfg.get("from"):
        raise RuntimeError("尚未配置发件人邮箱（COOP_SMTP_FROM 或 .coop_mail_config.json）")
    secret, source = load_secret()
    with connect_smtp(cfg, secret) as server:
        code, _msg = server.noop()
    print(
        json.dumps(
            {
                "ok": True,
                "from": cfg["from"],
                "smtp_host": cfg["smtp_host"],
                "secret_source": source,
                "noop_code": code,
            },
            ensure_ascii=False,
        )
    )
    return 0


def send_email(cfg: dict, secret: str, subject: str, body: str, to_override: str | None = None) -> dict:
    recipient = (to_override or cfg.get("to") or "").strip()
    if not recipient or "@" not in recipient or recipient.endswith("."):
        raise ValueError(f"收件人邮箱无效: {recipient}")

    msg = EmailMessage()
    msg["From"] = cfg["from"]
    msg["To"] = recipient
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=cfg["from"].split("@", 1)[1])
    msg.set_content(body, subtype="plain", charset="utf-8")

    with connect_smtp(cfg, secret) as server:
        refused = server.send_message(msg)

    return {
        "ok": len(refused) == 0,
        "from": cfg["from"],
        "to": recipient,
        "subject": subject,
        "message_id": msg["Message-ID"],
        "refused": refused,
    }


def cmd_send(args: argparse.Namespace) -> int:
    cfg = load_config()
    if not cfg.get("from"):
        raise RuntimeError("尚未配置发件人邮箱（COOP_SMTP_FROM 或 .coop_mail_config.json）")
    secret, _source = load_secret()
    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    elif args.body == "-":
        body = sys.stdin.read()
    elif args.body is not None:
        body = args.body
    else:
        raise ValueError("必须提供 --body 或 --body-file")

    res = send_email(cfg, secret, args.subject, body, to_override=args.to_addr)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def cmd_test(args: argparse.Namespace) -> int:
    cfg = load_config()
    if not cfg.get("from"):
        raise RuntimeError("尚未配置发件人邮箱（COOP_SMTP_FROM 或 .coop_mail_config.json）")
    secret, _source = load_secret()
    subject = "[COOP-CMD | PING-001 | 第1轮] 外网架构师邮件通道连通性测试"
    body = (
        "[开启合作模式]\n"
        "[COOP-CMD | PING-001 | 第1轮]\n\n"
        "目标：验证外网架构师 -> 内网执行官邮件指令通道已打通。\n\n"
        "[本轮要求]\n"
        "1. 无需改动任何代码或查询任何业务表。\n"
        "2. 确认已收到本邮件并已进入 COOP-MODE。\n\n"
        "[本轮汇报清单]\n"
        "1. 确认收到 PING-001 指令与当前合作模式状态。\n"
        "2. 确认内网侧工作目录/运行环境是否就绪（仅元信息，严禁任何明细数据）。\n"
    )
    res = send_email(cfg, secret, subject, body, to_override=args.to_addr)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def cmd_self_test(_args: argparse.Namespace) -> int:
    if IS_WINDOWS:
        sample = b"dpapi-roundtrip-check-12345"
        enc = dpapi_encrypt(sample)
        dec = dpapi_decrypt(enc)
        assert enc != sample and dec == sample, "DPAPI roundtrip mismatch"
        mode = "windows-dpapi"
    else:
        mode = "posix-env"
    cfg = load_config()
    print(
        json.dumps(
            {
                "ok": True,
                "platform": sys.platform,
                "secret_mode": mode,
                "smtp_host": cfg["smtp_host"],
                "smtp_port": cfg["smtp_port"],
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="COOP-MODE Cross-Platform SMTP_SSL Mailer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Windows 本地保存发信配置并 DPAPI 加密存储 SMTP 授权码")
    p_init.add_argument("--from", dest="from_addr", required=True)
    p_init.add_argument("--to", dest="to_addr", required=True)
    p_init.add_argument("--smtp-host", default=DEFAULT_SMTP_HOST)
    p_init.add_argument("--smtp-port", type=int, default=DEFAULT_SMTP_PORT)
    p_init.add_argument("--secret-file")
    p_init.add_argument("--secret-env")
    p_init.set_defaults(func=cmd_init)

    p_status = sub.add_parser("status", help="查看当前发信配置状态")
    p_status.set_defaults(func=cmd_status)

    p_login = sub.add_parser("login-check", help="仅测试 SMTP SSL 登录鉴权（不发信）")
    p_login.set_defaults(func=cmd_login_check)

    p_send = sub.add_parser("send", help="发送邮件")
    p_send.add_argument("--subject", required=True)
    p_send.add_argument("--body")
    p_send.add_argument("--body-file")
    p_send.add_argument("--to", dest="to_addr")
    p_send.set_defaults(func=cmd_send)

    p_test = sub.add_parser("test", help="发送一封 [COOP-CMD] 连通性测试邮件")
    p_test.add_argument("--to", dest="to_addr")
    p_test.set_defaults(func=cmd_test)

    p_self = sub.add_parser("self-test", help="本地/云端基础自检")
    p_self.set_defaults(func=cmd_self_test)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
