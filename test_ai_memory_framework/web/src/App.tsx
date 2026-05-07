import { startTransition, useDeferredValue, useEffect, useState } from "react";

import { ControlBar } from "./components/ControlBar";
import { ContextPanel } from "./components/ContextPanel";
import { ResultGrid } from "./components/ResultGrid";
import { loadViewModel } from "./data/loadViewModel";
import type { LoadedViewModel, QueryRecord, StrategyResultSet, TurnRole } from "./types/ui-view-model";

function getAvailableStrategies(query: QueryRecord, fallbackStrategies: LoadedViewModel["viewModel"]["strategies"]) {
  return fallbackStrategies.filter((strategy) => {
    return query.strategies.some((item) => item.strategyId === strategy.strategyId);
  });
}

function getStrategySet(query: QueryRecord, strategyId: string): StrategyResultSet {
  return query.strategies.find((strategy) => strategy.strategyId === strategyId) ?? query.strategies[0];
}

interface AppProps {
  loadViewModelFn?: typeof loadViewModel;
}

export function App({ loadViewModelFn = loadViewModel }: AppProps) {
  const [loadResult, setLoadResult] = useState<LoadedViewModel | null>(null);
  const [selectedConversationId, setSelectedConversationId] = useState("");
  const [selectedQueryId, setSelectedQueryId] = useState("");
  const [selectedStrategyId, setSelectedStrategyId] = useState("");
  const [roleFilter, setRoleFilter] = useState<TurnRole | "all">("all");

  useEffect(() => {
    let cancelled = false;

    loadViewModelFn().then((result) => {
      if (cancelled) {
        return;
      }

      setLoadResult(result);
      const initialConversation = result.viewModel.conversations[0];
      const initialQuery = initialConversation.queryRecords[0];
      const initialStrategy = initialQuery.strategies[0];

      startTransition(() => {
        setSelectedConversationId(initialConversation.conversationId);
        setSelectedQueryId(initialQuery.queryId);
        setSelectedStrategyId(initialStrategy.strategyId);
      });
    });

    return () => {
      cancelled = true;
    };
  }, [loadViewModelFn]);

  const viewModel = loadResult?.viewModel;
  const activeConversation = viewModel?.conversations.find(
    (conversation) => conversation.conversationId === selectedConversationId,
  ) ?? viewModel?.conversations[0];
  const visibleQueries = activeConversation?.queryRecords.filter((query) => {
    return roleFilter === "all" ? true : query.queryRole === roleFilter;
  }) ?? [];
  const deferredQueryId = useDeferredValue(selectedQueryId);
  const activeQuery = visibleQueries.find((query) => query.queryId === deferredQueryId) ?? visibleQueries[0] ?? activeConversation?.queryRecords[0];
  const availableStrategies = activeQuery && viewModel ? getAvailableStrategies(activeQuery, viewModel.strategies) : [];
  const activeStrategyId = availableStrategies.some((strategy) => strategy.strategyId === selectedStrategyId)
    ? selectedStrategyId
    : availableStrategies[0]?.strategyId;
  const activeStrategy = activeQuery && activeStrategyId ? getStrategySet(activeQuery, activeStrategyId) : null;

  useEffect(() => {
    if (!activeConversation || !activeQuery) {
      return;
    }

    if (!visibleQueries.some((query) => query.queryId === selectedQueryId) && visibleQueries[0]) {
      startTransition(() => {
        setSelectedQueryId(visibleQueries[0].queryId);
      });
    }

    if (!availableStrategies.some((strategy) => strategy.strategyId === selectedStrategyId) && availableStrategies[0]) {
      startTransition(() => {
        setSelectedStrategyId(availableStrategies[0].strategyId);
      });
    }
  }, [activeConversation, activeQuery, availableStrategies, selectedQueryId, selectedStrategyId, visibleQueries]);

  if (!loadResult) {
    return (
      <main className="app-shell">
        <section className="panel loading-panel">
          <p className="eyebrow">Loading</p>
          <h1>Preparing comparison workbench</h1>
          <p className="muted">正在读取 `ui_view_model.json` 或回退到 mock 数据。</p>
        </section>
      </main>
    );
  }

  if (!viewModel || !activeConversation || !activeQuery || !activeStrategy) {
    return null;
  }

  return (
    <main className="app-shell">
      <header className="app-header">
        <p className="dataset-pill">{viewModel.datasetLabel}</p>
        <p className="muted">Generated at {viewModel.generatedAt}</p>
      </header>
      {loadResult.state !== "ready" ? (
        <aside className={`notice-banner notice-banner--${loadResult.state}`}>
          <strong>{loadResult.source === "mock" ? "Mock mode" : "Generated mode"}</strong>
          <span>{loadResult.message}</span>
        </aside>
      ) : null}
      <ControlBar
        conversations={viewModel.conversations}
        selectedConversationId={activeConversation.conversationId}
        selectedQueryId={activeQuery.queryId}
        selectedStrategyId={activeStrategy.strategyId}
        roleFilter={roleFilter}
        strategies={availableStrategies}
        onConversationChange={(conversationId) => {
          startTransition(() => {
            setSelectedConversationId(conversationId);
          });
        }}
        onQueryChange={(queryId) => {
          startTransition(() => {
            setSelectedQueryId(queryId);
          });
        }}
        onStrategyChange={(strategyId) => {
          startTransition(() => {
            setSelectedStrategyId(strategyId);
          });
        }}
        onRoleFilterChange={(nextRole) => {
          startTransition(() => {
            setRoleFilter(nextRole);
          });
        }}
      />
      <section className="content-grid">
        {activeQuery && activeStrategy ? (
          <>
            <ContextPanel query={activeQuery} strategyLabel={activeStrategy.strategyLabel} />
            <ResultGrid results={activeStrategy.experimentResults} />
          </>
        ) : null}
      </section>
    </main>
  );
}
