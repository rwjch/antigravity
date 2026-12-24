#!/usr/bin/env python3
"""
COOP-MODE Architect Email Sender (Gmail CLI + Cross-Platform SMTP_SSL).

- Pure Python 3 standard library (zero external dependencies).
- Antigravity Cloud / Gmail mode (auto-selected when authenticated `gmail` CLI is available):
  uses the connected Gmail plugin via HTTPS REST API (`gmail mutate send` / `create-draft`),
  requiring only recipient config (`COOP_MAIL_TO` or `COOP_SMTP_TO`, or `--to`).
- SMTP_SSL fallback / Windows local mode:
  Windows DPAPI encrypted `.coop_mail_secret.dpapi` + `.coop_mail_config.json`, or
  `COOP_SMTP_FROM`, `COOP_SMTP_TO`, `COOP_SMTP_SECRET` (+ optional host/port).
- Never prints secrets or raw environment email addresses to stdout/stderr or logs.

Usage:
  python3 coop_mailer.py status
  python3 coop_mailer.py login-check
  python3 coop_mailer.py send --subject "[COOP-CMD | TASK-001 | 第1轮] ..." --body-file msg.txt
  python3 coop_mailer.py send --transport gmail --draft --subject "..." --body-file msg.txt
  python3 coop_mailer.py test
  python3 coop_mailer.py self-test
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import email.utils
import gzip
import hashlib
import json
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import sys
import tempfile
from email.message import EmailMessage
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / ".coop_mail_config.json"
SECRET_PATH = BASE_DIR / ".coop_mail_secret.dpapi"
GUARD_RULES_FILENAME = ".coop_guard_rules.json"

DEFAULT_SMTP_HOST = "smtp.qq.com"
DEFAULT_SMTP_PORT = 465
VALID_TRANSPORTS = ("auto", "gmail", "smtp")
VALID_CODE_TRANSPORTS = ("auto", "b64", "raw")
COOP_B64_WRAP_COLS = 68
_COOP_B64_BLOCK_RE = re.compile(
    r"(?ms)^===COOP_B64_BEGIN===[ \t]*\r?\n(.*?)\r?\n===COOP_B64_DATA===[ \t]*\r?\n(.*?)\r?\n===COOP_B64_END===[ \t]*$"
)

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


def mask_email(addr: str | None) -> str | None:
    if not addr:
        return None
    cleaned = addr.strip()
    if not cleaned:
        return None
    if "@" not in cleaned:
        return "***"
    local, domain = cleaned.split("@", 1)
    local_masked = f"{local[0]}***" if len(local) >= 2 else "***"
    domain_parts = domain.split(".")
    if len(domain_parts) >= 2:
        masked_labels = [
            (f"{part[0]}***" if len(part) >= 2 else "***")
            for part in domain_parts[:-1]
        ]
        domain_masked = ".".join(masked_labels + [domain_parts[-1]])
    else:
        domain_masked = f"{domain[0]}***" if len(domain) >= 2 else "***"
    return f"{local_masked}@{domain_masked}"


def find_gmail_cli() -> str | None:
    override = os.environ.get("COOP_GMAIL_BIN", "").strip()
    if override:
        resolved = shutil.which(override)
        if resolved:
            return resolved
        if Path(override).is_file():
            return override
        return None
    return shutil.which("gmail")


def get_gmail_auth_status(gmail_bin: str | None = None) -> dict:
    cli = gmail_bin or find_gmail_cli()
    if not cli:
        return {
            "available": False,
            "authenticated": False,
            "is_expired": False,
            "cli": None,
        }
    try:
        proc = subprocess.run(
            [cli, "auth", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception as exc:
        return {
            "available": True,
            "authenticated": False,
            "is_expired": False,
            "cli": cli,
            "error": str(exc),
        }

    if proc.returncode != 0:
        return {
            "available": True,
            "authenticated": False,
            "is_expired": False,
            "cli": cli,
            "error": (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip(),
        }

    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        return {
            "available": True,
            "authenticated": False,
            "is_expired": False,
            "cli": cli,
            "error": f"invalid auth status json: {exc}",
        }

    return {
        "available": True,
        "authenticated": bool(data.get("authenticated")),
        "is_expired": bool(data.get("is_expired")),
        "cli": cli,
    }


def fetch_gmail_sendas(gmail_bin: str | None = None) -> list[dict]:
    cli = gmail_bin or find_gmail_cli()
    if not cli:
        raise RuntimeError("未找到 gmail CLI，请在云端连接 Gmail 插件或确认 gmail 在 PATH 中")
    proc = subprocess.run(
        [cli, "readonly", "sendas", "--json"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        raise RuntimeError(f"Gmail API 连通性检查失败: {err}")
    data = json.loads(proc.stdout)
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("sendAs"), list):
        return [item for item in data["sendAs"] if isinstance(item, dict)]
    return []


def pick_primary_sendas(aliases: list[dict]) -> str | None:
    for item in aliases:
        if item.get("isPrimary") and item.get("sendAsEmail"):
            return str(item["sendAsEmail"])
    for item in aliases:
        if item.get("isDefault") and item.get("sendAsEmail"):
            return str(item["sendAsEmail"])
    for item in aliases:
        if item.get("sendAsEmail"):
            return str(item["sendAsEmail"])
    return None


def load_config() -> dict:
    cfg: dict = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    # Environment variables take precedence (seamless for Linux / Antigravity Cloud containers)
    env_transport = os.environ.get("COOP_MAIL_TRANSPORT", "").strip().lower()
    env_from = os.environ.get("COOP_SMTP_FROM", "").strip()
    env_gmail_from = os.environ.get("COOP_GMAIL_FROM", "").strip()
    env_mail_to = os.environ.get("COOP_MAIL_TO", "").strip()
    env_smtp_to = os.environ.get("COOP_SMTP_TO", "").strip()
    env_host = os.environ.get("COOP_SMTP_HOST", "").strip()
    env_port = os.environ.get("COOP_SMTP_PORT", "").strip()

    if env_transport:
        cfg["transport"] = env_transport
    if env_from:
        cfg["from"] = env_from
    if env_gmail_from:
        cfg["gmail_from"] = env_gmail_from
    if env_mail_to:
        cfg["to"] = env_mail_to
    elif env_smtp_to:
        cfg["to"] = env_smtp_to
    if env_host:
        cfg["smtp_host"] = env_host
    if env_port:
        cfg["smtp_port"] = int(env_port)

    cfg.setdefault("transport", "auto")
    cfg.setdefault("smtp_host", DEFAULT_SMTP_HOST)
    cfg.setdefault("smtp_port", DEFAULT_SMTP_PORT)
    return cfg


def resolve_transport(
    cfg: dict,
    transport_override: str | None = None,
    gmail_auth: dict | None = None,
) -> tuple[str, str]:
    requested = (transport_override or cfg.get("transport") or "auto").strip().lower()
    if requested not in VALID_TRANSPORTS:
        raise ValueError(f"不支持的发信通道: {requested}（可选: {', '.join(VALID_TRANSPORTS)}）")
    if requested == "gmail":
        return "gmail", "explicit"
    if requested == "smtp":
        return "smtp", "explicit"

    auth = gmail_auth if gmail_auth is not None else get_gmail_auth_status()
    if auth.get("available") and auth.get("authenticated") and not auth.get("is_expired"):
        return "gmail", "auto:gmail-cli-authenticated"
    return "smtp", "auto:smtp-fallback"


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
        "未找到 SMTP 授权码：Windows 本地请执行 init，Linux/云端请配置环境变量 COOP_SMTP_SECRET（或改用 Gmail 插件）"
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
        "transport": args.transport or "auto",
        "from": sender,
        "to": recipient,
        "smtp_host": args.smtp_host or DEFAULT_SMTP_HOST,
        "smtp_port": int(args.smtp_port or DEFAULT_SMTP_PORT),
    }
    save_config(cfg)
    print(
        json.dumps(
            {
                "ok": True,
                "transport": cfg["transport"],
                "from_masked": mask_email(sender),
                "to_masked": mask_email(recipient),
                "smtp_host": cfg["smtp_host"],
                "smtp_port": cfg["smtp_port"],
                "secret_stored": True,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config()
    gmail_auth = get_gmail_auth_status()
    transport, reason = resolve_transport(cfg, getattr(args, "transport", None), gmail_auth=gmail_auth)

    has_secret = False
    secret_source = None
    try:
        secret_val, secret_source = load_secret()
        has_secret = bool(secret_val)
    except Exception:
        has_secret = False

    to_configured = bool((cfg.get("to") or "").strip())
    if transport == "gmail":
        configured = bool(
            gmail_auth.get("available")
            and gmail_auth.get("authenticated")
            and not gmail_auth.get("is_expired")
            and to_configured
        )
    else:
        configured = bool(cfg.get("from") and to_configured and has_secret)

    print(
        json.dumps(
            {
                "platform": sys.platform,
                "transport": transport,
                "transport_reason": reason,
                "configured": configured,
                "to_configured": to_configured,
                "to_masked": mask_email(cfg.get("to")),
                "gmail": {
                    "cli_available": bool(gmail_auth.get("available")),
                    "authenticated": bool(gmail_auth.get("authenticated")),
                    "is_expired": bool(gmail_auth.get("is_expired")),
                    "from_alias_masked": mask_email(cfg.get("gmail_from")),
                },
                "smtp": {
                    "from_masked": mask_email(cfg.get("from")),
                    "smtp_host": cfg.get("smtp_host", DEFAULT_SMTP_HOST),
                    "smtp_port": cfg.get("smtp_port", DEFAULT_SMTP_PORT),
                    "secret_available": has_secret,
                    "secret_source": secret_source,
                },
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


def cmd_login_check(args: argparse.Namespace) -> int:
    cfg = load_config()
    gmail_auth = get_gmail_auth_status()
    transport, reason = resolve_transport(cfg, getattr(args, "transport", None), gmail_auth=gmail_auth)

    if transport == "gmail":
        if not gmail_auth.get("available"):
            raise RuntimeError("未找到 gmail CLI，请先在云端连接 Gmail 插件")
        if not gmail_auth.get("authenticated") or gmail_auth.get("is_expired"):
            raise RuntimeError("Gmail 插件未登录或凭据已过期，请先重新连接 Gmail 插件")
        aliases = fetch_gmail_sendas(gmail_auth.get("cli"))
        primary_sender = pick_primary_sendas(aliases)
        print(
            json.dumps(
                {
                    "ok": True,
                    "transport": "gmail",
                    "transport_reason": reason,
                    "from_masked": mask_email(primary_sender),
                    "sendas_count": len(aliases),
                    "to_configured": bool((cfg.get("to") or "").strip()),
                    "to_masked": mask_email(cfg.get("to")),
                },
                ensure_ascii=False,
            )
        )
        return 0

    if not cfg.get("from"):
        raise RuntimeError("尚未配置发件人邮箱（COOP_SMTP_FROM 或 .coop_mail_config.json）")
    secret, source = load_secret()
    with connect_smtp(cfg, secret) as server:
        code, _msg = server.noop()
    print(
        json.dumps(
            {
                "ok": True,
                "transport": "smtp",
                "transport_reason": reason,
                "from_masked": mask_email(cfg["from"]),
                "smtp_host": cfg["smtp_host"],
                "secret_source": source,
                "noop_code": code,
            },
            ensure_ascii=False,
        )
    )
    return 0


def validate_recipient(cfg: dict, to_override: str | None = None) -> str:
    recipient = (to_override or cfg.get("to") or "").strip()
    if not recipient or "@" not in recipient or recipient.endswith("."):
        raise ValueError("收件人邮箱无效或未配置（请配置 COOP_MAIL_TO / COOP_SMTP_TO 或传入 --to）")
    return recipient


def send_via_smtp(cfg: dict, secret: str, subject: str, body: str, to_override: str | None = None) -> dict:
    recipient = validate_recipient(cfg, to_override)

    msg = EmailMessage()
    msg["From"] = cfg["from"]
    msg["To"] = recipient
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=cfg["from"].split("@", 1)[1])
    msg.set_content(body, subtype="plain", charset="utf-8", cte="base64")

    with connect_smtp(cfg, secret) as server:
        refused = server.send_message(msg)

    return {
        "ok": len(refused) == 0,
        "transport": "smtp",
        "mode": "send",
        "from_masked": mask_email(cfg["from"]),
        "to_masked": mask_email(recipient),
        "subject": subject,
        "message_id": msg["Message-ID"],
        "refused_count": len(refused),
    }


def send_via_gmail(
    cfg: dict,
    subject: str,
    body: str,
    to_override: str | None = None,
    body_file: str | None = None,
    from_alias: str | None = None,
    as_md: bool = False,
    as_html: bool = False,
    create_draft: bool = False,
) -> dict:
    if as_md and as_html:
        raise ValueError("--md 与 --html 不能同时使用")
    recipient = validate_recipient(cfg, to_override)
    gmail_bin = find_gmail_cli()
    if not gmail_bin:
        raise RuntimeError("未找到 gmail CLI，请在云端连接 Gmail 插件或改用 --transport smtp")

    subcmd = "create-draft" if create_draft else "send"
    alias = (from_alias or cfg.get("gmail_from") or "").strip()

    tmp_path: str | None = None
    try:
        if body_file:
            body_path = str(Path(body_file).resolve())
        else:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".txt", prefix="coop_mail_", delete=False
            ) as tmp:
                tmp.write(body)
                tmp_path = tmp.name
            body_path = tmp_path

        cmd = [
            gmail_bin,
            "mutate",
            subcmd,
            "--to",
            recipient,
            "--subject",
            subject,
            "--body-file",
            body_path,
            "--json",
        ]
        if alias:
            cmd.extend(["--from", alias])
        if as_md:
            cmd.append("--md")
        elif as_html:
            cmd.append("--html")

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            raise RuntimeError(f"Gmail {subcmd} 失败: {err}")

        msg_id = None
        thread_id = None
        draft_id = None
        try:
            payload = json.loads(proc.stdout)
            if isinstance(payload, dict):
                if create_draft:
                    draft_id = payload.get("id") or payload.get("draft_id")
                    nested = payload.get("message") if isinstance(payload.get("message"), dict) else {}
                    msg_id = nested.get("id") or payload.get("message_id")
                    thread_id = nested.get("threadId") or payload.get("threadId") or payload.get("thread_id")
                else:
                    msg_id = payload.get("id") or payload.get("message_id")
                    thread_id = payload.get("threadId") or payload.get("thread_id")
        except Exception:
            pass

        result = {
            "ok": True,
            "transport": "gmail",
            "mode": "draft" if create_draft else "send",
            "from_masked": mask_email(alias) if alias else "gmail-primary",
            "to_masked": mask_email(recipient),
            "subject": subject,
            "message_id": msg_id,
            "thread_id": thread_id,
        }
        if draft_id:
            result["draft_id"] = draft_id
        return result
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def dispatch_email(
    cfg: dict,
    subject: str,
    body: str,
    *,
    transport_override: str | None = None,
    to_override: str | None = None,
    body_file: str | None = None,
    from_alias: str | None = None,
    as_md: bool = False,
    as_html: bool = False,
    create_draft: bool = False,
) -> dict:
    transport, reason = resolve_transport(cfg, transport_override)
    if transport == "gmail":
        res = send_via_gmail(
            cfg,
            subject,
            body,
            to_override=to_override,
            body_file=body_file,
            from_alias=from_alias,
            as_md=as_md,
            as_html=as_html,
            create_draft=create_draft,
        )
        res["transport_reason"] = reason
        return res

    if create_draft:
        raise ValueError("--draft 仅支持 Gmail 通道（--transport gmail）")
    if not cfg.get("from"):
        raise RuntimeError("尚未配置发件人邮箱（COOP_SMTP_FROM 或 .coop_mail_config.json）")
    secret, _source = load_secret()
    res = send_via_smtp(cfg, secret, subject, body, to_override=to_override)
    res["transport_reason"] = reason
    return res


BUILTIN_PROSE_RULES: list[dict] = [
    {
        "id": "BUILTIN_NO_PLEASANTRIES",
        "pattern": r"(辛苦了|非常感谢|干得漂亮|质量极高|值得表扬|你好[，,！!])",
        "scope": "prose",
        "severity": "block",
        "message": "邮件正文禁止寒暄客套用语，请直陈核心结论与指令",
    },
    {
        "id": "BUILTIN_NO_PHYSICAL_OPS",
        "pattern": r"(拍照回传|屏幕填充率|视觉观感|拍给我看|供操作员拍照)",
        "scope": "prose",
        "severity": "block",
        "message": "邮件正文禁止提及拍照、屏幕展示效果或填充率等跨网物理操作细节",
    },
]

# Built-in Fail-Fast engineering gates for distributed Spark/Python cross-network scripts (zero business secrets)
_PARQUET_WRITE_RE = r"write(?:\.[a-zA-Z_]+\([^)]*\))*(?:\.parquet\b|\.format\(\s*['\"]parquet['\"]\s*\))"

BUILTIN_CODE_RULES: list[dict] = [
    {
        "id": "BUILTIN_NO_MULTIPART_PARQUET_EXPORT",
        "pattern": r"(?m)^(?!.*ALLOW_MULTIPART).*?(?:\.(?:coalesce|repartition)\(\s*(?:[2-9]|[1-9]\d+)\s*\)|\bcoalesced\s*=\s*(?:[2-9]|[1-9]\d+)\b)",
        "scope": "code",
        "severity": "block",
        "message": "禁止多片 Parquet 导出（coalesce/repartition(N>=2) 易致跨介质拉取静默丢片）；<50万行结果表须用 coalesce(1) 单文件落盘（确需分片须同行显式标注 # ALLOW_MULTIPART）",
    },
    {
        "id": "BUILTIN_NO_BARE_PARQUET_WRITE",
        "pattern": r"(?m)^(?!.*(?:coalesce\(\s*1\s*\)|coalesce\(\s*coalesced\s*\)|ALLOW_MULTIPART|to_parquet)).*?\.write(?:\.[a-zA-Z_]+\([^)]*\))*(?:\.parquet\b|\.format\(\s*['\"]parquet['\"]\s*\))",
        "scope": "code",
        "severity": "block",
        "message": "禁止裸调 df.write.parquet(...)（Spark 默认吐 200 片极易导致跨介质漏片）；须显式 df.coalesce(1).write...parquet(...) 或同行标注 # ALLOW_MULTIPART",
    },
    {
        "id": "BUILTIN_NO_SILENT_ZERO_MONEY_COL",
        "pattern": r"\b\w*(?:int|prin|amt|bal|lmt|dedu|ret)\s*=\s*pick_col\([^)]*(?:[\"']0(?:\.0)?[\"']|,\s*0(?:\.0)?\s*[,)])",
        "scope": "code",
        "severity": "block",
        "message": "禁止关键金额/本金/利息/额度/贴息列在 pick_col 中静默回退 '0.0'；须改用 must_pick_col 找不到直接抛错并打印候选列名（可选列用 'NULL' + SQL COALESCE）",
    },
]

BUILTIN_REQUIRED_RULES: list[dict] = [
    {
        "id": "BUILTIN_REQUIRE_MANIFEST_ON_PARQUET",
        "if_code_present": True,
        "when_pattern": _PARQUET_WRITE_RE,
        "pattern": r"(?:_manifest|write_manifest|read_pq_verified|manifest_rows)",
        "scope": "code",
        "severity": "block",
        "message": "含 write.parquet 的双模脚本必须写出集群 _manifest（行数/总金额）并在本地加载前强制行额守恒 assert，杜绝跨介质静默丢数",
    },
    {
        "id": "BUILTIN_REQUIRE_PATCH_DIFF",
        "if_code_present": False,
        "when_pattern": r"(?:spark-submit|--mode\s+cluster\b|" + _PARQUET_WRITE_RE + r")",
        "pattern": r"SCRIPT_PATCH_DIFF",
        "scope": "all",
        "severity": "block",
        "message": "含下沉集群脚本的指令必须强制要求内网在 [@N] 输出 SCRIPT_PATCH_DIFF（明示本地改动行/字段或 NONE），杜绝静默改代码",
    },
    {
        "id": "BUILTIN_REQUIRE_NONZERO_OR_JOIN_GUARD",
        "if_code_present": True,
        "when_pattern": _PARQUET_WRITE_RE,
        "pattern": r"(?:audit_columns|nonzero|int_paid\s*>\s*0|JOIN_CONSERV|fanout|assert\s+)",
        "scope": "code",
        "severity": "warn",
        "message": "建议在集群/本地脚本中加入关键财务列非零率检查与 LEFT JOIN 零扇出守恒断言",
    },
    {
        "id": "BUILTIN_COOP32_MICROSTEP_SHARDING",
        "if_code_present": True,
        "when_pattern": r"(?:--mode\s+cluster\b|SparkSession\.builder)",
        "pattern": r"(?:--step\b|--steps\b|run_step\b|STEP_REGISTRY|SINGLE_STEP_OK)",
        "scope": "code",
        "severity": "warn",
        "message": "COOP-MODE 3.2 规范：集群取数脚本应拆分为原子 --step 微任务（每步独立即时落盘 _meta_manifest_<step> + 支持多核并行与 --resume 续跑）；若确为单步轻量脚本请在注释标注 SINGLE_STEP_OK",
    },
]


_FENCED_CODE_RE = re.compile(r"```([ \t]*[a-zA-Z0-9_+-]*)[ \t]*\n(.*?)```", re.S)
_SCRIPT_LANGS = {"python", "py", "javascript", "js", "mjs", "sh", "bash", "sql"}
_AUTO_PACK_LANGS = {"python", "py", "mjs", "js", "javascript"}


def _infer_script_filename(preceding_text: str, code_text: str, lang: str, idx: int) -> str:
    """Infer target filename from code header comment or nearby prose (never fails)."""
    m_hdr = re.search(r"(?m)^#\s*(?:file|filename)\s*[:=]\s*([A-Za-z0-9_.-]+)\s*$", code_text[:400])
    if m_hdr:
        return m_hdr.group(1)
    ext = {"python": "py", "py": "py", "mjs": "mjs", "js": "js", "javascript": "js", "sql": "sql", "sh": "sh", "bash": "sh"}.get(lang.lower(), "py")
    # Look in the last 1200 chars of prose before the code block for explicit filename mentions
    tail = preceding_text[-1200:]
    m_save = re.findall(r"(?:保存为|脚本|文件|spark-submit|python3|node)\s*[`'\"“]?\s*([A-Za-z0-9_.-]+\." + re.escape(ext) + r")\b", tail)
    if m_save:
        return m_save[-1]
    m_any = re.findall(r"\b([A-Za-z0-9_.-]+\." + re.escape(ext) + r")\b", tail)
    if m_any:
        return m_any[-1]
    return f"coop_script_{idx}.{ext}"


def encode_coop_b64_block(code_text: str, filename: str, wrap_cols: int = COOP_B64_WRAP_COLS) -> tuple[str, dict]:
    """Encode script as deterministic gzip+base64 wrapped strictly <=68 ASCII bytes/line + SHA-256."""
    raw_bytes = code_text.replace("\r\n", "\n").encode("utf-8")
    if not raw_bytes.endswith(b"\n"):
        raw_bytes += b"\n"
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9, mtime=0)
    b64_str = base64.b64encode(gz_bytes).decode("ascii")
    wrapped_lines = [b64_str[i : i + wrap_cols] for i in range(0, len(b64_str), wrap_cols)]
    block = "\n".join(
        [
            "===COOP_B64_BEGIN===",
            f"file={filename}",
            "enc=gzip+base64",
            f"bytes={len(raw_bytes)}",
            f"sha256={sha256_hex}",
            "===COOP_B64_DATA===",
            *wrapped_lines,
            "===COOP_B64_END===",
        ]
    )
    meta = {
        "file": filename,
        "raw_bytes": len(raw_bytes),
        "b64_bytes": len(b64_str),
        "b64_lines": len(wrapped_lines),
        "sha256": sha256_hex,
    }
    return block, meta


def _unpacker_snippet() -> str:
    """Return a <=67-byte/line pure-stdlib unpacker immune to 78-byte hard-wrapping, '>' quoting & self-match."""
    return (
        "```bash\n"
        "# 无损还原脚本(防邮件硬折行,自动SHA-256校验):\n"
        "python3 - <邮件原文路径> <<'PY'\n"
        "import base64, gzip, hashlib, re, sys\n"
        't = open(sys.argv[1], encoding="utf-8").read().replace("\\r", "")\n'
        's = "===" + "COOP_B64_"\n'
        'p1 = f"(?ms)^{s}BEGIN===[ \\t]*\\n(.*?)\\n{s}DATA===[ \\t]*\\n"\n'
        'pat = p1 + f"(.*?)\\n{s}END===[ \\t]*$"\n'
        "for hdr, body in re.findall(pat, t):\n"
        '    m = dict(re.findall(r"(\\w+)=([^\\s]+)", hdr))\n'
        '    b = gzip.decompress(base64.b64decode(re.sub(r"\\s+", "", body)))\n'
        '    assert hashlib.sha256(b).hexdigest() == m["sha256"]\n'
        '    open(m["file"], "wb").write(b)\n'
        '    print("UNPACK_OK", m["file"], len(b), m["sha256"][:12])\n'
        "PY\n"
        "```"
    )


def unpack_coop_b64_blocks(text: str) -> list[dict]:
    """Decode and SHA-256 verify all COOP_B64 envelopes from text (survives arbitrary hard-wrapping)."""
    results: list[dict] = []
    for hdr, body in _COOP_B64_BLOCK_RE.findall(text):
        meta = dict(re.findall(r"(\w+)=([^\s]+)", hdr))
        fname = meta.get("file") or f"coop_script_{len(results) + 1}.py"
        expected_sha = (meta.get("sha256") or "").strip().lower()
        clean_b64 = re.sub(r"\s+", "", body)
        raw_gz = base64.b64decode(clean_b64)
        enc = (meta.get("enc") or "gzip+base64").lower()
        raw = gzip.decompress(raw_gz) if "gzip" in enc else raw_gz
        actual_sha = hashlib.sha256(raw).hexdigest()
        if expected_sha and actual_sha != expected_sha:
            raise ValueError(f"COOP_B64 SHA-256 校验失败 ({fname}): expected={expected_sha} actual={actual_sha}")
        results.append(
            {
                "file": fname,
                "bytes": len(raw),
                "sha256": actual_sha,
                "content": raw,
                "text": raw.decode("utf-8", errors="replace"),
            }
        )
    return results


def pack_body_code_blocks(body: str, mode: str = "auto") -> tuple[str, list[dict]]:
    """Replace long/wide fenced script blocks with <=68-col COOP_B64 lossless envelopes."""
    norm_mode = (mode or "auto").strip().lower()
    if norm_mode not in VALID_CODE_TRANSPORTS:
        raise ValueError(f"不支持的 --code-transport 模式: {mode}（可选: {', '.join(VALID_CODE_TRANSPORTS)}）")
    if norm_mode == "raw":
        return body, []

    body_norm = body.replace("\r\n", "\n").replace("\r", "\n")
    packed_metas: list[dict] = []
    out_parts: list[str] = []
    last_end = 0
    snippet_inserted = False

    for m in _FENCED_CODE_RE.finditer(body_norm):
        lang = (m.group(1) or "").strip().lower()
        code = m.group(2) or ""
        lines = code.splitlines()
        max_line_bytes = max((len(line.encode("utf-8")) for line in lines), default=0)

        should_pack = False
        if norm_mode == "b64":
            should_pack = (lang in _SCRIPT_LANGS or not lang) and (len(lines) >= 5 or max_line_bytes > 72)
        elif norm_mode == "auto":
            # Auto-pack full Python/JS scripts (>=15 lines or wide >72-byte scripts) while keeping short bash DAG cards readable
            should_pack = lang in _AUTO_PACK_LANGS and (len(lines) >= 15 or (len(lines) >= 5 and max_line_bytes > 72))

        if not should_pack:
            continue

        out_parts.append(body_norm[last_end : m.start()])
        fname = _infer_script_filename(body_norm[: m.start()], code, lang or "py", len(packed_metas) + 1)
        b64_block, meta = encode_coop_b64_block(code, fname)
        packed_metas.append(meta)
        prefix = ""
        if not snippet_inserted:
            prefix = _unpacker_snippet() + "\n\n"
            snippet_inserted = True
        out_parts.append(prefix + b64_block)
        last_end = m.end()

    if not packed_metas:
        return body, []
    out_parts.append(body_norm[last_end:])
    return "".join(out_parts), packed_metas


def split_prose_and_code(body: str) -> tuple[str, str]:
    """Split markdown email body into prose text and code blocks (transparently decoding COOP_B64 blocks)."""
    body_norm = body.replace("\r\n", "\n").replace("\r", "\n")
    code_chunks: list[str] = []

    def _capture_b64(match: re.Match) -> str:
        decoded = unpack_coop_b64_blocks(match.group(0))
        for item in decoded:
            code_chunks.append(item["text"])
        return "\n"

    def _capture_fenced(match: re.Match) -> str:
        code_chunks.append(match.group(2) or "")
        return "\n"

    prose = _COOP_B64_BLOCK_RE.sub(_capture_b64, body_norm)
    prose = _FENCED_CODE_RE.sub(_capture_fenced, prose)
    return prose, "\n\n".join(code_chunks)


def find_guard_rules(rules_path: str | None = None) -> Path | None:
    """Locate private external guard rules JSON (never committed to public Git)."""
    candidates: list[Path] = []
    if rules_path:
        candidates.append(Path(rules_path))
    env_p = (os.environ.get("COOP_GUARD_RULES") or "").strip()
    if env_p:
        candidates.append(Path(env_p))
    candidates.extend(
        [
            Path.cwd() / GUARD_RULES_FILENAME,
            BASE_DIR / GUARD_RULES_FILENAME,
            Path.home() / GUARD_RULES_FILENAME,
        ]
    )
    for p in candidates:
        if p.is_file():
            return p.resolve()
    return None


def _pick_scope_text(scope: str, full_text: str, prose: str, code: str) -> str:
    if scope == "code":
        return code
    if scope == "prose":
        return prose
    return full_text


def run_preflight_guard(
    subject: str,
    body: str,
    *,
    rules_path: str | None = None,
    rules_data: dict | None = None,
) -> dict:
    """Run deterministic static pre-flight checks on an outgoing COOP email."""
    prose, code = split_prose_and_code(body)
    full_text = f"{subject}\n{body}"
    has_code = bool(code.strip())

    loaded_path: str | None = None
    cfg: dict = {}
    if rules_data is not None:
        cfg = rules_data
        loaded_path = "<inline>"
    else:
        rp = find_guard_rules(rules_path)
        if rp is not None:
            cfg = json.loads(rp.read_text(encoding="utf-8"))
            loaded_path = str(rp)

    blocks: list[dict] = []
    warnings: list[dict] = []

    def _record(severity: str, rule_id: str, message: str, match_excerpt: str | None = None) -> None:
        item = {"id": rule_id, "severity": severity, "message": message}
        if match_excerpt:
            item["match"] = match_excerpt[:120]
        if severity == "block":
            blocks.append(item)
        else:
            warnings.append(item)

    # 1. Built-in prose + Fail-Fast code rules + external forbidden patterns
    all_forbidden = list(BUILTIN_PROSE_RULES) + list(BUILTIN_CODE_RULES) + list(cfg.get("forbidden_patterns") or [])
    for rule in all_forbidden:
        scope = rule.get("scope", "all")
        target = _pick_scope_text(scope, full_text, prose, code)
        if not target:
            continue
        flags = re.I if rule.get("ignore_case", False) else 0
        m = re.search(rule["pattern"], target, flags)
        if m:
            _record(
                rule.get("severity", "block"),
                rule.get("id", "FORBIDDEN"),
                rule.get("message", "Matched forbidden pattern"),
                m.group(0),
            )

    # 2. Structural co-occurrence blocks (e.g. historical cohort + truncated partition)
    for rule in cfg.get("cooccurrence_blocks") or []:
        scope = rule.get("scope", "code")
        target = _pick_scope_text(scope, full_text, prose, code)
        if not target:
            continue
        flags = re.I if rule.get("ignore_case", True) else 0
        m1 = re.search(rule["if_pattern"], target, flags)
        m2 = re.search(rule["and_pattern"], target, flags)
        if m1 and m2:
            _record(
                rule.get("severity", "block"),
                rule.get("id", "COOCCUR"),
                rule.get("message", "Matched incompatible co-occurring patterns"),
                f"{m1.group(0)}  <+>  {m2.group(0)}",
            )

    # 3. Required patterns (built-in engineering contracts + external rules)
    all_required = list(BUILTIN_REQUIRED_RULES) + list(cfg.get("required_patterns") or [])
    for rule in all_required:
        if rule.get("if_code_present") and not has_code:
            continue
        when_pat = rule.get("when_pattern")
        scope = rule.get("scope", "code")
        target = _pick_scope_text(scope, full_text, prose, code)
        flags = re.I if rule.get("ignore_case", True) else 0
        if when_pat and not re.search(when_pat, target, flags):
            continue
        if not re.search(rule["pattern"], target, flags):
            _record(
                rule.get("severity", "warn"),
                rule.get("id", "REQUIRED"),
                rule.get("message", "Missing required pattern"),
            )

    if has_code and loaded_path is None:
        warnings.append(
            {
                "id": "GUARD_NO_EXTERNAL_RULES",
                "severity": "warn",
                "message": f"邮件含代码块但未加载外部私有门禁配置 {GUARD_RULES_FILENAME}（建议从私有共享库同步）",
            }
        )

    return {
        "ok": len(blocks) == 0,
        "rules_source": loaded_path,
        "has_code": has_code,
        "block_count": len(blocks),
        "warning_count": len(warnings),
        "blocks": blocks,
        "warnings": warnings,
    }


def _read_body_arg(args: argparse.Namespace) -> tuple[str, str | None]:
    body_file: str | None = None
    if args.body_file:
        body_file = args.body_file
        body = Path(args.body_file).read_text(encoding="utf-8")
    elif args.body == "-":
        body = sys.stdin.read()
    elif args.body is not None:
        body = args.body
    else:
        raise ValueError("必须提供 --body 或 --body-file")
    return body, body_file


def cmd_lint(args: argparse.Namespace) -> int:
    body, _ = _read_body_arg(args)
    report = run_preflight_guard(args.subject or "", body, rules_path=args.guard_rules)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def cmd_unpack(args: argparse.Namespace) -> int:
    src = Path(args.input_file).read_text(encoding="utf-8")
    items = unpack_coop_b64_blocks(src)
    if not items:
        raise ValueError(f"未在 {args.input_file} 中找到 ===COOP_B64_BEGIN=== 代码封包")
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for item in items:
        target = out_dir / Path(item["file"]).name
        target.write_bytes(item["content"])
        written.append({"file": str(target), "bytes": item["bytes"], "sha256": item["sha256"]})
    print(json.dumps({"ok": True, "count": len(written), "files": written}, ensure_ascii=False, indent=2))
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    cfg = load_config()
    body, body_file = _read_body_arg(args)

    # Always lint raw (or transparently decoded) body BEFORE packing!
    guard = run_preflight_guard(args.subject, body, rules_path=args.guard_rules)
    override_reason = (args.override_reason or "").strip()
    if not guard["ok"] and not override_reason:
        print(
            json.dumps(
                {
                    "ok": False,
                    "blocked_by_guard": True,
                    "error": "发信前程序级质量门禁拦截（修正后重跑；如经用户明确授权放行，须传入 --override-reason）",
                    "guard": guard,
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    code_transport = getattr(args, "code_transport", "auto") or "auto"
    wire_body, packed_scripts = pack_body_code_blocks(body, mode=code_transport)
    wire_body_file = None if packed_scripts else body_file

    res = dispatch_email(
        cfg,
        args.subject,
        wire_body,
        transport_override=args.transport,
        to_override=args.to_addr,
        body_file=wire_body_file,
        from_alias=args.from_alias,
        as_md=args.md,
        as_html=args.html,
        create_draft=args.draft,
    )
    res["code_transport"] = code_transport
    if packed_scripts:
        res["packed_scripts"] = packed_scripts
    res["guard"] = {
        "ok": guard["ok"],
        "rules_source": guard["rules_source"],
        "warning_count": guard["warning_count"],
        "warnings": guard["warnings"],
        "overridden": bool(not guard["ok"] and override_reason),
        "override_reason": override_reason if (not guard["ok"] and override_reason) else None,
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def cmd_test(args: argparse.Namespace) -> int:
    cfg = load_config()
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
        "2. 确认内网侧工作目录/运行环境是否就绪（仅元信息）。\n"
    )
    res = dispatch_email(
        cfg,
        subject,
        body,
        transport_override=args.transport,
        to_override=args.to_addr,
        create_draft=args.draft,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


def cmd_self_test(_args: argparse.Namespace) -> int:
    # Offline unit checks (zero network calls)
    assert mask_email("alice@company.com") == "a***@c***.com", "mask_email failed"
    assert mask_email("a@b.cn") == "***@***.cn", "mask_email short failed"
    assert mask_email(None) is None, "mask_email None failed"

    t_auto_gmail = resolve_transport(
        {"transport": "auto"},
        gmail_auth={"available": True, "authenticated": True, "is_expired": False},
    )
    assert t_auto_gmail[0] == "gmail", f"expected gmail, got {t_auto_gmail}"

    t_auto_smtp = resolve_transport(
        {"transport": "auto"},
        gmail_auth={"available": False, "authenticated": False, "is_expired": False},
    )
    assert t_auto_smtp[0] == "smtp", f"expected smtp, got {t_auto_smtp}"

    t_explicit_smtp = resolve_transport(
        {"transport": "auto"},
        transport_override="smtp",
        gmail_auth={"available": True, "authenticated": True, "is_expired": False},
    )
    assert t_explicit_smtp == ("smtp", "explicit"), f"expected explicit smtp, got {t_explicit_smtp}"

    # Pre-flight quality gate unit tests
    sample_rules = {
        "forbidden_patterns": [
            {"id": "BAD_COL", "pattern": r"\blegacy_wrong_col\b", "scope": "code", "severity": "block", "message": "bad col"},
        ],
        "cooccurrence_blocks": [
            {
                "id": "WINDOW_MISMATCH",
                "if_pattern": r"cohort_2025",
                "and_pattern": r"dt\s*>=\s*'2026-01-01'",
                "scope": "code",
                "severity": "block",
                "message": "window mismatch",
            }
        ],
    }
    # Prose mentioning legacy_wrong_col should NOT block when scope=code; code using it MUST block
    g_clean = run_preflight_guard(
        "[COOP-CMD]",
        "已替换旧字段 legacy_wrong_col。\n```sql\nSELECT new_col FROM tbl WHERE dt >= '2025-01-01'\n```\n",
        rules_data=sample_rules,
    )
    assert g_clean["ok"] is True, f"expected clean pass, got {g_clean}"

    g_bad_col = run_preflight_guard(
        "[COOP-CMD]",
        "正文\n```sql\nSELECT legacy_wrong_col FROM tbl\n```\n",
        rules_data=sample_rules,
    )
    assert not g_bad_col["ok"] and g_bad_col["blocks"][0]["id"] == "BAD_COL", f"expected BAD_COL block, got {g_bad_col}"

    g_mismatch = run_preflight_guard(
        "[COOP-CMD]",
        "正文\n```sql\n-- cohort_2025\nSELECT * FROM feat WHERE dt >= '2026-01-01'\n```\n",
        rules_data=sample_rules,
    )
    assert not g_mismatch["ok"] and g_mismatch["blocks"][0]["id"] == "WINDOW_MISMATCH", f"expected WINDOW_MISMATCH, got {g_mismatch}"

    g_chatter = run_preflight_guard("[COOP-CMD]", "辛苦了，请拍照回传。", rules_data={})
    assert not g_chatter["ok"] and g_chatter["block_count"] == 2, f"expected builtin prose blocks, got {g_chatter}"

    # Fail-Fast cross-network engineering gate unit tests (incl. CRLF, repartition, bare write, ALLOW_MULTIPART)
    g_bad_eng = run_preflight_guard(
        "[COOP-CMD]",
        "```python \r\ncr_lmt = pick_col(cr_c, ['lmt'], '0.0')\r\ndf.repartition(4).write.mode('overwrite').option('compression','snappy').parquet(out)\r\n```\r\n",
        rules_data={},
    )
    bad_ids = {b["id"] for b in g_bad_eng["blocks"]}
    assert {
        "BUILTIN_NO_MULTIPART_PARQUET_EXPORT",
        "BUILTIN_NO_SILENT_ZERO_MONEY_COL",
        "BUILTIN_REQUIRE_MANIFEST_ON_PARQUET",
        "BUILTIN_REQUIRE_PATCH_DIFF",
    }.issubset(bad_ids), f"expected all 4 Fail-Fast blocks on CRLF+repartition, got {g_bad_eng}"

    g_bare = run_preflight_guard(
        "[COOP-CMD]",
        "SCRIPT_PATCH_DIFF\n```python\ndf.write.mode('overwrite').parquet(out)\n_manifest = 1\nassert True\n```\n",
        rules_data={},
    )
    assert any(b["id"] == "BUILTIN_NO_BARE_PARQUET_WRITE" for b in g_bare["blocks"]), f"expected bare parquet write block, got {g_bare}"

    g_exempt = run_preflight_guard(
        "[COOP-CMD]",
        "SCRIPT_PATCH_DIFF\n```python\ndf.coalesce(4).write.mode('overwrite').parquet(out)  # ALLOW_MULTIPART\n_manifest = 1\nassert True\n```\n",
        rules_data={},
    )
    assert g_exempt["ok"] is True, f"expected # ALLOW_MULTIPART exemption to pass, got {g_exempt}"

    g_good_eng = run_preflight_guard(
        "[COOP-CMD]",
        "若修改脚本须在 [@N] 输出 SCRIPT_PATCH_DIFF。\n"
        "```python\n"
        "rp_int = must_pick_col(rp_c, ['int_coll_accrued_amtt'], 'r')\n"
        "write_manifest_spark(df, 'loans', out_hdfs, amt_col='ious_amt')\n"
        "df.coalesce(1).write.mode('overwrite').parquet(out)\n"
        "assert int_paid > 0\n"
        "```\n",
        rules_data={},
    )
    assert g_good_eng["ok"] is True and g_good_eng["warning_count"] == 0, f"expected clean Fail-Fast pass, got {g_good_eng}"

    g_mono = run_preflight_guard(
        "[COOP-CMD]",
        "SCRIPT_PATCH_DIFF\n```python\nspark = SparkSession.builder.getOrCreate()\ndf.coalesce(1).write.mode('overwrite').parquet(out)\n_manifest = 1\nassert True\n```\n",
        rules_data={},
    )
    assert g_mono["ok"] is True and any(w["id"] == "BUILTIN_COOP32_MICROSTEP_SHARDING" for w in g_mono["warnings"]), (
        f"expected COOP32 microstep warning on monolithic Spark script, got {g_mono}"
    )

    g_sharded = run_preflight_guard(
        "[COOP-CMD]",
        "SCRIPT_PATCH_DIFF\n```python\n# --step s0_base\nspark = SparkSession.builder.getOrCreate()\ndf.coalesce(1).write.mode('overwrite').parquet(out)\n_manifest = 1\nassert True\n```\n",
        rules_data={},
    )
    assert g_sharded["ok"] is True and g_sharded["warning_count"] == 0, f"expected clean sharded pass, got {g_sharded}"

    # COOP_B64 lossless transport unit tests (72-byte safety + 50-col hard-wrap torture + lint anti-bypass)
    sample_py = (
        "#!/usr/bin/env python3\n"
        "# 中文注释与超长SQL行测试\n"
        "LONG_LINE = '" + ("SELECT a, b, c FROM tbl WHERE x = '测试机构A' AND " * 4) + "1=1'\n"
        + "\n".join(f"x_{i} = {i} * 2" for i in range(20))
        + "\n"
    )
    sample_mail = (
        "# 命令\n"
        "```bash\n"
        "python3 demo_job.py --mode self-test\n"
        "```\n"
        "保存为 `demo_job.py`：\n"
        "```python\n"
        + sample_py
        + "```\n"
    )
    packed_mail, metas = pack_body_code_blocks(sample_mail, mode="auto")
    assert len(metas) == 1 and metas[0]["file"] == "demo_job.py", f"unexpected pack meta: {metas}"
    assert "python3 demo_job.py --mode self-test" in packed_mail, "short bash block must stay readable"
    for snip_ln in _unpacker_snippet().splitlines():
        assert len(snip_ln.encode("utf-8")) <= 72, f"unpacker line too wide ({len(snip_ln.encode('utf-8'))}B): {snip_ln}"
    b64_part = _COOP_B64_BLOCK_RE.search(packed_mail)
    assert b64_part is not None, "missing COOP_B64 block"
    for b_ln in b64_part.group(0).splitlines():
        assert len(b_ln.encode("utf-8")) <= 72, f"COOP_B64 line too wide ({len(b_ln.encode('utf-8'))}B): {b_ln}"

    # Torture test: aggressively hard-wrap Base64 payload every 50 chars with CRLF (simulating harsh mail gateway)
    def _mangle_b64(match: re.Match) -> str:
        hdr, body = match.group(1), re.sub(r"\s+", "", match.group(2))
        mangled = "\r\n".join(body[i : i + 50] for i in range(0, len(body), 50))
        return f"===COOP_B64_BEGIN===  \r\n{hdr}\r\n===COOP_B64_DATA=== \r\n{mangled}\r\n===COOP_B64_END=== "

    mangled_mail = _COOP_B64_BLOCK_RE.sub(_mangle_b64, packed_mail)
    unpacked = unpack_coop_b64_blocks(mangled_mail)
    assert len(unpacked) == 1 and unpacked[0]["file"] == "demo_job.py" and unpacked[0]["text"] == sample_py, (
        "COOP_B64 roundtrip failed after 50-col hard-wrap torture!"
    )

    # Lint anti-bypass test: pre-packed COOP_B64 containing bad code must STILL be blocked by lint!
    bad_b64, _ = encode_coop_b64_block("cr_amt = pick_col(c, ['a'], '0.0')\n", "bad.py")
    g_b64_bad = run_preflight_guard("[COOP-CMD]", bad_b64, rules_data={})
    assert not g_b64_bad["ok"] and any(b["id"] == "BUILTIN_NO_SILENT_ZERO_MONEY_COL" for b in g_b64_bad["blocks"]), (
        f"expected pre-encoded COOP_B64 bad code to be blocked, got {g_b64_bad}"
    )

    if IS_WINDOWS:
        sample = b"dpapi-roundtrip-check-12345"
        enc = dpapi_encrypt(sample)
        dec = dpapi_decrypt(enc)
        assert enc != sample and dec == sample, "DPAPI roundtrip mismatch"
        secret_mode = "windows-dpapi"
    else:
        secret_mode = "posix-env-or-gmail"

    cfg = load_config()
    gmail_auth = get_gmail_auth_status()
    active_transport, reason = resolve_transport(cfg, gmail_auth=gmail_auth)
    print(
        json.dumps(
            {
                "ok": True,
                "platform": sys.platform,
                "secret_mode": secret_mode,
                "active_transport": active_transport,
                "transport_reason": reason,
                "gmail_cli_available": bool(gmail_auth.get("available")),
                "gmail_authenticated": bool(gmail_auth.get("authenticated")),
                "to_configured": bool((cfg.get("to") or "").strip()),
                "guard_engine": "ok",
                "coop_b64_transport": "ok",
                "external_guard_rules": str(find_guard_rules()) if find_guard_rules() else None,
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="COOP-MODE Architect Mailer (Gmail CLI + SMTP_SSL)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Windows 本地保存发信配置并 DPAPI 加密存储 SMTP 授权码")
    p_init.add_argument("--from", dest="from_addr", required=True)
    p_init.add_argument("--to", dest="to_addr", required=True)
    p_init.add_argument("--transport", choices=VALID_TRANSPORTS, default="auto")
    p_init.add_argument("--smtp-host", default=DEFAULT_SMTP_HOST)
    p_init.add_argument("--smtp-port", type=int, default=DEFAULT_SMTP_PORT)
    p_init.add_argument("--secret-file")
    p_init.add_argument("--secret-env")
    p_init.set_defaults(func=cmd_init)

    p_status = sub.add_parser("status", help="查看当前发信通道与脱敏配置状态")
    p_status.add_argument("--transport", choices=VALID_TRANSPORTS)
    p_status.set_defaults(func=cmd_status)

    p_login = sub.add_parser("login-check", help="测试当前发信通道鉴权连通性（不发信）")
    p_login.add_argument("--transport", choices=VALID_TRANSPORTS)
    p_login.set_defaults(func=cmd_login_check)

    p_lint = sub.add_parser("lint", help="发信前程序级质量门禁检查（不发信）")
    p_lint.add_argument("--subject", default="[COOP-CMD]")
    p_lint.add_argument("--body")
    p_lint.add_argument("--body-file")
    p_lint.add_argument("--guard-rules", help="可选：外部私有门禁规则 JSON 路径")
    p_lint.set_defaults(func=cmd_lint)

    p_unpack = sub.add_parser("unpack", help="从含 COOP_B64 封包的邮件原文无损还原脚本并校验 SHA-256")
    p_unpack.add_argument("input_file", help="邮件原文文件路径")
    p_unpack.add_argument("--out-dir", default=".", help="输出目录（默认当前目录）")
    p_unpack.set_defaults(func=cmd_unpack)

    p_send = sub.add_parser("send", help="发送邮件（或创建 Gmail 草稿；默认过质量门禁并自动启用防硬折行 COOP_B64 代码封包）")
    p_send.add_argument("--subject", required=True)
    p_send.add_argument("--body")
    p_send.add_argument("--body-file")
    p_send.add_argument("--to", dest="to_addr")
    p_send.add_argument("--transport", choices=VALID_TRANSPORTS)
    p_send.add_argument("--code-transport", choices=VALID_CODE_TRANSPORTS, default="auto", help="代码防折行模式：auto(默认自动B64封包长Python/JS脚本) | b64 | raw")
    p_send.add_argument("--from-alias", help="可选：Gmail 已验证 Send-As 别名")
    p_send.add_argument("--md", action="store_true", help="Gmail 模式将正文按 Markdown 渲染")
    p_send.add_argument("--html", action="store_true", help="Gmail 模式将正文按 HTML 渲染")
    p_send.add_argument("--draft", action="store_true", help="仅在 Gmail 创建草稿而不直接发送")
    p_send.add_argument("--guard-rules", help="可选：外部私有门禁规则 JSON 路径")
    p_send.add_argument("--override-reason", help="仅限用户明确批准特例放行时填写审计原因")
    p_send.set_defaults(func=cmd_send)

    p_test = sub.add_parser("test", help="发送一封 [COOP-CMD] 连通性测试邮件")
    p_test.add_argument("--to", dest="to_addr")
    p_test.add_argument("--transport", choices=VALID_TRANSPORTS)
    p_test.add_argument("--draft", action="store_true", help="仅在 Gmail 创建测试草稿而不直接发送")
    p_test.set_defaults(func=cmd_test)

    p_self = sub.add_parser("self-test", help="本地/云端离线基础自检")
    p_self.set_defaults(func=cmd_self_test)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
