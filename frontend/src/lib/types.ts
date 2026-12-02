export type WorkspaceRole = "viewer" | "editor" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface Workspace {
  id: string;
  slug: string;
  name: string;
  description: string;
  is_demo: boolean;
  role: WorkspaceRole;
}

export interface DocumentItem {
  id: string;
  title: string;
  filename: string;
  min_role: WorkspaceRole;
  char_count: number;
  chunk_count: number;
  status: string;
  created_at: string;
}

export interface Citation {
  label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface ApprovalRequest {
  id: string;
  tool_name: string;
  action_summary: string;
  payload: Record<string, unknown>;
  status: "pending" | "approved" | "rejected" | "executed" | "failed";
  decision_note?: string;
  execution_result?: Record<string, unknown>;
  requested_by_email?: string;
  created_at?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  agent_trace: Array<Record<string, unknown>>;
  guardrail_status?: string;
  latency_ms?: number;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface EvaluationRun {
  id: string;
  dataset_size: number;
  recall_at_5: number;
  mrr_at_5: number;
  citation_rate: number;
  abstention_accuracy: number;
  injection_block_rate: number;
  avg_latency_ms: number;
  details: Array<Record<string, unknown>>;
  created_at: string;
}

export interface AnalyticsOverview {
  usage: {
    total_queries: number;
    total_prompt_tokens: number;
    total_completion_tokens: number;
    avg_latency_ms: number;
    p95_latency_ms: number;
    blocked_queries: number;
  };
  corpus: {
    total_documents: number;
    total_chunks: number;
  };
  workflows: {
    pending_approvals: number;
    executed_workflows: number;
    rejected_workflows: number;
  };
  latest_evaluation: EvaluationRun | null;
  recent_audit_logs: Array<{
    action: string;
    resource_type: string;
    resource_id: string;
    created_at: string;
  }>;
}
