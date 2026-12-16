#!/usr/bin/env node
/**
 * Enterprise WeChat Group Project Management Bot (企微智能表格版).
 *
 * Architecture:
 *   - Data & Visual Kanban: Official WeCom SmartSheet via `@wecom/cli`
 *   - Group/Direct Chat Interface: Official WebSocket Long-Connection (wss://openws.work.weixin.qq.com)
 *   - Zero external npm dependencies (pure Node.js 22+)
 *
 * Usage:
 *   node pm_bot.mjs status                          # Check Bot WS + wecom-cli auth + bound SmartSheet
 *   node pm_bot.mjs init --name "XX项目看板"         # Create SmartSheet board & set as default
 *   node pm_bot.mjs bind <smartsheet_url_or_docid>  # Bind existing SmartSheet
 *   node pm_bot.mjs serve [--daily 09:30]           # Run 24/7 group bot daemon + daily reminder
 *   node pm_bot.mjs test                            # Offline E2E logic tests + wecom-cli --dry-run check
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import https from 'node:https';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { ProjectManagerEngine, todayStr } from './pm/commands.mjs';
import {
  BoardRegistry,
  MockSmartSheetStore,
  SmartSheetStore,
  checkWecomCliAuth,
} from './pm/smartsheet_client.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WS_HOST = 'openws.work.weixin.qq.com';
const WS_PATH = '/';

function loadEnvLocal() {
  const env = { ...process.env };
  const envPath = path.join(__dirname, '.env.local');
  if (fs.existsSync(envPath)) {
    for (const raw of fs.readFileSync(envPath, 'utf8').split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || line.startsWith('#') || !line.includes('=')) continue;
      const idx = line.indexOf('=');
      const k = line.slice(0, idx).trim();
      const v = line.slice(idx + 1).trim().replace(/^["']|["']$/g, '');
      if (k && v && !env[k]) env[k] = v;
    }
  }
  return env;
}

function makeReqId(prefix = 'pm') {
  return `${prefix}_${Date.now()}_${crypto.randomBytes(4).toString('hex')}`;
}

/** Minimal zero-dependency RFC 6455 WebSocket client over Node https.request. */
class RawWsClient {
  constructor(host, wsPath = '/') {
    this.host = host;
    this.wsPath = wsPath;
    this.socket = null;
    this.buffer = Buffer.alloc(0);
    this.closed = false;
    this.onOpen = null;
    this.onMessage = null;
    this.onClose = null;
    this.onError = null;
  }

  connect() {
    const key = crypto.randomBytes(16).toString('base64');
    const req = https.request({
      hostname: this.host,
      port: 443,
      path: this.wsPath,
      method: 'GET',
      headers: {
        Upgrade: 'websocket',
        Connection: 'Upgrade',
        'Sec-WebSocket-Key': key,
        'Sec-WebSocket-Version': '13',
      },
    });
    req.on('upgrade', (_res, socket, head) => {
      this.socket = socket;
      if (head && head.length) this._onData(head);
      socket.on('data', (chunk) => this._onData(chunk));
      socket.on('close', () => {
        if (!this.closed) {
          this.closed = true;
          this.onClose?.();
        }
      });
      socket.on('error', (err) => this.onError?.(err));
      this.onOpen?.();
    });
    req.on('response', (res) => {
      let body = '';
      res.on('data', (c) => (body += c));
      res.on('end', () => this.onError?.(new Error(`WebSocket upgrade failed: HTTP ${res.statusCode}`)));
    });
    req.on('error', (err) => this.onError?.(err));
    req.end();
  }

  _writeFrame(opcode, payloadBuf) {
    if (!this.socket || this.socket.destroyed) return;
    const len = payloadBuf.length;
    let header;
    if (len < 126) {
      header = Buffer.from([0x80 | opcode, 0x80 | len]);
    } else if (len < 65536) {
      header = Buffer.alloc(4);
      header[0] = 0x80 | opcode;
      header[1] = 0x80 | 126;
      header.writeUInt16BE(len, 2);
    } else {
      header = Buffer.alloc(10);
      header[0] = 0x80 | opcode;
      header[1] = 0x80 | 127;
      header.writeBigUInt64BE(BigInt(len), 2);
    }
    const mask = crypto.randomBytes(4);
    const masked = Buffer.alloc(len);
    for (let i = 0; i < len; i++) masked[i] = payloadBuf[i] ^ mask[i % 4];
    this.socket.write(Buffer.concat([header, mask, masked]));
  }

  sendJson(obj) {
    this._writeFrame(0x1, Buffer.from(JSON.stringify(obj), 'utf8'));
  }

  close() {
    this.closed = true;
    try {
      this._writeFrame(0x8, Buffer.alloc(0));
    } catch {}
    if (this.socket && !this.socket.destroyed) this.socket.destroy();
  }

  _onData(chunk) {
    this.buffer = Buffer.concat([this.buffer, chunk]);
    while (this.buffer.length >= 2) {
      const opcode = this.buffer[0] & 0x0f;
      const isMasked = (this.buffer[1] & 0x80) !== 0;
      let payloadLen = this.buffer[1] & 0x7f;
      let offset = 2;
      if (payloadLen === 126) {
        if (this.buffer.length < 4) return;
        payloadLen = this.buffer.readUInt16BE(2);
        offset = 4;
      } else if (payloadLen === 127) {
        if (this.buffer.length < 10) return;
        payloadLen = Number(this.buffer.readBigUInt64BE(2));
        offset = 10;
      }
      const maskLen = isMasked ? 4 : 0;
      if (this.buffer.length < offset + maskLen + payloadLen) return;
      let payload = this.buffer.subarray(offset + maskLen, offset + maskLen + payloadLen);
      if (isMasked) {
        const mask = this.buffer.subarray(offset, offset + 4);
        const unmasked = Buffer.alloc(payloadLen);
        for (let i = 0; i < payloadLen; i++) unmasked[i] = payload[i] ^ mask[i % 4];
        payload = unmasked;
      }
      this.buffer = this.buffer.subarray(offset + maskLen + payloadLen);
      if (opcode === 0x1) this.onMessage?.(payload.toString('utf8'));
      else if (opcode === 0x9) this._writeFrame(0xA, payload);
      else if (opcode === 0x8) {
        this.close();
        this.onClose?.();
        return;
      }
    }
  }
}

function respondStream(ws, reqId, streamId, content, finish) {
  ws.sendJson({
    cmd: 'aibot_respond_msg',
    headers: { req_id: reqId },
    body: {
      msgtype: 'stream',
      stream: {
        id: streamId,
        finish: Boolean(finish),
        content: content.slice(0, 18000),
      },
    },
  });
}

function sendProactiveMarkdown(ws, chatId, markdownText) {
  ws.sendJson({
    cmd: 'aibot_send_msg',
    headers: { req_id: makeReqId('push') },
    body: {
      chatid: chatId,
      msgtype: 'markdown',
      markdown: { content: markdownText.slice(0, 4096) },
    },
  });
}

function cmdStatus() {
  const env = loadEnvLocal();
  const registry = new BoardRegistry();
  const cliAuth = checkWecomCliAuth();
  console.log(
    JSON.stringify(
      {
        bot_credentials_configured: Boolean(env.WECOM_BOT_ID && env.WECOM_BOT_SECRET),
        wecom_cli_smartsheet_auth: cliAuth,
        default_board: registry.getBoard(null),
        bound_groups: registry.listChats(),
      },
      null,
      2,
    ),
  );
}

function cmdInit(args) {
  const nameIdx = args.indexOf('--name');
  const name = nameIdx !== -1 && args[nameIdx + 1] ? args[nameIdx + 1] : '团队项目管理看板';
  const store = new SmartSheetStore();
  const registry = new BoardRegistry();
  const board = store.createBoard(name);
  registry.setBoard(null, board);
  console.log(JSON.stringify({ ok: true, board }, null, 2));
}

function cmdBind(args) {
  const target = args[0];
  if (!target) {
    console.error('用法: node pm_bot.mjs bind <智能表格URL或docid> [子表名称]');
    process.exit(1);
  }
  const sheetTitle = args[1] || null;
  const store = new SmartSheetStore();
  const registry = new BoardRegistry();
  const board = store.inspectBoard(target, sheetTitle);
  registry.setBoard(null, board);
  console.log(JSON.stringify({ ok: true, board }, null, 2));
}

function cmdServe(args) {
  const env = loadEnvLocal();
  const botId = env.WECOM_BOT_ID;
  const botSecret = env.WECOM_BOT_SECRET;
  if (!botId || !botSecret) {
    console.error('缺少 WECOM_BOT_ID 或 WECOM_BOT_SECRET，请先配置 .env.local');
    process.exit(1);
  }

  const dailyIdx = args.indexOf('--daily');
  const dailyTime = dailyIdx !== -1 && args[dailyIdx + 1] ? args[dailyIdx + 1] : '';

  const store = new SmartSheetStore();
  const registry = new BoardRegistry();
  const engine = new ProjectManagerEngine({ store, registry });

  let heartbeatTimer = null;
  let schedulerTimer = null;
  let lastDailySent = '';
  let retryMs = 2000;

  function connectLoop() {
    const ws = new RawWsClient(WS_HOST, WS_PATH);
    const subReqId = makeReqId('sub');

    ws.onOpen = () => {
      console.log(`[${new Date().toISOString()}] 已连接企业微信网关，正在鉴权...`);
      ws.sendJson({
        cmd: 'aibot_subscribe',
        headers: { req_id: subReqId },
        body: { bot_id: botId, secret: botSecret },
      });
    };

    ws.onMessage = (raw) => {
      let msg;
      try {
        msg = JSON.parse(raw);
      } catch {
        return;
      }
      const rid = msg?.headers?.req_id;

      if (rid === subReqId) {
        if (msg.errcode === 0) {
          retryMs = 2000;
          console.log(`[${new Date().toISOString()}] ✅ 项目管理机器人已上线！（支持单聊 & 群聊 @机器人）`);
          clearInterval(heartbeatTimer);
          heartbeatTimer = setInterval(() => {
            ws.sendJson({ cmd: 'ping', headers: { req_id: makeReqId('ping') } });
          }, 25000);

          if (dailyTime) {
            clearInterval(schedulerTimer);
            schedulerTimer = setInterval(() => {
              const now = new Date();
              const hhmm = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
              const dayKey = todayStr(now);
              if (hhmm === dailyTime && lastDailySent !== dayKey) {
                lastDailySent = dayKey;
                for (const item of registry.listChats()) {
                  try {
                    const digest = engine.buildRiskDigest(item, item.chatId, dayKey);
                    sendProactiveMarkdown(ws, item.chatId, digest);
                    console.log(`[${now.toISOString()}] 已推送每日巡检至会话 ${item.chatId}`);
                  } catch (e) {
                    console.error(`[${now.toISOString()}] 定时巡检失败:`, e.message);
                  }
                }
              }
            }, 30000);
          }
        } else {
          console.error(`[${new Date().toISOString()}] 鉴权失败:`, JSON.stringify(msg));
        }
        return;
      }

      if (msg.cmd === 'aibot_msg_callback') {
        const body = msg.body || msg.data || {};
        const content =
          body?.text?.content ||
          body?.mixed?.msg_item?.map((i) => i?.text?.content).filter(Boolean).join(' ') ||
          '';
        const chatType = body?.chattype || body?.chat_type || 'single';
        const chatId = chatType === 'group' ? body?.chatid || body?.room_id || 'group_default' : body?.from?.userid || 'direct';
        const senderId = body?.from?.userid || '';
        const senderName = body?.from?.name || senderId;

        console.log(`[${new Date().toISOString()}] [${chatType}:${chatId}] ${senderName}: ${content.slice(0, 80)}`);

        const streamId = `pm_${Date.now()}_${crypto.randomBytes(3).toString('hex')}`;
        // Immediately acknowledge within 5s window via stream placeholder
        respondStream(ws, rid, streamId, '正在同步企微智能表格...', false);

        try {
          const reply = engine.handleMessage({ rawText: content, chatId, senderId, senderName });
          respondStream(ws, rid, streamId, reply, true);
        } catch (err) {
          respondStream(
            ws,
            rid,
            streamId,
            `### ❌ 操作智能表格失败\n${err.message}\n\n> 若提示未授权，请先在终端运行 \`npx.cmd -y @wecom/cli auth init --manual\` 完成智能表格 CLI 授权。`,
            true,
          );
        }
      }
    };

    ws.onError = (err) => console.error(`[${new Date().toISOString()}] WS 错误:`, err.message);
    ws.onClose = () => {
      clearInterval(heartbeatTimer);
      clearInterval(schedulerTimer);
      console.log(`[${new Date().toISOString()}] 连接断开，${retryMs / 1000}s 后重连...`);
      setTimeout(connectLoop, retryMs);
      retryMs = Math.min(30000, retryMs * 2);
    };

    ws.connect();
  }

  connectLoop();
}

function cmdTest() {
  const results = [];
  const tmpCfg = path.join(__dirname, '.pm_test_boards.tmp.json');
  try {
    // 1. Offline end-to-end command tests on MockSmartSheetStore
    const store = new MockSmartSheetStore();
    const registry = new BoardRegistry(tmpCfg);
    const engine = new ProjectManagerEngine({ store, registry });
    const now = new Date('2026-12-16T10:00:00+08:00');
    const chatId = 'grp_demo_001';

    const assert = (name, cond, detail = '') => {
      results.push({ test: name, ok: Boolean(cond), detail });
      if (!cond) throw new Error(`Test failed: ${name} (${detail})`);
    };

    const rInit = engine.handleMessage({ rawText: '@项目助手 初始化看板 示范项目看板', chatId, senderName: '测试人', now });
    assert('init_board', rInit.includes('项目智能表格已创建') && rInit.includes('mock_doc_1'));

    const rAdd1 = engine.handleMessage({
      rawText: '@项目助手 新建 示范项目A接口联调 项目:示范项目A @张三 2026-12-14 高优',
      chatId,
      senderName: '测试人',
      now,
    });
    assert('add_overdue_task', rAdd1.includes('T001') && rAdd1.includes('逾期2天'));

    const rAdd2 = engine.handleMessage({
      rawText: '@项目助手 新建 示范项目B压测方案 项目:示范项目B @李四 周五前 P2',
      chatId,
      senderName: '测试人',
      now,
    });
    assert('add_weekday_task', rAdd2.includes('T002') && rAdd2.includes('2026-12-18'));

    const rUpd = engine.handleMessage({
      rawText: '@项目助手 #T001 阻塞 等对方发测试证书',
      chatId,
      senderName: '张三',
      now,
    });
    assert('update_blocked', rUpd.includes('阻塞') && rUpd.includes('等对方发测试证书'));

    const rDone = engine.handleMessage({
      rawText: '@项目助手 #T002 已完成',
      chatId,
      senderName: '李四',
      now,
    });
    assert('update_done', rDone.includes('已完成'));

    const rRisk = engine.handleMessage({ rawText: '@项目助手 逾期', chatId, senderName: '测试人', now });
    assert('risk_digest', rRisk.includes('已逾期（1 项）') && rRisk.includes('阻塞项（1 项）'));

    const rWeekly = engine.handleMessage({ rawText: '@项目助手 周报', chatId, senderName: '测试人', now });
    assert('weekly_report', rWeekly.includes('已完成 **1**') && rWeekly.includes('风险阻塞 **1**'));

    // 2. Validate real `@wecom/cli smartsheet` request payloads with official `--dry-run` (skipped when --offline)
    const offlineOnly = restArgs.includes('--offline');
    if (!offlineOnly) {
      const dryStore = new SmartSheetStore({ dryRun: true });
      const dryCreate = dryStore.createBoard('DryRun看板');
      assert('cli_dry_run_create', Boolean(dryCreate.dryRun), 'smartsheet create schema valid');

      const dummyBoard = { docid: 'doc_dummy_12345', sheetTitle: '任务清单' };
      const dryAdd = dryStore.addTask(dummyBoard, {
        code: 'T001',
        project: '示范项目A',
        title: '接口联调',
        status: '待办',
        priority: 'P1-高',
        owner: '张三',
        startDate: '2026-12-16',
        dueDate: '2026-12-18',
        notes: '测试',
        chatId,
      });
      assert('cli_dry_run_records_add', Boolean(dryAdd.dryRun), 'smartsheet records add schema valid');

      const dryUpd = dryStore.updateTask(dummyBoard, 'rec_12345', { status: '已完成', notes: '已上线' });
      assert('cli_dry_run_records_update', Boolean(dryUpd.dryRun), 'smartsheet records update schema valid');
    }

    console.log(JSON.stringify({ ok: true, passed: results.length, results }, null, 2));
  } finally {
    if (fs.existsSync(tmpCfg)) fs.unlinkSync(tmpCfg);
  }
}

const cmd = process.argv[2] || 'status';
const restArgs = process.argv.slice(3);

if (cmd === 'status') cmdStatus();
else if (cmd === 'init') cmdInit(restArgs);
else if (cmd === 'bind') cmdBind(restArgs);
else if (cmd === 'serve') cmdServe(restArgs);
else if (cmd === 'test') cmdTest();
else {
  console.log('用法: node pm_bot.mjs [status|init|bind|serve|test]');
  process.exit(1);
}
