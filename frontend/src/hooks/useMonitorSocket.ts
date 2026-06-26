import { useEffect, useState } from 'react';
import type { HistoryPoint, Snapshot } from '../types/monitor';
import { API_BASE, fetchHistory, fetchSnapshot } from '../lib/api';

export function useMonitorSocket() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [status, setStatus] = useState<'connecting' | 'online' | 'offline'>('connecting');

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: number | undefined;

    fetchSnapshot().then(setSnapshot).catch(() => undefined);
    fetchHistory().then(setHistory).catch(() => undefined);

    const connect = () => {
      setStatus('connecting');
      const wsBase = API_BASE.replace(/^http/, 'ws');
      socket = new WebSocket(`${wsBase}/ws/metrics`);

      socket.onopen = () => setStatus('online');
      socket.onmessage = (event) => {
        const next = JSON.parse(event.data) as Snapshot;
        setSnapshot(next);
        setHistory((current) => {
          const point: HistoryPoint = {
            timestamp: next.metrics.timestamp,
            cpu_percent: next.metrics.cpu_percent,
            memory_percent: next.metrics.memory_percent,
            disk_percent: Math.max(0, ...next.metrics.disks.map((disk) => disk.percent)),
            disk_read_mb_s: next.metrics.disk_io.read_mb_s,
            disk_write_mb_s: next.metrics.disk_io.write_mb_s,
            net_upload_mb_s: next.metrics.network.upload_mb_s,
            net_download_mb_s: next.metrics.network.download_mb_s,
            gpu_percent: next.metrics.gpus.length ? next.metrics.gpus[0].utilization : null
          };
          return [...current.slice(-240), point];
        });
      };
      socket.onclose = () => {
        setStatus('offline');
        retry = window.setTimeout(connect, 2500);
      };
      socket.onerror = () => socket?.close();
    };

    connect();
    return () => {
      if (retry) window.clearTimeout(retry);
      socket?.close();
    };
  }, []);

  return { snapshot, history, status };
}
