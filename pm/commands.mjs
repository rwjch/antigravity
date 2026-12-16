/**
 * Project Management natural-ish command parser & SmartSheet business logic.
 * Designed for WeCom group chats (@bot ...) and direct chats.
 */

import { DEFAULT_SHEET_TITLE } from './smartsheet_client.mjs';

const STATUS_ALIASES = {
  待办: '待办',
  未开始: '待办',
  todo: '待办',
  进行中: '进行中',
  开始: '进行中',
  处理中: '进行中',
  doing: '进行中',
  阻塞: '阻塞',
  卡住: '阻塞',
  风险: '阻塞',
  blocked: '阻塞',
  已完成: '已完成',
  完成: '已完成',
  搞定: '已完成',
  done: '已完成',
  已取消: '已取消',
  取消: '已取消',
  作废: '已取消',
  cancel: '已取消',
};

const PRIORITY_ALIASES = {
  p0: 'P0-紧急',
  'p0-紧急': 'P0-紧急',
  紧急: 'P0-紧急',
  特急: 'P0-紧急',
  p1: 'P1-高',
  'p1-高': 'P1-高',
  高优: 'P1-高',
  高: 'P1-高',
  p2: 'P2-中',
  'p2-中': 'P2-中',
  中: 'P2-中',
  普通: 'P2-中',
  p3: 'P3-低',
  'p3-低': 'P3-低',
  低: 'P3-低',
};

const WEEKDAY_MAP = { 日: 0, 天: 0, 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6 };

export function formatDate(dt) {
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function todayStr(now = new Date()) {
  return formatDate(now);
}

/** Parse Chinese / ISO date expressions like 今天, 明天, 后天, 周五, 下周三, 12-20, 2026-12-20. */
export function parseDueDate(token, now = new Date()) {
  const s = token.replace(/前$|截止[:：]?/g, '').trim();
  const base = new Date(now.getFullYear(), now.getMonth(), now.getDate());

  if (s === '今天' || s === '今日') return formatDate(base);
  if (s === '明天' || s === '明日') {
    base.setDate(base.getDate() + 1);
    return formatDate(base);
  }
  if (s === '后天') {
    base.setDate(base.getDate() + 2);
    return formatDate(base);
  }

  const wm = s.match(/^(本|这|下)?(?:周|星期)([一二三四五六日天])$/);
  if (wm) {
    const prefix = wm[1] || '';
    const targetDow = WEEKDAY_MAP[wm[2]];
    const curDow = base.getDay();
    let delta = targetDow - curDow;
    if (prefix === '下') {
      delta += 7;
    } else if (delta < 0) {
      delta += 7;
    }
    base.setDate(base.getDate() + delta);
    return formatDate(base);
  }

  const full = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
  if (full) {
    return `${full[1]}-${String(full[2]).padStart(2, '0')}-${String(full[3]).padStart(2, '0')}`;
  }

  const short = s.match(/^(\d{1,2})[-/.](\d{1,2})$/);
  if (short) {
    const y = base.getFullYear();
    const mo = Number(short[1]);
    const da = Number(short[2]);
    if (mo >= 1 && mo <= 12 && da >= 1 && da <= 31) {
      return `${y}-${String(mo).padStart(2, '0')}-${String(da).padStart(2, '0')}`;
    }
  }
  return null;
}

/** Strip leading @BotName mentions from WeCom group messages. */
export function cleanMentionPrefix(rawText) {
  let s = (rawText || '').trim();
  // Remove leading @xxx mentions inserted by WeCom group chat
  s = s.replace(/^(?:@[^\s\u2005]+[\s\u2005]+)+/, '').trim();
  return s;
}

export function normalizeStatus(raw) {
  if (!raw) return null;
  return STATUS_ALIASES[raw.trim().toLowerCase()] || STATUS_ALIASES[raw.trim()] || null;
}

export function normalizePriority(raw) {
  if (!raw) return null;
  return PRIORITY_ALIASES[raw.trim().toLowerCase()] || PRIORITY_ALIASES[raw.trim()] || null;
}

/** Parse a "新建 ..." command flexibly with natural Chinese tokens. */
export function parseCreateTaskArgs(rest, senderName = '', now = new Date()) {
  const tokens = rest.split(/\s+/).filter(Boolean);
  let project = '默认项目';
  let owner = senderName || '待认领';
  let priority = 'P2-中';
  let dueDate = '';
  let notes = '';
  const titleParts = [];

  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];

    // Key-value forms: 项目:xxx / 负责人:xxx / 截止:xxx / 备注:xxx / 优先级:xxx
    const kv = tok.match(/^(项目|客户|负责人|截止|日期|优先级|备注|说明)[:：](.+)$/);
    if (kv) {
      const k = kv[1];
      const v = kv[2].trim();
      if (k === '项目' || k === '客户') project = v;
      else if (k === '负责人') owner = v.replace(/^@/, '');
      else if (k === '截止' || k === '日期') dueDate = parseDueDate(v, now) || v;
      else if (k === '优先级') priority = normalizePriority(v) || priority;
      else if (k === '备注' || k === '说明') notes = [notes, v].filter(Boolean).join(' ');
      continue;
    }

    // Inline @owner
    if (tok.startsWith('@') && tok.length > 1) {
      owner = tok.slice(1);
      continue;
    }

    // Inline priority
    const pr = normalizePriority(tok);
    if (pr) {
      priority = pr;
      continue;
    }

    // Inline due date (今天/明天/周五/周五前/12-20/2026-12-20)
    const dt = parseDueDate(tok, now);
    if (dt) {
      dueDate = dt;
      continue;
    }

    titleParts.push(tok);
  }

  return {
    project,
    title: titleParts.join(' ').trim(),
    status: '待办',
    priority,
    owner,
    startDate: todayStr(now),
    dueDate,
    notes,
  };
}

function nextTaskCode(existingTasks) {
  let maxNum = 0;
  for (const t of existingTasks) {
    const m = String(t.code || '').match(/^T(\d+)$/i);
    if (m) maxNum = Math.max(maxNum, Number(m[1]));
  }
  return `T${String(maxNum + 1).padStart(3, '0')}`;
}

function daysBetween(dateA, dateB) {
  const a = new Date(dateA + 'T00:00:00');
  const b = new Date(dateB + 'T00:00:00');
  return Math.round((b - a) / 86400000);
}

function isOverdue(task, today) {
  if (!task.dueDate) return false;
  if (task.status === '已完成' || task.status === '已取消') return false;
  return task.dueDate < today;
}

function statusBadge(status) {
  const map = { 待办: '⬜', 进行中: '🟦', 阻塞: '🟥', 已完成: '✅', 已取消: '⚪' };
  return map[status] || '▫️';
}

function formatTaskLine(t, today) {
  const overdueTag = isOverdue(t, today) ? ` **⚠️逾期${daysBetween(t.dueDate, today)}天**` : '';
  const duePart = t.dueDate ? ` | 截止 \`${t.dueDate}\`` : '';
  const projPart = t.project && t.project !== '默认项目' ? `[${t.project}] ` : '';
  const notePart = t.notes ? ` — _${t.notes}_` : '';
  return `- ${statusBadge(t.status)} **\`${t.code || t.recordId.slice(-4)}\`** \`${t.status}\` ${projPart}${t.title}（${t.priority} | 负责人: ${t.owner}${duePart}）${overdueTag}${notePart}`;
}

export class ProjectManagerEngine {
  constructor({ store, registry }) {
    this.store = store;
    this.registry = registry;
  }

  handleMessage({ rawText, chatId = 'direct', senderId = '', senderName = '', now = new Date() }) {
    const text = cleanMentionPrefix(rawText);
    const today = todayStr(now);
    const board = this.registry.getBoard(chatId);
    const displayUser = senderName || senderId || '成员';

    if (!text || /^(帮助|help|菜单|指令)$/i.test(text)) {
      return this._helpMarkdown(board);
    }

    // 1. 初始化看板 [名称]
    const initMatch = text.match(/^(?:初始化看板|创建看板|init)(?:\s+(.+))?$/i);
    if (initMatch) {
      const boardName = (initMatch[1] || '项目任务管理看板').trim();
      const created = this.store.createBoard(boardName, DEFAULT_SHEET_TITLE);
      this.registry.setBoard(chatId, created);
      return [
        `### ✅ 项目智能表格已创建并绑定本群`,
        `- **表格名称**：${created.docName}`,
        `- **工作表**：\`${created.sheetTitle}\``,
        `- **看板链接**：${created.url || created.docid}`,
        '',
        '> 群成员点击上方链接即可直接查看/拖拽「状态看板」；在群里随时 `@机器人 新建 ...` 也会实时同步到这张智能表格！',
      ].join('\n');
    }

    // 2. 绑定已有智能表格
    const bindMatch = text.match(/^(?:绑定表格|绑定看板|bind)\s+(\S+)(?:\s+(.+))?$/i);
    if (bindMatch) {
      const docidOrUrl = bindMatch[1].trim();
      const sheetTitle = bindMatch[2]?.trim() || null;
      const bound = this.store.inspectBoard(docidOrUrl, sheetTitle);
      this.registry.setBoard(chatId, bound);
      return [
        `### ✅ 已绑定企业微信智能表格`,
        `- **表格名称**：${bound.docName}`,
        `- **子表**：\`${bound.sheetTitle}\``,
        `- **链接**：${bound.url || bound.docid}`,
      ].join('\n');
    }

    if (!board) {
      return [
        '### 尚未绑定项目智能表格',
        '请先执行以下任一操作：',
        '1. 发送 **`初始化看板 项目名称`** — 自动新建一张企微智能表格（含任务字段与状态看板）并绑定本群；',
        '2. 发送 **`绑定表格 <企微智能表格链接>`** — 绑定你已创建好的智能表格。',
      ].join('\n');
    }

    // 3. 看板总览
    if (/^(看板|总览|概览|board|status)$/i.test(text)) {
      return this._boardOverview(board, chatId, today);
    }

    // 4. 新建任务
    const addMatch = text.match(/^(?:新建|建任务|加任务|创建任务|add)\s+(.+)$/i);
    if (addMatch) {
      const parsed = parseCreateTaskArgs(addMatch[1], displayUser, now);
      if (!parsed.title) {
        return '请输入任务名称，例如：`新建 示范银行接口联调 项目:示范项目 @张三 周五前 高优`';
      }
      const existing = this.store.listTasks(board, null);
      const code = nextTaskCode(existing);
      const newTask = { ...parsed, code, chatId };
      this.store.addTask(board, newTask);
      return [
        `### ✅ 已同步写入智能表格：**\`${code}\`**`,
        formatTaskLine(newTask, today),
        board.url ? `\n[打开智能表格看板](${board.url})` : '',
      ]
        .filter(Boolean)
        .join('\n');
    }

    // 5. 快捷更新：#T001 完成 / 更新 T001 进行中 备注 / T001 阻塞 原因
    const updMatch = text.match(/^(?:更新\s+|修改\s+)?#?(T\d+)\s+(.+)$/i);
    if (updMatch) {
      const code = updMatch[1].toUpperCase();
      const rest = updMatch[2].trim();
      return this._updateTaskByCode(board, chatId, code, rest, now, today);
    }

    // 6. 我的任务
    if (/^(我的|我的任务|mine|me)$/i.test(text)) {
      const tasks = this.store.listTasks(board, chatId);
      const mine = tasks.filter(
        (t) =>
          t.status !== '已取消' &&
          (t.owner.includes(displayUser) || (senderId && t.owner.includes(senderId))),
      );
      if (!mine.length) {
        return `当前智能表格中暂未找到负责人包含 **${displayUser}** 的任务。`;
      }
      return [
        `### 📋 ${displayUser} 名下的任务（共 ${mine.length} 项）`,
        ...mine.map((t) => formatTaskLine(t, today)),
      ].join('\n');
    }

    // 7. 逾期 / 阻塞风险
    if (/^(逾期|查逾期|风险|阻塞|overdue|risk)$/i.test(text)) {
      return this.buildRiskDigest(board, chatId, today);
    }

    // 8. 周报
    const repMatch = text.match(/^(?:周报|项目周报|汇报|report)(?:\s+(.+))?$/i);
    if (repMatch) {
      const projectFilter = repMatch[1]?.trim() || null;
      return this.buildWeeklyReport(board, chatId, today, projectFilter);
    }

    // 9. 列表 [状态或项目]
    const listMatch = text.match(/^(?:列表|查任务|任务|list)(?:\s+(.+))?$/i);
    if (listMatch) {
      const filterArg = listMatch[1]?.trim() || '';
      const tasks = this.store.listTasks(board, chatId);
      let filtered = tasks;
      let label = '全部活跃任务';
      if (!filterArg) {
        filtered = tasks.filter((t) => t.status !== '已完成' && t.status !== '已取消');
      } else if (filterArg === '全部' || filterArg.toLowerCase() === 'all') {
        label = '全部任务';
      } else {
        const st = normalizeStatus(filterArg);
        if (st) {
          filtered = tasks.filter((t) => t.status === st);
          label = `状态为「${st}」的任务`;
        } else {
          filtered = tasks.filter((t) => t.project.includes(filterArg) || t.owner.includes(filterArg) || t.title.includes(filterArg));
          label = `匹配「${filterArg}」的任务`;
        }
      }
      if (!filtered.length) return `智能表格中暂无 ${label}。`;
      return [
        `### 📋 ${label}（共 ${filtered.length} 项）`,
        ...filtered.slice(0, 25).map((t) => formatTaskLine(t, today)),
        filtered.length > 25 ? `\n> 其余 ${filtered.length - 25} 项请直接打开智能表格查看。` : '',
        board.url ? `\n[打开智能表格看板](${board.url})` : '',
      ]
        .filter(Boolean)
        .join('\n');
    }

    return [
      `未能识别指令：**${text}**`,
      '发送 **`帮助`** 查看可用项目管理命令，或发送 **`看板`** 查看当前进度。',
    ].join('\n');
  }

  _updateTaskByCode(board, chatId, code, rest, now, today) {
    const tasks = this.store.listTasks(board, chatId);
    const target = tasks.find((t) => String(t.code || '').toUpperCase() === code);
    if (!target) {
      return `未在当前群绑定的智能表格中找到编号 **\`${code}\`**。发送 \`列表 全部\` 查看所有编号。`;
    }

    const tokens = rest.split(/\s+/).filter(Boolean);
    const patch = {};
    const extraNotes = [];

    for (const tok of tokens) {
      const kv = tok.match(/^(项目|负责人|截止|日期|优先级|状态|备注|原因)[:：](.+)$/);
      if (kv) {
        const [, k, v] = kv;
        if (k === '项目') patch.project = v;
        else if (k === '负责人') patch.owner = v.replace(/^@/, '');
        else if (k === '截止' || k === '日期') patch.dueDate = parseDueDate(v, now) || v;
        else if (k === '优先级') patch.priority = normalizePriority(v) || target.priority;
        else if (k === '状态') patch.status = normalizeStatus(v) || target.status;
        else if (k === '备注' || k === '原因') extraNotes.push(v);
        continue;
      }
      if (tok.startsWith('@') && tok.length > 1) {
        patch.owner = tok.slice(1);
        continue;
      }
      const st = normalizeStatus(tok);
      if (st && !patch.status) {
        patch.status = st;
        continue;
      }
      const pr = normalizePriority(tok);
      if (pr && !patch.priority) {
        patch.priority = pr;
        continue;
      }
      const dt = parseDueDate(tok, now);
      if (dt && !patch.dueDate) {
        patch.dueDate = dt;
        continue;
      }
      extraNotes.push(tok);
    }

    if (extraNotes.length) {
      patch.notes = extraNotes.join(' ');
    }

    if (Object.keys(patch).length === 0) {
      return `未解析到要修改的字段，示例：\`#${code} 已完成\` 或 \`#${code} 阻塞 等对方提供证书\` 或 \`#${code} @李四 截止:12-20\``;
    }

    this.store.updateTask(board, target.recordId, patch);
    const updated = { ...target, ...patch };
    return [
      `### 🔄 已同步更新智能表格：**\`${code}\`**`,
      formatTaskLine(updated, today),
    ].join('\n');
  }

  _boardOverview(board, chatId, today) {
    const tasks = this.store.listTasks(board, chatId);
    const counts = { 待办: 0, 进行中: 0, 阻塞: 0, 已完成: 0, 已取消: 0 };
    let overdue = 0;
    let dueToday = 0;
    for (const t of tasks) {
      if (counts[t.status] !== undefined) counts[t.status]++;
      if (isOverdue(t, today)) overdue++;
      if (t.dueDate === today && t.status !== '已完成' && t.status !== '已取消') dueToday++;
    }
    return [
      `### 📊 ${board.docName || '项目任务看板'} 实时概览`,
      `> ⬜ 待办 **${counts.待办}** | 🟦 进行中 **${counts.进行中}** | 🟥 阻塞 **${counts.阻塞}** | ✅ 已完成 **${counts.已完成}**`,
      `> ⚠️ 已逾期：**${overdue}** 项 | 📅 今日到期：**${dueToday}** 项`,
      board.url ? `\n🔗 智能表格直达：${board.url}` : '',
      '\n发送 `列表` 查看活跃任务，`逾期` 查看风险项，`周报` 一键生成项目周报。',
    ]
      .filter(Boolean)
      .join('\n');
  }

  buildRiskDigest(board, chatId, today) {
    const tasks = this.store.listTasks(board, chatId);
    const overdue = tasks.filter((t) => isOverdue(t, today));
    const blocked = tasks.filter((t) => t.status === '阻塞');
    const dueToday = tasks.filter((t) => t.dueDate === today && t.status !== '已完成' && t.status !== '已取消');

    if (!overdue.length && !blocked.length && !dueToday.length) {
      return `### ✅ 今日风险巡检（${today}）\n当前无逾期、无阻塞、无今日到期未完成项，进度健康！`;
    }

    const lines = [`### 🚨 项目风险与到期提醒（${today}）`];
    if (overdue.length) {
      lines.push(`\n**已逾期（${overdue.length} 项）**`);
      lines.push(...overdue.map((t) => formatTaskLine(t, today)));
    }
    if (blocked.length) {
      lines.push(`\n**阻塞项（${blocked.length} 项）**`);
      lines.push(...blocked.map((t) => formatTaskLine(t, today)));
    }
    if (dueToday.length) {
      lines.push(`\n**今日到期（${dueToday.length} 项）**`);
      lines.push(...dueToday.map((t) => formatTaskLine(t, today)));
    }
    if (board.url) lines.push(`\n🔗 [打开智能表格更新进度](${board.url})`);
    return lines.join('\n');
  }

  buildWeeklyReport(board, chatId, today, projectFilter = null) {
    let tasks = this.store.listTasks(board, chatId);
    if (projectFilter) {
      tasks = tasks.filter((t) => t.project.includes(projectFilter));
    }
    const done = tasks.filter((t) => t.status === '已完成');
    const doing = tasks.filter((t) => t.status === '进行中');
    const todo = tasks.filter((t) => t.status === '待办');
    const risk = tasks.filter((t) => t.status === '阻塞' || isOverdue(t, today));

    const scope = projectFilter ? `（${projectFilter}）` : '';
    const lines = [
      `### 📑 项目进度周报${scope} — ${today}`,
      `> 总计 **${tasks.length}** 项：已完成 **${done.length}** / 进行中 **${doing.length}** / 待办 **${todo.length}** / 风险阻塞 **${risk.length}**`,
    ];

    lines.push('\n**一、已完成事项**');
    lines.push(...(done.length ? done.map((t) => formatTaskLine(t, today)) : ['- 暂无']));

    lines.push('\n**二、进行中事项**');
    lines.push(...(doing.length ? doing.map((t) => formatTaskLine(t, today)) : ['- 暂无']));

    lines.push('\n**三、风险与阻塞项**');
    lines.push(...(risk.length ? risk.map((t) => formatTaskLine(t, today)) : ['- 暂无风险项']));

    lines.push('\n**四、待办计划**');
    lines.push(...(todo.length ? todo.slice(0, 10).map((t) => formatTaskLine(t, today)) : ['- 暂无']));

    if (board.url) lines.push(`\n🔗 数据来源（企微智能表格）：${board.url}`);
    return lines.join('\n');
  }

  _helpMarkdown(board) {
    return [
      '### 🛠️ 群聊项目管理助手（企微智能表格版）',
      board?.url ? `> 当前绑定看板：${board.url}` : '> 当前尚未绑定看板，请先发 `初始化看板 项目名`',
      '',
      '**常用指令（群内直接 `@机器人` + 指令）**：',
      '- `初始化看板 [名称]`：新建企微智能表格并绑定本群',
      '- `绑定表格 <链接>`：绑定已有智能表格',
      '- `新建 <任务名> [项目:xxx] [@负责人] [周五前/12-20] [高优/P0]`：建任务并写入智能表格',
      '- `#T001 完成` / `#T001 进行中` / `#T001 阻塞 原因`：一键改状态与备注',
      '- `#T001 @李四 截止:12-25`：改负责人或截止日期',
      '- `看板`：查看统计概览与表格直达链接',
      '- `列表 [全部|进行中|阻塞|项目名]`：查看任务列表',
      '- `我的`：查看我负责的任务',
      '- `逾期`：查看已逾期、阻塞与今日到期任务',
      '- `周报 [项目名]`：实时从智能表格生成项目周报',
    ].join('\n');
  }
}
