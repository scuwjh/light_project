interface DebugDrawerProps {
  requestPayload: unknown;
  rawResponse: unknown;
  timingMs: number;
  error?: string | null;
}

export function DebugDrawer({ requestPayload, rawResponse, timingMs, error }: DebugDrawerProps) {
  return (
    <details className="debug-drawer">
      <summary>Debug payload</summary>
      <dl className="debug-grid">
        <div>
          <dt>Timing</dt>
          <dd>{timingMs} ms</dd>
        </div>
        <div>
          <dt>Error</dt>
          <dd>{error ?? "None"}</dd>
        </div>
      </dl>
      <div className="debug-block">
        <h4>Request payload</h4>
        <pre>{JSON.stringify(requestPayload, null, 2)}</pre>
      </div>
      <div className="debug-block">
        <h4>Raw response</h4>
        <pre>{JSON.stringify(rawResponse, null, 2)}</pre>
      </div>
    </details>
  );
}
