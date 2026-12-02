import React, { useEffect, useRef } from 'react';
import {
  Send,
  Sparkles,
  Trash2,
  PanelRightOpen,
  Menu,
  ShieldAlert,
  Database,
  FileSearch,
  MessageSquareText,
  CreditCard,
  BarChart3,
  Loader2,
} from 'lucide-react';
import MessageBubble from './MessageBubble';

const SUGGESTED_QUESTIONS = [
  {
    icon: FileSearch,
    label: 'Monetization Policy',
    query: 'Explain the MWI creator monetization policy.',
  },
  {
    icon: Database,
    label: 'Pending Payouts',
    query: 'Which creators have pending payouts?',
  },
  {
    icon: ShieldAlert,
    label: 'Security Incidents',
    query: 'Find all critical security incidents.',
  },
  {
    icon: CreditCard,
    label: 'Suspicious Payments',
    query: 'Identify suspicious payment transactions.',
  },
  {
    icon: Sparkles,
    label: 'CDN Postmortem',
    query: 'Summarize the CDN incident.',
  },
  {
    icon: MessageSquareText,
    label: 'Slack Moderation',
    query: 'What did the team discuss in Slack about moderation?',
  },
  {
    icon: BarChart3,
    label: 'Financial Comparison',
    query: 'Compare financial information across the available reports.',
  },
];

const SOURCE_FILTERS = [
  { id: 'all', label: 'All Sources' },
  { id: 'document', label: 'Documents' },
  { id: 'sql', label: 'SQLite' },
  { id: 'log', label: 'Logs' },
  { id: 'email', label: 'Emails' },
  { id: 'slack', label: 'Slack' },
];

export default function ChatArea({
  messages,
  input,
  onInputChange,
  onSend,
  onRegenerate,
  onFeedback,
  onClearChat,
  isLoading,
  streamStage,
  error,
  sourceFilter,
  onSourceFilterChange,
  onCitationClick,
  selectedMessageId,
  onSelectMessageSources,
  onToggleSidebar,
  onToggleSourcePanel,
  sourcePanelOpen,
}) {
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    const handler = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === '/') {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (input.trim() && !isLoading) {
        onSend(input);
      }
    }
  };

  const lastAssistantIdx = [...messages].reverse().findIndex((m) => m.role === 'assistant');
  const lastAssistantAbsoluteIdx = lastAssistantIdx === -1 ? -1 : messages.length - 1 - lastAssistantIdx;

  return (
    <div className="flex-1 flex flex-col min-w-0 h-full bg-slate-50/85 dark:bg-slate-950/65 backdrop-blur-[2px]">
      {/* Top Bar */}
      <header className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={onToggleSidebar}
            className="lg:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
          >
            <Menu className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-sm font-semibold text-slate-900 dark:text-white truncate">
              SYNAPSE
            </h1>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
              Grounded answers with verifiable citations
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {messages.length > 0 && (
            <button
              type="button"
              onClick={onClearChat}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs text-slate-600 dark:text-slate-300"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Clear Chat</span>
            </button>
          )}
          <button
            type="button"
            onClick={onToggleSourcePanel}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-medium transition-colors ${
              sourcePanelOpen
                ? 'border-indigo-500/40 bg-indigo-500/10 text-indigo-500'
                : 'border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300'
            }`}
          >
            <PanelRightOpen className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Evidence</span>
          </button>
        </div>
      </header>

      {/* Messages / Welcome Screen */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
        {messages.length === 0 ? (
          <div className="max-w-3xl mx-auto py-8 space-y-8">
            <div className="text-center space-y-3">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/20 text-indigo-500 text-xs font-medium">
                <Sparkles className="w-3.5 h-3.5" />
                Media Wave Interactive Pvt. Ltd. — Enterprise Investigation AI
              </div>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
                Ask anything across policies, SQLite, logs, Slack &amp; emails
              </h2>
              <p className="text-sm text-slate-500 dark:text-slate-400 max-w-xl mx-auto">
                Every response is strictly grounded in the MWI dataset with clickable citations linking directly to source pages, database rows, log line numbers, emails, and Slack messages.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {SUGGESTED_QUESTIONS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.query}
                    type="button"
                    onClick={() => onSend(item.query)}
                    className="flex items-start gap-3 p-3.5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 hover:border-indigo-500/50 hover:shadow-md transition-all text-left group"
                  >
                    <div className="w-8 h-8 rounded-xl bg-indigo-500/10 text-indigo-500 flex items-center justify-center shrink-0 group-hover:bg-indigo-600 group-hover:text-white transition-colors">
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-500 mb-0.5">
                        {item.label}
                      </div>
                      <div className="text-xs sm:text-sm text-slate-700 dark:text-slate-200 font-medium">
                        {item.query}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-5">
            {messages.map((msg, idx) => (
              <MessageBubble
                key={msg.id || `msg-${idx}`}
                message={msg}
                isLastAssistant={idx === lastAssistantAbsoluteIdx}
                isStreaming={Boolean(msg.isStreaming)}
                onCitationClick={(tag) => onCitationClick(tag, msg)}
                onRegenerate={onRegenerate}
                onFeedback={onFeedback}
                onSelectMessageSources={onSelectMessageSources}
                isSelectedForSources={selectedMessageId === msg.id}
              />
            ))}

            {isLoading && messages[messages.length - 1]?.role === 'user' && (
              <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400 px-2">
                <Loader2 className="w-4 h-4 animate-spin text-indigo-500" />
                <span>
                  {streamStage === 'streaming'
                    ? 'Synthesizing grounded answer...'
                    : 'Running hybrid FAISS + BM25 + SQL + log retrieval...'}
                </span>
              </div>
            )}

            {error && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-500">
                {error}
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Input Dock */}
      <div className="border-t border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur px-4 py-3">
        <div className="max-w-3xl mx-auto space-y-2">
          <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
            <span className="text-[11px] text-slate-400 mr-1 shrink-0">Scope:</span>
            {SOURCE_FILTERS.map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => onSourceFilterChange(f.id)}
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium whitespace-nowrap transition-colors ${
                  sourceFilter === f.id
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="flex items-end gap-2 rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3.5 py-2.5 focus-within:border-indigo-500 focus-within:ring-1 focus-within:ring-indigo-500/30">
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              onChange={(e) => onInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about policies, creator payouts, incidents, SQL records, logs, Slack, or emails... (Ctrl+/)"
              className="flex-1 bg-transparent resize-none focus:outline-none text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 max-h-36"
            />
            <button
              type="button"
              disabled={!input.trim() || isLoading}
              onClick={() => onSend(input)}
              className="p-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed text-white transition-colors shrink-0"
              title="Send (Enter)"
            >
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
