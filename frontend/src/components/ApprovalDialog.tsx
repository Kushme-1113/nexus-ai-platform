"use client";

import { useEffect, useRef, useState } from "react";
import type { ApprovalRequest } from "@/lib/types";

interface ApprovalDialogProps {
  approval: ApprovalRequest | null;
  canDecide: boolean;
  onClose: () => void;
  onDecision: (approvalId: string, decision: "approved" | "rejected", note: string) => Promise<void>;
}

export function ApprovalDialog({ approval, canDecide, onClose, onDecision }: ApprovalDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (approval && !dlg.open) {
      setNote("");
      dlg.showModal();
    } else if (!approval && dlg.open) {
      dlg.close();
    }
  }, [approval]);

  const handleDecision = async (decision: "approved" | "rejected") => {
    if (!approval) return;
    setSubmitting(true);
    try {
      await onDecision(approval.id, decision, note);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="approval-dialog-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(92dvw,36rem)] rounded-xl border border-slate-200 bg-white p-6 text-slate-900 shadow-2xl"
    >
      {approval && (
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <span className="inline-block rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
                Human-in-the-Loop Gate
              </span>
              <h1 id="approval-dialog-title" className="mt-2 text-lg font-bold text-slate-900">
                Confirm External Workflow Action
              </h1>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-md px-2.5 py-1 text-sm font-medium text-slate-600 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-blue-700"
            >
              Close
            </button>
          </div>

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
            <p className="font-semibold text-slate-800">Tool: {approval.tool_name}</p>
            <p className="mt-1 text-slate-600">{approval.action_summary}</p>
            <pre className="mt-2 max-h-40 overflow-auto rounded bg-slate-900 p-2.5 text-xs text-slate-100">
              {JSON.stringify(approval.payload, null, 2)}
            </pre>
          </div>

          <div>
            <label htmlFor="approval-note" className="block text-sm font-medium text-slate-700">
              Audit decision note (optional)
            </label>
            <input
              id="approval-note"
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g., Verified SEV1 escalation against runbook"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-blue-700"
            />
          </div>

          {!canDecide ? (
            <p className="rounded-md bg-rose-50 p-2.5 text-xs font-medium text-rose-700">
              Viewer role cannot approve or reject external actions. Switch to Editor or Admin.
            </p>
          ) : null}

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button
              type="button"
              autoFocus
              disabled={submitting}
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            {canDecide && (
              <>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleDecision("rejected")}
                  className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  Reject
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleDecision("approved")}
                  className="rounded-lg bg-blue-900 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
                >
                  {submitting ? "Executing..." : "Approve & Execute"}
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </dialog>
  );
}
