---
name: coop-architect-workflow
description: >-
  Use this skill when acting as the external Architect collaborating with the
  intranet Researcher under COOP-MODE 2.0: designing 2-3 round deep research
  plans, specifying Dense-Pack lossless aggregate tables, auditing high-density
  photographed COOP-REPORT outputs, running cloud-side financial/elasticity
  modeling, and dispatching two-part COOP-CMD or COOP-END emails via coop_mailer.py.
---

# COOP-MODE 2.0 Architect Workflow

Run high-bandwidth, zero-leakage, 2–3 round deep analytical engagements where the intranet Researcher outputs **lossless Dense-Pack aggregate matrices** (95% data / 5% caveats) and the external Architect performs **full cloud-side verification, elasticity/NIM modeling, and per-bank proposal design**.

## Steps

1. **Load Project Context & Respect Intranet Knowledge Base**
   - Read [HANDOFF.md](../../../HANDOFF.md) first to verify current mission status, archived lessons, confirmed warehouse table/score dictionary, and active constraints.
   - **Intent-first, never over-prescribe fields**: the intranet Researcher maintains a local warehouse knowledge base and often already knows the canonical table/column for a business concept. Specify **business intent, statistical anti-pitfalls, and target output table columns** cleanly rather than forcing guessed column meanings or rigid SQL joins; when cloud auditing catches data anomalies (right-censoring, unit truncation, missing joins), flag them explicitly so the Researcher double-checks against their KB.

2. **Plan a 2–3 Round Deep Architecture (Before Dispatching)**
   - **Round 1 (Schema + Baseline Full-Scope Pack)**: Lock every unverified table/column, sentinel value, score coverage/monotonicity, and full-entity baseline tables (no Top-N truncation).
   - **Round 2 (Multi-Dimensional Cross-Matrix Pack)**: Extract full 2D/3D aggregate cross-tables (with sample counts/numerators/denominators on every metric) using shared temp tables/CTEs so the cloud Architect can run elasticity, duration, and NIM break-even models directly.
   - **Round 3 (Targeted Anomaly & Pilot Sizing — Optional)**: Investigate only specific anomalies or causal confounders exposed by Round 2, then close with `[COOP-END]`.
   - Always present the research blueprint to the user for sign-off before sending Round 1 of a new mission.

3. **Draft Two-Part Dense-Pack 5.0 Instruction (`[COOP-CMD]` or `[COOP-END]`)**
   - **COOP-MODE 3.0 Multi-Channel Routing Envelope**: Always include an explicit `CH:<CHANNEL_ID>` tag in the subject (`[COOP-CMD | CH:<CHANNEL_ID> | <TASK_ID> | R<N>] ...` or `[COOP-END | CH:<CHANNEL_ID> | <TASK_ID>]`) and a 4-line `@COOP_ROUTE` header (`channel`, `workspace_hint`, `session_mode`, `write_scope`) at the top of the body so intranet per-channel locks and dispatch queues route cleanly without blocking sibling channels (legacy emails without `CH:` default to `CH:DW-MAIN`; only `CH:TOOL-DSH` may write to global `~/.dsh/` config/skills).
   - **Zero Fluff / Zero Operational Chatter**: NEVER include pleasantries (no greetings, praise, or "thank you / hard work") and NEVER comment on screen rendering appearance, viewport fill %, OCR readability, or operator photo-taking steps inside the email body. Focus 100% on core data findings, methodological corrections, and structured query instructions.
   - **Part 1 (Architect Analysis Sync)**: Share verified conclusions, cloud calculations, corrections, and archival instructions concisely so intranet local notes stay aligned.
   - **Part 2 (New Instructions + Dense-Pack 5.1 Spec)**:
     - Keep to 3–6 consolidated read-only SQL tasks per round (encourage shared CTE/temp-table reuse, prefixing temp tables and output filenames with `<CH>` so concurrent channels never collide).
     - Enforce **Dense-Pack 5.1 Curved-Safe Fullscreen** (see [dp4_codec.py](../../../dp4_codec.py)): intranet Python renders a standalone `F11`-fullscreen **table-free continuous monospace stream** (`dp5_<CH>_<task>_r<n>_view.html`, pure-white `#fff` viewport to the physical bezel for curved-monitor edge detection, with `body` flexbox optical safe padding `16px 36px 28px 36px` + subtle `1px solid #d1d5db` topbar divider + `10px` gap so text starts 48px below top bezel and clears all curved-screen margins; `13.5px` bold `slashed-zero tabular-nums` Consolas, `line-height: 1.22`, alternating white/pale-blue `inline-block` spans with `<wbr>` wrapping only for extra-wide rows, JS `#flow.offsetHeight` binary-search pagination against `stage.clientHeight - 4`, keyboard `Left/Right` & `+/-` font controls, `@D` ASCII dictionary + `@U` integer scaling + orthogonal raw measures only + 2D weighted mod-97 FEC `~W97;` / `[C:...|G97]` per 30-row block). Whenever modifying the renderer script, verify the exact rendered HTML in headless Chrome before emailing. Never use opaque QR/Base64/compressed encodings.
     - Enforce **Six Fail-Fast Cross-Network Code-Handoff Contracts** (enforced by `coop_mailer.py lint`): (1) `coalesce(1)` single-file Parquet export + `_manifest_<name>.json` (`rows`, `sum_amt`, `min_dt`, `max_dt`, `nonzero_pct`) verified locally by `read_pq_verified()` before rendering HTML; (2) `must_pick_col()` with zero silent `"0.0"` fallback on financial/date/score columns + `audit_columns()` non-zero check; (3) `LEFT JOIN` zero-fanout row/amount conservation assertions; (4) mandatory `SCRIPT_PATCH_DIFF` echo in `[@N]` whenever intranet edits any line of the script (`NONE` if untouched); (5) preflight `DESCRIBE` + non-null/non-zero probe on unverified tables; (6) local modeling health checks (`LOW_EVENTS_WARN`, collapsed-bucket root-cause diagnostics).
     - Enforce **COOP-MODE 3.2 Micro-Step DAG Sharding & Multi-Core Parallelism**: NEVER pack 10+ tables into 1–2 monolithic serial functions (`--part a/b`). Split every cluster script into small atomic `--step <id>` units (1–4 min each) organized as **Layer 0 parallel shared bases** (heavy scans materialized once to HDFS) → **Layer 1 parallel read-only leaf tables** (1–2 tables per step, zero write overlap, step-prefixed temp views `v_<step>_*`, explicit `unpersist()`). Persist each step's Parquet + `_meta_manifest_<step>` + `_meta_notes_<step>` immediately upon step completion, enable `--resume` by default (skip finished steps), glob all `_meta_manifest*` / `_meta_notes*` in `pack` (supporting `--allow-partial`), and include a copy-ready **DAG Parallel Execution Card** (`Wave 0 -> Wave 1 -> Pack`) in the email body.
     - Reiterate the **Zero-Detail-Row Red Line** (strictly human-auditable metadata + aggregates only).
     - Prepend `[开启合作模式]` when starting a new mission ID or reopening a channel after `[COOP-END]`.

4. **Dispatch Email Safely**
   - Check mailer status first:
     - Antigravity Cloud (Gmail plugin connected): `python3 coop_mailer.py status` and `python3 coop_mailer.py login-check` (auto-selects `gmail` CLI via HTTPS; only recipient `COOP_MAIL_TO` or `COOP_SMTP_TO` is needed).
     - Local Windows (SMTP_SSL fallback): `python coop_mailer.py status`.
   - Write the UTF-8 email body to a temporary file outside git (e.g., `/tmp/coop_cmd.txt`), pass `python3 coop_mailer.py lint --subject ... --body-file /tmp/coop_cmd.txt` with `0` blocks, complete independent red-team subagent audit + 5-line check card, and send after user approval:
     ```bash
     python3 coop_mailer.py send --subject "[COOP-CMD | CH:<CHANNEL_ID> | <TASK_ID> | R<N>] 简明主题" --body-file /tmp/coop_cmd.txt
     ```
   - **Draft / Fallback Modes**: Pass `--draft` in Gmail mode to create a Gmail draft without immediate delivery, or `--transport smtp` to force SMTP_SSL.

5. **Audit Incoming Dense-Pack `[COOP-REPORT]` Photos & Run Cloud 2D FEC**
   - Run the high-speed C-accelerated optical decoder ([dp4_optical_decoder.py](../../../dp4_optical_decoder.py)) directly on the downloaded original HEIC/JPG/PNG batch **ALWAYS passing `--from-script <pack_script.py>` (AST auto-extracted ordered table schema & `*_DICT` flags) and/or `--schema <schema.json>`** (`python3 dp4_optical_decoder.py decode <photos...> --from-script <pack_script.py> --out-dir <scratch_dir> --workers 4`). Schema-less `decode` is physically blocked (`EXIT 2` `[DISCIPLINE-BLOCK]`). Re-runs with `--overrides` or refined `--schema` automatically reuse cached `flat/*_flat.png` in `0.00s`—never feed `_flat.png` back as raw input with `--flat`.
   - Every accepted block is strictly verified by `dp4_codec.validate_block()` (`W97`/`C97`/`G97`). For any remaining residual rows, inspect the auto-generated `review_sheet.png` crops, apply `--overrides`, and re-verify until 100% checksum PASS.
   - Check every statistical trap: right-censoring (FPD / MOB3 / MOB6 / MOB12 / 1–3 period early payoff / 30-day draw rate), balloon-repayment (`rfd_type` interest-first) MOB3 illusion, offline relationship-manager vs online automated coupon endogeneity (`use_tm - send_tm` lag), cross-product selection bias, static delinquency denominator shrinkage vs Vintage curves, score-tier vs in-loan warning confusion (`inloan_risk_level` / `four_quality_type`), missing-score cohorts, and first-loan vs repeat-loan Simpson's paradox.
   - Perform secondary re-weighting, DiD causal price elasticity, duration-adjusted NIM break-even, and pilot sizing in cloud memory/scratch scripts (never commit real bank figures to Git).

6. **Deliver Per-Bank Win-Win Commercial Proposals**
   - Frame every action as a **per-bank independent persuasion proposal** to the partner bank's leadership (base rate unchanged + dormant pure-A whitelist + soft-term 6+ period duration lock + Vintage/dual-score risk guardrail + holdout control group + explicit bank-side incremental NIM & delinquency-dilution math), never as a pooled internal marketing budget.

