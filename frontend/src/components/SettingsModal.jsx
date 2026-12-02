import React, { useState } from 'react';
import { X, RefreshCw, Sliders, ShieldCheck } from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { triggerIngest } from '../api/client';

export default function SettingsModal({
  isOpen,
  onClose,
  settings,
  onUpdateSettings,
  health,
  onRefreshHealth,
}) {
  const { theme, toggleTheme } = useTheme();
  const [ingesting, setIngesting] = useState(false);
  const [ingestMsg, setIngestMsg] = useState('');

  if (!isOpen) return null;

  const ai = health?.ai_service || {};

  const handleIngest = async () => {
    setIngesting(true);
    setIngestMsg('');
    try {
      const res = await triggerIngest(true);
      setIngestMsg(`Re-indexed ${res.total_chunks} chunks & ${res.total_log_lines} log lines in ${res.duration_seconds}s.`);
      onRefreshHealth?.();
    } catch (err) {
      setIngestMsg(`Error: ${err.response?.data?.error || err.message}`);
    } finally {
      setIngesting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <h3 className="font-semibold text-sm flex items-center gap-2">
            <Sliders className="w-4 h-4 text-indigo-500" />
            RAG Pipeline &amp; System Settings
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-sm">
          <div className="flex items-center justify-between">
            <div>
              <div className="font-medium text-xs">Appearance Theme</div>
              <div className="text-[11px] text-slate-400">Switch between Dark and Light enterprise themes</div>
            </div>
            <button
              type="button"
              onClick={toggleTheme}
              className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium capitalize hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {theme} Mode
            </button>
          </div>

          <div>
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="font-medium">Top-K Hybrid Candidates</span>
              <span className="font-mono text-indigo-500">{settings.topK}</span>
            </div>
            <input
              type="range"
              min={4}
              max={25}
              value={settings.topK}
              onChange={(e) => onUpdateSettings({ ...settings, topK: Number(e.target.value) })}
              className="w-full accent-indigo-600"
            />
          </div>

          <label className="flex items-center justify-between cursor-pointer">
            <div>
              <div className="font-medium text-xs">Cross-Encoder Reranker</div>
              <div className="text-[11px] text-slate-400">ms-marco-MiniLM-L-6-v2 precision reranking</div>
            </div>
            <input
              type="checkbox"
              checked={settings.useReranker}
              onChange={(e) => onUpdateSettings({ ...settings, useReranker: e.target.checked })}
              className="w-4 h-4 accent-indigo-600"
            />
          </label>

          <label className="flex items-center justify-between cursor-pointer">
            <div>
              <div className="font-medium text-xs">Read-Only SQLite Agent</div>
              <div className="text-[11px] text-slate-400">Query mwi_enterprise.db for structured analytics</div>
            </div>
            <input
              type="checkbox"
              checked={settings.includeSql}
              onChange={(e) => onUpdateSettings({ ...settings, includeSql: e.target.checked })}
              className="w-4 h-4 accent-indigo-600"
            />
          </label>

          <label className="flex items-center justify-between cursor-pointer">
            <div>
              <div className="font-medium text-xs">SSE Streaming Responses</div>
              <div className="text-[11px] text-slate-400">Stream grounded tokens over Server-Sent Events</div>
            </div>
            <input
              type="checkbox"
              checked={settings.useStreaming}
              onChange={(e) => onUpdateSettings({ ...settings, useStreaming: e.target.checked })}
              className="w-4 h-4 accent-indigo-600"
            />
          </label>

          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 text-xs space-y-1">
            <div className="font-semibold flex items-center gap-1.5 text-emerald-500">
              <ShieldCheck className="w-3.5 h-3.5" /> Backend Diagnostics
            </div>
            <div>Gemini Model: <span className="font-mono">{ai.gemini_model || 'N/A'}</span></div>
            <div>Gemini API Key: <span className="font-mono">{ai.gemini_configured ? 'Configured' : 'Missing (.env)'}</span></div>
            <div>SQLite DB: <span className="font-mono">{ai.database_connected ? 'Read-Only Connected' : 'Missing'}</span></div>
          </div>

          <div className="pt-2 flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={handleIngest}
              disabled={ingesting}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-medium"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${ingesting ? 'animate-spin' : ''}`} />
              {ingesting ? 'Re-indexing...' : 'Re-run Dataset Ingestion'}
            </button>
            {ingestMsg && <span className="text-[11px] text-slate-400 truncate">{ingestMsg}</span>}
          </div>
        </div>
      </div>
    </div>
  );
}
