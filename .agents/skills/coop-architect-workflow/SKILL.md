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

1. **Load Project Context & Verify Dictionary**
   - Read [HANDOFF.md](../../../HANDOFF.md) first to verify current mission status, archived lessons, confirmed warehouse table/score dictionary, and active constraints.
   - Never assume undocumented intranet table/column meanings; ask the Researcher to inspect and confirm in Round 1.

2. **Plan a 2–3 Round Deep Architecture (Before Dispatching)**
   - **Round 1 (Schema + Baseline Full-Scope Pack)**: Lock every unverified table/column, sentinel value, score coverage/monotonicity, and full-entity baseline tables (no Top-N truncation).
   - **Round 2 (Multi-Dimensional Cross-Matrix Pack)**: Extract full 2D/3D aggregate cross-tables (with sample counts/numerators/denominators on every metric) using shared temp tables/CTEs so the cloud Architect can run elasticity, duration, and NIM break-even models directly.
   - **Round 3 (Targeted Anomaly & Pilot Sizing — Optional)**: Investigate only specific anomalies or causal confounders exposed by Round 2, then close with `[COOP-END]`.
   - Always present the research blueprint to the user for sign-off before sending Round 1 of a new mission.

3. **Draft Two-Part Dense-Pack Instruction (`[COOP-CMD]` or `[COOP-END]`)**
   - **Part 1 (Architect Analysis Sync)**: Share verified conclusions, cloud calculations, corrections, and archival instructions so intranet local notes stay aligned.
   - **Part 2 (New Instructions + Dense-Pack Table Specs)**:
     - Keep to 3–6 consolidated read-only SQL tasks per round (encourage shared CTE/temp-table reuse).
     - Enforce **Dense-Pack Spec**: `=== [T编号 表名 | 口径] ===` header anchors, `|` column delimiters, `;` row delimiters, no Markdown table borders, no extra spaces, no thousands commas, minimal line breaks, full controllable enumerations (no Top-N truncation), and explicit numerator/denominator sample counts alongside every rate/average.
     - Reiterate the **Zero-Detail-Row Red Line** (strictly metadata + aggregates only).
     - Prepend `[开启合作模式]` when starting a new mission ID or reopening after `[COOP-END]`.

4. **Dispatch Email Safely**
   - Check mailer status first:
     - Antigravity Cloud (Gmail plugin connected): `python3 coop_mailer.py status` and `python3 coop_mailer.py login-check` (auto-selects `gmail` CLI via HTTPS; only recipient `COOP_MAIL_TO` or `COOP_SMTP_TO` is needed).
     - Local Windows (SMTP_SSL fallback): `python coop_mailer.py status`.
   - Write the UTF-8 email body to a temporary file outside git (e.g., `/tmp/coop_cmd.txt`) and send after user approval:
     ```bash
     python3 coop_mailer.py send --subject "[COOP-CMD | TASK-ID | 第N轮] 简明主题" --body-file /tmp/coop_cmd.txt
     ```
   - **Draft / Fallback Modes**: Pass `--draft` in Gmail mode to create a Gmail draft without immediate delivery, or `--transport smtp` to force SMTP_SSL.

5. **Audit Incoming Dense-Pack `[COOP-REPORT]` Photos & Compute in Cloud**
   - For high-density screenshots, crop into horizontal bands (e.g. via Python `PIL` into conversation `scratch/`, never inside the Git repo) to verify every digit at 100% precision.
   - Check every statistical trap: right-censoring (FPD / MOB3 / 1–3 period early payoff / 30-day draw rate), static delinquency denominator shrinkage vs Vintage curves, score-tier vs in-loan warning confusion (`inloan_risk_level` / `four_quality_type`), missing-score cohorts, and first-loan vs repeat-loan Simpson's paradox.
   - Perform secondary re-weighting, price elasticity, duration-adjusted NIM break-even, and pilot sizing in cloud memory/scratch scripts (never commit real bank figures to Git).

6. **Deliver Per-Bank Win-Win Commercial Proposals**
   - Frame every action as a **per-bank independent persuasion proposal** to the partner bank's leadership (base rate unchanged + dormant pure-A whitelist + soft-term 6+ period duration lock + Vintage/dual-score risk guardrail + holdout control group + explicit bank-side incremental NIM & delinquency-dilution math), never as a pooled internal marketing budget.

