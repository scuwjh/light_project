import { ExperimentCard } from "./ExperimentCard";
import type { ExperimentResult } from "../types/ui-view-model";

const FRAMEWORKS: Array<ExperimentResult["framework"]> = ["mem0", "EverMemOS"];
const MODELS: Array<ExperimentResult["model"]> = ["gpt-4o-mini", "gpt-5-mini"];
const INGEST_MODES: Array<ExperimentResult["ingestMode"]> = ["user_only", "pair_slice"];

interface ResultGridProps {
  results: ExperimentResult[];
}

export function ResultGrid({ results }: ResultGridProps) {
  return (
    <section className="panel result-grid-panel">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Eight Units</p>
          <h2>Experiment Matrix</h2>
        </div>
        <p className="muted">按框架、模型、写入模式固定顺序排列，优先保证可对照性。</p>
      </div>
      <div className="framework-columns">
        {FRAMEWORKS.map((framework) => (
          <section key={framework} className="framework-column">
            <header className="framework-column__header">
              <h3>{framework}</h3>
            </header>
            {MODELS.map((model) => (
              <div key={`${framework}-${model}`} className="model-group">
                <div className="model-group__title">{model}</div>
                <div className="experiment-grid">
                  {INGEST_MODES.map((ingestMode) => {
                    const result = results.find((item) => {
                      return item.framework === framework && item.model === model && item.ingestMode === ingestMode;
                    });

                    if (result) {
                      return <ExperimentCard key={result.experimentUnitId} result={result} />;
                    }

                    return (
                      <article key={`${framework}-${model}-${ingestMode}`} className="experiment-card experiment-card--missing">
                        <header className="experiment-card__header">
                          <div>
                            <p className="eyebrow">{framework}</p>
                            <h3>{model}</h3>
                          </div>
                          <span className="status-pill status-pill--error">missing</span>
                        </header>
                        <p className="experiment-card__meta">{ingestMode}</p>
                        <p className="experiment-card__summary">该实验单元暂无结果，保留占位以维持对照路径。</p>
                      </article>
                    );
                  })}
                </div>
              </div>
            ))}
          </section>
        ))}
      </div>
    </section>
  );
}
