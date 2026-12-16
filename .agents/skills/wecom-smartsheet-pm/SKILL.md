---
name: wecom-smartsheet-pm
description: >-
  Use this skill when maintaining, testing, or extending the zero-dependency
  Enterprise WeChat (WeCom) SmartSheet project management bot (pm_bot.mjs and
  pm/*) or checking @wecom/cli SmartSheet schema requirements.
---

# WeCom SmartSheet PM Bot Runbook

## Architecture Overview
- [pm_bot.mjs](../../../pm_bot.mjs): Zero-dependency RFC 6455 WebSocket client for `wss://openws.work.weixin.qq.com`, streaming reply handler, and `--daily HH:MM` risk digest scheduler.
- [pm/commands.mjs](../../../pm/commands.mjs): Group `@bot` command parser (`初始化看板`, `绑定表格`, `新建`, `#T001 ...`, `看板`, `列表`, `我的`, `逾期`, `周报`).
- [pm/smartsheet_client.mjs](../../../pm/smartsheet_client.mjs): Official `@wecom/cli smartsheet` adapter + offline `MockSmartSheetStore`.

## Verified Schema & Permission Guardrails
1. **Strict Field Type Enums**: Always use full WeCom enum names (`FIELD_TYPE_TEXT`, `FIELD_TYPE_SINGLE_SELECT`, `FIELD_TYPE_DATE_TIME`, `FIELD_TYPE_USER`, `FIELD_TYPE_PROGRESS`, etc.) — never shorthand `FIELD_TEXT`.
2. **Inspect Live CLI Schemas Before Editing**: When adding SmartSheet views, fields, or charts, inspect exact TypeScript declarations via `wecom-cli smartsheet <subcommand> --doc` rather than guessing JSON payloads.
3. **Read Scope Prerequisite (`errcode: 851008`)**: Creating a SmartSheet works with write scope, but `smartsheet get`, `views add`, and `records list` require the bot to have 「搜索与获取文档内容」 authorization. If unavailable, prefer native WeCom SmartSheet PM templates + native automation rules (Plan 2A).

## Validation
- Run offline tests (works in Antigravity Cloud Linux containers without `@wecom/cli` installed):
  ```bash
  node pm_bot.mjs test --offline
  ```
- Run full tests including `@wecom/cli --dry-run` validation (local machine with `@wecom/cli` cached):
  ```bash
  node pm_bot.mjs test
  ```
