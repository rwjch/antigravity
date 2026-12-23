#!/usr/bin/env python3
"""
Dense-Pack 5.0 Table-Free Continuous Stream Optical Data Bus Codec (Zero External Dependencies).

Designed for transparent, human-auditable, ultra-high-density aggregate tables
transmitted from an intranet monitor to a cloud Vision/Python analyst:
- Pure Python 3 standard library only (runs identically on Windows & Linux).
- Generates a standalone high-contrast table-free continuous stream HTML viewer
  with pure-white background, bold monospace font (13.5px Chrome-verified after
  upload downscale), alternating white/pale-blue record spans, comma-boundary
  `<wbr>` wrapping (zero mid-number splits), JS exact-height binary-search
  pagination (~98-99% viewport fill, zero half-screen blanks), keyboard
  pagination (Left/Right) & font-size hotkeys (+/-), and 2D weighted mod-97
  Forward Error Correction (W97 row + C97 column + G97 corner).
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
DEFAULT_BLOCK_ROWS = 30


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


def _esc_cell_html(val: Any) -> str:
    s = html.escape(_fmt_cell(val))
    if s.startswith("-") and len(s) > 1:
        return f'<span class="v">{s}</span>'
    return s


def _render_stream_tokens(
    tid: str,
    title: str,
    meta: str,
    headers: list[str],
    all_rows: list[list[Any]],
    rows_per_block: int = DEFAULT_BLOCK_ROWS,
) -> list[str]:
    """Emit compact inline-block stream tokens (zero HTML table whitespace, zero mid-row splits unless >130 chars) with 2D Mod-97 FEC."""
    tokens: list[str] = []
    hdr_html = ",<wbr>".join(html.escape(h) for h in headers)
    meta_part = f"|<wbr>{html.escape(meta)}" if meta else ""
    tokens.append(
        f'<span class="thdr">[{html.escape(tid)} {html.escape(title)}{meta_part}|<wbr>{hdr_html}]</span>'
    )
    total_chunks = (len(all_rows) + rows_per_block - 1) // rows_per_block
    for chunk_idx in range(total_chunks):
        start = chunk_idx * rows_per_block
        chunk = all_rows[start : start + rows_per_block]
        w97, c97, g97 = compute_block_checksums(chunk)
        for offset, (row, wv) in enumerate(zip(chunk, w97)):
            rnum = start + offset + 1
            cls = "r1" if (rnum % 2 == 0) else "r0"
            raw_vals = ",".join(_fmt_cell(v) for v in row)
            if len(raw_vals) > 130:
                vals_html = ",<wbr>".join(_esc_cell_html(v) for v in row)
                tokens.append(
                    f'<span class="{cls} rw"><b class="rn">{rnum}:</b>{vals_html}<b class="w">~{wv:02d};</b></span>'
                )
            else:
                tokens.append(
                    f'<span class="{cls}"><b class="rn">{rnum}:</b>{html.escape(raw_vals)}<b class="w">~{wv:02d};</b></span>'
                )
        c_html = ",".join(f"{cv:02d}" for cv in c97)
        tokens.append(
            f'<span class="cchk">[C{start+1}-{start+len(chunk)}:{c_html}|G{g97:02d}]</span>'
        )
    return tokens


def render_dp4_html(
    mission_title: str,
    dictionaries: list[str],
    tables: list[dict[str, Any]],
    notes: list[str] | None = None,
    *,
    rows_per_block: int = DEFAULT_BLOCK_ROWS,
    font_size_px: float = 13.5,
    # Backward-compatible ignored kwargs
    columns_per_page: int | None = None,
    blocks_per_page: int | None = None,
) -> str:
    """
    Render a Dense-Pack 5.1 Curved-Safe Fullscreen table-free continuous monospace stream viewer.

    Keeps full-viewport #fff background right up to the physical monitor bezel in F11 fullscreen
    (giving curved-screen dewarping a sharp white/black boundary), while insetting the content
    zone via body flexbox safe margins (16px top / 36px left-right / 28px bottom + 22px subtle
    topbar + 10px gap -> data starts 48px below top bezel) so curved-edge shadows and vignette
    never corrupt boundary lines or row numbers.
    """
    _ = (columns_per_page, blocks_per_page)
    tokens: list[str] = []

    if dictionaries:
        joined = " ; ".join(d.strip() for d in dictionaries if d and d.strip())
        if joined:
            tokens.append(f'<span class="dict">[@D] {html.escape(joined)}</span>')

    for tbl in tables:
        rows = tbl.get("rows") or []
        if not rows:
            continue
        tokens.extend(
            _render_stream_tokens(
                tbl.get("id", "T"),
                tbl.get("title", ""),
                tbl.get("meta", ""),
                tbl["headers"],
                rows,
                rows_per_block=rows_per_block,
            )
        )

    if notes:
        joined_notes = " ; ".join(n.strip() for n in notes if n and n.strip())
        if joined_notes:
            tokens.append(f'<span class="notes">[NOTES] {html.escape(joined_notes)}</span>')

    # Pass raw token HTML strings safely via JSON for fast O(N log N) JS exact-height binary-search pagination
    tokens_json = json.dumps(tokens, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(mission_title)} - Dense-Pack 5.1 Stream</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--fs:{font_size_px}px;--pad-t:16px;--pad-x:36px;--pad-b:28px}}
html,body{{width:100%;height:100%;overflow:hidden;background:#fff;color:#000;font-family:Consolas,"JetBrains Mono","Courier New",monospace;font-variant-numeric:slashed-zero tabular-nums;letter-spacing:0.3px;font-size:var(--fs);line-height:1.22}}
body{{padding:var(--pad-t) var(--pad-x) var(--pad-b) var(--pad-x);display:flex;flex-direction:column}}
.topbar{{flex:0 0 22px;display:flex;justify-content:space-between;align-items:center;height:22px;padding:0 4px;margin-bottom:10px;border-bottom:1px solid #d1d5db;font-weight:700;font-size:11.5px;background:#fff;color:#374151}}
.pnav{{background:#f3f4f6;color:#111;border:1px solid #d1d5db;padding:0 6px;font-size:11px;border-radius:2px}}
#stage{{flex:1 1 auto;width:100%;min-height:0;overflow:hidden;word-break:normal;overflow-wrap:break-word;text-align:left}}
#flow{{display:block;width:100%}}
.r0,.r1{{display:inline-block;white-space:nowrap;max-width:100%;font-weight:600;padding:0 2px;margin:0 5px 1px 0;border-radius:1px}}
.rw{{display:inline;white-space:normal}}
.v,.rn,.w{{white-space:nowrap}}
.dict{{display:inline;background:#f3f4f6;font-weight:600;padding:0 3px;margin-right:4px;overflow-wrap:break-word}}
.thdr{{display:inline;background:#111;color:#fff;font-weight:700;padding:1px 5px;margin:0 12px 0 4px}}
.r0{{background:#fff}}
.r1{{background:#e6f0ff}}
.rn{{color:#1d4ed8;font-weight:700}}
.w{{background:#fef3c7;color:#000;font-weight:700}}
.cchk{{display:inline-block;white-space:nowrap;background:#fde68a;color:#000;font-weight:700;padding:0 3px;margin:0 5px 1px 0}}
.notes{{display:inline;background:#fffbeb;font-weight:600;padding:0 3px;margin-left:2px;overflow-wrap:break-word}}
</style>
</head>
<body>
<header class="topbar">
  <div>{html.escape(mission_title)}</div>
  <div class="pnav" id="pnav">PACKING...</div>
</header>
<main id="stage"><div id="flow"></div></main>
<script>
(function(){{
  var TOKENS = {tokens_json};
  var stage = document.getElementById('stage');
  var flow = document.getElementById('flow');
  var pnav = document.getElementById('pnav');
  var pages = [];
  var cur = 0;
  var fs = {font_size_px};

  function repack(){{
    var maxH = Math.max(20, stage.clientHeight - 4);
    pages = [];
    var i = 0, n = TOKENS.length;
    while(i < n){{
      // Binary search largest slice [i..hi] whose rendered #flow height <= maxH
      var lo = i + 1, hi = n, best = i + 1;
      var step = 16;
      while(i + step < n){{
        flow.innerHTML = TOKENS.slice(i, i + step).join(' ');
        if(flow.offsetHeight <= maxH){{ lo = i + step; best = lo; step *= 2; }}
        else {{ hi = Math.min(n, i + step); break; }}
      }}
      while(lo <= hi){{
        var mid = (lo + hi) >> 1;
        flow.innerHTML = TOKENS.slice(i, mid).join(' ');
        if(flow.offsetHeight <= maxH){{ best = mid; lo = mid + 1; }}
        else {{ hi = mid - 1; }}
      }}
      pages.push([i, best]);
      i = best;
    }}
    if(!pages.length) pages = [[0, 0]];
    if(cur >= pages.length) cur = pages.length - 1;
    renderPage();
  }}

  function renderPage(){{
    var sl = pages[cur] || [0, 0];
    var slice = TOKENS.slice(sl[0], sl[1]);
    flow.innerHTML = slice.join(' ');
    var recs = flow.querySelectorAll('.r0,.r1').length;
    var fill = stage.clientHeight ? Math.min(100, Math.round((flow.offsetHeight / stage.clientHeight) * 100)) : 0;
    pnav.textContent = 'PAGE ' + (cur + 1) + '/' + pages.length + ' | ' + recs + '行 | 填满' + fill + '% | F11全屏 | ←/→翻页 | +/-字号(' + fs.toFixed(1) + 'px) | DP5.1-MOD97';
  }}

  var rt = null;
  window.addEventListener('resize', function(){{ clearTimeout(rt); rt = setTimeout(repack, 80); }});
  document.addEventListener('keydown', function(e){{
    if(e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown'){{ e.preventDefault(); cur = Math.min(pages.length - 1, cur + 1); renderPage(); }}
    if(e.key === 'ArrowLeft' || e.key === 'PageUp'){{ e.preventDefault(); cur = Math.max(0, cur - 1); renderPage(); }}
    if(e.key === '+' || e.key === '='){{ fs = Math.min(18, fs + 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); repack(); }}
    if(e.key === '-' || e.key === '_'){{ fs = Math.max(10, fs - 0.5); document.documentElement.style.setProperty('--fs', fs + 'px'); repack(); }}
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

    corrupted = [list(r) for r in sample_rows]
    corrupted[1][5] = 1245
    err_res = validate_block(corrupted, w97, c97, g97)
    assert err_res["ok"] is False
    pin = err_res["single_cell_pinpoint"]
    assert pin is not None and pin["row"] == 2 and pin["col"] == 6 and pin["consistent"] is True
    assert pin["suggested_int_value"] == 1215, f"Auto-correct mismatch: {pin}"

    na_err = [list(r) for r in sample_rows]
    na_err[2][9] = 0
    na_res = validate_block(na_err, w97, c97, g97)
    assert na_res["ok"] is False and na_res["single_cell_pinpoint"]["row"] == 3 and na_res["single_cell_pinpoint"]["col"] == 10

    swapped = [list(r) for r in sample_rows]
    swapped[0][6], swapped[0][7] = swapped[0][7], swapped[0][6]
    swap_res = validate_block(swapped, w97, c97, g97)
    assert swap_res["ok"] is False and len(swap_res["bad_rows"]) == 1 and len(swap_res["bad_cols"]) == 2

    doc = render_dp4_html(
        "DP51-SELFTEST",
        ["@B 0=BankA", "@B 3=BankB", "@U 额=百万 率=bp"],
        [{"id": "T0", "title": "Smoke", "meta": "U:int", "headers": [f"c{i}" for i in range(1, 11)], "rows": sample_rows}],
        notes=["self-test only"],
    )
    assert "DP5.1-MOD97" in doc and "<table" not in doc and "cchk" in doc and "offsetHeight" in doc and "--pad-x:36px" in doc

    print(
        json.dumps(
            {
                "ok": True,
                "mod": MOD,
                "version": "5.1-curved-safe-fullscreen",
                "tests": ["clean_pass", "single_cell_pinpoint_and_autocorrect", "na_vs_zero_detection", "col_swap_detection", "table_free_stream_render"],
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
