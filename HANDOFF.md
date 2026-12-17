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
4. **两段式指令 + Dense-Pack 5.0 无表格连续流光学总线规范（常驻生效）**：
   - 邮件固定分两段：**第一部分（架构师阶段性结论、深度批判与思考同步）** + **第二部分（本轮 3~6 条合并聚合 SQL 与输出清单）**。
   - 合作模式下每轮统一采用 **Dense-Pack 5.0**（配套编解码与校验工具见 [dp4_codec.py](./dp4_codec.py)，彻底废弃旧版 HTML `<table>` 布局）：内网 Python 直出无表格连续等宽流 `dp5_view.html`（白底黑字 `13.5px` Chrome 实测字号、奇偶记录白/极浅蓝微底纹 + 蓝字行号、逗号/竖线 `<wbr>` 零断字换行、内层 `#flow.offsetHeight` JS 二分动态切页实现 98%~99% 满屏零留白、`←/→` 翻页、`+/-` 调字号、顶部 `@D` 字典 + 整数缩放 + 只吐正交原始原子量 + 每 40 条附 2D 加权模 97 校验 `~W97;` / `[C:...|G97]`）；凡改动渲染器须先在云端无头 Chrome 实测截图与上传压缩核验；禁用二维码/彩码/Base64 保持 100% 透明可审计。
5. **真实商业决策机制（极其关键！）**：
   - 我方**没有统一统筹的“公司自有营销预算池”**，不存在“把 A 行预算挪给 B 行”的跨行统筹；
   - 真实机制是 **单行独立提案**：若分析认为某合作银行值得降息/发券/改券，由业务侧向**该行行方**提双赢建议，只要说服该行行方点头同意即可落地。
   - 因此所有研究与测算，必须先彻底打穿各行底层产品基因、长账龄风险与因果弹性，再直接服务于 **「替该行行方算清净息差增量（NIM）、久期拉长、不良稀释与控险试点护栏」** 的硬核财务与风控账本！

---

## 3. 已核实的内网数仓元数据骨架（脱敏技术参考）

> 以下均为已实查核实的纯技术元数据与方法论避坑规范（无任何敏感机构实数）：

- **引擎与分区铁律**：SparkSQL / Spark 2.3；快照全量表必须取最新 `dt`；借据级 Y 表无 `dt` 且 `mob3_yq = -1` 表示未到期或无表现（绝非 0）。
- **核心表与连接键**：
  - 授信宽表：`dw_fx.dmd_credit_info_a_d_v2`（仅此表含 `department`；`final_result='success'` 为核准；按 `merchant + uin` 去重取近窗口首笔成功授信；不含通用 `credit_score`）。
  - 授信决策/模型结果表：`dwd.dwd_rc_ilog_exp_credit_model_a_d`（含已核实授信主分字段）、`dwd.dwd_rc_ilog_exp_credit_result_a_d`（`sx_score`、`sx_cust_lv`）、`dwd.dwd_ilog_results`（`dt` 为快照日非业务日，历史按 `update_time` 过滤，`sx_score` 需 `cast`）。
  - 提现/借据主表：`dw_fx.dmd_withdraw_info_a_d`（`norm_rate`、`dedu_rate`、`his_withdraw_cnt`、`channel1`、`repay_type` 及常用提现/行为模型分如 `inloan_model_beh_v3` 等；**注意该表无 `phone_en`、`cust_id` 与审批状态字段，且 `channel1` 在核心机构高达 95%+ 为空，不能依赖 `channel1` 切分产品/渠道**）；提现模型结果表 `dwd.dwd_rc_ilog_exp_withdraw_model_a_d`（含已核实提现主分字段）。
  - 提现审批链路三表（已实查核实）：`dwd.dwd_loan_withdraw_apply_a_d`（申请）、`dwd.dwd_loan_withdraw_audit_a_d`（二审审核，`audit_status_desc` 为 `accept/reject`，含细分拒单码 `audit_result`，无审级字段）、`dwd.dwd_loan_withdraw_a_d`（放款交易）。
  - 跨部门客户关联铁律（极其关键）：`uin` 为各部门独立生成，跨部门重叠率为 0%；**跨部门自然人关联必须经授信宽表 `uin -> phone_en`（100% 非空）桥接至全公司提现表**；部门内部多机构仍可用 `uin` 直接关联。
  - 额度状态表核查结论：授信宽表本身无冻结/到期日状态字段；底层明细额度表虽含 `lmt_sts`/`lmt_end_dt`/`lmt_freeze_amt`，但其 `org` 无法与绝大多数放款机构码映射，故沉睡油箱活性须结合沉睡时长分段与近 90 天动支/触达实况综合核验。
  - 借据生命周期表：`dwd.dwd_wide_loans_ious_a_d`（实际结清必看 `close_dt`，严禁用提现表 `int_end_dt`；合同期数与还款方式取 `total_perd` × `rfd_type`，**需物理验真各 `rfd_type` 是否为先息后本以防 MOB3 假低**）。
  - 成熟期 Y 表：`fx_tmp.dmd_fx_inloan_y_table_trx`（`mob3_max_yq_days >= 30` 算 MOB3 od30；`fx_tmp.ren_vintage_agg_ious` 不覆盖目标部门，不用）。
  - 营销与触达表：`dwd.dwd_wide_coupon_user_a_d`（`dicount_type_desc`、`coupon_name`、`coupon_free_perd`、`use_coupon_min_loan_perd`、`use_coupon_max_loan_perd`、`invalid_dedu_rule`、`send_coupon_platform_desc`、`activity_name`、`discount_depth` 等字段均高非空；`max_discount_amt` 全为 0，实际减免看提现表 `norm_rate - dedu_rate`；**极关键避坑：用券数据同时混杂线下客户经理/支行面客派券与平台线上智能营销自动券，评估唤醒 Lift 必须按发券来源与 `use_tm - send_tm` 时滞剥离内生性**）、`dwd.dwd_mkt_cpn_use_a_d`、`dwd.dwd_wide_scan_a_d`、`dwd.dwd_mkt_sms_a_d`（无 `uin`，需经 `merchant_code + phone_en -> dwd.dwd_credit` 映射）。
  - 已知权限/数据缺口：无外呼表、无触达单价成本表、无银行商务分润与贴息承担方表（4 张结算/分润表报 `AuthorizationException`，`dwd.dwd_col_commission_a_d` 实查为催收分佣表）。
- **已核实双主分资质体系（极其重要，后续项目直接复用）**：
  - **授信主分**：`credit_model_v5b`（缺分时用 `credit_model_pboc_cycle_v1b` 补齐；均高分为优，业务一部授信覆盖接近 100%，全公司成熟期 MOB3 单调区分度达十余倍）；适合授信结构、首借与沉睡池切分。
  - **提现主分**：`credit_model_pboc_cycle_v2`（缺分时用 `inloan_model_beh_v3` 补齐；均高分为优，成熟提现覆盖接近 100%，全公司成熟期 MOB3 单调区分度同样达十余倍）；适合全量放款、老客复贷与现时用券监控。
  - **双分差异与口径规范**：因早期老客在提现表中存在近三成无新授信主分记录、且老客贷后资质会随多头负债漂移，分析全量放款/用券错配时须**双口径并列透明披露**；风控白名单护栏应坚持**授信主分 + 提现主分双过线**；全局五分位 Q1~Q5（P20/P40/P60/P80）与 A/B/C（P70/P30）绝对切线统一锁死全公司成熟有效分并单列缺分组。
  - **已淘汰/严禁混用字段**：`four_quality_type`（贷后五级分类）、`inloan_risk_level`（贷中预警 `L/RL/M/RH/H`）均不可当准入资质；`zhmodelscore` 非单调不可当连续分；旧分 `sd_common_credit_score_v4`、`a_type_credit_model_v5b`、`na_credit_score`、`credit_score`、`sx_cust_lv`、`sx_score` 覆盖或区分度已实证弱于上述双主分。
- **分析单元与统计防坑**：
  - 分析单元一律用独立放款机构编码 `merchant_code`（`merchant_alias` 仅集团归口标签）。
  - 严防右截断：FPD、MOB3、MOB6、MOB12、1~3 期早偿（放款日至 `close_dt <= 90` 天）、满 6 期留存（`>= 180` 天）、30 天支用率（核准日满 30 天窗口）均须锁定成熟样本并成对输出分子与分母。
  - 严防辛普森悖论与内生选择偏差：高资质客群早偿率显著高于低资质、复贷早偿显著高于首借、且机构内部多子产品与不同还款方式混杂，所有价格/券种/久期与政策冲击评估必须控制「机构 × 子产品 × 还款方式 × 合同期数 × 五分位 Q1~Q5 × 首复贷」。

---

## 4. 任务演进与当前接力点

- **已归档探索任务：`DEPT1-SCAN`（v1，第 1~6 轮已完成并归档）**
  - **阶段产出**：摸清全部核心表结构与权限缺口；完成第 6 轮双主分口径重校；形成对存量合作银行的初版全景认知。
- **进行中任务：`DEPT1-STRAT-V2`（业务一部合作银行深度业务穿透与因果研究）**
  - **已完成第 1 轮**：完成元数据探针（`phone_en` 跨部关联键、二审审核表、券规则全字段、合同期数枚举、Q1~Q5 全局切线）、全量机构活跃/二审漏斗全景、核心行 18 个月动态与 Vintage 面板、沉睡油箱挤水分层与跨部门五分位基准线。
  - **已完成第 2 轮**：完成 6 大微观立方体 Mod-97 验签与云端建模，同时在深度批判自审中暴露 **5 个核心盲区**（长账龄/先息后本风险假象、线下客户经理面客派券内生性、`channel1` 缺失导致的真实子产品盲区、前端授信申请核准漏斗缺失、结清后 0~3 天过桥倒贷与非核心行停摆生态），故**主动暂缓出商业方案，先彻底打穿业务本质与因果真相**。
  - **当前状态**：已通过 Gmail 发出 **`[COOP-CMD | DEPT1-STRAT-V2 | 第3轮]`**（内含 Chrome 实测通过的 **Dense-Pack 5.0 永久渲染脚本 `dp4_render.py` v5.0** 与 6 条深度穿透查询 `SQL 0 ~ SQL 5`：`rfd_type` 物理验真与 FPD/MOB3/MOB6/MOB12 长账龄风险、线下经理券 vs 线上异步券时滞去混淆、端到端前端授信漏斗与真实子产品版图、同产品同还款方式政策冲击 DiD 因果弹性、0~3d 过桥循环与客户脱敏画像及全量非核心行生态归档），**等待用户回传 `dp5_r3_view.html` 满屏照片**。

---

## 5. 本地 → Antigravity 云端运行边界说明

| 能力 | 本地 Windows | Antigravity 云端（Remote Agents Linux 容器） |
|---|---|---|
| 代码阅读/修改、Git 提交、高密度截图裁剪核验、云端二次建模、写 `[COOP-CMD]` | ✅ 完全支持 | ✅ 完全支持（核心工作流无损迁移） |
| `coop_mailer.py` 跨平台发邮件 | ✅ Windows DPAPI 自动读取（SMTP_SSL） | ✅ 默认自动调用已连接的 **Gmail 插件**（HTTPS REST API，不走 465 端口），云端仅需保留收件人环境变量 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`（其余 `COOP_SMTP_*` 非必需）；亦支持 `--draft` 草稿与 `--transport smtp` 备用 |
| `pm_bot.mjs test --offline` / `coop_mailer.py self-test` | ✅ 零依赖直接运行 | ✅ 零依赖直接运行（已配 `setup.sh`） |
| `wecom_files.py`（读本机企微文件缓存） | ✅ 仅本机可用 | ❌ 云端无本机企微目录，不迁移 |
| 本地涉密终稿报告与 `.env.local` / `.dpapi` | ✅ 留存本机做冷备份 | ❌ 已通过 `.gitignore` 严禁上云；如需云端参考脱敏文档，按需手动上传 |

