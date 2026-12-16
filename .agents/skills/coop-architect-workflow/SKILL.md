---
name: coop-architect-workflow
description: >-
  Use this skill when acting as the external Architect collaborating with the
  intranet Researcher under COOP-MODE: reviewing photographed COOP-REPORT
  outputs, designing multi-round data warehouse diagnostics, drafting two-part
  COOP-CMD or COOP-END instructions, and sending emails via coop_mailer.py.
---

# COOP-MODE Architect Workflow

Use this workflow to run structured, zero-leakage multi-round analysis between an external Architect agent and an intranet Researcher agent.

## Steps

1. **Load Project Context**
   - Read [HANDOFF.md](../../../HANDOFF.md) first to verify current round status, confirmed warehouse table dictionary, and active constraints.
   - Never assume undocumented intranet table/column meanings; ask the Researcher to verify whenever unsure.

2. **Audit Incoming `[COOP-REPORT]` Photos**
   - Transcribe every bank name/code, metric, cutoff, and caveat accurately before synthesizing.
   - Check for statistical traps:
     - Right-censoring on immature cohorts (FPD / MOB3 / 1–3 period early payoff);
     - Static delinquency denominator shrinkage when loan balance contracts;
     - Confusion between origination credit-quality scores vs in-loan warnings (`inloan_risk_level`) or post-loan classifications (`four_quality_type`);
     - Unfiltered sentinel values (`-999999`) or missing Y-table markers (`mob3_yq = -1`).

3. **Draft Two-Part Instruction (`[COOP-CMD]` or `[COOP-END]`)**
   - **Part 1 (Architect Analysis Sync)**: Concisely share verified conclusions, corrections, and strategic framing so the intranet side stays aligned and archives full context.
   - **Part 2 (New Instructions)**: Limit to 4–6 consolidated read-only SQL tasks per round, explicitly request high-density delimited output (`|` or `;`, minimal blank lines), and reinforce the zero-detail-row red line.
   - For first round or reopening after `[COOP-END]`, prepend `[开启合作模式]`.

4. **Dispatch Email Safely**
   - Check mailer status first:
     - Antigravity Cloud (Gmail plugin connected): `python3 coop_mailer.py status` and `python3 coop_mailer.py login-check` (auto-selects `gmail` CLI via HTTPS; only recipient `COOP_MAIL_TO` or `COOP_SMTP_TO` is needed, no SMTP host/port/secret required).
     - Local Windows (SMTP_SSL fallback): `python coop_mailer.py status`.
   - Write the UTF-8 email body to a temporary file outside git (e.g., `/tmp/coop_cmd.txt`) and send (confirm recipient/subject/body with the user before triggering outbound send if required by policy):
     ```bash
     python3 coop_mailer.py send --subject "[COOP-CMD | TASK-ID | 第N轮] 简明主题" --body-file /tmp/coop_cmd.txt
     ```
   - **Draft / Fallback Modes**: Pass `--draft` in Gmail mode to create a Gmail draft without immediate delivery (safe when `AGY_UNATTENDED` is set), or `--transport smtp` to explicitly use SMTP_SSL.

5. **Deliver Commercial Recommendations**
   - Frame all rate-cut/coupon actions as **per-bank win-win persuasion proposals** to the partner bank (keep base rate intact + target dormant high-score cohorts + soft-term 6-period coupons + Vintage/A-tier risk guardrails + holdout control group), never as a pooled internal marketing budget.
