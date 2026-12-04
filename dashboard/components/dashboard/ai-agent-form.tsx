/**
 * ╔══════════════════════════════════════════════════════════════════╗
 * ║   Xypher AI Agent V2 — Dashboard Configuration & Activity Form   ║
 * ║   © 2026 ShadowGamerIND — MIT License                            ║
 * ╚══════════════════════════════════════════════════════════════════╝
 */

"use client";

import React, { useMemo, useState } from "react";
import {
  Sparkles,
  ShieldCheck,
  RefreshCcw,
  Save,
  Trash2,
  Activity,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Sliders,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Select } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import {
  AIAgentApprovalEntry,
  AIAgentAuditEntry,
  AIAgentConfig,
  AIAgentOperationEntry,
} from "@/types/api";

const POLICY_OPTIONS = [
  { value: "smart", label: "Smart Confirmation (Recommended)" },
  { value: "always_confirm", label: "Always Confirm Mutations" },
  { value: "read_only", label: "Read-Only (Inspection & Chat)" },
];

const MODEL_PRESETS = [
  { value: "openai/gpt-oss-120b", label: "openai/gpt-oss-120b (Groq)" },
  { value: "llama-3.3-70b-versatile", label: "llama-3.3-70b-versatile (Groq)" },
  { value: "openai/gpt-oss-20b", label: "openai/gpt-oss-20b (Groq)" },
  { value: "llama-3.1-8b-instant", label: "llama-3.1-8b-instant (Groq)" },
];

interface AIAgentFormProps {
  initialConfig: AIAgentConfig;
  initialHistory: AIAgentOperationEntry[];
  initialApprovals: AIAgentApprovalEntry[];
  initialAudit: AIAgentAuditEntry[];
  guildId: string;
}

export function AIAgentForm({
  initialConfig,
  initialHistory,
  initialApprovals,
  initialAudit,
  guildId,
}: AIAgentFormProps) {
  const [config, setConfig] = useState<AIAgentConfig>(initialConfig);
  const [history, setHistory] = useState<AIAgentOperationEntry[]>(initialHistory);
  const [approvals, setApprovals] = useState<AIAgentApprovalEntry[]>(initialApprovals);
  const [auditLogs, setAuditLogs] = useState<AIAgentAuditEntry[]>(initialAudit);
  const [activeTab, setActiveTab] = useState<"settings" | "tools" | "history" | "approvals" | "audit">("settings");
  const [saving, setSaving] = useState(false);
  const [clearingMemory, setClearingMemory] = useState(false);

  const toolsByCategory = useMemo(() => {
    const grouped: Record<string, typeof config.available_tools> = {};
    for (const tool of config.available_tools || []) {
      if (!grouped[tool.category]) grouped[tool.category] = [];
      grouped[tool.category].push(tool);
    }
    return grouped;
  }, [config.available_tools]);

  const toggleToolDisabled = (toolName: string) => {
    const disabledSet = new Set(config.disabled_tools || []);
    if (disabledSet.has(toolName)) {
      disabledSet.delete(toolName);
    } else {
      disabledSet.add(toolName);
    }
    setConfig({ ...config, disabled_tools: Array.from(disabledSet) });
  };

  const handleSave = async () => {
    setSaving(true);
    const promise = api.updateAIAgent(guildId, {
      enabled: config.enabled,
      provider: config.provider,
      model: config.model,
      execution_policy: config.execution_policy,
      max_tool_calls: Number(config.max_tool_calls),
      max_plan_steps: Number(config.max_plan_steps),
      max_execution_seconds: Number(config.max_execution_seconds),
      max_retries: Number(config.max_retries),
      approval_ttl_seconds: Number(config.approval_ttl_seconds),
      rate_limit_per_minute: Number(config.rate_limit_per_minute),
      memory_enabled: config.memory_enabled,
      internet_access: config.internet_access,
      disabled_tools: config.disabled_tools,
    });

    toast.promise(promise, {
      loading: "Saving AI Agent configuration...",
      success: "AI Agent V2 settings saved!",
      error: (err) => err.message || "Failed to save AI Agent settings",
    });

    try {
      await promise;
    } catch (err) {
      console.error(err);
    } finally {
      setSaving(false);
    }
  };

  const handleClearMemory = async () => {
    setClearingMemory(true);
    const promise = api.clearAIAgentMemory(guildId);
    toast.promise(promise, {
      loading: "Clearing guild AI Agent memory...",
      success: (res) => `Cleared ${res.messages_deleted} messages & ${res.entities_deleted} tracked entities.`,
      error: (err) => err.message || "Failed to clear memory",
    });
    try {
      await promise;
    } catch (err) {
      console.error(err);
    } finally {
      setClearingMemory(false);
    }
  };

  const handleRefreshActivity = async () => {
    try {
      const [h, a, l] = await Promise.all([
        api.getAIAgentHistory(guildId, 25),
        api.getAIAgentApprovals(guildId, 25),
        api.getAIAgentAudit(guildId, 35),
      ]);
      setHistory(h);
      setApprovals(a);
      setAuditLogs(l);
      toast.success("Activity refreshed");
    } catch (err: any) {
      toast.error(err.message || "Failed to refresh activity");
    }
  };

  return (
    <div className="space-y-6">
      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap gap-2 p-1.5 bg-[#141B2D] border border-slate-800 rounded-2xl">
          {[
            { id: "settings", label: "Configuration", icon: Sliders },
            { id: "tools", label: `Tools (${config.available_tools?.length || 0})`, icon: ShieldCheck },
            { id: "history", label: `History (${history.length})`, icon: Clock },
            { id: "approvals", label: `Approvals (${approvals.length})`, icon: CheckCircle2 },
            { id: "audit", label: `Activity (${auditLogs.length})`, icon: Activity },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id as any)}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold uppercase tracking-wider transition-all",
                activeTab === t.id
                  ? "bg-primary text-white shadow-lg shadow-primary/20"
                  : "text-slate-400 hover:text-white hover:bg-slate-800/60"
              )}
            >
              <t.icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          ))}
        </div>

        <Button variant="outline" size="sm" onClick={handleRefreshActivity} className="gap-2">
          <RefreshCcw className="h-4 w-4" />
          Refresh Activity
        </Button>
      </div>

      {/* CONFIGURATION TAB */}
      {activeTab === "settings" && (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-8">
          <div className="lg:col-span-3 space-y-6">
            <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-8 space-y-6 shadow-xl">
              <div className="flex items-center justify-between pb-4 border-b border-slate-800">
                <div>
                  <h3 className="text-base font-bold text-white">Enable AI Agent V2</h3>
                  <p className="text-xs text-slate-400">
                    Allow natural-language server management, live inspection, and smart confirmations.
                  </p>
                </div>
                <Switch
                  checked={config.enabled}
                  onCheckedChange={(checked) => setConfig({ ...config, enabled: checked })}
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="space-y-2">
                  <label className="text-xs font-black uppercase tracking-wider text-slate-400">
                    Execution Policy
                  </label>
                  <Select
                    value={config.execution_policy}
                    onValueChange={(val) => setConfig({ ...config, execution_policy: val })}
                    options={POLICY_OPTIONS}
                  />
                  <p className="text-[11px] text-slate-500">
                    Smart Confirmation auto-runs low-risk reversible tasks and requires Discord button approval for destructive actions.
                  </p>
                </div>

                <div className="space-y-2">
                  <label className="text-xs font-black uppercase tracking-wider text-slate-400">
                    Groq Model ID
                  </label>
                  <Select
                    value={
                      MODEL_PRESETS.some((p) => p.value === config.model)
                        ? config.model
                        : MODEL_PRESETS[0].value
                    }
                    onValueChange={(val) => setConfig({ ...config, model: val })}
                    options={MODEL_PRESETS}
                  />
                  <Input
                    value={config.model}
                    onChange={(e) => setConfig({ ...config, model: e.target.value })}
                    placeholder="Or enter a custom Groq model ID..."
                    className="mt-2"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Max Tool Calls / Request</label>
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={config.max_tool_calls}
                    onChange={(e) => setConfig({ ...config, max_tool_calls: Number(e.target.value) })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Max Plan Steps</label>
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={config.max_plan_steps}
                    onChange={(e) => setConfig({ ...config, max_plan_steps: Number(e.target.value) })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Execution Timeout (sec)</label>
                  <Input
                    type="number"
                    min={5}
                    max={300}
                    value={config.max_execution_seconds}
                    onChange={(e) => setConfig({ ...config, max_execution_seconds: Number(e.target.value) })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Approval TTL (sec)</label>
                  <Input
                    type="number"
                    min={30}
                    max={3600}
                    value={config.approval_ttl_seconds}
                    onChange={(e) => setConfig({ ...config, approval_ttl_seconds: Number(e.target.value) })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Rate Limit (req/min)</label>
                  <Input
                    type="number"
                    min={1}
                    max={120}
                    value={config.rate_limit_per_minute}
                    onChange={(e) => setConfig({ ...config, rate_limit_per_minute: Number(e.target.value) })}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-400">Max Retries</label>
                  <Input
                    type="number"
                    min={0}
                    max={8}
                    value={config.max_retries}
                    onChange={(e) => setConfig({ ...config, max_retries: Number(e.target.value) })}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                <div className="p-4 rounded-2xl bg-slate-900/50 border border-slate-800 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-bold text-white">Scoped Memory</p>
                    <p className="text-xs text-slate-500">Remember created resources & follow-ups per guild+user.</p>
                  </div>
                  <Switch
                    checked={config.memory_enabled}
                    onCheckedChange={(checked) => setConfig({ ...config, memory_enabled: checked })}
                  />
                </div>

                <div className="p-4 rounded-2xl bg-slate-900/50 border border-slate-800 flex items-center justify-between">
                  <div>
                    <p className="text-sm font-bold text-white">Internet Search Tool</p>
                    <p className="text-xs text-slate-500">Allow agent web search via DuckDuckGo.</p>
                  </div>
                  <Switch
                    checked={config.internet_access}
                    onCheckedChange={(checked) => setConfig({ ...config, internet_access: checked })}
                  />
                </div>
              </div>

              <Button onClick={handleSave} disabled={saving} className="w-full h-14 text-base font-bold gap-2">
                {saving ? <RefreshCcw className="h-5 w-5 animate-spin" /> : <Save className="h-5 w-5" />}
                Save AI Agent Configuration
              </Button>
            </div>
          </div>

          <div className="space-y-6">
            <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-6 space-y-4">
              <h3 className="text-sm font-black uppercase text-slate-500 tracking-widest">Memory Controls</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                All conversation turns and tracked Discord entity IDs are strictly isolated to this guild.
              </p>
              <Button
                variant="destructive"
                onClick={handleClearMemory}
                disabled={clearingMemory}
                className="w-full gap-2"
              >
                <Trash2 className="h-4 w-4" />
                {clearingMemory ? "Clearing..." : "Clear Guild Memory"}
              </Button>
            </div>

            <div className="bg-gradient-to-br from-primary/10 to-transparent border border-primary/20 rounded-3xl p-6">
              <div className="flex items-center gap-2 mb-2">
                <Sparkles className="h-4 w-4 text-primary" />
                <h3 className="text-sm font-bold text-white">Smart Confirmation</h3>
              </div>
              <p className="text-xs text-slate-400 leading-relaxed">
                Destructive operations like channel/category deletions, kicks, bans, and sensitive permission edits are hash-bound and require Discord button approval.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* TOOLS PERMISSIONS TAB */}
      {activeTab === "tools" && (
        <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-8 space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-bold text-white">Tool Permissions</h3>
              <p className="text-xs text-slate-400">
                Enable or disable specific Discord management tools for this server. Click Save below to apply.
              </p>
            </div>
            <Button onClick={handleSave} disabled={saving} className="gap-2">
              <Save className="h-4 w-4" />
              Save Tool Rules
            </Button>
          </div>

          {Object.entries(toolsByCategory).map(([category, tools]) => (
            <div key={category} className="space-y-3">
              <h4 className="text-xs font-black uppercase tracking-widest text-primary border-b border-slate-800 pb-2">
                {category}
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {tools.map((tool) => {
                  const isDisabled = (config.disabled_tools || []).includes(tool.name);
                  return (
                    <div
                      key={tool.name}
                      className={cn(
                        "p-4 rounded-2xl border flex items-center justify-between gap-4",
                        isDisabled
                          ? "bg-slate-900/20 border-slate-900 opacity-60"
                          : "bg-slate-900/50 border-slate-800"
                      )}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-mono text-xs font-bold text-white">{tool.name}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 uppercase">
                            {tool.default_risk}
                          </span>
                          {tool.reversible && (
                            <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 uppercase">
                              reversible
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-400 mt-1 line-clamp-2">{tool.description}</p>
                      </div>
                      <Switch
                        checked={!isDisabled}
                        onCheckedChange={() => toggleToolDisabled(tool.name)}
                      />
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* OPERATION HISTORY TAB */}
      {activeTab === "history" && (
        <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-8 space-y-4">
          <h3 className="text-base font-bold text-white">Execution History</h3>
          {history.length === 0 ? (
            <p className="text-sm text-slate-400 py-8 text-center">No operations recorded for this server yet.</p>
          ) : (
            <div className="space-y-3">
              {history.map((op) => (
                <div
                  key={op.operation_id}
                  className="p-4 rounded-2xl bg-slate-900/50 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-bold text-white">{op.tool_name}</span>
                      <span className="font-mono text-[10px] text-slate-500">{op.operation_id}</span>
                      <span
                        className={cn(
                          "text-[10px] px-2 py-0.5 rounded-full font-bold uppercase",
                          op.rolled_back
                            ? "bg-amber-500/10 text-amber-400"
                            : op.status === "success"
                            ? "bg-emerald-500/10 text-emerald-400"
                            : "bg-red-500/10 text-red-400"
                        )}
                      >
                        {op.rolled_back ? "rolled back" : op.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 mt-1">{op.result_summary}</p>
                  </div>
                  <div className="text-right text-[11px] text-slate-500 shrink-0">
                    <div>User: {op.user_id}</div>
                    <div>{new Date(op.created_at).toLocaleString()}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* APPROVAL HISTORY TAB */}
      {activeTab === "approvals" && (
        <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-8 space-y-4">
          <h3 className="text-base font-bold text-white">Approval History</h3>
          {approvals.length === 0 ? (
            <p className="text-sm text-slate-400 py-8 text-center">No approval requests recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {approvals.map((apr) => (
                <div
                  key={apr.approval_id}
                  className="p-4 rounded-2xl bg-slate-900/50 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                      <span className="font-mono text-xs text-white">{apr.approval_id}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-200 uppercase font-bold">
                        {apr.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 mt-1">{apr.summary}</p>
                    <p className="text-[11px] text-slate-500 mt-1">
                      Requester: {apr.requester_id}
                      {apr.approved_by ? ` • Resolved by: ${apr.approved_by}` : ""}
                    </p>
                  </div>
                  <div className="text-right text-[11px] text-slate-500 shrink-0">
                    <div>Hash: {apr.plan_hash}</div>
                    <div>{new Date(apr.created_at).toLocaleString()}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* AUDIT ACTIVITY TAB */}
      {activeTab === "audit" && (
        <div className="bg-[#141B2D] border border-slate-800 rounded-3xl p-8 space-y-4">
          <h3 className="text-base font-bold text-white">Agent Activity & Security Audit Log</h3>
          {auditLogs.length === 0 ? (
            <p className="text-sm text-slate-400 py-8 text-center">No activity logged yet.</p>
          ) : (
            <div className="space-y-2">
              {auditLogs.map((entry) => (
                <div
                  key={entry.id}
                  className="p-3 rounded-xl bg-slate-900/50 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono font-bold text-white">{entry.action}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 uppercase">
                      {entry.risk_level}
                    </span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-primary/10 text-primary uppercase">
                      {entry.status}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    User {entry.user_id} • {new Date(entry.created_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
