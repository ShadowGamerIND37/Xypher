/**
 * ╔══════════════════════════════════════════════════════════════════╗
 * ║   Xypher AI Agent V2 — Dashboard Guild Page                      ║
 * ║   © 2026 ShadowGamerIND — MIT License                            ║
 * ╚══════════════════════════════════════════════════════════════════╝
 */

import React from "react";
import { Sparkles } from "lucide-react";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";

const AIAgentForm = dynamic(
  () => import("@/components/dashboard/ai-agent-form").then((mod) => mod.AIAgentForm),
  {
    loading: () => <div className="h-96 w-full animate-pulse bg-slate-800/20 rounded-3xl" />,
  }
);

export default async function AIAgentPage(props: { params: Promise<{ guildId: string }> }) {
  const params = await props.params;
  const [config, history, approvals, auditLogs] = await Promise.all([
    api.getAIAgent(params.guildId),
    api.getAIAgentHistory(params.guildId, 25).catch(() => []),
    api.getAIAgentApprovals(params.guildId, 25).catch(() => []),
    api.getAIAgentAudit(params.guildId, 35).catch(() => []),
  ]);

  if (!config) return null;

  return (
    <div className="max-w-6xl mx-auto space-y-8 animate-in fade-in slide-in-from-bottom-2 duration-500">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div>
          <h2 className="text-2xl font-bold text-white flex items-center gap-2">
            <Sparkles className="h-6 w-6 text-primary" />
            AI Agent V2
          </h2>
          <p className="text-slate-400 mt-1">
            Configure autonomous server management, confirmation policies, tool permissions, memory, and activity logs.
          </p>
        </div>
      </div>

      <AIAgentForm
        initialConfig={config}
        initialHistory={history}
        initialApprovals={approvals}
        initialAudit={auditLogs}
        guildId={params.guildId}
      />
    </div>
  );
}
