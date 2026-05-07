import type { QueryRecord } from "../types/ui-view-model";

interface ContextPanelProps {
  query: QueryRecord;
  strategyLabel: string;
}

export function ContextPanel({ query, strategyLabel }: ContextPanelProps) {
  return (
    <section className="panel context-panel">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Recent Context</p>
          <h2>Recent Context</h2>
        </div>
        <div className="panel-badges">
          <span className={`role-chip role-chip--${query.queryRole}`}>{query.queryRole} turn</span>
          <span className="strategy-chip">{strategyLabel}</span>
        </div>
      </div>
      <div className="query-summary">
        <p className="muted">当前 Query</p>
        <p className="query-text">{query.queryText}</p>
      </div>
      <ol className="turn-list">
        {query.contextWindow.map((turn) => (
          <li
            key={`${query.queryId}-${turn.turnIndex}`}
            className={[
              "turn-row",
              `turn-row--${turn.role}`,
              turn.isQuery ? "turn-row--query" : "",
            ].join(" ")}
          >
            <div className="turn-meta">
              <span className={`role-chip role-chip--${turn.role}`}>{turn.role}</span>
              <span className="turn-index">T{turn.turnIndex}</span>
              {turn.isQuery ? <span className="query-flag">active query</span> : null}
            </div>
            <p>{turn.text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
