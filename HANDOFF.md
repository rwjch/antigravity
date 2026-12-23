# HANDOFF.md — 项目交接与上下文记忆（脱敏云端版）

> 本文档用于将本地 T3 Code 长期协作记忆无损迁移到 **Google Antigravity 云端（Remote Agents）**。
> **安全声明**：本文档严格不包含任何密钥、邮箱授权码、客户明文明细或具体合作机构敏感业务台账数字（本地敏感终稿报告与凭据文件均已通过 `.gitignore` 隔离在本机）。

---

## 1. 项目定位与两大工作线

本仓库同时承载两条互补的工作线（均坚持**零外部第三方依赖**：纯 Python 3 标准库 + 纯 Node.js 22+ 内置模块）：

### 工作线 A：外网架构师 × 内网执行官 跨网协作工作流（已升级 COOP-MODE 3.0 多频道并行架构）
- **三方协作架构（COOP-MODE 3.0：多频道路由 × 分通道互斥锁 × 全量宽表透传）**：
  - **你（云端/外网 Agent = 架构师）**：负责顶层研究架构、统计与因果防坑设计、基于全量聚合底表的云端二次验算/弹性与净息差（NIM）建模、以及单行双赢商业提案；**你看不到内网代码、数据库和内网屏幕**。
  - **内网执行官（公司内网 AI 研究员）**：拥有内网 SparkSQL 2.3 数仓与项目目录访问权限，按频道（`CH:DW-MAIN`、`CH:TOOL-DSH`、`CH:BANK-*`、`CH:TECH-PM`）各自持独立频道锁与独立收件队列并行承接对应指令，负责实查表结构与字段口径、跑合并聚合 SQL、落盘带频道前缀结果，并将 **95% 屏幕面积**用于按 **Dense-Pack 规范**无损输出全量聚合交叉底表（不截断枚举、自带分子分母样本量、仅用 5% 写异常与口径边界）。
  - **操作员（用户）**：负责按频道路由衔接跨网指令，并将内网高密度 `[COOP-REPORT | CH:<频道ID> | ...]` 拍照发回对应外网会话（超 1 屏时上下保留 1~2 行重叠，云端实测单轮 3~5 屏可稳定无损承载 8,000~15,000+ 字符）。
- **指令传输工具**：[coop_mailer.py](./coop_mailer.py)（云端默认自动走已连接的 **Gmail 插件** HTTPS 发信，仅需配置收件人 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`；同时兼容 Windows 本地 DPAPI 与 Linux `COOP_SMTP_*` SMTP_SSL 备用模式；详见第 5 节）。

### 工作线 B：企业微信合规办公工具集（已阶段性沉淀、按需复用）
- [pm_bot.mjs](./pm_bot.mjs) + [pm/commands.mjs](./pm/commands.mjs) + [pm/smartsheet_client.mjs](./pm/smartsheet_client.mjs)：基于官方 WebSocket 长连接与 `@wecom/cli` 的群聊项目管理机器人（已修复 SmartSheet `FIELD_TYPE_*` 枚举，自测通过）。
- **已定决策**：因机器人账号未获企微「搜索与获取文档内容」权限（`errcode: 851008`），且企微智能表格自带项目管理模板与原生自动化流程，团队群项目管理已定案采用 **方案 2A（纯企微原生智能表格模板 + 自动化提醒）**，不再常驻运行 `pm_bot.mjs`，代码留库按需复用。
- 附带本地辅助工具：[wecom_files.py](./wecom_files.py)（本机企微缓存/微盘只读检索，**仅限 Windows 本机运行**）、[wecom_aibot.mjs](./wecom_aibot.mjs)、[wecom_bot.py](./wecom_bot.py)。

---

## 2. 核心工作原则与业务红线（COOP-MODE 2.0，必须严格遵守）

1. **零明细与自由文本脱敏铁律**：高密度仅针对**聚合统计与元数据**；发给内网的指令严禁索要任何客户/借据/流水明细或真实样本行；凡输出自由文本维度（如拒因文案、备注、活动名等）必须强制 `COUNT(*) >= 20`（低频合并为 `OTHER`）并正则脱敏连续 8 位以上数字串，杜绝个案文本混入敏感标识。
2. **意图优先、尊重内网知识库、绝不望文生义强指字段**：内网研究员维护着日常积累的数仓知识库，熟悉许多指标的标准取法。外网只负责把**业务研究意图、统计防坑红线与输出表结构**定义清楚，绝不望文生义硬指某个字段含义或死板 SQL 写法（以免误导内网错误执行）；反过来，若云端验算发现返回数据有右截断、单位/关联错误，必须第一时间明确提醒内网核对修正。
3. **无损宽表透传 × 大纵深迭代**：
   - 按需进行多轮大纵深穿透：第 1 轮（元数据全景 + 口径锁死 + 全量基线）→ 第 2 轮（微观交叉矩阵）→ 第 3~4 轮（按实证盲区动态重构深挖，穿透底层产品基因、长账龄风险、因果机制与漏斗断点）。
   - 凡枚举可控维度（全量机构、月度/季度序列、模型分档、子产品、还款方式、首复贷）一律**全量输出不截断**，每个比率/均值必带样本量（分子与分母成对输出）；内网不再写长篇商业汇总，把计算与综合交给外网架构师。
4. **两段式极简指令 + Dense-Pack 5.0 无表格连续流光学总线规范（常驻生效）**：
   - 邮件固定分两段：**第一部分（核心数据结论、口径纠偏与研究推演）** + **第二部分（本轮 3~6 条合并聚合查询与输出清单）**；**严禁客套寒暄，严禁在邮件中提及屏幕展示效果、填充率或操作员拍照回传等跨网物理操作细节**，100% 聚焦数据、结论与指令。
   - 合作模式下每轮统一采用 **Dense-Pack 5.1（全屏内缩安全区）**（配套编解码与校验工具见 [dp4_codec.py](./dp4_codec.py)，曲面屏照片高速自动光学解码与 2D Mod-97 代数求解器见 [dp4_optical_decoder.py](./dp4_optical_decoder.py)，彻底废弃旧版 HTML `<table>` 布局）：内网 Python 直出无表格连续等宽流 `dp5_view.html`，**继续保持 `F11` 全屏纯白铺满视口**（保留白屏-黑框锐利边界供曲面网格精准找边），同时将正文区四边内缩至光学安全白边（`body` Flexbox `padding: 16px 36px 28px 36px` + 顶栏 `22px` 浅灰分隔线 `#d1d5db` + `10px` 间距，首行数据距上边框 `48px`，彻底避开曲面屏四边弧面畸变与顶/底阴影带）；采用 `13.5px` Chrome 实测等宽字（`slashed-zero tabular-nums`、`line-height: 1.22`、`letter-spacing: 0.3px`）、奇偶记录白/极浅蓝微底纹 + 蓝字行号、普通行 `inline-block` 不折断 / 超长行逗号 `<wbr>` 换行、内层 `#flow.offsetHeight` JS 二分精准切页、`←/→` 翻页、`+/-` 调字号、顶部 `@D` 字典 + 整数缩放 + 只吐独立正交原子量禁止 `|` 拼格 + 每 30 条附 2D 加权模 97 校验 `~W97;` / `[C:...|G97]`；凡改动渲染器须先在云端无头 Chrome 实测截图核验；禁用二维码/彩码/Base64 保持 100% 透明可审计。
5. **真实商业决策机制（极其关键！）**：
   - 我方**没有统一统筹的“公司自有营销预算池”**，不存在“把 A 行预算挪给 B 行”的跨行统筹；
   - 真实机制是 **单行独立提案**：若分析认为某合作银行值得降息/发券/改券，由业务侧向**该行行方**提双赢建议，只要说服该行行方点头同意即可落地。
   - 因此所有研究与测算，必须先彻底打穿各行底层产品基因、长账龄风险与因果弹性，再直接服务于 **「替该行行方算清净息差增量（NIM）、久期拉长、不良稀释与控险试点护栏」** 的硬核财务与风控账本！

---

## 3. 已核实的内网数仓元数据骨架（脱敏技术参考）

> 以下均为已实查核实的纯技术元数据与方法论避坑规范（无任何敏感机构实数）：

- **引擎与分区铁律**：SparkSQL / Spark 2.3；快照全量表必须取最新 `dt`；借据级 Y 表无 `dt` 且 `mob3_yq / mob6_yq / mob12_yq` 需严格剔除未到期/无表现样本（绝不可拿总笔数当成熟分母，避免近期队列出现 `mob12=0` 假象）。
- **核心表与连接键**：
  - 授信宽表：`dw_fx.dmd_credit_info_a_d_v2`（仅此表含 `department`；`final_result` 包含 `success` 与 `reject` 可直接算前端授信核准率；按 `merchant + uin` 去重取窗口首笔授信；另含高覆盖候选字段 `white_flag`、`lmt_stat`、`lmt_item_stat`、`idcard_prov`、`age`、`gender`、`custinfo_reject_reason`、`zx_status`、`af_result`、`level2~4` 等，具体业务口径以内网知识库核实为准）。
  - 授信决策/模型结果表：`dwd.dwd_rc_ilog_exp_credit_model_a_d`（含已核实授信主分字段）、`dwd.dwd_rc_ilog_exp_credit_result_a_d`（`sx_score`、`sx_cust_lv`）、`dwd.dwd_ilog_results`（`dt` 为快照日非业务日，历史按 `update_time` 过滤，`sx_score` 需 `cast`）。
  - 提现/借据主表：`dw_fx.dmd_withdraw_info_a_d`（`norm_rate`、`dedu_rate`、`his_withdraw_cnt`、`bl_prod_name`（99%+ 非空，真实子产品名！）、`loan_pups_type_name`、`repay_type`、`rfd_mode`、`rollover_flag`、`defer_flag`、`charge_off_flag`、`compen_flag`、`isinternet_loan_flag`、`occupation_category`、`industry_category`、`label` 及提现行为模型分；**注意该表无 `phone_en`、`cust_id` 与审批状态字段，且 `channel1` 在核心机构大量为空，切分子产品应以真实产品字段为准**）；提现模型结果表 `dwd.dwd_rc_ilog_exp_withdraw_model_a_d`（含已核实提现主分字段）。
  - 提现审批链路三表（已实查核实）：`dwd.dwd_loan_withdraw_apply_a_d`（申请）、`dwd.dwd_loan_withdraw_audit_a_d`（提现审核，`audit_status_desc` 为 `accept/reject`，含细分拒单码 `audit_result`，无审级字段）、`dwd.dwd_loan_withdraw_a_d`（放款交易）。
  - 跨部门客户关联铁律（极其关键）：`uin` 为各部门独立生成，跨部门重叠率为 0%；**跨部门自然人关联必须经授信宽表 `uin -> phone_en`（100% 非空）桥接至全公司提现表**；部门内部多机构仍可用 `uin` 直接关联。
  - 借据生命周期表：`dwd.dwd_wide_loans_ious_a_d`（实际结清必看 `close_dt`，严禁用提现表 `int_end_dt`；合同期数与还款方式取 `total_perd` × `rfd_type`；**第 3 轮物理实锤：`rfd_type=2`（先息后本）与 `rfd_type=5` 的 6/12 期（自定义周期性还本还息）过半期仅还 3.5%~5.3% 本金，均为气球贷，极易造成 MOB3 假低、到期才爆雷；`rfd_type=3` 为等额本息、`rfd_type=4` 为等额本金**；另含 `loan_bal_amt`、`overdue_days`、`overdue_capital_amt`、`five_category`、`rollover_flag`、`defer_flag`、`charge_off_flag`、`compen_flag`）。
  - 成熟期 Y 表：`fx_tmp.dmd_fx_inloan_y_table_trx`（全量含 `mob3_*`、`mob6_*`、`mob12_*`、`cur_*`、`rollover_flag`、`defer_flag`；统计时务必按各账龄已满观察期分别筛分母；`fx_tmp.ren_vintage_agg_ious` 不覆盖目标部门，不用）。
  - 营销与触达表：`dwd.dwd_wide_coupon_user_a_d`（`dicount_type_desc`、`coupon_name`、`coupon_free_perd`、`use_coupon_min_loan_perd`、`use_coupon_max_loan_perd`、`invalid_dedu_rule`、`send_coupon_platform_desc`、`activity_name`、`discount_depth` 等字段均高非空；`max_discount_amt` 全为 0，实际减免看提现表 `norm_rate - dedu_rate`；**第 3 轮实锤避坑：北方多行用券高度集中在客户经理/支行线下派发且超六成 `<1h` 当场提现，评估线上唤醒 Lift 必须严格拆开线下经理券 vs 线上自动券及领用时滞，严防内生选择偏差**）、`dwd.dwd_mkt_cpn_use_a_d`、`dwd.dwd_wide_scan_a_d`、`dwd.dwd_mkt_sms_a_d`（无 `uin`，需经 `merchant_code + phone_en -> dwd.dwd_credit` 映射）。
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
  - **已完成第 1 轮**：元数据探针、全量机构活跃/提现审批漏斗、18 月动态与 Vintage、沉睡油箱挤水分层、跨部五分位基准。
  - **已完成第 2 轮**：6 大微观立方体 Mod-97 验签与初版建模，自审暴露 5 大深水盲区，主动暂缓提案转向深度穿透。
  - **已完成第 3 轮（Dense-Pack 5.0 实战首秀大成功：2 张 99%/97% 满屏图传回 911 行 15 张底表）**：物理实锤气球贷（`rfd=2` 及 12 期 `rfd=5`）并击穿 MOB3 假象，查清多家主力行长账龄 MOB6/MOB12 风险分化真相、证伪跨子产品弹性与线下经理面客发券导致的沉睡唤醒 Lift 假象、拉通前端授信核准率漏斗并扫清全部高覆盖业务字段。
  - **已完成第 4 轮（3 张满屏图 1,100 行，2D Mod-97 验签通过）**：实锤超老沉睡池在系统中几乎全为有效额度且正遭全平台他行活跃抢单；验证主力行正式展期几乎为 0，并用严格剔除未到期样本的真成熟分母重算子产品 × 还款方式 MOB6/MOB12 暴露结构分化；实锤重度线下属性与高频小额复贷现象，并意外扫出两家此前未入视野的大体量机构需核实部门归属。
  - **已完成第 5 轮（1 张 Dense-Pack 5.0 满屏图 329 行，零自由文本 PII 泄露，核心表 2D Mod-97 100% 验签通过）**：① 跨部门核验实锤两家未进初筛的大体量机构及两家活跃中盘均 100% 归属业务一部，一部主力版图扩充为 11+2 家；② 锁定同子产品内部精确到 `bp` 的真实 30d 支用价格弹性，发现某优质子产品存在显著正向弹性且低早偿、而同行普惠子产品呈逆向选择，同时识别多家无弹性或降息招致高早偿的机构；③ 破案低支用机构全链路流失（提现点击后放款成功率近 100%，流失全部发生在点击提现前的激活断层）并拿到合规短码提现拒因分布；④ 彻底拆开 `gap=0` 在贷分笔叠加与 `gap=1` 结清后 0~3 天真过桥倒贷，洗清北方主力行高倒贷嫌疑并实锤两家高倒贷短久期机构。
  - **已完成第 6 轮（1 张 Dense-Pack 5.0 满屏图 280 行，核心表 2D Mod-97 100% 验签通过，全量 13 家核心/活跃机构零盲区穿透收官！）**：完整补齐第 5 轮新确认的 2 家大体量机构与 2 家活跃中盘的 18 月趋势、子产品 × 还款方式真成熟 MOB6/MOB12 与不良余额比、前端授信漏斗、线下经理券 vs 线上券拆解、同产品价格弹性甜点、沉睡活额度跨行抢单与 `gap=0/1` 复贷结构（同步抓获纯技术防坑点：部分子产品提现表 `dedu_rate` 为 0/空，估算贴息切忌无保护做 `norm_rate - dedu_rate`）。
  - **当前阶段（转入第二阶段：业务破局导向 × 因果滚动深探，暂不归档）**：前 6 轮完成了全量主力行的静态 CT 扫描；现已立项 5 大业务破局主线（定价 vs 额度因果解耦、跨行抢单逐户配对攻防、现行券规则武器库与真实 180d 久期解剖、线下支行方差与风险手术刀、停核巨头白名单隔离重启），并已通过 Gmail 发出 **`[COOP-CMD | DEPT1-STRAT-V2 | 第7轮]`** 首轮破局指令（`T7.1` 五维锁死剥离定价与额度混杂、`T7.2a/b` 5 行跨行抢单逐户利率/额度配对四象限、`T7.3` 4 大增长行现行券规则与 180d 真实留存人天、`T7.4a/b/c` 增长引擎风险队列/缺分跨行核验与等额本息手术切面），**等待用户回传 `dp5_r7_view.html`（1~2 页满屏照片）**。

---

## 5. 本地 → Antigravity 云端运行边界说明

| 能力 | 本地 Windows | Antigravity 云端（Remote Agents Linux 容器） |
|---|---|---|
| 代码阅读/修改、Git 提交、高密度截图裁剪核验、云端二次建模、写 `[COOP-CMD]` | ✅ 完全支持 | ✅ 完全支持（核心工作流无损迁移） |
| `coop_mailer.py` 跨平台发邮件 | ✅ Windows DPAPI 自动读取（SMTP_SSL） | ✅ 默认自动调用已连接的 **Gmail 插件**（HTTPS REST API，不走 465 端口），云端仅需保留收件人环境变量 `COOP_MAIL_TO` 或 `COOP_SMTP_TO`（其余 `COOP_SMTP_*` 非必需）；亦支持 `--draft` 草稿与 `--transport smtp` 备用 |
| `dp4_optical_decoder.py`（曲面屏照片高速光学解码 + 2D Mod-97 求解） | ✅ 支持（需 Pillow；无 `gcc` 时自动降级纯 Python 核） | ✅ 完全支持（内联 `gcc -O3 -ffast-math -march=native` C 核 + `heif-convert` + `tesseract` 无硬编码域自适应自举；`python3 dp4_optical_decoder.py decode <photos...> --out-dir <dir>` 一键输出 `verified_tables.json` 与 `review_sheet.png`） |
| `pm_bot.mjs test --offline` / `coop_mailer.py self-test` | ✅ 零依赖直接运行 | ✅ 零依赖直接运行（已配 `setup.sh`） |
| `wecom_files.py`（读本机企微文件缓存） | ✅ 仅本机可用 | ❌ 云端无本机企微目录，不迁移 |
| 跨会话业务共享记忆（私有 Google Drive） | ✅ 网页/客户端随时只读查看 | ✅ 通过项目 `<project_resources>` 自动挂载私有 Drive 文件夹；所有会话按 `AGENTS.md` 第 4 节自动静默双向同步（启动及新话题自动拉取、产生实质业务增量自动分文件写回 `threads/` 并合并更新 `00_PROJECT_MEMORY.md`，免手动口令；与公开 GitHub 仓库严格物理隔离） |
| 本地涉密终稿报告与 `.env.local` / `.dpapi` | ✅ 留存本机做冷备份 | ❌ 已通过 `.gitignore` 严禁上云；绝不提交至 GitHub |

