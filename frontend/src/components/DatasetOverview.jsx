import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowLeft,
  Database,
  FileText,
  Terminal,
  Mail,
  Hash,
  RefreshCw,
  Layers,
} from 'lucide-react';
import { getDatasetOverview, triggerIngest } from '../api/client';

export default function DatasetOverview() {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [rebuilding, setRebuilding] = useState(false);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await getDatasetOverview();
      setOverview(data);
    } catch (err) {
      setError(err.response?.data?.error || err.message || 'Failed to load dataset overview');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleRebuild = async () => {
    setRebuilding(true);
    try {
      await triggerIngest(true);
      await load();
    } catch (err) {
      setError(err.response?.data?.error || err.message);
    } finally {
      setRebuilding(false);
    }
  };

  const meta = overview?.index_meta || {};
  const counts = meta.counts_by_type || {};
  const tables = overview?.sqlite_schema || {};

  return (
    <div className="flex-1 overflow-y-auto bg-slate-50 dark:bg-slate-950 p-6">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link
              to="/"
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <ArrowLeft className="w-4 h-4" />
            </Link>
            <div>
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">MWI Dataset Overview</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Media Wave Interactive Pvt. Ltd. — Indexed Vector Chunks, Full-Text Logs &amp; Read-Only SQLite Schema
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={handleRebuild}
            disabled={rebuilding}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-medium"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${rebuilding ? 'animate-spin' : ''}`} />
            {rebuilding ? 'Rebuilding Index...' : 'Rebuild Vector Index'}
          </button>
        </div>

        {error && (
          <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-500">
            {error}
          </div>
        )}

        {loading ? (
          <div className="text-sm text-slate-500 py-12 text-center">Loading dataset statistics...</div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <Layers className="w-3.5 h-3.5 text-indigo-500" /> Total Chunks
                </div>
                <div className="text-2xl font-bold">{meta.total_chunks || 0}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <FileText className="w-3.5 h-3.5 text-indigo-500" /> Documents
                </div>
                <div className="text-2xl font-bold">{counts.document || 0}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <Database className="w-3.5 h-3.5 text-emerald-500" /> SQL Entities
                </div>
                <div className="text-2xl font-bold">{counts.sql || 0}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <Terminal className="w-3.5 h-3.5 text-amber-500" /> Log Lines
                </div>
                <div className="text-2xl font-bold">{(meta.total_log_lines || 0).toLocaleString()}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <Mail className="w-3.5 h-3.5 text-sky-500" /> Emails
                </div>
                <div className="text-2xl font-bold">{counts.email || 0}</div>
              </div>
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                <div className="text-xs text-slate-400 flex items-center gap-1.5 mb-1">
                  <Hash className="w-3.5 h-3.5 text-fuchsia-500" /> Slack Msgs
                </div>
                <div className="text-2xl font-bold">{counts.slack || 0}</div>
              </div>
            </div>

            {/* SQLite Schema */}
            <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 space-y-4">
              <h2 className="text-sm font-semibold flex items-center gap-2">
                <Database className="w-4 h-4 text-emerald-500" />
                SQLite Database Schema (`mwi_enterprise.db`)
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {Object.entries(tables).map(([tname, tinfo]) => (
                  <div
                    key={tname}
                    className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-950/70 border border-slate-200 dark:border-slate-800"
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="font-mono text-xs font-semibold text-emerald-500">{tname}</span>
                      <span className="text-[11px] font-mono text-slate-400">
                        {tinfo.row_count} rows · PK: {tinfo.primary_key}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {tinfo.columns.map((col) => (
                        <span
                          key={col.name}
                          className="px-2 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-[10px] font-mono"
                        >
                          {col.name}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Documents & Logs */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5">
                <h2 className="text-sm font-semibold mb-3 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-indigo-500" />
                  Enterprise Documents ({(meta.document_files || []).length})
                </h2>
                <div className="max-h-64 overflow-y-auto space-y-1 text-xs font-mono text-slate-600 dark:text-slate-300">
                  {(meta.document_files || []).map((f) => (
                    <div key={f} className="px-2.5 py-1 rounded bg-slate-50 dark:bg-slate-950/60 truncate">
                      {f}
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5">
                <h2 className="text-sm font-semibold mb-3 flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-amber-500" />
                  Log Files ({(meta.log_files || []).length})
                </h2>
                <div className="space-y-1.5 text-xs font-mono text-slate-600 dark:text-slate-300">
                  {(meta.log_files || []).map((f) => (
                    <div key={f} className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-slate-950/60">
                      {f}
                    </div>
                  ))}
                </div>
                <div className="mt-4 pt-3 border-t border-slate-200 dark:border-slate-800 text-xs text-slate-500 space-y-1">
                  <div>Embedding Model: <span className="font-mono">{meta.embedding_model}</span></div>
                  <div>Reranker Model: <span className="font-mono">{meta.reranker_model}</span></div>
                  <div>FAISS Dimension: <span className="font-mono">{meta.embedding_dim}d</span></div>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
