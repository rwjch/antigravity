---
trigger: always_on
description: 严禁将密钥、SMTP 授权码、邮箱凭据、客户明细或涉密银行台账写入代码、文档或提交到 Git / 云端。
---

# 安全与数据防泄漏红线

1. **严禁提交密钥与个人凭据**：任何 `.env`、`.env.local`、`.dpapi`、`.coop_mail_*`、API Key、SMTP 授权码、Webhook Key、私钥文件以及真实个人/企业邮箱地址，均不得硬编码到代码或提交进 Git 仓库。
2. **严禁将涉密业务台账与明文数据推送到 GitHub 或云端仓库**：包含真实合作银行明细台账、余额/不良实数报表、客户/借据明细的本地文件（如 `*终稿*.md`、`*.xlsx`、`*.csv`、`*.parquet`、`local_reports/`）必须保持在 `.gitignore` 中，绝不强制 `git add -f`。
3. **云端密钥注入规范**：在 Antigravity 云端容器运行时，敏感配置通过 `Project Settings → Environment` 注入，绝不在对话日志或脚本 stdout 中打印任何密钥明文。
4. **提交前必检**：每次 `git commit` / `git push` 前必须先执行 `git status` 并扫描待提交改动，确认无敏感文件、无硬编码密钥或真实业务明细。
