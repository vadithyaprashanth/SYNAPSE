import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Plus,
  Search,
  MessageSquare,
  Trash2,
  Database,
  Activity,
  Settings,
  User,
  ShieldCheck,
  Sun,
  Moon,
  LogIn,
  X,
} from 'lucide-react';
import { useTheme } from '../context/ThemeContext';

export default function Sidebar({
  conversations,
  activeConvId,
  searchQuery,
  onSearchChange,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  health,
  user,
  profiles,
  onSwitchProfile,
  onOpenSettings,
  isOpen,
  onCloseMobile,
}) {
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const [showProfileMenu, setShowProfileMenu] = useState(false);

  const aiHealth = health?.ai_service || {};
  const isHealthy = health?.status === 'healthy';

  return (
    <aside
      className={`${
        isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
      } fixed lg:static inset-y-0 left-0 z-40 w-72 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col transition-transform duration-200`}
    >
      {/* Header / Brand */}
      <div className="px-4 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
        <Link to="/" onClick={onCloseMobile} className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 flex items-center justify-center text-white font-bold text-xs shadow-md shadow-indigo-500/20">
            SYN
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-white leading-tight">
              SYNAPSE
            </div>
            <div className="text-[11px] font-medium text-indigo-500">MWI Intelligence</div>
          </div>
        </Link>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={toggleTheme}
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400"
          >
            {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
          <button
            type="button"
            onClick={onCloseMobile}
            className="lg:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* New Chat & Search */}
      <div className="p-3 space-y-2.5">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile?.();
          }}
          className="w-full flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium shadow-sm transition-colors"
        >
          <Plus className="w-4 h-4" />
          <span>New Investigation</span>
        </button>

        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search conversations..."
            className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800/80 border border-transparent focus:border-indigo-500 focus:outline-none text-xs text-slate-800 dark:text-slate-200 placeholder-slate-400"
          />
        </div>
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto px-2 space-y-1">
        <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Conversation History
        </div>
        {conversations.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-slate-400">
            No conversations yet. Start a new investigation above.
          </div>
        ) : (
          conversations.map((conv) => {
            const active = conv.id === activeConvId && location.pathname === '/';
            return (
              <div
                key={conv.id}
                className={`group flex items-center gap-2 px-2.5 py-2 rounded-xl cursor-pointer transition-colors ${
                  active
                    ? 'bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 font-medium'
                    : 'hover:bg-slate-100 dark:hover:bg-slate-800/60 text-slate-700 dark:text-slate-300'
                }`}
                onClick={() => {
                  onSelectConversation(conv.id);
                  onCloseMobile?.();
                }}
              >
                <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                <span className="flex-1 text-xs truncate">{conv.title}</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteConversation(conv.id);
                  }}
                  title="Delete conversation"
                  className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-500/15 hover:text-rose-500 transition-opacity"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Navigation & System Status */}
      <div className="p-3 border-t border-slate-200 dark:border-slate-800 space-y-1.5 text-xs">
        <Link
          to="/dataset"
          onClick={onCloseMobile}
          className={`flex items-center gap-2.5 px-3 py-2 rounded-xl transition-colors ${
            location.pathname === '/dataset'
              ? 'bg-indigo-500/15 text-indigo-500 font-medium'
              : 'hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300'
          }`}
        >
          <Database className="w-4 h-4" />
          <span>Dataset Overview</span>
        </Link>

        <button
          type="button"
          onClick={onOpenSettings}
          className="w-full flex items-center justify-between px-3 py-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 transition-colors"
        >
          <span className="flex items-center gap-2.5">
            <Settings className="w-4 h-4" />
            <span>Settings & Controls</span>
          </span>
        </button>

        {/* System Status Pill */}
        <div className="px-3 py-2 rounded-xl bg-slate-50 dark:bg-slate-950/60 border border-slate-200 dark:border-slate-800 space-y-1">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-300">
              <Activity className="w-3.5 h-3.5 text-indigo-500" />
              System Status
            </span>
            <span
              className={`inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${
                isHealthy
                  ? 'bg-emerald-500/15 text-emerald-500'
                  : 'bg-amber-500/15 text-amber-500'
              }`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${isHealthy ? 'bg-emerald-500' : 'bg-amber-500'}`} />
              {isHealthy ? 'Online' : 'Check'}
            </span>
          </div>
          <div className="text-[10px] text-slate-500 dark:text-slate-400 flex items-center justify-between">
            <span>Index: {aiHealth.index_ready ? `${aiHealth.total_chunks} chunks` : 'Not built'}</span>
            <span>Gemini: {aiHealth.gemini_configured ? 'Ready' : 'No Key'}</span>
          </div>
        </div>

        {/* User Profile */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setShowProfileMenu((v) => !v)}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors text-left"
          >
            <div className="w-8 h-8 rounded-full bg-indigo-500/15 text-indigo-500 flex items-center justify-center shrink-0">
              <User className="w-4 h-4" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate">
                {user?.name || 'MWI Investigator'}
              </div>
              <div className="text-[10px] text-slate-500 dark:text-slate-400 truncate flex items-center gap-1">
                <ShieldCheck className="w-3 h-3 text-emerald-500 shrink-0" />
                {user?.role || 'Enterprise Analyst'}
              </div>
            </div>
            <LogIn className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>

          {showProfileMenu && profiles?.length > 0 && (
            <div className="absolute bottom-full left-0 right-0 mb-1 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-1.5 z-50">
              <div className="px-2 py-1 text-[10px] font-semibold uppercase text-slate-400">
                Switch JWT Session Profile
              </div>
              {profiles.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    onSwitchProfile(p);
                    setShowProfileMenu(false);
                  }}
                  className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs hover:bg-indigo-500/10 transition-colors ${
                    user?.email === p.email ? 'text-indigo-500 font-semibold' : 'text-slate-700 dark:text-slate-300'
                  }`}
                >
                  <div>{p.name}</div>
                  <div className="text-[10px] text-slate-400">{p.role}</div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
