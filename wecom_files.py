#!/usr/bin/env python3
"""Compliant Method 1: Local WeCom (企业微信) File Cache & WeDrive Read-Only Assistant.

Zero external dependencies: pure Python 3 standard library.
- Never touches WeCom windows, processes, or encrypted chat databases.
- Only reads local received files under Documents/WXWork/<account>/Cache/File and WeDrive.
- Supports zero-dependency text extraction for .xlsx, .docx, .pptx, .eml, .txt/.csv/.md/.json.
"""

from __future__ import annotations

import argparse
import email
from email import policy
import hashlib
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

IGNORED_EXTS = {".cache", ".tmp", ".crdownload", ".part"}
CATEGORY_MAP = {
    ".xlsx": "表格",
    ".xls": "表格",
    ".csv": "表格",
    ".docx": "文档",
    ".doc": "文档",
    ".pdf": "PDF",
    ".pptx": "演示文稿",
    ".ppt": "演示文稿",
    ".eml": "邮件",
    ".txt": "文本",
    ".md": "文本",
    ".json": "文本",
    ".zip": "压缩包",
    ".rar": "压缩包",
    ".7z": "压缩包",
    ".png": "图片",
    ".jpg": "图片",
    ".jpeg": "图片",
}


@dataclass
class LocalWeComFile:
    account: str
    source: str  # "cache_file" or "wedrive"
    path: Path
    name: str
    ext: str
    size: int
    mtime: float
    month_bucket: str

    @property
    def mtime_str(self) -> str:
        return datetime.fromtimestamp(self.mtime).strftime("%Y-%m-%d %H:%M")

    def to_dict(self) -> dict:
        return {
            "account": self.account,
            "source": self.source,
            "name": self.name,
            "ext": self.ext,
            "size": self.size,
            "size_human": fmt_size(self.size),
            "mtime": self.mtime_str,
            "month": self.month_bucket,
            "path": str(self.path),
        }


def fmt_size(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{num_bytes} B"


def default_wxwork_root() -> Path:
    docs = Path(os.path.expanduser("~")) / "Documents" / "WXWork"
    return docs


def discover_files(
    wxwork_root: Optional[Path] = None,
    include_wedrive: bool = True,
    include_ignored: bool = False,
) -> Tuple[List[LocalWeComFile], List[Path]]:
    root = wxwork_root or default_wxwork_root()
    files: List[LocalWeComFile] = []
    wedrive_dirs: List[Path] = []

    if not root.exists():
        return files, wedrive_dirs

    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or not entry.name.isdigit():
            continue
        account = entry.name

        cache_file_dir = entry / "Cache" / "File"
        if cache_file_dir.exists():
            for p in cache_file_dir.rglob("*"):
                if not p.is_file():
                    continue
                ext = p.suffix.lower()
                if not include_ignored and ext in IGNORED_EXTS:
                    continue
                st = p.stat()
                rel_parts = p.relative_to(cache_file_dir).parts
                month_bucket = rel_parts[0] if len(rel_parts) > 1 and re.match(r"^\d{4}-\d{2}$", rel_parts[0]) else datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m")
                files.append(
                    LocalWeComFile(
                        account=account,
                        source="cache_file",
                        path=p,
                        name=p.name,
                        ext=ext,
                        size=st.st_size,
                        mtime=st.st_mtime,
                        month_bucket=month_bucket,
                    )
                )

        if include_wedrive:
            wd = entry / "WeDrive"
            if wd.exists():
                wedrive_dirs.append(wd)
                for p in wd.rglob("*"):
                    if not p.is_file():
                        continue
                    if any(part.startswith(".") for part in p.relative_to(wd).parts):
                        continue
                    ext = p.suffix.lower()
                    if not include_ignored and ext in IGNORED_EXTS:
                        continue
                    st = p.stat()
                    files.append(
                        LocalWeComFile(
                            account=account,
                            source="wedrive",
                            path=p,
                            name=p.name,
                            ext=ext,
                            size=st.st_size,
                            mtime=st.st_mtime,
                            month_bucket=datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m"),
                        )
                    )

    files.sort(key=lambda f: f.mtime, reverse=True)
    return files, wedrive_dirs


# ---- Zero-dependency Office & Text Extractors ----
def _read_text_auto(path: Path, max_chars: int = 12000) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk", "latin-1"):
        try:
            return raw.decode(enc)[:max_chars]
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")[:max_chars]


def extract_docx(path: Path, max_chars: int = 12000) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return "(空 DOCX 或非标准格式)"
        xml_data = zf.read("word/document.xml")
    root = ET.fromstring(xml_data)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines: List[str] = []
    for para in root.findall(".//w:p", ns):
        texts = [t.text for t in para.findall(".//w:t", ns) if t.text]
        line = "".join(texts).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)[:max_chars]


def extract_pptx(path: Path, max_chars: int = 12000) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        slides = sorted(
            [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
            key=lambda s: int(re.search(r"(\d+)", Path(s).stem).group(1)),
        )
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        out: List[str] = []
        for idx, slide_name in enumerate(slides, 1):
            root = ET.fromstring(zf.read(slide_name))
            texts = [t.text.strip() for t in root.findall(".//a:t", ns) if t.text and t.text.strip()]
            if texts:
                out.append(f"[Slide {idx}] " + " | ".join(texts))
            if sum(len(x) for x in out) > max_chars:
                break
    return "\n".join(out)[:max_chars]


def extract_xlsx(path: Path, max_rows_per_sheet: int = 15, max_chars: int = 12000) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                t_parts = [el.text for el in si.iter() if el.tag.endswith("}t") and el.text]
                shared_strings.append("".join(t_parts))

        # Resolve workbook sheet titles
        sheet_meta: List[Tuple[str, str]] = []
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rid_to_target = {
                rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
                for rel in rels_root
            }
            for sh in wb_root.iter():
                if sh.tag.endswith("}sheet"):
                    sname = sh.attrib.get("name", "Sheet")
                    rid = ""
                    for k, v in sh.attrib.items():
                        if k.endswith("}id"):
                            rid = v
                            break
                    target = rid_to_target.get(rid, "")
                    if target and not target.startswith("xl/"):
                        target = "xl/" + target.lstrip("/")
                    if target in names:
                        sheet_meta.append((sname, target))

        if not sheet_meta:
            for n in sorted(names):
                if re.match(r"^xl/worksheets/sheet\d+\.xml$", n):
                    sheet_meta.append((Path(n).stem, n))

        out: List[str] = [f"工作表 ({len(sheet_meta)} 个): " + ", ".join(s for s, _ in sheet_meta)]
        for sname, spath in sheet_meta[:8]:
            out.append(f"\n--- Sheet: {sname} ---")
            sroot = ET.fromstring(zf.read(spath))
            row_count = 0
            for row in sroot.iter():
                if not row.tag.endswith("}row"):
                    continue
                vals: List[str] = []
                for cell in row:
                    if not cell.tag.endswith("}c"):
                        continue
                    ctype = cell.attrib.get("t", "")
                    val = ""
                    if ctype == "s":
                        v_el = next((c for c in cell if c.tag.endswith("}v")), None)
                        if v_el is not None and v_el.text and v_el.text.isdigit():
                            idx = int(v_el.text)
                            if 0 <= idx < len(shared_strings):
                                val = shared_strings[idx]
                    elif ctype == "inlineStr":
                        val = "".join(el.text for el in cell.iter() if el.tag.endswith("}t") and el.text)
                    else:
                        v_el = next((c for c in cell if c.tag.endswith("}v")), None)
                        if v_el is not None and v_el.text:
                            val = v_el.text
                    if val != "":
                        vals.append(val.replace("\n", " ").strip())
                if vals:
                    out.append(" | ".join(vals[:12]))
                    row_count += 1
                    if row_count >= max_rows_per_sheet:
                        break
            if sum(len(x) for x in out) > max_chars:
                break
    return "\n".join(out)[:max_chars]


def extract_eml(path: Path, max_chars: int = 12000) -> str:
    msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    headers = [
        f"Subject: {msg.get('subject', '')}",
        f"From: {msg.get('from', '')}",
        f"To: {msg.get('to', '')}",
        f"Date: {msg.get('date', '')}",
    ]
    attachments: List[str] = []
    body_parts: List[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            disp = str(part.get_content_disposition() or "")
            fname = part.get_filename()
            if fname:
                attachments.append(fname)
                continue
            if part.get_content_type() == "text/plain" and "attachment" not in disp:
                try:
                    body_parts.append(part.get_content())
                except Exception:
                    pass
    else:
        try:
            body_parts.append(msg.get_content())
        except Exception:
            pass
    if attachments:
        headers.append("Attachments: " + ", ".join(attachments))
    text = "\n".join(headers) + "\n\n" + "\n".join(body_parts).strip()
    return text[:max_chars]


def extract_file_text(path: Path, max_chars: int = 8000) -> str:
    ext = path.suffix.lower()
    if ext == ".docx":
        return extract_docx(path, max_chars=max_chars)
    if ext == ".pptx":
        return extract_pptx(path, max_chars=max_chars)
    if ext == ".xlsx":
        return extract_xlsx(path, max_chars=max_chars)
    if ext == ".eml":
        return extract_eml(path, max_chars=max_chars)
    if ext in {".txt", ".md", ".csv", ".json", ".log", ".xml", ".yaml", ".yml", ".py", ".sql"}:
        return _read_text_auto(path, max_chars=max_chars)
    return f"(暂不支持无依赖直接解析 '{ext}' 格式，可按需安装 pymupdf/pdfplumber 解析 PDF 等二进制文档)"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- CLI Commands ----
def cmd_summary(files: List[LocalWeComFile], wedrive_dirs: List[Path], as_json: bool) -> int:
    total_size = sum(f.size for f in files)
    ext_counter = Counter(f.ext or "(无扩展名)" for f in files)
    month_counter = Counter(f.month_bucket for f in files)
    source_counter = Counter(f.source for f in files)

    data = {
        "wxwork_root": str(default_wxwork_root()),
        "total_files": len(files),
        "total_size": total_size,
        "total_size_human": fmt_size(total_size),
        "by_source": dict(source_counter),
        "by_extension": dict(ext_counter.most_common()),
        "by_month": dict(sorted(month_counter.items(), reverse=True)),
        "wedrive_dirs": [str(d) for d in wedrive_dirs],
    }
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print(f"企业微信本地目录: {data['wxwork_root']}")
    print(f"有效文件总数: {data['total_files']} 个（合计 {data['total_size_human']}）")
    print(f"来源分布: 聊天接收缓存={source_counter.get('cache_file', 0)} 个, 微盘同步={source_counter.get('wedrive', 0)} 个")
    print("\n按类型分布:")
    for ext, cnt in ext_counter.most_common():
        print(f"  {ext:<8} {cnt} 个")
    print("\n按月份分布:")
    for m, cnt in sorted(month_counter.items(), reverse=True):
        print(f"  {m:<8} {cnt} 个")
    if wedrive_dirs:
        print("\n微盘本地挂载目录:")
        for d in wedrive_dirs:
            subs = [c.name for c in d.iterdir() if c.is_dir() and not c.name.startswith(".")]
            print(f"  {d}  (子空间: {', '.join(subs) if subs else '无'})")
    return 0


def _filter_files(
    files: List[LocalWeComFile],
    days: Optional[int] = None,
    exts: Optional[str] = None,
    keyword: Optional[str] = None,
) -> List[LocalWeComFile]:
    out = files
    if days is not None:
        cutoff = (datetime.now() - timedelta(days=days)).timestamp()
        out = [f for f in out if f.mtime >= cutoff]
    if exts:
        allowed = {("." + e.strip().lstrip(".").lower()) for e in exts.split(",") if e.strip()}
        out = [f for f in out if f.ext in allowed]
    if keyword:
        kw = keyword.lower()
        out = [f for f in out if kw in f.name.lower()]
    return out


def cmd_recent(files: List[LocalWeComFile], days: Optional[int], limit: int, exts: Optional[str], as_json: bool) -> int:
    matched = _filter_files(files, days=days, exts=exts)[:limit]
    if as_json:
        print(json.dumps([f.to_dict() for f in matched], ensure_ascii=False, indent=2))
        return 0
    print(f"共找到 {len(matched)} 个文件:")
    for idx, f in enumerate(matched, 1):
        print(f"{idx:2d}. [{f.mtime_str}] ({fmt_size(f.size):>8})  {f.name}")
    return 0


def cmd_search(
    files: List[LocalWeComFile],
    keyword: str,
    exts: Optional[str],
    days: Optional[int],
    in_content: bool,
    as_json: bool,
) -> int:
    pool = _filter_files(files, days=days, exts=exts)
    kw = keyword.lower()
    results = []
    for f in pool:
        name_hit = kw in f.name.lower()
        snippet = ""
        content_hit = False
        if in_content and not name_hit and f.ext in {".xlsx", ".docx", ".pptx", ".eml", ".txt", ".md", ".csv", ".json"}:
            try:
                txt = extract_file_text(f.path, max_chars=25000)
                pos = txt.lower().find(kw)
                if pos != -1:
                    content_hit = True
                    start = max(0, pos - 40)
                    end = min(len(txt), pos + len(keyword) + 80)
                    snippet = txt[start:end].replace("\n", " ")
            except Exception:
                pass
        if name_hit or content_hit:
            item = f.to_dict()
            item["match_type"] = "filename" if name_hit else "content"
            if snippet:
                item["snippet"] = snippet
            results.append(item)

    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    print(f"搜索 '{keyword}' 命中 {len(results)} 个文件:")
    for idx, item in enumerate(results, 1):
        tag = "文件名" if item["match_type"] == "filename" else "正文"
        print(f"{idx:2d}. [{tag}] [{item['mtime']}] ({item['size_human']}) {item['name']}")
        if item.get("snippet"):
            print(f"     ...{item['snippet']}...")
    return 0


def cmd_inspect(files: List[LocalWeComFile], target: str, max_chars: int) -> int:
    p = Path(target)
    if not p.exists():
        matches = [f for f in files if target.lower() in f.name.lower()]
        if not matches:
            print(f"未找到文件: {target}", file=sys.stderr)
            return 1
        p = matches[0].path
    print(f"=== 文件: {p.name} ({fmt_size(p.stat().st_size)}) ===")
    print(f"路径: {p}\n")
    print(extract_file_text(p, max_chars=max_chars))
    return 0


def cmd_dedup(files: List[LocalWeComFile], as_json: bool) -> int:
    by_size: Dict[int, List[LocalWeComFile]] = defaultdict(list)
    for f in files:
        if f.size > 0:
            by_size[f.size].append(f)

    dup_groups = []
    reclaimable = 0
    for sz, group in by_size.items():
        if len(group) < 2:
            continue
        by_hash: Dict[str, List[LocalWeComFile]] = defaultdict(list)
        for f in group:
            try:
                by_hash[sha256_file(f.path)].append(f)
            except OSError:
                continue
        for h, hgroup in by_hash.items():
            if len(hgroup) > 1:
                reclaimable += sz * (len(hgroup) - 1)
                dup_groups.append(
                    {
                        "sha256": h[:16],
                        "size": sz,
                        "size_human": fmt_size(sz),
                        "count": len(hgroup),
                        "files": [f.to_dict() for f in hgroup],
                    }
                )

    payload = {
        "duplicate_groups": len(dup_groups),
        "reclaimable_bytes": reclaimable,
        "reclaimable_human": fmt_size(reclaimable),
        "groups": dup_groups,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"重复文件组数: {len(dup_groups)} 组，可释放重复空间: {fmt_size(reclaimable)}（仅只读扫描，未删除任何文件）")
    for idx, g in enumerate(dup_groups, 1):
        print(f"\n#{idx} ({g['size_human']} x {g['count']})")
        for item in g["files"]:
            print(f"  - [{item['mtime']}] {item['name']}  ({item['path']})")
    return 0


def cmd_export(files: List[LocalWeComFile], out_dir: str, days: Optional[int], exts: Optional[str]) -> int:
    selected = _filter_files(files, days=days, exts=exts)
    dest_root = Path(out_dir).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    index_lines = [
        f"# 企业微信本地文件归档索引 ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "",
        f"共归档复制 **{len(selected)}** 个文件（原缓存目录未作任何修改）。",
        "",
        "| 月份 | 分类 | 文件名 | 大小 | 修改时间 |",
        "|---|---|---|---|---|",
    ]
    copied = 0
    for f in selected:
        cat = CATEGORY_MAP.get(f.ext, "其他")
        target_dir = dest_root / f.month_bucket / cat
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / f.name
        if target_file.exists() and target_file.stat().st_size != f.size:
            stem = target_file.stem
            target_file = target_dir / f"{stem}_{int(f.mtime)}{target_file.suffix}"
        if not target_file.exists():
            shutil.copy2(f.path, target_file)
            copied += 1
        index_lines.append(f"| {f.month_bucket} | {cat} | {target_file.name} | {fmt_size(f.size)} | {f.mtime_str} |")

    index_path = dest_root / "INDEX.md"
    index_path.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "exported": len(selected), "newly_copied": copied, "out_dir": str(dest_root), "index": str(index_path)}, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        prog="wecom_files.py",
        description="合规方案 1：企业微信本地文件缓存 & 微盘只读整理与文档解析工具（零风控、零外部依赖）",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sum = sub.add_parser("summary", help="汇总本地企微收发文件与微盘概况")
    p_sum.add_argument("--json", action="store_true")

    p_rec = sub.add_parser("recent", help="列出最近收到的文件")
    p_rec.add_argument("--days", type=int, default=None, help="仅看最近 N 天")
    p_rec.add_argument("--limit", type=int, default=20, help="最多显示条数")
    p_rec.add_argument("--ext", help="按扩展名过滤，逗号分隔，如 xlsx,docx")
    p_rec.add_argument("--json", action="store_true")

    p_sr = sub.add_parser("search", help="按文件名或正文全文检索本地企微文件")
    p_sr.add_argument("keyword", help="关键词")
    p_sr.add_argument("--ext", help="按扩展名过滤，逗号分隔")
    p_sr.add_argument("--days", type=int, default=None)
    p_sr.add_argument("--in-content", action="store_true", help="同时检索 xlsx/docx/pptx/eml/文本 内部正文")
    p_sr.add_argument("--json", action="store_true")

    p_ins = sub.add_parser("inspect", help="零依赖直接解析并预览 xlsx/docx/pptx/eml/文本 文件内容")
    p_ins.add_argument("target", help="文件完整路径或文件名关键词")
    p_ins.add_argument("--max-chars", type=int, default=4000)

    p_dup = sub.add_parser("dedup", help="只读扫描重复文件与可释放空间")
    p_dup.add_argument("--json", action="store_true")

    p_exp = sub.add_parser("export", help="按「月份/分类」安全复制归档文件并生成 INDEX.md")
    p_exp.add_argument("--out", default="exports/wecom_archive", help="归档输出目录")
    p_exp.add_argument("--days", type=int, default=None)
    p_exp.add_argument("--ext", help="按扩展名过滤")

    args = parser.parse_args(argv)
    files, wedrive_dirs = discover_files()

    if args.cmd == "summary":
        return cmd_summary(files, wedrive_dirs, args.json)
    if args.cmd == "recent":
        return cmd_recent(files, args.days, args.limit, args.ext, args.json)
    if args.cmd == "search":
        return cmd_search(files, args.keyword, args.ext, args.days, args.in_content, args.json)
    if args.cmd == "inspect":
        return cmd_inspect(files, args.target, args.max_chars)
    if args.cmd == "dedup":
        return cmd_dedup(files, args.json)
    if args.cmd == "export":
        return cmd_export(files, args.out, args.days, args.ext)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
