#!/usr/bin/env node
/**
 * Official WeCom Intelligent Bot (智能机器人) WebSocket Long-Connection Client.
 *
 * Zero external dependencies: uses Node.js built-in https + crypto + child_process
 * to speak RFC 6455 WebSocket directly to wss://openws.work.weixin.qq.com.
 *
 * Credentials are read exclusively from .env.local or process.env:
 *   WECOM_BOT_ID
 *   WECOM_BOT_SECRET
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import https from 'node:https';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WS_HOST = 'openws.work.weixin.qq.com';
const WS_PATH = '/';

function loadCredentials() {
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
  const botId = (env.WECOM_BOT_ID || '').trim();
  const botSecret = (env.WECOM_BOT_SECRET || '').trim();
  if (!botId || !botSecret) {
    throw new Error('缺少 WECOM_BOT_ID 或 WECOM_BOT_SECRET，请检查 .env.local');
  }
  return { botId, botSecret };
}

function makeReqId(prefix = 'req') {
  return `${prefix}_${Date.now()}_${crypto.randomBytes(4).toString('hex')}`;
}

/** Minimal RFC 6455 WebSocket client over Node https.request (HTTP/1.1 Upgrade). */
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
      res.on('end', () => {
        this.onError?.(new Error(`WebSocket upgrade rejected: HTTP ${res.statusCode} ${body.slice(0, 200)}`));
      });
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
      const b0 = this.buffer[0];
      const b1 = this.buffer[1];
      const opcode = b0 & 0x0f;
      const isMasked = (b1 & 0x80) !== 0;
      let payloadLen = b1 & 0x7f;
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

      if (opcode === 0x1) {
        this.onMessage?.(payload.toString('utf8'));
      } else if (opcode === 0x9) {
        // Ping -> Pong
        this._writeFrame(0xA, payload);
      } else if (opcode === 0x8) {
        this.close();
        this.onClose?.();
        return;
      }
    }
  }
}

function runLocalFilesTool(args) {
  try {
    const out = execFileSync('python', [path.join(__dirname, 'wecom_files.py'), ...args], {
      encoding: 'utf8',
      timeout: 25000,
      maxBuffer: 2 * 1024 * 1024,
    });
    return out.trim() || '(无输出结果)';
  } catch (err) {
    return `执行本地工具出错: ${err.stderr || err.message}`;
  }
}

function buildReplyMarkdown(userText, body) {
  const text = (userText || '').trim();
  const lower = text.toLowerCase();

  if (!text || lower === 'help' || text === '帮助' || text === '菜单') {
    return [
      '### 本机企业微信智能助手已在线',
      '直接发以下指令即可查询本机已收到的企微文件与微盘：',
      '- `统计`：查看本机企微文件总数、类型与月份分布',
      '- `最近` 或 `最近 7`：列出最近收到的文件（可指定天数）',
      '- `搜索 关键词`：按文件名 + Excel/Word/PPT/邮件正文全文检索',
      '- `查看 文件名关键词`：直接提取并预览文档/表格/PPT 内容',
      '- `去重`：只读体检重复大文件与可释放空间',
    ].join('\n');
  }

  if (text === '统计' || text === '汇总' || lower === 'summary') {
    return '### 本机企微文件统计\n```\n' + runLocalFilesTool(['summary']) + '\n```';
  }

  if (text === '去重' || lower === 'dedup') {
    return '### 重复文件体检\n```\n' + runLocalFilesTool(['dedup']) + '\n```';
  }

  if (text.startsWith('最近') || lower.startsWith('recent')) {
    const numMatch = text.match(/(\d+)/);
    const args = ['recent', '--limit', '12'];
    if (numMatch) args.push('--days', numMatch[1]);
    return '### 近期收到的文件\n```\n' + runLocalFilesTool(args) + '\n```';
  }

  const searchMatch = text.match(/^(?:搜索|查|search)\s+(.+)$/i);
  if (searchMatch) {
    const kw = searchMatch[1].trim();
    return `### 全文检索：${kw}\n\`\`\`\n` + runLocalFilesTool(['search', kw, '--in-content']) + '\n```';
  }

  const inspectMatch = text.match(/^(?:查看|读|预览|inspect)\s+(.+)$/i);
  if (inspectMatch) {
    const target = inspectMatch[1].trim();
    return `### 文档内容预览：${target}\n\`\`\`\n` + runLocalFilesTool(['inspect', target, '--max-chars', '2200']) + '\n```';
  }

  const fromUser = body?.from?.userid || 'unknown';
  return [
    `已收到你的消息：**${text}**`,
    `> 会话类型：\`${body?.chattype || body?.chat_type || 'single'}\` | 发送人：\`${fromUser}\``,
    '',
    '发送 **`帮助`** 可查看本机文件检索、统计、预览、去重等快捷指令。',
  ].join('\n');
}

function sendStreamReply(ws, reqId, markdownText) {
  const streamId = `stream_${Date.now()}_${crypto.randomBytes(3).toString('hex')}`;
  // WeCom AI Bot long-connection respond payload (supports stream markdown)
  ws.sendJson({
    cmd: 'aibot_respond_msg',
    headers: { req_id: reqId },
    body: {
      msgtype: 'stream',
      stream: {
        id: streamId,
        finish: true,
        content: markdownText.slice(0, 18000),
      },
    },
  });
}

function runVerify() {
  const { botId, botSecret } = loadCredentials();
  const ws = new RawWsClient(WS_HOST, WS_PATH);
  const subReqId = makeReqId('sub');
  const pingReqId = makeReqId('ping');
  let subscribed = false;

  const timer = setTimeout(() => {
    console.error(JSON.stringify({ ok: false, error: '连接或认证超时' }));
    ws.close();
    process.exit(1);
  }, 10000);

  ws.onOpen = () => {
    ws.sendJson({
      cmd: 'aibot_subscribe',
      headers: { req_id: subReqId },
      body: { bot_id: botId, secret: botSecret },
    });
  };

  ws.onMessage = (raw) => {
    const msg = JSON.parse(raw);
    const rid = msg?.headers?.req_id;
    if (rid === subReqId) {
      if (msg.errcode !== 0) {
        clearTimeout(timer);
        console.log(JSON.stringify({ ok: false, stage: 'subscribe', response: msg }, null, 2));
        ws.close();
        process.exit(1);
      }
      subscribed = true;
      ws.sendJson({ cmd: 'ping', headers: { req_id: pingReqId } });
    } else if (rid === pingReqId || subscribed) {
      clearTimeout(timer);
      console.log(
        JSON.stringify(
          {
            ok: true,
            gateway: `wss://${WS_HOST}${WS_PATH}`,
            subscribe: { errcode: 0, errmsg: 'ok' },
            ping_response: msg,
          },
          null,
          2,
        ),
      );
      ws.close();
      process.exit(0);
    }
  };

  ws.onError = (err) => {
    clearTimeout(timer);
    console.error(JSON.stringify({ ok: false, error: err.message }));
    process.exit(1);
  };

  ws.connect();
}

function runServe() {
  const { botId, botSecret } = loadCredentials();
  let heartbeatTimer = null;
  let retryMs = 2000;

  function connectLoop() {
    const ws = new RawWsClient(WS_HOST, WS_PATH);
    const subReqId = makeReqId('sub');

    ws.onOpen = () => {
      console.log(`[${new Date().toISOString()}] WebSocket 已连接，正在鉴权订阅...`);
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
          console.log(`[${new Date().toISOString()}] 智能机器人鉴权成功！已在线等待你的企业微信消息...`);
          clearInterval(heartbeatTimer);
          heartbeatTimer = setInterval(() => {
            ws.sendJson({ cmd: 'ping', headers: { req_id: makeReqId('ping') } });
          }, 25000);
        } else {
          console.error(`[${new Date().toISOString()}] 鉴权失败:`, JSON.stringify(msg));
        }
        return;
      }

      if (msg.cmd === 'aibot_msg_callback') {
        const body = msg.body || msg.data || {};
        const content = body?.text?.content || body?.mixed?.msg_item?.map((i) => i?.text?.content).filter(Boolean).join(' ') || '';
        console.log(`[${new Date().toISOString()}] 收到消息 (${body?.msgtype || 'unknown'}): ${content.slice(0, 80)}`);
        const replyMd = buildReplyMarkdown(content, body);
        sendStreamReply(ws, rid, replyMd);
        return;
      }

      if (msg.cmd === 'aibot_event_callback') {
        console.log(`[${new Date().toISOString()}] 收到事件:`, JSON.stringify(msg.body || {}));
      }
    };

    ws.onError = (err) => {
      console.error(`[${new Date().toISOString()}] WebSocket 错误: ${err.message}`);
    };

    ws.onClose = () => {
      clearInterval(heartbeatTimer);
      console.log(`[${new Date().toISOString()}] 连接断开，${retryMs / 1000}s 后自动重连...`);
      setTimeout(connectLoop, retryMs);
      retryMs = Math.min(30000, retryMs * 2);
    };

    ws.connect();
  }

  connectLoop();
}

const mode = process.argv[2] || 'verify';
if (mode === 'verify') {
  runVerify();
} else if (mode === 'serve') {
  runServe();
} else {
  console.log('用法: node wecom_aibot.mjs [verify|serve]');
  process.exit(1);
}
