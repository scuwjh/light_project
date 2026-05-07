import { DebugDrawer } from "./DebugDrawer";
import type { ExperimentResult } from "../types/ui-view-model";

interface ExperimentCardProps {
  result: ExperimentResult;
}

export function ExperimentCard({ result }: ExperimentCardProps) {
  return (
    <article className={`experiment-card experiment-card--${result.status}`}>
      <header className="experiment-card__header">
        <div>
          <p className="eyebrow">{result.framework}</p>
          <h3>{result.model}</h3>
        </div>
        <span className={`status-pill status-pill--${result.status}`}>{result.status}</span>
      </header>
      <p className="experiment-card__meta">{result.ingestMode}</p>
      <p className="experiment-card__summary">{result.summary}</p>
      <div className="experiment-card__score">
        <span>Score</span>
        <strong>{result.score == null ? "n/a" : result.score.toFixed(2)}</strong>
      </div>
      <ul className="result-list">
        {result.responseItems.length === 0 ? (
          <li className="result-list__empty">No recall items</li>
        ) : (
          result.responseItems.slice(0, 3).map((item) => (
            <li key={item.memoryId}>
              <span>{item.content}</span>
              <small>{item.score == null ? "n/a" : item.score.toFixed(2)}</small>
            </li>
          ))
        )}
      </ul>
      <DebugDrawer
        requestPayload={result.debug.requestPayload}
        rawResponse={result.debug.rawResponse}
        timingMs={result.debug.timingMs}
        error={result.debug.error}
      />
    </article>
  );
}
