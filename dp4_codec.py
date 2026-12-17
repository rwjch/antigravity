#!/usr/bin/env python3
"""
Dense-Pack 4.0 Optical Data Bus Codec (Zero External Dependencies).

Designed for transparent, human-auditable, high-density aggregate tables
transmitted from an intranet monitor to a cloud Vision/Python analyst:
- Pure Python 3 standard library only (runs identically on Windows & Linux).
- Generates a standalone high-contrast multi-column HTML viewer (`dp4_view.html`)
  with pure-white background, bold monospace font, subtle 3-column color anchors,
  1px grid borders (no comma/pipe delimiter waste), keyboard pagination (Left/Right),
  and 2D weighted mod-97 Forward Error Correction (W97 row + C97 column + G97 corner).
- Also provides `validate_block()` for cloud-side mathematical verification and
  exact `(row, col)` error pinpointing / mod-97 residual recovery.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any

MOD = 97
NA_SENTINEL = 53  # Distinct from 0 so misreading '-' as '0' is caught by W97/C97.
DEFAULT_BLOCK_ROWS = 25


def _cell_int(val: Any) -> int:
    if val is None or val == "" or val == "-":
        return NA_SENTINEL
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if s in ("", "-", "NA", "null", "None"):
        return NA_SENTINEL
    try:
        return int(s)
    except ValueError:
        # Deterministic ASCII checksum for short categorical codes (e.g., 'A', 'Q5', '2610').
        acc = 0
        for idx, ch in enumerate(s, start=1):
            acc = (acc + idx * ord(ch)) % MOD
        return acc


def _fmt_cell(val: Any) -> str:
    if val is None or val == "":
        return "-"
    return str(val).strip() or "-"


def compute_block_checksums(rows: list[list[Any]]) -> tuple[list[int], list[int], int]:
    """Compute W97 per row, C97 per column, and G97 corner checksum for a block (<=96 rows/cols)."""
    if not rows:
        return [], [], 0
    ncols = len(rows[0])
    if len(rows) >= MOD or ncols >= MOD:
        raise ValueError(f"Block dimensions must be < {MOD} (got {len(rows)}x{ncols}); split into sub-blocks.")

    w97: list[int] = []
    c97 = [0] * ncols
    for i, row in enumerate(rows, start=1):
        if len(row) != ncols:
            raise ValueError(f"Row {i} length mismatch: expected {ncols}, got {len(row)}")
        r_acc = 0
        for j, val in enumerate(row, start=1):
            v = _cell_int(val)
            r_acc = (r_acc + j * v) % MOD
            c97[j - 1] = (c97[j - 1] + i * v) % MOD
        w97.append(r_acc)

    g97 = sum(i * w for i, w in enumerate(w97, start=1)) % MOD
    return w97, c97, g97


def validate_block(
    rows: list[list[Any]],
    printed_w97: list[int],
    printed_c97: list[int],
    printed_g97: int | None = None,
) -> dict[str, Any]:
    """
    Validate parsed matrix against printed W97/C97/G97 checksums.
    If exactly 1 cell was misread, pinpoints exact (row_1idx, col_1idx) and computes
    signed mod-97 residual delta for immediate verification/auto-correction.
    """
    calc_w, calc_c, calc_g = compute_block_checksums(rows)
    bad_rows = [
        (i, (calc_w[i - 1] - printed_w97[i - 1]) % MOD)
        for i in range(1, len(rows) + 1)
        if (calc_w[i - 1] - printed_w97[i - 1]) % MOD != 0
    ]
    bad_cols = [
        (j, (calc_c[j - 1] - printed_c97[j - 1]) % MOD)
        for j in range(1, len(printed_c97) + 1)
        if (calc_c[j - 1] - printed_c97[j - 1]) % MOD != 0
    ]
    g_ok = True if printed_g97 is None else (calc_g == printed_g97 % MOD)

    result: dict[str, Any] = {
        "ok": not bad_rows and not bad_cols and g_ok,
        "bad_rows": bad_rows,
        "bad_cols": bad_cols,
        "g97_ok": g_ok,
        "single_cell_pinpoint": None,
    }

    if len(bad_rows) == 1 and len(bad_cols) == 1:
        r_idx, dw = bad_rows[0]
        c_idx, dc = bad_cols[0]
        inv_c = pow(c_idx, -1, MOD)
        inv_r = pow(r_idx, -1, MOD)
        delta_from_row = (dw * inv_c) % MOD
        delta_from_col = (dc * inv_r) % MOD
        consistent = delta_from_row == delta_from_col
        signed_delta = delta_from_row - MOD if delta_from_row > MOD // 2 else delta_from_row
        parsed_val = rows[r_idx - 1][c_idx - 1]
        suggested = None
        if consistent and isinstance(parsed_val, int):
            suggested = parsed_val - signed_delta
        result["single_cell_pinpoint"] = {
            "row": r_idx,
            "col": c_idx,
            "consistent": consistent,
            "parsed_value": parsed_val,
            "delta_mod97": delta_from_row,
            "signed_delta": signed_delta,
            "suggested_int_value": suggested,
        }
    return result


def _render_table_block_html(
    title: str,
    meta: str,
    headers: list[str],
    rows: list[list[Any]],
    start_row_num: int = 1,
) -> str:
    w97, c97, g97 = compute_block_checksums(rows)
    ncols = len(headers)

    def col_cls(j0: int) -> str:
        return "cg1" if (j0 // 3) % 2 == 1 else "cg0"

    head_cells = ['<th class="rn">#</th>'] + [
        f'<th class="{col_cls(j)}">{html.escape(h)}</th>' for j, h in enumerate(headers)
    ] + ['<th class="chk">W</th>']

    body_lines: list[str] = []
    for idx, (row, wv) in enumerate(zip(rows, w97)):
        rnum = start_row_num + idx
        zcls = "z1" if idx % 2 == 1 else "z0"
        tds = [f'<td class="rn">{rnum}</td>']
        for j, val in enumerate(row):
            tds.append(f'<td class="{col_cls(j)}">{html.escape(_fmt_cell(val))}</td>')
        tds.append(f'<td class="chk">{wv:02d}</td>')
        body_lines.append(f'<tr class="{zcls}">{"".join(tds)}</tr>')

    foot_cells = ['<td class="rn chk">C</td>'] + [
        f'<td class="chk">{cv:02d}</td>' for cv in c97
    ] + [f'<td class="chk g97">{g97:02d}</td>']

    meta_html = f' <span class="meta">{html.escape(meta)}</span>' if meta else ""
    return (
        '<div class="blk">'
        f'<div class="btitle">{html.escape(title)}{meta_html}</div>'
        '<table>'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(body_lines)}</tbody>'
        f'<tfoot><tr>{"".join(foot_cells)}</tr></tfoot>'
        '</table>'
        '</div>'
    )


def render_dp4_html(
    mission_title: str,
    dictionaries: list[str],
    tables: list[dict[str, Any]],
    notes: list[str] | None = None,
    *,
    columns_per_page: int = 2,
    rows_per_block: int = DEFAULT_BLOCK_ROWS,
    blocks_per_page: int = 6,
) -> str:
    """
    Render a standalone zero-dependency full-screen HTML viewer (`dp4_view.html`).

    Each entry in `tables`:
      {"id": "T1.1", "title": "全量机构底盘", "meta": "U:户,万,bp", "headers": [...], "rows": [[...], ...]}
    """
    blocks: list[str] = []
    for tbl in tables:
        tid = tbl.get("id", "T")
        ttitle = tbl.get("title", "")
        meta = tbl.get("meta", "")
        headers = tbl["headers"]
        all_rows = tbl["rows"]
        if not all_rows:
            continue
        total_chunks = (len(all_rows) + rows_per_block - 1) // rows_per_block
        for chunk_idx in range(total_chunks):
            start = chunk_idx * rows_per_block
            chunk = all_rows[start : start + rows_per_block]
            part_tag = f" ({chunk_idx + 1}/{total_chunks})" if total_chunks > 1 else ""
            blocks.append(
                _render_table_block_html(
                    f"[{tid}{part_tag}] {ttitle}",
                    meta,
                    headers,
                    chunk,
                    start_row_num=start + 1,
                )
            )

    if notes:
        note_items = "".join(f"<div>{html.escape(n)}</div>" for n in notes)
        blocks.append(f'<div class="blk notes"><div class="btitle">[NOTES | 口径与异常]</div>{note_items}</div>')

    pages: list[list[str]] = [
        blocks[i : i + blocks_per_page] for i in range(0, max(len(blocks), 1), blocks_per_page)
    ]
    total_pages = len(pages)
    dict_html = "".join(f'<div class="dline">{html.escape(d)}</div>' for d in dictionaries)

    page_divs: list[str] = []
    for p_idx, p_blocks in enumerate(pages, start=1):
        active = " active" if p_idx == 1 else ""
        page_divs.append(
            f'<section class="page{active}" data-page="{p_idx}">'
            '<header class="topbar">'
            f'<div class="mtitle">{html.escape(mission_title)}</div>'
            f'<div class="pnav">PAGE {p_idx}/{total_pages} | F11全屏 | ←/→翻页 | 1/2/3栏 | +/-字号 | MOD97-2D-FEC</div>'
            '</header>'
            f'<div class="dictbox">{dict_html}</div>'
            f'<div class="grid cols-{columns_per_page}">{"".join(p_blocks)}</div>'
            '</section>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(mission_title)} - Dense-Pack 4.0</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--fs:11px}}
body{{background:#fff;color:#000;font-family:Consolas,"JetBrains Mono","Courier New",monospace;font-size:var(--fs);line-height:1.14;padding:4px 6px}}
.page{{display:none}}
.page.active{{display:block}}
.topbar{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #000;padding-bottom:2px;margin-bottom:3px;font-weight:700;font-size:calc(var(--fs) + 1px)}}
.pnav{{font-size:var(--fs);background:#000;color:#fff;padding:1px 6px}}
.dictbox{{border:1px solid #000;background:#f7f7f7;padding:2px 5px;margin-bottom:4px;font-size:calc(var(--fs) - 0.5px);font-weight:600;word-break:break-all}}
.dline{{margin:1px 0}}
.grid{{column-gap:8px}}
.grid.cols-1{{column-count:1}}
.grid.cols-2{{column-count:2}}
.grid.cols-3{{column-count:3}}
.blk{{break-inside:avoid;margin-bottom:5px;border:1px solid #000}}
.btitle{{background:#111;color:#fff;font-weight:700;padding:1px 4px;font-size:calc(var(--fs) - 0.5px)}}
.btitle .meta{{font-weight:400;color:#dbeafe;margin-left:4px}}
table{{width:100%;border-collapse:collapse;table-layout:auto;font-variant-numeric:tabular-nums}}
th,td{{border:1px solid #888;padding:0 2px;text-align:right;white-space:nowrap;font-weight:600;letter-spacing:0.2px}}
th{{background:#e5e7eb;color:#000;font-weight:700;text-align:center;border-bottom:1.5px solid #000}}
td.cg1,th.cg1{{background:#eef4ff}}
tr.z1 td.cg0{{background:#f9fafb}}
tr.z1 td.cg1{{background:#e4edff}}
td.rn,th.rn{{background:#f3f4f6;color:#111;text-align:center;font-weight:700;border-right:1.5px solid #000}}
td.chk,th.chk{{background:#fef3c7;color:#000;font-weight:700;border-left:1.5px solid #000}}
tfoot td{{border-top:1.5px solid #000}}
td.g97{{background:#000;color:#fff}}
.notes{{padding:3px 5px;font-size:calc(var(--fs) - 0.5px);font-weight:600;background:#fffbeb}}
</style>
</head>
<body>
{"".join(page_divs)}
<script>
(function(){{
  var pages = Array.from(document.querySelectorAll('.page'));
  var grids = Array.from(document.querySelectorAll('.grid'));
  var cur = 0, fs = 11;
  function show(i){{
    cur = Math.max(0, Math.min(pages.length - 1, i));
    pages.forEach(function(p, idx){{ p.classList.toggle('active', idx === cur); }});
  }}
  function setCols(n){{
    grids.forEach(function(g){{ g.className = 'grid cols-' + n; }});
  }}
  document.addEventListener('keydown', function(e){{
    if(e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown'){{ e.preventDefault(); show(cur + 1); }}
    if(e.key === 'ArrowLeft' || e.key === 'PageUp'){{ e.preventDefault(); show(cur - 1); }}
    if(e.key === '1' || e.key === '2' || e.key === '3'){{ setCols(e.key); }}
    if(e.key === '+' || e.key === '='){{ fs = Math.min(15, fs + 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); }}
    if(e.key === '-' || e.key === '_'){{ fs = Math.max(8.5, fs - 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); }}
  }});
}})();
</script>
</body>
</html>
"""


def write_dp4_html(out_path: str | Path, *args: Any, **kwargs: Any) -> Path:
    target = Path(out_path)
    target.write_text(render_dp4_html(*args, **kwargs), encoding="utf-8")
    return target


def self_test() -> int:
    sample_rows = [
        [3, 2610, 14, 185, 158, 1240, 21, 58, 682, 645],
        [3, 2611, 13, 172, 149, 1215, 19, 60, 685, 649],
        [3, 2612, 15, 190, 165, 1260, 22, 55, 680, None],
    ]
    w97, c97, g97 = compute_block_checksums(sample_rows)
    ok_res = validate_block(sample_rows, w97, c97, g97)
    assert ok_res["ok"] is True, f"Expected clean pass, got {ok_res}"

    # Simulate single-cell OCR error: row 2 col 6 (1215 -> 1245, delta = +30)
    corrupted = [list(r) for r in sample_rows]
    corrupted[1][5] = 1245
    err_res = validate_block(corrupted, w97, c97, g97)
    assert err_res["ok"] is False
    pin = err_res["single_cell_pinpoint"]
    assert pin is not None and pin["row"] == 2 and pin["col"] == 6 and pin["consistent"] is True
    assert pin["suggested_int_value"] == 1215, f"Auto-correct mismatch: {pin}"

    # Simulate '-' misread as 0 at row 3 col 10
    na_err = [list(r) for r in sample_rows]
    na_err[2][9] = 0
    na_res = validate_block(na_err, w97, c97, g97)
    assert na_res["ok"] is False and na_res["single_cell_pinpoint"]["row"] == 3 and na_res["single_cell_pinpoint"]["col"] == 10

    # Simulate adjacent column swap (row 1 col 7 and col 8 swapped)
    swapped = [list(r) for r in sample_rows]
    swapped[0][6], swapped[0][7] = swapped[0][7], swapped[0][6]
    swap_res = validate_block(swapped, w97, c97, g97)
    assert swap_res["ok"] is False and len(swap_res["bad_rows"]) == 1 and len(swap_res["bad_cols"]) == 2

    # Verify HTML rendering smoke test
    doc = render_dp4_html(
        "DP4-SELFTEST",
        ["@B 0=BankA 3=BankB | @U 额=百万 率=bp"],
        [{"id": "T0", "title": "Smoke", "meta": "U:int", "headers": [f"c{i}" for i in range(1, 11)], "rows": sample_rows}],
        notes=["self-test only"],
    )
    assert "MOD97-2D-FEC" in doc and "class=\"chk g97\"" in doc

    print(
        json.dumps(
            {
                "ok": True,
                "mod": MOD,
                "tests": ["clean_pass", "single_cell_pinpoint_and_autocorrect", "na_vs_zero_detection", "col_swap_detection", "html_render"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "self-test":
        raise SystemExit(self_test())
    print("Usage: python3 dp4_codec.py self-test")
    raise SystemExit(0)
