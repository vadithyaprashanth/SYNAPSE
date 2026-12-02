import React, { useCallback, useEffect, useState } from 'react';
import { BrowserRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import Sidebar from './components/Sidebar';
import ChatArea from './components/ChatArea';
import SourcePanel, { SourceModal } from './components/SourcePanel';
import DatasetOverview from './components/DatasetOverview';
import SettingsModal from './components/SettingsModal';
import {
  createConversation,
  deleteConversation,
  getConversation,
  getCurrentUser,
  getHealth,
  listConversations,
  loginProfile,
  sendChatMessage,
  sendFeedback,
  streamChatMessage,
  updateConversation,
} from './api/client';

function EnterpriseApp() {
  const navigate = useNavigate();
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [streamStage, setStreamStage] = useState('');
  const [error, setError] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');

  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(null);
  const [profiles, setProfiles] = useState([]);

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sourcePanelOpen, setSourcePanelOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [activeSourcesMsgId, setActiveSourcesMsgId] = useState(null);
  const [modalSource, setModalSource] = useState(null);

  const [ragSettings, setRagSettings] = useState({
    topK: 12,
    useReranker: true,
    includeSql: true,
    useStreaming: true,
  });

  const refreshHealth = useCallback(async () => {
    try {
      const h = await getHealth();
      setHealth(h);
    } catch {
      setHealth({ status: 'degraded', ai_service: {} });
    }
  }, []);

  const refreshConversations = useCallback(async (q = '') => {
    try {
      const list = await listConversations(q);
      setConversations(list);
    } catch {
      // Backend might still be booting
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    const timer = setInterval(refreshHealth, 30000);
    getCurrentUser()
      .then((res) => {
        setUser(res.user);
        setProfiles(res.profiles || []);
      })
      .catch(() => {});
    return () => clearInterval(timer);
  }, [refreshHealth]);

  useEffect(() => {
    refreshConversations(searchQuery);
  }, [searchQuery, refreshConversations]);

  const handleNewChat = async () => {
    navigate('/');
    setActiveConvId(null);
    setMessages([]);
    setActiveSourcesMsgId(null);
    setModalSource(null);
    setSourcePanelOpen(false);
    setError('');
  };

  const handleSelectConversation = async (id) => {
    navigate('/');
    setError('');
    setModalSource(null);
    try {
      const data = await getConversation(id);
      setActiveConvId(id);
      setMessages(data.messages || []);
      const lastAst = [...(data.messages || [])].reverse().find((m) => m.role === 'assistant');
      setActiveSourcesMsgId(lastAst?.id || null);
    } catch (err) {
      setError(err.response?.data?.error || err.message);
    }
  };

  const handleDeleteConversation = async (id) => {
    await deleteConversation(id);
    if (id === activeConvId) {
      setActiveConvId(null);
      setMessages([]);
      setActiveSourcesMsgId(null);
      setModalSource(null);
      setSourcePanelOpen(false);
    }
    refreshConversations(searchQuery);
  };

  const handleClearChat = async () => {
    setModalSource(null);
    if (!activeConvId) {
      setMessages([]);
      setActiveSourcesMsgId(null);
      return;
    }
    await updateConversation(activeConvId, { clearMessages: true });
    setMessages([]);
    setActiveSourcesMsgId(null);
    refreshConversations(searchQuery);
  };

  const handleSwitchProfile = async (profile) => {
    const res = await loginProfile({ profileId: profile.id, email: profile.email, name: profile.name, role: profile.role });
    setUser(res.user);
    setActiveConvId(null);
    setMessages([]);
    setActiveSourcesMsgId(null);
    setModalSource(null);
    setSourcePanelOpen(false);
    refreshConversations(searchQuery);
  };

  const executeQuery = async (queryText, { regenerate = false } = {}) => {
    const trimmed = queryText.trim();
    if (!trimmed || isLoading) return;
    setError('');
    setIsLoading(true);
    setStreamStage('retrieving');

    let convId = activeConvId;
    if (!convId) {
      const created = await createConversation(trimmed.slice(0, 60));
      convId = created.id;
      setActiveConvId(convId);
    }

    const tempAssistantId = `stream-${Date.now()}`;
    if (!regenerate) {
      setInput('');
      setMessages((prev) => [
        ...prev,
        { id: `user-${Date.now()}`, role: 'user', content: trimmed },
      ]);
    } else {
      setMessages((prev) => {
        const idx = [...prev].reverse().findIndex((m) => m.role === 'assistant');
        if (idx === -1) return prev;
        const cut = prev.length - 1 - idx;
        return prev.slice(0, cut);
      });
    }

    const payload = {
      query: trimmed,
      conversation_id: convId,
      top_k: ragSettings.topK,
      include_sql: ragSettings.includeSql,
      use_reranker: ragSettings.useReranker,
      filters: sourceFilter !== 'all' ? { source_types: [sourceFilter] } : null,
      regenerate,
    };

    try {
      if (ragSettings.useStreaming) {
        setMessages((prev) => [
          ...prev,
          { id: tempAssistantId, role: 'assistant', content: '', isStreaming: true, citations: [], sources: [] },
        ]);

        await streamChatMessage(payload, {
          onStatus: (st) => setStreamStage(st.stage || 'retrieving'),
          onDelta: ({ chunk }) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAssistantId ? { ...m, content: (m.content || '') + chunk } : m))
            );
          },
          onDone: (finalData) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      id: finalData.message_id,
                      role: 'assistant',
                      content: finalData.answer,
                      citations: finalData.citations || [],
                      sources: finalData.sources || [],
                      retrieval_metadata: finalData.retrieval_metadata || {},
                      isStreaming: false,
                    }
                  : m
              )
            );
            setActiveSourcesMsgId(finalData.message_id);
            refreshConversations(searchQuery);
          },
          onError: ({ error: errMsg }) => {
            setError(errMsg);
            setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
          },
        });
      } else {
        const data = await sendChatMessage(payload);
        const msgObj = {
          id: data.message_id,
          role: 'assistant',
          content: data.answer,
          citations: data.citations || [],
          sources: data.sources || [],
          retrieval_metadata: data.retrieval_metadata || {},
        };
        setMessages((prev) => [...prev, msgObj]);
        setActiveSourcesMsgId(data.message_id);
        refreshConversations(searchQuery);
      }
    } catch (err) {
      setError(err.response?.data?.error || err.message || 'Failed to query MWI Enterprise Intelligence');
      setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
    } finally {
      setIsLoading(false);
      setStreamStage('');
    }
  };

  const handleRegenerate = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (lastUser) {
      executeQuery(lastUser.content, { regenerate: true });
    }
  };

  const handleFeedback = async (messageId, fb) => {
    setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, feedback: fb } : m)));
    try {
      await sendFeedback(messageId, fb);
    } catch {
      // Ignore transient feedback error
    }
  };

  const handleCitationClick = (tag, msg) => {
    setActiveSourcesMsgId(msg.id);
    setSourcePanelOpen(true);
    const normalizedTag = tag.replace(/\s+/g, ' ').trim();
    const matched = (msg.sources || []).find(
      (s) => s.citation.replace(/\s+/g, ' ').trim() === normalizedTag
    );
    if (matched) {
      setModalSource(matched);
    }
  };

  const activeSourcesMsg =
    messages.find((m) => m.id === activeSourcesMsgId) ||
    [...messages].reverse().find((m) => m.role === 'assistant');

  const activeConv = conversations.find((c) => c.id === activeConvId);

  // Aggregate all evidence linked to the active investigation (scoped to this conversation only)
  const investigationSourcesMap = new Map();
  const investigationCitationsMap = new Map();
  for (const m of messages) {
    if (m.role !== 'assistant') continue;
    for (const s of m.sources || []) {
      if (!investigationSourcesMap.has(s.source_id)) {
        investigationSourcesMap.set(s.source_id, s);
      }
    }
    for (const c of m.citations || []) {
      if (!investigationCitationsMap.has(c.citation)) {
        investigationCitationsMap.set(c.citation, c);
      }
    }
  }
  const investigationSources = Array.from(investigationSourcesMap.values());
  const investigationCitations = Array.from(investigationCitationsMap.values());

  return (
    <div
      className="h-screen w-screen overflow-hidden flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 bg-cover bg-center bg-no-repeat"
      style={{ backgroundImage: "url('/bg-synapse.jpg')" }}
    >
      <Sidebar
        conversations={conversations}
        activeConvId={activeConvId}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onNewChat={handleNewChat}
        onSelectConversation={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        health={health}
        user={user}
        profiles={profiles}
        onSwitchProfile={handleSwitchProfile}
        onOpenSettings={() => setSettingsOpen(true)}
        isOpen={sidebarOpen}
        onCloseMobile={() => setSidebarOpen(false)}
      />

      <main className="flex-1 flex min-w-0 h-full overflow-hidden">
        <Routes>
          <Route
            path="/"
            element={
              <>
                <ChatArea
                  messages={messages}
                  input={input}
                  onInputChange={setInput}
                  onSend={(q) => executeQuery(q)}
                  onRegenerate={handleRegenerate}
                  onFeedback={handleFeedback}
                  onClearChat={handleClearChat}
                  isLoading={isLoading}
                  streamStage={streamStage}
                  error={error}
                  sourceFilter={sourceFilter}
                  onSourceFilterChange={setSourceFilter}
                  onCitationClick={handleCitationClick}
                  selectedMessageId={activeSourcesMsg?.id}
                  onSelectMessageSources={(m) => {
                    setActiveSourcesMsgId(m.id);
                    setSourcePanelOpen(true);
                  }}
                  onToggleSidebar={() => setSidebarOpen((v) => !v)}
                  onToggleSourcePanel={() => setSourcePanelOpen((v) => !v)}
                  sourcePanelOpen={sourcePanelOpen}
                />
                {sourcePanelOpen && (
                  <SourcePanel
                    sources={activeSourcesMsg?.sources || []}
                    citations={activeSourcesMsg?.citations || []}
                    investigationSources={investigationSources}
                    investigationCitations={investigationCitations}
                    investigationTitle={activeConv?.title || 'New Investigation'}
                    selectedSource={modalSource}
                    onSelectSource={(src) => setModalSource(src)}
                    onClose={() => setSourcePanelOpen(false)}
                  />
                )}
              </>
            }
          />
          <Route path="/dataset" element={<DatasetOverview />} />
        </Routes>
      </main>

      <SourceModal source={modalSource} onClose={() => setModalSource(null)} />
      <SettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        settings={ragSettings}
        onUpdateSettings={setRagSettings}
        health={health}
        onRefreshHealth={refreshHealth}
      />
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <EnterpriseApp />
      </BrowserRouter>
    </ThemeProvider>
  );
}
