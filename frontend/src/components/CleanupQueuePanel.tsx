import { ListChecks, RefreshCcw, Shield, Trash2, X } from 'lucide-react';
import { useState } from 'react';
import { buildCleanupQueue, removeCleanupItems, terminateCleanupItems } from '../lib/api';
import type { CleanupQueueItem } from '../types/monitor';

interface CleanupQueuePanelProps {
  queue: CleanupQueueItem[];
  onQueueUpdate: (queue: CleanupQueueItem[]) => void;
  onNotice: (message: string) => void;
}

export function CleanupQueuePanel({ queue, onQueueUpdate, onNotice }: CleanupQueuePanelProps) {
  const [busy, setBusy] = useState(false);

  const buildQueue = async () => {
    setBusy(true);
    try {
      const next = await buildCleanupQueue();
      onQueueUpdate(next);
      onNotice(`Cleanup queue rebuilt with ${next.length} item(s).`);
    } catch (error) {
      onNotice(error instanceof Error ? error.message : 'Cleanup queue failed');
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: number) => {
    setBusy(true);
    try {
      const next = await removeCleanupItems([id]);
      onQueueUpdate(next);
    } finally {
      setBusy(false);
    }
  };

  const terminate = async (ids: number[]) => {
    setBusy(true);
    try {
      const result = await terminateCleanupItems(ids);
      onQueueUpdate(result.cleanup_queue);
      onNotice(`Cleanup action finished for ${result.results.length} item(s).`);
    } finally {
      setBusy(false);
    }
  };

  const activeIds = queue.map((item) => item.id).filter((id): id is number => id !== null);

  return (
    <section className="panel cleanup-panel">
      <header className="panel-header cleanup-header">
        <div>
          <h2>Recommended Cleanup Queue</h2>
          <span>{queue.length} AI AGENT candidate(s), confirmation required</span>
        </div>
        <div className="panel-actions">
          <button title="Rebuild cleanup queue" disabled={busy} onClick={buildQueue}>
            <RefreshCcw className={busy ? 'spin' : undefined} size={16} />
          </button>
          <button title="Kill all recommended" disabled={busy || !activeIds.length} onClick={() => terminate(activeIds)}>
            <Trash2 size={16} />
          </button>
        </div>
      </header>
      <div className="queue-list">
        {queue.length === 0 ? (
          <div className="queue-empty">
            <ListChecks size={20} />
            <p>No recommended cleanup items yet.</p>
            <button disabled={busy} onClick={buildQueue}>Scan for removable tasks</button>
          </div>
        ) : (
          queue.map((item) => (
            <article className={`queue-item ${item.risk_level}`} key={item.id ?? item.pid}>
              <div className="queue-main">
                <ListChecks size={18} />
                <div>
                  <strong>{item.process_name}</strong>
                  <p>{item.explanation}</p>
                  <span>{item.memory_mb.toFixed(0)} MB - {item.cpu_percent.toFixed(1)}% CPU - {item.estimated_recovery}</span>
                </div>
              </div>
              <div className="queue-meta">
                <span>{item.confidence}%</span>
                <em><Shield size={13} /> {item.risk_level}</em>
                <button title="Remove from queue" onClick={() => item.id && remove(item.id)}>
                  <X size={15} />
                </button>
                <button title="Kill process" onClick={() => item.id && terminate([item.id])}>
                  <Trash2 size={15} />
                </button>
              </div>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
