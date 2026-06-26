import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
import type { HistoryPoint } from '../types/monitor';

interface LiveChartProps {
  title: string;
  data: HistoryPoint[];
  series: Array<{ key: keyof HistoryPoint; name: string; color: string }>;
  mode?: 'area' | 'line';
}

export function LiveChart({ title, data, series, mode = 'area' }: LiveChartProps) {
  const chartData = data.map((item) => ({
    ...item,
    time: new Date(item.timestamp).toLocaleTimeString([], { minute: '2-digit', second: '2-digit' })
  }));

  return (
    <section className="panel chart-panel">
      <header className="panel-header">
        <h2>{title}</h2>
      </header>
      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height="100%">
          {mode === 'area' ? (
            <AreaChart data={chartData}>
              <defs>
                {series.map((item) => (
                  <linearGradient key={item.key.toString()} id={`${item.key.toString()}Gradient`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={item.color} stopOpacity={0.4} />
                    <stop offset="95%" stopColor={item.color} stopOpacity={0.02} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.18)" />
              <XAxis dataKey="time" minTickGap={28} tick={{ fill: '#8290a3', fontSize: 11 }} />
              <YAxis tick={{ fill: '#8290a3', fontSize: 11 }} width={36} />
              <Tooltip contentStyle={{ background: '#101826', border: '1px solid #263244', color: '#f8fafc' }} />
              {series.map((item) => (
                <Area
                  key={item.key.toString()}
                  type="monotone"
                  dataKey={item.key}
                  name={item.name}
                  stroke={item.color}
                  fill={`url(#${item.key.toString()}Gradient)`}
                  strokeWidth={2}
                  isAnimationActive={false}
                />
              ))}
            </AreaChart>
          ) : (
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.18)" />
              <XAxis dataKey="time" minTickGap={28} tick={{ fill: '#8290a3', fontSize: 11 }} />
              <YAxis tick={{ fill: '#8290a3', fontSize: 11 }} width={36} />
              <Tooltip contentStyle={{ background: '#101826', border: '1px solid #263244', color: '#f8fafc' }} />
              {series.map((item) => (
                <Line
                  key={item.key.toString()}
                  type="monotone"
                  dataKey={item.key}
                  name={item.name}
                  stroke={item.color}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  );
}
