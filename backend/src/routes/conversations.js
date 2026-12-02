const express = require('express');
const { z } = require('zod');
const crypto = require('node:crypto');
const db = require('../db');
const { validateBody } = require('../middleware/validate');

const router = express.Router();

const createConvSchema = z.object({
  title: z.string().min(1).max(200).optional(),
});

const patchConvSchema = z.object({
  title: z.string().min(1).max(200).optional(),
  clearMessages: z.boolean().optional(),
});

router.get('/', (req, res) => {
  const q = (req.query.q || '').toString().trim();
  const userId = req.user.id;
  let rows;
  if (q) {
    const like = `%${q}%`;
    rows = db
      .prepare(
        `SELECT DISTINCT c.id, c.title, c.created_at, c.updated_at,
                (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
         FROM conversations c
         LEFT JOIN messages m ON m.conversation_id = c.id
         WHERE c.user_id = ? AND (c.title LIKE ? OR m.content LIKE ?)
         ORDER BY c.updated_at DESC`
      )
      .all(userId, like, like);
  } else {
    rows = db
      .prepare(
        `SELECT c.id, c.title, c.created_at, c.updated_at,
                (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
         FROM conversations c
         WHERE c.user_id = ?
         ORDER BY c.updated_at DESC`
      )
      .all(userId);
  }
  res.json({ conversations: rows });
});

router.post('/', validateBody(createConvSchema), (req, res) => {
  const now = new Date().toISOString();
  const id = crypto.randomUUID();
  const title = req.validatedBody.title || 'New Investigation';
  db.prepare(
    'INSERT INTO conversations(id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)'
  ).run(id, req.user.id, title, now, now);
  res.status(201).json({ id, title, created_at: now, updated_at: now, message_count: 0 });
});

router.get('/:id', (req, res) => {
  const conv = db
    .prepare('SELECT * FROM conversations WHERE id = ? AND user_id = ?')
    .get(req.params.id, req.user.id);
  if (!conv) {
    return res.status(404).json({ error: 'Conversation not found.' });
  }
  const msgs = db
    .prepare('SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC')
    .all(conv.id)
    .map((m) => ({
      id: m.id,
      conversation_id: m.conversation_id,
      role: m.role,
      content: m.content,
      citations: JSON.parse(m.citations_json || '[]'),
      sources: JSON.parse(m.sources_json || '[]'),
      retrieval_metadata: JSON.parse(m.retrieval_metadata_json || '{}'),
      feedback: m.feedback,
      created_at: m.created_at,
    }));
  res.json({ conversation: conv, messages: msgs });
});

router.patch('/:id', validateBody(patchConvSchema), (req, res) => {
  const conv = db
    .prepare('SELECT * FROM conversations WHERE id = ? AND user_id = ?')
    .get(req.params.id, req.user.id);
  if (!conv) {
    return res.status(404).json({ error: 'Conversation not found.' });
  }
  const now = new Date().toISOString();
  if (req.validatedBody.clearMessages) {
    db.prepare('DELETE FROM messages WHERE conversation_id = ?').run(conv.id);
  }
  if (req.validatedBody.title) {
    db.prepare('UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?').run(
      req.validatedBody.title,
      now,
      conv.id
    );
  } else {
    db.prepare('UPDATE conversations SET updated_at = ? WHERE id = ?').run(now, conv.id);
  }
  const updated = db.prepare('SELECT * FROM conversations WHERE id = ?').get(conv.id);
  res.json({ conversation: updated });
});

router.delete('/:id', (req, res) => {
  const result = db
    .prepare('DELETE FROM conversations WHERE id = ? AND user_id = ?')
    .run(req.params.id, req.user.id);
  if (result.changes === 0) {
    return res.status(404).json({ error: 'Conversation not found.' });
  }
  res.json({ deleted: true, id: req.params.id });
});

module.exports = router;
