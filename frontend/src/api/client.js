import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

const api = axios.create({
  baseURL: API_BASE,
  timeout: 70000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('mwi_jwt');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export async function loginProfile(payload) {
  const { data } = await api.post('/auth/login', payload);
  if (data.token) {
    localStorage.setItem('mwi_jwt', data.token);
  }
  return data;
}

export async function getCurrentUser() {
  const { data } = await api.get('/auth/me');
  return data;
}

export async function getHealth() {
  const { data } = await api.get('/health');
  return data;
}

export async function getDatasetOverview() {
  const { data } = await api.get('/dataset/overview');
  return data;
}

export async function triggerIngest(forceRebuild = false) {
  const { data } = await api.post('/ingest', { force_rebuild: forceRebuild }, { timeout: 300000 });
  return data;
}

export async function getSourceDetail(sourceId) {
  const encoded = sourceId.split('/').map(encodeURIComponent).join('/');
  const { data } = await api.get(`/sources/${encoded}`);
  return data;
}

export async function listConversations(query = '') {
  const { data } = await api.get('/conversations', { params: query ? { q: query } : {} });
  return data.conversations || [];
}

export async function createConversation(title = 'New Investigation') {
  const { data } = await api.post('/conversations', { title });
  return data;
}

export async function getConversation(id) {
  const { data } = await api.get(`/conversations/${id}`);
  return data;
}

export async function updateConversation(id, payload) {
  const { data } = await api.patch(`/conversations/${id}`, payload);
  return data.conversation;
}

export async function deleteConversation(id) {
  const { data } = await api.delete(`/conversations/${id}`);
  return data;
}

export async function sendChatMessage(payload) {
  const { data } = await api.post('/chat', payload);
  return data;
}

export async function sendFeedback(messageId, feedback) {
  const { data } = await api.post('/chat/feedback', { message_id: messageId, feedback });
  return data;
}

export async function streamChatMessage(payload, { onStatus, onDelta, onDone, onError }) {
  const token = localStorage.getItem('mwi_jwt');
  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errText = await response.text();
    throw new Error(errText || `HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split('\n\n');
    buffer = parts.pop() || '';

    for (const part of parts) {
      let eventName = 'message';
      let dataStr = '';
      for (const line of part.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;
      try {
        const parsed = JSON.parse(dataStr);
        if (eventName === 'status' && onStatus) onStatus(parsed);
        else if (eventName === 'delta' && onDelta) onDelta(parsed);
        else if (eventName === 'done' && onDone) onDone(parsed);
        else if (eventName === 'error' && onError) onError(parsed);
      } catch {
        // Ignore partial JSON frames
      }
    }
  }
}

export default api;
