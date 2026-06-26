import { Bot, Loader2, MessageSquarePlus, Send, Sparkles, Wand2 } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { fetchAIStatus, sendAIChat } from '../lib/api';
import type { AIChatResponse } from '../types/monitor';

interface AIAssistantPanelProps {
  onQueueUpdate: (queue: AIChatResponse['cleanup_queue']) => void;
  onNotice: (message: string) => void;
}

interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
}

const quickPrompts = [
  'What task can be removed?',
  'Analyze my PC',
  'Show memory hogs',
  'Build cleanup queue'
];

export function AIAssistantPanel({ onQueueUpdate, onNotice }: AIAssistantPanelProps) {
  const [status, setStatus] = useState<{ configured: boolean; model: string; provider?: string } | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([
    { role: 'assistant', content: 'I can inspect live metrics, explain heavy processes, and prepare a safe cleanup queue for your approval.' }
  ]);

  useEffect(() => {
    fetchAIStatus().then(setStatus).catch(() => setStatus({ configured: false, model: 'unavailable' }));
  }, []);

  const askAgent = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setMessage('');
    setBusy(true);
    setTurns((current) => [...current, { role: 'user', content: trimmed }]);
    try {
      const response = await sendAIChat(trimmed);
      setTurns((current) => [...current, { role: 'assistant', content: response.message }]);
      onQueueUpdate(response.cleanup_queue);
      if (response.tool_results.length) onNotice(`AI used ${response.tool_results.length} local tool(s).`);
    } catch (error) {
      const text = error instanceof Error ? error.message : 'AI request failed';
      setTurns((current) => [...current, { role: 'assistant', content: text }]);
    } finally {
      setBusy(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    await askAgent(message);
  };

  return (
    <section className="panel ai-chat-panel">
      <header className="panel-header ai-agent-header">
        <div>
          <h2>AI AGENT Console</h2>
          <span>{status?.configured ? `${(status.provider || 'AI').toUpperCase()} active - ${status.model}` : 'Groq or OpenAI key required for cloud reasoning'}</span>
        </div>
        <div className={`agent-status ${status?.configured ? 'ready' : 'offline'}`}>
          <span />
          {status?.configured ? 'Ready' : 'Local only'}
        </div>
      </header>
      <div className="agent-command-strip">
        {quickPrompts.map((prompt) => (
          <button key={prompt} disabled={busy} onClick={() => askAgent(prompt)}>
            <Wand2 size={15} />
            {prompt}
          </button>
        ))}
      </div>
      <div className="chat-turns">
        {turns.map((turn, index) => (
          <article className={`chat-turn ${turn.role}`} key={`${turn.role}-${index}`}>
            <div className="turn-avatar">
              {turn.role === 'assistant' ? <Bot size={16} /> : <MessageSquarePlus size={16} />}
            </div>
            <div className="turn-bubble">
              <strong>{turn.role === 'assistant' ? 'AI AGENT' : 'You'}</strong>
              <p>{turn.content}</p>
            </div>
          </article>
        ))}
        {busy && (
          <article className="chat-turn assistant">
            <div className="turn-avatar">
              <Loader2 className="spin" size={16} />
            </div>
            <div className="turn-bubble">
              <strong>AI AGENT</strong>
              <p>Scanning local telemetry and preparing a response...</p>
            </div>
          </article>
        )}
      </div>
      <form className="chat-form" onSubmit={submit}>
        <Sparkles size={17} />
        <input
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="Ask AI AGENT to analyze, explain, queue, or optimize..."
          disabled={busy}
        />
        <button title="Send message" disabled={busy || !message.trim()}>
          {busy ? <Loader2 className="spin" size={17} /> : <Send size={17} />}
        </button>
      </form>
    </section>
  );
}
