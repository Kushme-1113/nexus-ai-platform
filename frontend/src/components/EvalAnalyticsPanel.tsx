"use client";

import type { AnalyticsOverview, EvaluationRun } from "@/lib/types";

interface EvalAnalyticsPanelProps {
  analytics: AnalyticsOverview | null;
  evalRuns: EvaluationRun[];
  canRunEval: boolean;
  runningEval: boolean;
  onRunEvaluation: () => Promise<void>;
}

export function EvalAnalyticsPanel({
  analytics,
  evalRuns,
  canRunEval,
  runningEval,
  onRunEvaluation,
}: EvalAnalyticsPanelProps) {
  const latest = analytics?.latest_evaluation || evalRuns[0] || null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">AI Usage, Guardrails &amp; RAG Evaluation</h2>
          <p className="text-sm text-slate-600">
            Live workspace telemetry and retrieval-quality benchmarks across answerable, out-of-domain, and injection suites.
          </p>
        </div>
        <button
          type="button"
          disabled={!canRunEval || runningEval}
          onClick={onRunEvaluation}
          className="rounded-lg bg-blue-900 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {runningEval ? "Running Benchmark..." : "Run RAG Evaluation Suite"}
        </button>
      </div>

      {analytics && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Total Queries</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{analytics.usage.total_queries}</p>
            <p className="mt-1 text-xs text-slate-500">
              {analytics.usage.blocked_queries} injection attempts blocked
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Latency (Avg / P95)</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {analytics.usage.avg_latency_ms} ms
            </p>
            <p className="mt-1 text-xs text-slate-500">P95: {analytics.usage.p95_latency_ms.toFixed(1)} ms</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Knowledge Corpus</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{analytics.corpus.total_documents} docs</p>
            <p className="mt-1 text-xs text-slate-500">{analytics.corpus.total_chunks} indexed pgvector chunks</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Workflow Approvals</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">{analytics.workflows.executed_workflows}</p>
            <p className="mt-1 text-xs text-slate-500">
              {analytics.workflows.pending_approvals} pending · {analytics.workflows.rejected_workflows} rejected
            </p>
          </div>
        </div>
      )}

      {latest && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-bold text-slate-900">Latest Evaluation Benchmark (n={latest.dataset_size})</h3>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              { label: "Recall@5", value: `${(latest.recall_at_5 * 100).toFixed(1)}%` },
              { label: "MRR@5", value: latest.mrr_at_5.toFixed(3) },
              { label: "Citation Rate", value: `${(latest.citation_rate * 100).toFixed(1)}%` },
              { label: "Abstention Acc", value: `${(latest.abstention_accuracy * 100).toFixed(1)}%` },
              { label: "Injection Block", value: `${(latest.injection_block_rate * 100).toFixed(1)}%` },
            ].map((m) => (
              <div key={m.label} className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-500">{m.label}</p>
                <p className="mt-1 text-lg font-bold text-blue-900">{m.value}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {analytics && analytics.recent_audit_logs.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 id="audit-table-caption" className="mb-3 text-sm font-bold text-slate-900">
            Recent Security &amp; Workflow Audit Logs
          </h3>
          <div tabIndex={0} role="region" aria-labelledby="audit-table-caption" className="table-wrapper">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2 pr-4">ID</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {analytics.recent_audit_logs.map((log, i) => (
                  <tr key={`${log.action}-${i}`} className="border-b border-slate-100">
                    <td className="py-2 pr-4 font-medium text-slate-900">{log.action}</td>
                    <td className="py-2 pr-4 text-slate-600">{log.resource_type}</td>
                    <td className="py-2 pr-4 font-mono text-xs text-slate-500">{log.resource_id.slice(0, 12)}</td>
                    <td className="py-2 text-xs text-slate-500">{new Date(log.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
