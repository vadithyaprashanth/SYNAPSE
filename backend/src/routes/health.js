const express = require('express');
const { getAiHealth } = require('../services/aiClient');

const router = express.Router();

router.get('/', async (req, res) => {
  let aiHealth = null;
  let aiReachable = false;
  try {
    aiHealth = await getAiHealth();
    aiReachable = true;
  } catch (err) {
    aiHealth = { status: 'unreachable', error: err.message };
  }

  res.status(aiReachable ? 200 : 200).json({
    status: aiReachable && aiHealth?.index_ready ? 'healthy' : 'degraded',
    express: {
      status: 'ok',
      uptime_seconds: Math.round(process.uptime()),
    },
    ai_service: aiHealth,
  });
});

module.exports = router;
