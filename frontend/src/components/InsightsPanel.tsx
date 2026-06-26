import { AlertTriangle, Brain, CheckCircle2, ShieldAlert } from 'lucide-react';
import type { HealthReport } from '../types/monitor';

interface InsightsPanelProps {
  health: HealthReport;
}

export function InsightsPanel({ health }: InsightsPanelProps) {
  return (
    <section className="panel insights-panel">
      <header className="panel-header">
        <div>
          <h2>AI Insights</h2>
          <span>{health.summary}</span>
        </div>
        <div className={`score ${health.score < 55 ? 'bad' : health.score < 80 ? 'warn' : 'good'}`}>
          <Brain size={18} />
          {health.score}
        </div>
      </header>
      <div className="insight-list">
        {health.insights.map((insight, index) => (
          <article className={`insight ${insight.severity}`} key={`${insight.title}-${index}`}>
            {insight.severity === 'critical' ? <ShieldAlert size={19} /> : insight.severity === 'warning' ? <AlertTriangle size={19} /> : <CheckCircle2 size={19} />}
            <div>
              <strong>{insight.title}</strong>
              <p>{insight.message}</p>
              <span>{insight.recommendation}</span>
              {insight.estimated_recovery && <em>Potential recovery: {insight.estimated_recovery}</em>}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
