import type { ConversationRecord, StrategyOption, TurnRole } from "../types/ui-view-model";

interface ControlBarProps {
  conversations: ConversationRecord[];
  selectedConversationId: string;
  selectedQueryId: string;
  selectedStrategyId: string;
  roleFilter: TurnRole | "all";
  strategies: StrategyOption[];
  onConversationChange: (conversationId: string) => void;
  onQueryChange: (queryId: string) => void;
  onStrategyChange: (strategyId: string) => void;
  onRoleFilterChange: (role: TurnRole | "all") => void;
}

export function ControlBar(props: ControlBarProps) {
  const activeConversation = props.conversations.find(
    (conversation) => conversation.conversationId === props.selectedConversationId,
  );
  const availableQueries = activeConversation?.queryRecords.filter((query) => {
    return props.roleFilter === "all" ? true : query.queryRole === props.roleFilter;
  }) ?? [];

  return (
    <section className="panel control-bar" aria-label="Comparison controls">
      <div className="control-copy">
        <p className="eyebrow">Memory Eval</p>
        <h1>Memory Comparison Workbench</h1>
        <p className="muted">围绕同一条 query，对照 8 个实验单元在不同 retrieval strategy 下的表现。</p>
      </div>
      <div className="control-fields">
        <label>
          <span>Conversation</span>
          <select
            aria-label="Conversation"
            value={props.selectedConversationId}
            onChange={(event) => props.onConversationChange(event.target.value)}
          >
            {props.conversations.map((conversation) => (
              <option key={conversation.conversationId} value={conversation.conversationId}>
                {conversation.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Role</span>
          <select aria-label="Role" value={props.roleFilter} onChange={(event) => props.onRoleFilterChange(event.target.value as TurnRole | "all")}>
            <option value="all">All turns</option>
            <option value="user">User turn</option>
            <option value="assistant">Assistant turn</option>
          </select>
        </label>
        <label>
          <span>Query</span>
          <select aria-label="Query" value={props.selectedQueryId} onChange={(event) => props.onQueryChange(event.target.value)}>
            {availableQueries.map((query) => (
              <option key={query.queryId} value={query.queryId}>
                {query.queryRole.toUpperCase()} · {query.queryText}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Strategy</span>
          <select
            aria-label="Strategy"
            value={props.selectedStrategyId}
            onChange={(event) => props.onStrategyChange(event.target.value)}
          >
            {props.strategies.map((strategy) => (
              <option key={strategy.strategyId} value={strategy.strategyId}>
                {strategy.label}
              </option>
            ))}
          </select>
        </label>
      </div>
    </section>
  );
}
