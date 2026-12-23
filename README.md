<img src="assets/icon.svg" width="64" height="64" alt="">

# 企业微信群聊项目管理机器人（企微智能表格版）

基于**企业微信智能表格（SmartSheet）+ 官方智能机器人长连接（`wss://openws.work.weixin.qq.com`）+ 官方 `@wecom/cli`**，零外部 npm 依赖、零风控、无需公网服务器。

- **可视化看板**：所有任务实时同步到企微「智能表格」（含标准 10 列字段 + 按状态分组的「状态看板」视图），群成员随时点开看进度、拖看板。
- **群内极速交互**：把机器人拉进项目群，大家直接 `@机器人` 建任务、改状态、查逾期、一键出周报。
- **独立可迁移**：单目录纯 Node.js 脚本，试用期跑在本机，正式用直接拷到 24 小时内网机或云服务器即可独立运行。

---

## 快速上线（3 步）

### 第 1 步：配置机器人长连接凭证
在 `.env.local` 中填入你的智能机器人 `BotID` 与 `Secret`（已加入 `.gitignore`）：
```env
WECOM_BOT_ID=你的BotID
WECOM_BOT_SECRET=你的Secret
```

### 第 2 步：完成一次官方 `@wecom/cli` 智能表格授权
在交互式 PowerShell 终端中运行一次：
```powershell
npx.cmd -y @wecom/cli auth init --manual
# 检查状态（显示 authorized 即成功）
node pm_bot.mjs status
```

### 第 3 步：启动群聊项目管理机器人
```powershell
# 运行自动化自检（含 wecom-cli --dry-run 结构校验）
node pm_bot.mjs test

# 启动常驻服务（可选 --daily 09:30 开启每日风险/到期巡检推送）
node pm_bot.mjs serve --daily 09:30
```

> 在企业微信里把机器人的「可使用的成员」调整为项目群成员后拉进群即可全群使用；不同群可各自绑定不同的智能表格。

---

## 群内常用指令（直接 `@机器人` + 指令）

| 指令示例 | 作用 |
|---|---|
| `初始化看板 示范项目看板` | 自动新建企微智能表格（含 10 列项目字段 + 状态看板）并绑定本群 |
| `绑定表格 <智能表格链接>` | 绑定已创建好的企微智能表格 |
| `新建 示范接口联调 项目:示范项目 @张三 周五前 高优` | 创建任务并实时写入智能表格（自动分配编号 `T001`） |
| `#T001 进行中` / `#T001 已完成` | 一键更新任务状态 |
| `#T001 阻塞 等对方发测试证书` | 标记阻塞并记录阻塞原因 |
| `#T001 @李四 截止:12-25` | 变更负责人或截止日期 |
| `看板` | 输出各状态统计、逾期/今日到期数及智能表格直达链接 |
| `列表` / `列表 全部` / `列表 阻塞` / `列表 示范项目` | 按状态或项目筛选任务 |
| `我的` | 查看当前发消息人名下的全部任务 |
| `逾期` | 查看已逾期、阻塞与今日到期风险项 |
| `周报` / `周报 示范项目` | 从智能表格实时生成 Markdown 项目周报 |

---

## 附带工具
- [coop_mailer.py](./coop_mailer.py)：COOP-MODE 外网架构师跨平台发信工具（云端优先自动调用已连接的 Gmail 插件 HTTPS 发信，仅需收件人地址；本地/备用支持 Windows DPAPI 与 `COOP_SMTP_*` SMTP_SSL）。
- [dp4_codec.py](./dp4_codec.py)：Dense-Pack 5.1（全屏内缩安全区）无表格连续流编解码与 2D 加权模 97（`W97 / C97 / G97`）校验库（纯标准库零依赖）。
- [dp4_optical_decoder.py](./dp4_optical_decoder.py)：Dense-Pack 5.0/5.1 曲面屏手机照片（HEIC/JPG/PNG）高速全自动光学解码器（`min(R,G)` 彩色墨水增强 + 自动曲面网格校正 + 无硬编码合成字体/Tesseract-W97 域自适应自举 + 内联 C/SIMD 加速多线程模板匹配 + 严格 2D Mod-97 代数剥离求解 + 残差自动裁图审校，支持 `self-test` 合成端到端自检）。
- [wecom_files.py](./wecom_files.py)：企业微信本地接收文件缓存与微盘只读整理/全文检索工具（仅本机运行）。
- [wecom_aibot.mjs](./wecom_aibot.mjs)：智能机器人长连接本地文件助手。
- [wecom_bot.py](./wecom_bot.py)：企业微信普通群机器人 Webhook 推送客户端。
- 交接上下文与架构规范见 [HANDOFF.md](./HANDOFF.md) 与 [AGENTS.md](./AGENTS.md)。
