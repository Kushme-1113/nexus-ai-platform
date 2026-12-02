import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NexusAI — Enterprise Knowledge & Agent Workflow Platform",
  description:
    "Multi-tenant RBAC hybrid RAG, LangGraph agent orchestration, human-in-the-loop approvals, and evaluation telemetry.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
