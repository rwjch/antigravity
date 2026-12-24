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
import ctypes
import email.utils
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
    msg.set_content(body, subtype="plain", charset="utf-8")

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


def split_prose_and_code(body: str) -> tuple[str, str]:
    """Split markdown email body into prose text and fenced code blocks (CRLF-safe)."""
    body_norm = body.replace("\r\n", "\n").replace("\r", "\n")
    code_chunks: list[str] = []

    def _capture(match: re.Match) -> str:
        code_chunks.append(match.group(1) or "")
        return "\n"

    prose = re.sub(r"```[ \t]*[a-zA-Z0-9_+-]*[ \t]*\n(.*?)```", _capture, body_norm, flags=re.S)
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


def cmd_send(args: argparse.Namespace) -> int:
    cfg = load_config()
    body, body_file = _read_body_arg(args)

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

    res = dispatch_email(
        cfg,
        args.subject,
        body,
        transport_override=args.transport,
        to_override=args.to_addr,
        body_file=body_file,
        from_alias=args.from_alias,
        as_md=args.md,
        as_html=args.html,
        create_draft=args.draft,
    )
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

    p_send = sub.add_parser("send", help="发送邮件（或创建 Gmail 草稿；默认过发信前质量门禁）")
    p_send.add_argument("--subject", required=True)
    p_send.add_argument("--body")
    p_send.add_argument("--body-file")
    p_send.add_argument("--to", dest="to_addr")
    p_send.add_argument("--transport", choices=VALID_TRANSPORTS)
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
