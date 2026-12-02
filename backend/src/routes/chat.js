const express = require('express');
const { z } = require('zod');
const crypto = require('node:crypto');
const db = require('../db');
const { validateBody } = require('../middleware/validate');
const { chatLimiter } = require('../middleware/rateLimit');
const { queryRag } = require('../services/aiClient');

const router = express.Router();

const chatSchema = z.object({
  query: z.string().min(1, 'Query cannot be empty').max(4000),
  conversation_id: z.string().optional().nullable(),
  top_k: z.number().int().min(1).max(30).optional().default(12),
  include_sql: z.boolean().optional().default(true),
  use_reranker: z.boolean().optional().default(true),
  filters: z
    .object({
      source_types: z.array(z.enum(['document', 'sql', 'log', 'email', 'slack'])).optional().nullable(),
      date_from: z.string().optional().nullable(),
      date_to: z.string().optional().nullable(),
    })
    .optional()
    .nullable(),
  regenerate: z.boolean().optional().default(false),
});

const feedbackSchema = z.object({
  message_id: z.string().min(1),
  feedback: z.enum(['up', 'down']).nullable(),
});

function ensureConversation(userId, conversationId, queryText) {
  const now = new Date().toISOString();
  if (conversationId) {
    const existing = db
      .prepare('SELECT * FROM conversations WHERE id = ? AND user_id = ?')
      .get(conversationId, userId);
    if (existing) {
      return existing.id;
    }
  }
  const newId = conversationId || crypto.randomUUID();
  const title = queryText.length > 64 ? `${queryText.slice(0, 61)}...` : queryText;
  db.prepare(
    'INSERT INTO conversations(id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)'
  ).run(newId, userId, title, now, now);
  return newId;
}

function getRecentHistory(conversationId) {
  const rows = db
    .prepare('SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 8')
    .all(conversationId);
  return rows.reverse();
}

function saveMessage(conversationId, role, content, citations = [], sources = [], retrievalMetadata = {}) {
  const id = crypto.randomUUID();
  const now = new Date().toISOString();
  db.prepare(
    `INSERT INTO messages(id, conversation_id, role, content, citations_json, sources_json, retrieval_metadata_json, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    id,
    conversationId,
    role,
    content,
    JSON.stringify(citations),
    JSON.stringify(sources),
    JSON.stringify(retrievalMetadata),
    now
  );
  db.prepare('UPDATE conversations SET updated_at = ? WHERE id = ?').run(now, conversationId);
  return { id, created_at: now };
}

router.post('/', chatLimiter, validateBody(chatSchema), async (req, res, next) => {
  try {
    const { query, conversation_id, top_k, include_sql, use_reranker, filters, regenerate } = req.validatedBody;
    const convId = ensureConversation(req.user.id, conversation_id, query);

    if (regenerate) {
      const lastMsg = db
        .prepare("SELECT id FROM messages WHERE conversation_id = ? AND role = 'assistant' ORDER BY created_at DESC LIMIT 1")
        .get(convId);
      if (lastMsg) {
        db.prepare('DELETE FROM messages WHERE id = ?').run(lastMsg.id);
      }
    } else {
      saveMessage(convId, 'user', query);
    }

    const history = getRecentHistory(convId);
    const aiResp = await queryRag({
      query,
      conversation_id: convId,
      history: history.slice(0, -1),
      top_k,
      include_sql,
      use_reranker,
      filters: filters || null,
    });

    const saved = saveMessage(
      convId,
      'assistant',
      aiResp.answer,
      aiResp.citations || [],
      aiResp.sources || [],
      aiResp.retrieval_metadata || {}
    );

    res.json({
      answer: aiResp.answer,
      citations: aiResp.citations || [],
      sources: aiResp.sources || [],
      retrieval_metadata: aiResp.retrieval_metadata || {},
      conversation_id: convId,
      message_id: saved.id,
      created_at: saved.created_at,
    });
  } catch (err) {
    next(err);
  }
});

router.post('/stream', chatLimiter, validateBody(chatSchema), async (req, res) => {
  const { query, conversation_id, top_k, include_sql, use_reranker, filters, regenerate } = req.validatedBody;
  res.setHeader('Content-Type', 'text/event-stream');
  res.setHeader('Cache-Control', 'no-cache, no-transform');
  res.setHeader('Connection', 'keep-alive');
  res.flushHeaders();

  let closed = false;
  req.on('close', () => {
    closed = true;
  });

  const sendEvent = (event, data) => {
    if (!closed) {
      res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
    }
  };

  try {
    const convId = ensureConversation(req.user.id, conversation_id, query);
    if (regenerate) {
      const lastMsg = db
        .prepare("SELECT id FROM messages WHERE conversation_id = ? AND role = 'assistant' ORDER BY created_at DESC LIMIT 1")
        .get(convId);
      if (lastMsg) {
        db.prepare('DELETE FROM messages WHERE id = ?').run(lastMsg.id);
      }
    } else {
      saveMessage(convId, 'user', query);
    }

    sendEvent('status', { stage: 'retrieving', conversation_id: convId });
    const history = getRecentHistory(convId);

    const aiResp = await queryRag({
      query,
      conversation_id: convId,
      history: history.slice(0, -1),
      top_k,
      include_sql,
      use_reranker,
      filters: filters || null,
    });

    sendEvent('status', { stage: 'streaming', conversation_id: convId });

    // Stream tokens in small smooth chunks while keeping exact citation tags intact
    const tokens = (aiResp.answer || '').match(/\[(?:DOC|SQL|LOG|EMAIL|SLACK):[^\]]+\]|\S+\s*|\s+/g) || [aiResp.answer || ''];
    const batchSize = 3;
    for (let i = 0; i < tokens.length; i += batchSize) {
      if (closed) break;
      const chunk = tokens.slice(i, i + batchSize).join('');
      sendEvent('delta', { chunk });
      await new Promise((r) => setTimeout(r, 12));
    }

    const saved = saveMessage(
      convId,
      'assistant',
      aiResp.answer,
      aiResp.citations || [],
      aiResp.sources || [],
      aiResp.retrieval_metadata || {}
    );

    sendEvent('done', {
      answer: aiResp.answer,
      citations: aiResp.citations || [],
      sources: aiResp.sources || [],
      retrieval_metadata: aiResp.retrieval_metadata || {},
      conversation_id: convId,
      message_id: saved.id,
      created_at: saved.created_at,
    });
    res.end();
  } catch (err) {
    const msg = err.response?.data?.detail || err.message || 'Streaming error';
    sendEvent('error', { error: msg });
    res.end();
  }
});

router.post('/feedback', validateBody(feedbackSchema), (req, res) => {
  const { message_id, feedback } = req.validatedBody;
  const row = db
    .prepare(
      `SELECT m.id FROM messages m
       JOIN conversations c ON c.id = m.conversation_id
       WHERE m.id = ? AND c.user_id = ?`
    )
    .get(message_id, req.user.id);
  if (!row) {
    return res.status(404).json({ error: 'Message not found.' });
  }
  db.prepare('UPDATE messages SET feedback = ? WHERE id = ?').run(feedback, message_id);
  res.json({ updated: true, message_id, feedback });
});

module.exports = router;
