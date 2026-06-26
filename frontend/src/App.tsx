import { Activity, Cpu, Gauge, HardDrive, MemoryStick, Network, Server, Thermometer } from 'lucide-react';
import { useEffect, useState } from 'react';
import { AIAssistantPanel } from './components/AIAssistantPanel';
import { CleanupQueuePanel } from './components/CleanupQueuePanel';
import { InsightsPanel } from './components/InsightsPanel';
import { LiveChart } from './components/LiveChart';
import { MetricCard } from './components/MetricCard';
import { ProcessTable } from './components/ProcessTable';
import { useMonitorSocket } from './hooks/useMonitorSocket';
import { fetchCleanupQueue } from './lib/api';
import type { CleanupQueueItem } from './types/monitor';

function tone(value: number) {
  if (value >= 90) return 'bad';
  if (value >= 75) return 'warn';
  return 'good';
}

function formatUptime(seconds: number) {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${days}d ${hours}h ${minutes}m`;
}

export function App() {
  const { snapshot, history, status } = useMonitorSocket();
  const [notice, setNotice] = useState('');
  const [cleanupQueue, setCleanupQueue] = useState<CleanupQueueItem[]>([]);

  useEffect(() => {
    fetchCleanupQueue().then(setCleanupQueue).catch(() => undefined);
  }, []);

  if (!snapshot) {
    return (
      <main className="loading">
        <Gauge size={36} />
        <span>Connecting to local monitor</span>
      </main>
    );
  }

  const metric = snapshot.metrics;
  const primaryDisk = metric.disks[0];
  const primaryGpu = metric.gpus[0];
  const gpuUsage = primaryGpu?.utilization ?? 0;

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <h1>AI AGENT</h1>
          <p>{snapshot.system.hostname} - {snapshot.system.os} - {snapshot.system.cpu_cores_logical} logical cores</p>
        </div>
        <div className={`connection ${status}`}>
          <span />
          {status}
        </div>
      </header>

      {notice && (
        <button className="notice" onClick={() => setNotice('')}>
          {notice}
        </button>
      )}

      <section className="metrics-grid">
        <MetricCard label="CPU" value={`${metric.cpu_percent.toFixed(1)}%`} detail={`${metric.cpu_per_core.length} cores${metric.cpu_frequency_mhz ? ` - ${metric.cpu_frequency_mhz.toFixed(0)} MHz` : ''}${metric.cpu_temperature_c ? ` - ${metric.cpu_temperature_c}C` : ''}`} icon={Cpu} tone={tone(metric.cpu_percent)} />
        <MetricCard label="RAM" value={`${metric.memory_percent.toFixed(1)}%`} detail={`${metric.memory_used_gb.toFixed(1)} used - ${metric.memory_available_gb.toFixed(1)} available - swap ${metric.swap_percent.toFixed(1)}%`} icon={MemoryStick} tone={tone(metric.memory_percent)} />
        <MetricCard label="Disk" value={`${(primaryDisk?.percent ?? 0).toFixed(1)}%`} detail={primaryDisk ? `${primaryDisk.free_gb.toFixed(1)} GB free` : 'No disk data'} icon={HardDrive} tone={tone(primaryDisk?.percent ?? 0)} />
        <MetricCard label="GPU" value={primaryGpu ? `${gpuUsage.toFixed(1)}%` : 'N/A'} detail={primaryGpu ? `${primaryGpu.name}${primaryGpu.memory_total_mb ? ` - ${primaryGpu.memory_used_mb?.toFixed(0)} / ${primaryGpu.memory_total_mb.toFixed(0)} MB VRAM` : ''}${primaryGpu.temperature_c ? ` - ${primaryGpu.temperature_c}C` : ''}` : 'No GPU provider detected'} icon={Thermometer} tone={tone(gpuUsage)} />
        <MetricCard label="Network" value={`${metric.network.download_mb_s.toFixed(2)} MB/s`} detail={`${metric.network.upload_mb_s.toFixed(2)} MB/s upload - ${metric.active_connections} active connections`} icon={Network} tone="neutral" />
        <MetricCard label="Uptime" value={formatUptime(metric.uptime_seconds)} detail={snapshot.system.cpu_brand || snapshot.system.processor || snapshot.system.architecture} icon={Server} tone="neutral" />
      </section>

      <section className="charts-grid">
        <LiveChart title="CPU & RAM" data={history} series={[
          { key: 'cpu_percent', name: 'CPU %', color: '#22c55e' },
          { key: 'memory_percent', name: 'RAM %', color: '#38bdf8' }
        ]} />
        <LiveChart title="Disk Activity" data={history} mode="line" series={[
          { key: 'disk_read_mb_s', name: 'Read MB/s', color: '#f59e0b' },
          { key: 'disk_write_mb_s', name: 'Write MB/s', color: '#ef4444' }
        ]} />
        <LiveChart title="Network Activity" data={history} mode="line" series={[
          { key: 'net_download_mb_s', name: 'Down MB/s', color: '#06b6d4' },
          { key: 'net_upload_mb_s', name: 'Up MB/s', color: '#a855f7' }
        ]} />
        <LiveChart title="GPU & Disk Saturation" data={history} series={[
          { key: 'gpu_percent', name: 'GPU %', color: '#e879f9' },
          { key: 'disk_percent', name: 'Disk %', color: '#fb7185' }
        ]} />
      </section>

      <section className="lower-grid">
        <InsightsPanel health={snapshot.health} />
        <section className="panel alerts-panel">
          <header className="panel-header">
            <div>
              <h2>Alerts & Events</h2>
              <span>Threshold violations and local action history</span>
            </div>
            <Activity size={20} />
          </header>
          <div className="event-list">
            {snapshot.health.alerts.length === 0 ? (
              <p className="empty">No active threshold alerts.</p>
            ) : (
              snapshot.health.alerts.map((alert, index) => (
                <article className={`event ${alert.severity}`} key={`${alert.category}-${index}`}>
                  <strong>{alert.category}</strong>
                  <p>{alert.message}</p>
                  <time>{new Date(alert.timestamp).toLocaleTimeString()}</time>
                </article>
              ))
            )}
          </div>
        </section>
      </section>

      <section className="ai-grid">
        <AIAssistantPanel onQueueUpdate={setCleanupQueue} onNotice={setNotice} />
        <CleanupQueuePanel queue={cleanupQueue} onQueueUpdate={setCleanupQueue} onNotice={setNotice} />
      </section>

      <ProcessTable processes={snapshot.processes} onActionComplete={setNotice} />
    </main>
  );
}
