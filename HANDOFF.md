# HANDOFF.md — 项目交接与上下文记忆（脱敏云端版）

> 本文档用于将本地 T3 Code 长期协作记忆无损迁移到 **Google Antigravity 云端（Remote Agents）**。
> **安全声明**：本文档严格不包含任何密钥、邮箱授权码、客户明文明细或具体合作机构敏感业务台账数字（本地敏感终稿报告与凭据文件均已通过 `.gitignore` 隔离在本机）。

---

## 1. 项目定位与两大工作线

本仓库同时承载两条互补的工作线（均坚持**零外部第三方依赖**：纯 Python 3 标准库 + 纯 Node.js 22+ 内置模块）：

### 工作线 A：外网架构师 × 内网执行官 跨网协作工作流（已升级 COOP-MODE 2.0）
- **三方协作架构（COOP-MODE 2.0：全量宽表透传 × 2~3 轮大纵深）**：
  - **你（云端/外网 Agent = 架构师）**：负责顶层研究架构、统计与因果防坑设计、基于全量聚合底表的云端二次验算/弹性与净息差（NIM）建模、以及单行双赢商业提案；**你看不到内网代码、数据库和内网屏幕**。
  - **内网执行官（公司内网 AI 研究员）**：拥有内网 SparkSQL 2.3 数仓与项目目录访问权限，负责实查表结构与字段口径、跑合并聚合 SQL、落盘结果，并将 **95% 屏幕面积**用于按 **Dense-Pack 规范**无损输出全量聚合交叉底表（不截断枚举、自带分子分母样本量、仅用 5% 写异常与口径边界）。
  - **操作员（用户）**：负责在内网收邮件转交指令，并将内网高密度 `[COOP-REPORT]` 拍照发回（超 1 屏时上下保留 1~2 行重叠，云端实测单轮 3~5 屏可稳定无损承载 8,000~15,000+ 字符）。
- **指令传输工具**：[coop_mailer.py](./coop_mailer.py)（云端默认自动走已连接的 **Gmail 插件** HTTPS 发信，仅需配置收件人 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`；同时兼容 Windows 本地 DPAPI 与 Linux `COOP_SMTP_*` SMTP_SSL 备用模式；详见第 5 节）。

### 工作线 B：企业微信合规办公工具集（已阶段性沉淀、按需复用）
- [pm_bot.mjs](./pm_bot.mjs) + [pm/commands.mjs](./pm/commands.mjs) + [pm/smartsheet_client.mjs](./pm/smartsheet_client.mjs)：基于官方 WebSocket 长连接与 `@wecom/cli` 的群聊项目管理机器人（已修复 SmartSheet `FIELD_TYPE_*` 枚举，自测通过）。
- **已定决策**：因机器人账号未获企微「搜索与获取文档内容」权限（`errcode: 851008`），且企微智能表格自带项目管理模板与原生自动化流程，团队群项目管理已定案采用 **方案 2A（纯企微原生智能表格模板 + 自动化提醒）**，不再常驻运行 `pm_bot.mjs`，代码留库按需复用。
- 附带本地辅助工具：[wecom_files.py](./wecom_files.py)（本机企微缓存/微盘只读检索，**仅限 Windows 本机运行**）、[wecom_aibot.mjs](./wecom_aibot.mjs)、[wecom_bot.py](./wecom_bot.py)。

---

## 2. 核心工作原则与业务红线（COOP-MODE 2.0，必须严格遵守）

1. **零明细数据铁律**：高密度仅针对**聚合统计与元数据**；发给内网的指令严禁索要任何客户/借据/流水明细或真实样本行。
2. **严禁臆测内网表与字段用途**：你对内网数据库不了解，**绝对不要猜测未核实表/字段含义**。除第 3 节已核实字典外，你只定业务目标、分析框架、防坑口径与输出表头结构，具体表/字段映射一律由内网研究员实查确认。
3. **无损宽表透传 × 2~3 轮大纵深**：
   - 标准研究项目压缩为 **2~3 轮**：第 1 轮（元数据全景 + 口径锁死 + 全量基线底表）→ 第 2 轮（全量多维交叉矩阵包）→ 第 3 轮（按需：异常狙击与试点验证）。
   - 凡枚举可控维度（全量机构、月度序列、模型分档、券种/利率分桶、首复贷）一律**全量输出不截断**，每个比率/均值必带样本量（笔数/户数/金额）；内网不再写长篇商业汇总，把计算与综合交给外网架构师。
4. **两段式指令 + Dense-Pack 4.0 光学数据总线规范（自第 2 轮起常驻生效）**：
   - 邮件固定分两段：**第一部分（架构师阶段性结论与思考同步）** + **第二部分（本轮 3~6 条合并聚合 SQL 与输出清单）**。
   - 合作模式下每轮统一采用 **Dense-Pack 4.0**（配套编解码与校验工具见 [dp4_codec.py](./dp4_codec.py)）：内网 Python 直出全屏 `dp4_view.html`（白底黑字粗体等宽、2~3 栏分栏、3 列蓝白交替色带、1px 单元格边框省分隔符、`←/→` 翻页、顶部 `@D` 纯 ASCII 字典 + `@U` 整数缩放 + 只吐正交原始原子量 + 每 25 行块附 2D 加权模 97 校验 `W97/C97/G97`）；禁用二维码/彩码/Base64 保持 100% 透明可审计。
5. **真实商业决策机制（极其关键！）**：
   - 我方**没有统一统筹的“公司自有营销预算池”**，不存在“把 A 行预算挪给 B 行”的跨行统筹；
   - 真实机制是 **单行独立提案**：若分析认为某合作银行值得降息/发券/改券，由业务侧向**该行行方**提双赢建议，只要说服该行行方点头同意即可落地。
   - 因此所有研究与测算，必须直接服务于 **「替该行行方算清净息差增量（NIM）、久期拉长、不良稀释与控险试点护栏」** 的硬核财务与风控账本！

---

## 3. 已核实的内网数仓元数据骨架（脱敏技术参考）

> 以下均为已实查核实的纯技术元数据与方法论避坑规范（无任何敏感机构实数）：

- **引擎与分区铁律**：SparkSQL / Spark 2.3；快照全量表必须取最新 `dt`；借据级 Y 表无 `dt` 且 `mob3_yq = -1` 表示未到期或无表现（绝非 0）。
- **核心表与连接键**：
  - 授信宽表：`dw_fx.dmd_credit_info_a_d_v2`（仅此表含 `department`；`final_result='success'` 为核准；按 `merchant + uin` 去重取近窗口首笔成功授信；不含通用 `credit_score`）。
  - 授信决策/模型结果表：`dwd.dwd_rc_ilog_exp_credit_model_a_d`（含已核实授信主分字段）、`dwd.dwd_rc_ilog_exp_credit_result_a_d`（`sx_score`、`sx_cust_lv`）、`dwd.dwd_ilog_results`（`dt` 为快照日非业务日，历史按 `update_time` 过滤，`sx_score` 需 `cast`）。
  - 提现/借据主表：`dw_fx.dmd_withdraw_info_a_d`（`norm_rate`、`dedu_rate`、`his_withdraw_cnt`、`channel1`、`repay_type` 及常用提现/行为模型分如 `inloan_model_beh_v3` 等；**注意该表无 `phone_en`、`cust_id` 与审批状态字段**）；提现模型结果表 `dwd.dwd_rc_ilog_exp_withdraw_model_a_d`（含已核实提现主分字段）。
  - 提现审批链路三表（已实查核实）：`dwd.dwd_loan_withdraw_apply_a_d`（申请）、`dwd.dwd_loan_withdraw_audit_a_d`（二审审核，`audit_status_desc` 为 `accept/reject`，含细分拒单码 `audit_result`，无审级字段）、`dwd.dwd_loan_withdraw_a_d`（放款交易）。
  - 跨部门客户关联铁律（极其关键）：`uin` 为各部门独立生成，跨部门重叠率为 0%；**跨部门自然人关联必须经授信宽表 `uin -> phone_en`（100% 非空）桥接至全公司提现表**；部门内部多机构仍可用 `uin` 直接关联。
  - 额度状态表核查结论：授信宽表本身无冻结/到期日状态字段；底层明细额度表虽含 `lmt_sts`/`lmt_end_dt`/`lmt_freeze_amt`，但其 `org` 无法与绝大多数放款机构码映射，故沉睡油箱活性须结合沉睡时长分段与近 90 天动支/触达实况综合核验。
  - 借据生命周期表：`dwd.dwd_wide_loans_ious_a_d`（实际结清必看 `close_dt`，严禁用提现表 `int_end_dt`；合同期数与还款方式取 `total_perd` × `rfd_type`）。
  - 成熟期 Y 表：`fx_tmp.dmd_fx_inloan_y_table_trx`（`mob3_max_yq_days >= 30` 算 MOB3 od30；`fx_tmp.ren_vintage_agg_ious` 不覆盖目标部门，不用）。
  - 营销与触达表：`dwd.dwd_wide_coupon_user_a_d`（`dicount_type_desc`、`coupon_name`、`coupon_free_perd`、`use_coupon_min_loan_perd`、`use_coupon_max_loan_perd`、`invalid_dedu_rule`、`discount_depth` 等规则字段均高非空；`max_discount_amt` 全为 0，实际减免看提现表 `norm_rate - dedu_rate`）、`dwd.dwd_mkt_cpn_use_a_d`、`dwd.dwd_wide_scan_a_d`、`dwd.dwd_mkt_sms_a_d`（无 `uin`，需经 `merchant_code + phone_en -> dwd.dwd_credit` 映射）。
  - 已知权限/数据缺口：无外呼表、无触达单价成本表、无银行商务分润与贴息承担方表（4 张结算/分润表报 `AuthorizationException`，`dwd.dwd_col_commission_a_d` 实查为催收分佣表）。
- **已核实双主分资质体系（极其重要，后续项目直接复用）**：
  - **授信主分**：`credit_model_v5b`（缺分时用 `credit_model_pboc_cycle_v1b` 补齐；均高分为优，业务一部授信覆盖接近 100%，全公司成熟期 MOB3 单调区分度达十余倍）；适合授信结构、首借与沉睡池切分。
  - **提现主分**：`credit_model_pboc_cycle_v2`（缺分时用 `inloan_model_beh_v3` 补齐；均高分为优，成熟提现覆盖接近 100%，全公司成熟期 MOB3 单调区分度同样达十余倍）；适合全量放款、老客复贷与现时用券监控。
  - **双分差异与口径规范**：因早期老客在提现表中存在近三成无新授信主分记录、且老客贷后资质会随多头负债漂移，分析全量放款/用券错配时须**双口径并列透明披露**；风控白名单护栏应坚持**授信主分 + 提现主分双过线**；全局五分位 Q1~Q5（P20/P40/P60/P80）与 A/B/C（P70/P30）绝对切线统一锁死全公司成熟有效分并单列缺分组。
  - **已淘汰/严禁混用字段**：`four_quality_type`（贷后五级分类）、`inloan_risk_level`（贷中预警 `L/RL/M/RH/H`）均不可当准入资质；`zhmodelscore` 非单调不可当连续分；旧分 `sd_common_credit_score_v4`、`a_type_credit_model_v5b`、`na_credit_score`、`credit_score`、`sx_cust_lv`、`sx_score` 覆盖或区分度已实证弱于上述双主分。
- **分析单元与统计防坑**：
  - 分析单元一律用独立放款机构编码 `merchant_code`（`merchant_alias` 仅集团归口标签）。
  - 严防右截断：FPD、MOB3、1~3 期早偿（放款日至 `close_dt <= 90` 天）、满 6 期留存（`>= 180` 天）、30 天支用率（核准日满 30 天窗口）均须锁定成熟样本。
  - 严防辛普森悖论：高资质客群早偿率显著高于低资质客群、且复贷早偿显著高于首借、且不同机构合同期数差异大，所有价格/券种/久期分析必须控制「机构 × 五分位 Q1~Q5 × 首借/复贷 × 合同期数」。

---

## 4. 任务演进与当前接力点

- **已归档探索任务：`DEPT1-SCAN`（v1，第 1~6 轮已完成并归档）**
  - **阶段产出**：摸清全部核心表结构与权限缺口；完成第 6 轮双主分口径重校；形成对存量合作银行的初版全景认知。
- **进行中任务：`DEPT1-STRAT-V2`（业务一部合作银行深度商业诊断与单行提案决策引擎）**
  - **已完成第 1 轮**：完成元数据探针（`phone_en` 跨部关联键、二审审核表、券规则全字段、合同期数枚举、Q1~Q5 全局切线）、全量机构活跃/二审漏斗全景、核心行 18 个月动态与 Vintage 面板、沉睡油箱挤水分层与跨部门五分位基准线。
  - **当前状态**：已通过 Gmail 发出 **`[COOP-CMD | DEPT1-STRAT-V2 | 第2轮]`**（内含 **Dense-Pack 4.0 永久规范 + `dp4_render.py` 脚本**，以及重构后的 6 大微观立方体：定价弹性立方体、M1~M12 完整本金生存曲线、全量券规则解剖与贴息错配账本、`phone_en` 同部+跨部抢单流向、二审拒单码误杀排雷、`>365d` 超老池活性验真与复贷/渠道衰减），**等待用户回传 `dp4_r2_view.html` 全屏照片**，随后云端自动跑 2D Mod-97 验签 + 弹性/WAL/NIM 建模。

---

## 5. 本地 → Antigravity 云端运行边界说明

| 能力 | 本地 Windows | Antigravity 云端（Remote Agents Linux 容器） |
|---|---|---|
| 代码阅读/修改、Git 提交、高密度截图裁剪核验、云端二次建模、写 `[COOP-CMD]` | ✅ 完全支持 | ✅ 完全支持（核心工作流无损迁移） |
| `coop_mailer.py` 跨平台发邮件 | ✅ Windows DPAPI 自动读取（SMTP_SSL） | ✅ 默认自动调用已连接的 **Gmail 插件**（HTTPS REST API，不走 465 端口），云端仅需保留收件人环境变量 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`（其余 `COOP_SMTP_*` 非必需）；亦支持 `--draft` 草稿与 `--transport smtp` 备用 |
| `pm_bot.mjs test --offline` / `coop_mailer.py self-test` | ✅ 零依赖直接运行 | ✅ 零依赖直接运行（已配 `setup.sh`） |
| `wecom_files.py`（读本机企微文件缓存） | ✅ 仅本机可用 | ❌ 云端无本机企微目录，不迁移 |
| 本地涉密终稿报告与 `.env.local` / `.dpapi` | ✅ 留存本机做冷备份 | ❌ 已通过 `.gitignore` 严禁上云；如需云端参考脱敏文档，按需手动上传 |

