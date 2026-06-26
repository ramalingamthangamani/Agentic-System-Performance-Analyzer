import type { AIChatResponse, CleanupQueueItem, HistoryPoint, ProcessInfo, Snapshot } from '../types/monitor';

export const API_BASE = 'http://127.0.0.1:8000';

export async function fetchSnapshot(): Promise<Snapshot> {
  return fetchJson('/api/snapshot');
}

export async function fetchHistory(): Promise<HistoryPoint[]> {
  return fetchJson('/api/history?limit=360');
}

export async function terminateProcess(pid: number): Promise<Record<string, unknown>> {
  return fetchJson('/api/processes/terminate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pid, confirm: true })
  });
}

export async function setProcessPriority(pid: number, priority: string): Promise<Record<string, unknown>> {
  return fetchJson('/api/processes/priority', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pid, priority, confirm: true })
  });
}

export async function fetchProcesses(): Promise<ProcessInfo[]> {
  return fetchJson('/api/processes');
}

export async function fetchAIStatus(): Promise<{ configured: boolean; model: string; provider?: string }> {
  return fetchJson('/api/ai/status');
}

export async function sendAIChat(message: string): Promise<AIChatResponse> {
  return fetchJson('/api/ai/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message })
  });
}

export async function buildCleanupQueue(): Promise<CleanupQueueItem[]> {
  return fetchJson('/api/cleanup-queue/build', { method: 'POST' });
}

export async function fetchCleanupQueue(): Promise<CleanupQueueItem[]> {
  return fetchJson('/api/cleanup-queue');
}

export async function removeCleanupItems(itemIds: number[]): Promise<CleanupQueueItem[]> {
  return fetchJson('/api/cleanup-queue/remove', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_ids: itemIds, confirm: true })
  });
}

export async function terminateCleanupItems(itemIds: number[]): Promise<{ results: Array<Record<string, unknown>>; cleanup_queue: CleanupQueueItem[] }> {
  return fetchJson('/api/cleanup-queue/terminate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_ids: itemIds, confirm: true })
  });
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, init);
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || response.statusText);
  }
  return response.json() as Promise<T>;
}
