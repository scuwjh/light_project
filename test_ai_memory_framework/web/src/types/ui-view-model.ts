export type TurnRole = "user" | "assistant";

export interface ExperimentItem {
  memoryId: string;
  content: string;
  score?: number;
  sourceTurnIndex?: number;
}

export interface ExperimentDebugPayload {
  requestPayload: unknown;
  rawResponse: unknown;
  timingMs: number;
  error?: string | null;
}

export type ExperimentStatus = "ok" | "empty" | "partial" | "error";

export interface ExperimentResult {
  experimentUnitId: string;
  framework: "mem0" | "EverMemOS";
  model: "gpt-4o-mini" | "gpt-5-mini";
  ingestMode: "user_only" | "pair_slice";
  status: ExperimentStatus;
  score?: number | null;
  summary: string;
  responseItems: ExperimentItem[];
  debug: ExperimentDebugPayload;
}

export interface StrategyResultSet {
  strategyId: string;
  strategyLabel: string;
  experimentResults: ExperimentResult[];
}

export interface ContextTurn {
  turnIndex: number;
  role: TurnRole;
  text: string;
  isQuery?: boolean;
}

export interface QueryRecord {
  queryId: string;
  queryText: string;
  queryRole: TurnRole;
  queryTurnIndex: number;
  contextWindow: ContextTurn[];
  strategies: StrategyResultSet[];
}

export interface ConversationRecord {
  conversationId: string;
  title: string;
  queryRecords: QueryRecord[];
}

export interface StrategyOption {
  strategyId: string;
  label: string;
}

export interface UiViewModel {
  datasetLabel: string;
  generatedAt: string;
  strategies: StrategyOption[];
  conversations: ConversationRecord[];
}

export interface LoadedViewModel {
  source: "generated" | "mock";
  state: "ready" | "missing" | "invalid";
  path: string;
  message?: string;
  viewModel: UiViewModel;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isTurnRole(value: unknown): value is TurnRole {
  return value === "user" || value === "assistant";
}

function isExperimentStatus(value: unknown): value is ExperimentStatus {
  return value === "ok" || value === "empty" || value === "partial" || value === "error";
}

export function isUiViewModel(value: unknown): value is UiViewModel {
  if (!isObject(value)) {
    return false;
  }

  if (typeof value.datasetLabel !== "string" || typeof value.generatedAt !== "string") {
    return false;
  }

  if (!Array.isArray(value.strategies) || !Array.isArray(value.conversations)) {
    return false;
  }

  return value.strategies.every((strategy) => {
    return isObject(strategy) && typeof strategy.strategyId === "string" && typeof strategy.label === "string";
  }) && value.conversations.every((conversation) => {
    return (
      isObject(conversation) &&
      typeof conversation.conversationId === "string" &&
      typeof conversation.title === "string" &&
      Array.isArray(conversation.queryRecords) &&
      conversation.queryRecords.every((query) => {
        return (
          isObject(query) &&
          typeof query.queryId === "string" &&
          typeof query.queryText === "string" &&
          typeof query.queryTurnIndex === "number" &&
          isTurnRole(query.queryRole) &&
          Array.isArray(query.contextWindow) &&
          Array.isArray(query.strategies) &&
          query.contextWindow.every((turn) => {
            return (
              isObject(turn) &&
              typeof turn.turnIndex === "number" &&
              typeof turn.text === "string" &&
              isTurnRole(turn.role)
            );
          }) &&
          query.strategies.every((strategy) => {
            return (
              isObject(strategy) &&
              typeof strategy.strategyId === "string" &&
              typeof strategy.strategyLabel === "string" &&
              Array.isArray(strategy.experimentResults) &&
              strategy.experimentResults.every((result) => {
                return (
                  isObject(result) &&
                  typeof result.experimentUnitId === "string" &&
                  typeof result.framework === "string" &&
                  typeof result.model === "string" &&
                  typeof result.ingestMode === "string" &&
                  isExperimentStatus(result.status) &&
                  typeof result.summary === "string" &&
                  Array.isArray(result.responseItems) &&
                  isObject(result.debug) &&
                  typeof result.debug.timingMs === "number"
                );
              })
            );
          })
        );
      })
    );
  });
}
