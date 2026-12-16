# HANDOFF.md — 项目交接与上下文记忆（脱敏云端版）

> 本文档用于将本地 T3 Code 长期协作记忆无损迁移到 **Google Antigravity 云端（Remote Agents）**。
> **安全声明**：本文档严格不包含任何密钥、邮箱授权码、客户明文明细或具体合作机构敏感业务台账数字（本地敏感终稿报告与凭据文件均已通过 `.gitignore` 隔离在本机）。

---

## 1. 项目定位与两大工作线

本仓库同时承载两条互补的工作线（均坚持**零外部第三方依赖**：纯 Python 3 标准库 + 纯 Node.js 22+ 内置模块）：

### 工作线 A：外网架构师 × 内网执行官 跨网协作工作流（当前主线）
- **三方协作架构（COOP-MODE）**：
  - **你（云端/外网 Agent = 架构师）**：负责顶层分析框架、统计防坑设计、疑难诊断推理、多轮验收与最终商业方案；**你看不到内网代码、数据库和内网屏幕**。
  - **内网执行官（公司内网 AI 研究员）**：拥有内网 SparkSQL 2.3 数仓与项目目录访问权限，负责实查表结构与字段口径、跑聚合 SQL、落盘结果，并在屏幕按紧凑分隔符格式输出零明细 `[COOP-REPORT]`。
  - **操作员（用户）**：负责在内网收邮件转交指令，并把内网屏幕的 `[COOP-REPORT]` 拍照发给你。
- **指令传输工具**：[coop_mailer.py](./coop_mailer.py)（云端默认自动走已连接的 **Gmail 插件** HTTPS 发信，仅需配置收件人 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`；同时兼容 Windows 本地 DPAPI 与 Linux `COOP_SMTP_*` SMTP_SSL 备用模式；详见第 5 节）。

### 工作线 B：企业微信合规办公工具集（已阶段性沉淀、按需复用）
- [pm_bot.mjs](./pm_bot.mjs) + [pm/commands.mjs](./pm/commands.mjs) + [pm/smartsheet_client.mjs](./pm/smartsheet_client.mjs)：基于官方 WebSocket 长连接与 `@wecom/cli` 的群聊项目管理机器人（已修复 SmartSheet `FIELD_TYPE_*` 枚举，10 项自测通过）。
- **已定决策**：因机器人账号未获企微「搜索与获取文档内容」权限（`errcode: 851008`），且企微智能表格自带项目管理模板与原生自动化流程，团队群项目管理已定案采用 **方案 2A（纯企微原生智能表格模板 + 自动化提醒）**，不再常驻运行 `pm_bot.mjs`，代码留库按需复用。
- 附带本地辅助工具：[wecom_files.py](./wecom_files.py)（本机企微缓存/微盘只读检索，**仅限 Windows 本机运行**）、[wecom_aibot.mjs](./wecom_aibot.mjs)、[wecom_bot.py](./wecom_bot.py)。

---

## 2. 核心工作原则与业务红线（必须严格遵守）

1. **零明细数据铁律**：发给内网的指令严禁索要任何客户/借据/流水明细或样本行；只索要表结构、字段字典、枚举、聚合统计、成熟期 Vintage、分布占比与结构抽象。
2. **严禁臆测内网表与字段用途**：你对内网数据库不了解，**绝对不要猜测字段业务含义或替研究员指定未核实字段**。你只定「业务目标、分析框架、统计防坑要求与验收标准」，具体表、字段和口径一律以内网研究员实查为准，拿不准就直接提问核实。
3. **两段式邮件指令规范**：给内网发 `[COOP-CMD]` / `[COOP-END]` 邮件时，固定拆成两部分：
   - **第一部分：架构师阶段性分析结论与思考同步**（让内网同步掌握背景与判断，便于本地归档）；
   - **第二部分：本轮新指令与汇报清单**（要求内网采用**少换行、`|` 或 `;` 分隔符的高密度紧凑输出格式**，无单行字数限制，一次性多吐有效聚合数据，减少往返轮次）。
4. **真实商业决策机制（极其关键！）**：
   - 我方**没有统一统筹的“公司自有营销预算池”**，不存在“把 A 行预算挪给 B 行”的跨行统筹；
   - 真实机制是 **单行独立提案**：若分析认为某合作银行值得降息/发券，由业务侧向**该行行方**提双赢建议，只要说服该行行方点头同意即可落地发券降息。
   - 因此所有商业建议与排序，必须站在 **「如何用硬数据打消行方顾虑（不降挂牌价只定向激活沉睡增量 + 满 6 期软期限锁久期防羊毛 + 新老 Vintage 划断与模型分白名单控险）× 单行撬动规模」** 的视角来写！

---

## 3. 已核实的内网数仓元数据骨架（脱敏技术参考）

> 以下均为前 5 轮及用户提供的常用表字典中**已实查核实**的技术事实（仅表名/字段名/避坑规范，无敏感业务数值）：

- **引擎与分区铁律**：SparkSQL / Spark 2.3；快照全量表必须带最新 `dt`；借据级 Y 表无 `dt` 且 `mob3_yq = -1` 表示未到期或无表现（不是 0）。
- **核心表与连接键**：
  - 授信宽表：`dw_fx.dmd_credit_info_a_d_v2`（仅此表含 `department`；`final_result='success'` 为核准；含部分直接挂接的授信侧模型分，不含通用 `credit_score`）。
  - 授信决策/模型结果表：`dwd.dwd_rc_ilog_exp_credit_result_a_d`（`sx_score`、`sx_cust_lv`）、`dwd.dwd_rc_ilog_exp_credit_model_a_d`、`dwd.dwd_ilog_results`（`dt` 为快照日非业务日，历史按 `update_time` 过滤，`sx_score` 需 `cast`）。
  - 提现/借据主表：`dw_fx.dmd_withdraw_info_a_d`（`norm_rate`、`dedu_rate`、`his_withdraw_cnt`、`channel1` 及常用提现/行为模型分如 `inloan_model_beh_v3` 等）；提现模型结果表 `dwd.dwd_rc_ilog_exp_withdraw_model_a_d`。
  - 借据生命周期表：`dwd.dwd_wide_loans_ious_a_d`（实际结清看 `close_dt`，不可用提现表 `int_end_dt`）。
  - 成熟期 Y 表：`fx_tmp.dmd_fx_inloan_y_table_trx`（`mob3_max_yq_days >= 30` 算 MOB3 od30；`fx_tmp.ren_vintage_agg_ious` 不覆盖目标部门，不用）。
  - 营销与触达表：`dwd.dwd_wide_coupon_user_a_d`（券种 `dicount_type_desc` 拼写如此，`max_discount_amt` 全为 0，实际减免看提现表 `norm_rate - dedu_rate`）、`dwd.dwd_mkt_cpn_use_a_d`、`dwd.dwd_wide_scan_a_d`、`dwd.dwd_mkt_sms_a_d`（无 `uin`，需经 `merchant_code + phone_en -> dwd.dwd_credit` 映射）。
  - 已知缺口：无外呼表、无触达成本表、无银行商务分润与贴息承担方表（4 张结算/分润表报 `AuthorizationException`，`dwd.dwd_col_commission_a_d` 实查为催收分佣表）。
- **关键分析单元与评分避坑**：
  - 分析单元一律用独立放款机构编码 `merchant_code`（`merchant_alias` 仅集团归口标签）。
  - **严格区分三类字段，切勿混用**：
    - `four_quality_type` = **贷后五级分类**（不可当准入分档）；
    - `inloan_risk_level`（`L / RL / M / RH / H`）= **贷中预警等级**（仅作贷后预警参考，不可当客户资质分档）；
    - **衡量客户资质必须使用授信模型分 / 授信等级 / 提现模型分**，且必须先过滤哨兵 `-999999` 与 `NULL`、按机构实查有效覆盖率与成熟期单调性；`zhmodelscore` 各档不单调，不能当连续分。
  - **统计防右截断**：FPD 与 MOB3 / 1~3 期早偿必须限定成熟起息窗口，防止未到期批次拉低不良与早偿。

---

## 4. 当前任务进度与下一步待办（无缝接力点）

- **进行中任务**：`DEPT1-SCAN`（存量合作银行 7 大模块深度商业诊断与 SS/S/A/B/D 定级）。
- **已完成**：
  - 第 1~5 轮全部跑完，模块一（底盘与水龙头开关）、模块四（成熟期新老划断与渠道排雷）、模块五（全行早偿雷达与羊毛券种）、模块六（确认缺表转表外核验）核心结论已稳定；
  - 复盘中发现前 5 轮误用 `inloan_risk_level`（贷中预警）充当客户资质，已发出 **第 6 轮指令（模型分口径精准重校）**，控在 5 条 SQL：
    - `SQL 0`：候选授信/提现模型分覆盖率与单调性海选，锁定全局统一 A/B/C 绝对切线；
    - `SQL 1`：重跑模块二（跨部门同模型分档利差 BP + 各行 A/B/C 30 天支用率剪刀差与逆向选择）；
    - `SQL 2`：重跑模块三（用授信模型分重切沉睡三池，还原真实 A/B 油箱排名）；
    - `SQL 3`：重校模块五早偿（拆首借/复贷 × 模型分档 A/B/C，剥离复贷偏差）；
    - `SQL 4`：重校模块五贴息错配（以真实模型分 C 档替代贷中预警 `RH+H`，重算浪费规模）。
- **接下来的待办**：
  1. **等待用户回传第 6 轮 `[COOP-REPORT]` 屏幕照片**；
  2. 基于第 6 轮真实模型分结果，更新模块二/三/五/七结论与 SS/S/A/B/D 最终定级；
  3. 发送两段式 `[COOP-END]` 同步给内网研究员归档（含“单行独立向行方提案”的真实商业口径修正）；
  4. 为最终选定的 Top 2~3 家优先行，逐行输出可直接面向行方领导的 **1 页纸双赢提案**（挂牌不变 + 沉睡增量 + 软期限锁久期 + 不良稀释 + 模型分 A 档护栏 + 对照组试点）。

---

## 5. 本地 → Antigravity 云端运行边界说明

| 能力 | 本地 Windows | Antigravity 云端（Remote Agents Linux 容器） |
|---|---|---|
| 代码阅读/修改、Git 提交、分析推理、看内网汇报照片、写 `[COOP-CMD]` | ✅ 完全支持 | ✅ 完全支持（核心工作流无损迁移） |
| `coop_mailer.py` 跨平台发邮件 | ✅ Windows DPAPI 自动读取（SMTP_SSL） | ✅ 默认自动调用已连接的 **Gmail 插件**（HTTPS REST API，不走 465 端口），云端仅需保留收件人环境变量 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`（其余 `COOP_SMTP_*` 非必需）；亦支持 `--draft` 草稿与 `--transport smtp` 备用 |
| `pm_bot.mjs test --offline` / `coop_mailer.py self-test` | ✅ 零依赖直接运行 | ✅ 零依赖直接运行（已配 `setup.sh`） |
| `wecom_files.py`（读本机企微文件缓存） | ✅ 仅本机可用 | ❌ 云端无本机企微目录，不迁移 |
| 本地涉密终稿报告与 `.env.local` / `.dpapi` | ✅ 留存本机做冷备份 | ❌ 已通过 `.gitignore` 严禁上云；如需云端参考脱敏文档，按需手动上传 |
