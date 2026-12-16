/**
 * Official WeCom SmartSheet (企微智能表格) data adapter via `@wecom/cli`.
 *
 * - Zero external dependencies (pure Node.js built-ins).
 * - Uses official `wecom-cli smartsheet ...` commands (validated against CLI schema).
 * - Supports `--mock` mode for local offline testing without touching WeCom cloud.
 */

import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, '..');

export const DEFAULT_SHEET_TITLE = '任务清单';

export const STATUS_OPTIONS = ['待办', '进行中', '阻塞', '已完成', '已取消'];
export const PRIORITY_OPTIONS = ['P0-紧急', 'P1-高', 'P2-中', 'P3-低'];

/** Standard WeCom SmartSheet field definitions for Project Management. */
export function buildProjectFieldsSchema() {
  return [
    { field_title: '任务编号', field_type: 'FIELD_TYPE_TEXT' },
    { field_title: '所属项目', field_type: 'FIELD_TYPE_TEXT' },
    { field_title: '任务名称', field_type: 'FIELD_TYPE_TEXT' },
    {
      field_title: '状态',
      field_type: 'FIELD_TYPE_SINGLE_SELECT',
      property_single_select: {
        is_quick_add: true,
        options: [
          { id: 'st_todo', text: '待办', style: 1 },
          { id: 'st_doing', text: '进行中', style: 2 },
          { id: 'st_blocked', text: '阻塞', style: 5 },
          { id: 'st_done', text: '已完成', style: 4 },
          { id: 'st_cancel', text: '已取消', style: 7 },
        ],
      },
    },
    {
      field_title: '优先级',
      field_type: 'FIELD_TYPE_SINGLE_SELECT',
      property_single_select: {
        is_quick_add: true,
        options: [
          { id: 'pr_p0', text: 'P0-紧急', style: 5 },
          { id: 'pr_p1', text: 'P1-高', style: 6 },
          { id: 'pr_p2', text: 'P2-中', style: 2 },
          { id: 'pr_p3', text: 'P3-低', style: 7 },
        ],
      },
    },
    { field_title: '负责人', field_type: 'FIELD_TYPE_TEXT' },
    {
      field_title: '开始日期',
      field_type: 'FIELD_TYPE_DATE_TIME',
      property_date_time: { format: 'yyyy/mm/dd', auto_fill: false },
    },
    {
      field_title: '截止日期',
      field_type: 'FIELD_TYPE_DATE_TIME',
      property_date_time: { format: 'yyyy/mm/dd', auto_fill: false },
    },
    { field_title: '阻塞原因与备注', field_type: 'FIELD_TYPE_TEXT' },
    { field_title: '所属群ID', field_type: 'FIELD_TYPE_TEXT' },
  ];
}

let cachedCliCmd = null;

/** Locate cached wecom-cli binary directly (avoids Windows cmd.exe quote mangling & npx startup delay). */
export function resolveWecomCli() {
  if (cachedCliCmd) return cachedCliCmd;

  if (process.env.WECOM_CLI_BIN && fs.existsSync(process.env.WECOM_CLI_BIN)) {
    cachedCliCmd = { bin: process.env.WECOM_CLI_BIN, prefixArgs: [] };
    return cachedCliCmd;
  }

  const isWin = process.platform === 'win32';
  const exeName = isWin ? 'wecom-cli.exe' : 'wecom-cli';
  const cacheCandidates = new Set(
    [
      process.env.NODE_HOME ? path.join(process.env.NODE_HOME, 'node_cache') : '',
      process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, 'npm-cache') : '',
      process.env.APPDATA ? path.join(process.env.APPDATA, 'npm-cache') : '',
      path.join(process.env.USERPROFILE || process.env.HOME || '', '.npm'),
    ].filter(Boolean),
  );

  // Also query npm config get cache as fallback
  try {
    const npmBin = isWin ? 'npm.cmd' : 'npm';
    const out = execFileSync(npmBin, ['config', 'get', 'cache'], {
      encoding: 'utf8',
      timeout: 5000,
      shell: isWin,
      stdio: ['ignore', 'pipe', 'ignore'],
    }).trim();
    if (out) cacheCandidates.add(out);
  } catch {}

  for (const cacheRoot of cacheCandidates) {
    const npxDir = path.join(cacheRoot, '_npx');
    if (!fs.existsSync(npxDir)) continue;
    try {
      for (const hashDir of fs.readdirSync(npxDir)) {
        const nm = path.join(npxDir, hashDir, 'node_modules', '@wecom');
        if (!fs.existsSync(nm)) continue;
        for (const sub of fs.readdirSync(nm)) {
          const direct = path.join(nm, sub, 'bin', exeName);
          if (fs.existsSync(direct)) {
            cachedCliCmd = { bin: direct, prefixArgs: [] };
            return cachedCliCmd;
          }
        }
      }
    } catch {}
  }

  cachedCliCmd = { bin: isWin ? 'npx.cmd' : 'npx', prefixArgs: ['-y', '@wecom/cli'] };
  return cachedCliCmd;
}

export function runWecomCli(args, { dryRun = false, timeout = 30000 } = {}) {
  const { bin, prefixArgs } = resolveWecomCli();
  const finalArgs = [...prefixArgs, ...args];
  if (dryRun) finalArgs.push('--dry-run');

  let stdout = '';
  try {
    stdout = execFileSync(bin, finalArgs, {
      encoding: 'utf8',
      timeout,
      maxBuffer: 10 * 1024 * 1024,
      shell: bin.endsWith('.cmd'),
      stdio: ['ignore', 'pipe', 'pipe'],
    });
  } catch (err) {
    const out = (err.stdout || '').toString().trim();
    const errText = (err.stderr || '').toString().trim();
    // wecom-cli returns structured JSON errors on stdout
    if (out.startsWith('{')) {
      try {
        const parsed = JSON.parse(out);
        const msg = parsed?.error?.message || parsed?.errmsg || out;
        throw new Error(`wecom-cli 错误: ${msg}`);
      } catch (e) {
        if (e.message.startsWith('wecom-cli 错误:')) throw e;
      }
    }
    throw new Error(`wecom-cli 执行失败: ${out || errText || err.message}`);
  }

  const trimmed = stdout.trim();
  if (!trimmed) return {};
  try {
    return JSON.parse(trimmed);
  } catch {
    return { raw: trimmed };
  }
}

export function checkWecomCliAuth() {
  try {
    const res = runWecomCli(['auth', 'show']);
    const raw = typeof res.raw === 'string' ? res.raw : JSON.stringify(res);
    const authorized = !/unauthorized/i.test(raw) && !res.error;
    return { authorized, detail: raw };
  } catch (err) {
    return { authorized: false, detail: err.message };
  }
}

/** Extract clean text from WeCom SmartSheet cell value (handles text arrays, select objects, timestamps). */
export function unwrapCellValue(val) {
  if (val === null || val === undefined) return '';
  if (typeof val === 'string') return val.trim();
  if (typeof val === 'number' || typeof val === 'boolean') return String(val);
  if (Array.isArray(val)) {
    return val
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') return item.text || item.name || item.user_id || item.id || '';
        return '';
      })
      .filter(Boolean)
      .join(', ')
      .trim();
  }
  if (typeof val === 'object') {
    if (typeof val.text === 'string') return val.text.trim();
    if (Array.isArray(val.value)) return unwrapCellValue(val.value);
    if (val.value !== undefined) return unwrapCellValue(val.value);
  }
  return '';
}

export function dateStrToTimestampMs(dateStr) {
  if (!dateStr) return null;
  const m = String(dateStr).match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$/);
  if (!m) return null;
  const dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 12, 0, 0);
  return String(dt.getTime());
}

export function timestampToDateStr(val) {
  const s = unwrapCellValue(val);
  if (!s) return '';
  if (/^\d{4}[-/]\d{1,2}[-/]\d{1,2}/.test(s)) {
    const m = s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/);
    return `${m[1]}-${String(m[2]).padStart(2, '0')}-${String(m[3]).padStart(2, '0')}`;
  }
  if (/^\d{10,13}$/.test(s)) {
    const ms = s.length === 10 ? Number(s) * 1000 : Number(s);
    const dt = new Date(ms);
    if (!Number.isNaN(dt.getTime())) {
      const y = dt.getFullYear();
      const mo = String(dt.getMonth() + 1).padStart(2, '0');
      const d = String(dt.getDate()).padStart(2, '0');
      return `${y}-${mo}-${d}`;
    }
  }
  return s;
}

/** Convert a normalized task object to WeCom SmartSheet cell values (field_title keyed). */
export function taskToSmartSheetValues(task, optionIdMap = null) {
  const values = {};
  if (task.code !== undefined) values['任务编号'] = [{ type: 'text', text: String(task.code) }];
  if (task.project !== undefined) values['所属项目'] = [{ type: 'text', text: String(task.project) }];
  if (task.title !== undefined) values['任务名称'] = [{ type: 'text', text: String(task.title) }];
  if (task.status !== undefined) {
    const opt = optionIdMap?.status?.[task.status];
    values['状态'] = [opt ? { id: opt.id, text: opt.text } : { text: String(task.status) }];
  }
  if (task.priority !== undefined) {
    const opt = optionIdMap?.priority?.[task.priority];
    values['优先级'] = [opt ? { id: opt.id, text: opt.text } : { text: String(task.priority) }];
  }
  if (task.owner !== undefined) values['负责人'] = [{ type: 'text', text: String(task.owner) }];
  if (task.startDate !== undefined) {
    const ts = dateStrToTimestampMs(task.startDate);
    if (ts) values['开始日期'] = ts;
  }
  if (task.dueDate !== undefined) {
    const ts = dateStrToTimestampMs(task.dueDate);
    if (ts) values['截止日期'] = ts;
  }
  if (task.notes !== undefined) values['阻塞原因与备注'] = [{ type: 'text', text: String(task.notes) }];
  if (task.chatId !== undefined) values['所属群ID'] = [{ type: 'text', text: String(task.chatId) }];
  return values;
}

export function smartSheetRecordToTask(rec) {
  const v = rec.values || {};
  return {
    recordId: rec.record_id || '',
    code: unwrapCellValue(v['任务编号']),
    project: unwrapCellValue(v['所属项目']) || '默认项目',
    title: unwrapCellValue(v['任务名称']),
    status: unwrapCellValue(v['状态']) || '待办',
    priority: unwrapCellValue(v['优先级']) || 'P2-中',
    owner: unwrapCellValue(v['负责人']) || '待认领',
    startDate: timestampToDateStr(v['开始日期']),
    dueDate: timestampToDateStr(v['截止日期']),
    notes: unwrapCellValue(v['阻塞原因与备注']),
    chatId: unwrapCellValue(v['所属群ID']),
    updatedAt: rec.update_time || rec.create_time || '',
  };
}

/** Persistent per-group SmartSheet board binding config. */
export class BoardRegistry {
  constructor(configPath = path.join(PROJECT_ROOT, 'pm_boards.json')) {
    this.configPath = configPath;
    this.data = this._load();
  }

  _load() {
    if (fs.existsSync(this.configPath)) {
      try {
        return JSON.parse(fs.readFileSync(this.configPath, 'utf8'));
      } catch {}
    }
    return { defaultBoard: null, chats: {} };
  }

  _save() {
    fs.writeFileSync(this.configPath, JSON.stringify(this.data, null, 2) + '\n', 'utf8');
  }

  getBoard(chatId) {
    if (chatId && this.data.chats[chatId]) return this.data.chats[chatId];
    return this.data.defaultBoard || null;
  }

  setBoard(chatId, boardInfo) {
    if (chatId) {
      this.data.chats[chatId] = boardInfo;
    }
    if (!this.data.defaultBoard || !chatId) {
      this.data.defaultBoard = boardInfo;
    }
    this._save();
  }

  listChats() {
    return Object.entries(this.data.chats).map(([chatId, board]) => ({ chatId, ...board }));
  }
}

/** Live WeCom SmartSheet Store backed by official `@wecom/cli`. */
export class SmartSheetStore {
  constructor({ dryRun = false } = {}) {
    this.dryRun = dryRun;
    this._optionCache = new Map();
  }

  createBoard(name, sheetTitle = DEFAULT_SHEET_TITLE) {
    const req = {
      name,
      sheet_title: sheetTitle,
      fields: buildProjectFieldsSchema(),
    };
    const rsp = runWecomCli(['smartsheet', 'create', '--json', JSON.stringify(req)], { dryRun: this.dryRun });
    if (this.dryRun) return { dryRun: true, req, rsp };

    const docid = rsp.docid;
    const url = rsp.url || '';
    if (!docid) throw new Error(`创建智能表格未返回 docid: ${JSON.stringify(rsp)}`);

    // Fetch sheet_id and add a Kanban view grouped by 状态
    let sheetId = '';
    try {
      const info = runWecomCli(['smartsheet', 'get', '--docid', docid]);
      const sheets = info.sheet_list || info.sheets || [];
      const target = sheets.find((s) => s.title === sheetTitle) || sheets[0];
      sheetId = target?.sheet_id || '';
      if (sheetId) {
        const viewReq = {
          docid,
          sheet_id: sheetId,
          type: 'add',
          views: [
            {
              view_title: '状态看板',
              view_type: 'VIEW_TYPE_KANBAN',
              property: {
                group_spec: { groups: [{ field_title: '状态', desc: false }] },
              },
            },
          ],
        };
        try {
          runWecomCli(['smartsheet', 'views', 'add', '--json', JSON.stringify(viewReq)]);
        } catch (viewErr) {
          console.warn('[smartsheet] 可选看板视图创建失败（不影响表格使用）:', viewErr.message);
        }
      }
    } catch (infoErr) {
      console.warn('[smartsheet] 读取新建表格信息失败:', infoErr.message);
    }

    return {
      docid,
      url,
      docName: rsp.doc_name || name,
      sheetTitle,
      sheetId,
      createdAt: new Date().toISOString(),
    };
  }

  inspectBoard(docidOrUrl, preferredSheetTitle = null) {
    const info = runWecomCli(['smartsheet', 'get', '--docid', docidOrUrl], { dryRun: this.dryRun });
    if (this.dryRun) return { dryRun: true, info };
    const sheets = info.sheet_list || info.sheets || [];
    const target =
      (preferredSheetTitle && sheets.find((s) => s.title === preferredSheetTitle)) ||
      sheets.find((s) => s.title === DEFAULT_SHEET_TITLE) ||
      sheets[0];
    return {
      docid: info.docid || docidOrUrl,
      url: docidOrUrl.startsWith('http') ? docidOrUrl : info.url || '',
      docName: info.doc_name || info.title || '项目智能表格',
      sheetTitle: target?.title || preferredSheetTitle || DEFAULT_SHEET_TITLE,
      sheetId: target?.sheet_id || '',
      boundAt: new Date().toISOString(),
    };
  }

  _getOptionMap(board) {
    const key = `${board.docid}:${board.sheetId || board.sheetTitle}`;
    if (this._optionCache.has(key)) return this._optionCache.get(key);
    const req = {
      docid: board.docid,
      type: 'fields',
      ...(board.sheetId ? { sheet_id: board.sheetId } : { sheet_title: board.sheetTitle }),
    };
    const rsp = runWecomCli(['smartsheet', 'records', 'list', '--json', JSON.stringify(req)]);
    const map = { status: {}, priority: {} };
    for (const f of rsp.fields || []) {
      const opts = f.property_single_select?.options || f.property_select?.options || [];
      if (f.field_title === '状态') {
        for (const o of opts) if (o.text) map.status[o.text] = o;
      } else if (f.field_title === '优先级') {
        for (const o of opts) if (o.text) map.priority[o.text] = o;
      }
    }
    this._optionCache.set(key, map);
    return map;
  }

  listTasks(board, chatId = null) {
    const req = {
      docid: board.docid,
      type: 'records',
      key_type: 'CELL_VALUE_KEY_TYPE_FIELD_TITLE',
      limit: 500,
      ...(board.sheetId ? { sheet_id: board.sheetId } : { sheet_title: board.sheetTitle }),
    };
    const rsp = runWecomCli(['smartsheet', 'records', 'list', '--json', JSON.stringify(req)], { dryRun: this.dryRun });
    if (this.dryRun) return [];
    const tasks = (rsp.records || []).map(smartSheetRecordToTask).filter((t) => t.title || t.code);
    if (!chatId) return tasks;
    return tasks.filter((t) => !t.chatId || t.chatId === chatId);
  }

  addTask(board, task) {
    const optMap = this.dryRun ? null : this._getOptionMap(board);
    const req = {
      docid: board.docid,
      type: 'add',
      key_type: 'CELL_VALUE_KEY_TYPE_FIELD_TITLE',
      ...(board.sheetId ? { sheet_id: board.sheetId } : { sheet_title: board.sheetTitle }),
      records: [{ values: taskToSmartSheetValues(task, optMap) }],
    };
    const rsp = runWecomCli(['smartsheet', 'records', 'add', '--json', JSON.stringify(req)], { dryRun: this.dryRun });
    if (this.dryRun) return { dryRun: true, req, rsp };
    const created = rsp.records?.[0];
    return { ...task, recordId: created?.record_id || '' };
  }

  updateTask(board, recordId, patch) {
    const optMap = this.dryRun ? null : this._getOptionMap(board);
    const req = {
      docid: board.docid,
      type: 'update',
      key_type: 'CELL_VALUE_KEY_TYPE_FIELD_TITLE',
      ...(board.sheetId ? { sheet_id: board.sheetId } : { sheet_title: board.sheetTitle }),
      records: [{ record_id: recordId, values: taskToSmartSheetValues(patch, optMap) }],
    };
    const rsp = runWecomCli(['smartsheet', 'records', 'update', '--json', JSON.stringify(req)], { dryRun: this.dryRun });
    return { dryRun: this.dryRun, rsp };
  }
}

/** Local JSON Mock Store (same interface as SmartSheetStore) for automated unit testing. */
export class MockSmartSheetStore {
  constructor() {
    this.boards = new Map();
    this.records = new Map();
    this.seq = 1;
  }

  createBoard(name, sheetTitle = DEFAULT_SHEET_TITLE) {
    const docid = `mock_doc_${this.seq++}`;
    const board = {
      docid,
      url: `https://doc.weixin.qq.com/smartsheet/${docid}`,
      docName: name,
      sheetTitle,
      sheetId: 'sheet_mock_1',
      createdAt: new Date().toISOString(),
    };
    this.boards.set(docid, board);
    this.records.set(docid, []);
    return board;
  }

  inspectBoard(docidOrUrl, preferredSheetTitle = DEFAULT_SHEET_TITLE) {
    const docid = docidOrUrl.split('/').pop() || docidOrUrl;
    if (!this.records.has(docid)) this.records.set(docid, []);
    return {
      docid,
      url: docidOrUrl.startsWith('http') ? docidOrUrl : `https://doc.weixin.qq.com/smartsheet/${docid}`,
      docName: '已绑定项目看板',
      sheetTitle: preferredSheetTitle || DEFAULT_SHEET_TITLE,
      sheetId: 'sheet_mock_1',
    };
  }

  listTasks(board, chatId = null) {
    const all = this.records.get(board.docid) || [];
    if (!chatId) return [...all];
    return all.filter((t) => !t.chatId || t.chatId === chatId);
  }

  addTask(board, task) {
    const list = this.records.get(board.docid) || [];
    const rec = { ...task, recordId: `rec_${this.seq++}`, updatedAt: new Date().toISOString() };
    list.push(rec);
    this.records.set(board.docid, list);
    return rec;
  }

  updateTask(board, recordId, patch) {
    const list = this.records.get(board.docid) || [];
    const idx = list.findIndex((t) => t.recordId === recordId);
    if (idx === -1) throw new Error(`记录不存在: ${recordId}`);
    list[idx] = { ...list[idx], ...patch, updatedAt: new Date().toISOString() };
    return { ok: true, task: list[idx] };
  }
}
