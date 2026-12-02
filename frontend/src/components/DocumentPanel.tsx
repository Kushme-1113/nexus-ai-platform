"use client";

import { useState } from "react";
import type { DocumentItem, WorkspaceRole } from "@/lib/types";

interface DocumentPanelProps {
  documents: DocumentItem[];
  memberRole: WorkspaceRole;
  onUpload: (file: File, title: string, minRole: WorkspaceRole) => Promise<void>;
  onDelete: (docId: string) => Promise<void>;
  onSearch: (query: string) => Promise<Array<Record<string, unknown>>>;
}

export function DocumentPanel({
  documents,
  memberRole,
  onUpload,
  onDelete,
  onSearch,
}: DocumentPanelProps) {
  const [title, setTitle] = useState("");
  const [minRole, setMinRole] = useState<WorkspaceRole>("viewer");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Array<Record<string, unknown>>>([]);
  const [searching, setSearching] = useState(false);

  const canUpload = memberRole === "editor" || memberRole === "admin";

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setUploadMsg("");
    try {
      await onUpload(file, title || file.name, minRole);
      setTitle("");
      setFile(null);
      setUploadMsg("Document extracted, chunked, and indexed into pgvector.");
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const results = await onSearch(searchQuery.trim());
      setSearchResults(results);
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <div className="space-y-6 lg:col-span-5">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-bold text-slate-900">Upload Enterprise Document</h2>
          <p className="mt-1 text-xs text-slate-600">
            Supports PDF, Markdown, TXT, and JSON. Enforces SHA-256 deduplication and role-based ACLs.
          </p>

          <form onSubmit={handleUpload} className="mt-4 space-y-4">
            <div>
              <label htmlFor="doc-title" className="block text-sm font-medium text-slate-700">
                Document Title
              </label>
              <input
                id="doc-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., SRE Failover Playbook"
                disabled={!canUpload}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
              />
            </div>

            <div>
              <label htmlFor="doc-min-role" className="block text-sm font-medium text-slate-700">
                Minimum Access Role
              </label>
              <select
                id="doc-min-role"
                value={minRole}
                onChange={(e) => setMinRole(e.target.value as WorkspaceRole)}
                disabled={!canUpload}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
              >
                <option value="viewer">Viewer (all workspace members)</option>
                <option value="editor">Editor &amp; Admin only</option>
                {memberRole === "admin" && <option value="admin">Admin Confidential only</option>}
              </select>
            </div>

            <div>
              <label htmlFor="doc-file" className="block text-sm font-medium text-slate-700">
                Select File (.pdf, .md, .txt, .json)
              </label>
              <input
                id="doc-file"
                type="file"
                accept=".pdf,.md,.txt,.json"
                disabled={!canUpload}
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-blue-900"
              />
            </div>

            {!canUpload && (
              <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-800">
                Viewer role is read-only. Sign in as Editor or Admin to ingest documents.
              </p>
            )}

            <button
              type="submit"
              disabled={!canUpload || !file || uploading}
              className="w-full rounded-lg bg-blue-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploading ? "Extracting & Embedding..." : "Ingest & Index Document"}
            </button>
            {uploadMsg && (
              <p role="status" className="text-xs font-medium text-blue-900">
                {uploadMsg}
              </p>
            )}
          </form>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-bold text-slate-900">Hybrid Retrieval Inspector</h2>
          <p className="mt-1 text-xs text-slate-600">
            Test pgvector cosine + PostgreSQL tsvector RRF ranking directly.
          </p>
          <search>
            <form onSubmit={handleSearch} className="mt-3 flex gap-2">
              <label htmlFor="hybrid-search-input" className="sr-only">
                Hybrid search query
              </label>
              <input
                id="hybrid-search-input"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search chunks (e.g., JWT rotation)"
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={searching}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
              >
                Search
              </button>
            </form>
          </search>
          {searchResults.length > 0 && (
            <ul className="mt-3 space-y-2">
              {searchResults.map((res, i) => (
                <li key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold text-slate-800">
                    <span>{String(res.document_title)}</span>
                    <span className="text-blue-900">RRF Score: {String(res.combined_score)}</span>
                  </div>
                  <p className="mt-1 line-clamp-3 text-slate-600">{String(res.content)}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
        <div className="flex items-center justify-between">
          <h2 id="docs-table-caption" className="text-base font-bold text-slate-900">
            Authorized Workspace Documents ({documents.length})
          </h2>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
            Active Role: {memberRole}
          </span>
        </div>

        <div tabIndex={0} role="region" aria-labelledby="docs-table-caption" className="table-wrapper mt-4">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Min Role</th>
                <th className="py-2 pr-3">Chunks</th>
                <th className="py-2 pr-3">Size</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.id} className="border-b border-slate-100">
                  <th scope="row" className="py-2.5 pr-3 font-medium text-slate-900">
                    <div>{doc.title}</div>
                    <div className="text-xs font-normal text-slate-500">{doc.filename}</div>
                  </th>
                  <td className="py-2.5 pr-3">
                    <span className="rounded bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-900">
                      {doc.min_role}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-700">{doc.chunk_count}</td>
                  <td className="py-2.5 pr-3 text-slate-600">{doc.char_count} chars</td>
                  <td className="py-2.5 text-right">
                    {canUpload ? (
                      <button
                        type="button"
                        onClick={() => onDelete(doc.id)}
                        className="rounded px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                      >
                        Delete
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">Read-only</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
