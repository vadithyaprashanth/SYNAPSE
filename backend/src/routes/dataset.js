const express = require('express');
const { getDatasetOverview, getSourceById, ingestDataset } = require('../services/aiClient');

const router = express.Router();

router.get('/dataset/overview', async (req, res, next) => {
  try {
    const data = await getDatasetOverview();
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.get('/sources/*', async (req, res, next) => {
  try {
    const sourceId = req.params[0];
    if (!sourceId) {
      return res.status(400).json({ error: 'Missing source_id.' });
    }
    const data = await getSourceById(sourceId);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

router.post('/ingest', async (req, res, next) => {
  try {
    const forceRebuild = Boolean(req.body?.force_rebuild);
    const data = await ingestDataset(forceRebuild);
    res.json(data);
  } catch (err) {
    next(err);
  }
});

module.exports = router;
