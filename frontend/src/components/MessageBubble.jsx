import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  Check,
  Copy,
  FileText,
  Database,
  Terminal,
  Mail,
  Hash,
  RefreshCw,
  ThumbsUp,
  ThumbsDown,
  User,
} from 'lucide-react';

const CITATION_RE = /(\[(?:DOC|SQL|LOG|EMAIL|SLACK):\s*[^\]]+\])/g;

function getBadgeMeta(tag) {
  if (tag.startsWith('[DOC:')) {
    return { Icon: FileText, color: 'bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border-indigo-500/30 hover:bg-indigo-500/25' };
  }
  if (tag.startsWith('[SQL:')) {
    return { Icon: Database, color: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30 hover:bg-emerald-500/25' };
  }
  if (tag.startsWith('[LOG:')) {
    return { Icon: Terminal, color: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30 hover:bg-amber-500/25' };
  }
  if (tag.startsWith('[EMAIL:')) {
    return { Icon: Mail, color: 'bg-sky-500/15 text-sky-600 dark:text-sky-300 border-sky-500/30 hover:bg-sky-500/25' };
  }
  return { Icon: Hash, color: 'bg-fuchsia-500/15 text-fuchsia-600 dark:text-fuchsia-300 border-fuchsia-500/30 hover:bg-fuchsia-500/25' };
}

function CitationChip({ tag, onClick }) {
  const { Icon, color } = getBadgeMeta(tag);
  return (
    <button
      type="button"
      onClick={() => onClick(tag)}
      title={`View source evidence for ${tag}`}
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 mx-0.5 rounded-md border text-[11px] font-mono font-medium transition-colors align-baseline ${color}`}
    >
      <Icon className="w-3 h-3 shrink-0" />
      <span>{tag.slice(1, -1)}</span>
    </button>
  );
}

function renderTextWithCitations(children, onCitationClick) {
  return React.Children.map(children, (child) => {
    if (typeof child !== 'string') return child;
    const parts = child.split(CITATION_RE);
    if (parts.length === 1) return child;
    return parts.map((part, i) => {
      if (part.startsWith('[') && part.endsWith(']') && /^(?:\[(?:DOC|SQL|LOG|EMAIL|SLACK):)/.test(part)) {
        return <CitationChip key={i} tag={part} onClick={onCitationClick} />;
      }
      return part;
    });
  });
}

export default function MessageBubble({
  message,
  isLastAssistant,
  isStreaming,
  onCitationClick,
  onRegenerate,
  onFeedback,
  onSelectMessageSources,
  isSelectedForSources,
}) {
  const [copied, setCopied] = React.useState(false);
  const isUser = message.role === 'user';

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content || '');
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (isUser) {
    return (
      <div className="flex justify-end gap-3">
        <div className="max-w-2xl rounded-2xl rounded-tr-sm bg-mwi-600 text-white px-4 py-3 text-sm shadow-sm">
          <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
        </div>
        <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-800 flex items-center justify-center shrink-0 border border-slate-300 dark:border-slate-700">
          <User className="w-4 h-4 text-slate-600 dark:text-slate-300" />
        </div>
      </div>
    );
  }

  const mdComponents = {
    p: ({ children }) => <p>{renderTextWithCitations(children, onCitationClick)}</p>,
    li: ({ children }) => <li>{renderTextWithCitations(children, onCitationClick)}</li>,
    td: ({ children }) => <td>{renderTextWithCitations(children, onCitationClick)}</td>,
    th: ({ children }) => <th>{renderTextWithCitations(children, onCitationClick)}</th>,
    strong: ({ children }) => <strong>{renderTextWithCitations(children, onCitationClick)}</strong>,
  };

  const sourcesCount = message.sources?.length || 0;
  const citationsCount = message.citations?.length || 0;

  return (
    <div className="flex items-start gap-3 group">
      <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shrink-0 shadow-sm text-white">
        <Bot className="w-4 h-4" />
      </div>

      <div
        className={`flex-1 min-w-0 rounded-2xl rounded-tl-sm border px-5 py-4 shadow-sm transition-colors ${
          isSelectedForSources
            ? 'bg-white dark:bg-slate-900 border-indigo-500/40'
            : 'bg-white dark:bg-slate-900/90 border-slate-200/80 dark:border-slate-800'
        }`}
      >
        <div className="markdown-body text-[14px] text-slate-800 dark:text-slate-200 break-words leading-relaxed">
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
            {message.content || (isStreaming ? 'Thinking...' : '')}
          </ReactMarkdown>
          {isStreaming && (
            <span className="inline-block w-2 h-4 ml-1 bg-indigo-500 animate-pulse align-middle rounded-sm" />
          )}
        </div>

        {!isStreaming && (
          <div className="mt-3 pt-2.5 border-t border-slate-100 dark:border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
            <div className="flex flex-wrap items-center gap-2">
              {sourcesCount > 0 && (
                <button
                  type="button"
                  onClick={() => onSelectMessageSources(message)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 hover:bg-indigo-500/15 hover:text-indigo-500 transition-colors font-medium"
                >
                  <FileText className="w-3.5 h-3.5" />
                  <span>
                    {citationsCount} cited · {sourcesCount} retrieved
                  </span>
                </button>
              )}
            </div>

            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleCopy}
                title="Copy answer"
                className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                {copied ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
              {isLastAssistant && onRegenerate && (
                <button
                  type="button"
                  onClick={onRegenerate}
                  title="Regenerate response"
                  className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                </button>
              )}
              {message.id && onFeedback && (
                <>
                  <button
                    type="button"
                    onClick={() => onFeedback(message.id, message.feedback === 'up' ? null : 'up')}
                    title="Helpful"
                    className={`p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors ${
                      message.feedback === 'up' ? 'text-emerald-500 bg-emerald-500/10' : ''
                    }`}
                  >
                    <ThumbsUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onFeedback(message.id, message.feedback === 'down' ? null : 'down')}
                    title="Not helpful"
                    className={`p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors ${
                      message.feedback === 'down' ? 'text-rose-500 bg-rose-500/10' : ''
                    }`}
                  >
                    <ThumbsDown className="w-3.5 h-3.5" />
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
