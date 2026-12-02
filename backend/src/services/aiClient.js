const axios = require('axios');
const config = require('../config');

const aiHttp = axios.create({
  baseURL: config.AI_SERVICE_URL,
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
});

async function queryRag(payload) {
  const { data } = await aiHttp.post('/rag/query', payload);
  return data;
}

async function ingestDataset(forceRebuild = false) {
  const { data } = await aiHttp.post('/rag/ingest', { force_rebuild: forceRebuild }, { timeout: 300000 });
  return data;
}

async function getSourceById(sourceId) {
  const encoded = sourceId.split('/').map(encodeURIComponent).join('/');
  const { data } = await aiHttp.get(`/rag/sources/${encoded}`);
  return data;
}

async function getDatasetOverview() {
  const { data } = await aiHttp.get('/rag/dataset/overview');
  return data;
}

async function getAiHealth() {
  const { data } = await aiHttp.get('/health', { timeout: 5000 });
  return data;
}

module.exports = {
  queryRag,
  ingestDataset,
  getSourceById,
  getDatasetOverview,
  getAiHealth,
};
