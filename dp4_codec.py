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
DEFAULT_BLOCK_ROWS = 40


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
        '<table>'
        f'<caption class="btitle">{html.escape(title)}{meta_html}</caption>'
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
    rows_per_block: int = DEFAULT_BLOCK_ROWS,
    font_size_px: float = 10.5,
    # Kept for backward API compatibility with v4.0 callers (auto-packed in v4.1 JS)
    columns_per_page: int | None = None,
    blocks_per_page: int | None = None,
) -> str:
    """
    Render a standalone zero-dependency viewport-adaptive tight-pack HTML viewer (`dp4_view.html`).

    v4.1 eliminates all whitespace waste on 16:9 and 21:9 ultrawide monitors:
    - `table { width: auto }` tightly hugs integer cell widths (4x narrower than width:100%).
    - `<caption>` wraps block titles strictly to the table's exact column width (never stretches cells).
    - Dictionaries join inline with `;` and render ONCE on Page 1 (never repeated per page).
    - JS greedily packs blocks top-to-bottom, column-by-column into the exact live `window.innerWidth x innerHeight`
      on load, F11 fullscreen resize, and `+/-` font-size tweaks — 95%+ pixel utilization, zero scrollbars!
    """
    _ = (columns_per_page, blocks_per_page)
    blocks: list[str] = []

    if dictionaries:
        joined = " ; ".join(d.strip() for d in dictionaries if d and d.strip())
        if joined:
            blocks.append(
                '<div class="blk dictblk">'
                '<div class="btitle">[@D 全局字典 | 仅首页]</div>'
                f'<div class="dbody">{html.escape(joined)}</div>'
                '</div>'
            )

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
            part_tag = f" {chunk_idx + 1}/{total_chunks}" if total_chunks > 1 else ""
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
        joined_notes = " ; ".join(n.strip() for n in notes if n and n.strip())
        if joined_notes:
            blocks.append(
                '<div class="blk notes">'
                '<div class="btitle">[NOTES | 口径与异常]</div>'
                f'<div class="dbody">{html.escape(joined_notes)}</div>'
                '</div>'
            )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(mission_title)} - Dense-Pack 4.1</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--fs:{font_size_px}px}}
html,body{{width:100%;height:100%;overflow:hidden;background:#fff;color:#000;font-family:Consolas,"JetBrains Mono","Courier New",monospace;font-size:var(--fs);line-height:1.08}}
.topbar{{display:flex;justify-content:space-between;align-items:center;height:20px;padding:0 5px;border-bottom:1.5px solid #000;font-weight:700;font-size:11px;background:#fff}}
.pnav{{background:#000;color:#fff;padding:0 6px;font-size:10.5px}}
#stage{{display:flex;align-items:flex-start;gap:4px;padding:3px 4px;height:calc(100vh - 20px);width:100vw;overflow:hidden}}
.col{{display:flex;flex-direction:column;gap:3px;flex:0 0 auto;align-items:flex-start}}
.blk{{width:fit-content;border:1px solid #000;background:#fff}}
.dictblk,.notes{{max-width:440px}}
.dbody{{padding:2px 4px;font-size:calc(var(--fs) - 0.5px);font-weight:600;line-height:1.14;word-break:break-all;background:#f7f7f7}}
.notes .dbody{{background:#fffbeb}}
.btitle{{caption-side:top;text-align:left;background:#111;color:#fff;font-weight:700;padding:0 3px;font-size:calc(var(--fs) - 0.5px);line-height:1.12;word-break:break-all}}
.btitle .meta{{font-weight:400;color:#dbeafe;margin-left:3px}}
table{{width:auto;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{border:1px solid #888;padding:0 2px;text-align:right;white-space:nowrap;font-weight:600;letter-spacing:0.1px}}
th{{background:#e5e7eb;color:#000;font-weight:700;text-align:center;border-bottom:1.5px solid #000}}
td.cg1,th.cg1{{background:#eef4ff}}
tr.z1 td.cg0{{background:#f9fafb}}
tr.z1 td.cg1{{background:#e4edff}}
td.rn,th.rn{{background:#f3f4f6;color:#111;text-align:center;font-weight:700;border-right:1.5px solid #000}}
td.chk,th.chk{{background:#fef3c7;color:#000;font-weight:700;border-left:1.5px solid #000}}
tfoot td{{border-top:1.5px solid #000}}
td.g97{{background:#000;color:#fff}}
#pool{{position:fixed;left:-99999px;top:0;visibility:hidden;display:flex;flex-direction:column;align-items:flex-start}}
</style>
</head>
<body>
<header class="topbar">
  <div class="mtitle">{html.escape(mission_title)}</div>
  <div class="pnav" id="pnav">PACKING...</div>
</header>
<main id="stage"></main>
<div id="pool">{"".join(blocks)}</div>
<script>
(function(){{
  var pool = document.getElementById('pool');
  var stage = document.getElementById('stage');
  var pnav = document.getElementById('pnav');
  var allBlocks = Array.from(pool.children);
  var pages = [];
  var cur = 0;
  var fs = {font_size_px};

  function repack(){{
    stage.innerHTML = '';
    allBlocks.forEach(function(b){{ pool.appendChild(b); }});
    var maxW = Math.max(320, window.innerWidth - 10);
    var maxH = Math.max(240, window.innerHeight - 28);
    var colGap = 4, rowGap = 3;
    pages = [];
    var pageCols = [], colItems = [], colW = 0, colH = 0, usedW = 0;

    function flushCol(){{
      if(!colItems.length) return;
      pageCols.push(colItems);
      usedW += (pageCols.length > 1 ? colGap : 0) + colW;
      colItems = []; colW = 0; colH = 0;
    }}
    function flushPage(){{
      flushCol();
      if(pageCols.length){{ pages.push(pageCols); pageCols = []; usedW = 0; }}
    }}

    allBlocks.forEach(function(b){{
      var rect = b.getBoundingClientRect();
      var bw = Math.ceil(rect.width), bh = Math.ceil(rect.height);
      var nextH = colItems.length ? (colH + rowGap + bh) : bh;
      if(colItems.length && nextH > maxH){{
        flushCol();
      }}
      var nextW = pageCols.length ? (usedW + colGap + Math.max(colW, bw)) : Math.max(colW, bw);
      if(pageCols.length && nextW > maxW){{
        flushPage();
      }}
      colItems.push(b);
      colW = Math.max(colW, bw);
      colH = colItems.length > 1 ? (colH + rowGap + bh) : bh;
    }});
    flushPage();
    if(!pages.length) pages = [[]];
    if(cur >= pages.length) cur = pages.length - 1;
    renderPage();
  }}

  function renderPage(){{
    stage.innerHTML = '';
    var cols = pages[cur] || [];
    var rowCount = 0;
    cols.forEach(function(items){{
      var cdiv = document.createElement('div');
      cdiv.className = 'col';
      items.forEach(function(b){{
        cdiv.appendChild(b);
        rowCount += b.querySelectorAll('tbody tr').length;
      }});
      stage.appendChild(cdiv);
    }});
    pnav.textContent = 'PAGE ' + (cur + 1) + '/' + pages.length + ' | ' + cols.length + '栏 ' + rowCount + '行 | F11全屏 | ←/→翻页 | +/-字号(' + fs.toFixed(1) + 'px) | MOD97-2D';
  }}

  var resizeTimer = null;
  window.addEventListener('resize', function(){{
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(repack, 80);
  }});
  document.addEventListener('keydown', function(e){{
    if(e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown'){{ e.preventDefault(); cur = Math.min(pages.length - 1, cur + 1); renderPage(); }}
    if(e.key === 'ArrowLeft' || e.key === 'PageUp'){{ e.preventDefault(); cur = Math.max(0, cur - 1); renderPage(); }}
    if(e.key === '+' || e.key === '='){{ fs = Math.min(15, fs + 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); repack(); }}
    if(e.key === '-' || e.key === '_'){{ fs = Math.max(8, fs - 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); repack(); }}
  }});
  repack();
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
        ["@B 0=BankA", "@B 3=BankB", "@U 额=百万 率=bp"],
        [{"id": "T0", "title": "Smoke", "meta": "U:int", "headers": [f"c{i}" for i in range(1, 11)], "rows": sample_rows}],
        notes=["self-test only"],
    )
    assert "MOD97-2D" in doc and "class=\"chk g97\"" in doc and "width:auto" in doc and "<caption class=\"btitle\">" in doc

    print(
        json.dumps(
            {
                "ok": True,
                "mod": MOD,
                "version": "4.1-tight-pack",
                "tests": ["clean_pass", "single_cell_pinpoint_and_autocorrect", "na_vs_zero_detection", "col_swap_detection", "html_render_v41"],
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
