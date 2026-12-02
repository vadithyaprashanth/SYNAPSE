import React, { useState } from 'react';
import {
  X,
  FileText,
  Database,
  Terminal,
  Mail,
  Hash,
  ExternalLink,
  Clock,
  Sparkles,
  ChevronRight,
} from 'lucide-react';
import { getSourceDetail } from '../api/client';

function typeMeta(sourceType) {
  switch (sourceType) {
    case 'document':
      return { label: 'Document', Icon: FileText, badge: 'bg-indigo-500/15 text-indigo-500 border-indigo-500/30' };
    case 'sql':
      return { label: 'SQLite DB', Icon: Database, badge: 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30' };
    case 'log':
      return { label: 'Audit/Sys Log', Icon: Terminal, badge: 'bg-amber-500/15 text-amber-500 border-amber-500/30' };
    case 'email':
      return { label: 'Email', Icon: Mail, badge: 'bg-sky-500/15 text-sky-500 border-sky-500/30' };
    default:
      return { label: 'Slack', Icon: Hash, badge: 'bg-fuchsia-500/15 text-fuchsia-500 border-fuchsia-500/30' };
  }
}

export function SourceModal({ source, onClose }) {
  const [liveData, setLiveData] = useState(null);
  const [loadingLive, setLoadingLive] = useState(false);

  if (!source) return null;
  const { label, Icon, badge } = typeMeta(source.source_type);
  const active = liveData || source;

  const handleFetchFull = async () => {
    if (!source.source_id || loadingLive) return;
    setLoadingLive(true);
    try {
      const full = await getSourceDetail(source.source_id);
      setLiveData(full);
    } catch {
      // Fall back to embedded source content
    } finally {
      setLoadingLive(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-2xl max-h-[85vh] flex flex-col rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-medium ${badge}`}>
              <Icon className="w-3.5 h-3.5" />
              {label}
            </span>
            <h3 className="font-semibold text-sm truncate text-slate-900 dark:text-slate-100">
              {active.title || active.citation}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-sm">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
            <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
              <div className="text-slate-400 mb-0.5">Exact Citation</div>
              <div className="font-mono font-semibold text-indigo-500 break-all">{active.citation}</div>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
              <div className="text-slate-400 mb-0.5">File / Table</div>
              <div className="font-mono truncate text-slate-800 dark:text-slate-200">{active.filename || '—'}</div>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
              <div className="text-slate-400 mb-0.5">Location / ID</div>
              <div className="font-mono text-slate-800 dark:text-slate-200">
                {active.page_number ? `Page ${active.page_number}` : active.line_number ? `Line ${active.line_number}` : active.record_id || '—'}
              </div>
            </div>
            {active.timestamp_utc && (
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-400 mb-0.5">Timestamp (UTC)</div>
                <div className="font-mono text-slate-800 dark:text-slate-200">{active.timestamp_utc}</div>
              </div>
            )}
            {active.relevance_score != null && (
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800">
                <div className="text-slate-400 mb-0.5">Relevance Score</div>
                <div className="font-mono font-semibold text-emerald-500">
                  {(active.relevance_score * 100).toFixed(1)}%
                </div>
              </div>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Extracted Evidence Content
              </span>
              {!liveData && active.source_id && (
                <button
                  type="button"
                  onClick={handleFetchFull}
                  className="inline-flex items-center gap-1 text-xs text-indigo-500 hover:underline"
                >
                  <ExternalLink className="w-3 h-3" />
                  {loadingLive ? 'Loading...' : 'Verify from AI Index'}
                </button>
              )}
            </div>
            <pre className="whitespace-pre-wrap break-words rounded-xl bg-slate-950 text-slate-100 p-4 text-xs font-mono leading-relaxed border border-slate-800 max-h-72 overflow-y-auto">
              {active.content}
            </pre>
          </div>

          {active.metadata && Object.keys(active.metadata).length > 0 && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                Structured Metadata
              </div>
              <pre className="whitespace-pre-wrap break-words rounded-xl bg-slate-100 dark:bg-slate-800/70 p-3 text-xs font-mono text-slate-700 dark:text-slate-300 max-h-48 overflow-y-auto">
                {JSON.stringify(active.metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function SourcePanel({
  sources = [],
  citations = [],
  investigationSources = [],
  investigationCitations = [],
  investigationTitle = 'New Investigation',
  selectedSource,
  onSelectSource,
  onClose,
}) {
  const [scopeMode, setScopeMode] = useState('reply'); // 'reply' | 'investigation'
  const [filterType, setFilterType] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');

  const activeSources = scopeMode === 'investigation' ? investigationSources : sources;
  const activeCitations = scopeMode === 'investigation' ? investigationCitations : citations;
  const citedSet = new Set(activeCitations.map((c) => c.citation));

  const filtered = activeSources.filter((s) => {
    const typeOk = filterType === 'all' || s.source_type === filterType;
    const isCited = citedSet.has(s.citation);
    const statusOk =
      statusFilter === 'all' ||
      (statusFilter === 'cited' && isCited) ||
      (statusFilter === 'retrieved' && !isCited);
    return typeOk && statusOk;
  });

  return (
    <aside className="w-full lg:w-80 xl:w-96 border-l border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/95 flex flex-col h-full shrink-0">
      <div className="px-4 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-indigo-500 shrink-0" />
            Investigation Evidence
          </h2>
          <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate" title={investigationTitle}>
            {investigationTitle} · {activeCitations.length} cited · {Math.max(0, activeSources.length - activeCitations.length)} retrieved
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <div className="px-3 py-2 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-1">
          {[
            { id: 'reply', label: 'This Reply' },
            { id: 'investigation', label: `All (${investigationSources.length})` },
          ].map((sc) => (
            <button
              key={sc.id}
              type="button"
              onClick={() => setScopeMode(sc.id)}
              className={`px-2 py-0.5 rounded-md font-medium transition-colors ${
                scopeMode === sc.id
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              {sc.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          {[
            { id: 'all', label: 'All' },
            { id: 'cited', label: 'Cited' },
            { id: 'retrieved', label: 'Retrieved' },
          ].map((st) => (
            <button
              key={st.id}
              type="button"
              onClick={() => setStatusFilter(st.id)}
              className={`px-2 py-0.5 rounded-md font-medium transition-colors ${
                statusFilter === st.id
                  ? 'bg-emerald-600 text-white'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              {st.label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-3 py-2 border-b border-slate-200 dark:border-slate-800 flex items-center gap-1 overflow-x-auto text-[11px]">
        {['all', 'document', 'sql', 'log', 'email', 'slack'].map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setFilterType(t)}
            className={`px-2.5 py-1 rounded-full capitalize font-medium whitespace-nowrap transition-colors ${
              filterType === t
                ? 'bg-indigo-600 text-white'
                : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
        {filtered.length === 0 ? (
          <div className="text-center py-12 px-4 text-xs text-slate-500 dark:text-slate-400">
            Ask a question or select an assistant response to inspect exact dataset evidence, SQL records, and log lines.
          </div>
        ) : (
          filtered.map((src, idx) => {
            const { label, Icon, badge } = typeMeta(src.source_type);
            const isCited = citedSet.has(src.citation);
            const isActive = selectedSource?.source_id === src.source_id;
            return (
              <button
                key={`${src.source_id}-${idx}`}
                type="button"
                onClick={() => onSelectSource(src)}
                className={`w-full text-left p-3 rounded-xl border transition-all group ${
                  isActive
                    ? 'border-indigo-500 bg-indigo-500/5 ring-1 ring-indigo-500/40'
                    : 'border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/50 hover:border-indigo-500/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[10px] font-medium ${badge}`}>
                    <Icon className="w-3 h-3" />
                    {label}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {isCited ? (
                      <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-500 text-[10px] font-semibold">
                        Cited
                      </span>
                    ) : (
                      <span className="px-1.5 py-0.5 rounded bg-slate-500/15 text-slate-400 text-[10px] font-medium">
                        Retrieved
                      </span>
                    )}
                    {src.relevance_score != null && (
                      <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                        {(src.relevance_score * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>
                </div>

                <div className="font-mono text-[11px] font-semibold text-indigo-600 dark:text-indigo-400 truncate mb-1">
                  {src.citation}
                </div>

                <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-3 leading-relaxed">
                  {src.content}
                </p>

                <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400">
                  <span className="truncate">
                    {src.filename}
                    {src.page_number ? ` · p.${src.page_number}` : ''}
                    {src.line_number ? ` · L${src.line_number}` : ''}
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-indigo-500 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
                    Inspect <ChevronRight className="w-3 h-3" />
                  </span>
                </div>
                {src.timestamp_utc && (
                  <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-400 font-mono">
                    <Clock className="w-2.5 h-2.5" />
                    {src.timestamp_utc}
                  </div>
                )}
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}
