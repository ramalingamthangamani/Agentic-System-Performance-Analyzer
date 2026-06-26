import { ArrowDownUp, ChevronLeft, ChevronRight, Search, ShieldCheck, SlidersHorizontal, XCircle } from 'lucide-react';
import { useMemo, useState } from 'react';
import { setProcessPriority, terminateProcess } from '../lib/api';
import type { ProcessInfo } from '../types/monitor';

type SortKey = 'cpu_percent' | 'memory_mb' | 'disk_write_mb' | 'network_recv_mb' | 'gpu_percent' | 'name' | 'create_time';
type FilterKey = 'all' | 'protected' | 'user' | 'resource';

const PAGE_SIZE = 40;

interface ProcessTableProps {
  processes: ProcessInfo[];
  onActionComplete: (message: string) => void;
}

export function ProcessTable({ processes, onActionComplete }: ProcessTableProps) {
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('cpu_percent');
  const [filterKey, setFilterKey] = useState<FilterKey>('all');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<ProcessInfo | null>(null);
  const [busyPid, setBusyPid] = useState<number | null>(null);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return processes
      .filter((process) => {
        if (!normalized) return true;
        return [process.name, process.pid.toString(), process.exe, process.status, process.username]
          .filter(Boolean)
          .some((value) => value!.toLowerCase().includes(normalized));
      })
      .filter((process) => {
        if (filterKey === 'protected') return process.protected;
        if (filterKey === 'user') return !process.protected && Boolean(process.username);
        if (filterKey === 'resource') return process.cpu_percent >= 10 || process.memory_mb >= 500 || (process.gpu_percent ?? 0) >= 10;
        return true;
      })
      .sort((a, b) => {
        if (sortKey === 'name') return a.name.localeCompare(b.name);
        if (sortKey === 'create_time') return Date.parse(b.create_time ?? '0') - Date.parse(a.create_time ?? '0');
        return Number(b[sortKey]) - Number(a[sortKey]);
      });
  }, [processes, query, sortKey, filterKey]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const visible = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  const stopProcess = async (process: ProcessInfo) => {
    setBusyPid(process.pid);
    try {
      const result = await terminateProcess(process.pid);
      onActionComplete(`${process.name}: ${String(result.result ?? 'action completed')}`);
    } catch (error) {
      onActionComplete(error instanceof Error ? error.message : 'Process action failed');
    } finally {
      setBusyPid(null);
    }
  };

  const changePriority = async (process: ProcessInfo, priority: string) => {
    const ok = window.confirm(`Set ${process.name} (${process.pid}) priority to ${priority}?`);
    if (!ok) return;
    setBusyPid(process.pid);
    try {
      await setProcessPriority(process.pid, priority);
      onActionComplete(`${process.name}: priority updated`);
    } catch (error) {
      onActionComplete(error instanceof Error ? error.message : 'Priority action failed');
    } finally {
      setBusyPid(null);
    }
  };

  return (
    <section className="panel process-panel">
      <header className="panel-header process-tools">
        <div>
          <h2>Process Manager</h2>
          <span>{filtered.length} matching processes</span>
        </div>
        <label className="search-box">
          <Search size={16} />
          <input value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }} placeholder="Search name, PID, path" />
        </label>
        <label className="select-box">
          <ShieldCheck size={15} />
          <select value={filterKey} onChange={(event) => { setFilterKey(event.target.value as FilterKey); setPage(1); }}>
            <option value="all">All</option>
            <option value="protected">Protected</option>
            <option value="user">User apps</option>
            <option value="resource">Resource hogs</option>
          </select>
        </label>
        <label className="select-box">
          <ArrowDownUp size={15} />
          <select value={sortKey} onChange={(event) => setSortKey(event.target.value as SortKey)}>
            <option value="cpu_percent">CPU</option>
            <option value="memory_mb">Memory</option>
            <option value="disk_write_mb">Disk write</option>
            <option value="network_recv_mb">Network</option>
            <option value="gpu_percent">GPU</option>
            <option value="create_time">Start time</option>
            <option value="name">Name</option>
          </select>
        </label>
      </header>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>PID</th>
              <th>Status</th>
              <th>CPU</th>
              <th>Memory</th>
              <th>GPU</th>
              <th>Disk I/O</th>
              <th>Network I/O</th>
              <th>Started</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((process) => (
              <tr key={process.pid} onClick={() => setSelected(process)}>
                <td>
                  <strong>{process.name}</strong>
                  <span>{process.exe || process.command || 'Path unavailable'}</span>
                </td>
                <td>{process.pid}</td>
                <td>{process.status}</td>
                <td>{process.cpu_percent.toFixed(1)}%</td>
                <td>{process.memory_mb.toFixed(0)} MB</td>
                <td>{process.gpu_percent === null ? 'N/A' : `${process.gpu_percent.toFixed(1)}%`}</td>
                <td>{(process.disk_read_mb + process.disk_write_mb).toFixed(0)} MB</td>
                <td>{(process.network_sent_mb + process.network_recv_mb).toFixed(0)} MB</td>
                <td>{process.create_time ? new Date(process.create_time).toLocaleTimeString() : 'Unknown'}</td>
                <td>
                  <div className="row-actions">
                    <button title={process.protected ? 'Protected process' : 'Terminate process'} disabled={busyPid === process.pid || process.protected} onClick={(event) => { event.stopPropagation(); stopProcess(process); }}>
                      <XCircle size={16} />
                    </button>
                    <select
                      title="Change priority"
                      disabled={busyPid === process.pid}
                      onClick={(event) => event.stopPropagation()}
                      onChange={(event) => changePriority(process, event.target.value)}
                      defaultValue=""
                    >
                      <option value="" disabled>
                        Priority
                      </option>
                      <option value="below_normal">Below</option>
                      <option value="normal">Normal</option>
                      <option value="above_normal">Above</option>
                      <option value="high">High</option>
                    </select>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <footer className="pagination">
        <button title="Previous page" disabled={currentPage <= 1} onClick={() => setPage((value) => Math.max(1, value - 1))}>
          <ChevronLeft size={16} />
        </button>
        <span>Page {currentPage} of {pageCount}</span>
        <button title="Next page" disabled={currentPage >= pageCount} onClick={() => setPage((value) => Math.min(pageCount, value + 1))}>
          <ChevronRight size={16} />
        </button>
      </footer>
      {selected && (
        <aside className="drawer">
          <header>
            <div>
              <h3>{selected.name}</h3>
              <span>PID {selected.pid}</span>
            </div>
            <button title="Close details" onClick={() => setSelected(null)}>
              <XCircle size={18} />
            </button>
          </header>
          <dl>
            <dt>Executable</dt>
            <dd>{selected.exe || 'Unavailable'}</dd>
            <dt>Command</dt>
            <dd>{selected.command || 'Unavailable'}</dd>
            <dt>User</dt>
            <dd>{selected.username || 'Unknown'}</dd>
            <dt>Priority</dt>
            <dd>{selected.priority || 'Unknown'}</dd>
            <dt>Protection</dt>
            <dd>{selected.protected ? 'Protected by configured policy' : 'User-action eligible'}</dd>
          </dl>
          <SlidersHorizontal size={18} />
        </aside>
      )}
    </section>
  );
}
