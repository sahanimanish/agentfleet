export interface PlatformConfig {
  app: {
    name: string;
    assistant_name: string;
    host: string;
    port: number;
    artifact_cleanup_interval_minutes: number;
    artifact_retention_days: number;
  };
  llm: {
    provider: string;
    model: string;
    available_models: string[];
    api_key_configured: boolean;
    thinking: {
      include_thoughts: boolean;
      level: string;
      budget: number | null;
    };
    worker: {
      model: string;
      thinking_level: string;
      thinking_budget: number | null;
    };
  };
  budgets: {
    max_agents: number;
    max_depth: number;
    max_tokens_per_run: number;
    max_cost_per_run_usd: number;
    max_tool_calls_per_turn: number;
  };
  features: {
    clarify: { enabled: boolean };
    compaction: { enabled: boolean; max_history_events: number; keep_recent_events: number };
    swarm: { enabled: boolean; max_parallel_agents: number };
    workflow: { enabled: boolean; max_parallel_agents: number };
    expert: { enabled: boolean };
    goal: { enabled: boolean; max_rounds: number; require_approval: boolean };
    hitl: { enabled: boolean; sensitive_tools: string[] };
    scheduler: { enabled: boolean; timezone: string; min_interval_minutes: number };
  };
}

export interface DirectiveItem {
  command?: string;
  name: string;
  category?: string;
  description: string;
}

export interface StepItem {
  id: string;
  title?: string;
  kind?: 'tool' | 'thought' | 'agent' | 'error';
  author?: string;
  parent_agent?: string;
  status?: string;
  duration_sec?: number | null;
  thought?: string;
  tool_name?: string;
  detail?: string;
  model?: string;
  args?: Record<string, unknown>;
  output?: string;
  started_at?: string;
}

export interface ArtifactMeta {
  path: string;
  filename?: string;
  category?: string;
  size_bytes?: number;
  latest_version?: number;
  updated_at?: string;
  serve_url?: string;
}

export interface InlineWidget {
  title?: string;
  html: string;
  path?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  steps?: StepItem[];
  thoughts?: string;
  agentStreams?: Record<string, { text: string; sawPartial: boolean }>;
  widgets?: InlineWidget[];
  artifacts?: ArtifactMeta[];
  error?: string;
  streaming?: boolean;
  banners?: InteractiveBanner[];
}

export type InteractiveBanner =
  | { kind: 'hitl'; id: string; reason: string; resolved?: 'approved' | 'denied' }
  | { kind: 'clarify'; id: string; question: string; resolved?: string }
  | { kind: 'limit'; id: string; message: string; resolved?: 'continue' | 'stop' }
  | { kind: 'goal_plan'; id: string; objective: string; resolved?: 'approved' | 'cancelled' };

export interface SessionSummary {
  session_id: string;
  title?: string;
  message_count?: number;
  turn_count?: number;
  updated_at?: string;
  created_at?: string;
  total_tokens?: number;
  tokens?: Record<string, unknown>;
}

export interface AgentItem {
  name: string;
  description: string;
  model: string;
  enabled: boolean;
  tools: string[];
  instruction?: string;
  mcp_servers?: string[];
}

export interface SkillItem {
  name: string;
  description: string;
  enabled: boolean;
  instructions?: string;
  files?: string[];
}

export interface McpServer {
  name: string;
  transport: string;
  command?: string;
  args?: string[];
  url?: string;
  enabled: boolean;
  env?: Record<string, string>;
}

export interface WorkflowTemplate {
  name: string;
  description?: string;
  mode: string;
  prompt_template: string;
  inputs?: string[];
}

export interface ScheduleItem {
  id: string;
  name: string;
  prompt: string;
  cadence: string;
  enabled: boolean;
  last_run?: string | null;
  next_run?: string | null;
  last_status?: string | null;
}

export interface ArtifactPreview {
  kind: 'pdf' | 'image' | 'html' | 'markdown' | 'text';
  path: string;
  url: string;
  html?: string;
  raw?: string;
  page_count?: number;
  meta?: ArtifactMeta;
  versions?: Array<{ version: number; created_at?: string; size_bytes?: number; note?: string }>;
  activity?: Array<{ action?: string; timestamp?: string; detail?: string; version?: number }>;
}
