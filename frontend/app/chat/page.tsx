"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  GUIDED_ACTION_PRIMARY_CHIP_STYLE,
  getDefaultGuidedActionStepDecision,
  getDevAssistSuggestStepDecision,
  getGuidedActionBannerBadgeTone,
  getGuidedActionBannerPanelVisibility,
  getGuidedActionBannerRuntimeSummary,
  getGuidedActionDecisionBadge,
  getGuidedActionNearInputLabelTone,
  getGuidedActionPanelStyle,
  getGuidedActionStepPhaseDisplay,
  getGuidedActionStepProgressHeadline,
  getLmReloadStepDecision,
} from "./guidedActionLogic";

type ApiStatus = {
  api: { ok: boolean };
  maestro?: {
    lmstudio_base: string;
    models: { learner: string; builder: string; auditor: string; vision: string };
  };
  maestro_error?: string;
};

type RunResponse = {
  ok?: boolean;
  status?: "pass" | "fail";
  intent?: "chat" | "news" | "emergence" | "analysis";
  answer_markdown?: string;
  idea_cards?: any[];
  payload?: any;
  debug?: any;
  growth_report?: any;
};

type LearningStatusResponse = {
  ok?: boolean;
  generated_at?: string;
  snapshot?: any;
  trends?: any;
  storage_health?: any;
  devassist_recover_stats?: any;
  recent_changelog?: any[];
};

type LearningCompactResponse = {
  ok?: boolean;
  generated_at?: string;
  result?: any;
  status?: LearningStatusResponse;
};

type EmergenceContextMode = "auto" | "news_stock" | "v34_linked";
type EmergenceRunOpts = { contextMode?: EmergenceContextMode; timeoutMs?: number };
type PendingPresetRun = { command: string; runOpts?: EmergenceRunOpts; sourceLabel?: string };
type FailedRunRequest = { command: string; runOpts?: EmergenceRunOpts; sourceLabel?: string };

type LatestResultFile = { name: string; path: string; mtime: string } | null;
type LatestResults = {
  v34_xlsx?: LatestResultFile;
  deepdive_json?: LatestResultFile;
  deepdive_html?: LatestResultFile;
  deepdive_xlsx?: LatestResultFile;
  automl_latest?: LatestResultFile;
  automl_archived?: LatestResultFile;
  e2e_report?: LatestResultFile;
};

type V34Job = {
  job_id?: string;
  status?: string;
  slot?: string;
  created_at?: string;
  started_at?: string;
  finished_at?: string;
  run_ok?: boolean;
  interrupted?: boolean;
  error?: string;
  latest_results?: any;
};

type V34RunLatestResponse = {
  ok?: boolean;
  jobs?: V34Job[];
  latest?: V34Job | null;
  summary?: {
    latest?: V34Job | null;
    active?: V34Job | null;
    latest_terminal?: V34Job | null;
    latest_success?: V34Job | null;
    latest_failure?: V34Job | null;
    latest_result_file?: LatestResultFile;
  };
};

type EnvActionResponse = {
  ok?: boolean;
  status?: "pass" | "fail";
  returncode?: number;
  result?: any;
  stderr?: string;
};

type StartupAdvisorRecommendation = {
  tool?: string;
  priority?: number;
  title?: string;
  reason?: string;
  evidence?: string[];
  expected_impact?: string;
  action_type?: string;
  install_command?: string;
};

type StartupAdvisorResponse = {
  ok?: boolean;
  generated_at?: string;
  recommendation?: StartupAdvisorRecommendation | null;
  candidates_count?: number;
  visible_count?: number;
  candidates?: StartupAdvisorRecommendation[];
  metrics?: any;
  state?: any;
};

type DevAssistFinding = {
  severity?: string;
  kind?: string;
  message?: string;
};

type DevAssistDiagResponse = {
  ok?: boolean;
  generated_at?: string;
  levels?: any;
  findings?: DevAssistFinding[];
  error_class_counts?: Record<string, number>;
  recent_trace_failures?: any[];
  recent_v34_incidents?: any[];
  safe_actions?: Array<{ action?: string; label?: string; description?: string }>;
  l3_suggestions?: any[];
  ops_metrics?: any;
  lmstudio_probe?: any;
};

type DevAssistSuggestResponse = {
  ok?: boolean;
  status?: string;
  mode?: string;
  l3?: {
    status?: string;
    proposals?: any[];
    restrictions?: string[];
  };
  diagnose?: {
    findings?: DevAssistFinding[];
    error_class_counts?: Record<string, number>;
  };
};

type DevAssistRecoverResponse = {
  ok?: boolean;
  status?: string;
  action?: string;
  dry_run?: boolean;
  actions_taken?: Array<{ action?: string; result?: any }>;
  diagnose?: DevAssistDiagResponse;
};

type DevAssistApplyPreviewResponse = {
  ok?: boolean;
  status?: string;
  proposal?: any;
  preview?: {
    allowed?: boolean;
    reasons?: string[];
    touched_files?: string[];
  };
};

type DevAssistApplyResponse = {
  ok?: boolean;
  status?: string;
  tx?: any;
};

type DevAssistHistoryResponse = {
  ok?: boolean;
  events?: any[];
  proposal_events?: any[];
  apply_events?: any[];
};
type DevAssistFrontendVerifyIssue = {
  step?: string;
  file?: string;
  line?: number;
  column?: number;
  code?: string;
  message?: string;
};

type DevAssistFrontendVerifyStep = {
  name?: string;
  ok?: boolean;
  returncode?: number;
  duration_ms?: number;
  issue_count?: number;
  issues?: DevAssistFrontendVerifyIssue[];
  stderr_tail?: string;
  stdout_tail?: string;
  timeout?: boolean;
  command_missing?: boolean;
  skipped?: boolean;
};

type DevAssistFrontendVerifyResponse = {
  ok?: boolean;
  status?: "pass" | "fail";
  mode?: "quick" | "typecheck" | "build" | "lint" | string;
  message?: string;
  generated_at?: string;
  environment?: any;
  summary?: {
    mode?: string;
    frontend_ready?: boolean;
    node_found?: boolean;
    npm_found?: boolean;
    total_steps?: number;
    passed_steps?: number;
    failed_steps?: number;
    stopped_after_failure?: boolean;
    issue_count?: number;
    first_failed_step?: string;
    duration_ms?: number;
  };
  steps?: DevAssistFrontendVerifyStep[];
  issues?: DevAssistFrontendVerifyIssue[];
  ui_hint?: {
    needs_node_install?: boolean;
    needs_npm_install?: boolean;
    needs_frontend_deps_or_workspace?: boolean;
    restart_note?: string;
  };
};
type DevAssistFrontendCodexFixResponse = {
  ok?: boolean;
  status?: "pass" | "fail" | string;
  message?: string;
  generated_at?: string;
  request?: {
    mode?: string;
    verify_mode?: string;
    issue_count?: number;
    auto_verify_after?: boolean;
    source_label?: string;
    failed_command?: string;
    run_status?: string;
    run_intent?: string;
    timeout_sec?: number;
    force_local_only?: boolean;
    local_provider?: string;
  };
  bridge?: {
    codex_found?: boolean;
    codex_path?: string;
    command?: string[];
    provider?: string;
    returncode?: number;
    duration_ms?: number;
    stdout_tail?: string;
    stderr_tail?: string;
    last_message?: string;
    failure_hint?: string;
    run_id?: string;
    timeout?: boolean;
  };
  changed_files_delta?: string[];
  changed_files_total_after?: string[];
  verify_after?: {
    ok?: boolean;
    status?: string;
    message?: string;
    summary?: any;
    issues?: DevAssistFrontendVerifyIssue[];
  };
  verify_after_error?: string;
};
type DevAssistKnowledgeAuditResponse = {
  ok?: boolean;
  status?: "ok" | "warn" | "fail" | string;
  generated_at?: string;
  summary?: {
    warning_count?: number;
    warnings?: string[];
    lenses_count?: number;
    memory_dialogues_count?: number;
    memory_facts_count?: number;
    dataset_index_count?: number;
    vault_news_48h?: number;
    vault_v34_snapshots?: number;
    vault_outcomes?: number;
  };
  checks?: {
    lenses?: {
      file_exists?: boolean;
      parse_ok?: boolean;
      file_path?: string;
      configured_count?: number;
      maestro_lenses_count?: number;
      sample?: Array<{ id?: string; name?: string }>;
    };
    memory_palace?: {
      available?: boolean;
      dialogues_count?: number;
      facts_count?: number;
      dataset_index_count?: number;
      sample_fact_keys?: string[];
    };
    memory_retrieval_smoke?: {
      query?: string;
      hit_length?: number;
      hit_excerpt?: string;
      error?: string;
    };
    vault?: {
      ready?: boolean;
      db_exists?: boolean;
      recent_news_48h?: number;
      latest_v34_snapshot_present?: boolean;
      table_counts?: Record<string, number>;
    };
  };
};
type InvestmentCandidateBoardResponse = {
  ok?: boolean;
  status?: "ok" | "empty" | "pass" | "fail" | string;
  generated_at?: string;
  updated_at?: string;
  message?: string;
  count?: number;
  items?: InvestmentCandidateRecord[];
};
type InvestmentCandidateMetricsResponse = {
  ok?: boolean;
  status?: string;
  generated_at?: string;
  board_updated_at?: string;
  current?: any;
  history_count?: number;
  history?: Array<{ ts?: string; source?: string; metrics?: any }>;
};
type InvestmentAutoJudgeRulesServerResponse = {
  ok?: boolean;
  status?: string;
  generated_at?: string;
  updated_at?: string;
  message?: string;
  rules?: any;
  applied_history?: InvestmentRuleAppliedRecord[];
  history_count?: number;
};
type DevAssistEscalationMode = "analyze" | "propose_fix" | "fix_and_verify";
type DevAssistEscalationOpenOpts = {
  proposalId?: string;
  previewStatus?: "UNCHECKED" | "ALLOWED" | "BLOCKED";
  applyStatus?: "PASS" | "FAIL";
  failedCommand?: string;
  sourceLabel?: string;
};

type OpsMetricsResponse = {
  ok?: boolean;
  ops_monitor?: any;
  v34?: any;
};

type GuidedActionKey =
  | "devassist_diag_refresh"
  | "devassist_probe_lmstudio"
  | "devassist_recover_auto_safe"
  | "devassist_load_lm"
  | "devassist_suggest"
  | "learning_compact"
  | "learning_compact_force";

type GuidedActionBanner = {
  id: string;
  severity: "info" | "warn" | "error";
  title: string;
  message: string;
  actions: Array<{ key: GuidedActionKey; label: string; primary?: boolean }>;
};
type GuidedActionStepPhase = "idle" | "running" | "done" | "error";
type GuidedActionExecResult = { ok: boolean; message?: string };
type InvestmentOperatingMode = "discovery" | "execution" | "verification";
type InvestmentModeRunRecord = {
  id: string;
  mode: InvestmentOperatingMode;
  label: string;
  status: "running" | "pass" | "fail";
  startedAt: number;
  finishedAt?: number;
  sourceLabel?: string;
  intent?: string;
  issueHint?: string;
};
type InvestmentCandidateStatus =
  | "discovered"
  | "verifying"
  | "verified"
  | "execution_ready"
  | "watch"
  | "rejected";
type InvestmentCandidateRecord = {
  id: string;
  ticker: string;
  market?: "KR" | "US" | "OTHER";
  thesis: string;
  sourceMode: InvestmentOperatingMode | "manual";
  status: InvestmentCandidateStatus;
  createdAt: number;
  updatedAt: number;
  notes?: string;
  entryPrice?: number;
  lastPrice?: number;
  peakPrice?: number;
  troughPrice?: number;
  performanceUpdatedAt?: number;
};
type InvestmentCandidateExtracted = {
  ticker: string;
  market: "KR" | "US" | "OTHER";
  thesis: string;
  evidence: string;
  confidence: "high" | "medium" | "low";
};
type InvestmentCandidateNoteFilter = "all" | "verify" | "exec" | "risk" | "invalid" | "check" | "auto";
type InvestmentAutoJudgeRules = {
  verification: { verified: string[]; watch: string[]; rejected: string[] };
  execution: { execution_ready: string[]; watch: string[]; rejected: string[] };
};
type InvestmentRuleSuggestion = {
  mode: "verification" | "execution";
  target: "verified" | "watch" | "rejected" | "execution_ready";
  phrase: string;
  count: number;
  sample: string;
};
type InvestmentRuleAppliedRecord = {
  mode: "verification" | "execution";
  target: "verified" | "watch" | "rejected" | "execution_ready";
  phrase: string;
  appliedAt: number;
};
type InvestmentPerformanceLookback = "all" | "7d" | "30d";
type InvestmentDiscoveryAutoExtractMode = "off" | "preview" | "discovered" | "verifying" | "watch";
type DevAssistRepairStageKey =
  | "cycle_refresh"
  | "applying"
  | "previewing"
  | "apply_pass"
  | "apply_fail"
  | "preview_needed"
  | "apply_needed"
  | "try_other_preview"
  | "manual_escalate";

const DEFAULT_API_BASE = "http://localhost:8000"; // Point to Python backend explicitly
const STARTUP_ADVISOR_HIDDEN_CANDIDATES_STORAGE_KEY = "polymathpro.startup_advisor_hidden_candidates_v1";
const INVESTMENT_MODE_HISTORY_STORAGE_KEY = "polymathpro.investment_mode_history_v1";
const INVESTMENT_CANDIDATE_BOARD_STORAGE_KEY = "polymathpro.investment_candidate_board_v1";
const INVESTMENT_DISCOVERY_AUTO_EXTRACT_MODE_STORAGE_KEY = "polymathpro.investment_discovery_auto_extract_mode_v1";
const INVESTMENT_AUTO_JUDGE_RULES_STORAGE_KEY = "polymathpro.investment_auto_judge_rules_v1";
const INVESTMENT_AUTO_JUDGE_RULE_HISTORY_STORAGE_KEY = "polymathpro.investment_auto_judge_rule_history_v1";
const INVESTMENT_PERFORMANCE_LOOKBACK_STORAGE_KEY = "polymathpro.investment_performance_lookback_v1";
const INVESTMENT_CANDIDATE_US_TICKER_STOPWORDS = new Set([
  "A",
  "AN",
  "AND",
  "AS",
  "AT",
  "BUY",
  "BY",
  "DO",
  "ETF",
  "FOR",
  "HOLD",
  "IF",
  "IN",
  "KR",
  "NO",
  "OF",
  "ON",
  "OR",
  "SELL",
  "SO",
  "TOP",
  "TRADE",
  "US",
  "USD",
  "V34",
  "WATCH",
]);
const DEFAULT_INVESTMENT_AUTO_JUDGE_RULES: InvestmentAutoJudgeRules = {
  verification: {
    verified: ["유지", "통과", "검증 통과", "집행 후보", "매수 후보", "우선 검토", "keep"],
    watch: ["보류", "관찰", "watch", "추가 확인", "추적 관찰", "유보"],
    rejected: ["제외", "탈락", "배제", "reject", "drop", "비추천", "매수 금지", "no trade"],
  },
  execution: {
    execution_ready: ["집행 후보", "진입 가능", "진입 우선", "우선 대응", "top pick", "매수 후보", "실행 가능", "go"],
    watch: ["보류", "관찰", "watch", "대기", "추가 확인", "wait", "중립"],
    rejected: ["제외", "탈락", "배제", "reject", "drop", "진입 금지", "매수 금지", "no trade", "skip"],
  },
};

function normalizeTickerToken(raw: string): string {
  return String(raw || "")
    .trim()
    .replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9]+$/g, "")
    .toUpperCase();
}

function escapeRegExp(text: string): string {
  return String(text || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function uniqueStrings(values: string[], limit = 8): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  for (const raw of values) {
    const v = String(raw || "").trim();
    if (!v || seen.has(v)) continue;
    seen.add(v);
    out.push(v);
    if (out.length >= limit) break;
  }
  return out;
}

function mergeCandidateNotes(existing: string, additions: string[], maxLines = 20, maxChars = 1200): string {
  const current = String(existing || "")
    .split(/\r?\n/)
    .map((x) => x.trim())
    .filter(Boolean);
  const next = uniqueStrings([...current, ...additions], 200);
  let kept = next.slice(Math.max(0, next.length - maxLines));
  while (kept.join("\n").length > maxChars && kept.length > 1) {
    kept = kept.slice(1);
  }
  return kept.join("\n");
}

function getInvestmentCandidateNotePrefix(line: string): string {
  const m = String(line || "").match(/^([a-z_]+):/i);
  return String(m?.[1] || "").toLowerCase();
}

function matchInvestmentCandidateNoteFilter(line: string, filter: InvestmentCandidateNoteFilter): boolean {
  if (filter === "all") return true;
  return getInvestmentCandidateNotePrefix(line) === filter;
}

function normalizeKeywordList(values: any, fallback: string[] = []): string[] {
  const base = Array.isArray(values) ? values : fallback;
  return uniqueStrings(base.map((x: any) => String(x || "").trim()).filter(Boolean), 64);
}

function normalizeInvestmentAutoJudgeRules(input: any): InvestmentAutoJudgeRules {
  const src = input && typeof input === "object" ? input : {};
  const v = src.verification && typeof src.verification === "object" ? src.verification : {};
  const e = src.execution && typeof src.execution === "object" ? src.execution : {};
  return {
    verification: {
      verified: normalizeKeywordList(v.verified, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.verification.verified),
      watch: normalizeKeywordList(v.watch, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.verification.watch),
      rejected: normalizeKeywordList(v.rejected, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.verification.rejected),
    },
    execution: {
      execution_ready: normalizeKeywordList(e.execution_ready, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.execution.execution_ready),
      watch: normalizeKeywordList(e.watch, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.execution.watch),
      rejected: normalizeKeywordList(e.rejected, DEFAULT_INVESTMENT_AUTO_JUDGE_RULES.execution.rejected),
    },
  };
}

function parseKeywordEditorValue(text: string): string[] {
  return uniqueStrings(
    String(text || "")
      .split(/\r?\n|,/)
      .map((x) => x.trim())
      .filter(Boolean),
    64
  );
}

function serializeKeywordEditorValue(values: string[]): string {
  return normalizeKeywordList(values).join("\n");
}

function lineContainsAnyKeyword(line: string, keywords: string[]): boolean {
  const src = String(line || "").toLowerCase();
  if (!src) return false;
  return normalizeKeywordList(keywords).some((kw) => src.includes(String(kw).toLowerCase()));
}

function normalizePositiveNumber(v: any): number | undefined {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return undefined;
  return n;
}

function formatSignedPct(v?: number | null): string {
  const n = Number(v);
  if (!Number.isFinite(n)) return "-";
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(1)}%`;
}

function getInvestmentCandidatePerfMetrics(row: InvestmentCandidateRecord): {
  hasTracking: boolean;
  returnPct?: number;
  mddPct?: number;
  maxGainPct?: number;
} {
  const entry = normalizePositiveNumber(row.entryPrice);
  const last = normalizePositiveNumber(row.lastPrice);
  const peak = normalizePositiveNumber(row.peakPrice);
  const trough = normalizePositiveNumber(row.troughPrice);
  const returnPct = entry && last ? ((last - entry) / entry) * 100 : undefined;
  const maxGainPct = entry && peak ? ((peak - entry) / entry) * 100 : undefined;
  const mddPct = peak && trough ? ((trough - peak) / peak) * 100 : undefined;
  return {
    hasTracking: Boolean(entry || last || peak || trough),
    returnPct,
    mddPct,
    maxGainPct,
  };
}

function candidateHasNotePrefix(row: InvestmentCandidateRecord, prefix: "verify" | "exec"): boolean {
  const notes = String(row.notes || "");
  if (!notes) return false;
  return notes
    .split(/\r?\n/)
    .map((x) => x.trim())
    .some((line) => getInvestmentCandidateNotePrefix(line) === prefix);
}

function candidateHasAnyNotePrefix(row: InvestmentCandidateRecord, prefixes: string[]): boolean {
  const notes = String(row.notes || "");
  if (!notes) return false;
  const want = new Set(prefixes.map((p) => String(p || "").toLowerCase()).filter(Boolean));
  if (want.size === 0) return false;
  return notes
    .split(/\r?\n/)
    .map((x) => getInvestmentCandidateNotePrefix(x))
    .some((p) => want.has(p));
}

function getInvestmentMemoQualitySummary(
  rows: InvestmentCandidateRecord[],
  neutralBandPct = 1
): {
  trackedCount: number;
  risk: {
    annotated: number;
    unannotated: number;
    coverageRate?: number;
    avgReturnAnnotated?: number;
    avgReturnUnannotated?: number;
    avgMddAnnotated?: number;
    avgMddUnannotated?: number;
    downsideRateAnnotated?: number;
    downsideRateUnannotated?: number;
  };
  invalid: {
    annotated: number;
    unannotated: number;
    coverageRate?: number;
    avgReturnAnnotated?: number;
    avgReturnUnannotated?: number;
    avgMddAnnotated?: number;
    avgMddUnannotated?: number;
    downsideRateAnnotated?: number;
    downsideRateUnannotated?: number;
  };
  check: {
    annotated: number;
    unannotated: number;
    coverageRate?: number;
    avgReturnAnnotated?: number;
    avgReturnUnannotated?: number;
    avgMddAnnotated?: number;
    avgMddUnannotated?: number;
    upsideRateAnnotated?: number;
    upsideRateUnannotated?: number;
  };
} {
  const tracked = rows
    .map((row) => ({ row, perf: getInvestmentCandidatePerfMetrics(row) }))
    .filter((x) => Number.isFinite(Number(x.perf.returnPct)));

  const summarize = (prefixes: string[], mode: "downside" | "upside") => {
    const annotated = tracked.filter((x) => candidateHasAnyNotePrefix(x.row, prefixes));
    const unannotated = tracked.filter((x) => !candidateHasAnyNotePrefix(x.row, prefixes));
    const avgReturn = (xs: typeof tracked) =>
      xs.length > 0 ? xs.reduce((acc, x) => acc + Number(x.perf.returnPct || 0), 0) / xs.length : undefined;
    const avgMdd = (xs: typeof tracked) => {
      const mddRows = xs.filter((x) => Number.isFinite(Number(x.perf.mddPct)));
      return mddRows.length > 0 ? mddRows.reduce((acc, x) => acc + Number(x.perf.mddPct || 0), 0) / mddRows.length : undefined;
    };
    const ratio = (xs: typeof tracked) => {
      if (xs.length === 0) return undefined;
      if (mode === "downside") {
        return (xs.filter((x) => Number(x.perf.returnPct || 0) < -neutralBandPct).length / xs.length) * 100;
      }
      return (xs.filter((x) => Number(x.perf.returnPct || 0) > neutralBandPct).length / xs.length) * 100;
    };
    return {
      annotated: annotated.length,
      unannotated: unannotated.length,
      coverageRate: tracked.length > 0 ? (annotated.length / tracked.length) * 100 : undefined,
      avgReturnAnnotated: avgReturn(annotated),
      avgReturnUnannotated: avgReturn(unannotated),
      avgMddAnnotated: avgMdd(annotated),
      avgMddUnannotated: avgMdd(unannotated),
      directionalRateAnnotated: ratio(annotated),
      directionalRateUnannotated: ratio(unannotated),
    };
  };

  const risk = summarize(["risk"], "downside");
  const invalid = summarize(["invalid"], "downside");
  const check = summarize(["check"], "upside");

  return {
    trackedCount: tracked.length,
    risk: {
      annotated: risk.annotated,
      unannotated: risk.unannotated,
      coverageRate: risk.coverageRate,
      avgReturnAnnotated: risk.avgReturnAnnotated,
      avgReturnUnannotated: risk.avgReturnUnannotated,
      avgMddAnnotated: risk.avgMddAnnotated,
      avgMddUnannotated: risk.avgMddUnannotated,
      downsideRateAnnotated: risk.directionalRateAnnotated,
      downsideRateUnannotated: risk.directionalRateUnannotated,
    },
    invalid: {
      annotated: invalid.annotated,
      unannotated: invalid.unannotated,
      coverageRate: invalid.coverageRate,
      avgReturnAnnotated: invalid.avgReturnAnnotated,
      avgReturnUnannotated: invalid.avgReturnUnannotated,
      avgMddAnnotated: invalid.avgMddAnnotated,
      avgMddUnannotated: invalid.avgMddUnannotated,
      downsideRateAnnotated: invalid.directionalRateAnnotated,
      downsideRateUnannotated: invalid.directionalRateUnannotated,
    },
    check: {
      annotated: check.annotated,
      unannotated: check.unannotated,
      coverageRate: check.coverageRate,
      avgReturnAnnotated: check.avgReturnAnnotated,
      avgReturnUnannotated: check.avgReturnUnannotated,
      avgMddAnnotated: check.avgMddAnnotated,
      avgMddUnannotated: check.avgMddUnannotated,
      upsideRateAnnotated: check.directionalRateAnnotated,
      upsideRateUnannotated: check.directionalRateUnannotated,
    },
  };
}

function getInvestmentAutoJudgeRuleSuggestions(
  rows: InvestmentCandidateRecord[],
  rules: InvestmentAutoJudgeRules
): InvestmentRuleSuggestion[] {
  const out = new Map<string, InvestmentRuleSuggestion>();
  const genericNoise = new Set([
    "리스크", "무효화 조건", "체크포인트", "조건", "대응", "진입", "후보", "오늘", "종목", "관점",
    "가능성", "데이터", "확인", "추가 확인", "추가", "필요", "기준", "전략", "뉴스", "맥락",
  ]);
  const decideTarget = (mode: "verification" | "execution", status: InvestmentCandidateStatus) => {
    if (mode === "verification") {
      if (status === "verified" || status === "execution_ready") return "verified" as const;
      if (status === "rejected") return "rejected" as const;
      return "watch" as const;
    }
    if (status === "execution_ready") return "execution_ready" as const;
    if (status === "rejected") return "rejected" as const;
    return "watch" as const;
  };
  const cuePatternByTarget: Record<string, RegExp> = {
    verified: /(유지|통과|가능|우선|매수|집행|진입|keep|go)/i,
    execution_ready: /(집행|진입|가능|우선|top pick|매수|go)/i,
    watch: /(관찰|보류|대기|추가|중립|watch|wait)/i,
    rejected: /(제외|탈락|배제|금지|비추천|reject|drop|skip|no trade)/i,
  };
  const normalizePhrase = (s: string) =>
    String(s || "")
      .replace(/\s+/g, " ")
      .replace(/^[\-•*\d.)\s]+/, "")
      .trim()
      .slice(0, 40);
  const phraseAlreadyCovered = (mode: "verification" | "execution", target: string, phrase: string) => {
    const list =
      mode === "verification"
        ? (rules.verification as any)[target] || []
        : (rules.execution as any)[target] || [];
    const p = phrase.toLowerCase();
    return Array.isArray(list) && list.some((kw: any) => p.includes(String(kw || "").toLowerCase()) || String(kw || "").toLowerCase().includes(p));
  };

  for (const row of rows) {
    const noteLines = String(row.notes || "")
      .split(/\r?\n/)
      .map((x) => x.trim())
      .filter(Boolean);
    if (noteLines.length === 0) continue;
    for (const line of noteLines) {
      const prefix = getInvestmentCandidateNotePrefix(line);
      if (prefix !== "verify" && prefix !== "exec") continue;
      const mode = prefix === "verify" ? "verification" : "execution";
      const target = decideTarget(mode, row.status);
      const body = line.replace(/^[a-z_]+\s*:\s*/i, "").trim();
      if (!body) continue;
      const fragments = body
        .split(/[|,/;·]|(?:\s+-\s+)|(?:\s{2,})/g)
        .map(normalizePhrase)
        .filter(Boolean);
      for (const frag of fragments) {
        if (frag.length < 2 || frag.length > 24) continue;
        if (/^[0-9.\-+%]+$/.test(frag)) continue;
        if (genericNoise.has(frag)) continue;
        if (!(cuePatternByTarget[target] || /.*/).test(frag)) continue;
        if (phraseAlreadyCovered(mode, target, frag)) continue;
        const key = `${mode}:${target}:${frag.toLowerCase()}`;
        const prev = out.get(key);
        if (!prev) {
          out.set(key, { mode, target, phrase: frag, count: 1, sample: body.slice(0, 160) });
        } else {
          prev.count += 1;
        }
      }
    }
  }
  return Array.from(out.values())
    .sort((a, b) => b.count - a.count || a.phrase.length - b.phrase.length)
    .slice(0, 24);
}

function getInvestmentAutoJudgeQualitySummary(
  rows: InvestmentCandidateRecord[],
  mode: "verification" | "execution",
  neutralBandPct = 1
): {
  trackedCoverage: number;
  directionalCalls: number;
  longCalls: number;
  rejectCalls: number;
  watchLikeCalls: number;
  matched: number;
  mismatched: number;
  neutralMoves: number;
  avgReturn?: number;
  matchRate?: number;
  longHitRate?: number;
  rejectHitRate?: number;
} {
  const prefix = mode === "verification" ? "verify" : "exec";
  let trackedCoverage = 0;
  let directionalCalls = 0;
  let longCalls = 0;
  let rejectCalls = 0;
  let watchLikeCalls = 0;
  let matched = 0;
  let mismatched = 0;
  let neutralMoves = 0;
  let returnSum = 0;
  let returnCount = 0;
  let longDirectional = 0;
  let longHits = 0;
  let rejectDirectional = 0;
  let rejectHits = 0;

  for (const row of rows) {
    if (!candidateHasNotePrefix(row, prefix)) continue;
    const perf = getInvestmentCandidatePerfMetrics(row);
    const ret = Number(perf.returnPct);
    if (!Number.isFinite(ret)) continue;
    trackedCoverage += 1;
    returnSum += ret;
    returnCount += 1;

    let expected: "long" | "reject" | "watch" = "watch";
    if (mode === "verification") {
      if (row.status === "verified" || row.status === "execution_ready") expected = "long";
      else if (row.status === "rejected") expected = "reject";
      else expected = "watch";
    } else {
      if (row.status === "execution_ready") expected = "long";
      else if (row.status === "rejected") expected = "reject";
      else expected = "watch";
    }

    if (expected === "watch") {
      watchLikeCalls += 1;
      continue;
    }

    directionalCalls += 1;
    if (expected === "long") longCalls += 1;
    if (expected === "reject") rejectCalls += 1;

    if (Math.abs(ret) <= neutralBandPct) {
      neutralMoves += 1;
      continue;
    }
    if (expected === "long") {
      longDirectional += 1;
      if (ret > neutralBandPct) {
        matched += 1;
        longHits += 1;
      } else {
        mismatched += 1;
      }
      continue;
    }
    rejectDirectional += 1;
    if (ret < -neutralBandPct) {
      matched += 1;
      rejectHits += 1;
    } else {
      mismatched += 1;
    }
  }

  const judgedDirectional = matched + mismatched;
  return {
    trackedCoverage,
    directionalCalls,
    longCalls,
    rejectCalls,
    watchLikeCalls,
    matched,
    mismatched,
    neutralMoves,
    avgReturn: returnCount > 0 ? returnSum / returnCount : undefined,
    matchRate: judgedDirectional > 0 ? (matched / judgedDirectional) * 100 : undefined,
    longHitRate: longDirectional > 0 ? (longHits / longDirectional) * 100 : undefined,
    rejectHitRate: rejectDirectional > 0 ? (rejectHits / rejectDirectional) * 100 : undefined,
  };
}

function inferExtractedCandidateMarket(token: string, evidenceLine: string): "KR" | "US" | "OTHER" {
  const t = normalizeTickerToken(token);
  const line = String(evidenceLine || "").toUpperCase();
  if (/^\d{6}$/.test(t)) return "KR";
  if (/(KR|KOSPI|KOSDAQ)\s*[:/\-\s]/.test(line)) return "KR";
  if (/(US|NASDAQ|NYSE|AMEX)\s*[:/\-\s]/.test(line)) return "US";
  if (/^[A-Z]{1,5}$/.test(t)) return "US";
  return "OTHER";
}

function isLikelyExtractableTicker(token: string, evidenceLine: string): boolean {
  const t = normalizeTickerToken(token);
  if (!t) return false;
  if (/^\d{6}$/.test(t)) return true;
  if (!/^[A-Z]{1,5}$/.test(t)) return false;
  if (INVESTMENT_CANDIDATE_US_TICKER_STOPWORDS.has(t)) return false;
  const line = String(evidenceLine || "");
  if (new RegExp(`\\b(?:US|NASDAQ|NYSE)\\s*[:/\\-]?\\s*${t}\\b`, "i").test(line)) return true;
  if (new RegExp(`\\b${t}\\s*\\((?:NASDAQ|NYSE|US)\\)`, "i").test(line)) return true;
  if (/(종목|티커|ticker|후보|watch|top pick|매수|관찰|집행|검증|리스크|무효화|발굴)/i.test(line)) return true;
  return false;
}

function extractCandidateThesisFromLine(line: string, token: string): string {
  const t = normalizeTickerToken(token);
  const cleaned = String(line || "")
    .replace(new RegExp(`\\b(?:US|KR|NASDAQ|NYSE|KOSPI|KOSDAQ)\\s*[:/\\-]?\\s*${t}\\b`, "ig"), "")
    .replace(new RegExp(`\\b${t}\\s*\\((?:US|NASDAQ|NYSE|KR|KOSPI|KOSDAQ)\\)`, "ig"), "")
    .replace(new RegExp(`\\b${t}\\b`, "g"), "")
    .replace(/^[\s\-*0-9.)]+/, "")
    .trim();
  return cleaned.slice(0, 220);
}

function inferCandidateConfidence(line: string): "high" | "medium" | "low" {
  const s = String(line || "");
  if (/(top\s*pick|집행후보|검증통과|우선순위|high conviction|핵심 후보)/i.test(s)) return "high";
  if (/(보류|관찰|watch|가능성|추가 확인|가설)/i.test(s)) return "low";
  return "medium";
}

function extractInvestmentCandidatesFromText(text: string): InvestmentCandidateExtracted[] {
  const src = String(text || "");
  if (!src.trim()) return [];
  const lines = src
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .slice(0, 240);
  const byKey = new Map<string, InvestmentCandidateExtracted>();
  for (const line of lines) {
    const explicitMatches = Array.from(
      line.matchAll(/\b(?:US|KR|NASDAQ|NYSE|KOSPI|KOSDAQ)\s*[:/\-]?\s*([A-Za-z0-9]{1,10})\b/g)
    );
    const krMatches = Array.from(line.matchAll(/\b(\d{6})\b/g));
    const usMatches = Array.from(line.matchAll(/\b([A-Z]{1,5})\b/g));
    const tokens = [
      ...explicitMatches.map((m) => normalizeTickerToken(m[1] || "")),
      ...krMatches.map((m) => normalizeTickerToken(m[1] || "")),
      ...usMatches.map((m) => normalizeTickerToken(m[1] || "")),
    ].filter(Boolean);
    for (const token of tokens) {
      if (!isLikelyExtractableTicker(token, line)) continue;
      const market = inferExtractedCandidateMarket(token, line);
      const key = `${market}:${token}`;
      const thesis = extractCandidateThesisFromLine(line, token);
      const candidate: InvestmentCandidateExtracted = {
        ticker: token,
        market,
        thesis: thesis || "응답 라인에서 자동 추출된 후보",
        evidence: line.slice(0, 300),
        confidence: inferCandidateConfidence(line),
      };
      const prev = byKey.get(key);
      if (!prev) {
        byKey.set(key, candidate);
        continue;
      }
      const rank = { high: 3, medium: 2, low: 1 } as const;
      if (rank[candidate.confidence] > rank[prev.confidence]) {
        byKey.set(key, candidate);
      } else if (!prev.thesis && candidate.thesis) {
        byKey.set(key, { ...prev, thesis: candidate.thesis });
      }
    }
  }
  return Array.from(byKey.values()).slice(0, 20);
}

function extractInvestmentCandidatesFromPayload(payload: any): InvestmentCandidateExtracted[] {
  if (!payload || typeof payload !== "object") return [];
  const out = new Map<string, InvestmentCandidateExtracted>();
  const queue: Array<{ value: any; depth: number }> = [{ value: payload, depth: 0 }];
  let scanned = 0;
  while (queue.length > 0 && scanned < 300) {
    const { value, depth } = queue.shift()!;
    scanned += 1;
    if (!value || typeof value !== "object") continue;
    if (Array.isArray(value)) {
      if (depth < 4) {
        for (const item of value.slice(0, 60)) queue.push({ value: item, depth: depth + 1 });
      }
      continue;
    }
    const obj = value as Record<string, any>;
    const rawTicker = obj.ticker ?? obj.symbol ?? obj.code ?? obj.stock_code;
    const ticker = normalizeTickerToken(String(rawTicker || ""));
    if (ticker) {
      const evidence = String(obj.reason || obj.rationale || obj.thesis || obj.summary || obj.title || "").trim();
      if (isLikelyExtractableTicker(ticker, `${String(obj.market || "")} ${evidence}`)) {
        const marketRaw = String(obj.market || "").toUpperCase();
        const market =
          marketRaw === "KR" || marketRaw.includes("KOSPI") || marketRaw.includes("KOSDAQ")
            ? "KR"
            : marketRaw === "US" || marketRaw.includes("NASDAQ") || marketRaw.includes("NYSE")
              ? "US"
              : inferExtractedCandidateMarket(ticker, `${marketRaw} ${evidence}`);
        const candidate: InvestmentCandidateExtracted = {
          ticker,
          market,
          thesis: String(obj.thesis || obj.reason || obj.summary || obj.title || "구조화 응답에서 자동 추출된 후보").slice(0, 220),
          evidence: evidence.slice(0, 300),
          confidence: "medium",
        };
        out.set(`${market}:${ticker}`, candidate);
      }
    }
    if (depth < 4) {
      for (const v of Object.values(obj)) {
        if (v && typeof v === "object") queue.push({ value: v, depth: depth + 1 });
      }
    }
  }
  return Array.from(out.values()).slice(0, 20);
}

function cn(...xs: Array<string | false | null | undefined>) {
  return xs.filter(Boolean).join(" ");
}

function formatBytes(bytes: number | undefined | null): string {
  const n = Number(bytes || 0);
  if (!Number.isFinite(n) || n <= 0) return "0B";
  const units = ["B", "KB", "MB", "GB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v >= 100 || i === 0 ? Math.round(v) : v.toFixed(1)}${units[i]}`;
}

function sparklinePoints(values: number[], width = 72, height = 20): string {
  if (!Array.isArray(values) || values.length === 0) return "";
  const xs = values.map((v) => Number(v)).filter((v) => Number.isFinite(v));
  if (xs.length === 0) return "";
  const min = Math.min(...xs);
  const max = Math.max(...xs);
  const range = Math.max(0.0001, max - min);
  return xs
    .map((v, idx) => {
      const x = xs.length === 1 ? 0 : (idx / (xs.length - 1)) * width;
      const y = height - ((v - min) / range) * height;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function formatSignedNumber(value?: number | null, digits = 1): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return "-";
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(digits)}`;
}

function getNumericSeriesTrendSummary(values: number[]): {
  count: number;
  min?: number;
  max?: number;
  latest?: number;
  previous?: number;
  deltaLatest?: number;
  shortAvg?: number;
  baseAvg?: number;
  momentumDelta?: number;
  slopePerPoint?: number;
} {
  const xs = Array.isArray(values) ? values.map((v) => Number(v)).filter((v) => Number.isFinite(v)) : [];
  const count = xs.length;
  if (count === 0) return { count: 0 };
  const latest = xs[count - 1];
  const previous = count >= 2 ? xs[count - 2] : undefined;
  const deltaLatest =
    typeof previous === "number" && Number.isFinite(previous) && Number.isFinite(latest) ? latest - previous : undefined;
  const min = Math.min(...xs);
  const max = Math.max(...xs);
  const shortN = Math.min(3, count);
  const shortSlice = xs.slice(count - shortN);
  const shortAvg = shortSlice.reduce((acc, x) => acc + x, 0) / shortSlice.length;
  const baseSlice = xs.slice(Math.max(0, count - shortN * 2), count - shortN);
  const baseAvg = baseSlice.length > 0 ? baseSlice.reduce((acc, x) => acc + x, 0) / baseSlice.length : undefined;
  const momentumDelta =
    typeof baseAvg === "number" && Number.isFinite(baseAvg) ? shortAvg - baseAvg : undefined;
  let slopePerPoint: number | undefined;
  if (count >= 2) {
    const xMean = (count - 1) / 2;
    const yMean = xs.reduce((acc, x) => acc + x, 0) / count;
    let cov = 0;
    let varX = 0;
    for (let i = 0; i < count; i += 1) {
      const dx = i - xMean;
      cov += dx * (xs[i] - yMean);
      varX += dx * dx;
    }
    slopePerPoint = varX > 0 ? cov / varX : undefined;
  }
  return { count, min, max, latest, previous, deltaLatest, shortAvg, baseAvg, momentumDelta, slopePerPoint };
}

function getDevAssistRepairStageLabel(stage: DevAssistRepairStageKey): string {
  switch (stage) {
    case "cycle_refresh":
      return "수리 사이클 재동기화 필요";
    case "applying":
      return "자동 수정 적용 진행 중";
    case "previewing":
      return "프리뷰 검증 진행 중";
    case "apply_pass":
      return "자동 수정 적용 PASS";
    case "apply_fail":
      return "자동 수정 적용 FAIL";
    case "preview_needed":
      return "프리뷰 검증 필요";
    case "apply_needed":
      return "자동 수정 적용 가능";
    case "try_other_preview":
      return "다른 제안 프리뷰 권장";
    case "manual_escalate":
    default:
      return "자동 적용 중단 / 수동 검토 전환";
  }
}

function getDevAssistRepairNextAction(stage: DevAssistRepairStageKey): string {
  switch (stage) {
    case "cycle_refresh":
      return "3단계 코드 수정 제안 보기를 다시 눌러 이번 수리 사이클 기준으로 상태를 맞추세요.";
    case "applying":
      return "자동 수정 적용이 끝나면 PASS/FAIL을 확인하세요.";
    case "previewing":
      return "프리뷰 검증 결과가 나오면 ALLOWED/BLOCKED에 따라 다음 단계가 바뀝니다.";
    case "apply_pass":
      return "원래 실패했던 작업을 다시 실행해 실제로 복구되었는지 확인하세요.";
    case "apply_fail":
      return "롤백 또는 다른 제안 프리뷰 검증 후 다시 시도하세요.";
    case "preview_needed":
      return "첫 제안의 L3 프리뷰 검증 버튼을 먼저 누르세요.";
    case "apply_needed":
      return "첫 제안 자동 수정 적용 버튼을 누르고 적용 결과를 확인하세요.";
    case "try_other_preview":
      return "다른 제안을 먼저 프리뷰 검증해 ALLOWED 제안이 있는지 확인하세요.";
    case "manual_escalate":
    default:
      return "Codex 에스컬레이션 패킷(분석/수정 제안/수정+검증) 중 하나를 선택하세요.";
  }
}

function getDevAssistRepairTodoLines(stage: DevAssistRepairStageKey): string[] {
  switch (stage) {
    case "cycle_refresh":
      return [
        "현재 제안 목록이 마지막 3단계 실행 때와 달라 이전 프리뷰/적용 결과를 신뢰할 수 없습니다.",
        "먼저 `3단계 코드 수정 제안 보기`를 다시 눌러 이번 수리 사이클로 재동기화하세요.",
        "재동기화 후 첫 제안의 `L3 프리뷰 검증`부터 다시 진행하세요.",
      ];
    case "previewing":
      return [
        "첫 제안 `L3 프리뷰 검증`이 진행 중입니다.",
        "결과가 나오면 `ALLOWED/BLOCKED`에 따라 다음 액션이 자동으로 바뀝니다.",
        "완료 후 이 카드의 `다음 액션` 안내를 먼저 확인하세요.",
      ];
    case "applying":
      return [
        "첫 제안 `자동 수정 적용`이 진행 중입니다.",
        "완료 후 `PASS/FAIL` 결과를 이 카드와 `L3 Apply Result`에서 확인하세요.",
        "FAIL이면 롤백 또는 다른 제안 프리뷰 검증으로 전환하세요.",
      ];
    case "apply_pass":
      return [
        "자동 수정 적용 후 기본 검증이 PASS 되었습니다.",
        "이제 원래 실패했던 작업을 다시 실행해 실제 복구 여부를 확인하세요.",
        "재실행 성공 시 종료하고, 다시 실패하면 입력창 아래 권장 조치로 돌아오세요.",
      ];
    case "apply_fail":
      return [
        "자동 수정 적용 결과가 FAIL 입니다. (검증 미통과)",
        "`마지막 코드 수정 되돌리기` 또는 다른 제안의 `L3 프리뷰 검증`을 진행하세요.",
        "코드 문제가 아닐 수 있으니 LM Studio/백엔드 상태도 다시 확인하세요.",
      ];
    case "preview_needed":
      return [
        "첫 제안 카드의 `L3 프리뷰 검증`을 먼저 누르세요.",
        "결과가 `ALLOWED`면 `자동 수정 적용`으로 진행하세요.",
        "결과가 `BLOCKED`면 다른 제안을 프리뷰 검증하거나 수동 검토로 전환하세요.",
      ];
    case "apply_needed":
      return [
        "프리뷰 검증이 통과되었습니다 (`ALLOWED`).",
        "첫 제안 카드의 `자동 수정 적용` 버튼을 누르세요.",
        "적용 후 `L3 Apply Result` 또는 이 입력창 아래 안내에서 PASS/FAIL을 확인하세요.",
      ];
    case "try_other_preview":
      return [
        "현재 첫 제안은 `BLOCKED`입니다.",
        "카드의 `좋아지는 점(요약)`/`diff_preview`를 검토한 뒤 다른 제안을 먼저 프리뷰 검증해 보세요.",
        "여전히 `ALLOWED` 제안이 없으면 자동 적용을 중단하고 수동 검토/Codex 에스컬레이션으로 전환하세요.",
      ];
    case "manual_escalate":
    default:
      return [
        "현재 검사된 제안으로는 자동 적용 경로가 막혔습니다.",
        "Codex 에스컬레이션 패킷(분석/수정 제안/수정+검증) 중 목적에 맞는 모드를 선택하세요.",
        "가능하면 패킷 확인 후 최소 수정 + 검증 순서로 진행하세요.",
      ];
  }
}

type DevAssistRepairBadgeTone = "idle" | "ok" | "warn" | "err";

type DevAssistRepairStageDeriveInput = {
  cycleOutOfSync: boolean;
  applyBusy: boolean;
  previewBusyForFirstProposal: boolean;
  hasApplyTx: boolean;
  applyValidationKnown: boolean;
  applyValidationOk: boolean;
  firstPreviewChecked: boolean;
  firstPreviewAllowed: boolean;
  previewUncheckedCount: number;
};

function deriveDevAssistRepairStageKey(input: DevAssistRepairStageDeriveInput): DevAssistRepairStageKey {
  const {
    cycleOutOfSync,
    applyBusy,
    previewBusyForFirstProposal,
    hasApplyTx,
    applyValidationKnown,
    applyValidationOk,
    firstPreviewChecked,
    firstPreviewAllowed,
    previewUncheckedCount,
  } = input;
  if (cycleOutOfSync) return "cycle_refresh";
  if (applyBusy) return "applying";
  if (previewBusyForFirstProposal) return "previewing";
  if (hasApplyTx && applyValidationKnown) return applyValidationOk ? "apply_pass" : "apply_fail";
  if (!firstPreviewChecked) return "preview_needed";
  if (firstPreviewAllowed) return "apply_needed";
  return previewUncheckedCount > 0 ? "try_other_preview" : "manual_escalate";
}

function getDevAssistRepairStageBadgeTone(stage: DevAssistRepairStageKey): DevAssistRepairBadgeTone {
  switch (stage) {
    case "apply_pass":
    case "apply_needed":
      return "ok";
    case "apply_fail":
    case "manual_escalate":
      return "err";
    default:
      return "warn";
  }
}

type DevAssistRepairStepPhaseSummaryInput = {
  firstPreviewChecked: boolean;
  firstPreviewAllowed: boolean;
  hasApplyTx: boolean;
  applyValidationKnown: boolean;
  applyValidationOk: boolean;
};

type DevAssistRepairStepPhaseSummary = {
  previewStepPhaseLabel: string;
  previewStepPhaseTone: DevAssistRepairBadgeTone;
  applyStepPhaseLabel: string;
  applyStepPhaseTone: DevAssistRepairBadgeTone;
};

function getDevAssistRepairStepPhaseSummary(input: DevAssistRepairStepPhaseSummaryInput): DevAssistRepairStepPhaseSummary {
  const { firstPreviewChecked, firstPreviewAllowed, hasApplyTx, applyValidationKnown, applyValidationOk } = input;
  const previewStepPhaseLabel = !firstPreviewChecked
    ? "대기"
    : firstPreviewAllowed
      ? "완료(ALLOWED)"
      : "완료(BLOCKED)";
  const previewStepPhaseTone: DevAssistRepairBadgeTone = !firstPreviewChecked ? "warn" : firstPreviewAllowed ? "ok" : "err";
  const applyStepPhaseLabel = hasApplyTx && applyValidationKnown
    ? (applyValidationOk ? "완료(PASS)" : "완료(FAIL)")
    : (firstPreviewAllowed ? "대기(적용 가능)" : "대기");
  const applyStepPhaseTone: DevAssistRepairBadgeTone = hasApplyTx && applyValidationKnown
    ? (applyValidationOk ? "ok" : "err")
    : (firstPreviewAllowed ? "warn" : "idle");
  return { previewStepPhaseLabel, previewStepPhaseTone, applyStepPhaseLabel, applyStepPhaseTone };
}

type DevAssistRepairTodoUiFlagsInput = {
  stage: DevAssistRepairStageKey;
  hasFailedRerunCommand: boolean;
  previewAllowedCount: number;
  previewBlockedCount: number;
};

type DevAssistRepairTodoUiFlags = {
  showTodoRerunFailedButton: boolean;
  showTodoBlockedAutoWarning: boolean;
  showTodoEscalationModes: boolean;
};

function getDevAssistRepairTodoUiFlags(input: DevAssistRepairTodoUiFlagsInput): DevAssistRepairTodoUiFlags {
  const { stage, hasFailedRerunCommand, previewAllowedCount, previewBlockedCount } = input;
  return {
    showTodoRerunFailedButton: stage === "apply_pass" && hasFailedRerunCommand,
    showTodoBlockedAutoWarning: stage === "apply_pass" && previewBlockedCount > 0 && previewAllowedCount === 0,
    showTodoEscalationModes: stage === "try_other_preview" || stage === "manual_escalate",
  };
}

type DevAssistRepairCardVisibility = {
  compactProposalContextCard: boolean;
  compactPreviewSummaryCard: boolean;
  showProposalContextCard: boolean;
  showQuickFirstProposalActionCard: boolean;
  showFirstPreviewSummaryCard: boolean;
};

function getDevAssistRepairCardVisibility(
  stage: DevAssistRepairStageKey,
  opts: { hasFirstPreview: boolean; firstPreviewAllowed: boolean }
): DevAssistRepairCardVisibility {
  return {
    compactProposalContextCard: ["applying", "apply_pass", "apply_fail", "try_other_preview", "manual_escalate"].includes(stage),
    compactPreviewSummaryCard: ["apply_needed", "applying", "apply_pass", "apply_fail", "manual_escalate"].includes(stage),
    showProposalContextCard: stage !== "apply_pass",
    showQuickFirstProposalActionCard: stage !== "apply_pass",
    showFirstPreviewSummaryCard: opts.hasFirstPreview && !(stage === "apply_pass" && opts.firstPreviewAllowed),
  };
}

type DevAssistGuidedSignalSummary = {
  warnErrFindings: any[];
  recentTraceFailCount: number;
  hasDiagData: boolean;
  lmProbe: any;
  lmReachable: boolean | null;
  lmMissingConfigured: number;
};

function getDevAssistGuidedSignalSummary(
  devAssistDiag: DevAssistDiagResponse | null,
  devAssistFindingsValue: any
): DevAssistGuidedSignalSummary {
  const findings = Array.isArray(devAssistFindingsValue) ? devAssistFindingsValue : [];
  const warnErrFindings = findings.filter((f: any) => {
    const sev = String(f?.severity || "").toLowerCase();
    return sev === "warn" || sev === "error";
  });
  const recentTraceFailCount = Array.isArray(devAssistDiag?.recent_trace_failures) ? devAssistDiag.recent_trace_failures.length : 0;
  const hasDiagData = Boolean(devAssistDiag?.generated_at) || findings.length > 0;
  const lmProbe = (devAssistDiag?.lmstudio_probe && typeof devAssistDiag.lmstudio_probe === "object") ? devAssistDiag.lmstudio_probe : null;
  const lmReachable = lmProbe ? Boolean(lmProbe?.reachable) : null;
  const lmMissingConfigured = lmProbe && Array.isArray(lmProbe?.missing_configured) ? lmProbe.missing_configured.length : 0;
  return { warnErrFindings, recentTraceFailCount, hasDiagData, lmProbe, lmReachable, lmMissingConfigured };
}

function getFrontendVerifyFirstFailSummary(result: DevAssistFrontendVerifyResponse | null): string {
  if (!result || result.ok) return "";
  const steps = Array.isArray(result.steps) ? result.steps : [];
  const failedStep = steps.find((s: any) => !s?.ok && !s?.skipped) || steps.find((s: any) => !s?.ok);
  if (!failedStep) return "";
  const name = String(failedStep?.name || "verify");
  const firstIssue = Array.isArray(failedStep?.issues) && failedStep.issues.length > 0 ? failedStep.issues[0] : null;
  const issueMessage = String(firstIssue?.message || "").trim();
  const stderrText = String(failedStep?.stderr_tail || "").trim();
  const stdoutText = String(failedStep?.stdout_tail || "").trim();
  const sourceText = issueMessage || stderrText || stdoutText;
  const normalized = sourceText.replace(/\s+/g, " ").trim();
  if (!normalized) return `${name} 단계 실패`;
  return `${name} 단계 실패: ${normalized.slice(0, 260)}`;
}

function trimPacketText(value: any, maxLen: number): string {
  const text = String(value || "").trim();
  if (!text) return "";
  if (text.length <= maxLen) return text;
  return `${text.slice(0, Math.max(1, maxLen - 3)).trimEnd()}...`;
}

async function copyPlainTextToClipboard(text: string): Promise<boolean> {
  const value = String(text || "");
  if (!value.trim()) return false;
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {}
  try {
    if (typeof document === "undefined") return false;
    const ta = document.createElement("textarea");
    ta.value = value;
    ta.setAttribute("readonly", "true");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    ta.style.top = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

function buildStructuredErrorPacketText(input: {
  verifyResult: DevAssistFrontendVerifyResponse | null;
  verifyError: string;
  run: RunResponse | null;
  runDebug: any;
  failedRunRequest: FailedRunRequest | null;
}): string {
  const lines: string[] = [];
  const now = new Date().toISOString();
  const verifyResult = input.verifyResult;
  const verifyError = String(input.verifyError || "").trim();
  const run = input.run;
  const runDebug = input.runDebug || {};
  const failedReq = input.failedRunRequest;

  const runFailed = String(run?.status || "") === "fail" || run?.ok === false;
  const runAnswer = trimPacketText(run?.payload?.chat_answer || run?.answer_markdown || "", 6000);
  const reasonerError = trimPacketText(runDebug?.reasoner_error || "", 1600);
  const builderError = trimPacketText(runDebug?.builder_error || "", 1600);
  const hasVerifyFailure = Boolean(verifyError) || Boolean(verifyResult && verifyResult.ok === false);
  if (!runFailed && !hasVerifyFailure && !reasonerError && !builderError) return "";

  lines.push("[POLYMATH_ERROR_PACKET]");
  lines.push(`generated_at=${now}`);
  lines.push(`source_label=${trimPacketText(failedReq?.sourceLabel || "", 140) || "(none)"}`);
  lines.push(`failed_command=${trimPacketText(failedReq?.command || "", 700) || "(none)"}`);
  lines.push(`run_status=${trimPacketText(run?.status || "", 48) || "(none)"}`);
  lines.push(`run_intent=${trimPacketText(run?.intent || run?.payload?.intent || "", 80) || "(none)"}`);
  lines.push("");

  lines.push("[RUNTIME]");
  lines.push(`run_failed=${runFailed ? "yes" : "no"}`);
  lines.push(`reasoner_error=${reasonerError || "(none)"}`);
  lines.push(`builder_error=${builderError || "(none)"}`);
  if (runAnswer) {
    lines.push("run_answer_tail<<");
    lines.push(runAnswer);
    lines.push(">>");
  }
  lines.push("");

  lines.push("[FRONTEND_VERIFY]");
  lines.push(`verify_has_failure=${hasVerifyFailure ? "yes" : "no"}`);
  lines.push(`verify_status=${trimPacketText(verifyResult?.status || "", 24) || "(none)"}`);
  lines.push(`verify_mode=${trimPacketText(verifyResult?.mode || "", 24) || "(none)"}`);
  lines.push(`verify_message=${trimPacketText(verifyResult?.message || "", 240) || "(none)"}`);
  lines.push(`verify_error=${trimPacketText(verifyError, 1200) || "(none)"}`);
  const summary = verifyResult?.summary || {};
  lines.push(`verify_issue_count=${Number(summary?.issue_count || (verifyResult?.issues || []).length || 0)}`);

  const issueRows = Array.isArray(verifyResult?.issues) ? verifyResult!.issues!.slice(0, 20) : [];
  if (issueRows.length > 0) {
    lines.push("issues<<");
    issueRows.forEach((it, idx) => {
      const file = trimPacketText(it?.file || "", 260) || "(unknown)";
      const line = Number(it?.line || 0);
      const col = Number(it?.column || 0);
      const step = trimPacketText(it?.step || "", 80);
      const code = trimPacketText(it?.code || "", 80);
      const message = trimPacketText(it?.message || "", 360);
      const loc = line > 0 ? `${file}:${line}${col > 0 ? `:${col}` : ""}` : file;
      lines.push(
        `${idx + 1}. ${loc}${step ? ` [${step}]` : ""}${code ? ` (${code})` : ""} - ${message || "(no message)"}`
      );
    });
    lines.push(">>");
  }

  const failedSteps = (Array.isArray(verifyResult?.steps) ? verifyResult!.steps! : [])
    .filter((s) => !s?.ok && !s?.skipped)
    .slice(0, 4);
  if (failedSteps.length > 0) {
    lines.push("failed_steps<<");
    failedSteps.forEach((s, idx) => {
      const stepName = trimPacketText(s?.name || "", 80) || `step_${idx + 1}`;
      const rc = Number(s?.returncode ?? -1);
      const issueCount = Number(s?.issue_count || 0);
      const stderr = trimPacketText(s?.stderr_tail || "", 3500);
      const stdout = trimPacketText(s?.stdout_tail || "", 3500);
      lines.push(`- name=${stepName} returncode=${rc} issue_count=${issueCount}`);
      if (stderr) {
        lines.push("  stderr_tail<<");
        lines.push(stderr);
        lines.push("  >>");
      }
      if (stdout) {
        lines.push("  stdout_tail<<");
        lines.push(stdout);
        lines.push("  >>");
      }
    });
    lines.push(">>");
  }
  return lines.join("\n").trim();
}

function buildQualityFeedbackPacketText(input: {
  run: RunResponse | null;
  runDebug: any;
  lastRunCommand: string;
  assistantAnswer: string;
}): string {
  const run = input.run;
  if (!run) return "";
  const lines: string[] = [];
  const now = new Date().toISOString();
  const intent = String(run?.intent || run?.payload?.intent || "").trim();
  const answer = trimPacketText(input.assistantAnswer || run?.answer_markdown || "", 9000);
  const runDebug = input.runDebug || {};
  const newsDigest = run?.payload?.news_digest && typeof run.payload.news_digest === "object" ? run.payload.news_digest : null;
  const cards = Array.isArray(newsDigest?.cards) ? newsDigest.cards : [];
  const structuredItems = Array.isArray(newsDigest?.structured_items) ? newsDigest.structured_items : [];
  const stats = newsDigest?.stats && typeof newsDigest.stats === "object" ? newsDigest.stats : null;
  const stageCounts = stats?.stage_counts && typeof stats.stage_counts === "object" ? stats.stage_counts : null;
  const safeJson = (value: any, maxLen: number) => {
    try {
      return trimPacketText(JSON.stringify(value), maxLen);
    } catch {
      return "(json_serialize_fail)";
    }
  };
  if (!answer && !newsDigest && !intent) return "";

  lines.push("[POLYMATH_QUALITY_PACKET]");
  lines.push(`generated_at=${now}`);
  lines.push(`last_command=${trimPacketText(input.lastRunCommand || "", 700) || "(unknown)"}`);
  lines.push(`run_status=${trimPacketText(run?.status || "", 48) || "(none)"}`);
  lines.push(`run_intent=${trimPacketText(intent, 80) || "(none)"}`);
  lines.push(`has_news_digest=${newsDigest ? "yes" : "no"}`);
  lines.push(`news_cards=${cards.length}`);
  lines.push(`news_structured_items=${structuredItems.length}`);
  lines.push(`answer_length=${String(answer || "").length}`);
  lines.push(`reasoner_error=${trimPacketText(runDebug?.reasoner_error || "", 700) || "(none)"}`);
  lines.push(`builder_error=${trimPacketText(runDebug?.builder_error || "", 700) || "(none)"}`);
  if (stats) lines.push(`news_stats_json=${safeJson(stats, 3200) || "(none)"}`);
  if (stageCounts) lines.push(`news_stage_counts_json=${safeJson(stageCounts, 3600) || "(none)"}`);
  if (cards.length > 0) {
    lines.push("");
    lines.push("news_card_headlines<<");
    cards.slice(0, 8).forEach((card: any, idx: number) => {
      const title = trimPacketText(card?.headline || card?.title || "", 180) || "(untitled)";
      const category = trimPacketText(card?.category || "", 28) || "-";
      const evidence = Number(card?.evidence_count || 0);
      lines.push(`${idx + 1}. [${category}] ${title} / evidence=${evidence}`);
    });
    lines.push(">>");
  }
  if (structuredItems.length > 0) {
    lines.push("");
    lines.push("news_structured_preview<<");
    structuredItems.slice(0, 4).forEach((item: any, idx: number) => {
      const head = trimPacketText(item?.headline || "", 140) || "(untitled)";
      const why = trimPacketText(item?.why_important || "", 200) || "(none)";
      const conc = trimPacketText(item?.conclusion || "", 200) || "(none)";
      lines.push(`${idx + 1}. ${head}`);
      lines.push(`   - why: ${why}`);
      lines.push(`   - conclusion: ${conc}`);
    });
    lines.push(">>");
  }
  if (answer) {
    lines.push("");
    lines.push("assistant_answer<<");
    lines.push(answer);
    lines.push(">>");
  }
  lines.push("");
  lines.push("[NEWS_MASTER_SPEC_REF]");
  lines.push("- docs/codex/NEWS_PIPELINE_MASTER_SPEC.md");
  lines.push("- docs/codex/NEWS_WORKING_PROTOCOL.md");
  lines.push("- note: 뉴스 관련 개선/검증은 위 기준 문서를 최우선으로 적용");

  return lines.join("\n").trim();
}

function getDevAssistProposalPreviewForRepairCycle(
  proposalId: string,
  activeRepairCycleId: number,
  previewCycleMap: Record<string, number>,
  previewMap: Record<string, DevAssistApplyPreviewResponse>
): DevAssistApplyPreviewResponse | null {
  if (!proposalId || activeRepairCycleId <= 0) return null;
  if (previewCycleMap[proposalId] !== activeRepairCycleId) return null;
  return previewMap[proposalId] || null;
}

type DevAssistProposalPreviewCounts = {
  previewAllowedCount: number;
  previewBlockedCount: number;
  previewUncheckedCount: number;
};

function getDevAssistProposalPreviewCountsForRepairCycle(
  proposals: any[] | null | undefined,
  activeRepairCycleId: number,
  previewCycleMap: Record<string, number>,
  previewMap: Record<string, DevAssistApplyPreviewResponse>
): DevAssistProposalPreviewCounts {
  if (!Array.isArray(proposals) || proposals.length === 0) {
    return { previewAllowedCount: 0, previewBlockedCount: 0, previewUncheckedCount: 0 };
  }
  let previewAllowedCount = 0;
  let previewBlockedCount = 0;
  let previewUncheckedCount = 0;
  for (const p of proposals) {
    const pid = String((p as any)?.proposal_id || "");
    const pr = getDevAssistProposalPreviewForRepairCycle(pid, activeRepairCycleId, previewCycleMap, previewMap);
    if (!pr?.preview) {
      previewUncheckedCount += 1;
    } else if (pr.preview.allowed) {
      previewAllowedCount += 1;
    } else {
      previewBlockedCount += 1;
    }
  }
  return { previewAllowedCount, previewBlockedCount, previewUncheckedCount };
}

type DevAssistRestartGuidance = {
  tone: DevAssistRepairBadgeTone;
  label: string;
  detail: string;
};

function getDevAssistRestartGuidance(tx: any): DevAssistRestartGuidance {
  if (!tx || typeof tx !== "object") {
    return {
      tone: "idle",
      label: "재시작 판단 전",
      detail: "아직 승인 적용 결과가 없습니다. 수정 적용 후 이 위치에서 재시작/새로고침 필요 여부를 안내합니다.",
    };
  }

  const touchedFiles: string[] = Array.isArray(tx?.touched_files)
    ? tx.touched_files.map((x: any) => String(x || ""))
    : [];
  const validationOk = tx?.validation?.ok === true;
  const validationKnown = typeof tx?.validation?.ok === "boolean";
  const rolledBack = Boolean(tx?.rolled_back) || String(tx?.status || "") === "rolled_back";

  if (rolledBack || (validationKnown && !validationOk)) {
    return {
      tone: "err",
      label: "재시작보다 수정 결과 확인 우선",
      detail: "적용이 롤백되었거나 검증이 FAIL 입니다. 재시작 전에 다른 제안 프리뷰/롤백 상태를 먼저 확인하세요.",
    };
  }

  const touchesBackendEnv = touchedFiles.includes("backend/.env");
  const touchesBackendPy = touchedFiles.some((f) => f.startsWith("backend/") && f.endsWith(".py"));
  const touchesFrontend = touchedFiles.some((f) => f.startsWith("frontend/") && /\.(tsx?|jsx?|css|scss)$/.test(f));
  const touchesUnknown = touchedFiles.length > 0 && !(touchesBackendEnv || touchesBackendPy || touchesFrontend);

  if (touchesBackendEnv) {
    return {
      tone: "warn",
      label: "백엔드 재시작 필요",
      detail: "`backend/.env` 변경은 실행 중 프로세스에 자동 반영되지 않는 경우가 많습니다. 백엔드 재시작 후 다시 확인하세요.",
    };
  }

  if (touchesBackendPy && touchesFrontend) {
    return {
      tone: "warn",
      label: "백엔드 재시작 + 화면 새로고침 권장",
      detail: "백엔드 코드와 프론트 파일이 함께 변경되었습니다. 백엔드 재시작 후 대화창 새로고침(또는 프론트 dev 서버 상태 확인)까지 진행하세요.",
    };
  }

  if (touchesBackendPy) {
    return {
      tone: "warn",
      label: "백엔드 재시작 필요 가능성 높음",
      detail: "백엔드 Python 파일이 변경되었습니다. 자동 리로드가 없거나 불안정하면 백엔드를 재시작한 뒤 다시 실행하세요.",
    };
  }

  if (touchesFrontend) {
    return {
      tone: "ok",
      label: "대화창 종료 재실행 보통 불필요",
      detail: "프론트 변경은 보통 핫리로드/새로고침으로 반영됩니다. 먼저 화면 새로고침으로 확인하고, 반영이 안 되면 프론트 dev 서버 재시작을 시도하세요.",
    };
  }

  if (touchesUnknown) {
    return {
      tone: "warn",
      label: "확인 필요",
      detail: `변경 파일(${touchedFiles.slice(0, 3).join(", ")}) 기준으로 자동 판단이 어렵습니다. 먼저 같은 작업 재실행으로 확인하고 필요 시 재시작하세요.`,
    };
  }

  return {
    tone: "idle",
    label: "재시작 필요 없음(예상)",
    detail: "이번 적용 결과 기준으로 즉시 재시작이 필요한 파일 변경은 감지되지 않았습니다.",
  };
}

type DevAssistRepairBannerUiSummaryInput = {
  proposals: any[] | null | undefined;
  devAssistRepairCycleAligned: boolean;
  devAssistRepairCycleId: number;
  devAssistPreviewCycleMap: Record<string, number>;
  devAssistPreviewMap: Record<string, DevAssistApplyPreviewResponse>;
  devAssistApplyResultCycleId: number;
  devAssistApplyTx: any;
  devAssistApplyBusy: boolean;
  devAssistPreviewBusy: boolean;
  devAssistPreviewingProposalId: string;
  hasFailedRerunCommand: boolean;
};

type DevAssistRepairBannerUiSummary = {
  l3ProposalCount: number;
  firstProposal: any;
  firstProposalId: string;
  firstProposalTitle: string;
  firstProposalWhy: string;
  activeRepairCycleId: number;
  cycleOutOfSync: boolean;
  firstProposalPreview: DevAssistApplyPreviewResponse | null;
  firstPreviewChecked: boolean;
  firstPreviewAllowed: boolean;
  previewAllowedCount: number;
  previewBlockedCount: number;
  previewUncheckedCount: number;
  cycleApplyTx: any;
  hasStaleApplyTx: boolean;
  applyValidationOk: boolean;
  applyValidationKnown: boolean;
  firstIsApplied: boolean;
  repairStageKey: DevAssistRepairStageKey;
  repairStageLabel: string;
  repairNextAction: string;
  repairStepPhaseSummary: DevAssistRepairStepPhaseSummary;
  todoLines: string[];
  todoUiFlags: DevAssistRepairTodoUiFlags;
  cardVisibility: DevAssistRepairCardVisibility;
  restartGuidance: DevAssistRestartGuidance;
};

function getDevAssistRepairBannerUiSummary(input: DevAssistRepairBannerUiSummaryInput): DevAssistRepairBannerUiSummary {
  const l3ProposalCount = Array.isArray(input.proposals) ? input.proposals.length : 0;
  const firstProposal = l3ProposalCount > 0 ? (input.proposals?.[0] as any) : null;
  const firstProposalId = String(firstProposal?.proposal_id || "");
  const activeRepairCycleId = input.devAssistRepairCycleAligned ? input.devAssistRepairCycleId : 0;
  const cycleOutOfSync = Boolean(input.devAssistRepairCycleId) && !input.devAssistRepairCycleAligned && l3ProposalCount > 0;
  const firstProposalPreview = getDevAssistProposalPreviewForRepairCycle(
    firstProposalId,
    activeRepairCycleId,
    input.devAssistPreviewCycleMap,
    input.devAssistPreviewMap
  );
  const firstPreviewChecked = Boolean(firstProposalPreview?.preview);
  const firstPreviewAllowed = Boolean(firstProposalPreview?.preview?.allowed);
  const firstProposalTitle = String(firstProposal?.title || firstProposal?.proposal_id || "첫 번째 제안");
  const firstProposalWhy = String(firstProposal?.why || "").trim();
  const { previewAllowedCount, previewBlockedCount, previewUncheckedCount } = getDevAssistProposalPreviewCountsForRepairCycle(
    input.proposals,
    activeRepairCycleId,
    input.devAssistPreviewCycleMap,
    input.devAssistPreviewMap
  );
  const cycleApplyTx = activeRepairCycleId > 0 && input.devAssistApplyResultCycleId === activeRepairCycleId ? input.devAssistApplyTx : null;
  const hasStaleApplyTx = !!input.devAssistApplyTx && !cycleApplyTx;
  const applyValidationOk = cycleApplyTx?.validation?.ok === true;
  const applyValidationKnown = typeof cycleApplyTx?.validation?.ok === "boolean";
  const appliedProposalId = String(cycleApplyTx?.proposal_id || "");
  const firstIsApplied = !!firstProposalId && appliedProposalId === firstProposalId && applyValidationKnown;
  const repairStageKey = deriveDevAssistRepairStageKey({
    cycleOutOfSync,
    applyBusy: input.devAssistApplyBusy,
    previewBusyForFirstProposal: input.devAssistPreviewBusy && input.devAssistPreviewingProposalId === firstProposalId,
    hasApplyTx: Boolean(cycleApplyTx),
    applyValidationKnown,
    applyValidationOk,
    firstPreviewChecked,
    firstPreviewAllowed,
    previewUncheckedCount,
  });
  const repairStageLabel = getDevAssistRepairStageLabel(repairStageKey);
  const repairNextAction = getDevAssistRepairNextAction(repairStageKey);
  const repairStepPhaseSummary = getDevAssistRepairStepPhaseSummary({
    firstPreviewChecked,
    firstPreviewAllowed,
    hasApplyTx: Boolean(cycleApplyTx),
    applyValidationKnown,
    applyValidationOk,
  });
  const todoLines = getDevAssistRepairTodoLines(repairStageKey);
  const todoUiFlags = getDevAssistRepairTodoUiFlags({
    stage: repairStageKey,
    hasFailedRerunCommand: input.hasFailedRerunCommand,
    previewAllowedCount,
    previewBlockedCount,
  });
  const cardVisibility = getDevAssistRepairCardVisibility(repairStageKey, {
    hasFirstPreview: Boolean(firstProposalPreview?.preview),
    firstPreviewAllowed,
  });
  const restartGuidance = getDevAssistRestartGuidance(cycleApplyTx);
  return {
    l3ProposalCount,
    firstProposal,
    firstProposalId,
    firstProposalTitle,
    firstProposalWhy,
    activeRepairCycleId,
    cycleOutOfSync,
    firstProposalPreview,
    firstPreviewChecked,
    firstPreviewAllowed,
    previewAllowedCount,
    previewBlockedCount,
    previewUncheckedCount,
    cycleApplyTx,
    hasStaleApplyTx,
    applyValidationOk,
    applyValidationKnown,
    firstIsApplied,
    repairStageKey,
    repairStageLabel,
    repairNextAction,
    repairStepPhaseSummary,
    todoLines,
    todoUiFlags,
    cardVisibility,
    restartGuidance,
  };
}

type FetchJsonOpts = RequestInit & { timeoutMs?: number };

async function fetchJson(url: string, opts?: FetchJsonOpts) {
  const timeoutMs = opts?.timeoutMs ?? 300000;
  const reqOpts: RequestInit = { ...(opts || {}) };
  delete (reqOpts as any).timeoutMs;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const r = await fetch(url, {
      ...reqOpts,
      signal: controller.signal,
      headers: { "Content-Type": "application/json", ...(reqOpts.headers || {}) }
    });
    if (!r.ok) {
      const t = await r.text().catch(() => "");
      throw new Error(`${r.status} ${r.statusText} :: ${t}`);
    }
    return r.json();
  } catch (e: any) {
    if (e?.name === "AbortError") {
      throw new Error(`요청 시간 초과(${Math.round(timeoutMs / 1000)}초): 처리 대상이 많아 지연 중입니다.`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

// Helper to handle connection errors gracefully
const safeFetch = async (url: string, opts?: FetchJsonOpts) => {
  try {
    return await fetchJson(url, opts);
  } catch (e: any) {
    if (e.message.includes("Failed to fetch") || e.message.includes("NetworkError")) {
      throw new Error("백엔드 연결 실패: 서버가 꺼져있거나 포트(8000)가 차단되었습니다.");
    }
    throw e;
  }
};

class ErrorBoundary extends React.Component<{ children: React.ReactNode }, { hasError: boolean, error: any }> {
  constructor(props: any) { super(props); this.state = { hasError: false, error: null }; }
  static getDerivedStateFromError(error: any) { return { hasError: true, error }; }
  componentDidCatch(error: any, errorInfo: any) { console.error("Uncaught error:", error, errorInfo); }
  render() {
    if (this.state.hasError) {
      return (
        <div className="p-8 text-red-600 bg-red-50 min-h-screen">
          <h1 className="text-2xl font-bold mb-4">UI Rendering Error (White Screen Prevented)</h1>
          <p className="mb-2">어플리케이션 렌더링 중 오류가 발생했습니다.</p>
          <pre className="bg-white p-4 rounded border border-red-200 text-sm overflow-auto">
            {String(this.state.error)}
          </pre>
          <button
            className="mt-4 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700"
            onClick={() => window.location.reload()}
          >
            새로고침
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function Page() {
  const [apiBase, setApiBase] = useState(DEFAULT_API_BASE);
  const [connected, setConnected] = useState(false);
  const [status, setStatus] = useState<ApiStatus | null>(null);

  const [tab, setTab] = useState<"chat" | "clusters" | "ideas" | "audit" | "logs" | "settings">("chat");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [input, setInput] = useState("");
  const [pinned, setPinned] = useState("");
  const [logs, setLogs] = useState<string[]>([]);
  const [run, setRun] = useState<RunResponse | null>(null);
  const [lastNewsSummarySeenAtMs, setLastNewsSummarySeenAtMs] = useState<number>(0);
  const [lastNewsSummaryDateKst, setLastNewsSummaryDateKst] = useState<string>("");
  const [pendingNewsStockPrecheck, setPendingNewsStockPrecheck] = useState<PendingPresetRun | null>(null);
  const [lastFailedRunRequest, setLastFailedRunRequest] = useState<FailedRunRequest | null>(null);
  const [lastRunCommand, setLastRunCommand] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyStartedAtMs, setBusyStartedAtMs] = useState<number>(0);

  function buildApiOpenUrl(path: string) {
    const rawBase = String(apiBase || DEFAULT_API_BASE).trim() || DEFAULT_API_BASE;
    try {
      const normalizedBase = /^https?:\/\//i.test(rawBase) ? rawBase : `http://${rawBase.replace(/^\/+/, "")}`;
      const url = new URL(path, normalizedBase.endsWith("/") ? normalizedBase : `${normalizedBase}/`);
      if (typeof window !== "undefined" && /^win/i.test(String(window.navigator?.platform || "")) && url.hostname === "localhost") {
        url.hostname = "127.0.0.1";
      }
      return url.toString();
    } catch {
      return `${DEFAULT_API_BASE}${path}`;
    }
  }
  const [busyElapsedSec, setBusyElapsedSec] = useState(0);
  const [envBusy, setEnvBusy] = useState(false);
  const [includeSystemPython, setIncludeSystemPython] = useState(false);
  const [includeAgentStack, setIncludeAgentStack] = useState(true);
  const [envSummary, setEnvSummary] = useState("아직 점검 전");
  const [envLastResult, setEnvLastResult] = useState<EnvActionResponse | null>(null);
  const [latestResults, setLatestResults] = useState<LatestResults | null>(null);
  const [v34Job, setV34Job] = useState<V34Job | null>(null);
  const [v34RunLatestMeta, setV34RunLatestMeta] = useState<V34RunLatestResponse | null>(null);
  const [knowledgeAudit, setKnowledgeAudit] = useState<DevAssistKnowledgeAuditResponse | null>(null);
  const [knowledgeAuditBusy, setKnowledgeAuditBusy] = useState(false);
  const [knowledgeAuditError, setKnowledgeAuditError] = useState<string>("");
  const [investmentModeHistory, setInvestmentModeHistory] = useState<InvestmentModeRunRecord[]>([]);
  const [investmentCandidates, setInvestmentCandidates] = useState<InvestmentCandidateRecord[]>([]);
  const [investmentCandidatesSyncBusy, setInvestmentCandidatesSyncBusy] = useState(false);
  const [investmentCandidatesSyncStatus, setInvestmentCandidatesSyncStatus] = useState<"" | "loaded" | "saved" | "error">("");
  const [investmentCandidatesSyncMessage, setInvestmentCandidatesSyncMessage] = useState("");
  const [investmentCandidatesServerUpdatedAt, setInvestmentCandidatesServerUpdatedAt] = useState<string>("");
  const [investmentCandidateMetrics, setInvestmentCandidateMetrics] = useState<InvestmentCandidateMetricsResponse | null>(null);
  const [investmentCandidateMetricsBusy, setInvestmentCandidateMetricsBusy] = useState(false);
  const [investmentCandidateMetricsError, setInvestmentCandidateMetricsError] = useState("");
  const [investmentAutoJudgeRulesSyncBusy, setInvestmentAutoJudgeRulesSyncBusy] = useState(false);
  const [investmentAutoJudgeRulesSyncStatus, setInvestmentAutoJudgeRulesSyncStatus] = useState<"" | "loaded" | "saved" | "error">("");
  const [investmentAutoJudgeRulesSyncMessage, setInvestmentAutoJudgeRulesSyncMessage] = useState("");
  const [investmentAutoJudgeRulesServerUpdatedAt, setInvestmentAutoJudgeRulesServerUpdatedAt] = useState<string>("");
  const [investmentCandidateNoteFilter, setInvestmentCandidateNoteFilter] = useState<InvestmentCandidateNoteFilter>("all");
  const [investmentPerformanceLookback, setInvestmentPerformanceLookback] = useState<InvestmentPerformanceLookback>("all");
  const [investmentAutoJudgeRules, setInvestmentAutoJudgeRules] = useState<InvestmentAutoJudgeRules>(DEFAULT_INVESTMENT_AUTO_JUDGE_RULES);
  const [investmentRuleAppliedHistory, setInvestmentRuleAppliedHistory] = useState<InvestmentRuleAppliedRecord[]>([]);
  const [investmentVerificationAutoJudgeMessage, setInvestmentVerificationAutoJudgeMessage] = useState("");
  const [investmentExecutionAutoJudgeMessage, setInvestmentExecutionAutoJudgeMessage] = useState("");
  const [investmentCandidateExtractPreview, setInvestmentCandidateExtractPreview] = useState<InvestmentCandidateExtracted[]>([]);
  const [investmentCandidateExtractMessage, setInvestmentCandidateExtractMessage] = useState("");
  const [investmentCandidateExtractImportStatus, setInvestmentCandidateExtractImportStatus] = useState<"discovered" | "verifying" | "watch">("discovered");
  const [investmentDiscoveryAutoExtractMode, setInvestmentDiscoveryAutoExtractMode] = useState<InvestmentDiscoveryAutoExtractMode>("preview");
  const [candidateDraftTicker, setCandidateDraftTicker] = useState("");
  const [candidateDraftMarket, setCandidateDraftMarket] = useState<"KR" | "US" | "OTHER">("KR");
  const [candidateDraftThesis, setCandidateDraftThesis] = useState("");
  const [startupAdvisor, setStartupAdvisor] = useState<StartupAdvisorResponse | null>(null);
  const [startupAdvisorBusy, setStartupAdvisorBusy] = useState(false);
  const [showAdvisorCandidates, setShowAdvisorCandidates] = useState(false);
  const [startupAdvisorToolActionPendingFeedback, setStartupAdvisorToolActionPendingFeedback] = useState<Record<string, string>>({});
  const [startupAdvisorToolActionFeedback, setStartupAdvisorToolActionFeedback] = useState<Record<string, string>>({});
  const [startupAdvisorToolActionErrorFeedback, setStartupAdvisorToolActionErrorFeedback] = useState<Record<string, string>>({});
  const [startupAdvisorCandidateHiddenUntil, setStartupAdvisorCandidateHiddenUntil] = useState<Record<string, number>>({});
  const [opsMetrics, setOpsMetrics] = useState<OpsMetricsResponse | null>(null);
  const [opsMetricsBusy, setOpsMetricsBusy] = useState(false);
  const [opsMetricsFetchedAt, setOpsMetricsFetchedAt] = useState<string>("");
  const [learningStatus, setLearningStatus] = useState<LearningStatusResponse | null>(null);
  const [learningStatusBusy, setLearningStatusBusy] = useState(false);
  const [learningCompactBusy, setLearningCompactBusy] = useState(false);
  const [showGrowthPopover, setShowGrowthPopover] = useState(false);
  const [learningCompactKeepRecent, setLearningCompactKeepRecent] = useState(300);
  const [guidedActionStepPhases, setGuidedActionStepPhases] = useState<Record<string, { phase: GuidedActionStepPhase; updatedAt: number; message?: string }>>({});
  const [devAssist, setDevAssist] = useState<DevAssistDiagResponse | null>(null);
  const [devAssistBusy, setDevAssistBusy] = useState(false);
  const [devAssistSuggestBusy, setDevAssistSuggestBusy] = useState(false);
  const [devAssistSuggest, setDevAssistSuggest] = useState<DevAssistSuggestResponse | null>(null);
  const [devAssistSuggestError, setDevAssistSuggestError] = useState<string>("");
  const [devAssistPanelCue, setDevAssistPanelCue] = useState<string>("");
  const [devAssistProposalCueId, setDevAssistProposalCueId] = useState<string>("");
  const [devAssistProposalApplyCueId, setDevAssistProposalApplyCueId] = useState<string>("");
  const [devAssistApplyResultCueStatus, setDevAssistApplyResultCueStatus] = useState<"" | "PASS" | "FAIL">("");
  const [devAssistRecoverResult, setDevAssistRecoverResult] = useState<DevAssistRecoverResponse | null>(null);
  const [devAssistPreviewBusy, setDevAssistPreviewBusy] = useState(false);
  const [devAssistApplyBusy, setDevAssistApplyBusy] = useState(false);
  const [devAssistPreview, setDevAssistPreview] = useState<DevAssistApplyPreviewResponse | null>(null);
  const [devAssistPreviewMap, setDevAssistPreviewMap] = useState<Record<string, DevAssistApplyPreviewResponse>>({});
  const [devAssistPreviewCycleMap, setDevAssistPreviewCycleMap] = useState<Record<string, number>>({});
  const [devAssistPreviewingProposalId, setDevAssistPreviewingProposalId] = useState<string>("");
  const [devAssistApplyResult, setDevAssistApplyResult] = useState<DevAssistApplyResponse | null>(null);
  const [devAssistApplyResultCycleId, setDevAssistApplyResultCycleId] = useState<number>(0);
  const [devAssistRepairCycleId, setDevAssistRepairCycleId] = useState<number>(0);
  const [devAssistRepairCycleStartedAtMs, setDevAssistRepairCycleStartedAtMs] = useState<number>(0);
  const [devAssistRepairCycleProposalIds, setDevAssistRepairCycleProposalIds] = useState<string[]>([]);
  const [devAssistHistory, setDevAssistHistory] = useState<DevAssistHistoryResponse | null>(null);
  const [devAssistHistoryFilter, setDevAssistHistoryFilter] = useState<"all" | "apply" | "rollback" | "current_tx">("all");
  const [devAssistFrontendVerifyBusy, setDevAssistFrontendVerifyBusy] = useState(false);
  const [devAssistFrontendVerifyResult, setDevAssistFrontendVerifyResult] = useState<DevAssistFrontendVerifyResponse | null>(null);
  const [devAssistFrontendVerifyError, setDevAssistFrontendVerifyError] = useState<string>("");
  const [devAssistFrontendVerifyCodexStatus, setDevAssistFrontendVerifyCodexStatus] = useState<"idle" | "opening" | "opened" | "blocked" | "running" | "success" | "fail" | "error">("idle");
  const [devAssistFrontendVerifyCodexMessage, setDevAssistFrontendVerifyCodexMessage] = useState<string>("");
  const [devAssistFrontendVerifyCodexResult, setDevAssistFrontendVerifyCodexResult] = useState<DevAssistFrontendCodexFixResponse | null>(null);
  const [structuredErrorCopyState, setStructuredErrorCopyState] = useState<"" | "ok" | "fail">("");
  const [structuredErrorCopiedAtMs, setStructuredErrorCopiedAtMs] = useState<number>(0);
  const [qualityFeedbackCopyState, setQualityFeedbackCopyState] = useState<"" | "ok" | "fail">("");
  const [qualityFeedbackCopiedAtMs, setQualityFeedbackCopiedAtMs] = useState<number>(0);
  const directCodexMode = true;
  const showLegacyDevAssistPanels = !directCodexMode;
  const [compactChatUi, setCompactChatUi] = useState(true);
  const showChatLegacyPresetPanel = !compactChatUi;
  const showChatOpsPanel = showAdvanced && !compactChatUi;
  const showInspectorQuickActions = !compactChatUi;

  const fileRef = useRef<HTMLInputElement | null>(null);
  const emergenceRunLockRef = useRef(false);
  const learningStorageAlertLevelRef = useRef<string>("");
  const growthPopoverWrapRef = useRef<HTMLDivElement | null>(null);
  const devAssistPanelRef = useRef<HTMLDivElement | null>(null);
  const devAssistProposalsRef = useRef<HTMLDivElement | null>(null);
  const devAssistApplyResultRef = useRef<HTMLDivElement | null>(null);
  const devAssistProposalCardRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const devAssistProposalPreviewBtnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const devAssistProposalApplyBtnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const devAssistPanelCueTimerRef = useRef<number | null>(null);

  const ideas = useMemo(() => {
    const fromPayload = run?.payload?.ideas;
    if (Array.isArray(fromPayload) && fromPayload.length) return fromPayload;
    if (Array.isArray(run?.idea_cards) && run?.idea_cards.length) return run.idea_cards;
    return [];
  }, [run]);
  const clusters = useMemo(() => run?.payload?.clusters || [], [run]);
  const audit = useMemo(() => run?.payload?.audit || null, [run]);
  const assistantAnswer = useMemo(
    () => run?.payload?.chat_answer || run?.answer_markdown || "",
    [run]
  );
  const growthReport = useMemo(
    () => (run?.growth_report && typeof run.growth_report === "object" ? run.growth_report : null),
    [run]
  );
  const learningSnapshot = useMemo(
    () => (learningStatus?.snapshot && typeof learningStatus.snapshot === "object" ? learningStatus.snapshot : null),
    [learningStatus]
  );
  const learningTrendSummary = useMemo(
    () => (learningStatus?.trends?.summary && typeof learningStatus.trends.summary === "object" ? learningStatus.trends.summary : null),
    [learningStatus]
  );
  const learningTrendDays = useMemo(
    () => (Array.isArray(learningStatus?.trends?.days) ? learningStatus!.trends!.days! : []),
    [learningStatus]
  );
  const learningTrendScoreSeries = useMemo(
    () => learningTrendDays.map((d: any) => Number(d?.score_avg ?? 0)).filter((n: number) => Number.isFinite(n)),
    [learningTrendDays]
  );
  const learningTrendSparkline = useMemo(
    () => sparklinePoints(learningTrendScoreSeries, 72, 20),
    [learningTrendScoreSeries]
  );
  const learningStorageHealth = useMemo(
    () => (learningStatus?.storage_health && typeof learningStatus.storage_health === "object" ? learningStatus.storage_health : null),
    [learningStatus]
  );
  const learningRecentChangelog = useMemo(
    () => (Array.isArray(learningStatus?.recent_changelog) ? learningStatus!.recent_changelog! : []),
    [learningStatus]
  );
  const learningRecoverStats = useMemo(
    () => (learningStatus?.devassist_recover_stats && typeof learningStatus.devassist_recover_stats === "object" ? learningStatus.devassist_recover_stats : null),
    [learningStatus]
  );
  const latestCompaction = useMemo(
    () => (growthReport?.storage?.compaction && typeof growthReport.storage.compaction === "object" ? growthReport.storage.compaction : null),
    [growthReport]
  );
  const newsDigest = useMemo(
    () => run?.payload?.news_digest || null,
    [run]
  );
  const activeIntent = useMemo(
    () => run?.intent || run?.payload?.intent || null,
    [run]
  );
  const runDebug = useMemo(() => (run?.debug && typeof run.debug === "object" ? run.debug : null), [run]);
  const structuredErrorPacketText = useMemo(
    () =>
      buildStructuredErrorPacketText({
        verifyResult: devAssistFrontendVerifyResult,
        verifyError: devAssistFrontendVerifyError,
        run,
        runDebug,
        failedRunRequest: lastFailedRunRequest,
      }),
    [devAssistFrontendVerifyResult, devAssistFrontendVerifyError, run, runDebug, lastFailedRunRequest]
  );
  const hasStructuredErrorPacket = useMemo(() => String(structuredErrorPacketText || "").trim().length > 0, [structuredErrorPacketText]);
  const qualityFeedbackPacketText = useMemo(
    () =>
      buildQualityFeedbackPacketText({
        run,
        runDebug,
        lastRunCommand,
        assistantAnswer,
      }),
    [run, runDebug, lastRunCommand, assistantAnswer]
  );
  const hasQualityFeedbackPacket = useMemo(() => String(qualityFeedbackPacketText || "").trim().length > 0, [qualityFeedbackPacketText]);
  const structuredErrorCopiedAtLabel = useMemo(() => {
    if (!structuredErrorCopiedAtMs) return "";
    try {
      return new Date(structuredErrorCopiedAtMs).toLocaleTimeString();
    } catch {
      return "";
    }
  }, [structuredErrorCopiedAtMs]);
  const qualityFeedbackCopiedAtLabel = useMemo(() => {
    if (!qualityFeedbackCopiedAtMs) return "";
    try {
      return new Date(qualityFeedbackCopiedAtMs).toLocaleTimeString();
    } catch {
      return "";
    }
  }, [qualityFeedbackCopiedAtMs]);
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("polymath_compact_chat_ui");
      if (saved === "0") setCompactChatUi(false);
      if (saved === "1") setCompactChatUi(true);
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem("polymath_compact_chat_ui", compactChatUi ? "1" : "0");
    } catch {}
  }, [compactChatUi]);
  useEffect(() => {
    if (!(activeIntent === "news" && newsDigest && Array.isArray(newsDigest?.cards) && newsDigest.cards.length > 0)) return;
    setLastNewsSummarySeenAtMs(Date.now());
    const dateKst = String((newsDigest as any)?.date_kst || "").trim();
    if (dateKst) setLastNewsSummaryDateKst(dateKst);
    setPendingNewsStockPrecheck(null);
  }, [activeIntent, newsDigest]);
  useEffect(() => {
    if (!busy) {
      setBusyStartedAtMs(0);
      setBusyElapsedSec(0);
      return;
    }
    const startedAt = Date.now();
    setBusyStartedAtMs(startedAt);
    setBusyElapsedSec(0);
    const id = window.setInterval(() => {
      setBusyElapsedSec(Math.max(0, Math.floor((Date.now() - startedAt) / 1000)));
    }, 1000);
    return () => window.clearInterval(id);
  }, [busy]);
  const busyElapsedLabel = useMemo(() => {
    const sec = Math.max(0, Number(busyElapsedSec || 0));
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return m > 0 ? `${m}분 ${s}초` : `${s}초`;
  }, [busyElapsedSec]);
  const stageTimings = useMemo(
    () => (runDebug?.stage_timings_ms && typeof runDebug.stage_timings_ms === "object" ? runDebug.stage_timings_ms : null),
    [runDebug]
  );
  const llmTimings = useMemo(
    () => (runDebug?.llm_timings_ms && typeof runDebug.llm_timings_ms === "object" ? runDebug.llm_timings_ms : null),
    [runDebug]
  );
  const stageTimingEntries = useMemo(() => {
    if (!stageTimings) return [] as Array<[string, number]>;
    return Object.entries(stageTimings)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v));
  }, [stageTimings]);
  const bottleneckStage = useMemo(() => {
    const candidates = stageTimingEntries.filter(([k]) => k !== "total");
    if (!candidates.length) return null as null | { key: string; ms: number };
    const [key, ms] = candidates.reduce((a, b) => (a[1] >= b[1] ? a : b));
    return { key, ms };
  }, [stageTimingEntries]);
  const llmTimingEntries = useMemo(() => {
    if (!llmTimings) return [] as Array<[string, number]>;
    return Object.entries(llmTimings)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v));
  }, [llmTimings]);
  const bottleneckLlm = useMemo(() => {
    if (!llmTimingEntries.length) return null as null | { key: string; ms: number };
    const [key, ms] = llmTimingEntries.reduce((a, b) => (a[1] >= b[1] ? a : b));
    return { key, ms };
  }, [llmTimingEntries]);
  const devAssistLevels = useMemo(
    () => (devAssist?.levels && typeof devAssist.levels === "object" ? devAssist.levels : null),
    [devAssist]
  );
  const devAssistFindings = useMemo(
    () => (Array.isArray(devAssist?.findings) ? devAssist!.findings! : []),
    [devAssist]
  );
  const devAssistProposals = useMemo(() => {
    const fromSuggest = devAssistSuggest?.l3?.proposals;
    if (Array.isArray(fromSuggest) && fromSuggest.length) return fromSuggest;
    return Array.isArray(devAssist?.l3_suggestions) ? devAssist!.l3_suggestions! : [];
  }, [devAssist, devAssistSuggest]);
  const devAssistProposalIds = useMemo(
    () => devAssistProposals.map((p: any) => String(p?.proposal_id || "")).filter(Boolean),
    [devAssistProposals]
  );
  const devAssistRepairCycleAligned = useMemo(() => {
    if (!devAssistRepairCycleId) return false;
    if (devAssistRepairCycleProposalIds.length !== devAssistProposalIds.length) return false;
    return devAssistRepairCycleProposalIds.every((id, idx) => id === devAssistProposalIds[idx]);
  }, [devAssistRepairCycleId, devAssistRepairCycleProposalIds, devAssistProposalIds]);
  const guidedActionBanners = useMemo(() => {
    const out: GuidedActionBanner[] = [];
    const seen = new Set<string>();
    const push = (row: GuidedActionBanner) => {
      if (seen.has(row.id)) return;
      seen.add(row.id);
      out.push(row);
    };

    const reasonerDegraded = Number(runDebug?.reasoner_degraded || 0) === 1 || Boolean(runDebug?.reasoner_fallback_mode);
    const builderDegraded = Number(runDebug?.builder_degraded || 0) === 1 || Boolean(runDebug?.builder_fallback_mode);
    const retryAttempted = Number(runDebug?.reasoner_retry_policy_attempted || 0) === 1;
    const retrySucceeded = Number(runDebug?.reasoner_retry_policy_succeeded || 0) === 1;
    const reasonerError = String(runDebug?.reasoner_error || "");
    const builderError = String(runDebug?.builder_error || "");
    const isRunFail = String(run?.status || "") === "fail" || run?.ok === false;
    const failText = `${String(run?.answer_markdown || "")}\n${String(run?.payload?.chat_answer || "")}`.toLowerCase();
    const looksLikeLmIssue = /lm studio|lmstudio|connect|timeout|reasoner|builder|model/i.test(
      `${reasonerError} ${builderError} ${failText}`
    );

    if (reasonerDegraded || builderDegraded) {
      const degradedBits: string[] = [];
      if (reasonerDegraded) degradedBits.push("reasoner 추론");
      if (builderDegraded) degradedBits.push("아이디어 카드 생성");
      const retryLine = retryAttempted
        ? (retrySucceeded ? "자동 재시도는 성공했지만 일부 단계가 저하 상태입니다." : "자동 재시도 후에도 부분결과로 내려갔습니다.")
        : "자동 재시도 없이 부분결과로 내려갔습니다.";
      push({
        id: "degraded_runtime",
        severity: "warn",
        title: "응답 품질 저하 복구 필요 (부분결과 상태)",
        message: `${degradedBits.join(" / ")} 단계가 저하되었습니다. ${retryLine} 아래 버튼을 순서대로 눌러 복구를 시도하세요.`,
        actions: [
          { key: "devassist_probe_lmstudio", label: "2단계 LM Studio 상태 확인", primary: true },
          { key: "devassist_load_lm", label: "2단계 LM 모델 다시 로드" },
          { key: "devassist_suggest", label: "3단계 코드 수정 제안 보기" },
        ],
      });
    }

    if (isRunFail && looksLikeLmIssue) {
      push({
        id: "run_fail_lm",
        severity: "error",
        title: "실행 실패 복구 필요 (LM Studio / 추론 엔진)",
        message: "LM Studio 연결 또는 모델 로드 상태가 불안정할 수 있습니다. 먼저 상태 확인 후 복구를 실행하세요.",
        actions: [
          { key: "devassist_probe_lmstudio", label: "2단계 LM Studio 상태 확인", primary: true },
          { key: "devassist_recover_auto_safe", label: "2단계 안전 복구 (멈춘 v34 정리)" },
          { key: "devassist_load_lm", label: "2단계 LM 모델 다시 로드" },
        ],
      });
    } else if (isRunFail) {
      push({
        id: "run_fail_generic",
        severity: "warn",
        title: "실행 실패 원인 점검 필요",
        message: "원인 진단 후 재실행하는 것을 권장합니다. 아래 버튼으로 기본 진단/수정 제안을 확인하세요.",
        actions: [
          { key: "devassist_diag_refresh", label: "1단계 상태 진단 새로고침", primary: true },
          { key: "devassist_suggest", label: "2단계 코드 수정 제안 보기" },
        ],
      });
    }

    const storageLevel = String(learningStorageHealth?.level || "ok");
    if (storageLevel === "warn") {
      push({
        id: "storage_warn",
        severity: "warn",
        title: "학습 로그 저장공간 정리 필요",
        message: "로그 누적량이 커지고 있습니다. 지금 정리하면 이후 대화/리포트 기록의 용량 부담을 줄일 수 있습니다.",
        actions: [
          { key: "learning_compact", label: "저장공간 정리 (학습 로그)", primary: true },
        ],
      });
    } else if (storageLevel === "critical") {
      push({
        id: "storage_critical",
        severity: "error",
        title: "학습 로그 저장공간 긴급 정리 필요",
        message: "저장공간 사용률이 높습니다. 긴급 정리를 눌러 오래된 상세 로그를 archive로 이동하세요.",
        actions: [
          { key: "learning_compact_force", label: "저장공간 긴급 정리", primary: true },
          { key: "learning_compact", label: "저장공간 정리 (학습 로그)" },
        ],
      });
    }

    return out.slice(0, 3);
  }, [run, runDebug, learningStorageHealth]);
  const growthPulse = useMemo(() => {
    const evalScore = Number(
      growthReport?.quality?.evaluator_score ??
      growthReport?.summary?.evaluator_score ??
      learningSnapshot?.eval_avg_recent20 ??
      0
    );
    const evalDelta = Number(
      growthReport?.quality?.evaluator_delta ??
      growthReport?.summary?.evaluator_delta ??
      learningSnapshot?.eval_delta_vs_prev20 ??
      0
    );
    const runtime = growthReport?.runtime_learning || {};
    const dev = growthReport?.dev_learning || {};
    const quality = growthReport?.quality || {};
    const storage = growthReport?.storage || {};

    const knowledgeUpdates = Number(runtime?.knowledge_updates ?? 0);
    const rulesAdded = Number(runtime?.rules_added ?? 0);
    const factsAdded = Number(runtime?.facts_added ?? 0);
    const reuseCount = Number(runtime?.reuse_count ?? 0);
    const devOps =
      Number(dev?.devassist_apply_count ?? 0) +
      Number(dev?.devassist_recover_count ?? 0) +
      Number(dev?.devassist_suggest_count ?? 0);
    const bugsFixed = Number(dev?.bugs_fixed ?? 0);
    const regressionsPrevented = Number(dev?.regressions_prevented ?? 0);
    const guardPass = Number(quality?.guard_pass ?? 0);
    const guardFail = Number(quality?.guard_fail ?? 0);
    const reasonerDegraded = Number(runDebug?.reasoner_degraded || 0) === 1 || Boolean(runDebug?.reasoner_fallback_mode);
    const builderDegraded = Number(runDebug?.builder_degraded || 0) === 1 || Boolean(runDebug?.builder_fallback_mode);
    const degraded = reasonerDegraded || builderDegraded;
    const retrySucceeded = Number(runDebug?.reasoner_retry_policy_succeeded || 0) === 1;
    const isRunFail = String(run?.status || "") === "fail" || run?.ok === false;
    const storageLevel = String(learningStorageHealth?.level || "ok");
    const storageUsagePct = Math.round(Number(learningStorageHealth?.usage_ratio || storage?.usage_ratio || 0) * 100);

    const runtimePoints = Math.max(0, knowledgeUpdates + rulesAdded + factsAdded + reuseCount * 2);
    const devPoints = Math.max(0, devOps * 2 + bugsFixed * 2 + regressionsPrevented * 3);
    const qualityPoints = Math.max(0, Math.round(evalScore * 20) + Math.round(Math.max(0, evalDelta) * 100) + Math.min(8, guardPass));
    const stabilityPoints = (degraded ? -8 : 6) + (retrySucceeded ? 3 : 0) - Math.min(10, guardFail * 3) - (isRunFail ? 18 : 0);
    const storagePenalty = storageLevel === "critical" ? 10 : storageLevel === "warn" ? 4 : 0;
    const xpRaw = 18 + runtimePoints + devPoints + qualityPoints + stabilityPoints - storagePenalty;
    const xp = Math.max(0, Math.min(100, xpRaw));

    let rawStatus: "growing" | "steady" | "stalled" | "warn" = "steady";
    if (isRunFail || (degraded && !retrySucceeded) || guardFail > 0) rawStatus = "warn";
    else if (evalDelta > 0.015 || runtimePoints >= 3 || devPoints >= 2 || reuseCount > 0) rawStatus = "growing";
    else if (Math.abs(evalDelta) <= 0.01) rawStatus = "steady";
    else rawStatus = "stalled";

    const recentScoreRows = (Array.isArray(learningRecentChangelog) ? learningRecentChangelog : [])
      .map((row: any, idx: number) => ({
        idx,
        ts: String(row?.ts || ""),
        score: Number(row?.evaluator_score),
      }))
      .filter((row: any) => Number.isFinite(row.score))
      .sort((a: any, b: any) => {
        if (a.ts && b.ts && a.ts !== b.ts) return a.ts < b.ts ? -1 : 1;
        return Number(a.idx) - Number(b.idx);
      });
    const recent3Scores = recentScoreRows.slice(-3);
    const recent3Delta = recent3Scores.length >= 2
      ? Number(recent3Scores[recent3Scores.length - 1].score) - Number(recent3Scores[0].score)
      : null;

    let status = rawStatus;
    let smoothingApplied = false;
    if (rawStatus !== "warn" && typeof recent3Delta === "number" && Number.isFinite(recent3Delta)) {
      if (recent3Delta >= 0.03) {
        if (rawStatus === "stalled") {
          status = "steady";
          smoothingApplied = true;
        } else if (rawStatus === "steady" && (runtimePoints >= 1 || devPoints >= 1 || evalDelta >= -0.01)) {
          status = "growing";
          smoothingApplied = true;
        }
      } else if (recent3Delta <= -0.03) {
        if (rawStatus === "growing" && evalDelta < 0.03) {
          status = "steady";
          smoothingApplied = true;
        } else if (rawStatus === "steady" && evalDelta < -0.005) {
          status = "stalled";
          smoothingApplied = true;
        }
      }
    }

    const toStatusLabel = (s: "growing" | "steady" | "stalled" | "warn") =>
      s === "growing" ? "성장 중" :
      s === "steady" ? "유지 중" :
      s === "stalled" ? "정체" : "주의";

    const statusLabel =
      toStatusLabel(status);

    const reasonParts: string[] = [];
    if (status === "warn") {
      if (isRunFail) reasonParts.push("실행 실패 발생");
      if (degraded) reasonParts.push("저하 응답 감지");
      if (guardFail > 0) reasonParts.push(`가드 실패 ${guardFail}`);
    } else {
      if (typeof evalDelta === "number" && Number.isFinite(evalDelta)) {
        reasonParts.push(`품질 ${evalDelta >= 0 ? "+" : ""}${evalDelta.toFixed(2)}`);
      }
      if (reuseCount > 0) reasonParts.push(`재사용 ${reuseCount}회`);
      if (knowledgeUpdates > 0) reasonParts.push(`지식 업데이트 +${knowledgeUpdates}`);
      if (devOps > 0 || bugsFixed > 0 || regressionsPrevented > 0) {
        reasonParts.push(`개발 개선 신호 +${devOps + bugsFixed + regressionsPrevented}`);
      }
      if (reasonParts.length === 0) reasonParts.push("변화는 작지만 안정적으로 유지 중");
    }
    if (retrySucceeded) reasonParts.push("자동 재시도 복구 성공");
    if (typeof recent3Delta === "number" && Number.isFinite(recent3Delta)) {
      reasonParts.push(`최근3턴 ${recent3Delta >= 0 ? "+" : ""}${recent3Delta.toFixed(2)}`);
    }
    if (smoothingApplied && rawStatus !== status) {
      reasonParts.push(`완화 적용(${rawStatus}→${status})`);
    }
    if (storageLevel === "warn" || storageLevel === "critical") {
      reasonParts.push(`저장공간 ${storageUsagePct}%`);
    }

    const badges: string[] = [];
    if (reuseCount >= 2) badges.push("기억 재사용");
    if (knowledgeUpdates + rulesAdded + factsAdded >= 2) badges.push("런타임 학습");
    if (devOps > 0 || bugsFixed > 0 || regressionsPrevented > 0) badges.push("개발 개선");
    if (retrySucceeded) badges.push("자동 복구 성공");
    if (Number(evalDelta) >= 0.03) badges.push("품질 상승");
    if (latestCompaction?.compacted) badges.push("로그 정리");
    if (storageLevel === "critical") badges.push("저장공간 위험");

    const barColor =
      status === "warn" ? "#dc2626" :
      status === "growing" ? "#059669" :
      status === "stalled" ? "#d97706" : "#4a4744";

    return {
      ready: Boolean(run || growthReport || learningSnapshot),
      status,
      rawStatus,
      smoothingApplied,
      statusLabel,
      rawStatusLabel: toStatusLabel(rawStatus),
      reason: reasonParts.slice(0, 3).join(" · "),
      xp,
      runtimePoints,
      devPoints,
      qualityPoints,
      stabilityPoints,
      evalScore,
      evalDelta,
      recent3Delta,
      degraded,
      retrySucceeded,
      reuseCount,
      knowledgeUpdates,
      devOps,
      storageLevel,
      barColor,
      badges: badges.slice(0, 5),
    };
  }, [run, runDebug, growthReport, learningSnapshot, learningStorageHealth, latestCompaction, learningRecentChangelog]);
  const devAssistRecoverActions = useMemo(
    () => (Array.isArray(devAssistRecoverResult?.actions_taken) ? devAssistRecoverResult!.actions_taken! : []),
    [devAssistRecoverResult]
  );
  const devAssistApplyTx = useMemo(
    () => (devAssistApplyResult?.tx && typeof devAssistApplyResult.tx === "object" ? devAssistApplyResult.tx : null),
    [devAssistApplyResult]
  );
  const devAssistApplyTxId = useMemo(() => String(devAssistApplyTx?.tx_id || ""), [devAssistApplyTx]);
  const devAssistRecentApplyEvents = useMemo(
    () => (Array.isArray(devAssistHistory?.apply_events) ? devAssistHistory!.apply_events! : []),
    [devAssistHistory]
  );
  const devAssistCurrentTxHistory = useMemo(() => {
    if (!devAssistApplyTxId) return [] as any[];
    return devAssistRecentApplyEvents.filter((e: any) => String(e?.payload?.tx_id || "") === devAssistApplyTxId);
  }, [devAssistRecentApplyEvents, devAssistApplyTxId]);
  const devAssistFilteredApplyEvents = useMemo(() => {
    const rows = devAssistRecentApplyEvents.slice(-40).reverse();
    if (devAssistHistoryFilter === "all") return rows;
    if (devAssistHistoryFilter === "apply") return rows.filter((e: any) => String(e?.event_type || "") === "apply");
    if (devAssistHistoryFilter === "rollback") return rows.filter((e: any) => String(e?.event_type || "") === "rollback");
    if (devAssistHistoryFilter === "current_tx" && devAssistApplyTxId) {
      return rows.filter((e: any) => String(e?.payload?.tx_id || "") === devAssistApplyTxId);
    }
    return rows;
  }, [devAssistRecentApplyEvents, devAssistHistoryFilter, devAssistApplyTxId]);
  const startupAdvisorMetrics = useMemo(
    () => (startupAdvisor?.metrics && typeof startupAdvisor.metrics === "object" ? startupAdvisor.metrics : null),
    [startupAdvisor]
  );
  const startupAdvisorOpsSignals = useMemo(() => {
    if (!startupAdvisorMetrics) return [] as string[];
    const out: string[] = [];
    const timeoutRate = Number(startupAdvisorMetrics?.ops_timeout_rate || 0);
    const failRate = Number(startupAdvisorMetrics?.ops_fail_rate || 0);
    const p95Total = startupAdvisorMetrics?.ops_p95_total_ms;
    const p95Reasoner = startupAdvisorMetrics?.ops_p95_reasoner_ms;
    const dqgWarn = Number(startupAdvisorMetrics?.ops_dqg_warning_total || 0);
    if (timeoutRate > 0) out.push(`timeout ${Math.round(timeoutRate * 100)}%`);
    if (failRate > 0) out.push(`fail ${Math.round(failRate * 100)}%`);
    if (Number.isFinite(Number(p95Total)) && Number(p95Total) > 0) out.push(`p95 total ${Number(p95Total)}ms`);
    if (Number.isFinite(Number(p95Reasoner)) && Number(p95Reasoner) > 0) out.push(`p95 reasoner ${Number(p95Reasoner)}ms`);
    if (dqgWarn > 0) out.push(`DQG warn ${dqgWarn}`);
    return out.slice(0, 5);
  }, [startupAdvisorMetrics]);
  const startupAdvisorDevAssistSignals = useMemo(() => {
    if (!startupAdvisorMetrics) return [] as string[];
    const out: string[] = [];
    const recoverRuns = Number(startupAdvisorMetrics?.devassist_recover_runs || 0);
    const softRecover = Number(startupAdvisorMetrics?.devassist_lm_soft_recover_runs || 0);
    const cooldowns = Number(startupAdvisorMetrics?.devassist_lm_load_cooldown_blocks || 0);
    const loadFails = Number(startupAdvisorMetrics?.devassist_lm_load_fail_events || 0);
    const actionCounts = startupAdvisorMetrics?.devassist_recover_action_counts || {};
    const loadAttempts = Number((typeof actionCounts === "object" ? actionCounts?.load_lmstudio_models : 0) || 0);
    if (recoverRuns > 0) out.push(`recover ${recoverRuns}회`);
    if (softRecover > 0) out.push(`soft recover ${softRecover}회`);
    if (loadAttempts > 0) out.push(`model load ${loadAttempts}회`);
    if (cooldowns > 0) out.push(`cooldown ${cooldowns}회`);
    if (loadFails > 0) out.push(`load fail ${loadFails}회`);
    return out.slice(0, 5);
  }, [startupAdvisorMetrics]);
  const startupAdvisorOtherCandidates = useMemo(() => {
    const rows = Array.isArray(startupAdvisor?.candidates) ? startupAdvisor!.candidates! : [];
    const topTool = String(startupAdvisor?.recommendation?.tool || "");
    const now = Date.now();
    return rows
      .filter((r) => String(r?.tool || "") !== topTool)
      .filter((r) => {
        const tool = String(r?.tool || "");
        if (!tool) return true;
        const hiddenUntil = Number(startupAdvisorCandidateHiddenUntil[tool] || 0);
        return !(hiddenUntil > now);
      })
      .slice(0, 3);
  }, [startupAdvisor, startupAdvisorCandidateHiddenUntil]);
  const startupAdvisorHiddenCandidateCount = useMemo(() => {
    const rows = Array.isArray(startupAdvisor?.candidates) ? startupAdvisor!.candidates! : [];
    const topTool = String(startupAdvisor?.recommendation?.tool || "");
    const now = Date.now();
    const hiddenTools = new Set<string>();
    rows.forEach((r) => {
      const tool = String(r?.tool || "");
      if (!tool || tool === topTool) return;
      const hiddenUntil = Number(startupAdvisorCandidateHiddenUntil[tool] || 0);
      if (hiddenUntil > now) hiddenTools.add(tool);
    });
    return hiddenTools.size;
  }, [startupAdvisor, startupAdvisorCandidateHiddenUntil]);
  const startupAdvisorHiddenCandidates = useMemo(() => {
    const rows = Array.isArray(startupAdvisor?.candidates) ? startupAdvisor!.candidates! : [];
    const topTool = String(startupAdvisor?.recommendation?.tool || "");
    const now = Date.now();
    const out: Array<{ tool: string; title: string; hidden_for_sec: number }> = [];
    const seen = new Set<string>();
    rows.forEach((r) => {
      const tool = String(r?.tool || "");
      if (!tool || tool === topTool || seen.has(tool)) return;
      const hiddenUntil = Number(startupAdvisorCandidateHiddenUntil[tool] || 0);
      if (!(hiddenUntil > now)) return;
      seen.add(tool);
      out.push({
        tool,
        title: String(r?.title || tool),
        hidden_for_sec: Math.max(1, Math.ceil((hiddenUntil - now) / 1000)),
      });
    });
    return out.slice(0, 4);
  }, [startupAdvisor, startupAdvisorCandidateHiddenUntil]);
  const opsMonitorMetrics = useMemo(
    () => (opsMetrics?.ops_monitor && typeof opsMetrics.ops_monitor === "object" ? opsMetrics.ops_monitor : null),
    [opsMetrics]
  );
  const opsEmergenceMetrics = useMemo(
    () => (opsMonitorMetrics?.emergence && typeof opsMonitorMetrics.emergence === "object" ? opsMonitorMetrics.emergence : null),
    [opsMonitorMetrics]
  );
  const opsV34Metrics = useMemo(
    () => (opsMetrics?.v34 && typeof opsMetrics.v34 === "object" ? opsMetrics.v34 : null),
    [opsMetrics]
  );
  const opsLatestV34Job = useMemo(() => {
    const rows = Array.isArray(opsV34Metrics?.latest) ? opsV34Metrics!.latest! : [];
    return rows.length && rows[0] && typeof rows[0] === "object" ? rows[0] : null;
  }, [opsV34Metrics]);
  const opsLatestEmergence = useMemo(
    () => (opsEmergenceMetrics?.latest && typeof opsEmergenceMetrics.latest === "object" ? opsEmergenceMetrics.latest : null),
    [opsEmergenceMetrics]
  );
  const opsLatestEvent = useMemo(
    () => (opsMonitorMetrics?.latest_event && typeof opsMonitorMetrics.latest_event === "object" ? opsMonitorMetrics.latest_event : null),
    [opsMonitorMetrics]
  );
  const opsLatestEmergenceStage = useMemo(
    () => (opsLatestEmergence?.stage_timings_ms && typeof opsLatestEmergence.stage_timings_ms === "object" ? opsLatestEmergence.stage_timings_ms : null),
    [opsLatestEmergence]
  );
  const opsLatestEmergenceSummaryBadges = useMemo(() => {
    if (!opsLatestEmergence) return [] as string[];
    const out: string[] = [];
    const mode = String(opsLatestEmergence?.context_mode || "");
    const strategy = String(opsLatestEmergence?.map_reduce_strategy || "");
    const selected = opsLatestEmergence?.news_count_selected ?? opsLatestEmergence?.news_count;
    const harvested = opsLatestEmergence?.news_count_harvested;
    if (mode) out.push(`mode ${mode}`);
    if (strategy) out.push(`strategy ${strategy}`);
    if (Number.isFinite(Number(selected))) out.push(`news sel ${Number(selected)}`);
    if (Number.isFinite(Number(harvested))) out.push(`harvest ${Number(harvested)}`);
    if (Number(opsLatestEmergence?.audit_skipped || 0) > 0) out.push("audit skipped");
    return out.slice(0, 5);
  }, [opsLatestEmergence]);
  const opsP95Pairs = useMemo(() => {
    const row = opsEmergenceMetrics?.p95_ms;
    if (!row || typeof row !== "object") return [] as Array<[string, number]>;
    return Object.entries(row)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v) && v > 0)
      .sort((a, b) => b[1] - a[1]);
  }, [opsEmergenceMetrics]);
  const opsP95ByStage = useMemo(() => {
    const row = opsEmergenceMetrics?.p95_ms;
    if (!row || typeof row !== "object") return {} as Record<string, number>;
    const out: Record<string, number> = {};
    for (const [k, v] of Object.entries(row)) {
      const n = Number(v);
      if (Number.isFinite(n) && n > 0) out[String(k)] = n;
    }
    return out;
  }, [opsEmergenceMetrics]);
  const opsBottleneckP95 = useMemo(
    () => (opsP95Pairs.length ? { key: opsP95Pairs[0][0], ms: opsP95Pairs[0][1] } : null),
    [opsP95Pairs]
  );
  const opsLlmP95ByKey = useMemo(() => {
    const row = opsEmergenceMetrics?.llm_p95_ms;
    if (!row || typeof row !== "object") return {} as Record<string, number>;
    const out: Record<string, number> = {};
    for (const [k, v] of Object.entries(row)) {
      const n = Number(v);
      if (Number.isFinite(n) && n > 0) out[String(k)] = n;
    }
    return out;
  }, [opsEmergenceMetrics]);
  const opsContextModeTop = useMemo(() => {
    const row = opsEmergenceMetrics?.context_mode_counts;
    if (!row || typeof row !== "object") return [] as string[];
    return Object.entries(row)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v) && v > 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([k, v]) => `${k}:${v}`);
  }, [opsEmergenceMetrics]);
  const opsLlmP95Pairs = useMemo(() => {
    return Object.entries(opsLlmP95ByKey)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v) && v > 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5);
  }, [opsLlmP95ByKey]);
  const opsHealthBadges = useMemo(() => {
    if (!opsEmergenceMetrics) return [] as Array<{ kind: "ok" | "warn" | "err"; text: string }>;
    const out: Array<{ kind: "ok" | "warn" | "err"; text: string }> = [];
    const failRate = Number(opsEmergenceMetrics?.fail_rate || 0);
    const timeoutRate = Number(opsEmergenceMetrics?.timeout_rate || 0);
    const p95Total = Number(opsEmergenceMetrics?.p95_ms?.total || 0);
    const p95Reasoner = Number(opsEmergenceMetrics?.p95_ms?.reasoner || 0);
    const dqgErr = Number(opsEmergenceMetrics?.dqg_error_total || 0);
    const dqgWarn = Number(opsEmergenceMetrics?.dqg_warning_total || 0);
    const runs = Number(opsEmergenceMetrics?.runs || 0);
    if (runs <= 0) return [{ kind: "warn", text: "데이터 부족" }];
    if (timeoutRate >= 0.2) out.push({ kind: "err", text: `timeout 높음 ${Math.round(timeoutRate * 100)}%` });
    else if (timeoutRate > 0) out.push({ kind: "warn", text: `timeout ${Math.round(timeoutRate * 100)}%` });
    if (failRate >= 0.2) out.push({ kind: "err", text: `fail 높음 ${Math.round(failRate * 100)}%` });
    else if (failRate > 0) out.push({ kind: "warn", text: `fail ${Math.round(failRate * 100)}%` });
    if (p95Total >= 420000) out.push({ kind: "err", text: `p95 total 위험 ${p95Total}ms` });
    else if (p95Total >= 240000) out.push({ kind: "warn", text: `p95 total 높음 ${p95Total}ms` });
    if (p95Reasoner >= 180000) out.push({ kind: "warn", text: `p95 reasoner 높음 ${p95Reasoner}ms` });
    if (dqgErr > 0) out.push({ kind: "err", text: `DQG err ${dqgErr}` });
    else if (dqgWarn > 0) out.push({ kind: "warn", text: `DQG warn ${dqgWarn}` });
    if (out.length === 0) out.push({ kind: "ok", text: "운영 신호 안정" });
    return out.slice(0, 4);
  }, [opsEmergenceMetrics]);
  const opsRecommendedActions = useMemo(() => {
    const out: Array<{ id: string; label: string; description: string }> = [];
    if (!opsEmergenceMetrics) return out;
    const failRate = Number(opsEmergenceMetrics?.fail_rate || 0);
    const timeoutRate = Number(opsEmergenceMetrics?.timeout_rate || 0);
    const p95Total = Number(opsEmergenceMetrics?.p95_ms?.total || 0);
    const dqgWarn = Number(opsEmergenceMetrics?.dqg_warning_total || 0);
    const dqgErr = Number(opsEmergenceMetrics?.dqg_error_total || 0);
    if (failRate > 0 || timeoutRate > 0 || dqgWarn > 0 || dqgErr > 0) {
      out.push({ id: "devassist_diag", label: "1단계 상태 진단 새로고침", description: "최근 실패/경고 원인 분류 확인" });
    }
    if (timeoutRate >= 0.1 || failRate >= 0.1 || p95Total >= 300000) {
      out.push({ id: "lm_probe", label: "2단계 LM Studio 상태 확인", description: "연결/모델 로드 상태 확인" });
    }
    if ((timeoutRate >= 0.1 || failRate >= 0.1) && p95Total >= 300000) {
      out.push({ id: "lm_load", label: "2단계 LM 모델 다시 로드", description: "누락 configured 모델 로드" });
    }
    return out.slice(0, 3);
  }, [opsEmergenceMetrics]);
  const opsStrategyTop = useMemo(() => {
    const row = opsEmergenceMetrics?.map_reduce_strategy_counts;
    if (!row || typeof row !== "object") return [] as string[];
    return Object.entries(row)
      .map(([k, v]) => [k, Number(v)] as [string, number])
      .filter(([, v]) => Number.isFinite(v) && v > 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([k, v]) => `${k}:${v}`);
  }, [opsEmergenceMetrics]);
  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem(STARTUP_ADVISOR_HIDDEN_CANDIDATES_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return;
      const now = Date.now();
      const next: Record<string, number> = {};
      for (const [k, v] of Object.entries(parsed as Record<string, any>)) {
        const ms = Number(v);
        if (k && Number.isFinite(ms) && ms > now) next[k] = ms;
      }
      if (Object.keys(next).length > 0) setStartupAdvisorCandidateHiddenUntil(next);
    } catch {}
  }, []);
  useEffect(() => {
    try {
      const now = Date.now();
      const next: Record<string, number> = {};
      for (const [k, v] of Object.entries(startupAdvisorCandidateHiddenUntil)) {
        const ms = Number(v);
        if (k && Number.isFinite(ms) && ms > now) next[k] = ms;
      }
      if (Object.keys(next).length === 0) {
        window.sessionStorage.removeItem(STARTUP_ADVISOR_HIDDEN_CANDIDATES_STORAGE_KEY);
      } else {
        window.sessionStorage.setItem(STARTUP_ADVISOR_HIDDEN_CANDIDATES_STORAGE_KEY, JSON.stringify(next));
      }
    } catch {}
  }, [startupAdvisorCandidateHiddenUntil]);
  useEffect(() => {
    if (Object.keys(startupAdvisorCandidateHiddenUntil).length === 0) return;
    const timer = window.setInterval(() => {
      const now = Date.now();
      setStartupAdvisorCandidateHiddenUntil((prev) => {
        let changed = false;
        const next: Record<string, number> = {};
        for (const [k, v] of Object.entries(prev)) {
          const ms = Number(v);
          if (k && Number.isFinite(ms) && ms > now) {
            next[k] = ms;
          } else {
            changed = true;
          }
        }
        return changed ? next : prev;
      });
    }, 15000);
    return () => window.clearInterval(timer);
    }, [startupAdvisorCandidateHiddenUntil]);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_MODE_HISTORY_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return;
      const rows: InvestmentModeRunRecord[] = parsed
        .filter((x) => x && typeof x === "object")
        .map((x: any) => ({
          id: String(x.id || `inv_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`),
          mode: (["discovery", "execution", "verification"].includes(String(x.mode)) ? String(x.mode) : "discovery") as InvestmentOperatingMode,
          label: String(x.label || ""),
          status: (["running", "pass", "fail"].includes(String(x.status)) ? String(x.status) : "fail") as "running" | "pass" | "fail",
          startedAt: Number(x.startedAt || Date.now()),
          finishedAt: Number.isFinite(Number(x.finishedAt)) ? Number(x.finishedAt) : undefined,
          sourceLabel: String(x.sourceLabel || ""),
          intent: String(x.intent || ""),
          issueHint: String(x.issueHint || ""),
        }))
        .slice(0, 30);
      setInvestmentModeHistory(rows);
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem(INVESTMENT_MODE_HISTORY_STORAGE_KEY, JSON.stringify(investmentModeHistory.slice(0, 30)));
    } catch {}
  }, [investmentModeHistory]);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_CANDIDATE_BOARD_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      const rows = normalizeInvestmentCandidateRowsForClient(parsed);
      setInvestmentCandidates(rows);
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem(INVESTMENT_CANDIDATE_BOARD_STORAGE_KEY, JSON.stringify(investmentCandidates.slice(0, 100)));
    } catch {}
  }, [investmentCandidates]);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_AUTO_JUDGE_RULES_STORAGE_KEY);
      if (!raw) return;
      setInvestmentAutoJudgeRules(normalizeInvestmentAutoJudgeRules(JSON.parse(raw)));
    } catch {}
  }, []);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_AUTO_JUDGE_RULE_HISTORY_STORAGE_KEY);
      if (!raw) return;
      setInvestmentRuleAppliedHistory(normalizeInvestmentRuleAppliedHistoryForClient(JSON.parse(raw)));
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem(INVESTMENT_AUTO_JUDGE_RULES_STORAGE_KEY, JSON.stringify(investmentAutoJudgeRules));
    } catch {}
  }, [investmentAutoJudgeRules]);
  useEffect(() => {
    try {
      window.localStorage.setItem(
        INVESTMENT_AUTO_JUDGE_RULE_HISTORY_STORAGE_KEY,
        JSON.stringify(investmentRuleAppliedHistory.slice(0, 200))
      );
    } catch {}
  }, [investmentRuleAppliedHistory]);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_PERFORMANCE_LOOKBACK_STORAGE_KEY);
      const v = String(raw || "");
      if (v === "all" || v === "7d" || v === "30d") {
        setInvestmentPerformanceLookback(v as InvestmentPerformanceLookback);
      }
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem(INVESTMENT_PERFORMANCE_LOOKBACK_STORAGE_KEY, investmentPerformanceLookback);
    } catch {}
  }, [investmentPerformanceLookback]);
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(INVESTMENT_DISCOVERY_AUTO_EXTRACT_MODE_STORAGE_KEY);
      const v = String(raw || "");
      if (["off", "preview", "discovered", "verifying", "watch"].includes(v)) {
        setInvestmentDiscoveryAutoExtractMode(v as InvestmentDiscoveryAutoExtractMode);
      }
    } catch {}
  }, []);
  useEffect(() => {
    try {
      window.localStorage.setItem(INVESTMENT_DISCOVERY_AUTO_EXTRACT_MODE_STORAGE_KEY, investmentDiscoveryAutoExtractMode);
    } catch {}
  }, [investmentDiscoveryAutoExtractMode]);

  function updateInvestmentAutoJudgeRuleList(
    group: "verification" | "execution",
    key: "verified" | "watch" | "rejected" | "execution_ready",
    text: string
  ) {
    const parsed = parseKeywordEditorValue(text);
    setInvestmentAutoJudgeRules((prev) => {
      if (group === "verification") {
        if (key === "execution_ready") return prev;
        return {
          ...prev,
          verification: {
            ...prev.verification,
            [key]: parsed,
          },
        };
      }
      if (key === "verified") return prev;
      return {
        ...prev,
        execution: {
          ...prev.execution,
          [key]: parsed,
        },
      };
    });
  }

  function resetInvestmentAutoJudgeRules() {
    setInvestmentAutoJudgeRules(DEFAULT_INVESTMENT_AUTO_JUDGE_RULES);
    setInvestmentRuleAppliedHistory([]);
    log("자동판독 규칙 사전을 기본값으로 초기화했습니다.");
  }

  function hasInvestmentAutoJudgeRuleKeyword(
    rules: InvestmentAutoJudgeRules,
    mode: "verification" | "execution",
    target: "verified" | "watch" | "rejected" | "execution_ready",
    phrase: string
  ): boolean {
    const kw = String(phrase || "").trim().toLowerCase();
    if (!kw) return true;
    const list =
      mode === "verification"
        ? (target === "execution_ready" ? [] : ((rules.verification as any)[target] || []))
        : (target === "verified" ? [] : ((rules.execution as any)[target] || []));
    return Array.isArray(list) && list.some((x: any) => String(x || "").trim().toLowerCase() === kw);
  }

  function withAddedInvestmentAutoJudgeRuleKeyword(
    rules: InvestmentAutoJudgeRules,
    mode: "verification" | "execution",
    target: "verified" | "watch" | "rejected" | "execution_ready",
    phrase: string
  ): { next: InvestmentAutoJudgeRules; added: boolean } {
    const kw = String(phrase || "").trim();
    if (!kw) return { next: rules, added: false };
    if (hasInvestmentAutoJudgeRuleKeyword(rules, mode, target, kw)) return { next: rules, added: false };
    if (mode === "verification") {
      if (target === "execution_ready") return { next: rules, added: false };
      const current = normalizeKeywordList((rules.verification as any)[target] || []);
      return {
        added: true,
        next: {
          ...rules,
          verification: {
            ...rules.verification,
            [target]: normalizeKeywordList([...current, kw]),
          },
        },
      };
    }
    if (target === "verified") return { next: rules, added: false };
    const current = normalizeKeywordList((rules.execution as any)[target] || []);
    return {
      added: true,
      next: {
        ...rules,
        execution: {
          ...rules.execution,
          [target]: normalizeKeywordList([...current, kw]),
        },
      },
    };
  }

  function withRemovedInvestmentAutoJudgeRuleKeyword(
    rules: InvestmentAutoJudgeRules,
    mode: "verification" | "execution",
    target: "verified" | "watch" | "rejected" | "execution_ready",
    phrase: string
  ): { next: InvestmentAutoJudgeRules; removed: boolean } {
    const kw = String(phrase || "").trim().toLowerCase();
    if (!kw) return { next: rules, removed: false };
    if (mode === "verification") {
      if (target === "execution_ready") return { next: rules, removed: false };
      const current = normalizeKeywordList((rules.verification as any)[target] || []);
      const filtered = current.filter((x) => String(x || "").trim().toLowerCase() !== kw);
      if (filtered.length === current.length) return { next: rules, removed: false };
      return {
        removed: true,
        next: {
          ...rules,
          verification: { ...rules.verification, [target]: filtered },
        },
      };
    }
    if (target === "verified") return { next: rules, removed: false };
    const current = normalizeKeywordList((rules.execution as any)[target] || []);
    const filtered = current.filter((x) => String(x || "").trim().toLowerCase() !== kw);
    if (filtered.length === current.length) return { next: rules, removed: false };
    return {
      removed: true,
      next: {
        ...rules,
        execution: { ...rules.execution, [target]: filtered },
      },
    };
  }

  function appendInvestmentAutoJudgeRuleKeyword(
    mode: "verification" | "execution",
    target: "verified" | "watch" | "rejected" | "execution_ready",
    phrase: string
  ) {
    const kw = String(phrase || "").trim();
    if (!kw) return;
    let added = false;
    setInvestmentAutoJudgeRules((prev) => {
      const res = withAddedInvestmentAutoJudgeRuleKeyword(prev, mode, target, kw);
      added = res.added;
      return res.next;
    });
    if (added) {
      setInvestmentRuleAppliedHistory((prev) =>
        [{ mode, target, phrase: kw, appliedAt: Date.now() }, ...prev].slice(0, 30)
      );
      log(`자동판독 규칙 추가: ${mode}.${target} += ${kw}`);
    }
  }

  function applyInvestmentAutoJudgeRuleSuggestionsBatch(suggestions: InvestmentRuleSuggestion[], limit = 3) {
    const targetRows = suggestions.slice(0, Math.max(1, Math.min(limit, 20)));
    if (targetRows.length === 0) {
      log("규칙 일괄 적용 보류: 제안 후보가 없습니다.");
      return;
    }
    const applied: InvestmentRuleAppliedRecord[] = [];
    setInvestmentAutoJudgeRules((prev) => {
      let next = prev;
      for (const s of targetRows) {
        const res = withAddedInvestmentAutoJudgeRuleKeyword(next, s.mode, s.target, s.phrase);
        if (res.added) {
          next = res.next;
          applied.push({ mode: s.mode, target: s.target, phrase: s.phrase, appliedAt: Date.now() });
        }
      }
      return next;
    });
    if (applied.length > 0) {
      setInvestmentRuleAppliedHistory((prev) => [...applied, ...prev].slice(0, 30));
      log(`자동판독 규칙 제안 일괄 적용: ${applied.length}건`);
    } else {
      log("자동판독 규칙 제안 일괄 적용: 신규 추가 없음");
    }
  }

  function undoLastInvestmentAutoJudgeRuleAddition() {
    const latest = investmentRuleAppliedHistory[0];
    if (!latest) {
      log("규칙 되돌리기 보류: 최근 추가 기록이 없습니다.");
      return;
    }
    let removed = false;
    setInvestmentAutoJudgeRules((prev) => {
      const res = withRemovedInvestmentAutoJudgeRuleKeyword(prev, latest.mode, latest.target, latest.phrase);
      removed = res.removed;
      return res.next;
    });
    if (removed) {
      setInvestmentRuleAppliedHistory((prev) => prev.slice(1));
      log(`자동판독 규칙 되돌리기: ${latest.mode}.${latest.target} -= ${latest.phrase}`);
    } else {
      setInvestmentRuleAppliedHistory((prev) => prev.slice(1));
      log(`자동판독 규칙 되돌리기 스킵: 이미 없음 (${latest.mode}.${latest.target} ${latest.phrase})`);
    }
  }

  function log(line: string) {
    setLogs((p) => [`${new Date().toLocaleTimeString()}  ${line}`, ...p].slice(0, 200));
  }

  async function refreshLatestResults() {
    try {
      const r = await safeFetch(`${apiBase}/results/latest`);
      setLatestResults(r?.latest || null);
    } catch (e: any) {
      log(`RESULTS FAIL: ${String(e?.message || e)}`);
    }
  }

  async function refreshV34RunLatest(silent = true) {
    try {
      const r = (await safeFetch(`${apiBase}/v34/run/latest`)) as V34RunLatestResponse;
      setV34RunLatestMeta(r || null);
      if (r?.latest) setV34Job(r.latest);
      if (!silent) {
        const st = String(r?.summary?.active?.status || r?.summary?.latest_terminal?.status || r?.latest?.status || "N/A");
        log(`V34 STATUS REFRESH: ${st}`);
      }
    } catch (e: any) {
      if (!silent) log(`V34 STATUS FAIL: ${String(e?.message || e)}`);
    }
  }

  async function refreshKnowledgeAudit(silent = true) {
    try {
      if (!silent) setKnowledgeAuditBusy(true);
      setKnowledgeAuditError("");
      const r = (await safeFetch(`${apiBase}/api/devassist/knowledge_audit`)) as DevAssistKnowledgeAuditResponse;
      setKnowledgeAudit(r || null);
      if (!silent) {
        const s = r?.summary;
        log(
          `KNOWLEDGE AUDIT: ${String(r?.status || "ok").toUpperCase()} / lenses=${Number(s?.lenses_count || 0)} / mem_dialogues=${Number(s?.memory_dialogues_count || 0)} / v34_snapshots=${Number(s?.vault_v34_snapshots || 0)}`
        );
      }
    } catch (e: any) {
      const msg = String(e?.message || e);
      setKnowledgeAuditError(msg);
      if (!silent) log(`KNOWLEDGE AUDIT FAIL: ${msg}`);
    } finally {
      if (!silent) setKnowledgeAuditBusy(false);
    }
  }

  async function refreshLearningStatus(silent = true) {
    try {
      if (!silent) setLearningStatusBusy(true);
      const r = (await safeFetch(`${apiBase}/api/learning/status`, { method: "GET", timeoutMs: 15000 })) as LearningStatusResponse;
      setLearningStatus(r);
    } catch (e: any) {
      if (!silent) log(`LEARNING STATUS FAIL: ${String(e?.message || e)}`);
    } finally {
      if (!silent) setLearningStatusBusy(false);
    }
  }

  async function runLearningCompact(force = false): Promise<GuidedActionExecResult> {
    try {
      setLearningCompactBusy(true);
      const keepRecent = Math.max(50, Math.min(5000, Number(learningCompactKeepRecent || 300)));
      if (force) {
        const preview = (await safeFetch(`${apiBase}/api/learning/compact`, {
          method: "POST",
          timeoutMs: 15000,
          body: JSON.stringify({ preview: true, force: true, keep_recent_events: keepRecent }),
        })) as LearningCompactResponse;
        const p = preview?.result?.preview || preview?.result || {};
        const eligible = Number(p?.eligible_rows || 0);
        const estBytes = Number(p?.estimated_archive_bytes || 0);
        const remain = Number(p?.remaining_events || 0);
        const ok = window.confirm(
          `강제 정리를 실행할까요?\n\narchive 예정: ${eligible} events (${formatBytes(estBytes)})\n유지 상세 이벤트: ${remain} (keep=${keepRecent})\n\n(오래된 상세 이벤트는 archive로 이동됩니다)`
        );
        if (!ok) {
          log("LEARNING COMPACT CANCELLED: user cancelled force compact");
          return { ok: false, message: "사용자 취소" };
        }
      }
      const r = (await safeFetch(`${apiBase}/api/learning/compact`, {
        method: "POST",
        timeoutMs: 30000,
        body: JSON.stringify(force ? { force: true, keep_recent_events: keepRecent } : { force: false }),
      })) as LearningCompactResponse;
      if (r?.status) setLearningStatus(r.status);
      const res = r?.result || {};
      if (res?.compacted) {
        log(`LEARNING COMPACT: archived=${Number(res?.archived_rows || 0)} rows / ${formatBytes(Number(res?.archived_bytes || 0))} / remain=${Number(res?.remaining_events || 0)}`);
        return { ok: true, message: `archive ${Number(res?.archived_rows || 0)}건` };
      } else {
        const reason = String(res?.reason || (Array.isArray(res?.reasons) ? res.reasons.join(",") : "no-op"));
        log(`LEARNING COMPACT SKIP: ${reason}`);
        return { ok: true, message: `정리 불필요` };
      }
    } catch (e: any) {
      const msg = String(e?.message || e);
      log(`LEARNING COMPACT FAIL: ${msg}`);
      return { ok: false, message: msg };
    } finally {
      setLearningCompactBusy(false);
      refreshLearningStatus(true);
    }
  }

  function openLatest(kind: keyof LatestResults) {
    const url = buildApiOpenUrl(`/results/open?kind=${encodeURIComponent(String(kind))}`);
    window.open(url, "_blank");
  }

  async function refreshStartupAdvisor(silent = true) {
    try {
      if (!silent) setStartupAdvisorBusy(true);
      const r = (await safeFetch(`${apiBase}/startup/advisor`, { method: "GET", timeoutMs: 15000 })) as StartupAdvisorResponse;
      setStartupAdvisor(r);
      const rec = r?.recommendation;
      if (rec?.tool) {
        log(`ADVISOR: ${rec.tool} (priority=${rec.priority ?? "-"})`);
      }
    } catch (e: any) {
      if (!silent) log(`ADVISOR FAIL: ${String(e?.message || e)}`);
    } finally {
      if (!silent) setStartupAdvisorBusy(false);
    }
  }

  async function actStartupAdvisor(
    action: "snooze_today" | "snooze_7d" | "mute_tool" | "dismiss_once",
    toolOverride?: string | null
  ) {
    const tool = String(toolOverride || startupAdvisor?.recommendation?.tool || "");
    if (!tool) return;
    const pendingLabel =
      action === "snooze_today"
        ? "오늘 숨기기 처리 중..."
        : action === "snooze_7d"
          ? "7일 후 설정 중..."
          : action === "mute_tool"
            ? "툴 숨김 처리 중..."
            : "처리 중...";
    setStartupAdvisorToolActionPendingFeedback((prev) => ({ ...prev, [tool]: pendingLabel }));
    setStartupAdvisorBusy(true);
    try {
      await safeFetch(`${apiBase}/startup/advisor/action`, {
        method: "POST",
        body: JSON.stringify({ action, tool }),
        timeoutMs: 15000,
      });
      const actionLabel =
        action === "snooze_today"
          ? "오늘 숨김 처리됨"
          : action === "snooze_7d"
            ? "7일 후 재알림 설정됨"
            : action === "mute_tool"
              ? "이 툴 숨김 처리됨"
              : "처리됨";
      setStartupAdvisorToolActionErrorFeedback((prev) => {
        if (!(tool in prev)) return prev;
        const next = { ...prev };
        delete next[tool];
        return next;
      });
      setStartupAdvisorToolActionFeedback((prev) => ({ ...prev, [tool]: actionLabel }));
      if (action === "snooze_today" || action === "snooze_7d" || action === "mute_tool") {
        const ttlMs = action === "snooze_7d" ? 15 * 60 * 1000 : 5 * 60 * 1000;
        setStartupAdvisorCandidateHiddenUntil((prev) => ({ ...prev, [tool]: Date.now() + ttlMs }));
      }
      window.setTimeout(() => {
        setStartupAdvisorToolActionFeedback((prev) => {
          if (!(tool in prev)) return prev;
          const next = { ...prev };
          delete next[tool];
          return next;
        });
      }, 6000);
      log(`ADVISOR ACTION: ${action} / ${tool}`);
      await refreshStartupAdvisor(true);
    } catch (e: any) {
      const msg = String(e?.message || e || "unknown").slice(0, 80);
      setStartupAdvisorToolActionErrorFeedback((prev) => ({ ...prev, [tool]: `실패: ${msg}` }));
      window.setTimeout(() => {
        setStartupAdvisorToolActionErrorFeedback((prev) => {
          if (!(tool in prev)) return prev;
          const next = { ...prev };
          delete next[tool];
          return next;
        });
      }, 8000);
      log(`ADVISOR ACTION FAIL: ${String(e?.message || e)}`);
    } finally {
      setStartupAdvisorToolActionPendingFeedback((prev) => {
        if (!(tool in prev)) return prev;
        const next = { ...prev };
        delete next[tool];
        return next;
      });
      setStartupAdvisorBusy(false);
    }
  }

  async function refreshDevAssist(silent = true): Promise<GuidedActionExecResult> {
    try {
      if (!silent) setDevAssistBusy(true);
      const r = (await safeFetch(`${apiBase}/api/devassist/diagnose`, {
        method: "GET",
        timeoutMs: 20000,
      })) as DevAssistDiagResponse;
      setDevAssist(r);
      if (!silent) {
        const findingCount = Array.isArray(r?.findings) ? r.findings.length : 0;
        log(`DEVASSIST: diagnose loaded (${findingCount} findings)`);
      }
      return { ok: true, message: !silent ? "진단 완료" : undefined };
    } catch (e: any) {
      const msg = String(e?.message || e);
      if (!silent) log(`DEVASSIST DIAG FAIL: ${msg}`);
      return { ok: false, message: msg };
    } finally {
      if (!silent) setDevAssistBusy(false);
    }
  }

  async function refreshOpsMetrics(silent = true) {
    try {
      if (!silent) setOpsMetricsBusy(true);
      const r = (await safeFetch(`${apiBase}/api/ops/metrics/latest`, {
        method: "GET",
        timeoutMs: 15000,
      })) as OpsMetricsResponse;
      setOpsMetrics(r);
      setOpsMetricsFetchedAt(new Date().toLocaleTimeString());
      if (!silent) {
        const runs = Number(r?.ops_monitor?.emergence?.runs || 0);
        const fail = Number(r?.ops_monitor?.emergence?.fail_rate || 0);
        log(`OPS METRICS: runs=${runs} fail=${Math.round(fail * 100)}%`);
      }
    } catch (e: any) {
      if (!silent) log(`OPS METRICS FAIL: ${String(e?.message || e)}`);
    } finally {
      if (!silent) setOpsMetricsBusy(false);
    }
  }

  async function runDevAssistRecover(
    action: "auto_safe" | "cleanup_stale_v34" | "probe_lmstudio" | "recover_lmstudio_soft" | "load_lmstudio_models" = "auto_safe",
    dryRun = false
  ): Promise<GuidedActionExecResult> {
    setDevAssistBusy(true);
    try {
      const r = (await safeFetch(`${apiBase}/api/devassist/recover`, {
        method: "POST",
        timeoutMs: 30000,
        body: JSON.stringify({ action, dry_run: dryRun, stale_minutes: 20 }),
      })) as DevAssistRecoverResponse;
      setDevAssistRecoverResult(r);
      if (r?.diagnose) setDevAssist(r.diagnose as DevAssistDiagResponse);
      const cleaned = Array.isArray(r?.actions_taken)
        ? r.actions_taken.find((x: any) => x?.action === "cleanup_stale_v34")?.result?.count ?? 0
        : 0;
      const probeAfter =
        Array.isArray(r?.actions_taken)
          ? (r.actions_taken.find((x: any) => x?.action === "probe_lmstudio_after")?.result
              || r.actions_taken.find((x: any) => x?.action === "probe_lmstudio")?.result)
          : null;
      const loadRes =
        Array.isArray(r?.actions_taken)
          ? r.actions_taken.find((x: any) => x?.action === "load_lmstudio_models")?.result
          : null;
      const lmFlag = probeAfter ? ` / lmstudio=${probeAfter?.reachable ? "UP" : "DOWN"}` : "";
      const loadFlag = loadRes
        ? loadRes?.cooldown_blocked
          ? ` / load_models=COOLDOWN(${Number(loadRes?.cooldown_remaining_sec || 0)}s)`
          : ` / load_models=${Number(loadRes?.load_ok_count || 0)} ok, ${Number(loadRes?.load_fail_count || 0)} fail`
        : "";
      log(`DEVASSIST RECOVER: ${action} / cleaned_v34=${cleaned}${lmFlag}${loadFlag}${dryRun ? " (dry-run)" : ""}`);
      refreshOpsMetrics(true);
      refreshLearningStatus(true);
      return {
        ok: !!(r?.ok ?? true),
        message: probeAfter ? `LM ${probeAfter?.reachable ? "UP" : "DOWN"}` : (r?.status ? String(r.status) : "복구 완료"),
      };
    } catch (e: any) {
      const msg = String(e?.message || e);
      log(`DEVASSIST RECOVER FAIL: ${msg}`);
      return { ok: false, message: msg };
    } finally {
      setDevAssistBusy(false);
    }
  }

  async function runDevAssistSuggest(): Promise<GuidedActionExecResult> {
    setDevAssistSuggestBusy(true);
    setDevAssistSuggestError("");
    try {
      const r = (await safeFetch(`${apiBase}/api/devassist/suggest`, {
        method: "POST",
        timeoutMs: 20000,
        body: JSON.stringify({ mode: "proposal_only" }),
      })) as DevAssistSuggestResponse;
      setDevAssistSuggest(r);
      const cycleId = Date.now();
      const proposals = Array.isArray(r?.l3?.proposals) ? r.l3!.proposals! : [];
      const proposalIds = proposals.map((p: any) => String(p?.proposal_id || "")).filter(Boolean);
      setDevAssistRepairCycleId(cycleId);
      setDevAssistRepairCycleStartedAtMs(cycleId);
      setDevAssistRepairCycleProposalIds(proposalIds);
      setDevAssistPreviewMap({});
      setDevAssistPreviewCycleMap({});
      setDevAssistPreview(null);
      setDevAssistApplyResult(null);
      setDevAssistApplyResultCycleId(0);
      setDevAssistApplyResultCueStatus("");
      const n = proposals.length;
      log(`DEVASSIST L3: proposal_only (${n} proposals)`);
      if (n > 0) {
        setDevAssistPanelCue(`3단계 제안 ${n}건 준비됨 · 입력창 아래 안내를 따라 프리뷰 검증을 진행하세요`);
      } else {
        setDevAssistPanelCue("3단계 제안 없음 (지금은 수정 불필요할 수 있음)");
      }
      await refreshDevAssist(true);
      return { ok: true, message: n > 0 ? `제안 ${n}건` : "제안 없음" };
    } catch (e: any) {
      const msg = String(e?.message || e);
      setDevAssistSuggestError(msg);
      log(`DEVASSIST L3 FAIL: ${msg}`);
      return { ok: false, message: msg };
    } finally {
      setDevAssistSuggestBusy(false);
    }
  }

  async function refreshDevAssistHistory(silent = true) {
    try {
      if (!silent) setDevAssistBusy(true);
      const r = (await safeFetch(`${apiBase}/api/devassist/history`, {
        method: "GET",
        timeoutMs: 15000,
      })) as DevAssistHistoryResponse;
      setDevAssistHistory(r);
    } catch (e: any) {
      if (!silent) log(`DEVASSIST HISTORY FAIL: ${String(e?.message || e)}`);
    } finally {
      if (!silent) setDevAssistBusy(false);
    }
  }

  async function runDevAssistFrontendVerify(
    mode: "quick" | "typecheck" | "build" | "lint" = "quick"
  ): Promise<GuidedActionExecResult> {
    setDevAssistFrontendVerifyBusy(true);
    setDevAssistFrontendVerifyError("");
    setDevAssistFrontendVerifyCodexStatus("idle");
    setDevAssistFrontendVerifyCodexMessage("");
    setDevAssistFrontendVerifyCodexResult(null);
    try {
      const r = (await safeFetch(`${apiBase}/api/devassist/verify_frontend`, {
        method: "POST",
        timeoutMs: 10 * 60 * 1000,
        body: JSON.stringify({ mode, timeout_sec: 480 }),
      })) as DevAssistFrontendVerifyResponse;
      setDevAssistFrontendVerifyResult(r);
      const issueCount = Number(r?.summary?.issue_count || 0);
      const statusLabel = r?.ok ? "PASS" : "FAIL";
      log(`FRONTEND VERIFY(${mode}): ${statusLabel} / issues=${issueCount}`);
      if (!r?.ok && Array.isArray(r?.issues) && r.issues.length > 0) {
        const first = r.issues[0];
        const firstLoc = first?.file
          ? `${first.file}${first?.line ? `:${first.line}${first?.column ? `:${first.column}` : ""}` : ""}`
          : "";
        const firstMsg = String(first?.message || "").slice(0, 100);
        if (firstLoc || firstMsg) {
          setDevAssistPanelCue(`프론트 검증 FAIL · ${[firstLoc, firstMsg].filter(Boolean).join(" · ")}`);
        }
      } else if (!r?.ok) {
        const failSummary = getFrontendVerifyFirstFailSummary(r);
        if (failSummary) {
          setDevAssistPanelCue(`프론트 검증 FAIL · ${failSummary}`);
        }
      } else if (r?.ok) {
        setDevAssistPanelCue("프론트 검증 PASS · 화면에서 바로 결과를 확인하세요 (보통 종료 재실행 불필요)");
      }
      return {
        ok: !!r?.ok,
        message: r?.message || (r?.ok ? "검증 통과" : "검증 실패"),
        data: r as any,
      } as GuidedActionExecResult;
    } catch (e: any) {
      const msg = String(e?.message || e);
      setDevAssistFrontendVerifyError(msg);
      log(`FRONTEND VERIFY FAIL: ${msg}`);
      return { ok: false, message: msg };
    } finally {
      setDevAssistFrontendVerifyBusy(false);
    }
  }

  async function runDevAssistApplyPreview(proposalId: string) {
    if (!proposalId) return;
    setDevAssistPreviewBusy(true);
    setDevAssistPreviewingProposalId(proposalId);
    const cycleId = devAssistRepairCycleId;
    try {
      const r = (await safeFetch(`${apiBase}/api/devassist/apply_preview`, {
        method: "POST",
        timeoutMs: 15000,
        body: JSON.stringify({ proposal_id: proposalId }),
      })) as DevAssistApplyPreviewResponse;
      setDevAssistPreview(r);
      setDevAssistPreviewMap((prev) => ({ ...prev, [proposalId]: r }));
      setDevAssistPreviewCycleMap((prev) => ({ ...prev, [proposalId]: cycleId }));
      const allowed = !!r?.preview?.allowed;
      log(`DEVASSIST PREVIEW: ${proposalId} / ${allowed ? "ALLOWED" : "BLOCKED"}`);
      if (allowed) setDevAssistPanelCue("프리뷰 검증 통과(ALLOWED) · 입력창 아래 안내에 따라 승인 적용을 진행하세요");
      else setDevAssistPanelCue("프리뷰 검증 결과 BLOCKED · 입력창 아래 안내에 따라 다른 제안을 검사하거나 수동 검토하세요");
    } catch (e: any) {
      log(`DEVASSIST PREVIEW FAIL: ${String(e?.message || e)}`);
    } finally {
      setDevAssistPreviewBusy(false);
      setDevAssistPreviewingProposalId("");
    }
  }

  async function runDevAssistApply(proposalId: string) {
    if (!proposalId) return;
    setDevAssistApplyBusy(true);
    const cycleId = devAssistRepairCycleId;
    try {
      const r = (await safeFetch(`${apiBase}/api/devassist/apply`, {
        method: "POST",
        timeoutMs: 20000,
        body: JSON.stringify({ proposal_id: proposalId, confirm: true }),
      })) as DevAssistApplyResponse;
      setDevAssistApplyResult(r);
      setDevAssistApplyResultCycleId(cycleId);
      const txId = r?.tx?.tx_id || "-";
      const status = r?.tx?.status || r?.status || "pass";
      log(`DEVASSIST APPLY: ${proposalId} / tx=${txId} / ${status}`);
      await refreshDevAssistHistory(true);
      await refreshDevAssist(false);
      refreshOpsMetrics(true);
      refreshLearningStatus(true);
      if (r?.tx) {
        focusDevAssistApplyResult(
          `적용 결과 확인 필요 · 검증 ${r?.tx?.validation?.ok ? "PASS" : "FAIL"}`,
          !!r?.tx?.validation?.ok
        );
      }
    } catch (e: any) {
      log(`DEVASSIST APPLY FAIL: ${String(e?.message || e)}`);
    } finally {
      setDevAssistApplyBusy(false);
    }
  }

  async function runDevAssistRollbackLast() {
    setDevAssistApplyBusy(true);
    try {
      const r = await safeFetch(`${apiBase}/api/devassist/rollback`, {
        method: "POST",
        timeoutMs: 20000,
        body: JSON.stringify({ tx_id: "last" }),
      });
      log(`DEVASSIST ROLLBACK: ${r?.tx_id || "last"} / restored=${Array.isArray(r?.restored) ? r.restored.length : 0}`);
      setDevAssistApplyResult(null);
      setDevAssistApplyResultCycleId(0);
      setDevAssistApplyResultCueStatus("");
      await refreshDevAssistHistory(true);
      await refreshDevAssist(false);
      refreshOpsMetrics(true);
      refreshLearningStatus(true);
    } catch (e: any) {
      log(`DEVASSIST ROLLBACK FAIL: ${String(e?.message || e)}`);
    } finally {
      setDevAssistApplyBusy(false);
    }
  }

  function openDevAssistEscalationPacket(
    mode: DevAssistEscalationMode = "analyze",
    opts?: DevAssistEscalationOpenOpts
  ): boolean {
    const params = new URLSearchParams({ mode });
    const failedCommand = String(opts?.failedCommand || lastFailedRunRequest?.command || "").trim();
    const sourceLabel = String(opts?.sourceLabel || lastFailedRunRequest?.sourceLabel || "").trim();
    const proposalId = String(opts?.proposalId || "").trim();
    const previewStatus = String(opts?.previewStatus || "").trim().toUpperCase();
    const applyStatus = String(opts?.applyStatus || "").trim().toUpperCase();
    if (failedCommand) params.set("failed_command", failedCommand.slice(0, 500));
    if (sourceLabel) params.set("source_label", sourceLabel.slice(0, 120));
    if (proposalId) params.set("proposal_id", proposalId.slice(0, 120));
    if (previewStatus) params.set("preview_status", previewStatus.slice(0, 32));
    if (applyStatus) params.set("apply_status", applyStatus.slice(0, 32));
    if (devAssistRepairCycleId > 0) params.set("repair_cycle_id", String(devAssistRepairCycleId));
    const popup = window.open(`${apiBase}/api/devassist/escalation_packet?${params.toString()}`, "_blank");
    return !!popup;
  }

  async function requestCodexFixFromFrontendVerify(verifyResultOverride?: DevAssistFrontendVerifyResponse | null) {
    const r = verifyResultOverride ?? devAssistFrontendVerifyResult;
    const issues = Array.isArray(r?.issues) ? r.issues : [];
    const issueCount = Number(r?.summary?.issue_count || issues.length || 0);
    const top = issues[0];
    const topLoc = top?.file
      ? `${String(top.file)}${Number(top?.line || 0) > 0 ? `:${Number(top.line)}${Number(top?.column || 0) > 0 ? `:${Number(top.column)}` : ""}` : ""}`
      : "";
    const topMsg = String(top?.message || "").trim();
    if (!r) {
      setDevAssistFrontendVerifyCodexStatus("error");
      setDevAssistFrontendVerifyCodexMessage("먼저 `오류 확인 시작 (자동)`을 눌러 현재 오류를 확인하세요.");
      return;
    }
    if (r?.ok) {
      setDevAssistFrontendVerifyCodexStatus("error");
      setDevAssistFrontendVerifyCodexMessage("현재 자동 오류 확인 결과가 PASS이므로 Codex 수정 요청이 필요하지 않습니다.");
      return;
    }
    const issueHeadline = issueCount > 0
      ? `오류 ${issueCount}건 기준으로 Codex 수정 요청 패킷을 열까요?`
      : "자동 오류 점검이 FAIL 상태입니다. Codex 수정 요청을 열까요?";
    const confirmMsg = [
      issueHeadline,
      topLoc ? `- 첫 오류 위치: ${topLoc}` : "",
      topMsg ? `- 오류 내용: ${topMsg.slice(0, 120)}` : "",
      !topLoc && !topMsg ? "- 오류 상세 파싱이 비어 있어도 실패 로그 기준으로 수정 요청을 보냅니다." : "",
      "",
      "승인하면 새 탭으로 패킷을 엽니다.",
    ].filter(Boolean).join("\n");
    if (!window.confirm(confirmMsg)) {
      setDevAssistFrontendVerifyCodexStatus("idle");
      setDevAssistFrontendVerifyCodexMessage("Codex 자동 수정 실행을 취소했습니다.");
      return;
    }
    setDevAssistFrontendVerifyCodexStatus("running");
    setDevAssistFrontendVerifyCodexResult(null);
    setDevAssistFrontendVerifyCodexMessage("Codex 자동 수정을 실행 중입니다... (수정 + 재검증까지 시간이 걸릴 수 있습니다)");
    try {
      const res = (await safeFetch(`${apiBase}/api/devassist/codex_fix_frontend_verify`, {
        method: "POST",
        timeoutMs: 20 * 60 * 1000,
        body: JSON.stringify({
          verify_mode: String(r?.mode || "quick"),
          issue_count: issueCount,
          issues: issues.slice(0, 20),
          auto_verify_after: true,
          timeout_sec: 900,
        }),
      })) as DevAssistFrontendCodexFixResponse;
      setDevAssistFrontendVerifyCodexResult(res);
      const changed = Array.isArray(res?.changed_files_delta) ? res.changed_files_delta.length : 0;
      const verifyAfter = res?.verify_after;
      if (res?.ok) {
        setDevAssistFrontendVerifyCodexStatus("success");
        setDevAssistFrontendVerifyCodexMessage(
          `Codex 자동 수정 실행 완료${changed > 0 ? ` · 변경 파일 ${changed}개` : ""}${verifyAfter ? ` · 재검증 ${verifyAfter.ok ? "PASS" : "FAIL"}` : ""}.`
        );
      } else {
        setDevAssistFrontendVerifyCodexStatus("fail");
        setDevAssistFrontendVerifyCodexMessage(String(res?.message || "Codex 자동 수정 실행 실패"));
      }
      if (verifyAfter) {
        setDevAssistFrontendVerifyResult((prev) => ({
          ...(prev || {}),
          ok: !!verifyAfter.ok,
          status: (verifyAfter.status as any) || (verifyAfter.ok ? "pass" : "fail"),
          mode: String(r?.mode || "quick"),
          message: String(verifyAfter.message || ""),
          summary: verifyAfter.summary || prev?.summary,
          issues: Array.isArray(verifyAfter.issues) ? verifyAfter.issues : prev?.issues,
        }));
      }
      log(`FRONTEND VERIFY -> CODEX FIX: ${res?.ok ? "PASS" : "FAIL"} / changed=${changed}`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setDevAssistFrontendVerifyCodexStatus("error");
      setDevAssistFrontendVerifyCodexMessage(`Codex 자동 수정 호출 실패: ${msg}`);
      log(`FRONTEND VERIFY -> CODEX FIX FAIL: ${msg}`);
    }
  }

  async function requestCodexFixFromRunError(): Promise<GuidedActionExecResult> {
    if (busy || !connected) {
      return { ok: false, message: "다른 작업이 실행 중이거나 연결이 끊겨 있습니다." };
    }
    const sourceLabel = String(lastFailedRunRequest?.sourceLabel || "").trim() || "최근 실행 실패";
    const failedCommand = String(lastFailedRunRequest?.command || "").trim();
    const runStatus = String(run?.status || "").trim();
    const runIntent = String(run?.intent || run?.payload?.intent || "").trim();
    const reasonerError = String(runDebug?.reasoner_error || "").trim();
    const builderError = String(runDebug?.builder_error || "").trim();
    const visibleErrorText = [
      String(run?.answer_markdown || "").trim(),
      String(run?.payload?.chat_answer || "").trim(),
    ].filter(Boolean).join("\n").trim();

    const compactError = [reasonerError, builderError, visibleErrorText]
      .filter(Boolean)
      .join("\n")
      .slice(0, 3000)
      .trim();
    if (!failedCommand && !compactError) {
      return { ok: false, message: "전달할 실패 정보가 없습니다. 실패한 작업을 먼저 실행해 주세요." };
    }

    const previewLine = compactError
      ? compactError.replace(/\s+/g, " ").slice(0, 120)
      : "";
    const confirmMsg = [
      "최근 실행 실패 정보를 Codex 자동 수정으로 바로 보낼까요?",
      `- 작업 라벨: ${sourceLabel}`,
      failedCommand ? `- 실패 명령: ${failedCommand.slice(0, 160)}` : "",
      previewLine ? `- 오류 요약: ${previewLine}` : "",
      "",
      "승인하면 현재 오류 컨텍스트를 그대로 전송합니다. (로컬 제공자 우선 설정 적용)",
    ].filter(Boolean).join("\n");
    if (!window.confirm(confirmMsg)) {
      return { ok: false, message: "Codex 자동 수정을 취소했습니다." };
    }

    log(`RUN ERROR -> CODEX FIX: start / source=${sourceLabel}${failedCommand ? ` / cmd=${failedCommand.slice(0, 100)}` : ""}`);
    try {
      const res = (await safeFetch(`${apiBase}/api/devassist/codex_fix_run_error`, {
        method: "POST",
        timeoutMs: 20 * 60 * 1000,
        body: JSON.stringify({
          source_label: sourceLabel,
          failed_command: failedCommand || undefined,
          run_status: runStatus || undefined,
          run_intent: runIntent || undefined,
          reasoner_error: reasonerError || undefined,
          builder_error: builderError || undefined,
          error_text: compactError || undefined,
          timeout_sec: 900,
        }),
      })) as DevAssistFrontendCodexFixResponse;
      const changed = Array.isArray(res?.changed_files_delta) ? res.changed_files_delta.length : 0;
      const provider = String(res?.bridge?.provider || "");
      if (res?.ok) {
        const msg = `Codex 자동 수정 완료${changed > 0 ? ` · 변경 파일 ${changed}개` : ""}${provider ? ` · provider=${provider}` : ""}`;
        log(`RUN ERROR -> CODEX FIX PASS: changed=${changed}${provider ? ` provider=${provider}` : ""}`);
        return { ok: true, message: msg };
      }
      const failHint = String(res?.bridge?.failure_hint || "").trim();
      const failMsg = String(res?.message || "Codex 자동 수정 실패");
      log(`RUN ERROR -> CODEX FIX FAIL: ${failHint || failMsg}`);
      return { ok: false, message: failHint || failMsg };
    } catch (e: any) {
      const msg = String(e?.message || e);
      log(`RUN ERROR -> CODEX FIX CALL FAIL: ${msg}`);
      return { ok: false, message: `Codex 자동 수정 호출 실패: ${msg}` };
    }
  }

  async function requestCodexFixMinimalFlow() {
    if (busy || !connected || devAssistFrontendVerifyBusy || devAssistFrontendVerifyCodexStatus === "running") return;
    let verifyResult: DevAssistFrontendVerifyResponse | null = devAssistFrontendVerifyResult;
    if (!verifyResult || verifyResult.ok) {
      const verifyExec = await runDevAssistFrontendVerify("quick");
      const maybeData = (verifyExec as any)?.data;
      if (maybeData && typeof maybeData === "object") {
        verifyResult = maybeData as DevAssistFrontendVerifyResponse;
      } else {
        verifyResult = devAssistFrontendVerifyResult;
      }
      if (!verifyResult || verifyResult.ok) {
        setDevAssistFrontendVerifyCodexStatus("idle");
        setDevAssistFrontendVerifyCodexMessage("현재 오류 자동 확인 결과가 PASS라서 Codex 수정이 필요하지 않습니다.");
        return;
      }
    }
    await requestCodexFixFromFrontendVerify(verifyResult);
  }

  async function copyStructuredErrorPacketFromChat() {
    const text = String(structuredErrorPacketText || "").trim();
    if (!text) {
      setStructuredErrorCopyState("fail");
      log("ERROR PACKET COPY FAIL: 복사할 오류 원문이 없습니다.");
      return;
    }
    const ok = await copyPlainTextToClipboard(text);
    setStructuredErrorCopyState(ok ? "ok" : "fail");
    if (ok) setStructuredErrorCopiedAtMs(Date.now());
    log(ok ? `ERROR PACKET COPY: ${text.length} chars` : "ERROR PACKET COPY FAIL: clipboard write failed");
  }

  async function copyQualityFeedbackPacketFromChat() {
    const text = String(qualityFeedbackPacketText || "").trim();
    if (!text) {
      setQualityFeedbackCopyState("fail");
      log("QUALITY PACKET COPY FAIL: 복사할 품질 피드백 원문이 없습니다.");
      return;
    }
    const ok = await copyPlainTextToClipboard(text);
    setQualityFeedbackCopyState(ok ? "ok" : "fail");
    if (ok) setQualityFeedbackCopiedAtMs(Date.now());
    log(ok ? `QUALITY PACKET COPY: ${text.length} chars` : "QUALITY PACKET COPY FAIL: clipboard write failed");
  }

  function renderDevAssistEscalationModeButtons(
    opts?: DevAssistEscalationOpenOpts,
    variant: "short" | "prefixed" = "short"
  ) {
    const defs: Array<{
      mode: DevAssistEscalationMode;
      shortLabel: string;
      prefixedLabel: string;
      title: string;
      primary?: boolean;
    }> = [
      {
        mode: "analyze",
        shortLabel: "분석만",
        prefixedLabel: "Codex 패킷 (분석)",
        title: "원인 분석 전용 패킷",
      },
      {
        mode: "propose_fix",
        shortLabel: "수정 제안",
        prefixedLabel: "Codex 패킷 (수정 제안)",
        title: "수정안 제안 중심 패킷",
      },
      {
        mode: "fix_and_verify",
        shortLabel: "수정+검증",
        prefixedLabel: "Codex 패킷 (수정+검증)",
        title: "수정 + 검증 요청 패킷",
        primary: true,
      },
    ];
    return (
      <div className="flex flex-wrap gap-2">
        {defs.map((d) => (
          <button
            key={`codex_escalate_${variant}_${d.mode}`}
            className="rounded-lg px-2 py-1 text-[11px] font-medium"
            style={d.primary ? styles.btnPrimary : styles.btn}
            disabled={busy}
            onClick={() => openDevAssistEscalationPacket(d.mode, opts)}
            title={d.title}
          >
            {variant === "prefixed" ? d.prefixedLabel : d.shortLabel}
          </button>
        ))}
      </div>
    );
  }

  // Smart Auto-Connect Logic
  useEffect(() => {
    let intervalId: NodeJS.Timeout;

    const checkConnection = async () => {
      if (connected) return; // Stop checking if connected

      try {
        const r = await fetch(`${apiBase}/api/status`);
        if (r.ok) {
          const s = (await r.json()) as ApiStatus;
          setStatus(s);
          const isOk = !!s.api?.ok;
          setConnected(isOk);
          log(`CONNECTED: ${isOk} / LM=${s.maestro?.lmstudio_base || "N/A"}`);
          return;
        }
      } catch (e) {
        // Connection failed. Try fallback if using localhost
        if (apiBase.includes("localhost")) {
          console.log("Localhost failed, trying 127.0.0.1...");
          setApiBase(apiBase.replace("localhost", "127.0.0.1"));
        } else if (apiBase.includes("127.0.0.1")) {
          console.log("127.0.0.1 failed, retrying localhost in next cycle...");
          setApiBase(apiBase.replace("127.0.0.1", "localhost"));
        }
      }
    };

    checkConnection();
    intervalId = setInterval(checkConnection, 2000);
    return () => clearInterval(intervalId);
  }, [apiBase, connected]);

  useEffect(() => {
    if (!connected) return;
    refreshStartupAdvisor(true);
    refreshDevAssist(true);
    refreshDevAssistHistory(true);
    refreshOpsMetrics(true);
    refreshLearningStatus(true);
    loadInvestmentCandidatesFromServer(true, true);
    refreshInvestmentCandidateMetrics(true);
    loadInvestmentAutoJudgeRulesFromServer(true, true);
  }, [connected, apiBase]);

  useEffect(() => {
    const level = String(learningStorageHealth?.level || "");
    if (!level) return;
    if (learningStorageAlertLevelRef.current === level) return;
    learningStorageAlertLevelRef.current = level;
    if (level === "warn" || level === "critical") {
      const pct = (Number(learningStorageHealth?.usage_ratio || 0) * 100).toFixed(1);
      log(`LEARNING STORAGE ${level.toUpperCase()}: ${pct}% used`);
    }
  }, [learningStorageHealth]);

  useEffect(() => {
    if (!showGrowthPopover) return;
    const onDocMouseDown = (ev: MouseEvent) => {
      const wrap = growthPopoverWrapRef.current;
      const target = ev.target as Node | null;
      if (!wrap || !target) return;
      if (!wrap.contains(target)) {
        setShowGrowthPopover(false);
      }
    };
    document.addEventListener("mousedown", onDocMouseDown);
    return () => document.removeEventListener("mousedown", onDocMouseDown);
  }, [showGrowthPopover]);

  useEffect(() => {
    return () => {
      if (devAssistPanelCueTimerRef.current) {
        window.clearTimeout(devAssistPanelCueTimerRef.current);
        devAssistPanelCueTimerRef.current = null;
      }
    };
  }, []);

  async function ping() {
    // Manual trigger wrapper
    setConnected(false); // Force re-check
  }

  function focusDevAssistPanel(cueText?: string) {
    if (cueText) {
      setDevAssistPanelCue(cueText);
      if (devAssistPanelCueTimerRef.current) {
        window.clearTimeout(devAssistPanelCueTimerRef.current);
      }
      devAssistPanelCueTimerRef.current = window.setTimeout(() => {
        setDevAssistPanelCue("");
        setDevAssistProposalCueId("");
        setDevAssistProposalApplyCueId("");
        setDevAssistApplyResultCueStatus("");
        devAssistPanelCueTimerRef.current = null;
      }, 3500);
    }
    try {
      devAssistPanelRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    } catch {
      devAssistPanelRef.current?.scrollIntoView();
    }
  }

  function focusDevAssistProposals(cueText?: string, proposalId?: string, target: "card" | "preview" | "apply" = "card") {
    if (proposalId) {
      setDevAssistProposalCueId(proposalId);
      setDevAssistProposalApplyCueId(target === "apply" ? proposalId : "");
    }
    focusDevAssistPanel(cueText);
    // Wait a tick so proposal list renders after state update.
    window.setTimeout(() => {
      try {
        const cardTarget = proposalId ? devAssistProposalCardRefs.current[proposalId] : null;
        if (cardTarget) {
          cardTarget.scrollIntoView({ behavior: "smooth", block: "center" });
          const focusBtn =
            target === "apply"
              ? (proposalId ? devAssistProposalApplyBtnRefs.current[proposalId] : null)
              : (proposalId ? devAssistProposalPreviewBtnRefs.current[proposalId] : null);
          if (focusBtn) {
            window.setTimeout(() => {
              try {
                focusBtn.focus();
              } catch {}
            }, 140);
          }
          return;
        }
        if (devAssistProposalsRef.current) {
          devAssistProposalsRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      } catch {
        const cardTarget = proposalId ? devAssistProposalCardRefs.current[proposalId] : null;
        if (cardTarget) {
          cardTarget.scrollIntoView();
          const focusBtn =
            target === "apply"
              ? (proposalId ? devAssistProposalApplyBtnRefs.current[proposalId] : null)
              : (proposalId ? devAssistProposalPreviewBtnRefs.current[proposalId] : null);
          try { focusBtn?.focus(); } catch {}
        }
        else devAssistProposalsRef.current?.scrollIntoView();
      }
    }, 120);
  }

  function focusDevAssistApplyResult(cueText?: string, validationOk?: boolean) {
    setDevAssistApplyResultCueStatus(validationOk ? "PASS" : "FAIL");
    focusDevAssistPanel(cueText);
    window.setTimeout(() => {
      try {
        if (devAssistApplyResultRef.current) {
          devAssistApplyResultRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
          window.setTimeout(() => {
            try {
              devAssistApplyResultRef.current?.focus();
            } catch {}
          }, 140);
        }
      } catch {
        try {
          devAssistApplyResultRef.current?.scrollIntoView();
          devAssistApplyResultRef.current?.focus();
        } catch {}
      }
    }, 120);
  }

  async function runEmergence(commandOverride?: string, runOpts?: EmergenceRunOpts, sourceLabel?: string): Promise<RunResponse | null> {
    const command = (commandOverride ?? input).trim();
    if (!command) return null;
    if (emergenceRunLockRef.current) {
      log("RUN SKIP: 이전 창발 요청이 아직 처리 중입니다.");
      return null;
    }

    emergenceRunLockRef.current = true;
    setLastRunCommand(command);
    setGuidedActionStepPhases({});
    setBusy(true);
    try {
      log("RUN: /api/emergence/run (auto-intent)");
      const contextMode: EmergenceContextMode = runOpts?.contextMode ?? "auto";
      const timeoutMs = runOpts?.timeoutMs ?? 600000;
      const r = (await safeFetch(`${apiBase}/api/emergence/run`, {
        method: "POST",
        timeoutMs,
        body: JSON.stringify({ command, pinned, context_mode: contextMode })
      })) as RunResponse;
      setRun(r);
      const intent = r.intent || r?.payload?.intent || "chat";
      log(`DONE: status=${r.status || "pass"} intent=${intent} clusters=${r?.payload?.clusters?.length || 0} ideas=${(r?.payload?.ideas?.length || r?.idea_cards?.length || 0)}`);
      if (String(r?.status || "pass") === "fail" || r?.ok === false) {
        setLastFailedRunRequest({ command, runOpts, sourceLabel });
      } else {
        setLastFailedRunRequest((prev) => {
          if (!prev) return prev;
          return prev.command === command ? null : prev;
        });
      }
      setInput("");
      if (showAdvanced && intent === "emergence") setTab("ideas");
      else setTab("chat");
      refreshLatestResults();
      refreshOpsMetrics(true);
      refreshLearningStatus(true);
      return r;
    } catch (e: any) {
      const msg = String(e?.message || e);
      log(`RUN FAIL: ${msg}`);
      setLastFailedRunRequest({ command, runOpts, sourceLabel });
      setRun({
        ok: false,
        status: "fail",
        intent: "emergence",
        answer_markdown: `## 오류\n\n${msg}`,
        idea_cards: [],
        payload: {
          intent: "emergence",
          answer_markdown: `## 오류\n\n${msg}`,
          chat_answer: `요청 처리 중 오류가 발생했습니다.\n\n${msg}`,
          ideas: [],
          clusters: [],
          audit: null,
        },
      });
      setTab("chat");
      return {
        ok: false,
        status: "fail",
        intent: "emergence",
        answer_markdown: `## 오류\n\n${msg}`,
      };
    } finally {
      emergenceRunLockRef.current = false;
      setBusy(false);
    }
  }

  function getTodayKstDateString() {
    try {
      const parts = new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Seoul",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).formatToParts(new Date());
      const y = parts.find((p) => p.type === "year")?.value || "";
      const m = parts.find((p) => p.type === "month")?.value || "";
      const d = parts.find((p) => p.type === "day")?.value || "";
      return y && m && d ? `${y}-${m}-${d}` : "";
    } catch {
      return "";
    }
  }

  function shouldGateNewsStockPreset() {
    const todayKst = getTodayKstDateString();
    if (lastNewsSummaryDateKst && todayKst && lastNewsSummaryDateKst === todayKst) {
      return { gate: false as const, reason: "" };
    }
    if (!lastNewsSummarySeenAtMs) {
      return {
        gate: true as const,
        reason: "이번 세션에서 `오늘 뉴스 요약` 실행 기록이 없습니다. 뉴스 컨텍스트 없이 바로 실행하면 품질이 떨어지거나 실패할 수 있습니다.",
      };
    }
    const ageMin = Math.round((Date.now() - lastNewsSummarySeenAtMs) / 60000);
    if (ageMin >= 180) {
      return {
        gate: true as const,
        reason: `마지막 뉴스 요약 반영 시점이 약 ${ageMin}분 전입니다. 뉴스 컨텍스트가 오래됐을 수 있습니다.`,
      };
    }
    return { gate: false as const, reason: "" };
  }

  async function runPreset(command: string, runOpts?: EmergenceRunOpts, sourceLabel?: string, bypassPrecheck = false): Promise<RunResponse | null> {
    if (!bypassPrecheck && runOpts?.contextMode === "news_stock") {
      const gate = shouldGateNewsStockPreset();
      if (gate.gate) {
        setPendingNewsStockPrecheck({ command, runOpts, sourceLabel });
        log(`NEWS-STOCK PRECHECK: 실행 보류 (${gate.reason})`);
        return null;
      }
    }
    setPendingNewsStockPrecheck(null);
    setInput(command);
    return await runEmergence(command, runOpts, sourceLabel);
  }

  async function runApprovalDecisionPreset(action: "approve" | "retrain" | "hold"): Promise<RunResponse | null> {
    if (action === "approve") {
      return await runPreset("적용해", { timeoutMs: 180000 }, "자동승격 판단 승인", true);
    }
    if (action === "retrain") {
      return await runPreset("재학습", { timeoutMs: 600000 }, "자동승격 판단 재학습", true);
    }
    return await runPreset("보류 유지", { timeoutMs: 180000 }, "자동승격 판단 보류", true);
  }

  function appendInvestmentModeHistory(row: InvestmentModeRunRecord) {
    setInvestmentModeHistory((prev) => [row, ...prev.filter((x) => x.id !== row.id)].slice(0, 30));
  }

  function updateInvestmentModeHistory(id: string, patch: Partial<InvestmentModeRunRecord>) {
    setInvestmentModeHistory((prev) =>
      prev.map((x) => (x.id === id ? { ...x, ...patch } : x)).slice(0, 30)
    );
  }

  function getInvestmentModeLabel(mode: InvestmentOperatingMode): string {
    if (mode === "discovery") return "탐색";
    if (mode === "verification") return "검증";
    return "집행";
  }

  function getInvestmentCandidateStatusLabel(status: InvestmentCandidateStatus): string {
    if (status === "discovered") return "탐색후보";
    if (status === "verifying") return "검증대기";
    if (status === "verified") return "검증통과";
    if (status === "execution_ready") return "집행후보";
    if (status === "watch") return "관찰";
    return "제외";
  }

  function normalizeInvestmentCandidateRowsForClient(rows: any): InvestmentCandidateRecord[] {
    if (!Array.isArray(rows)) return [];
    return rows
      .filter((x) => x && typeof x === "object")
      .map((x: any) => ({
        id: String(x.id || `cand_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`),
        ticker: String(x.ticker || "").trim().toUpperCase(),
        market: (["KR", "US", "OTHER"].includes(String(x.market)) ? String(x.market) : "OTHER") as "KR" | "US" | "OTHER",
        thesis: String(x.thesis || ""),
        sourceMode: (["discovery", "execution", "verification", "manual"].includes(String(x.sourceMode)) ? String(x.sourceMode) : "manual") as InvestmentOperatingMode | "manual",
        status: (["discovered", "verifying", "verified", "execution_ready", "watch", "rejected"].includes(String(x.status)) ? String(x.status) : "discovered") as InvestmentCandidateStatus,
        createdAt: Number(x.createdAt || Date.now()),
        updatedAt: Number(x.updatedAt || x.createdAt || Date.now()),
        notes: String(x.notes || ""),
        entryPrice: normalizePositiveNumber(x.entryPrice),
        lastPrice: normalizePositiveNumber(x.lastPrice),
        peakPrice: normalizePositiveNumber(x.peakPrice),
        troughPrice: normalizePositiveNumber(x.troughPrice),
        performanceUpdatedAt: Number.isFinite(Number(x.performanceUpdatedAt)) ? Number(x.performanceUpdatedAt) : undefined,
      }))
      .filter((x) => !!x.ticker)
      .slice(0, 100);
  }

  function normalizeInvestmentRuleAppliedHistoryForClient(rows: any): InvestmentRuleAppliedRecord[] {
    if (!Array.isArray(rows)) return [];
    return rows
      .filter((x) => x && typeof x === "object")
      .map((x: any) => ({
        mode: (["verification", "execution"].includes(String(x.mode)) ? String(x.mode) : "verification") as "verification" | "execution",
        target: (["verified", "watch", "rejected", "execution_ready"].includes(String(x.target))
          ? String(x.target)
          : "watch") as "verified" | "watch" | "rejected" | "execution_ready",
        phrase: String(x.phrase || "").trim(),
        appliedAt: Number.isFinite(Number(x.appliedAt)) ? Number(x.appliedAt) : Date.now(),
      }))
      .filter((x) => !!x.phrase)
      .filter((x) => !(x.mode === "verification" && x.target === "execution_ready"))
      .filter((x) => !(x.mode === "execution" && x.target === "verified"))
      .slice(0, 200);
  }

  async function loadInvestmentCandidatesFromServer(silent = true, preferLocalIfServerEmpty = true) {
    try {
      if (!silent) setInvestmentCandidatesSyncBusy(true);
      const r = (await safeFetch(`${apiBase}/api/devassist/investment_candidates`)) as InvestmentCandidateBoardResponse;
      const rows = normalizeInvestmentCandidateRowsForClient(r?.items);
      const serverUpdatedAt = String(r?.updated_at || "");
      const serverEmpty = rows.length === 0;
      if (!(preferLocalIfServerEmpty && serverEmpty && investmentCandidates.length > 0)) {
        setInvestmentCandidates(rows);
      }
      void refreshInvestmentCandidateMetrics(true);
      setInvestmentCandidatesServerUpdatedAt(serverUpdatedAt);
      setInvestmentCandidatesSyncStatus("loaded");
      setInvestmentCandidatesSyncMessage(
        serverEmpty
          ? (preferLocalIfServerEmpty && investmentCandidates.length > 0
              ? "서버 후보 보드는 비어 있어 현재 로컬 후보를 유지했습니다."
              : "서버 후보 보드가 비어 있습니다.")
          : `서버 후보 보드 ${rows.length}건 불러옴`
      );
      if (!silent) log(`CANDIDATE BOARD LOAD: ${rows.length} rows`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setInvestmentCandidatesSyncStatus("error");
      setInvestmentCandidatesSyncMessage(`서버 불러오기 실패: ${msg}`);
      if (!silent) log(`CANDIDATE BOARD LOAD FAIL: ${msg}`);
    } finally {
      if (!silent) setInvestmentCandidatesSyncBusy(false);
    }
  }

  async function refreshInvestmentCandidateMetrics(silent = true) {
    try {
      if (!silent) setInvestmentCandidateMetricsBusy(true);
      setInvestmentCandidateMetricsError("");
      const r = (await safeFetch(`${apiBase}/api/devassist/investment_candidate_metrics?limit=120`)) as InvestmentCandidateMetricsResponse;
      setInvestmentCandidateMetrics(r || null);
      if (!silent) {
        const cnt = Number((r?.current as any)?.count || 0);
        const hist = Number(r?.history_count || 0);
        log(`CANDIDATE METRICS LOAD: current=${cnt}, history=${hist}`);
      }
    } catch (e: any) {
      const msg = String(e?.message || e);
      setInvestmentCandidateMetricsError(msg);
      if (!silent) log(`CANDIDATE METRICS LOAD FAIL: ${msg}`);
    } finally {
      if (!silent) setInvestmentCandidateMetricsBusy(false);
    }
  }

  async function saveInvestmentCandidatesToServer(silent = false) {
    try {
      if (!silent) setInvestmentCandidatesSyncBusy(true);
      const payload = investmentCandidates.slice(0, 100);
      const r = (await safeFetch(`${apiBase}/api/devassist/investment_candidates`, {
        method: "POST",
        body: JSON.stringify({ items: payload }),
      })) as InvestmentCandidateBoardResponse;
      const rows = normalizeInvestmentCandidateRowsForClient(r?.items);
      if (rows.length > 0 || payload.length === 0) {
        setInvestmentCandidates(rows);
      }
      void refreshInvestmentCandidateMetrics(true);
      setInvestmentCandidatesServerUpdatedAt(String(r?.updated_at || ""));
      setInvestmentCandidatesSyncStatus(r?.ok ? "saved" : "error");
      setInvestmentCandidatesSyncMessage(
        r?.ok
          ? `서버 후보 보드 저장 완료 (${Number(r?.count || rows.length)}건)`
          : String(r?.message || "서버 후보 보드 저장 실패")
      );
      if (!silent) log(`CANDIDATE BOARD SAVE: ${r?.ok ? "PASS" : "FAIL"} / ${Number(r?.count || rows.length)} rows`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setInvestmentCandidatesSyncStatus("error");
      setInvestmentCandidatesSyncMessage(`서버 저장 실패: ${msg}`);
      if (!silent) log(`CANDIDATE BOARD SAVE FAIL: ${msg}`);
    } finally {
      if (!silent) setInvestmentCandidatesSyncBusy(false);
    }
  }

  async function loadInvestmentAutoJudgeRulesFromServer(silent = true, preferLocalIfServerEmpty = true) {
    try {
      if (!silent) setInvestmentAutoJudgeRulesSyncBusy(true);
      const r = (await safeFetch(`${apiBase}/api/devassist/investment_auto_judge_rules`)) as InvestmentAutoJudgeRulesServerResponse;
      const status = String(r?.status || "").toLowerCase();
      const serverEmpty = status === "empty" || !(r && typeof r.rules === "object" && r.rules);
      const nextRules = r?.rules ? normalizeInvestmentAutoJudgeRules(r.rules) : DEFAULT_INVESTMENT_AUTO_JUDGE_RULES;
      const nextHistory = normalizeInvestmentRuleAppliedHistoryForClient(r?.applied_history);
      const hasLocalHistory = investmentRuleAppliedHistory.length > 0;
      const hasLocalRulesDelta =
        JSON.stringify(normalizeInvestmentAutoJudgeRules(investmentAutoJudgeRules)) !==
        JSON.stringify(normalizeInvestmentAutoJudgeRules(DEFAULT_INVESTMENT_AUTO_JUDGE_RULES));
      const keepLocal = preferLocalIfServerEmpty && serverEmpty && (hasLocalHistory || hasLocalRulesDelta);
      if (!keepLocal) {
        if (!serverEmpty) {
          setInvestmentAutoJudgeRules(nextRules);
          setInvestmentRuleAppliedHistory(nextHistory);
        } else if (!preferLocalIfServerEmpty) {
          setInvestmentAutoJudgeRules(DEFAULT_INVESTMENT_AUTO_JUDGE_RULES);
          setInvestmentRuleAppliedHistory([]);
        }
      }
      setInvestmentAutoJudgeRulesServerUpdatedAt(String(r?.updated_at || ""));
      setInvestmentAutoJudgeRulesSyncStatus("loaded");
      setInvestmentAutoJudgeRulesSyncMessage(
        serverEmpty
          ? (keepLocal
              ? "서버 규칙 사전이 비어 있어 현재 로컬 규칙/이력을 유지했습니다."
              : "서버 규칙 사전이 비어 있습니다.")
          : `서버 규칙 사전 불러옴 (이력 ${Number(r?.history_count || nextHistory.length)}건)`
      );
      if (!silent) log(`AUTO JUDGE RULES LOAD: ${serverEmpty ? "EMPTY" : "PASS"} / history=${Number(r?.history_count || nextHistory.length)}`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setInvestmentAutoJudgeRulesSyncStatus("error");
      setInvestmentAutoJudgeRulesSyncMessage(`규칙 서버 불러오기 실패: ${msg}`);
      if (!silent) log(`AUTO JUDGE RULES LOAD FAIL: ${msg}`);
    } finally {
      if (!silent) setInvestmentAutoJudgeRulesSyncBusy(false);
    }
  }

  async function saveInvestmentAutoJudgeRulesToServer(silent = false) {
    try {
      if (!silent) setInvestmentAutoJudgeRulesSyncBusy(true);
      const payload = {
        rules: investmentAutoJudgeRules,
        applied_history: investmentRuleAppliedHistory.slice(0, 200),
      };
      const r = (await safeFetch(`${apiBase}/api/devassist/investment_auto_judge_rules`, {
        method: "POST",
        body: JSON.stringify(payload),
      })) as InvestmentAutoJudgeRulesServerResponse;
      if (r?.rules) setInvestmentAutoJudgeRules(normalizeInvestmentAutoJudgeRules(r.rules));
      setInvestmentRuleAppliedHistory(normalizeInvestmentRuleAppliedHistoryForClient(r?.applied_history));
      setInvestmentAutoJudgeRulesServerUpdatedAt(String(r?.updated_at || ""));
      setInvestmentAutoJudgeRulesSyncStatus(r?.ok ? "saved" : "error");
      setInvestmentAutoJudgeRulesSyncMessage(
        r?.ok
          ? `규칙 사전 서버 저장 완료 (이력 ${Number(r?.history_count || 0)}건)`
          : String(r?.message || "규칙 사전 서버 저장 실패")
      );
      if (!silent) log(`AUTO JUDGE RULES SAVE: ${r?.ok ? "PASS" : "FAIL"} / history=${Number(r?.history_count || 0)}`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setInvestmentAutoJudgeRulesSyncStatus("error");
      setInvestmentAutoJudgeRulesSyncMessage(`규칙 서버 저장 실패: ${msg}`);
      if (!silent) log(`AUTO JUDGE RULES SAVE FAIL: ${msg}`);
    } finally {
      if (!silent) setInvestmentAutoJudgeRulesSyncBusy(false);
    }
  }

  function addInvestmentCandidate(sourceMode: InvestmentOperatingMode | "manual" = "manual") {
    const ticker = candidateDraftTicker.trim().toUpperCase();
    const thesis = candidateDraftThesis.trim();
    if (!ticker) {
      log("후보 등록 실패: ticker를 입력하세요.");
      return;
    }
    const now = Date.now();
    const existing = investmentCandidates.find((x) => x.ticker === ticker && x.market === candidateDraftMarket);
    if (existing) {
      setInvestmentCandidates((prev) =>
        prev.map((x) =>
          x.id === existing.id
            ? {
                ...x,
                thesis: thesis || x.thesis,
                updatedAt: now,
                sourceMode,
                status: x.status === "rejected" ? "discovered" : x.status,
              }
            : x
        )
      );
      log(`후보 업데이트: ${candidateDraftMarket}:${ticker}`);
    } else {
      const row: InvestmentCandidateRecord = {
        id: `cand_${ticker}_${now}`,
        ticker,
        market: candidateDraftMarket,
        thesis,
        sourceMode,
        status: "discovered",
        createdAt: now,
        updatedAt: now,
        notes: "",
      };
      setInvestmentCandidates((prev) => [row, ...prev].slice(0, 100));
      log(`후보 등록: ${candidateDraftMarket}:${ticker}`);
    }
    setCandidateDraftTicker("");
    setCandidateDraftThesis("");
  }

  function updateInvestmentCandidateStatus(id: string, status: InvestmentCandidateStatus, note?: string) {
    const now = Date.now();
    setInvestmentCandidates((prev) =>
      prev.map((x) =>
        x.id === id
          ? {
              ...x,
              status,
              updatedAt: now,
              notes: typeof note === "string" && note.trim() ? note.trim() : x.notes,
            }
          : x
      )
    );
  }

  function removeInvestmentCandidate(id: string) {
    setInvestmentCandidates((prev) => prev.filter((x) => x.id !== id));
  }

  function updateInvestmentCandidatePerformanceField(
    id: string,
    field: "entryPrice" | "lastPrice" | "peakPrice" | "troughPrice",
    rawValue: string
  ) {
    const val = normalizePositiveNumber(rawValue);
    const now = Date.now();
    setInvestmentCandidates((prev) =>
      prev.map((x) => {
        if (x.id !== id) return x;
        const next: InvestmentCandidateRecord = {
          ...x,
          [field]: val,
          updatedAt: now,
          performanceUpdatedAt: now,
        };
        if (field === "entryPrice" && val) {
          if (!normalizePositiveNumber(next.peakPrice)) next.peakPrice = val;
          if (!normalizePositiveNumber(next.troughPrice)) next.troughPrice = val;
        }
        if (field === "lastPrice" && val) {
          next.peakPrice = normalizePositiveNumber(next.peakPrice) ? Math.max(Number(next.peakPrice), val) : val;
          next.troughPrice = normalizePositiveNumber(next.troughPrice) ? Math.min(Number(next.troughPrice), val) : val;
        }
        return next;
      })
    );
  }

  function buildInvestmentCandidateExtractPreviewFromLatestResponse(): InvestmentCandidateExtracted[] {
    return buildInvestmentCandidateExtractPreviewFromResponseSource({
      answerText: assistantAnswer || "",
      payload: run?.payload,
    });
  }

  function buildInvestmentCandidateExtractPreviewFromResponseSource(src?: { answerText?: string; payload?: any }): InvestmentCandidateExtracted[] {
    const textRows = extractInvestmentCandidatesFromText(src?.answerText || "");
    const payloadRows = extractInvestmentCandidatesFromPayload(src?.payload);
    const rank = { high: 3, medium: 2, low: 1 } as const;
    const merged = new Map<string, InvestmentCandidateExtracted>();
    for (const row of [...payloadRows, ...textRows]) {
      const key = `${row.market}:${row.ticker}`;
      const prev = merged.get(key);
      if (!prev) {
        merged.set(key, row);
        continue;
      }
      if (rank[row.confidence] > rank[prev.confidence]) {
        merged.set(key, row);
        continue;
      }
      if (prev.thesis.length < row.thesis.length) {
        merged.set(key, { ...prev, thesis: row.thesis, evidence: prev.evidence || row.evidence });
      }
    }
    return Array.from(merged.values()).slice(0, 20);
  }

  function autoHandleDiscoveryCandidatesFromRunResponse(res: RunResponse | null) {
    const mode = investmentDiscoveryAutoExtractMode;
    if (mode === "off" || !res || res.ok === false || String(res.status || "") === "fail") return;
    const rows = buildInvestmentCandidateExtractPreviewFromResponseSource({
      answerText: String(res?.payload?.chat_answer || res?.answer_markdown || ""),
      payload: res?.payload,
    });
    if (rows.length === 0) {
      const msg = "탐색 모드 자동 후보 추출 결과 없음";
      setInvestmentCandidateExtractPreview([]);
      setInvestmentCandidateExtractMessage(msg);
      log(msg);
      return;
    }
    setInvestmentCandidateExtractPreview(rows);
    if (mode === "preview") {
      const msg = `탐색 모드 후 자동 후보 추출: ${rows.length}건 미리보기 생성`;
      setInvestmentCandidateExtractMessage(msg);
      log(msg);
      return;
    }
    if (mode === "discovered" || mode === "verifying" || mode === "watch") {
      setInvestmentCandidateExtractImportStatus(mode);
      importExtractedInvestmentCandidatesToBoard(mode, rows);
    }
  }

  function extractInvestmentCandidatesToPreview() {
    const rows = buildInvestmentCandidateExtractPreviewFromLatestResponse();
    setInvestmentCandidateExtractPreview(rows);
    if (rows.length === 0) {
      const msg = "후보 자동추출 결과 없음: 최신 응답에 티커 표기가 부족하거나 종목 형식이 불명확합니다.";
      setInvestmentCandidateExtractMessage(msg);
      log(msg);
      return;
    }
    const msg = `후보 자동추출: ${rows.length}건 미리보기 생성`;
    setInvestmentCandidateExtractMessage(msg);
    log(msg);
  }

  function importExtractedInvestmentCandidatesToBoard(
    targetStatus?: "discovered" | "verifying" | "watch",
    rowsOverride?: InvestmentCandidateExtracted[]
  ) {
    const rows = (Array.isArray(rowsOverride) ? rowsOverride : investmentCandidateExtractPreview).slice(0, 20);
    if (rows.length === 0) {
      const msg = "일괄 등록 보류: 추출 미리보기가 없습니다.";
      setInvestmentCandidateExtractMessage(msg);
      log(msg);
      return;
    }
    const importStatus = targetStatus || investmentCandidateExtractImportStatus;
    const now = Date.now();
    let inserted = 0;
    let updated = 0;
    setInvestmentCandidates((prev) => {
      let next = [...prev];
      for (const row of rows) {
        const existingIndex = next.findIndex((x) => x.ticker === row.ticker && (x.market || "OTHER") === row.market);
        if (existingIndex >= 0) {
          const existing = next[existingIndex];
          next[existingIndex] = {
            ...existing,
            thesis: row.thesis || existing.thesis,
            sourceMode: existing.sourceMode === "manual" ? "discovery" : existing.sourceMode,
            status: existing.status === "rejected" ? importStatus : existing.status,
            updatedAt: now,
            notes: [existing.notes || "", row.evidence ? `auto:${row.evidence}` : ""].filter(Boolean).join("\n").slice(0, 800),
          };
          updated += 1;
        } else {
          const newRow: InvestmentCandidateRecord = {
            id: `cand_auto_${row.market}_${row.ticker}_${now}_${Math.random().toString(36).slice(2, 5)}`,
            ticker: row.ticker,
            market: row.market,
            thesis: row.thesis,
            sourceMode: "discovery",
            status: importStatus,
            createdAt: now,
            updatedAt: now,
            notes: row.evidence ? `auto:${row.evidence}` : "",
          };
          next = [
            newRow,
            ...next,
          ].slice(0, 100);
          inserted += 1;
        }
      }
      return next;
    });
    const msg = `추출 후보 일괄 등록 완료 (${getInvestmentCandidateStatusLabel(importStatus)}): 신규 ${inserted}건 / 업데이트 ${updated}건`;
    setInvestmentCandidateExtractMessage(msg);
    log(msg);
  }

  function extractAndImportInvestmentCandidatesToBoard(targetStatus: "discovered" | "verifying" | "watch" = "verifying") {
    const rows = buildInvestmentCandidateExtractPreviewFromLatestResponse();
    setInvestmentCandidateExtractPreview(rows);
    if (rows.length === 0) {
      const msg = "추출+등록 보류: 최신 응답에서 종목 후보를 찾지 못했습니다.";
      setInvestmentCandidateExtractMessage(msg);
      log(msg);
      return;
    }
    setInvestmentCandidateExtractImportStatus(targetStatus);
    importExtractedInvestmentCandidatesToBoard(targetStatus, rows);
  }

  function inferVerificationDecisionFromLine(line: string): InvestmentCandidateStatus | null {
    const s = String(line || "");
    if (!s.trim()) return null;
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.verification.rejected)) return "rejected";
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.verification.watch)) return "watch";
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.verification.verified)) return "verified";
    if (/(제외|탈락|배제|reject|drop|비추천|매수\s*금지|no\s*trade)/i.test(s)) return "rejected";
    if (/(보류|관찰|watch|추가\s*확인|추가확인|추적\s*관찰|유보)/i.test(s)) return "watch";
    if (/(유지|통과|검증\s*통과|집행\s*후보|매수\s*후보|우선\s*검토|keep)/i.test(s)) return "verified";
    return null;
  }

  function inferExecutionDecisionFromLine(line: string): InvestmentCandidateStatus | null {
    const s = String(line || "");
    if (!s.trim()) return null;
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.execution.rejected)) return "rejected";
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.execution.watch)) return "watch";
    if (lineContainsAnyKeyword(s, investmentAutoJudgeRules.execution.execution_ready)) return "execution_ready";
    if (/(제외|탈락|배제|reject|drop|진입\s*금지|매수\s*금지|no\s*trade|skip)/i.test(s)) return "rejected";
    if (/(보류|관찰|watch|대기|추가\s*확인|wait|중립)/i.test(s)) return "watch";
    if (/(집행\s*후보|진입\s*가능|진입\s*우선|우선\s*대응|top\s*pick|매수\s*후보|실행\s*가능|go)/i.test(s)) return "execution_ready";
    return null;
  }

  function lineMentionsCandidate(line: string, candidate: InvestmentCandidateRecord): boolean {
    const ticker = normalizeTickerToken(candidate.ticker);
    if (!ticker) return false;
    const src = String(line || "");
    if (!src) return false;
    const marketPrefix = `${String(candidate.market || "OTHER")}:${ticker}`;
    if (src.toUpperCase().includes(marketPrefix)) return true;
    if (/^\d{6}$/.test(ticker)) {
      return new RegExp(`(^|[^0-9])${escapeRegExp(ticker)}([^0-9]|$)`).test(src);
    }
    return new RegExp(`\\b${escapeRegExp(ticker)}\\b`, "i").test(src);
  }

  function collectCandidateOperationalMemoLines(
    lines: string[],
    candidate: InvestmentCandidateRecord,
    mode: "verification" | "execution"
  ): { risk: string[]; invalidation: string[]; checkpoint: string[] } {
    const riskLines: string[] = [];
    const invalidationLines: string[] = [];
    const checkpointLines: string[] = [];
    for (const line of lines) {
      if (!lineMentionsCandidate(line, candidate)) continue;
      const s = String(line || "").trim();
      if (!s) continue;
      if (/(무효화|전제\s*붕괴|invalidat|손절|stop\s*loss|컷\s*라인|브레이크|이탈\s*시|깨지면)/i.test(s)) {
        invalidationLines.push(s.slice(0, 240));
      }
      if (/(리스크|risk|유동성|체결|변동성|과열|희석|공시|실적|규제|환율|금리|슬리피지)/i.test(s)) {
        riskLines.push(s.slice(0, 240));
      }
      if (
        /(체크포인트|체크\s*포인트|확인\s*포인트|확인사항|진입\s*전|트리거|trigger|조건|비중|분할|대응안|대응\s*전)/i.test(s) ||
        (mode === "execution" && /(진입|entry|실행|대응)/i.test(s))
      ) {
        checkpointLines.push(s.slice(0, 240));
      }
    }
    return {
      risk: uniqueStrings(riskLines, 4),
      invalidation: uniqueStrings(invalidationLines, 4),
      checkpoint: uniqueStrings(checkpointLines, 4),
    };
  }

  function applyVerificationResponseToCandidateBoard(
    res: RunResponse | null,
    selected: InvestmentCandidateRecord[]
  ): { matched: number; verified: number; watch: number; rejected: number; pending: number } {
    const ok = !!res && !(res.ok === false || String(res.status || "") === "fail");
    const now = Date.now();
    if (!ok) {
      setInvestmentCandidates((prev) =>
        prev.map((x) =>
          selected.find((s) => s.id === x.id) && x.status !== "rejected"
            ? { ...x, status: "verifying", updatedAt: now }
            : x
        )
      );
      const failMsg = "검증 실행 실패/보류: 대상 후보를 검증대기 상태로 유지했습니다.";
      setInvestmentVerificationAutoJudgeMessage(failMsg);
      log(failMsg);
      return { matched: 0, verified: 0, watch: 0, rejected: 0, pending: selected.length };
    }

    const text = String(res?.payload?.chat_answer || res?.answer_markdown || "");
    const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).slice(0, 400);
    const scores = new Map<string, { verified: number; watch: number; rejected: number; evidence: string }>();
    for (const cand of selected) {
      scores.set(cand.id, { verified: 0, watch: 0, rejected: 0, evidence: "" });
    }
    for (const line of lines) {
      const decision = inferVerificationDecisionFromLine(line);
      if (!decision) continue;
      for (const cand of selected) {
        if (!lineMentionsCandidate(line, cand)) continue;
        const row = scores.get(cand.id)!;
        if (decision === "verified") row.verified += 1;
        if (decision === "watch") row.watch += 1;
        if (decision === "rejected") row.rejected += 1;
        if (!row.evidence) row.evidence = line.slice(0, 240);
      }
    }

    let matched = 0;
    let verified = 0;
    let watch = 0;
    let rejected = 0;
    let pending = 0;
    const statusById = new Map<string, { status: InvestmentCandidateStatus; evidence: string }>();
    const memoById = new Map<string, { risk: string[]; invalidation: string[]; checkpoint: string[] }>();
    for (const cand of selected) {
      memoById.set(cand.id, collectCandidateOperationalMemoLines(lines, cand, "verification"));
      const row = scores.get(cand.id);
      if (!row) {
        pending += 1;
        continue;
      }
      const ranked: Array<{ status: InvestmentCandidateStatus; score: number }> = [
        { status: "rejected", score: row.rejected },
        { status: "watch", score: row.watch },
        { status: "verified", score: row.verified },
      ];
      ranked.sort((a, b) => b.score - a.score);
      if ((ranked[0]?.score || 0) <= 0) {
        pending += 1;
        continue;
      }
      const status = ranked[0]!.status;
      statusById.set(cand.id, { status, evidence: row.evidence });
      matched += 1;
      if (status === "verified") verified += 1;
      else if (status === "watch") watch += 1;
      else if (status === "rejected") rejected += 1;
    }

    setInvestmentCandidates((prev) =>
      prev.map((x) => {
        if (!selected.find((s) => s.id === x.id)) return x;
        const decision = statusById.get(x.id);
        const memo = memoById.get(x.id);
        if (!decision) {
          return x.status === "rejected" ? x : { ...x, status: "verifying", updatedAt: now };
        }
        const nextNotes = mergeCandidateNotes(
          x.notes || "",
          [
            decision.evidence ? `verify:${decision.evidence}` : "",
            ...(memo?.risk || []).map((v) => `risk:${v}`),
            ...(memo?.invalidation || []).map((v) => `invalid:${v}`),
            ...(memo?.checkpoint || []).map((v) => `check:${v}`),
          ].filter(Boolean),
          24,
          1200
        );
        return {
          ...x,
          status: decision.status,
          updatedAt: now,
          notes: nextNotes,
        };
      })
    );

    const msg = `검증 응답 자동판독: 통과 ${verified} / 관찰 ${watch} / 제외 ${rejected} / 수동확인 ${pending}`;
    setInvestmentVerificationAutoJudgeMessage(msg);
    log(msg);
    return { matched, verified, watch, rejected, pending };
  }

  function applyExecutionResponseToCandidateBoard(
    res: RunResponse | null,
    selected: InvestmentCandidateRecord[]
  ): { matched: number; executionReady: number; watch: number; rejected: number; pending: number } {
    const ok = !!res && !(res.ok === false || String(res.status || "") === "fail");
    const now = Date.now();
    if (!ok) {
      const failMsg = "집행 실행 실패/보류: 대상 후보 상태를 유지했습니다.";
      setInvestmentExecutionAutoJudgeMessage(failMsg);
      log(failMsg);
      return { matched: 0, executionReady: 0, watch: 0, rejected: 0, pending: selected.length };
    }

    const text = String(res?.payload?.chat_answer || res?.answer_markdown || "");
    const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).slice(0, 400);
    const scores = new Map<string, { execution_ready: number; watch: number; rejected: number; evidence: string }>();
    for (const cand of selected) {
      scores.set(cand.id, { execution_ready: 0, watch: 0, rejected: 0, evidence: "" });
    }
    for (const line of lines) {
      const decision = inferExecutionDecisionFromLine(line);
      if (!decision) continue;
      for (const cand of selected) {
        if (!lineMentionsCandidate(line, cand)) continue;
        const row = scores.get(cand.id)!;
        if (decision === "execution_ready") row.execution_ready += 1;
        if (decision === "watch") row.watch += 1;
        if (decision === "rejected") row.rejected += 1;
        if (!row.evidence) row.evidence = line.slice(0, 240);
      }
    }

    let matched = 0;
    let executionReady = 0;
    let watch = 0;
    let rejected = 0;
    let pending = 0;
    const statusById = new Map<string, { status: InvestmentCandidateStatus; evidence: string }>();
    const memoById = new Map<string, { risk: string[]; invalidation: string[]; checkpoint: string[] }>();
    for (const cand of selected) {
      memoById.set(cand.id, collectCandidateOperationalMemoLines(lines, cand, "execution"));
      const row = scores.get(cand.id);
      if (!row) {
        pending += 1;
        continue;
      }
      const ranked: Array<{ status: InvestmentCandidateStatus; score: number }> = [
        { status: "rejected", score: row.rejected },
        { status: "watch", score: row.watch },
        { status: "execution_ready", score: row.execution_ready },
      ];
      ranked.sort((a, b) => b.score - a.score);
      if ((ranked[0]?.score || 0) <= 0) {
        pending += 1;
        continue;
      }
      const status = ranked[0]!.status;
      statusById.set(cand.id, { status, evidence: row.evidence });
      matched += 1;
      if (status === "execution_ready") executionReady += 1;
      else if (status === "watch") watch += 1;
      else if (status === "rejected") rejected += 1;
    }

    setInvestmentCandidates((prev) =>
      prev.map((x) => {
        if (!selected.find((s) => s.id === x.id)) return x;
        const decision = statusById.get(x.id);
        const memo = memoById.get(x.id);
        if (!decision) {
          return { ...x, updatedAt: now };
        }
        const nextNotes = mergeCandidateNotes(
          x.notes || "",
          [
            decision.evidence ? `exec:${decision.evidence}` : "",
            ...(memo?.risk || []).map((v) => `risk:${v}`),
            ...(memo?.invalidation || []).map((v) => `invalid:${v}`),
            ...(memo?.checkpoint || []).map((v) => `check:${v}`),
          ].filter(Boolean),
          28,
          1400
        );
        return {
          ...x,
          status: decision.status,
          updatedAt: now,
          notes: nextNotes,
        };
      })
    );
    const msg = `집행 응답 자동판독: 집행후보 ${executionReady} / 관찰 ${watch} / 제외 ${rejected} / 수동확인 ${pending}`;
    setInvestmentExecutionAutoJudgeMessage(msg);
    log(msg);
    return { matched, executionReady, watch, rejected, pending };
  }

  async function runModeWithCandidateBoard(mode: "verification" | "execution") {
    const targetStatuses: InvestmentCandidateStatus[] =
      mode === "verification" ? ["discovered", "verifying", "watch"] : ["verified", "execution_ready"];
    const selected = investmentCandidates.filter((x) => targetStatuses.includes(x.status)).slice(0, 12);
    if (selected.length === 0) {
      log(`후보 보드 기준 ${mode === "verification" ? "검증" : "집행"} 실행 보류: 대상 후보가 없습니다.`);
      return;
    }
    const lines = selected.map((x, idx) => {
      const base = `${idx + 1}. ${x.market || "OTHER"}:${x.ticker}`;
      const thesis = x.thesis ? ` - ${x.thesis.slice(0, 180)}` : "";
      return base + thesis;
    });
    if (mode === "verification") {
      const res = await runPreset(
        [
          "아래 후보 종목들을 검증 모드로 점검해줘. 반대논리/리스크/전제 붕괴 조건을 먼저 제시하고 유지/보류/제외로 정리해줘.",
          "",
          "[후보 목록]",
          ...lines,
        ].join("\n"),
        { contextMode: "news_stock", timeoutMs: 600000 },
        "검증 모드 (후보 보드 기준)"
      );
      applyVerificationResponseToCandidateBoard(res, selected);
      return;
    }
    const res = await runPreset(
      [
        "아래 집행 후보 종목들을 v34/뉴스 맥락으로 실행 관점 대응안으로 정리해줘.",
        "각 종목별 진입 전 체크포인트, 무효화 조건, 리스크를 포함해줘.",
        "",
        "[집행 후보 목록]",
        ...lines,
      ].join("\n"),
      { contextMode: "v34_linked", timeoutMs: 600000 },
      "집행 모드 (후보 보드 기준)"
    );
    applyExecutionResponseToCandidateBoard(res, selected);
  }

  async function runInvestmentModePreset(mode: InvestmentOperatingMode) {
    const startedAt = Date.now();
    const runId = `inv_mode_${mode}_${startedAt}`;
    const baseLabel = `${getInvestmentModeLabel(mode)} 모드`;
    appendInvestmentModeHistory({
      id: runId,
      mode,
      label: baseLabel,
      status: "running",
      startedAt,
      sourceLabel: baseLabel,
    });
    if (mode === "discovery") {
      const res = await runPreset(
        [
          "오늘 뉴스, 최근 맥락, 과거 패턴/역사 관점을 종합해서 시장이 간과했을 수 있는 구체 종목 후보를 제시해줘.",
          "v34 결과가 없더라도 진행해줘.",
          "출력 규칙:",
          "- KR/US 포함 가능",
          "- 종목별로 왜 지금 시장이 덜 보고 있는지(비대중 포인트) 핵심 근거",
          "- 무효화 조건/리스크 포인트",
          "- 관찰 우선/탐색 후보/보류를 구분",
          "- 확신 없으면 No Trade/추가 관찰을 정상 결과로 제시",
        ].join("\n"),
        { contextMode: "news_stock", timeoutMs: 600000 },
        "탐색 모드 (비대중 종목 발굴)"
      );
      if (!res) {
        updateInvestmentModeHistory(runId, {
          status: "fail",
          finishedAt: Date.now(),
          issueHint: "뉴스 컨텍스트 사전조건으로 실행이 보류되었거나 취소됨",
        });
        return;
      }
      updateInvestmentModeHistory(runId, {
        status: res?.ok === false || String(res?.status || "") === "fail" ? "fail" : "pass",
        finishedAt: Date.now(),
        label: "탐색 모드 (비대중 종목 발굴)",
        sourceLabel: "탐색 모드 (비대중 종목 발굴)",
        intent: String(res?.intent || res?.payload?.intent || ""),
      });
      if (!(res?.ok === false || String(res?.status || "") === "fail")) {
        autoHandleDiscoveryCandidatesFromRunResponse(res);
      }
      return;
    }
    if (mode === "execution") {
      const res = await runPreset(
        [
          "v34 상위 종목과 최신 뉴스/맥락을 결합해서 오늘 실행 관점의 대응안을 제시해줘.",
          "출력 규칙:",
          "- v34 기반 우선순위 유지",
          "- Top Pick / 관찰 / 헤지 관점 구분",
          "- 진입 전 체크포인트와 무효화 조건 포함",
          "- 과도한 확신 표현 금지, 리스크 먼저 제시",
        ].join("\n"),
        { contextMode: "v34_linked", timeoutMs: 600000 },
        "집행 모드 (v34 기반 대응)"
      );
      updateInvestmentModeHistory(runId, {
        status: !res || res?.ok === false || String(res?.status || "") === "fail" ? "fail" : "pass",
        finishedAt: Date.now(),
        label: "집행 모드 (v34 기반 대응)",
        sourceLabel: "집행 모드 (v34 기반 대응)",
        intent: String(res?.intent || res?.payload?.intent || ""),
        issueHint: !res ? "실행 보류/취소" : "",
      });
      return;
    }
    const res = await runPreset(
      [
        "오늘 기준 후보 종목/아이디어를 검증 모드로 점검해줘.",
        "반대 논리, 놓친 리스크, 유동성/체결 리스크, 테마 과열 가능성, 전제 붕괴 조건을 먼저 제시해줘.",
        "최종 출력은 유지/보류/제외로 정리하고, 추가 확인해야 할 데이터도 적어줘.",
      ].join("\n"),
      { contextMode: "news_stock", timeoutMs: 600000 },
      "검증 모드 (반대논리/리스크 점검)"
    );
    updateInvestmentModeHistory(runId, {
      status: !res || res?.ok === false || String(res?.status || "") === "fail" ? "fail" : "pass",
      finishedAt: Date.now(),
      label: "검증 모드 (반대논리/리스크 점검)",
      sourceLabel: "검증 모드 (반대논리/리스크 점검)",
      intent: String(res?.intent || res?.payload?.intent || ""),
      issueHint: !res ? "실행 보류/취소" : "",
    });
  }

  async function runReplayFromChangelog(row: any) {
    const query = String(row?.command_norm || row?.command_preview || "").trim();
    if (!query) {
      log("REPLAY SKIP: changelog query empty");
      return;
    }
    setShowGrowthPopover(false);
    const cmd = `/replay ${query}`;
    setInput(cmd);
    log(`REPLAY FROM CHANGELOG: ${query.slice(0, 80)}`);
    await runEmergence(cmd, { timeoutMs: 120000 });
  }

  async function runGuidedAction(
    actionKey: GuidedActionKey,
    ctx?: { bannerId?: string; stepIndex?: number; actionKeys?: GuidedActionKey[] }
  ) {
    const bannerId = String(ctx?.bannerId || "");
    const stepKey = bannerId ? `${bannerId}:${actionKey}` : actionKey;
    if (bannerId && Array.isArray(ctx?.actionKeys) && Number.isFinite(ctx?.stepIndex as number)) {
      const stepIndex = Number(ctx?.stepIndex || 0);
      setGuidedActionStepPhases((prev) => {
        const next = { ...prev };
        for (let i = Math.max(0, stepIndex + 1); i < ctx!.actionKeys!.length; i += 1) {
          delete next[`${bannerId}:${ctx!.actionKeys![i]}`];
        }
        next[stepKey] = { phase: "running", updatedAt: Date.now(), message: "" };
        return next;
      });
    } else {
      setGuidedActionStepPhases((prev) => ({ ...prev, [stepKey]: { phase: "running", updatedAt: Date.now(), message: "" } }));
    }
    try {
      let result: GuidedActionExecResult = { ok: true };
      if (actionKey === "devassist_diag_refresh") {
        result = await refreshDevAssist(false);
      } else if (actionKey === "devassist_probe_lmstudio") {
        result = await runDevAssistRecover("probe_lmstudio", false);
      } else if (actionKey === "devassist_recover_auto_safe") {
        result = await runDevAssistRecover("auto_safe", false);
      } else if (actionKey === "devassist_load_lm") {
        result = await runDevAssistRecover("load_lmstudio_models", false);
      } else if (actionKey === "devassist_suggest") {
        result = await runDevAssistSuggest();
      } else if (actionKey === "learning_compact") {
        result = await runLearningCompact(false);
      } else if (actionKey === "learning_compact_force") {
        result = await runLearningCompact(true);
      }
      setGuidedActionStepPhases((prev) => ({
        ...prev,
        [stepKey]: {
          phase: result.ok ? "done" : "error",
          updatedAt: Date.now(),
          message: String(result?.message || "").trim(),
        },
      }));
    } catch {
      setGuidedActionStepPhases((prev) => ({ ...prev, [stepKey]: { phase: "error", updatedAt: Date.now(), message: "알 수 없는 오류" } }));
    }
  }

  function isGuidedActionDisabled(actionKey: GuidedActionKey): boolean {
    if (!connected) return true;
    if (actionKey === "devassist_suggest") return busy || devAssistSuggestBusy;
    if (
      actionKey === "devassist_diag_refresh" ||
      actionKey === "devassist_probe_lmstudio" ||
      actionKey === "devassist_recover_auto_safe" ||
      actionKey === "devassist_load_lm"
    ) {
      return busy || devAssistBusy;
    }
    if (actionKey === "learning_compact" || actionKey === "learning_compact_force") {
      return busy || learningCompactBusy;
    }
    return busy;
  }

  function renderGuidedActionBanners(position: "near_input") {
    if (guidedActionBanners.length === 0) return null;
    const isNearInput = position === "near_input";
    return (
      <div className={isNearInput ? "mt-3 space-y-2" : "mt-3 space-y-2"}>
        {guidedActionBanners.map((banner) => {
          const badgeStyleByTone: Record<DevAssistRepairBadgeTone, React.CSSProperties> = {
            idle: styles.badge,
            ok: styles.okBadge,
            warn: styles.warnBadge,
            err: styles.errBadge,
          };
          const badgeStyle = badgeStyleByTone[getGuidedActionBannerBadgeTone(banner.severity)];
          const panelStyle = getGuidedActionPanelStyle(banner.severity, isNearInput, styles.subpanel, styles.warn);
          const nearInputLabelStyle = badgeStyleByTone[getGuidedActionNearInputLabelTone(banner.severity)];
          const primaryActionChipStyle = GUIDED_ACTION_PRIMARY_CHIP_STYLE;
          const {
            seqText,
            stepStates,
            stepProgressSummary,
            actionKeys,
            hasDiagThenSuggest,
            hasLmProbeThenLoad,
            diagStepPhase,
            suggestStepPhase,
          } = getGuidedActionBannerRuntimeSummary(banner, guidedActionStepPhases);
          const {
            warnErrFindings,
            recentTraceFailCount,
            hasDiagData,
            lmProbe,
            lmReachable,
            lmMissingConfigured,
          } = getDevAssistGuidedSignalSummary(devAssist, devAssistFindings);
          const repairUiSummary = getDevAssistRepairBannerUiSummary({
            proposals: devAssistProposals,
            devAssistRepairCycleAligned,
            devAssistRepairCycleId,
            devAssistPreviewCycleMap,
            devAssistPreviewMap,
            devAssistApplyResultCycleId,
            devAssistApplyTx,
            devAssistApplyBusy,
            devAssistPreviewBusy,
            devAssistPreviewingProposalId,
            hasFailedRerunCommand: Boolean(lastFailedRunRequest?.command),
          });
          const {
            l3ProposalCount,
            firstProposal,
            firstProposalId,
            firstProposalTitle,
            firstProposalWhy,
            activeRepairCycleId,
            cycleOutOfSync,
            firstProposalPreview,
            firstPreviewChecked,
            firstPreviewAllowed,
            previewAllowedCount,
            previewBlockedCount,
            previewUncheckedCount,
            cycleApplyTx,
            hasStaleApplyTx,
            applyValidationOk,
            applyValidationKnown,
            firstIsApplied,
            repairStageKey,
            repairStageLabel,
            repairNextAction,
            repairStepPhaseSummary,
            todoLines,
            todoUiFlags,
            cardVisibility,
            restartGuidance,
          } = repairUiSummary;
          const rerunFailedLabel = String(lastFailedRunRequest?.sourceLabel || lastFailedRunRequest?.command || "").trim();
          const repairStageBadgeStyle =
            badgeStyleByTone[getDevAssistRepairStageBadgeTone(repairStageKey)];
          const previewStepPhaseLabel = repairStepPhaseSummary.previewStepPhaseLabel;
          const previewStepPhaseStyle = badgeStyleByTone[repairStepPhaseSummary.previewStepPhaseTone];
          const applyStepPhaseLabel = repairStepPhaseSummary.applyStepPhaseLabel;
          const applyStepPhaseStyle = badgeStyleByTone[repairStepPhaseSummary.applyStepPhaseTone];
          const {
            showTodoRerunFailedButton,
            showTodoBlockedAutoWarning,
            showTodoEscalationModes,
          } = todoUiFlags;
          const {
            compactProposalContextCard,
            compactPreviewSummaryCard,
            showProposalContextCard,
            showQuickFirstProposalActionCard,
            showFirstPreviewSummaryCard,
          } = cardVisibility;
          const stepDecision = hasDiagThenSuggest
            ? getDevAssistSuggestStepDecision({
                diagStepPhase,
                devAssistBusy,
                hasDiagData,
                devAssistSuggestBusy,
                devAssistSuggestError,
                warnErrFindingCount: warnErrFindings.length,
                recentTraceFailCount,
                suggestStepPhase,
                l3ProposalCount,
              })
            : hasLmProbeThenLoad
              ? getLmReloadStepDecision({
                  devAssistBusy,
                  lmReachable,
                  lmMissingConfigured,
                })
              : getDefaultGuidedActionStepDecision();
          const stepDecisionTitle = stepDecision.title;
          const stepDecisionBody = stepDecision.body;
          const stepDecisionStatus = stepDecision.status;
          const stepProgressHeadline = getGuidedActionStepProgressHeadline(stepProgressSummary);
          const stepDecisionBadge = getGuidedActionDecisionBadge(stepDecisionStatus);
          const bannerPanelVisibility = getGuidedActionBannerPanelVisibility({
            actionCount: banner.actions.length,
            actionKeys,
            hasDiagThenSuggest,
            diagStepPhase,
            hasDiagData,
            suggestStepPhase,
            devAssistSuggestBusy,
            devAssistSuggestError,
            l3ProposalCount,
            isNearInput,
            hasStepDecisionTitle: !!stepDecisionTitle,
          });
          const {
            showSequenceHint,
            showStepProgressPanel,
            showStepDecisionPanel,
            showDiagSummaryCard,
            showL3JumpLink,
            showSuggestResultSummaryPanel,
            showSuggestZeroResultPanel,
            showSuggestErrorPanel,
            showNearInputFooterNote,
          } = bannerPanelVisibility;
          const renderRepairTodoCard = () => {
            const verifySummary = devAssistFrontendVerifyResult?.summary;
            const verifyIssues = Array.isArray(devAssistFrontendVerifyResult?.issues) ? devAssistFrontendVerifyResult.issues : [];
            const verifySteps = Array.isArray(devAssistFrontendVerifyResult?.steps) ? devAssistFrontendVerifyResult.steps : [];
            const verifyTone: DevAssistRepairBadgeTone =
              devAssistFrontendVerifyBusy
                ? "warn"
                : devAssistFrontendVerifyError
                  ? "err"
                  : devAssistFrontendVerifyResult
                    ? (devAssistFrontendVerifyResult.ok ? "ok" : "err")
                    : "idle";
            const verifyStatusLabel = devAssistFrontendVerifyBusy
              ? "오류 확인 실행 중..."
              : devAssistFrontendVerifyError
                ? "오류 확인 호출 실패"
                : devAssistFrontendVerifyResult
                  ? (devAssistFrontendVerifyResult.ok ? "오류 없음(PASS)" : "오류 발견(FAIL)")
                  : "아직 오류 확인 전";
            const verifyTopIssues = verifyIssues.slice(0, 3);
            const verifyFailureSummary = getFrontendVerifyFirstFailSummary(devAssistFrontendVerifyResult);
            const envNodeFound = devAssistFrontendVerifyResult?.environment?.node?.found !== false;
            const envNpmFound = devAssistFrontendVerifyResult?.environment?.npm?.found !== false;
            const envFrontendReady = devAssistFrontendVerifyResult?.summary?.frontend_ready !== false;
            const verifyProgressLine = devAssistFrontendVerifyBusy
              ? "진행 중: 프론트 타입체크 → 빌드 자동 점검을 실행하고 있습니다. 버튼이 `오류 확인 중...`으로 바뀌면 정상 시작된 상태입니다."
              : devAssistFrontendVerifyResult
                ? `완료: ${devAssistFrontendVerifyResult.ok ? "오류 자동 점검 통과" : "오류 자동 점검 실패"}`
                : "대기: 아직 오류 확인을 실행하지 않았습니다.";
            const verifyNextActionLine = devAssistFrontendVerifyBusy
              ? "다음 액션: 완료 표시가 나오면 이슈 수/최근 오류 위치를 확인하세요."
              : devAssistFrontendVerifyError
                ? "다음 액션: 백엔드 연결/상태를 확인한 뒤 다시 `오류 확인 시작 (자동)`을 누르세요."
                : devAssistFrontendVerifyResult
                  ? (devAssistFrontendVerifyResult.ok
                      ? "다음 액션: 화면 새로고침 또는 기능 클릭으로 결과를 확인하세요. 이상하면 다시 오류 확인 버튼을 누르세요."
                      : "다음 액션: 아래 구조화 오류 원문을 복사해 Codex 창에 붙여넣으세요.")
                  : "다음 액션: 코드 수정 후 `오류 확인 시작 (자동)`을 눌러 현재 상태를 확인하세요.";
            return (
              <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="font-semibold" style={styles.accent}>지금 할 일</div>
                  <span className="text-[10px] font-semibold" style={repairStageBadgeStyle}>{repairStageLabel}</span>
                </div>
                <div className="mt-1 space-y-1" style={styles.muted}>
                  {todoLines.map((line, idx) => (
                    <div key={`todo_${banner.id}_${idx}`}>{idx + 1}) {line}</div>
                  ))}
                </div>
                <div className="mt-2 rounded-md p-2" style={styles.subpanel}>
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="font-semibold" style={styles.accent}>화면 오류 확인 (자동 점검)</div>
                    <span className="text-[10px] font-semibold" style={badgeStyleByTone[verifyTone]}>
                      {verifyStatusLabel}
                    </span>
                    {verifySummary?.duration_ms ? (
                      <span className="text-[10px] font-semibold" style={styles.badge}>
                        {Math.max(1, Math.round(Number(verifySummary.duration_ms || 0) / 1000))}초
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      className="rounded-lg px-2 py-1 text-[11px] font-medium"
                      style={styles.btnPrimary}
                      disabled={busy || devAssistFrontendVerifyBusy}
                      onClick={() => void runDevAssistFrontendVerify("quick")}
                      title="typecheck + build 순서로 실행"
                    >
                      {devAssistFrontendVerifyBusy ? "오류 확인 중..." : "오류 확인 시작 (자동)"}
                    </button>
                    <details className="rounded-lg" style={styles.btn}>
                      <summary className="cursor-pointer list-none px-2 py-1 text-[11px] font-medium">고급 옵션 (빠른 타입만)</summary>
                      <div className="mt-1 px-2 pb-2">
                        <div className="pb-1 text-[10px]" style={styles.muted}>빌드는 생략하고 타입 오류만 빠르게 확인합니다.</div>
                        <button
                          className="rounded-lg px-2 py-1 text-[11px] font-medium"
                          style={styles.btn}
                          disabled={busy || devAssistFrontendVerifyBusy}
                          onClick={() => void runDevAssistFrontendVerify("typecheck")}
                          title="빠르게 타입 오류만 확인"
                        >
                          빠른 오류 확인 (타입만)
                        </button>
                      </div>
                    </details>
                  </div>
                  <div className="mt-1" style={styles.muted}>
                    수정 후에는 캡처 없이 이 버튼으로 현재 에러 위치(파일/라인)를 바로 확인하세요. 프론트 변경은 보통 대화창 종료 재실행보다 새로고침/핫리로드 확인이 먼저입니다.
                  </div>
                  <div className="mt-1" style={styles.muted}>현재 상태: {verifyProgressLine}</div>
                  <div className="mt-1" style={styles.muted}>{verifyNextActionLine}</div>
                  {devAssistFrontendVerifyError && (
                    <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                      <div className="font-semibold" style={{ color: "#991b1b" }}>오류 확인 호출 실패</div>
                      <div className="mt-1 break-all" style={styles.muted}>{devAssistFrontendVerifyError}</div>
                    </div>
                  )}
                  {devAssistFrontendVerifyResult && (
                    <div className="mt-2 rounded-md p-2" style={styles.card2}>
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="font-semibold" style={styles.accent}>오류 확인 결과 요약 ({String(devAssistFrontendVerifyResult.mode || "quick")})</div>
                        <span className="text-[10px] font-semibold" style={badgeStyleByTone[devAssistFrontendVerifyResult.ok ? "ok" : "err"]}>
                          {String(devAssistFrontendVerifyResult.message || (devAssistFrontendVerifyResult.ok ? "통과" : "실패"))}
                        </span>
                      </div>
                      <div className="mt-1 flex flex-wrap gap-2" style={styles.muted}>
                        <span className="text-[10px] font-semibold" style={styles.badge}>
                          단계 {Number(verifySummary?.passed_steps || 0)}/{Number(verifySummary?.total_steps || verifySteps.length || 0)} 통과
                        </span>
                        <span className="text-[10px] font-semibold" style={Number(verifySummary?.issue_count || 0) > 0 ? styles.errBadge : styles.okBadge}>
                          이슈 {Number(verifySummary?.issue_count || 0)}건
                        </span>
                        {!envFrontendReady && <span className="text-[10px] font-semibold" style={styles.warnBadge}>frontend/package.json 확인 필요</span>}
                        {!envNodeFound && <span className="text-[10px] font-semibold" style={styles.warnBadge}>Node 설치 필요</span>}
                        {!envNpmFound && <span className="text-[10px] font-semibold" style={styles.warnBadge}>npm 설치 필요</span>}
                      </div>
                      {verifySteps.length > 0 && (
                        <div className="mt-1 space-y-1" style={styles.muted}>
                          {verifySteps.slice(0, 3).map((s, i) => (
                            <div key={`verify_step_${banner.id}_${i}`}>
                              - {String(s?.name || `step_${i + 1}`)}: {s?.ok ? "PASS" : (s?.skipped ? "SKIPPED" : "FAIL")}
                              {typeof s?.issue_count === "number" ? ` · issues=${s.issue_count}` : ""}
                              {typeof s?.duration_ms === "number" ? ` · ${Math.max(1, Math.round(Number(s.duration_ms || 0) / 1000))}s` : ""}
                            </div>
                          ))}
                        </div>
                      )}
                      {verifyTopIssues.length > 0 && (
                        <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                          <div className="font-semibold" style={{ color: "#991b1b" }}>상위 에러 위치 (캡처 없이 사용)</div>
                          <div className="mt-1 space-y-1" style={styles.muted}>
                            {verifyTopIssues.map((issue, i) => {
                              const file = String(issue?.file || "");
                              const line = Number(issue?.line || 0);
                              const col = Number(issue?.column || 0);
                              const loc = file ? `${file}${line > 0 ? `:${line}${col > 0 ? `:${col}` : ""}` : ""}` : "";
                              return (
                                <div key={`verify_issue_${banner.id}_${i}`}>
                                  - {issue?.step ? `[${String(issue.step)}] ` : ""}
                                  {loc || "(위치 미상)"} {issue?.code ? `(${String(issue.code)}) ` : ""}
                                  {String(issue?.message || "").slice(0, 160)}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                      {!devAssistFrontendVerifyResult.ok && verifyTopIssues.length === 0 && verifyFailureSummary && (
                        <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                          <div className="font-semibold" style={{ color: "#991b1b" }}>실패 로그 요약</div>
                          <div className="mt-1 break-all" style={styles.muted}>{verifyFailureSummary}</div>
                        </div>
                      )}
                      {devAssistFrontendVerifyResult?.ui_hint?.restart_note && (
                        <div className="mt-1" style={styles.muted}>
                          {String(devAssistFrontendVerifyResult.ui_hint.restart_note)}
                        </div>
                      )}
                    </div>
                  )}
                </div>
                {showTodoRerunFailedButton && (
                  <div className="mt-2">
                    <button
                      className="rounded-lg px-2 py-1 text-[11px] font-medium"
                      style={styles.btnPrimary}
                      disabled={busy}
                      onClick={() => {
                        const req = lastFailedRunRequest;
                        if (!req?.command) return;
                        const label = req.sourceLabel || "방금 실패한 작업";
                        log(`RERUN FAILED TASK: ${label}`);
                        runPreset(req.command, req.runOpts, req.sourceLabel, true);
                      }}
                      title={lastFailedRunRequest?.command}
                    >
                      방금 실패한 작업 다시 실행{rerunFailedLabel ? ` (${rerunFailedLabel.slice(0, 24)})` : ""}
                    </button>
                  </div>
                )}
                {showTodoBlockedAutoWarning && (
                  <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                    <div className="font-semibold" style={{ color: "#991b1b" }}>중요</div>
                    <div className="mt-1" style={styles.muted}>
                      현재 검사된 제안이 모두 `BLOCKED`면 자동 수정이 적용되지 않습니다. 이 경우 바로 재실행해도 해결되지 않을 수 있으니, 다른 제안을 프리뷰 검증 또는 수동 검토가 먼저 필요합니다.
                    </div>
                  </div>
                )}
                {showTodoEscalationModes && (
                  <div className="mt-2">
                    <div className="mb-1" style={styles.muted}>Codex 에스컬레이션 패킷 (모드 선택)</div>
                    {renderDevAssistEscalationModeButtons({
                      proposalId: firstProposalId || undefined,
                      previewStatus: !firstPreviewChecked ? "UNCHECKED" : (firstPreviewAllowed ? "ALLOWED" : "BLOCKED"),
                      applyStatus: applyValidationKnown ? (applyValidationOk ? "PASS" : "FAIL") : undefined,
                    })}
                  </div>
                )}
              </div>
            );
          };
          const renderFirstProposalQuickActionCard = () => (
            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
              <div className="font-semibold" style={styles.accent}>자동 수정 실행 (고급 · 첫 제안)</div>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  className="rounded-lg px-2 py-1 text-[11px] font-medium"
                  style={styles.btn}
                  disabled={busy || !firstProposalId || devAssistPreviewBusy}
                  onClick={() => firstProposalId && runDevAssistApplyPreview(firstProposalId)}
                  title={firstProposalId || "proposal id 없음"}
                >
                  {devAssistPreviewBusy && devAssistPreviewingProposalId === firstProposalId ? "프리뷰 검사 중..." : "첫 제안 L3 프리뷰 검증"}
                </button>
                <button
                  className="rounded-lg px-2 py-1 text-[11px] font-medium"
                  style={firstPreviewAllowed && !(firstIsApplied && applyValidationOk) ? styles.btnPrimary : styles.btn}
                  disabled={
                    busy ||
                    !firstProposalId ||
                    devAssistApplyBusy ||
                    !firstPreviewAllowed ||
                    (firstIsApplied && applyValidationOk)
                  }
                  onClick={() => firstProposalId && runDevAssistApply(firstProposalId)}
                  title={
                    firstIsApplied && applyValidationOk
                      ? "이미 적용 완료(PASS)"
                      : firstPreviewAllowed
                        ? "프리뷰 검증 통과 후 적용 가능"
                        : "먼저 L3 프리뷰 검증 필요"
                  }
                >
                  {devAssistApplyBusy
                    ? "자동 수정 적용 중..."
                    : firstIsApplied && applyValidationOk
                      ? "첫 제안 자동 수정 적용 완료"
                      : firstPreviewAllowed
                        ? "첫 제안 자동 수정 적용"
                        : "첫 제안 자동 수정 적용 (프리뷰 먼저)"}
                </button>
              </div>
            </div>
          );
          const renderFirstPreviewSummaryCard = () => (
            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-semibold" style={styles.accent}>첫 제안 프리뷰 결과 요약 (입력창 아래)</div>
                {compactPreviewSummaryCard && (
                  <span className="text-[10px] font-semibold" style={styles.badge}>요약 표시</span>
                )}
              </div>
              <div className="mt-1 space-y-1" style={styles.muted}>
                <div>
                  결과: {firstPreviewAllowed ? "자동 적용 허용 (ALLOWED)" : "자동 적용 차단 (BLOCKED)"}
                </div>
                {Array.isArray(firstProposalPreview?.preview?.touched_files) && firstProposalPreview.preview.touched_files.length > 0 && (
                  <div>
                    수정 대상 파일: {firstProposalPreview.preview.touched_files.slice(0, 3).join(", ")}
                  </div>
                )}
                {Array.isArray(firstProposalPreview?.preview?.reasons) && firstProposalPreview.preview.reasons.length > 0 && (
                  compactPreviewSummaryCard ? (
                    <details className="mt-1">
                      <summary className="cursor-pointer select-none rounded-md px-2 py-1 text-[11px] font-semibold" style={firstPreviewAllowed ? styles.subpanel : { background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)", color: "#991b1b" }}>
                        {firstPreviewAllowed ? "검증 메모 자세히 보기" : `차단 사유 자세히 보기 (${firstProposalPreview.preview.reasons.length})`}
                      </summary>
                      <div className="mt-2 rounded-md p-2" style={firstPreviewAllowed ? styles.subpanel : { background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                        <div className="font-semibold" style={styles.accent}>
                          {firstPreviewAllowed ? "검증 메모" : "차단 사유"}
                        </div>
                        <div className="mt-1 space-y-1">
                          {firstProposalPreview.preview.reasons.slice(0, 6).map((r: any, i: number) => (
                            <div key={i}>- {String(r)}</div>
                          ))}
                        </div>
                      </div>
                    </details>
                  ) : (
                    <div className="mt-1 rounded-md p-2" style={firstPreviewAllowed ? styles.subpanel : { background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                      <div className="font-semibold" style={styles.accent}>
                        {firstPreviewAllowed ? "검증 메모" : "차단 사유"}
                      </div>
                      <div className="mt-1 space-y-1">
                        {firstProposalPreview.preview.reasons.slice(0, 4).map((r: any, i: number) => (
                          <div key={i}>- {String(r)}</div>
                        ))}
                      </div>
                    </div>
                  )
                )}
              </div>
            </div>
          );
          const renderRepairStatusSummaryCard = () => (
            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-semibold" style={styles.accent}>이번 수리 사이클 상태 (통합)</div>
                <span className="text-[10px] font-semibold" style={repairStageBadgeStyle}>{repairStageLabel}</span>
              </div>
              {cycleOutOfSync && (
                <div className="mt-1 rounded-md p-2" style={{ background: "rgba(245,158,11,0.06)", border: "1px solid rgba(245,158,11,0.16)" }}>
                  <div className="font-semibold" style={{ color: "#92400e" }}>수리 사이클 갱신 필요</div>
                  <div className="mt-1" style={styles.muted}>
                    현재 제안 목록이 마지막 `3단계 코드 수정 제안 보기` 실행 때와 달라 이전 프리뷰/적용 결과를 숨겼습니다. `3단계 코드 수정 제안 보기`를 다시 눌러 이번 수리 사이클 기준으로 진행하세요.
                  </div>
                </div>
              )}
              <div className="mt-2 flex flex-wrap gap-2">
                <span className="text-[10px] font-semibold" style={styles.okBadge}>1) 제안 생성 완료</span>
                <span className="text-[10px] font-semibold" style={previewStepPhaseStyle}>2) 프리뷰 {previewStepPhaseLabel}</span>
                <span className="text-[10px] font-semibold" style={applyStepPhaseStyle}>3) 자동 수정 적용 {applyStepPhaseLabel}</span>
              </div>
              <div className="mt-2" style={styles.muted}>
                다음 액션: {repairNextAction}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                <span className="text-[10px] font-semibold" style={styles.badge}>검사 전 {previewUncheckedCount}</span>
                <span className="text-[10px] font-semibold" style={previewAllowedCount > 0 ? styles.okBadge : styles.badge}>허용(ALLOWED) {previewAllowedCount}</span>
                <span className="text-[10px] font-semibold" style={previewBlockedCount > 0 ? styles.errBadge : styles.badge}>차단(BLOCKED) {previewBlockedCount}</span>
                {devAssistPreviewBusy && <span className="text-[10px] font-semibold" style={styles.warnBadge}>프리뷰 검사 중...</span>}
                {devAssistApplyBusy && <span className="text-[10px] font-semibold" style={styles.warnBadge}>자동 수정 적용 중...</span>}
                {activeRepairCycleId > 0 && (
                  <span className="text-[10px] font-semibold" style={styles.badge}>
                    이번 수리 사이클 {new Date(devAssistRepairCycleStartedAtMs || activeRepairCycleId).toLocaleTimeString("ko-KR", { hour12: false })}
                  </span>
                )}
              </div>
              {cycleApplyTx && (
                <div className="mt-1" style={styles.muted}>
                  최근 자동 수정 적용 결과: {applyValidationKnown ? (applyValidationOk ? "PASS" : "FAIL") : String(cycleApplyTx?.status || "-")}
                  {cycleApplyTx?.tx_id ? ` · tx=${String(cycleApplyTx.tx_id)}` : ""}
                  {firstIsApplied ? " · 첫 제안 적용 결과" : ""}
                </div>
              )}
              <div className="mt-2 rounded-md p-2" style={styles.subpanel}>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="font-semibold" style={styles.accent}>재시작/반영 안내</div>
                  <span className="text-[10px] font-semibold" style={badgeStyleByTone[restartGuidance.tone]}>
                    {restartGuidance.label}
                  </span>
                </div>
                <div className="mt-1" style={styles.muted}>
                  {restartGuidance.detail}
                </div>
              </div>
              {hasStaleApplyTx && !cycleOutOfSync && (
                <div className="mt-1" style={styles.muted}>
                  이전 수리 사이클의 자동 수정 적용 결과는 아래 `L3 Apply Result` 영역에서 확인할 수 있습니다.
                </div>
              )}
              <div className="mt-2 space-y-1" style={styles.muted}>
                <div>- `아직 검사 전`: 지금 할 일은 `L3 프리뷰 검증` 버튼 누르기</div>
                <div>- `자동 적용 허용 (ALLOWED)`: 다음 액션은 `자동 수정 적용` 버튼 누르기</div>
                <div>- `자동 적용 차단 (BLOCKED)`: 다른 제안을 프리뷰 검증하거나 수동 검토로 전환</div>
              </div>
            </div>
          );
          const renderProposalContextCard = () => (
            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-semibold" style={styles.accent}>무엇을 수정하려는지 / 왜 하는지</div>
                {compactProposalContextCard && (
                  <span className="text-[10px] font-semibold" style={styles.badge}>요약 표시</span>
                )}
              </div>
              {compactProposalContextCard ? (
                <>
                  <div className="mt-1 flex flex-wrap gap-2" style={styles.muted}>
                    <span className="text-[10px] font-semibold" style={styles.badge}>
                      대상 {String(firstProposal?.scope || "설정/코드 패치")}
                    </span>
                    <span className="text-[10px] font-semibold" style={styles.badge}>
                      위험도 {String(firstProposal?.risk || "-")}
                    </span>
                    <span>
                      기대 효과: {(firstProposalWhy || "반복되는 실패/경고 신호를 줄이고 실행 성공 가능성을 높이기 위함").slice(0, 90)}
                      {(firstProposalWhy || "").length > 90 ? "..." : ""}
                    </span>
                  </div>
                  <details className="mt-2">
                    <summary className="cursor-pointer select-none text-[11px]" style={styles.accent}>
                      제안 상세 보기
                    </summary>
                    <div className="mt-2 space-y-1" style={styles.muted}>
                      <div>- 수정 대상: {String(firstProposal?.scope || "설정/코드 패치")}</div>
                      <div>- 위험도: {String(firstProposal?.risk || "-")}</div>
                      <div>- 기대 효과: {firstProposalWhy || "반복되는 실패/경고 신호를 줄이고 실행 성공 가능성을 높이기 위함"}</div>
                    </div>
                  </details>
                </>
              ) : (
                <div className="mt-1 space-y-1" style={styles.muted}>
                  <div>- 수정 대상: {String(firstProposal?.scope || "설정/코드 패치")}</div>
                  <div>- 위험도: {String(firstProposal?.risk || "-")}</div>
                  <div>- 기대 효과: {firstProposalWhy || "반복되는 실패/경고 신호를 줄이고 실행 성공 가능성을 높이기 위함"}</div>
                </div>
              )}
            </div>
          );
          const renderFirstProposalHeaderSummary = () => (
            <>
              <div className="mt-2 text-[12px]" style={styles.title}>
                첫 제안: {firstProposalTitle}
              </div>
              <div className="mt-1 text-[11px]" style={styles.muted}>
                {firstProposalWhy || "이 제안은 최근 실패/경고 신호를 줄이기 위한 수정안입니다."}
              </div>
            </>
          );
          const renderFirstPreviewStatusRow = () => (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-semibold" style={styles.badge}>프리뷰 상태</span>
              {!firstPreviewChecked ? (
                <span className="text-[10px] font-semibold" style={styles.warnBadge}>아직 검사 전</span>
              ) : firstPreviewAllowed ? (
                <span className="text-[10px] font-semibold" style={styles.okBadge}>자동 적용 허용 (ALLOWED)</span>
              ) : (
                <span className="text-[10px] font-semibold" style={styles.errBadge}>자동 적용 차단 (BLOCKED)</span>
              )}
            </div>
          );
          const renderStepProgressPanel = () => (
            <div className="mt-2 rounded-lg p-2 text-[11px]" style={styles.subpanel}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold" style={styles.accent}>단계 진행 상태</span>
                {stepProgressHeadline && (
                  <span className="text-[10px] font-semibold" style={badgeStyleByTone[stepProgressHeadline.tone]}>
                    {stepProgressHeadline.text}
                  </span>
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {banner.actions.map((a, idx) => {
                  const phase = stepStates[idx];
                  const phaseDisplay = getGuidedActionStepPhaseDisplay(phase);
                  return (
                    <span key={`${banner.id}_step_state_${a.key}`} className="inline-flex items-center gap-1 text-[10px] font-medium">
                      <span style={styles.badge}>{idx + 1}</span>
                      <span style={styles.muted}>{a.label}</span>
                      <span className="rounded-full px-2 py-0.5" style={badgeStyleByTone[phaseDisplay.tone]}>{phaseDisplay.label}</span>
                    </span>
                  );
                })}
              </div>
            </div>
          );
          const renderStepDecisionPanel = () => (
            <div className="mt-2 rounded-lg p-2 text-[11px]" style={styles.subpanel}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-semibold" style={styles.accent}>{stepDecisionTitle}</div>
                {stepDecisionBadge && (
                  <span
                    className="rounded-full px-2 py-0.5 text-[10px] font-semibold"
                    style={badgeStyleByTone[stepDecisionBadge.tone]}
                  >
                    {stepDecisionBadge.label}
                  </span>
                )}
              </div>
              <div className="mt-1" style={styles.muted}>{stepDecisionBody}</div>
            </div>
          );
          const renderDiagSummaryCard = () => (
            <div className="mt-2 rounded-lg p-2" style={styles.subpanel}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-semibold" style={styles.okBadge}>1번 완료</span>
                <div className="text-[11px] font-semibold" style={styles.accent}>상태 진단 핵심 요약 (입력창 아래)</div>
              </div>
              <div className="mt-2 space-y-1 text-[11px]" style={styles.muted}>
                <div>
                  1) 진단 신호: 경고/오류 {warnErrFindings.length}건
                  {recentTraceFailCount > 0 ? ` · 최근 실패 기록 ${recentTraceFailCount}건` : ""}
                </div>
                <div>
                  2) LM Studio: {lmReachable === null ? "점검 정보 없음" : lmReachable ? "연결됨" : "연결 안 됨"}
                  {lmProbe ? ` · 미로드 모델 ${lmMissingConfigured}개` : ""}
                </div>
                <div>
                  3) 권장 조치: {warnErrFindings.length > 0 || recentTraceFailCount > 0
                    ? (actionKeys.includes("devassist_suggest")
                        ? "2번 '3단계 코드 수정 제안 보기'를 누르세요."
                        : "다음 권장 버튼을 순서대로 진행하세요.")
                    : "즉시 수정 필요 신호가 크지 않으므로 먼저 같은 실행을 다시 시도해도 됩니다."}
                </div>
              </div>
              {warnErrFindings.length > 0 && (
                <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                  <div className="font-semibold" style={styles.accent}>주요 진단 항목</div>
                  <div className="mt-1 space-y-1" style={styles.muted}>
                    {warnErrFindings.slice(0, 3).map((f: any, i: number) => (
                      <div key={i}>
                        - [{String(f?.severity || "").toUpperCase() || "WARN"}] {String(f?.message || f?.title || "-")}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          );
          const renderGuidedActionButtonsRow = () => {
            const primaryButtons = isNearInput
              ? (banner.actions.filter((a) => !!a.primary).length > 0
                  ? banner.actions.filter((a) => !!a.primary)
                  : banner.actions.slice(0, 1))
              : banner.actions;
            const advancedButtons = isNearInput
              ? banner.actions.filter((a) => !primaryButtons.includes(a))
              : [];
            const renderActionButton = (a: (typeof banner.actions)[number], idx: number) => (
              <button
                key={`${position}_${banner.id}_${a.key}`}
                className="rounded-xl px-3 py-2 text-[12px] font-medium inline-flex items-center gap-2"
                style={a.primary ? styles.btnPrimary : styles.btn}
                disabled={isGuidedActionDisabled(a.key)}
                onClick={() => runGuidedAction(a.key, { bannerId: banner.id, stepIndex: idx, actionKeys })}
                title={showSequenceHint ? `권장 순서 ${idx + 1}` : undefined}
              >
                {showSequenceHint && (
                  <span
                    className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1 text-[10px] font-semibold"
                    style={a.primary ? primaryActionChipStyle : styles.badge}
                  >
                    {idx + 1}
                  </span>
                )}
                <span>{a.label}</span>
                {(() => {
                  const stepMeta = guidedActionStepPhases[`${banner.id}:${a.key}`];
                  const phase = stepMeta?.phase || "idle";
                  if (phase === "idle") return null;
                  const phaseDisplay = getGuidedActionStepPhaseDisplay(phase, { errorLabel: "확인" });
                  const phaseStyle = a.primary ? primaryActionChipStyle : badgeStyleByTone[phaseDisplay.tone];
                  return (
                    <>
                      <span className="rounded-full px-2 py-0.5 text-[10px] font-semibold" style={phaseStyle}>
                        {phaseDisplay.label}
                      </span>
                      {phase === "error" && !!stepMeta?.message && (
                        <span
                          className="max-w-[180px] truncate rounded-full px-2 py-0.5 text-[10px] font-medium"
                          style={a.primary ? primaryActionChipStyle : styles.errBadge}
                          title={String(stepMeta.message)}
                        >
                          {String(stepMeta.message)}
                        </span>
                      )}
                    </>
                  );
                })()}
              </button>
            );
            return (
              <div className="mt-2 space-y-2">
                <div className="flex flex-wrap gap-2">
                  {primaryButtons.map((a, idx) => renderActionButton(a, banner.actions.indexOf(a)))}
                </div>
                {isNearInput && advancedButtons.length > 0 && (
                  <details className="rounded-lg p-2" style={styles.subpanel}>
                    <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                      고급 작업 펼치기 ({advancedButtons.length})
                    </summary>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {advancedButtons.map((a) => renderActionButton(a, banner.actions.indexOf(a)))}
                    </div>
                    <div className="mt-1 text-[11px]" style={styles.muted}>
                      버튼을 누르면 오른쪽 상태 칩으로 `진행 중/완료/확인`이 표시됩니다.
                    </div>
                  </details>
                )}
              </div>
            );
          };
          const renderL3JumpLinkRow = () => (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-semibold" style={styles.okBadge}>
                제안 {l3ProposalCount}건 생성됨
              </span>
              <span className="text-[11px]" style={styles.muted}>
                3단계 실행은 완료되었습니다. 아래 버튼으로 제안 목록 위치로 바로 이동해 주세요.
              </span>
              <button
                className="rounded-lg px-2 py-1 text-[11px] font-medium underline underline-offset-2"
                style={styles.btn}
                onClick={() => {
                  const firstProposalId = String((devAssistProposals?.[0] as any)?.proposal_id || "");
                  focusDevAssistProposals(`3단계 제안 ${l3ProposalCount}건 확인 중`, firstProposalId || undefined);
                }}
                disabled={busy}
                title="Dev Assist 패널로 이동"
              >
                여기 클릭하면 Dev Assist로 이동
              </button>
            </div>
          );
          const renderNearInputAdvancedContextPanels = () => {
            const hasAdvancedPanels =
              showSequenceHint ||
              showStepProgressPanel ||
              showStepDecisionPanel ||
              showDiagSummaryCard ||
              showL3JumpLink ||
              showNearInputFooterNote;
            if (!hasAdvancedPanels) return null;
            return (
              <details className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                  고급 상태/진단 보기
                </summary>
                {showSequenceHint && (
                  <div className="mt-2 text-[11px]" style={styles.muted}>
                    권장 순서: {seqText}
                  </div>
                )}
                {showStepProgressPanel && renderStepProgressPanel()}
                {showStepDecisionPanel && renderStepDecisionPanel()}
                {showDiagSummaryCard && renderDiagSummaryCard()}
                {showL3JumpLink && renderL3JumpLinkRow()}
                {showNearInputFooterNote && renderNearInputFooterNote()}
              </details>
            );
          };
          const renderSuggestResultSummaryPanel = () => (
            <div className="mt-2 rounded-lg p-2" style={styles.subpanel}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-semibold" style={styles.okBadge}>2번 완료</span>
                <div className="text-[11px] font-semibold" style={styles.accent}>3단계 코드 수정 제안 보기 결과 (입력창 아래 요약)</div>
              </div>
              {renderFirstProposalHeaderSummary()}
              {renderFirstPreviewStatusRow()}
              <div className="mt-2 text-[11px]" style={styles.muted}>
                기본 루프는 `오류 확인 시작 (자동)` → `오류 원문 복사` 순서로 진행하세요.
              </div>
              <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                <div className="font-semibold" style={styles.accent}>고급 L3 프리뷰/승인 버튼은 기본 UI에서 제외했습니다.</div>
                <div className="mt-1" style={styles.muted}>
                  제안 내용은 참고 정보로 확인하고, 실제 수정 요청은 위 오류 원문 복사 후 Codex 창에 붙여넣는 흐름으로 단순화했습니다.
                </div>
              </div>
            </div>
          );
          const renderSuggestZeroResultPanel = () => (
            <div className="mt-2 rounded-lg p-2" style={styles.subpanel}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-semibold" style={styles.warnBadge}>2번 완료</span>
                <div className="text-[11px] font-semibold" style={styles.accent}>제안 생성 결과: 0건</div>
              </div>
              <div className="mt-1 text-[11px]" style={styles.muted}>
                3단계 호출은 완료되었지만 생성된 코드 수정 제안이 없습니다. 이 경우 먼저 동일 요청을 재실행하거나 1단계 진단 결과/백엔드 로그를 다시 확인해 주세요.
              </div>
            </div>
          );
          const renderSuggestErrorPanel = () => (
            <div className="mt-2 rounded-lg px-2 py-2 text-[11px]" style={{ background: "rgba(239,68,68,0.06)", border: "1px solid rgba(239,68,68,0.16)", color: "#991b1b" }}>
              <div className="font-semibold">3단계 코드 수정 제안 보기 실행 실패</div>
              <div className="mt-1 break-all">
                {String(devAssistSuggestError)}
              </div>
              <div className="mt-1 opacity-80">
                백엔드가 중간에 종료되었거나 `/api/devassist/suggest` 호출이 실패한 상태입니다.
              </div>
              <div className="mt-2">
                {renderDevAssistEscalationModeButtons(undefined, "prefixed")}
              </div>
            </div>
          );
          const renderNearInputFooterNote = () => (
            <div className="mt-2 text-[11px]" style={styles.muted}>
              위 버튼은 아래 Inspector/Dev Assist 영역의 동일 버튼과 같은 동작입니다.
              {actionKeys.includes("devassist_suggest") ? " 3단계 제안 결과는 INSPECTOR > Dev Assist 영역에 표시됩니다." : ""}
            </div>
          );
          return (
            <div key={`${position}_${banner.id}`} className="rounded-xl p-3" style={panelStyle}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-semibold" style={badgeStyle}>
                  {isNearInput ? "작업 센터" : "권장 조치"}
                </span>
                {isNearInput && (
                  <span
                    className="text-[10px] font-semibold"
                    style={nearInputLabelStyle}
                  >
                    입력창 바로 아래 안내
                  </span>
                )}
                <div className="text-[12px] font-semibold" style={styles.title}>{banner.title}</div>
              </div>
              <div className="mt-2 text-[12px]" style={styles.muted}>{banner.message}</div>
              {!isNearInput && showSequenceHint && (
                <div className="mt-2 text-[11px]" style={styles.muted}>
                  권장 순서: {seqText}
                </div>
              )}
              {!isNearInput && showStepProgressPanel && renderStepProgressPanel()}
              {!isNearInput && showStepDecisionPanel && renderStepDecisionPanel()}
              {!isNearInput && showDiagSummaryCard && renderDiagSummaryCard()}
              {renderGuidedActionButtonsRow()}
              {isNearInput && renderNearInputAdvancedContextPanels()}
              {!isNearInput && showL3JumpLink && renderL3JumpLinkRow()}
              {showSuggestResultSummaryPanel && renderSuggestResultSummaryPanel()}
              {showSuggestZeroResultPanel && renderSuggestZeroResultPanel()}
              {showSuggestErrorPanel && renderSuggestErrorPanel()}
              {!isNearInput && showNearInputFooterNote && renderNearInputFooterNote()}
            </div>
          );
        })}
      </div>
    );
  }

  async function pollV34Job(jobId: string) {
    let done = false;
    while (!done) {
      try {
        const j = await safeFetch(`${apiBase}/v34/run/${jobId}`);
        const job = j?.job || {};
        setV34Job(job);
        const st = String(job?.status || "");
        if (st === "completed" || st === "failed") {
          done = true;
          log(`V34 ${st.toUpperCase()}: ${jobId}`);
          await refreshV34RunLatest(true);
          await refreshLatestResults();
          refreshKnowledgeAudit(true);
          refreshOpsMetrics(true);
          refreshLearningStatus(true);
          break;
        }
      } catch (e: any) {
        log(`V34 POLL FAIL: ${String(e?.message || e)}`);
        done = true;
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 4000));
    }
  }

  async function runV34(slot: "am" | "pm") {
    setBusy(true);
    try {
      log(`V34 RUN REQUEST: slot=${slot}`);
      const r = await safeFetch(`${apiBase}/v34/run`, {
        method: "POST",
        body: JSON.stringify({ slot }),
      });
      if (r?.status === "already_running") {
        const runningId = r?.job_id;
        setV34Job(r?.job || null);
        log(`V34 already running: ${runningId}`);
        if (runningId) await pollV34Job(runningId);
        return;
      }
      const jobId = r?.job_id;
      if (!jobId) throw new Error("v34 job_id missing");
      setV34Job({ job_id: jobId, status: "queued", slot });
      log(`V34 STARTED: ${jobId}`);
      await pollV34Job(jobId);
    } catch (e: any) {
      log(`V34 RUN FAIL: ${String(e?.message || e)}`);
      refreshV34RunLatest(true);
      refreshOpsMetrics(true);
    } finally {
      setBusy(false);
    }
  }

  function summarizeEnvCheck(result: any): string {
    const checks = result?.checks || {};
    const entries = Object.entries(checks);
    const requiredFails = entries
      .filter(([, v]: any) => (v?.required ?? true) && !v?.ok)
      .map(([k]) => String(k));
    const warns = entries.filter(([, v]: any) => !(v?.required ?? true) && !v?.ok).length;
    const agentMissing = Array.isArray(checks?.agent_stack_optional?.missing) ? checks.agent_stack_optional.missing.length : 0;
    if (requiredFails.length === 0) {
      if (agentMissing > 0) return `필수 항목 PASS · 자기진화 스택 미설치 ${agentMissing}개`;
      return warns > 0 ? `필수 항목 PASS · 경고 ${warns}개` : "필수 항목 PASS";
    }
    return `필수 항목 FAIL ${requiredFails.length}개`;
  }

  function summarizeEnvInstall(result: any): string {
    const targets = Array.isArray(result?.targets) ? result.targets : [];
    const requiredFails = targets.filter((t: any) => (t?.required ?? true) && !t?.ok).length;
    const changed = targets.filter((t: any) => Array.isArray(t?.install_packages) && t.install_packages.length > 0).length;
    if (requiredFails === 0) {
      return changed > 0 ? `자동 설치 완료 (${changed}개 환경 보정)` : "이미 설치 완료 상태";
    }
    return `설치 후 필수 실패 ${requiredFails}개`;
  }

  async function runEnvCheck() {
    setEnvBusy(true);
    try {
      log("ENV CHECK: /api/env/check");
      const r = (await safeFetch(`${apiBase}/api/env/check`, {
        method: "POST",
        body: JSON.stringify({}),
      })) as EnvActionResponse;
      setEnvLastResult(r);
      const summary = summarizeEnvCheck(r?.result);
      setEnvSummary(summary);
      log(`ENV CHECK DONE: ${r?.status || "fail"} / ${summary}`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setEnvSummary("환경 점검 실패");
      log(`ENV CHECK FAIL: ${msg}`);
    } finally {
      setEnvBusy(false);
    }
  }

  async function runEnvInstall() {
    setEnvBusy(true);
    try {
      log("ENV INSTALL: /api/env/install");
      const installResp = (await safeFetch(`${apiBase}/api/env/install`, {
        method: "POST",
        body: JSON.stringify({
          include_system_python: includeSystemPython,
          with_agent_stack: includeAgentStack,
        }),
      })) as EnvActionResponse;
      setEnvLastResult(installResp);
      const installSummary = summarizeEnvInstall(installResp?.result);
      setEnvSummary(installSummary);
      log(`ENV INSTALL DONE: ${installResp?.status || "fail"} / ${installSummary}`);

      // Re-check immediately so users can see final environment state in one click.
      const checkResp = (await safeFetch(`${apiBase}/api/env/check`, {
        method: "POST",
        body: JSON.stringify({}),
      })) as EnvActionResponse;
      setEnvLastResult(checkResp);
      const checkSummary = summarizeEnvCheck(checkResp?.result);
      setEnvSummary(checkSummary);
      log(`ENV RE-CHECK: ${checkResp?.status || "fail"} / ${checkSummary}`);
    } catch (e: any) {
      const msg = String(e?.message || e);
      setEnvSummary("자동 설치 실패");
      log(`ENV INSTALL FAIL: ${msg}`);
    } finally {
      setEnvBusy(false);
    }
  }

  async function analyzeVision(file: File) {
    setBusy(true);
    try {
      log(`VISION UPLOAD: ${file.name}`);
      const fd = new FormData();
      fd.append("file", file);
      const r = await fetch(`${apiBase}/api/vision/analyze`, { method: "POST", body: fd });
      if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
      const j = await r.json();
      log("VISION DONE");
      setTab("chat");
      setInput((prev) => prev + "\n\n[Vision Signals]\n" + JSON.stringify(j.payload, null, 2));
    } catch (e: any) {
      log(`VISION FAIL: ${String(e?.message || e)}`);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    ping();
    refreshLatestResults();
    refreshV34RunLatest(true);
    refreshKnowledgeAudit(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const headerDot = connected ? "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.4)]" : "bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.4)]";

  return (
    <ErrorBoundary>
      <div className="min-h-screen w-full" style={styles.bg}>
        <div className="mx-auto max-w-[1400px] px-6 py-6">
          {/* Top bar */}
          <div className="relative" ref={growthPopoverWrapRef}>
          <div className="flex items-center justify-between gap-4 rounded-2xl px-5 py-4 shadow-sm" style={styles.card}>
            <div className="flex items-center gap-3">
              <div className={cn("h-3 w-3 rounded-full transition-all duration-500", headerDot)} />
              <div>
                <div className="text-[18px] font-semibold tracking-tight" style={styles.title}>
                  Polymath Pro
                </div>
                <div className="text-[12px] opacity-80" style={styles.muted}>
                  Builder · Auditor · Learner · Vision (LM Studio)
                </div>
              </div>
              {learningSnapshot && (
                <div className="ml-2 flex flex-wrap items-center gap-2">
                  {learningTrendSummary && (
                    <span
                      className="text-[11px] font-semibold inline-flex items-center gap-1.5"
                      style={
                        String(learningTrendSummary?.direction || "flat") === "up"
                          ? styles.okBadge
                          : String(learningTrendSummary?.direction || "flat") === "down"
                            ? styles.errBadge
                            : styles.badge
                      }
                    >
                      {learningTrendSparkline ? (
                        <svg width="72" height="20" viewBox="0 0 72 20" aria-hidden="true">
                          <polyline
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.5"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            points={learningTrendSparkline}
                          />
                        </svg>
                      ) : null}
                      Trend 3d {String(learningTrendSummary?.direction || "flat")} {typeof learningTrendSummary?.delta === "number" ? `(${Number(learningTrendSummary.delta) >= 0 ? "+" : ""}${Number(learningTrendSummary.delta).toFixed(2)})` : ""}
                    </span>
                  )}
                  <span className="text-[11px] font-semibold" style={styles.badge}>
                    Eval {typeof learningSnapshot?.eval_avg_recent20 === "number" ? Number(learningSnapshot.eval_avg_recent20).toFixed(2) : "-"}
                    {typeof learningSnapshot?.eval_delta_vs_prev20 === "number"
                      ? ` (${Number(learningSnapshot.eval_delta_vs_prev20) >= 0 ? "+" : ""}${Number(learningSnapshot.eval_delta_vs_prev20).toFixed(2)})`
                      : ""}
                  </span>
                  <span className="text-[11px] font-semibold" style={styles.badge}>
                    Memory {String(learningSnapshot?.memory_points ?? 0)}
                  </span>
                  <span className="text-[11px] font-semibold" style={styles.badge}>
                    Rules {String(learningSnapshot?.rules ?? 0)}
                  </span>
                  <span
                    className="text-[11px] font-semibold"
                    style={
                      Number(learningSnapshot?.storage?.usage_ratio || 0) >= 0.9
                        ? styles.errBadge
                        : Number(learningSnapshot?.storage?.usage_ratio || 0) >= 0.8
                          ? styles.warnBadge
                          : styles.okBadge
                    }
                    title={learningStatusBusy ? "성장 현황 갱신 중" : "로컬 학습 로그 저장공간"}
                  >
                    Storage {formatBytes(learningSnapshot?.storage?.total_bytes)} / {formatBytes(learningSnapshot?.storage?.budget_bytes)}
                  </span>
                  {String(learningStorageHealth?.level || "ok") === "warn" && (
                    <span className="text-[11px] font-semibold" style={styles.warnBadge}>
                      Storage WARN {(Number(learningStorageHealth?.usage_ratio || 0) * 100).toFixed(1)}%
                    </span>
                  )}
                  {String(learningStorageHealth?.level || "ok") === "critical" && (
                    <span className="text-[11px] font-semibold" style={styles.errBadge}>
                      Storage CRITICAL {(Number(learningStorageHealth?.usage_ratio || 0) * 100).toFixed(1)}%
                    </span>
                  )}
                </div>
              )}
            </div>

            <div className="flex items-center gap-2">
              <input
                className="w-[360px] rounded-xl px-3 py-2 text-[13px] outline-none transition-all focus:ring-1 focus:ring-amber-200/50"
                style={styles.input}
                value={apiBase}
                onChange={(e) => setApiBase(e.target.value)}
                placeholder="API Base (e.g. http://127.0.0.1:8000)"
              />
              <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={ping} disabled={busy}>
                연결 확인
              </button>
              <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => refreshLearningStatus(false)} disabled={busy || !connected || learningStatusBusy}>
                {learningStatusBusy ? "성장 현황 갱신 중..." : "성장 현황 새로고침"}
              </button>
              <button
                className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5"
                style={showGrowthPopover ? styles.tabActive : styles.btn}
                onClick={() => setShowGrowthPopover((v) => !v)}
                disabled={!connected}
              >
                성장 현황 보기
              </button>
              <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => runLearningCompact(false)} disabled={busy || !connected || learningCompactBusy}>
                {learningCompactBusy ? "정리 중..." : "저장공간 정리 (학습 로그)"}
              </button>
              {(String(learningStorageHealth?.level || "ok") === "warn" || String(learningStorageHealth?.level || "ok") === "critical") && (
                <button
                  className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5"
                  style={String(learningStorageHealth?.level || "ok") === "critical" ? styles.btnWarn : styles.btn}
                  onClick={() => runLearningCompact(true)}
                  disabled={busy || !connected || learningCompactBusy}
                  title="최근 상세 이벤트 일부를 archive로 이동"
                >
                  {learningCompactBusy ? "긴급 정리 중..." : "저장공간 긴급 정리"}
                </button>
              )}
              <button
                className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5"
                style={styles.btn}
                onClick={() => fileRef.current?.click()}
                disabled={busy || !connected}
              >
                이미지 분석(LLaVA)
              </button>
              <input
                ref={fileRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) analyzeVision(f);
                  e.currentTarget.value = "";
                }}
              />
            </div>
            </div>
          {growthPulse.ready && (
            <div className="mt-3 rounded-2xl px-4 py-3" style={styles.panel}>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className="text-[11px] font-semibold"
                  style={
                    growthPulse.status === "warn"
                      ? styles.errBadge
                      : growthPulse.status === "growing"
                        ? styles.okBadge
                        : growthPulse.status === "stalled"
                          ? styles.warnBadge
                          : styles.badge
                  }
                >
                  성장 상태: {growthPulse.statusLabel}
                </span>
                <span className="text-[11px] font-semibold" style={styles.badge}>
                  세션 성장 XP {growthPulse.xp}/100
                </span>
                {typeof growthPulse.evalScore === "number" && Number.isFinite(growthPulse.evalScore) && growthPulse.evalScore > 0 && (
                  <span className="text-[11px] font-semibold" style={styles.badge}>
                    품질(최근20) {growthPulse.evalScore.toFixed(2)}
                  </span>
                )}
                {typeof growthPulse.evalDelta === "number" && Number.isFinite(growthPulse.evalDelta) && (
                  <span className="text-[11px] font-semibold" style={growthPulse.evalDelta >= 0 ? styles.okBadge : styles.warnBadge}>
                    변화 {growthPulse.evalDelta >= 0 ? "+" : ""}{growthPulse.evalDelta.toFixed(2)}
                  </span>
                )}
                {growthPulse.smoothingApplied && (
                  <span className="text-[11px] font-semibold" style={styles.badge} title={`원시 판정: ${growthPulse.rawStatusLabel}`}>
                    최근 3턴 완화 적용
                  </span>
                )}
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full" style={{ background: "rgba(200, 195, 185, 0.35)" }}>
                <div
                  className="h-full rounded-full transition-all"
                  style={{ width: `${growthPulse.xp}%`, background: `linear-gradient(90deg, ${growthPulse.barColor}, rgba(212, 197, 169, 0.95))` }}
                />
              </div>
              <div className="mt-2 text-[12px]" style={styles.muted}>
                {growthPulse.reason}
              </div>
              {growthPulse.badges.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {growthPulse.badges.map((b) => (
                    <span key={b} className="text-[10px] font-semibold" style={styles.badge}>
                      {b}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          {showGrowthPopover && (
            <div
              className="absolute right-0 top-[calc(100%+8px)] z-20 w-[560px] rounded-2xl p-4 shadow-lg"
              style={{ ...styles.card, border: "1px solid rgba(200, 195, 185, 0.8)" }}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="text-[12px] font-semibold" style={styles.accent}>성장 현황 (요약)</div>
                <button className="rounded-lg px-2 py-1 text-[11px]" style={styles.btn} onClick={() => refreshLearningStatus(false)} disabled={learningStatusBusy}>
                  {learningStatusBusy ? "갱신 중..." : "현황 새로고침"}
                </button>
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 text-[12px]" style={styles.muted}>
                <div>Engine: {String(learningSnapshot?.engine || "-")}</div>
                <div>Events: {String(learningSnapshot?.events ?? 0)}</div>
                <div>Memory: {String(learningSnapshot?.memory_points ?? 0)}</div>
                <div>Rules: {String(learningSnapshot?.rules ?? 0)}</div>
                <div>Reuse: {String(learningSnapshot?.reuse_total ?? 0)}</div>
                <div>
                  Eval20: {typeof learningSnapshot?.eval_avg_recent20 === "number" ? Number(learningSnapshot.eval_avg_recent20).toFixed(2) : "-"}
                  {typeof learningSnapshot?.eval_delta_vs_prev20 === "number"
                    ? ` (${Number(learningSnapshot.eval_delta_vs_prev20) >= 0 ? "+" : ""}${Number(learningSnapshot.eval_delta_vs_prev20).toFixed(2)})`
                    : ""}
                </div>
              </div>
              {learningTrendDays.length > 0 && (
                <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[11px] font-semibold" style={styles.accent}>최근 7일 추세</div>
                    {learningTrendSparkline ? (
                      <svg width="120" height="24" viewBox="0 0 72 20" aria-hidden="true">
                        <polyline fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" points={learningTrendSparkline} />
                      </svg>
                    ) : null}
                  </div>
                  <div className="mt-2 space-y-1 text-[11px]" style={styles.muted}>
                    {learningTrendDays.slice(-7).map((d: any, idx: number) => (
                      <div key={`pop-${String(d?.date || idx)}`} className="grid grid-cols-6 gap-2">
                        <div>{String(d?.date || "-").slice(5)}</div>
                        <div>score {typeof d?.score_avg === "number" ? Number(d.score_avg).toFixed(2) : "-"}</div>
                        <div>ev {String(d?.events ?? 0)}</div>
                        <div>k+ {String(d?.knowledge_updates ?? 0)}</div>
                        <div>reuse {String(d?.reuse ?? 0)}</div>
                        <div>{String(d?.source || "-")}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                <div className="text-[11px] font-semibold" style={styles.accent}>Storage</div>
                <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]" style={styles.muted}>
                  <div>Total: {formatBytes(learningSnapshot?.storage?.total_bytes)}</div>
                  <div>Budget: {formatBytes(learningSnapshot?.storage?.budget_bytes)}</div>
                  <div>Warm days: {String(learningSnapshot?.storage?.warm_days ?? 0)}</div>
                  <div>Archive: {formatBytes(learningSnapshot?.storage?.archive_bytes)}</div>
                  <div>Usage: {typeof learningStorageHealth?.usage_ratio === "number" ? `${(Number(learningStorageHealth.usage_ratio) * 100).toFixed(1)}%` : "-"}</div>
                  <div>Health: {String(learningStorageHealth?.level || "ok")}</div>
                </div>
                <div className="mt-2 flex items-center gap-2 text-[11px]" style={styles.muted}>
                  <span>긴급 정리 시 최근 상세 로그 유지</span>
                  <input
                    className="w-[88px] rounded-lg px-2 py-1 text-[11px] outline-none"
                    style={styles.input}
                    type="number"
                    min={50}
                    max={5000}
                    step={50}
                    value={learningCompactKeepRecent}
                    onChange={(e) => setLearningCompactKeepRecent(Math.max(50, Math.min(5000, Number(e.target.value || 300))))}
                  />
                  <span>events</span>
                </div>
              </div>
              {learningRecoverStats && (
                <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                <div className="text-[11px] font-semibold" style={styles.accent}>DevAssist 복구 성공률 (24시간 / 7일)</div>
                  <div className="mt-2 text-[10px] opacity-80" style={styles.muted}>
                    <div className="grid grid-cols-9 gap-2">
                      <div>action</div>
                      <div>24h%</div>
                      <div>24h p</div>
                      <div>24h f</div>
                      <div>24h u</div>
                      <div>7d%</div>
                      <div>7d p</div>
                      <div>7d f</div>
                      <div>7d u</div>
                    </div>
                  </div>
                  <div className="mt-1 space-y-1 text-[11px]" style={styles.muted}>
                    {Array.from(new Set([
                      ...Object.keys((learningRecoverStats?.h24?.actions || {}) as Record<string, any>),
                      ...Object.keys((learningRecoverStats?.d7?.actions || {}) as Record<string, any>),
                    ])).slice(0, 8).map((action) => {
                      const a24 = (learningRecoverStats?.h24?.actions || {})[action] || {};
                      const a7 = (learningRecoverStats?.d7?.actions || {})[action] || {};
                      return (
                        <div key={`recover-stat-${action}`} className="grid grid-cols-9 gap-2 rounded-lg px-2 py-1" style={styles.card2}>
                          <div>{action}</div>
                          <div>{String(a24?.success_rate_pct ?? 0)}% ({String(a24?.success ?? 0)}/{String(a24?.runs ?? 0)})</div>
                          <div>{String(a24?.partial ?? 0)}</div>
                          <div>{String(a24?.fail ?? 0)}</div>
                          <div>{String(a24?.unknown ?? 0)}</div>
                          <div>{String(a7?.success_rate_pct ?? 0)}% ({String(a7?.success ?? 0)}/{String(a7?.runs ?? 0)})</div>
                          <div>{String(a7?.partial ?? 0)}</div>
                          <div>{String(a7?.fail ?? 0)}</div>
                          <div>{String(a7?.unknown ?? 0)}</div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
              {learningRecentChangelog.length > 0 && (
                <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                  <div className="text-[11px] font-semibold" style={styles.accent}>최근 변경 내역</div>
                  <div className="mt-2 space-y-1 text-[11px]" style={styles.muted}>
                    {learningRecentChangelog.slice(0, 5).map((row: any, idx: number) => (
                      <div key={`chg-${idx}`} className="rounded-lg px-2 py-1" style={styles.card2}>
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            {String(row?.ts || "-")} · {String(row?.intent || "-")} · score {String(row?.evaluator_score ?? "-")}
                          </div>
                          <button
                            className="rounded px-2 py-0.5 text-[10px]"
                            style={styles.btn}
                            onClick={() => runReplayFromChangelog(row)}
                            disabled={busy}
                            title="이 질문으로 /replay 실행"
                          >
                            이전 답변과 비교
                          </button>
                        </div>
                        <div className="opacity-80 cursor-pointer" onClick={() => runReplayFromChangelog(row)} title="클릭해서 replay 실행">
                          {String(row?.command_preview || "").slice(0, 80)}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
          </div>

          {(latestCompaction?.compacted || String(learningStorageHealth?.level || "ok") !== "ok") && (
            <div className="mt-3 rounded-2xl px-4 py-3 flex flex-wrap items-center gap-3" style={styles.panel}>
              <div className="text-[12px] font-semibold" style={styles.accent}>학습 로그 저장공간 알림</div>
              {latestCompaction?.compacted && (
                <span className="text-[11px] font-semibold" style={styles.okBadge}>
                  자동 정리 실행됨: {String(latestCompaction?.archived_rows ?? 0)}개 보관 이동 ({formatBytes(latestCompaction?.archived_bytes)})
                </span>
              )}
              {String(learningStorageHealth?.level || "ok") === "warn" && (
                <span className="text-[11px] font-semibold" style={styles.warnBadge}>
                  저장공간 주의 {(Number(learningStorageHealth?.usage_ratio || 0) * 100).toFixed(1)}% · 정리 시작 {Math.round(Number(learningStorageHealth?.compact_watermark_ratio || 0.85) * 100)}%
                </span>
              )}
              {String(learningStorageHealth?.level || "ok") === "critical" && (
                <span className="text-[11px] font-semibold" style={styles.errBadge}>
                  저장공간 위험 {(Number(learningStorageHealth?.usage_ratio || 0) * 100).toFixed(1)}% · 강제 기준 {Math.round(Number(learningStorageHealth?.hard_watermark_ratio || 0.95) * 100)}%
                </span>
              )}
            </div>
          )}

          {/* Body */}
          <div className="mt-6 grid grid-cols-12 gap-6">
            {/* Main panel */}
            <div className="col-span-8 rounded-2xl p-5 shadow-sm" style={styles.card}>
              {/* Tabs */}
              <div className="flex flex-wrap items-center gap-2">
                {showAdvanced && (
                  <button
                    className={cn("rounded-xl px-3 py-2 text-[13px] font-medium transition-all")}
                    style={tab === "chat" ? styles.tabActive : styles.tab}
                    onClick={() => setTab("chat")}
                  >
                    대화
                  </button>
                )}
                <button
                  className={cn("rounded-xl px-3 py-2 text-[13px] font-medium transition-all")}
                  style={showAdvanced ? styles.tabActive : styles.tab}
                  onClick={() => setShowAdvanced((v) => !v)}
                >
                  {showAdvanced ? "고급 패널 숨기기" : "고급 패널 보기"}
                </button>
                <button
                  className={cn("rounded-xl px-3 py-2 text-[13px] font-medium transition-all")}
                  style={compactChatUi ? styles.tabActive : styles.tab}
                  onClick={() => setCompactChatUi((v) => !v)}
                >
                  {compactChatUi ? "간소화 UI ON" : "간소화 UI OFF"}
                </button>
                {showAdvanced && (["ideas", "clusters", "audit", "logs", "settings"] as const).map((k) => (
                  <button
                    key={k}
                    className={cn("rounded-xl px-3 py-2 text-[13px] font-medium transition-all")}
                    style={k === tab ? styles.tabActive : styles.tab}
                    onClick={() => setTab(k)}
                  >
                    {k === "ideas" && "투자 아이디어"}
                    {k === "clusters" && "뉴스 클러스터"}
                    {k === "audit" && "감리 결과"}
                    {k === "logs" && "로그"}
                    {k === "settings" && "설정"}
                  </button>
                ))}
              </div>

              <div className="mt-4">
                {!connected && (
                  <div className="rounded-2xl p-6 text-[14px] bg-red-50 border-2 border-red-200 text-red-700 font-bold text-center">
                    ⚠️ 백엔드 연결 실패! <br />
                    (LM Studio 서버가 켜져 있는지, 모델이 Load 되었는지 확인해주세요)
                  </div>
                )}

                {busy && (
                  <div className="rounded-2xl p-10 text-center" style={styles.card}>
                    <div className="inline-block h-12 w-12 animate-spin rounded-full border-4 border-amber-400 border-r-transparent mb-4"></div>
                    <h2 className="text-2xl font-bold mb-2 text-stone-800">요청을 처리 중입니다...</h2>
                    <p className="text-stone-600 mb-1">입력 문장을 자동 분류해 채팅/뉴스/창발 모드 중 하나로 실행합니다.</p>
                    <p className="text-sm text-stone-400">(일반 대화는 짧게, 창발 아이디어는 상대적으로 오래 걸릴 수 있습니다.)</p>
                  </div>
                )}

                {!compactChatUi && !!startupAdvisor?.recommendation && (
                  <div className="mb-3 rounded-2xl p-4" style={styles.panel}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>
                        Startup Advisor {startupAdvisorBusy ? "(갱신 중)" : ""}
                      </div>
                      <div className="text-[11px]" style={styles.muted}>
                        긴급 알림 아님 · 최근 7일 로그 기반 추천
                      </div>
                    </div>
                    <div className="mt-2 text-[14px] font-semibold" style={styles.title}>
                      {startupAdvisor.recommendation.title || "오늘의 추천"}
                    </div>
                    {String(startupAdvisor.recommendation.tool || "") && (
                      <div className="mt-1 flex flex-wrap gap-1">
                        {(startupAdvisor.recommendation.tool === "OpsReview" || startupAdvisor.recommendation.tool === "OpsMonitor") && (
                          <span className="text-[10px]" style={styles.badge}>
                            사전 점검 추천 (즉시 오류 아님)
                          </span>
                        )}
                        {startupAdvisorToolActionPendingFeedback[String(startupAdvisor.recommendation.tool || "")] && (
                          <span className="text-[10px]" style={styles.warnBadge}>
                            {startupAdvisorToolActionPendingFeedback[String(startupAdvisor.recommendation.tool || "")]}
                          </span>
                        )}
                        {startupAdvisorToolActionErrorFeedback[String(startupAdvisor.recommendation.tool || "")] && (
                          <span className="text-[10px]" style={styles.errBadge}>
                            {startupAdvisorToolActionErrorFeedback[String(startupAdvisor.recommendation.tool || "")]}
                          </span>
                        )}
                        {startupAdvisorToolActionFeedback[String(startupAdvisor.recommendation.tool || "")] && (
                          <span className="text-[10px]" style={styles.okBadge}>
                            {startupAdvisorToolActionFeedback[String(startupAdvisor.recommendation.tool || "")]}
                          </span>
                        )}
                      </div>
                    )}
                    {startupAdvisor.recommendation.reason && (
                      <div className="mt-1 text-[12px]" style={styles.muted}>
                        이유: {startupAdvisor.recommendation.reason}
                      </div>
                    )}
                    {Array.isArray(startupAdvisor.recommendation.evidence) && startupAdvisor.recommendation.evidence.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {startupAdvisor.recommendation.evidence.slice(0, 4).map((ev, i) => (
                          <span key={i} className="text-[11px]" style={styles.badge}>{ev}</span>
                        ))}
                      </div>
                    )}
                    {startupAdvisor.recommendation.expected_impact && (
                      <div className="mt-2 text-[12px]" style={styles.muted}>
                        예상효과: {startupAdvisor.recommendation.expected_impact}
                      </div>
                    )}
                    {startupAdvisor.recommendation.install_command && (
                      <pre className="mt-2 whitespace-pre-wrap text-[11px]" style={styles.code}>
{startupAdvisor.recommendation.install_command}
                      </pre>
                    )}
                    {(["LMStudioLoadPolicy", "OpsReview", "OpsMonitor"] as const).includes(String(startupAdvisor.recommendation.tool || "") as any) && (
                      <div className="mt-2 grid grid-cols-1 gap-2">
                        {startupAdvisorOpsSignals.length > 0 && (
                          <div className="rounded-xl p-2" style={styles.subpanel}>
                            <div className="text-[10px] font-semibold mb-1" style={styles.accent}>운영 신호 (최근 7일)</div>
                            <div className="flex flex-wrap gap-1">
                              {startupAdvisorOpsSignals.map((s, i) => (
                                <span key={i} className="text-[10px]" style={styles.badge}>{s}</span>
                              ))}
                            </div>
                          </div>
                        )}
                        {startupAdvisorDevAssistSignals.length > 0 && (
                          <div className="rounded-xl p-2" style={styles.subpanel}>
                            <div className="text-[10px] font-semibold mb-1" style={styles.accent}>Dev Assist / LM Studio 패턴</div>
                            <div className="flex flex-wrap gap-1">
                              {startupAdvisorDevAssistSignals.map((s, i) => (
                                <span key={i} className="text-[10px]" style={styles.badge}>{s}</span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                    {startupAdvisor.recommendation.tool === "LMStudioLoadPolicy" && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btnPrimary}
                          disabled={startupAdvisorBusy || devAssistBusy || !connected}
                          onClick={() => runDevAssistRecover("probe_lmstudio", false)}
                        >
                          LM Studio 상태 점검 실행
                        </button>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btn}
                          disabled={startupAdvisorBusy || devAssistBusy || !connected}
                          onClick={() => runDevAssistRecover("load_lmstudio_models", false)}
                        >
                          설정 모델 로드 시도
                        </button>
                      </div>
                    )}
                    {(startupAdvisor.recommendation.tool === "OpsReview" || startupAdvisor.recommendation.tool === "OpsMonitor") && (
                      <div className="mt-3 space-y-2">
                        <div className="rounded-xl p-2 text-[11px]" style={styles.subpanel}>
                          지금 확인만 해보려면: <b>1) Dev Assist 진단 갱신</b> → <b>2) Ops Metrics 열기</b>
                          <div className="mt-1" style={styles.muted}>
                            문제가 없으면 추가 작업 없이 그대로 사용해도 됩니다.
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium"
                            style={styles.btnPrimary}
                            disabled={startupAdvisorBusy || devAssistBusy || !connected}
                            onClick={() => refreshDevAssist(false)}
                          >
                            1) 현재 상태 점검 (Dev Assist)
                          </button>
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium"
                            style={styles.btn}
                            disabled={!connected}
                            onClick={() => window.open(`${apiBase}/api/ops/metrics/latest`, "_blank")}
                          >
                            2) 운영 지표 확인 (Ops Metrics)
                          </button>
                        </div>
                      </div>
                    )}
                    {(startupAdvisorOtherCandidates.length > 0 || startupAdvisorHiddenCandidateCount > 0) && (
                      <div className="mt-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            className="rounded-xl px-3 py-2 text-[11px] font-medium"
                            style={styles.btn}
                            disabled={startupAdvisorBusy}
                            onClick={() => setShowAdvisorCandidates((v) => !v)}
                          >
                            {showAdvisorCandidates ? "추가 추천 접기" : `추가 추천 보기 (${startupAdvisorOtherCandidates.length})`}
                          </button>
                          {startupAdvisorHiddenCandidateCount > 0 && (
                            <>
                              <span className="text-[10px]" style={styles.badge}>
                                로컬 숨김 {startupAdvisorHiddenCandidateCount}
                              </span>
                              <button
                                className="rounded-xl px-2 py-1 text-[10px] font-medium"
                                style={styles.btn}
                                disabled={startupAdvisorBusy}
                                onClick={() => {
                                  setStartupAdvisorCandidateHiddenUntil({});
                                  setStartupAdvisorToolActionPendingFeedback({});
                                  setStartupAdvisorToolActionErrorFeedback({});
                                  setStartupAdvisorToolActionFeedback({});
                                  log("ADVISOR: 로컬 숨김 후보를 다시 표시했습니다.");
                                }}
                                title="optimistic hide로 숨긴 후보를 다시 표시"
                              >
                                숨김 해제
                              </button>
                            </>
                          )}
                        </div>
                        {startupAdvisorHiddenCandidates.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-2">
                            {startupAdvisorHiddenCandidates.map((h) => (
                              <div key={`hidden_${h.tool}`} className="flex items-center gap-1 rounded-lg px-2 py-1" style={styles.panel}>
                                <span className="text-[10px]" style={styles.muted}>
                                  {h.title} ({Math.ceil(h.hidden_for_sec / 60)}m)
                                </span>
                                <button
                                  className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                  style={styles.btn}
                                  disabled={startupAdvisorBusy}
                                  onClick={() => {
                                    setStartupAdvisorCandidateHiddenUntil((prev) => {
                                      if (!(h.tool in prev)) return prev;
                                      const next = { ...prev };
                                      delete next[h.tool];
                                      return next;
                                    });
                                    setStartupAdvisorToolActionPendingFeedback((prev) => {
                                      if (!(h.tool in prev)) return prev;
                                      const next = { ...prev };
                                      delete next[h.tool];
                                      return next;
                                    });
                                    setStartupAdvisorToolActionErrorFeedback((prev) => {
                                      if (!(h.tool in prev)) return prev;
                                      const next = { ...prev };
                                      delete next[h.tool];
                                      return next;
                                    });
                                    setStartupAdvisorToolActionFeedback((prev) => {
                                      if (!(h.tool in prev)) return prev;
                                      const next = { ...prev };
                                      delete next[h.tool];
                                      return next;
                                    });
                                    log(`ADVISOR: 로컬 숨김 해제 (${h.tool})`);
                                  }}
                                  title={`${h.tool} 후보를 다시 표시`}
                                >
                                  다시 표시
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                        {showAdvisorCandidates && (
                          <div className="mt-2 space-y-2">
                            {startupAdvisorOtherCandidates.length === 0 && startupAdvisorHiddenCandidateCount > 0 && (
                              <div className="rounded-xl p-3 text-[11px]" style={styles.subpanel}>
                                현재 추가 추천이 로컬 숨김 상태입니다. `숨김 해제`를 눌러 다시 표시할 수 있습니다.
                              </div>
                            )}
                            {startupAdvisorOtherCandidates.map((c, i) => (
                              <div key={`${c.tool || "cand"}_${i}`} className="rounded-xl p-3" style={styles.subpanel}>
                                <div className="flex items-center justify-between gap-2">
                                  <div className="text-[11px] font-semibold" style={styles.title}>
                                    {c.title || c.tool || `추천 ${i + 2}`}
                                  </div>
                                  <div className="flex items-center gap-1 flex-wrap justify-end">
                                    {c.tool && startupAdvisorToolActionPendingFeedback[String(c.tool)] && (
                                      <span className="text-[10px]" style={styles.warnBadge}>
                                        {startupAdvisorToolActionPendingFeedback[String(c.tool)]}
                                      </span>
                                    )}
                                    {c.tool && startupAdvisorToolActionErrorFeedback[String(c.tool)] && (
                                      <span className="text-[10px]" style={styles.errBadge}>
                                        {startupAdvisorToolActionErrorFeedback[String(c.tool)]}
                                      </span>
                                    )}
                                    {c.tool && startupAdvisorToolActionFeedback[String(c.tool)] && (
                                      <span className="text-[10px]" style={styles.okBadge}>
                                        {startupAdvisorToolActionFeedback[String(c.tool)]}
                                      </span>
                                    )}
                                    <span className="text-[10px]" style={styles.badge}>
                                      {c.tool || "-"} · p{String(c.priority ?? "-")}
                                    </span>
                                  </div>
                                </div>
                                {c.reason && (
                                  <div className="mt-1 text-[11px]" style={styles.muted}>
                                    이유: {c.reason}
                                  </div>
                                )}
                                {Array.isArray(c.evidence) && c.evidence.length > 0 && (
                                  <div className="mt-2 flex flex-wrap gap-1">
                                    {c.evidence.slice(0, 3).map((ev, j) => (
                                      <span key={j} className="text-[10px]" style={styles.badge}>{ev}</span>
                                    ))}
                                  </div>
                                )}
                                {c.expected_impact && (
                                  <div className="mt-2 text-[11px]" style={styles.muted}>
                                    예상효과: {c.expected_impact}
                                  </div>
                                )}
                                {(c.tool === "OpsReview" || c.tool === "OpsMonitor") && (
                                  <div className="mt-2">
                                    <span className="text-[10px]" style={styles.badge}>사전 점검 추천 (즉시 오류 아님)</span>
                                  </div>
                                )}
                                {c.install_command && (
                                  <pre className="mt-2 whitespace-pre-wrap text-[10px]" style={styles.code}>
{String(c.install_command)}
                                  </pre>
                                )}
                                {(["LMStudioLoadPolicy", "OpsReview", "OpsMonitor"] as const).includes(String(c.tool || "") as any) && (
                                  <div className="mt-2 grid grid-cols-1 gap-2">
                                    {startupAdvisorOpsSignals.length > 0 && (
                                      <div className="rounded-lg p-2" style={styles.panel}>
                                        <div className="text-[10px] font-semibold mb-1" style={styles.accent}>운영 신호</div>
                                        <div className="flex flex-wrap gap-1">
                                          {startupAdvisorOpsSignals.slice(0, 4).map((s, j) => (
                                            <span key={`ops_${j}`} className="text-[10px]" style={styles.badge}>{s}</span>
                                          ))}
                                        </div>
                                      </div>
                                    )}
                                    {startupAdvisorDevAssistSignals.length > 0 && (
                                      <div className="rounded-lg p-2" style={styles.panel}>
                                        <div className="text-[10px] font-semibold mb-1" style={styles.accent}>Dev Assist / LM Studio</div>
                                        <div className="flex flex-wrap gap-1">
                                          {startupAdvisorDevAssistSignals.slice(0, 4).map((s, j) => (
                                            <span key={`devassist_${j}`} className="text-[10px]" style={styles.badge}>{s}</span>
                                          ))}
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                )}
                                {c.tool === "LMStudioLoadPolicy" && (
                                  <div className="mt-2 flex flex-wrap gap-2">
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btnPrimary}
                                      disabled={startupAdvisorBusy || devAssistBusy || !connected}
                                      onClick={() => runDevAssistRecover("probe_lmstudio", false)}
                                    >
                                      상태 점검
                                    </button>
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btn}
                                      disabled={startupAdvisorBusy || devAssistBusy || !connected}
                                      onClick={() => runDevAssistRecover("load_lmstudio_models", false)}
                                    >
                                      모델 로드 시도
                                    </button>
                                  </div>
                                )}
                                {(c.tool === "OpsReview" || c.tool === "OpsMonitor") && (
                                  <div className="mt-2 space-y-2">
                                    <div className="rounded-lg p-2 text-[10px]" style={styles.panel}>
                                      확인 순서: <b>Dev Assist 진단</b> → <b>Ops Metrics</b> (문제 없으면 작업 불필요)
                                    </div>
                                    <div className="flex flex-wrap gap-2">
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btnPrimary}
                                      disabled={startupAdvisorBusy || devAssistBusy || !connected}
                                      onClick={() => refreshDevAssist(false)}
                                    >
                                      1) Dev Assist 진단
                                    </button>
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btn}
                                      disabled={!connected}
                                      onClick={() => window.open(`${apiBase}/api/ops/metrics/latest`, "_blank")}
                                    >
                                      2) Ops Metrics
                                    </button>
                                    </div>
                                  </div>
                                )}
                                {c.tool && (
                                  <div className="mt-2 flex flex-wrap gap-2">
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btn}
                                      disabled={startupAdvisorBusy}
                                      onClick={() => actStartupAdvisor("snooze_today", String(c.tool))}
                                      title="오늘은 이 추천 툴 알림 숨기기"
                                    >
                                      오늘 숨기기
                                    </button>
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btn}
                                      disabled={startupAdvisorBusy}
                                      onClick={() => actStartupAdvisor("snooze_7d", String(c.tool))}
                                      title="7일 후 다시 추천"
                                    >
                                      7일 후
                                    </button>
                                    <button
                                      className="rounded-lg px-2 py-1 text-[10px] font-medium"
                                      style={styles.btnWarn}
                                      disabled={startupAdvisorBusy}
                                      onClick={() => actStartupAdvisor("mute_tool", String(c.tool))}
                                      title="이 툴 추천 알림 당분간 숨기기"
                                    >
                                      이 툴 숨김
                                    </button>
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        className="rounded-xl px-3 py-2 text-[12px] font-medium"
                        style={styles.btn}
                        disabled={startupAdvisorBusy}
                        onClick={() => refreshStartupAdvisor(false)}
                      >
                        추천 다시보기
                      </button>
                      <button
                        className="rounded-xl px-3 py-2 text-[12px] font-medium"
                        style={styles.btn}
                        disabled={startupAdvisorBusy}
                        onClick={() => actStartupAdvisor("snooze_today")}
                      >
                        오늘은 숨기기
                      </button>
                      <button
                        className="rounded-xl px-3 py-2 text-[12px] font-medium"
                        style={styles.btn}
                        disabled={startupAdvisorBusy}
                        onClick={() => actStartupAdvisor("snooze_7d")}
                      >
                        7일 후 다시
                      </button>
                      <button
                        className="rounded-xl px-3 py-2 text-[12px] font-medium"
                        style={styles.btn}
                        disabled={startupAdvisorBusy}
                        onClick={() => actStartupAdvisor("mute_tool")}
                      >
                        이 툴 숨김
                      </button>
                    </div>
                  </div>
                )}

                <div className="rounded-2xl p-4" style={styles.panel}>
                  <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Command {activeIntent ? `(최근 모드: ${activeIntent})` : ""}</div>
                  <div className="mt-2 flex gap-2">
                    <input
                      className="w-full rounded-xl px-3 py-2 text-[13px] outline-none focus:ring-1 focus:ring-amber-200/50"
                      style={styles.input}
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                      placeholder="예: 오늘의 뉴스 / 서울 날씨 / 방금 뉴스 기반으로 구체적 투자 아이디어"
                      onKeyDown={(e) => e.key === "Enter" && !e.nativeEvent.isComposing && runEmergence()}
                    />
                    <button
                      className="rounded-xl px-4 py-2 text-[13px] font-semibold shadow-sm active:scale-95 transition-transform"
                      style={styles.btnPrimary}
                      onClick={() => runEmergence()}
                      disabled={busy || !connected}
                      title={busy ? "요청 처리 중입니다" : "실행"}
                    >
                      {busy ? "실행 중..." : "실행"}
                    </button>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <div className="w-full rounded-xl p-2" style={styles.subpanel}>
                      <div className="text-[11px] font-semibold" style={styles.accent}>승격 판단 버튼</div>
                      <div className="mt-1 text-[11px]" style={styles.muted}>
                        단어를 기억하지 않아도 아래 버튼만 누르면 됩니다.
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-semibold"
                          style={styles.btnPrimary}
                          disabled={busy || !connected}
                          onClick={() => runApprovalDecisionPreset("approve")}
                          title="명령어: 적용해"
                        >
                          승인 적용
                        </button>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btnWarn}
                          disabled={busy || !connected}
                          onClick={() => runApprovalDecisionPreset("retrain")}
                          title="명령어: 재학습"
                        >
                          재학습 실행
                        </button>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btn}
                          disabled={busy || !connected}
                          onClick={() => runApprovalDecisionPreset("hold")}
                          title="명령어: 보류 유지"
                        >
                          보류 유지
                        </button>
                      </div>
                    </div>
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !connected}
                      onClick={() => runPreset("오늘의 뉴스 핵심만 쉽게 정리해줘", { timeoutMs: 360000 }, "오늘 뉴스 요약")}
                    >
                      1) 오늘 뉴스 요약
                    </button>
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !connected}
                      onClick={() => runPreset("오늘의 뉴스 기반으로 구체적 투자 아이디어를 알려줘", { contextMode: "news_stock", timeoutMs: 600000 }, "뉴스 기반 투자 아이디어", true)}
                    >
                      2) 뉴스 기반 창발 아이디어
                    </button>
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !connected}
                      onClick={() => runPreset("오늘 뉴스와 연결해 KR/US 7종목, Top Pick, 대응 가이드를 보여줘", { contextMode: "news_stock", timeoutMs: 600000 }, "뉴스 기반 종목 대응 보기")}
                    >
                      3) 뉴스 기반 종목 대응
                    </button>
                    {compactChatUi && (
                      <>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btn}
                          disabled={busy || !connected}
                          onClick={() => runPreset("v34 상위 종목 기준으로 창발 아이디어를 구체화해줘", { contextMode: "v34_linked", timeoutMs: 600000 }, "v34 기반 창발 아이디어")}
                        >
                          4) v34 기반 투자아이디어
                        </button>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btnPrimary}
                          disabled={busy || !connected}
                          onClick={() => runV34("am")}
                        >
                          5) v34 실행(오전)
                        </button>
                        <button
                          className="rounded-xl px-3 py-2 text-[12px] font-medium"
                          style={styles.btn}
                          disabled={!latestResults?.v34_xlsx}
                          onClick={() => openLatest("v34_xlsx")}
                        >
                          6) v34 최신 결과
                        </button>
                      </>
                    )}
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !hasStructuredErrorPacket}
                      onClick={() => void copyStructuredErrorPacketFromChat()}
                      title={hasStructuredErrorPacket ? "구조화된 오류 원문을 클립보드에 복사" : "복사할 오류 원문이 없습니다"}
                    >
                      {structuredErrorCopyState === "ok" ? "오류 원문 복사됨" : "오류 원문 복사"}
                    </button>
                    {structuredErrorCopiedAtLabel && (
                      <span className="rounded-xl px-3 py-2 text-[11px] font-medium" style={styles.badge}>
                        최근 복사 {structuredErrorCopiedAtLabel}
                      </span>
                    )}
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !hasQualityFeedbackPacket}
                      onClick={() => void copyQualityFeedbackPacketFromChat()}
                      title={hasQualityFeedbackPacket ? "요약 품질 피드백 원문을 클립보드에 복사" : "복사할 품질 피드백 원문이 없습니다"}
                    >
                      {qualityFeedbackCopyState === "ok" ? "품질 피드백 복사됨" : "품질 피드백 복사"}
                    </button>
                    {qualityFeedbackCopiedAtLabel && (
                      <span className="rounded-xl px-3 py-2 text-[11px] font-medium" style={styles.badge}>
                        최근 품질복사 {qualityFeedbackCopiedAtLabel}
                      </span>
                    )}
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !run}
                      onClick={() => setRun(null)}
                    >
                      결과 지우기
                    </button>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                    <span style={busy ? styles.warnBadge : styles.badge}>
                      {busy ? "실행 진행중" : "대기 중"}
                    </span>
                    {!compactChatUi && busy && (
                      <span style={styles.badge}>경과 {busyElapsedLabel}</span>
                    )}
                    {!compactChatUi && busy && busyStartedAtMs > 0 && (
                      <span style={styles.badge}>요청 시작됨</span>
                    )}
                    {!compactChatUi && (
                    <span style={styles.muted}>
                      {busy
                        ? `요청을 처리하고 있습니다 (경과 ${busyElapsedLabel}). 완료되면 아래 '실행 결과 (AI 응답)' 영역이 갱신됩니다.`
                        : "Enter 또는 실행 버튼으로 요청을 시작할 수 있습니다."}
                    </span>
                    )}
                  </div>
                  {!compactChatUi && busy && (
                    <div
                      className="mt-2 rounded-lg px-3 py-2 text-[11px]"
                      style={{
                        background: "linear-gradient(180deg, rgba(59,130,246,0.06), rgba(255,255,255,0.7))",
                        border: "1px solid rgba(59,130,246,0.20)",
                        boxShadow: "0 0 0 2px rgba(59,130,246,0.04)",
                      }}
                    >
                      실행 중 표시: 입력창이 잠겨 있고 실행 버튼이 비활성화된 상태입니다. 긴 응답(뉴스/창발)은 시간이 조금 걸릴 수 있습니다.
                    </div>
                  )}
                  {!compactChatUi && (
                  <div className="mt-2 text-[12px] opacity-70" style={styles.muted}>
                    Enter를 누르면 자동으로 의도를 분류해 실행합니다. (일반 대화 / 뉴스 브리핑 / 창발 아이디어)
                  </div>
                  )}
                  {hasStructuredErrorPacket && (
                    <details className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                      <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                        구조화 오류 원문 (복사용)
                      </summary>
                      <div className="mt-1 text-[11px]" style={styles.muted}>
                        에러 발생 지점/로그/스택을 묶은 텍스트입니다. 복사 후 Codex 창에 그대로 붙여넣으세요.
                      </div>
                      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-all text-[10px]" style={styles.code}>
                        {structuredErrorPacketText}
                      </pre>
                    </details>
                  )}
                  {hasQualityFeedbackPacket && (
                    <details className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                      <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                        품질 피드백 원문 (복사용)
                      </summary>
                      <div className="mt-1 text-[11px]" style={styles.muted}>
                        결과가 부실하거나 의도와 다를 때 이 텍스트를 그대로 복사해 Codex 창에 붙여넣으면 재현 정보가 함께 전달됩니다.
                      </div>
                      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-all text-[10px]" style={styles.code}>
                        {qualityFeedbackPacketText}
                      </pre>
                    </details>
                  )}
                  {!compactChatUi && (
                  <div className="mt-1 text-[11px] opacity-80" style={styles.muted}>
                    학습 확인 명령: <code>/status</code> · <code>/changelog</code> · <code>/replay 질문</code>
                  </div>
                  )}
                  {!compactChatUi && pendingNewsStockPrecheck && (() => {
                    const todayKst = getTodayKstDateString();
                    const sameDay = !!(lastNewsSummaryDateKst && todayKst && lastNewsSummaryDateKst === todayKst);
                    const ageMin = lastNewsSummarySeenAtMs > 0 ? Math.max(0, Math.round((Date.now() - lastNewsSummarySeenAtMs) / 60000)) : null;
                    const gateInfo = shouldGateNewsStockPreset();
                    return (
                      <div
                        className="mt-3 rounded-xl p-3"
                        style={{
                          background: "linear-gradient(180deg, rgba(245,158,11,0.08), rgba(255,255,255,0.72))",
                          border: "1px solid rgba(245,158,11,0.26)",
                          boxShadow: "0 0 0 2px rgba(245,158,11,0.06), 0 6px 16px rgba(146,64,14,0.05)",
                        }}
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[10px] font-semibold" style={styles.warnBadge}>사전 확인</span>
                          <div className="text-[12px] font-semibold" style={styles.title}>뉴스 컨텍스트 확인 권장 (바로 실행 전)</div>
                        </div>
                        <div className="mt-2 text-[12px]" style={styles.muted}>
                          {gateInfo.reason || "뉴스 기반 종목 대응 보기 실행 전에 뉴스 컨텍스트 상태를 확인하는 안내입니다."}
                        </div>
                        <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                          <span style={styles.badge}>
                            마지막 뉴스 요약 날짜(KST): {lastNewsSummaryDateKst || "없음"}
                          </span>
                          <span style={sameDay ? styles.okBadge : styles.warnBadge}>
                            오늘 뉴스 요약 {sameDay ? "확인됨" : "미확인"}
                          </span>
                          {ageMin !== null && (
                            <span style={styles.badge}>경과 {ageMin}분</span>
                          )}
                        </div>
                        <div className="mt-2 text-[11px]" style={styles.muted}>
                          권장 순서: 1) 오늘 뉴스 요약 실행 → 2) 뉴스 기반 종목 대응 보기 실행
                        </div>
                        <div className="mt-1 rounded-md px-2 py-1 text-[10px]" style={styles.subpanel}>
                          건너뛰어도 되는 경우: 오늘 같은 날짜(KST) 뉴스 요약을 이미 확인했고 재실행만 하는 경우. 먼저 하는 것이 좋은 경우: 이번 세션 첫 실행 / 마지막 뉴스 요약이 오래됨 / 직전 실행이 실패했거나 품질 저하가 있었던 경우.
                        </div>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium inline-flex items-center gap-2"
                            style={styles.btnPrimary}
                            disabled={busy || !connected}
                            onClick={() => runPreset("오늘의 뉴스 핵심만 쉽게 정리해줘", { timeoutMs: 360000 }, "오늘 뉴스 요약", true)}
                          >
                            <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1 text-[10px] font-semibold" style={{ background: "rgba(255,255,255,0.18)", border: "1px solid rgba(255,255,255,0.25)", color: "#fff" }}>1</span>
                            <span>오늘 뉴스 요약 실행</span>
                          </button>
                          {(() => {
                            const continueLabel = pendingNewsStockPrecheck.sourceLabel || "뉴스 기반 종목 대응 보기";
                            return (
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium inline-flex items-center gap-2"
                            style={styles.btn}
                            disabled={busy || !connected}
                            onClick={() => runPreset(pendingNewsStockPrecheck.command, pendingNewsStockPrecheck.runOpts, pendingNewsStockPrecheck.sourceLabel, true)}
                            title="뉴스 요약 없이도 바로 실행 (실패/품질저하 가능)"
                          >
                            <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1 text-[10px] font-semibold" style={styles.badge}>2</span>
                            <span>그래도 {continueLabel} 실행</span>
                          </button>
                            );
                          })()}
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium"
                            style={styles.btn}
                            disabled={busy}
                            onClick={() => setPendingNewsStockPrecheck(null)}
                          >
                            닫기
                          </button>
                        </div>
                      </div>
                    );
                  })()}
                  {!compactChatUi && (() => {
                    const summary = devAssistFrontendVerifyResult?.summary;
                    const issues = Array.isArray(devAssistFrontendVerifyResult?.issues) ? devAssistFrontendVerifyResult.issues : [];
                    const top = issues[0];
                    const tone: DevAssistRepairBadgeTone =
                      devAssistFrontendVerifyBusy
                        ? "warn"
                        : devAssistFrontendVerifyError
                          ? "err"
                          : devAssistFrontendVerifyResult
                            ? (devAssistFrontendVerifyResult.ok ? "ok" : "err")
                            : "idle";
                    const statusText = devAssistFrontendVerifyBusy
                      ? "오류 확인 실행 중"
                      : devAssistFrontendVerifyError
                        ? "호출 실패"
                        : devAssistFrontendVerifyResult
                          ? (devAssistFrontendVerifyResult.ok ? "오류 없음(PASS)" : "오류 발견(FAIL)")
                          : "아직 확인 전";
                    const progressText = devAssistFrontendVerifyBusy
                      ? "진행 중: 타입체크와 빌드 자동 점검을 순서대로 실행하고 있습니다."
                      : devAssistFrontendVerifyResult
                        ? `완료: 자동 오류 확인이 ${devAssistFrontendVerifyResult.ok ? "PASS" : "FAIL"}로 끝났습니다.`
                        : "대기: 아직 자동 오류 확인을 실행하지 않았습니다.";
                    const nextActionText = devAssistFrontendVerifyBusy
                      ? "다음 액션: 완료 표시가 나오면 이슈 수와 최근 오류 위치를 확인하세요."
                      : devAssistFrontendVerifyError
                        ? "다음 액션: 백엔드 상태를 확인한 뒤 다시 버튼을 누르세요."
                        : devAssistFrontendVerifyResult
                          ? (devAssistFrontendVerifyResult.ok
                              ? "다음 액션: 화면을 새로고침하거나 기능을 눌러 실제 결과를 확인하세요."
                              : "다음 액션: 아래 오류 원문을 복사해 Codex 창에 그대로 붙여넣으세요.")
                          : "다음 액션: 코드 수정 후 이 버튼을 눌러 바로 오류 위치를 확인하세요.";
                    const topLoc = top?.file
                      ? `${String(top.file)}${Number(top?.line || 0) > 0 ? `:${Number(top.line)}${Number(top?.column || 0) > 0 ? `:${Number(top.column)}` : ""}` : ""}`
                      : "";
                    const topIssues = issues.slice(0, 3);
                    const issueCount = Number(summary?.issue_count || issues.length || 0);
                    const verifyFailureSummary = getFrontendVerifyFirstFailSummary(devAssistFrontendVerifyResult);
                    const shouldPulseVerifyButton =
                      !devAssistFrontendVerifyBusy &&
                      !!devAssistFrontendVerifyError;
                    const verifyButtonStateLabel =
                      devAssistFrontendVerifyBusy
                        ? "진행 중"
                        : devAssistFrontendVerifyError
                          ? "호출 실패"
                          : devAssistFrontendVerifyResult
                            ? "진행 완료"
                            : "대기";
                    const toneStyle =
                      tone === "ok"
                        ? styles.okBadge
                        : tone === "err"
                          ? styles.errBadge
                          : tone === "warn"
                            ? styles.warnBadge
                            : styles.badge;
                    return (
                      <div className="mt-3 rounded-2xl p-3" style={styles.panel}>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="text-[12px] font-semibold" style={styles.accent}>코드 수정 후 오류 확인</div>
                          <span className="text-[10px] font-semibold" style={toneStyle}>
                            {statusText}
                          </span>
                          {typeof summary?.issue_count === "number" && (
                            <span className="text-[10px] font-semibold" style={Number(summary.issue_count || 0) > 0 ? styles.errBadge : styles.okBadge}>
                              이슈 {Number(summary.issue_count || 0)}건
                            </span>
                          )}
                        </div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>
                          클릭하면 프론트 타입체크+빌드를 자동 실행해서 오류 위치를 바로 보여줍니다. 입력창에 아무것도 입력할 필요 없습니다.
                        </div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>현재 상태: {progressText}</div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>{nextActionText}</div>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            className={`rounded-xl px-3 py-2 text-[12px] font-medium ${shouldPulseVerifyButton ? "animate-pulse" : ""}`}
                            style={styles.btnPrimary}
                            disabled={busy || !connected || devAssistFrontendVerifyBusy}
                            onClick={() => void runDevAssistFrontendVerify("quick")}
                          >
                            {devAssistFrontendVerifyBusy ? "오류 확인 중..." : "오류 확인 시작 (자동)"}
                          </button>
                          <button
                            className="rounded-xl px-3 py-2 text-[12px] font-medium"
                            style={styles.btn}
                            disabled={busy || !hasStructuredErrorPacket}
                            onClick={() => void copyStructuredErrorPacketFromChat()}
                            title={hasStructuredErrorPacket ? "구조화된 오류 원문을 복사합니다." : "복사할 오류 원문이 없습니다."}
                          >
                            {structuredErrorCopyState === "ok" ? "오류 원문 복사됨" : "오류 원문 복사"}
                          </button>
                        </div>
                        <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                          <span className="font-semibold" style={devAssistFrontendVerifyBusy ? styles.warnBadge : (devAssistFrontendVerifyResult ? styles.okBadge : (devAssistFrontendVerifyError ? styles.errBadge : styles.badge))}>
                            오류 확인 버튼: {verifyButtonStateLabel}
                          </span>
                          <span className="font-semibold" style={structuredErrorCopyState === "ok" ? styles.okBadge : (hasStructuredErrorPacket ? styles.badge : styles.warnBadge)}>
                            오류 원문 복사: {structuredErrorCopyState === "ok" ? "완료" : (hasStructuredErrorPacket ? "가능" : "대기")}
                          </span>
                          {structuredErrorCopiedAtLabel && (
                            <span className="font-semibold" style={styles.badge}>
                              최근 복사: {structuredErrorCopiedAtLabel}
                            </span>
                          )}
                          {shouldPulseVerifyButton && (
                            <span className="font-semibold animate-pulse" style={styles.warnBadge}>다음 버튼: 오류 확인 시작 (자동)</span>
                          )}
                        </div>
                        {(topLoc || top?.message) && (
                          <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                            <div className="font-semibold" style={{ color: "#991b1b" }}>최근 오류 위치</div>
                            <div className="mt-1 text-[11px]" style={styles.muted}>
                              {(top?.step ? `[${String(top.step)}] ` : "") + (topLoc || "(위치 미상)")} {top?.code ? `(${String(top.code)}) ` : ""}{String(top?.message || "").slice(0, 120)}
                            </div>
                          </div>
                        )}
                        {topIssues.length > 0 && (
                          <div className="mt-2 rounded-md p-2" style={styles.card2}>
                            <div className="font-semibold" style={styles.accent}>오류 설명 (상위 {Math.min(3, issueCount)}건)</div>
                            <div className="mt-1 space-y-1 text-[11px]" style={styles.muted}>
                              {topIssues.map((it, idx) => {
                                const loc = it?.file
                                  ? `${String(it.file)}${Number(it?.line || 0) > 0 ? `:${Number(it.line)}${Number(it?.column || 0) > 0 ? `:${Number(it.column)}` : ""}` : ""}`
                                  : "(위치 미상)";
                                return (
                                  <div key={`frontend_verify_issue_top_${idx}`}>
                                    {idx + 1}) {(it?.step ? `[${String(it.step)}] ` : "") + loc}
                                    {it?.code ? ` (${String(it.code)})` : ""}
                                    {" · "}
                                    {String(it?.message || "").slice(0, 200)}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                        {!devAssistFrontendVerifyResult?.ok && topIssues.length === 0 && verifyFailureSummary && (
                          <div className="mt-2 rounded-md p-2" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                            <div className="font-semibold" style={{ color: "#991b1b" }}>실패 로그 요약</div>
                            <div className="mt-1 break-all text-[11px]" style={styles.muted}>{verifyFailureSummary}</div>
                          </div>
                        )}
                      </div>
                    );
                  })()}
                  {!compactChatUi && renderGuidedActionBanners("near_input")}
                  {!compactChatUi && (
                  <div className="mt-3 rounded-2xl p-3" style={styles.panel}>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="text-[12px] font-semibold" style={styles.accent}>투자 운영 모드 (탐색 / 집행 / 검증)</div>
                      <span className="text-[10px] font-semibold" style={styles.badge}>탐색은 v34 없이도 실행 가능</span>
                    </div>
                    <div className="mt-1 text-[11px]" style={styles.muted}>
                      발굴(탐색)과 실제 대응(집행), 반대논리 검토(검증)를 분리해서 실행하면 창발성과 규율을 같이 가져갈 수 있습니다.
                    </div>
                    <div className="mt-2 grid gap-2 md:grid-cols-3">
                      <button
                        className="rounded-xl px-3 py-3 text-left text-[12px] font-medium"
                        style={styles.btn}
                        disabled={busy || !connected}
                        onClick={() => void runInvestmentModePreset("discovery")}
                      >
                        <div className="font-semibold" style={styles.accent}>탐색 모드 (발굴)</div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>v34 없이도 뉴스/역사/맥락을 추론해 비대중 종목 후보를 발굴합니다.</div>
                      </button>
                      <button
                        className="rounded-xl px-3 py-3 text-left text-[12px] font-medium"
                        style={styles.btnPrimary}
                        disabled={busy || !connected}
                        onClick={() => void runInvestmentModePreset("execution")}
                      >
                        <div className="font-semibold">집행 모드 (v34 기반)</div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>v34 상위 종목 + 뉴스 컨텍스트로 오늘 대응안/무효화 조건을 정리합니다.</div>
                      </button>
                      <button
                        className="rounded-xl px-3 py-3 text-left text-[12px] font-medium"
                        style={styles.btn}
                        disabled={busy || !connected}
                        onClick={() => void runInvestmentModePreset("verification")}
                      >
                        <div className="font-semibold" style={styles.accent}>검증 모드 (반대논리)</div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>후보 종목/아이디어의 놓친 리스크, 전제 붕괴 조건을 먼저 점검합니다.</div>
                      </button>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-semibold" style={styles.badge}>탐색 성공 후 자동처리</span>
                      <select
                        className="rounded-lg px-2 py-1 text-[11px] outline-none"
                        style={styles.input}
                        value={investmentDiscoveryAutoExtractMode}
                        onChange={(e) => setInvestmentDiscoveryAutoExtractMode((String(e.target.value) as InvestmentDiscoveryAutoExtractMode) || "preview")}
                        title="탐색 모드가 성공했을 때 후보 자동추출/자동등록 동작"
                      >
                        <option value="off">자동처리 끔</option>
                        <option value="preview">미리보기만 생성</option>
                        <option value="verifying">검증대기로 자동등록</option>
                        <option value="discovered">탐색후보로 자동등록</option>
                        <option value="watch">관찰로 자동등록</option>
                      </select>
                      <span className="text-[10px]" style={styles.muted}>
                        버튼을 줄이고 탐색→검증 루프를 자동으로 이어갑니다.
                      </span>
                    </div>
                    {(() => {
                      const rows = investmentModeHistory.slice(0, 12);
                      const latestDiscovery = rows.find((r) => r.mode === "discovery");
                      const latestVerification = rows.find((r) => r.mode === "verification");
                      const latestExecution = rows.find((r) => r.mode === "execution");
                      const latest = rows[0] || null;
                      const nextAction = !latest
                        ? "탐색 모드부터 시작해 비대중 후보를 발굴하세요."
                        : latest.status === "running"
                          ? `${getInvestmentModeLabel(latest.mode)} 모드 실행이 끝날 때까지 기다린 뒤 결과를 검토하세요.`
                          : latest.status === "fail"
                            ? `${getInvestmentModeLabel(latest.mode)} 모드 결과를 확인하고 같은 모드를 재실행하거나 전 단계로 돌아가세요.`
                            : latest.mode === "discovery"
                              ? "탐색 후보가 괜찮으면 검증 모드로 반대논리/리스크를 먼저 점검하세요."
                              : latest.mode === "verification"
                                ? "검증 통과 후보만 집행 모드(v34 기반 대응)로 넘기세요."
                                : "집행 모드 결과를 실행 전 체크포인트/무효화 조건 기준으로 다시 확인하세요.";
                      const statusBadge = (s?: string) =>
                        s === "pass" ? styles.okBadge : s === "fail" ? styles.errBadge : s === "running" ? styles.warnBadge : styles.badge;
                      const statusLabel = (s?: string) =>
                        s === "pass" ? "PASS" : s === "fail" ? "FAIL" : s === "running" ? "RUN" : "N/A";
                      return (
                        <div className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                          <div className="flex flex-wrap items-center gap-2">
                            <div className="text-[11px] font-semibold" style={styles.accent}>운영 루프 상태 (탐색 → 검증 → 집행)</div>
                            {latest && (
                              <span className="text-[10px] font-semibold" style={statusBadge(latest.status)}>
                                최근: {getInvestmentModeLabel(latest.mode)} {statusLabel(latest.status)}
                              </span>
                            )}
                          </div>
                          <div className="mt-1 text-[11px]" style={styles.muted}>다음 액션: {nextAction}</div>
                          <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                            <span className="font-semibold" style={statusBadge(latestDiscovery?.status)}>
                              탐색 {statusLabel(latestDiscovery?.status)}
                            </span>
                            <span className="font-semibold" style={statusBadge(latestVerification?.status)}>
                              검증 {statusLabel(latestVerification?.status)}
                            </span>
                            <span className="font-semibold" style={statusBadge(latestExecution?.status)}>
                              집행 {statusLabel(latestExecution?.status)}
                            </span>
                            {rows.length > 0 && (
                              <button
                                className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                style={styles.btn}
                                onClick={() => setInvestmentModeHistory([])}
                                disabled={busy}
                                title="로컬 브라우저 저장 이력 초기화"
                              >
                                이력 초기화
                              </button>
                            )}
                          </div>
                          {rows.length > 0 && (
                            <details className="mt-2 rounded-md p-2" style={styles.card2}>
                              <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                                최근 모드 실행 이력 ({rows.length})
                              </summary>
                              <div className="mt-2 space-y-1 text-[11px]" style={styles.muted}>
                                {rows.slice(0, 8).map((r) => (
                                  <div key={r.id} className="flex flex-wrap items-center gap-2">
                                    <span className="text-[10px] font-semibold" style={statusBadge(r.status)}>
                                      {getInvestmentModeLabel(r.mode)} {statusLabel(r.status)}
                                    </span>
                                    <span>{new Date(r.startedAt).toLocaleTimeString()}</span>
                                    {r.finishedAt && (
                                      <span>· {Math.max(1, Math.round((r.finishedAt - r.startedAt) / 1000))}s</span>
                                    )}
                                    {r.issueHint ? <span>· {r.issueHint}</span> : null}
                                  </div>
                                ))}
                              </div>
                            </details>
                          )}
                        </div>
                      );
                    })()}
                    {(() => {
                      const rows = investmentCandidates.slice(0, 30);
                      const counts = {
                        discovered: rows.filter((r) => r.status === "discovered").length,
                        verifying: rows.filter((r) => r.status === "verifying").length,
                        verified: rows.filter((r) => r.status === "verified").length,
                        executionReady: rows.filter((r) => r.status === "execution_ready").length,
                        watch: rows.filter((r) => r.status === "watch").length,
                        rejected: rows.filter((r) => r.status === "rejected").length,
                      };
                      const funnel = {
                        active: rows.filter((r) => r.status !== "rejected").length,
                        verificationPool: rows.filter((r) => ["discovered", "verifying", "watch", "verified", "execution_ready"].includes(r.status)).length,
                        verifiedPlus: rows.filter((r) => ["verified", "execution_ready"].includes(r.status)).length,
                        executionReady: rows.filter((r) => r.status === "execution_ready").length,
                      };
                      const perfRows = rows
                        .map((r) => ({ row: r, perf: getInvestmentCandidatePerfMetrics(r) }))
                        .filter((x) => x.perf.hasTracking);
                      const lookbackDays =
                        investmentPerformanceLookback === "7d"
                          ? 7
                          : investmentPerformanceLookback === "30d"
                            ? 30
                            : 0;
                      const lookbackMinMs = lookbackDays > 0 ? Date.now() - lookbackDays * 24 * 60 * 60 * 1000 : 0;
                      const isInPerfWindow = (row: InvestmentCandidateRecord) => {
                        if (!lookbackMinMs) return true;
                        const ts = Number(row.performanceUpdatedAt || row.updatedAt || row.createdAt || 0);
                        return Number.isFinite(ts) && ts >= lookbackMinMs;
                      };
                      const perfRowsScoped = perfRows.filter((x) => isInPerfWindow(x.row));
                      const perfReturnRows = perfRowsScoped.filter((x) => Number.isFinite(Number(x.perf.returnPct)));
                      const perfMddRows = perfRowsScoped.filter((x) => Number.isFinite(Number(x.perf.mddPct)));
                      const avgReturn =
                        perfReturnRows.length > 0
                          ? perfReturnRows.reduce((acc, x) => acc + Number(x.perf.returnPct || 0), 0) / perfReturnRows.length
                          : undefined;
                      const bestReturn =
                        perfReturnRows.length > 0
                          ? Math.max(...perfReturnRows.map((x) => Number(x.perf.returnPct || 0)))
                          : undefined;
                      const worstReturn =
                        perfReturnRows.length > 0
                          ? Math.min(...perfReturnRows.map((x) => Number(x.perf.returnPct || 0)))
                          : undefined;
                      const worstMdd =
                        perfMddRows.length > 0
                          ? Math.min(...perfMddRows.map((x) => Number(x.perf.mddPct || 0)))
                          : undefined;
                      const perfByStatus = (status: InvestmentCandidateStatus) => {
                        const subset = perfRowsScoped.filter((x) => x.row.status === status);
                        const subsetReturnRows = subset.filter((x) => Number.isFinite(Number(x.perf.returnPct)));
                        const subsetMddRows = subset.filter((x) => Number.isFinite(Number(x.perf.mddPct)));
                        const avg =
                          subsetReturnRows.length > 0
                            ? subsetReturnRows.reduce((acc, x) => acc + Number(x.perf.returnPct || 0), 0) / subsetReturnRows.length
                            : undefined;
                        const winRate =
                          subsetReturnRows.length > 0
                            ? (subsetReturnRows.filter((x) => Number(x.perf.returnPct || 0) > 0).length / subsetReturnRows.length) * 100
                            : undefined;
                        const worst =
                          subsetReturnRows.length > 0
                            ? Math.min(...subsetReturnRows.map((x) => Number(x.perf.returnPct || 0)))
                            : undefined;
                        const mdd =
                          subsetMddRows.length > 0
                            ? Math.min(...subsetMddRows.map((x) => Number(x.perf.mddPct || 0)))
                            : undefined;
                        return {
                          tracked: subset.length,
                          returns: subsetReturnRows.length,
                          avg,
                          winRate,
                          worst,
                          mdd,
                        };
                      };
                      const perfStatusSummaries: Array<{ status: InvestmentCandidateStatus; label: string; style: any; data: ReturnType<typeof perfByStatus> }> = [
                        { status: "discovered", label: "탐색후보", style: styles.badge, data: perfByStatus("discovered") },
                        { status: "verifying", label: "검증대기", style: styles.warnBadge, data: perfByStatus("verifying") },
                        { status: "verified", label: "검증통과", style: styles.okBadge, data: perfByStatus("verified") },
                        { status: "execution_ready", label: "집행후보", style: styles.okBadge, data: perfByStatus("execution_ready") },
                        { status: "watch", label: "관찰", style: styles.badge, data: perfByStatus("watch") },
                      ];
                      const judgeRowsScoped = rows.filter((r) => isInPerfWindow(r));
                      const verifyJudgeQuality = getInvestmentAutoJudgeQualitySummary(judgeRowsScoped, "verification", 1);
                      const execJudgeQuality = getInvestmentAutoJudgeQualitySummary(judgeRowsScoped, "execution", 1);
                      const memoQuality = getInvestmentMemoQualitySummary(judgeRowsScoped, 1);
                      const ruleSuggestions = getInvestmentAutoJudgeRuleSuggestions(judgeRowsScoped, investmentAutoJudgeRules);
                      const serverMetricsCurrent = (investmentCandidateMetrics?.current && typeof investmentCandidateMetrics.current === "object")
                        ? investmentCandidateMetrics.current
                        : null;
                      const serverMetricsHistory = (Array.isArray(investmentCandidateMetrics?.history) ? investmentCandidateMetrics!.history! : [])
                        .filter((x: any) => x && typeof x === "object")
                        .slice(-60);
                      const serverMetricsReturnSeries = serverMetricsHistory
                        .map((x: any) => Number(x?.metrics?.performance?.avg_return_pct))
                        .filter((n: number) => Number.isFinite(n));
                      const serverMetricsTrackedSeries = serverMetricsHistory
                        .map((x: any) => Number(x?.metrics?.performance?.tracked_count))
                        .filter((n: number) => Number.isFinite(n));
                      const serverMetricsReturnSparkline = sparklinePoints(serverMetricsReturnSeries, 120, 24);
                      const serverMetricsTrackedSparkline = sparklinePoints(serverMetricsTrackedSeries, 120, 24);
                      const serverMetricsReturnTrend = getNumericSeriesTrendSummary(serverMetricsReturnSeries);
                      const serverMetricsTrackedTrend = getNumericSeriesTrendSummary(serverMetricsTrackedSeries);
                      const serverMetricsTrendHints = (() => {
                        const hints: Array<{ level: "info" | "warn"; text: string }> = [];
                        if (
                          serverMetricsReturnTrend.count >= 6 &&
                          typeof serverMetricsReturnTrend.momentumDelta === "number" &&
                          serverMetricsReturnTrend.momentumDelta < -2
                        ) {
                          hints.push({ level: "warn", text: `평균수익률 모멘텀이 약화 중 (${formatSignedPct(serverMetricsReturnTrend.momentumDelta)})` });
                        }
                        if (
                          serverMetricsTrackedTrend.count >= 6 &&
                          typeof serverMetricsTrackedTrend.momentumDelta === "number" &&
                          serverMetricsTrackedTrend.momentumDelta < -1
                        ) {
                          hints.push({ level: "warn", text: `추적후보 수가 최근 구간에서 감소 추세입니다 (${formatSignedNumber(serverMetricsTrackedTrend.momentumDelta, 1)})` });
                        }
                        if (
                          serverMetricsReturnTrend.count >= 6 &&
                          typeof serverMetricsReturnTrend.slopePerPoint === "number" &&
                          serverMetricsReturnTrend.slopePerPoint > 0.2
                        ) {
                          hints.push({ level: "info", text: `평균수익률 장기 기울기 양호 (${formatSignedPct(serverMetricsReturnTrend.slopePerPoint)}/snapshot)` });
                        }
                        if (
                          serverMetricsTrackedTrend.count >= 6 &&
                          typeof serverMetricsTrackedTrend.slopePerPoint === "number" &&
                          serverMetricsTrackedTrend.slopePerPoint > 0.15
                        ) {
                          hints.push({ level: "info", text: `추적후보 표본이 늘고 있습니다 (${formatSignedNumber(serverMetricsTrackedTrend.slopePerPoint, 2)}/snapshot)` });
                        }
                        return hints.slice(0, 4);
                      })();
                      const tuningHints = (() => {
                        const hints: Array<{ level: "info" | "warn"; area: string; text: string }> = [];
                        if ((verifyJudgeQuality.trackedCoverage || 0) < 5) {
                          hints.push({ level: "info", area: "검증판독", text: "성과 입력 표본이 적습니다. 후보별 진입가/현재가를 더 채우면 검증 자동판독 품질 평가가 안정됩니다." });
                        }
                        if ((execJudgeQuality.trackedCoverage || 0) < 5) {
                          hints.push({ level: "info", area: "집행판독", text: "집행 자동판독 표본이 적습니다. 집행후보 중심으로 수익률 입력을 누적하세요." });
                        }
                        if (typeof verifyJudgeQuality.matchRate === "number" && verifyJudgeQuality.directionalCalls >= 4 && verifyJudgeQuality.matchRate < 55) {
                          hints.push({ level: "warn", area: "검증판독", text: "검증 자동판독 일치율이 낮습니다. `자동판독 규칙 사전`의 검증 통과/관찰/제외 표현을 네 문체 기준으로 조정하세요." });
                        }
                        if (typeof execJudgeQuality.matchRate === "number" && execJudgeQuality.directionalCalls >= 4 && execJudgeQuality.matchRate < 55) {
                          hints.push({ level: "warn", area: "집행판독", text: "집행 자동판독 일치율이 낮습니다. `execution_ready/watch/rejected` 키워드 사전을 보강하세요." });
                        }
                        if (
                          typeof memoQuality.risk.coverageRate === "number" &&
                          memoQuality.trackedCount >= 6 &&
                          memoQuality.risk.coverageRate < 40
                        ) {
                          hints.push({ level: "warn", area: "risk 메모", text: "risk 메모 커버리지가 낮습니다. 검증/집행 프롬프트에서 리스크 항목을 더 구조적으로 출력하게 유도하세요." });
                        }
                        if (
                          typeof memoQuality.invalid.coverageRate === "number" &&
                          memoQuality.trackedCount >= 6 &&
                          memoQuality.invalid.coverageRate < 35
                        ) {
                          hints.push({ level: "warn", area: "invalid 메모", text: "무효화 조건 메모가 부족합니다. `무효화 조건/전제 붕괴 조건` 표현을 일관되게 쓰도록 프롬프트와 규칙 사전을 정리하세요." });
                        }
                        if (
                          typeof memoQuality.check.coverageRate === "number" &&
                          memoQuality.trackedCount >= 6 &&
                          memoQuality.check.coverageRate < 35
                        ) {
                          hints.push({ level: "info", area: "check 메모", text: "체크포인트 메모 커버리지가 낮습니다. 집행 모드 응답에 `진입 전 체크포인트` 헤더/표현을 고정하면 추출률이 올라갑니다." });
                        }
                        if (
                          typeof memoQuality.risk.downsideRateAnnotated === "number" &&
                          typeof memoQuality.risk.downsideRateUnannotated === "number" &&
                          memoQuality.risk.annotated >= 3 &&
                          memoQuality.risk.downsideRateAnnotated < memoQuality.risk.downsideRateUnannotated
                        ) {
                          hints.push({ level: "info", area: "risk 메모", text: "risk 메모가 붙은 후보군의 하방발생률이 더 낮게 관측됩니다. 현재 risk 메모 추출/기록 방식이 유의미할 가능성이 있습니다." });
                        }
                        if (
                          typeof memoQuality.invalid.downsideRateAnnotated === "number" &&
                          typeof memoQuality.invalid.downsideRateUnannotated === "number" &&
                          memoQuality.invalid.annotated >= 3 &&
                          memoQuality.invalid.downsideRateAnnotated > memoQuality.invalid.downsideRateUnannotated + 10
                        ) {
                          hints.push({ level: "info", area: "invalid 메모", text: "invalid 메모가 붙은 후보군의 하방발생률이 더 높게 관측됩니다. 무효화 조건 포착이 실제 위험 신호를 잘 잡고 있을 수 있습니다." });
                        }
                        return hints.slice(0, 8);
                      })();
                      const pct = (n: number, d: number) => (d > 0 ? `${Math.round((n / d) * 100)}%` : "-");
                      const badgeForStatus = (s: InvestmentCandidateStatus) => {
                        if (s === "verified" || s === "execution_ready") return styles.okBadge;
                        if (s === "rejected") return styles.errBadge;
                        if (s === "verifying") return styles.warnBadge;
                        return styles.badge;
                      };
                      return (
                        <div className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                          <div className="flex flex-wrap items-center gap-2">
                            <div className="text-[11px] font-semibold" style={styles.accent}>후보 보드 (수동 승격)</div>
                            <span className="text-[10px] font-semibold" style={styles.badge}>탐색→검증→집행 후보를 명시적으로 관리</span>
                          </div>
                          <div className="mt-2 grid gap-2 md:grid-cols-[120px_100px_1fr_auto]">
                            <input
                              className="rounded-lg px-2 py-2 text-[11px] outline-none"
                              style={styles.input}
                              value={candidateDraftTicker}
                              onChange={(e) => setCandidateDraftTicker(e.target.value.toUpperCase())}
                              placeholder="Ticker (예: NVDA)"
                            />
                            <select
                              className="rounded-lg px-2 py-2 text-[11px] outline-none"
                              style={styles.input}
                              value={candidateDraftMarket}
                              onChange={(e) => setCandidateDraftMarket((String(e.target.value) as any) || "KR")}
                            >
                              <option value="KR">KR</option>
                              <option value="US">US</option>
                              <option value="OTHER">OTHER</option>
                            </select>
                            <input
                              className="rounded-lg px-2 py-2 text-[11px] outline-none"
                              style={styles.input}
                              value={candidateDraftThesis}
                              onChange={(e) => setCandidateDraftThesis(e.target.value)}
                              placeholder="핵심 가설/비대중 포인트 (짧게)"
                            />
                            <button
                              className="rounded-lg px-2 py-2 text-[11px] font-medium"
                              style={styles.btnPrimary}
                              disabled={busy}
                              onClick={() => addInvestmentCandidate("manual")}
                            >
                              후보 등록
                            </button>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                            <span className="font-semibold" style={styles.badge}>탐색후보 {counts.discovered}</span>
                            <span className="font-semibold" style={styles.warnBadge}>검증대기 {counts.verifying}</span>
                            <span className="font-semibold" style={styles.okBadge}>검증통과 {counts.verified}</span>
                            <span className="font-semibold" style={styles.okBadge}>집행후보 {counts.executionReady}</span>
                            <span className="font-semibold" style={styles.badge}>관찰 {counts.watch}</span>
                            <span className="font-semibold" style={styles.errBadge}>제외 {counts.rejected}</span>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                            <span className="font-semibold" style={styles.card2}>
                              검증통과율 {pct(funnel.verifiedPlus, funnel.verificationPool)}
                            </span>
                            <span className="font-semibold" style={styles.card2}>
                              집행후보 전환율 {pct(funnel.executionReady, funnel.verifiedPlus)}
                            </span>
                            <span className="font-semibold" style={styles.card2}>
                              활성후보 {funnel.active}
                            </span>
                          </div>
                          <div className="mt-2 rounded-md p-2 text-[10px]" style={styles.card2}>
                            <div className="flex flex-wrap items-center gap-2">
                              <div className="font-semibold" style={styles.accent}>후보 성과 추적 (수동 가격 입력)</div>
                              <span className="font-semibold" style={styles.badge}>
                                추적중 {perfRowsScoped.length}{investmentPerformanceLookback !== "all" ? `/${perfRows.length}` : ""}
                              </span>
                              <span className="font-semibold" style={styles.badge}>수익률 기록 {perfReturnRows.length}</span>
                            </div>
                            <div className="mt-1 flex flex-wrap items-center gap-2">
                              <span className="font-semibold" style={styles.badge}>기간 기준</span>
                              {([
                                ["all", "전체"],
                                ["7d", "최근 7일"],
                                ["30d", "최근 30일"],
                              ] as Array<[InvestmentPerformanceLookback, string]>).map(([key, label]) => (
                                <button
                                  key={`perf_lookback_${key}`}
                                  className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                  style={investmentPerformanceLookback === key ? styles.btnPrimary : styles.btn}
                                  disabled={busy}
                                  onClick={() => setInvestmentPerformanceLookback(key)}
                                >
                                  {label}
                                </button>
                              ))}
                            </div>
                            <div className="mt-1 flex flex-wrap gap-2">
                              <span className="font-semibold" style={styles.card2}>평균수익률 {formatSignedPct(avgReturn)}</span>
                              <span className="font-semibold" style={styles.card2}>최고수익률 {formatSignedPct(bestReturn)}</span>
                              <span className="font-semibold" style={styles.card2}>최저수익률 {formatSignedPct(worstReturn)}</span>
                              <span className="font-semibold" style={styles.card2}>관측 MDD {formatSignedPct(worstMdd)}</span>
                            </div>
                            <div className="mt-1" style={styles.muted}>
                              현재 단계는 수동 입력 기반입니다. `현재가(last)`를 갱신하면 고점/저점이 자동 보정됩니다.
                              {investmentPerformanceLookback !== "all" ? ` 성과/품질 지표는 ${investmentPerformanceLookback === "7d" ? "최근 7일" : "최근 30일"} 갱신 기준으로 필터링됩니다.` : ""}
                            </div>
                            <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                              <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                서버 집계 장기 이력 (후보 보드 저장 기준)
                              </summary>
                              <div className="mt-1 flex flex-wrap items-center gap-2">
                                <button
                                  className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                  style={styles.btn}
                                  disabled={busy || investmentCandidateMetricsBusy || !connected}
                                  onClick={() => void refreshInvestmentCandidateMetrics(false)}
                                >
                                  {investmentCandidateMetricsBusy ? "불러오는 중..." : "성과 이력 새로고침"}
                                </button>
                                <span className="text-[10px]" style={styles.muted}>
                                  서버 저장 시 스냅샷이 누적됩니다.
                                </span>
                              </div>
                              {investmentCandidateMetricsError ? (
                                <div className="mt-2 text-[10px]" style={styles.muted}>
                                  불러오기 실패: {investmentCandidateMetricsError}
                                </div>
                              ) : (
                                <div className="mt-2 space-y-2 text-[10px]">
                                  <div className="flex flex-wrap gap-2">
                                    <span className="font-semibold" style={styles.badge}>
                                      서버후보수 {Number(serverMetricsCurrent?.count || 0)}
                                    </span>
                                    <span className="font-semibold" style={styles.badge}>
                                      서버 추적중 {Number(serverMetricsCurrent?.performance?.tracked_count || 0)}
                                    </span>
                                    <span className="font-semibold" style={styles.badge}>
                                      서버 평균수익률 {formatSignedPct(Number(serverMetricsCurrent?.performance?.avg_return_pct))}
                                    </span>
                                    <span className="font-semibold" style={styles.badge}>
                                      서버 최악MDD {formatSignedPct(Number(serverMetricsCurrent?.performance?.worst_mdd_pct))}
                                    </span>
                                    <span className="font-semibold" style={styles.badge}>
                                      이력 스냅샷 {Number(investmentCandidateMetrics?.history_count || serverMetricsHistory.length || 0)}
                                    </span>
                                  </div>
                                  {serverMetricsHistory.length > 1 && (
                                    <div className="grid gap-2 md:grid-cols-2">
                                      <div className="rounded-md p-2" style={styles.card2}>
                                        <div className="font-semibold" style={styles.accent}>평균수익률 추세 요약</div>
                                        <div className="mt-1 flex flex-wrap gap-2">
                                          <span className="font-semibold" style={styles.badge}>
                                            최근변화 {formatSignedPct(serverMetricsReturnTrend.deltaLatest)}
                                          </span>
                                          <span
                                            className="font-semibold"
                                            style={
                                              typeof serverMetricsReturnTrend.momentumDelta === "number" && serverMetricsReturnTrend.momentumDelta < 0
                                                ? styles.warnBadge
                                                : styles.okBadge
                                            }
                                          >
                                            모멘텀 {formatSignedPct(serverMetricsReturnTrend.momentumDelta)}
                                          </span>
                                          <span className="font-semibold" style={styles.badge}>
                                            기울기 {formatSignedPct(serverMetricsReturnTrend.slopePerPoint)}/snapshot
                                          </span>
                                          <span className="font-semibold" style={styles.badge}>
                                            범위 {formatSignedPct(serverMetricsReturnTrend.min)} ~ {formatSignedPct(serverMetricsReturnTrend.max)}
                                          </span>
                                        </div>
                                      </div>
                                      <div className="rounded-md p-2" style={styles.card2}>
                                        <div className="font-semibold" style={styles.accent}>추적후보 수 추세 요약</div>
                                        <div className="mt-1 flex flex-wrap gap-2">
                                          <span className="font-semibold" style={styles.badge}>
                                            최근변화 {formatSignedNumber(serverMetricsTrackedTrend.deltaLatest, 0)}
                                          </span>
                                          <span
                                            className="font-semibold"
                                            style={
                                              typeof serverMetricsTrackedTrend.momentumDelta === "number" && serverMetricsTrackedTrend.momentumDelta < 0
                                                ? styles.warnBadge
                                                : styles.okBadge
                                            }
                                          >
                                            모멘텀 {formatSignedNumber(serverMetricsTrackedTrend.momentumDelta, 1)}
                                          </span>
                                          <span className="font-semibold" style={styles.badge}>
                                            기울기 {formatSignedNumber(serverMetricsTrackedTrend.slopePerPoint, 2)}/snapshot
                                          </span>
                                          <span className="font-semibold" style={styles.badge}>
                                            범위 {formatSignedNumber(serverMetricsTrackedTrend.min, 0)} ~ {formatSignedNumber(serverMetricsTrackedTrend.max, 0)}
                                          </span>
                                        </div>
                                      </div>
                                    </div>
                                  )}
                                  {serverMetricsTrendHints.length > 0 && (
                                    <div className="rounded-md p-2" style={styles.card2}>
                                      <div className="font-semibold" style={styles.accent}>서버 이력 추세 힌트</div>
                                      <div className="mt-1 flex flex-col gap-1 text-[10px]">
                                        {serverMetricsTrendHints.map((h, idx) => (
                                          <div key={`server_metric_hint_${idx}`} className="flex flex-wrap items-center gap-2">
                                            <span className="font-semibold" style={h.level === "warn" ? styles.warnBadge : styles.badge}>
                                              {h.level === "warn" ? "경고" : "정보"}
                                            </span>
                                            <span style={styles.muted}>{h.text}</span>
                                          </div>
                                        ))}
                                      </div>
                                    </div>
                                  )}
                                  {serverMetricsHistory.length > 1 ? (
                                    <div className="grid gap-2 md:grid-cols-2">
                                      <div className="rounded-md p-2" style={styles.card2}>
                                        <div className="font-semibold" style={styles.accent}>평균수익률 추세</div>
                                        <div className="mt-1 flex items-center gap-2">
                                          <svg width="120" height="24" viewBox="0 0 120 24" aria-hidden="true">
                                            {serverMetricsReturnSparkline ? (
                                              <polyline
                                                fill="none"
                                                stroke="currentColor"
                                                strokeWidth="1.5"
                                                points={serverMetricsReturnSparkline}
                                                style={{ color: "rgba(16,185,129,0.9)" }}
                                              />
                                            ) : null}
                                          </svg>
                                          <span style={styles.muted}>
                                            최근 {serverMetricsReturnSeries.length}점
                                          </span>
                                        </div>
                                      </div>
                                      <div className="rounded-md p-2" style={styles.card2}>
                                        <div className="font-semibold" style={styles.accent}>추적후보 수 추세</div>
                                        <div className="mt-1 flex items-center gap-2">
                                          <svg width="120" height="24" viewBox="0 0 120 24" aria-hidden="true">
                                            {serverMetricsTrackedSparkline ? (
                                              <polyline
                                                fill="none"
                                                stroke="currentColor"
                                                strokeWidth="1.5"
                                                points={serverMetricsTrackedSparkline}
                                                style={{ color: "rgba(59,130,246,0.9)" }}
                                              />
                                            ) : null}
                                          </svg>
                                          <span style={styles.muted}>
                                            최근 {serverMetricsTrackedSeries.length}점
                                          </span>
                                        </div>
                                      </div>
                                    </div>
                                  ) : (
                                    <div style={styles.muted}>
                                      장기 이력 스냅샷이 아직 부족합니다. 후보 보드 `서버 저장`을 몇 번 더 수행하면 추세가 보입니다.
                                    </div>
                                  )}
                                  {serverMetricsHistory.length > 0 && (
                                    <details className="rounded-md p-2" style={styles.card2}>
                                      <summary className="cursor-pointer select-none font-semibold" style={styles.accent}>
                                        최근 서버 스냅샷 ({Math.min(8, serverMetricsHistory.length)})
                                      </summary>
                                      <div className="mt-2 space-y-1" style={styles.muted}>
                                        {serverMetricsHistory.slice(-8).reverse().map((x: any, idx: number) => (
                                          <div key={`cand_metric_hist_${idx}`} className="flex flex-wrap gap-2">
                                            <span>{x?.ts ? new Date(String(x.ts)).toLocaleString() : "-"}</span>
                                            <span>avg {formatSignedPct(Number(x?.metrics?.performance?.avg_return_pct))}</span>
                                            <span>tracked {Number(x?.metrics?.performance?.tracked_count || 0)}</span>
                                            <span>count {Number(x?.metrics?.count || 0)}</span>
                                          </div>
                                        ))}
                                      </div>
                                    </details>
                                  )}
                                </div>
                              )}
                            </details>
                            <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                              <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                상태별 성과 분해 보기
                              </summary>
                              <div className="mt-2 grid gap-2 md:grid-cols-2 xl:grid-cols-3">
                                {perfStatusSummaries.map((item) => (
                                  <div key={`perf_status_${item.status}`} className="rounded-md p-2" style={styles.card2}>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="text-[10px] font-semibold" style={item.style}>{item.label}</span>
                                      <span className="text-[10px]" style={styles.muted}>추적 {item.data.tracked}</span>
                                      <span className="text-[10px]" style={styles.muted}>수익률기록 {item.data.returns}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>평균 {formatSignedPct(item.data.avg)}</span>
                                      <span className="font-semibold" style={styles.badge}>
                                        승률 {typeof item.data.winRate === "number" ? `${Math.round(item.data.winRate)}%` : "-"}
                                      </span>
                                      <span className="font-semibold" style={styles.badge}>최저 {formatSignedPct(item.data.worst)}</span>
                                      <span className="font-semibold" style={styles.badge}>MDD {formatSignedPct(item.data.mdd)}</span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </details>
                            <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                              <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                자동판독 품질 점검 (성과대비)
                              </summary>
                              <div className="mt-1 text-[10px]" style={styles.muted}>
                                기준: `verify:`/`exec:` 메모가 있는 후보 중 수익률이 입력된 항목만 포함. ±1% 이내 수익률은 중립 움직임으로 분리합니다.
                              </div>
                              <div className="mt-2 grid gap-2 md:grid-cols-2">
                                {([
                                  ["검증 자동판독", verifyJudgeQuality, styles.warnBadge],
                                  ["집행 자동판독", execJudgeQuality, styles.okBadge],
                                ] as Array<[string, ReturnType<typeof getInvestmentAutoJudgeQualitySummary>, any]>).map(([label, q, badgeStyle]) => (
                                  <div key={`judge_quality_${label}`} className="rounded-md p-2" style={styles.card2}>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="text-[10px] font-semibold" style={badgeStyle}>{label}</span>
                                      <span className="text-[10px]" style={styles.muted}>커버리지 {q.trackedCoverage}</span>
                                      <span className="text-[10px]" style={styles.muted}>방향판정 {q.directionalCalls}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>
                                        일치율 {typeof q.matchRate === "number" ? `${Math.round(q.matchRate)}%` : "-"}
                                      </span>
                                      <span className="font-semibold" style={styles.badge}>
                                        Long 적중 {typeof q.longHitRate === "number" ? `${Math.round(q.longHitRate)}%` : "-"}
                                      </span>
                                      <span className="font-semibold" style={styles.badge}>
                                        Reject 적중 {typeof q.rejectHitRate === "number" ? `${Math.round(q.rejectHitRate)}%` : "-"}
                                      </span>
                                      <span className="font-semibold" style={styles.badge}>평균수익률 {formatSignedPct(q.avgReturn)}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]" style={styles.muted}>
                                      <span>매치 {q.matched}</span>
                                      <span>미스 {q.mismatched}</span>
                                      <span>중립움직임 {q.neutralMoves}</span>
                                      <span>관찰성 판단 {q.watchLikeCalls}</span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </details>
                            <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                              <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                리스크/무효화/체크 메모 품질 점검
                              </summary>
                              <div className="mt-1 text-[10px]" style={styles.muted}>
                                기준: 수익률이 입력된 후보만 포함. `risk/invalid`는 하방 발생률, `check`는 상승 발생률(±1% 제외)을 비교합니다.
                              </div>
                              <div className="mt-2 grid gap-2 md:grid-cols-3">
                                {([
                                  [
                                    "risk 메모",
                                    memoQuality.risk,
                                    "하방발생률",
                                    memoQuality.risk.downsideRateAnnotated,
                                    memoQuality.risk.downsideRateUnannotated,
                                    styles.errBadge,
                                  ],
                                  [
                                    "invalid 메모",
                                    memoQuality.invalid,
                                    "하방발생률",
                                    memoQuality.invalid.downsideRateAnnotated,
                                    memoQuality.invalid.downsideRateUnannotated,
                                    styles.warnBadge,
                                  ],
                                  [
                                    "check 메모",
                                    memoQuality.check,
                                    "상승발생률",
                                    memoQuality.check.upsideRateAnnotated,
                                    memoQuality.check.upsideRateUnannotated,
                                    styles.okBadge,
                                  ],
                                ] as Array<[string, any, string, number | undefined, number | undefined, any]>).map(([label, q, ratioLabel, ratioAnn, ratioNoAnn, badgeStyle]) => (
                                  <div key={`memo_quality_${label}`} className="rounded-md p-2" style={styles.card2}>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="text-[10px] font-semibold" style={badgeStyle}>{label}</span>
                                      <span className="text-[10px]" style={styles.muted}>표본 {memoQuality.trackedCount}</span>
                                      <span className="text-[10px]" style={styles.muted}>커버리지 {typeof q.coverageRate === "number" ? `${Math.round(q.coverageRate)}%` : "-"}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>메모 있음 {q.annotated}</span>
                                      <span className="font-semibold" style={styles.badge}>메모 없음 {q.unannotated}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>{ratioLabel}(메모) {typeof ratioAnn === "number" ? `${Math.round(ratioAnn)}%` : "-"}</span>
                                      <span className="font-semibold" style={styles.badge}>{ratioLabel}(무메모) {typeof ratioNoAnn === "number" ? `${Math.round(ratioNoAnn)}%` : "-"}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>평균수익률(메모) {formatSignedPct(q.avgReturnAnnotated)}</span>
                                      <span className="font-semibold" style={styles.badge}>평균수익률(무메모) {formatSignedPct(q.avgReturnUnannotated)}</span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-2 text-[10px]">
                                      <span className="font-semibold" style={styles.badge}>평균 MDD(메모) {formatSignedPct(q.avgMddAnnotated)}</span>
                                      <span className="font-semibold" style={styles.badge}>평균 MDD(무메모) {formatSignedPct(q.avgMddUnannotated)}</span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </details>
                            <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                              <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                규칙/메모 튜닝 힌트 (반자동)
                              </summary>
                              <div className="mt-1 text-[10px]" style={styles.muted}>
                                자동판독 품질과 메모 품질 지표를 바탕으로 현재 시점의 튜닝 우선순위를 제안합니다.
                              </div>
                              {tuningHints.length > 0 ? (
                                <div className="mt-2 space-y-1 text-[10px]">
                                  {tuningHints.map((h, idx) => (
                                    <div key={`tuning_hint_${idx}`} className="flex flex-wrap items-start gap-2">
                                      <span className="font-semibold" style={h.level === "warn" ? styles.warnBadge : styles.badge}>
                                        {h.area}
                                      </span>
                                      <span style={styles.muted}>{h.text}</span>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <div className="mt-2 text-[10px]" style={styles.muted}>
                                  현재 표본 기준으로 강한 튜닝 경고는 없습니다. 표본을 더 누적한 뒤 다시 확인하세요.
                                </div>
                              )}
                              <div className="mt-2 rounded-md p-2" style={styles.card2}>
                                <div className="flex flex-wrap items-center gap-2">
                                  <div className="font-semibold" style={styles.accent}>메모 기반 규칙 제안 (반자동 적용)</div>
                                  <span className="text-[10px] font-semibold" style={styles.badge}>{ruleSuggestions.length}개</span>
                                  <span className="text-[10px] font-semibold" style={styles.badge}>
                                    적용이력 {investmentRuleAppliedHistory.length}
                                  </span>
                                </div>
                                <div className="mt-1 text-[10px]" style={styles.muted}>
                                  `verify:/exec:` 메모에서 규칙 사전에 아직 없는 판정 표현 후보를 추출했습니다.
                                </div>
                                <div className="mt-2 flex flex-wrap gap-2">
                                  <button
                                    className="rounded-md px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={busy || ruleSuggestions.length === 0}
                                    onClick={() => applyInvestmentAutoJudgeRuleSuggestionsBatch(ruleSuggestions, 3)}
                                    title="제안 빈도 상위 3개를 자동판독 규칙 사전에 추가합니다."
                                  >
                                    상위 3개 적용
                                  </button>
                                  <button
                                    className="rounded-md px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={busy || ruleSuggestions.length === 0}
                                    onClick={() => applyInvestmentAutoJudgeRuleSuggestionsBatch(ruleSuggestions, 5)}
                                    title="제안 빈도 상위 5개를 자동판독 규칙 사전에 추가합니다."
                                  >
                                    상위 5개 적용
                                  </button>
                                  <button
                                    className="rounded-md px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={busy || investmentRuleAppliedHistory.length === 0}
                                    onClick={undoLastInvestmentAutoJudgeRuleAddition}
                                    title="가장 최근에 추가한 자동판독 규칙 표현 1개를 되돌립니다."
                                  >
                                    최근 추가 되돌리기
                                  </button>
                                </div>
                                {investmentRuleAppliedHistory[0] && (
                                  <div className="mt-1 text-[10px]" style={styles.muted}>
                                    최근 추가: {investmentRuleAppliedHistory[0].mode}.{investmentRuleAppliedHistory[0].target} ={" "}
                                    {investmentRuleAppliedHistory[0].phrase}
                                  </div>
                                )}
                                {ruleSuggestions.length > 0 ? (
                                  <div className="mt-2 space-y-1 text-[10px]">
                                    {ruleSuggestions.slice(0, 10).map((s, idx) => (
                                      <div key={`rule_suggestion_${idx}`} className="rounded-md p-2" style={styles.subpanel}>
                                        <div className="flex flex-wrap items-center gap-2">
                                          <span className="font-semibold" style={s.mode === "verification" ? styles.warnBadge : styles.okBadge}>
                                            {s.mode === "verification" ? "검증" : "집행"}
                                          </span>
                                          <span className="font-semibold" style={styles.badge}>{s.target}</span>
                                          <span className="font-semibold" style={styles.card2}>{s.phrase}</span>
                                          <span style={styles.muted}>빈도 {s.count}</span>
                                          <button
                                            className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                            style={styles.btnPrimary}
                                            disabled={busy}
                                            onClick={() => appendInvestmentAutoJudgeRuleKeyword(s.mode, s.target, s.phrase)}
                                          >
                                            규칙에 추가
                                          </button>
                                        </div>
                                        <div className="mt-1" style={styles.muted}>
                                          예시: {s.sample}
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                ) : (
                                  <div className="mt-2 text-[10px]" style={styles.muted}>
                                    현재 표본 기준으로 새 규칙 후보가 부족합니다. 메모/성과 표본이 더 쌓이면 제안이 늘어납니다.
                                  </div>
                                )}
                              </div>
                            </details>
                          </div>
                          {investmentVerificationAutoJudgeMessage && (
                            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                              <div className="flex flex-wrap items-center gap-2">
                                <div className="font-semibold" style={styles.accent}>최근 검증 자동판독</div>
                                <span className="text-[10px]" style={styles.muted}>{investmentVerificationAutoJudgeMessage}</span>
                              </div>
                            </div>
                          )}
                          {investmentExecutionAutoJudgeMessage && (
                            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                              <div className="flex flex-wrap items-center gap-2">
                                <div className="font-semibold" style={styles.accent}>최근 집행 자동판독</div>
                                <span className="text-[10px]" style={styles.muted}>{investmentExecutionAutoJudgeMessage}</span>
                              </div>
                            </div>
                          )}
                          <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px]">
                            <span className="font-semibold" style={styles.badge}>메모 필터</span>
                            {([
                              ["all", "전체"],
                              ["verify", "검증"],
                              ["exec", "집행"],
                              ["risk", "리스크"],
                              ["invalid", "무효화"],
                              ["check", "체크"],
                              ["auto", "자동추출"],
                            ] as Array<[InvestmentCandidateNoteFilter, string]>).map(([key, label]) => (
                              <button
                                key={`cand_note_filter_${key}`}
                                className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                style={investmentCandidateNoteFilter === key ? styles.btnPrimary : styles.btn}
                                disabled={busy}
                                onClick={() => setInvestmentCandidateNoteFilter(key)}
                              >
                                {label}
                              </button>
                            ))}
                          </div>
                          <details className="mt-2 rounded-md p-2" style={styles.card2}>
                            <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                              자동판독 규칙 사전 (고급)
                            </summary>
                            <div className="mt-1 text-[10px]" style={styles.muted}>
                              줄바꿈 또는 쉼표로 표현을 추가하세요. 네가 자주 쓰는 문구를 넣으면 검증/집행 자동판독 정확도를 높일 수 있습니다.
                            </div>
                            <div className="mt-2 flex flex-wrap gap-2">
                              <button
                                className="rounded-md px-2 py-1 text-[10px] font-medium"
                                style={styles.btn}
                                disabled={busy}
                                onClick={resetInvestmentAutoJudgeRules}
                              >
                                규칙 기본값으로 초기화
                              </button>
                              <button
                                className="rounded-md px-2 py-1 text-[10px] font-medium"
                                style={styles.btn}
                                disabled={busy || investmentAutoJudgeRulesSyncBusy || !connected}
                                onClick={() => void loadInvestmentAutoJudgeRulesFromServer(false, false)}
                                title="백엔드 저장본으로 자동판독 규칙 사전/적용이력을 불러옵니다."
                              >
                                {investmentAutoJudgeRulesSyncBusy ? "동기화 중..." : "규칙 서버 불러오기"}
                              </button>
                              <button
                                className="rounded-md px-2 py-1 text-[10px] font-medium"
                                style={styles.btn}
                                disabled={busy || investmentAutoJudgeRulesSyncBusy || !connected}
                                onClick={() => void saveInvestmentAutoJudgeRulesToServer(false)}
                                title="현재 자동판독 규칙 사전/적용이력을 백엔드에 저장합니다."
                              >
                                {investmentAutoJudgeRulesSyncBusy ? "동기화 중..." : "규칙 서버 저장"}
                              </button>
                            </div>
                            {(investmentAutoJudgeRulesSyncMessage || investmentAutoJudgeRulesServerUpdatedAt) && (
                              <div className="mt-2 rounded-md p-2 text-[10px]" style={styles.card2}>
                                <div className="flex flex-wrap items-center gap-2">
                                  <div className="font-semibold" style={styles.accent}>규칙 사전 동기화</div>
                                  <span
                                    className="text-[10px] font-semibold"
                                    style={
                                      investmentAutoJudgeRulesSyncStatus === "saved" || investmentAutoJudgeRulesSyncStatus === "loaded"
                                        ? styles.okBadge
                                        : investmentAutoJudgeRulesSyncStatus === "error"
                                          ? styles.errBadge
                                          : styles.badge
                                    }
                                  >
                                    {investmentAutoJudgeRulesSyncStatus || "idle"}
                                  </span>
                                  <span className="font-semibold" style={styles.badge}>
                                    로컬 이력 {investmentRuleAppliedHistory.length}
                                  </span>
                                </div>
                                {investmentAutoJudgeRulesSyncMessage && (
                                  <div className="mt-1" style={styles.muted}>{investmentAutoJudgeRulesSyncMessage}</div>
                                )}
                                {investmentAutoJudgeRulesServerUpdatedAt && (
                                  <div className="mt-1" style={styles.muted}>
                                    서버 저장 시각: {new Date(investmentAutoJudgeRulesServerUpdatedAt).toLocaleString()}
                                  </div>
                                )}
                              </div>
                            )}
                            <div className="mt-2 grid gap-2 lg:grid-cols-2">
                              <div className="rounded-md p-2" style={styles.subpanel}>
                                <div className="text-[10px] font-semibold" style={styles.accent}>검증 자동판독 규칙</div>
                                <div className="mt-2 grid gap-2">
                                  <label className="text-[10px]" style={styles.muted}>
                                    통과(verified)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.verification.verified)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("verification", "verified", e.target.value)}
                                    />
                                  </label>
                                  <label className="text-[10px]" style={styles.muted}>
                                    관찰(watch)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.verification.watch)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("verification", "watch", e.target.value)}
                                    />
                                  </label>
                                  <label className="text-[10px]" style={styles.muted}>
                                    제외(rejected)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.verification.rejected)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("verification", "rejected", e.target.value)}
                                    />
                                  </label>
                                </div>
                              </div>
                              <div className="rounded-md p-2" style={styles.subpanel}>
                                <div className="text-[10px] font-semibold" style={styles.accent}>집행 자동판독 규칙</div>
                                <div className="mt-2 grid gap-2">
                                  <label className="text-[10px]" style={styles.muted}>
                                    집행후보(execution_ready)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.execution.execution_ready)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("execution", "execution_ready", e.target.value)}
                                    />
                                  </label>
                                  <label className="text-[10px]" style={styles.muted}>
                                    관찰(watch)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.execution.watch)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("execution", "watch", e.target.value)}
                                    />
                                  </label>
                                  <label className="text-[10px]" style={styles.muted}>
                                    제외(rejected)
                                    <textarea
                                      className="mt-1 w-full rounded-md px-2 py-2 text-[10px] outline-none"
                                      style={styles.input}
                                      rows={4}
                                      value={serializeKeywordEditorValue(investmentAutoJudgeRules.execution.rejected)}
                                      onChange={(e) => updateInvestmentAutoJudgeRuleList("execution", "rejected", e.target.value)}
                                    />
                                  </label>
                                </div>
                              </div>
                            </div>
                          </details>
                          <div className="mt-2 flex flex-wrap gap-2">
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btn}
                              disabled={busy || !(assistantAnswer || run?.payload)}
                              onClick={extractInvestmentCandidatesToPreview}
                              title="최신 대화 응답/구조화 payload에서 종목 후보를 자동 추출해 미리보기로 만듭니다."
                            >
                              응답에서 후보 추출
                            </button>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btn}
                              disabled={busy || !(assistantAnswer || run?.payload)}
                              onClick={() => extractAndImportInvestmentCandidatesToBoard("verifying")}
                              title="최신 응답에서 후보를 자동 추출하고 바로 검증대기로 등록합니다."
                            >
                              추출+검증대기 등록
                            </button>
                            <select
                              className="rounded-lg px-2 py-1 text-[11px] outline-none"
                              style={styles.input}
                              value={investmentCandidateExtractImportStatus}
                              onChange={(e) => setInvestmentCandidateExtractImportStatus((String(e.target.value) as "discovered" | "verifying" | "watch") || "discovered")}
                              title="추출 후보 일괄 등록 시 기본 상태"
                            >
                              <option value="discovered">일괄등록 상태: 탐색후보</option>
                              <option value="verifying">일괄등록 상태: 검증대기</option>
                              <option value="watch">일괄등록 상태: 관찰</option>
                            </select>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btnPrimary}
                              disabled={busy || investmentCandidateExtractPreview.length === 0}
                              onClick={() => importExtractedInvestmentCandidatesToBoard()}
                              title="추출된 후보 미리보기를 후보 보드에 일괄 등록/업데이트합니다."
                            >
                              추출 후보 일괄 등록
                            </button>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btn}
                              disabled={busy}
                              onClick={() => void runModeWithCandidateBoard("verification")}
                              title="탐색후보/검증대기/관찰 후보를 모아 검증 모드 실행"
                            >
                              후보 보드 기준 검증 실행
                            </button>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btnPrimary}
                              disabled={busy}
                              onClick={() => void runModeWithCandidateBoard("execution")}
                              title="검증통과/집행후보를 모아 집행 모드 실행"
                            >
                              후보 보드 기준 집행 실행
                            </button>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btn}
                              disabled={busy || investmentCandidatesSyncBusy || !connected}
                              onClick={() => void loadInvestmentCandidatesFromServer(false, false)}
                              title="백엔드 저장본으로 후보 보드 덮어쓰기"
                            >
                              {investmentCandidatesSyncBusy ? "동기화 중..." : "서버 불러오기"}
                            </button>
                            <button
                              className="rounded-lg px-2 py-1 text-[11px] font-medium"
                              style={styles.btn}
                              disabled={busy || investmentCandidatesSyncBusy || !connected}
                              onClick={() => void saveInvestmentCandidatesToServer(false)}
                              title="현재 후보 보드를 백엔드에 저장"
                            >
                              {investmentCandidatesSyncBusy ? "동기화 중..." : "서버 저장"}
                            </button>
                          </div>
                          {(investmentCandidatesSyncMessage || investmentCandidatesServerUpdatedAt) && (
                            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                              <div className="flex flex-wrap items-center gap-2">
                                <div className="font-semibold" style={styles.accent}>후보 보드 동기화</div>
                                <span
                                  className="text-[10px] font-semibold"
                                  style={
                                    investmentCandidatesSyncStatus === "saved" || investmentCandidatesSyncStatus === "loaded"
                                      ? styles.okBadge
                                      : investmentCandidatesSyncStatus === "error"
                                        ? styles.errBadge
                                        : styles.badge
                                  }
                                >
                                  {investmentCandidatesSyncStatus || "idle"}
                                </span>
                              </div>
                              {investmentCandidatesSyncMessage && (
                                <div className="mt-1" style={styles.muted}>{investmentCandidatesSyncMessage}</div>
                              )}
                              {investmentCandidatesServerUpdatedAt && (
                                <div className="mt-1" style={styles.muted}>
                                  서버 저장 시각: {new Date(investmentCandidatesServerUpdatedAt).toLocaleString()}
                                </div>
                              )}
                            </div>
                          )}
                          {(investmentCandidateExtractMessage || investmentCandidateExtractPreview.length > 0) && (
                            <div className="mt-2 rounded-md p-2 text-[11px]" style={styles.card2}>
                              <div className="flex flex-wrap items-center gap-2">
                                <div className="font-semibold" style={styles.accent}>응답 기반 후보 자동추출</div>
                                <span className="text-[10px] font-semibold" style={investmentCandidateExtractPreview.length > 0 ? styles.okBadge : styles.badge}>
                                  {investmentCandidateExtractPreview.length}건
                                </span>
                                {investmentCandidateExtractPreview.length > 0 && (
                                  <button
                                    className="rounded-md px-2 py-0.5 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={busy}
                                    onClick={() => {
                                      setInvestmentCandidateExtractPreview([]);
                                      setInvestmentCandidateExtractMessage("추출 미리보기를 지웠습니다.");
                                    }}
                                  >
                                    미리보기 지우기
                                  </button>
                                )}
                              </div>
                              {investmentCandidateExtractMessage && (
                                <div className="mt-1" style={styles.muted}>{investmentCandidateExtractMessage}</div>
                              )}
                              {investmentCandidateExtractPreview.length > 0 && (
                                <details className="mt-2 rounded-md p-2" style={styles.subpanel}>
                                  <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                                    추출 후보 미리보기 ({investmentCandidateExtractPreview.length})
                                  </summary>
                                  <div className="mt-2 space-y-2">
                                    {investmentCandidateExtractPreview.slice(0, 12).map((r, idx) => (
                                      <div key={`${r.market}_${r.ticker}_${idx}`} className="rounded-md p-2" style={styles.card2}>
                                        <div className="flex flex-wrap items-center gap-2">
                                          <span className="text-[10px] font-semibold" style={styles.badge}>{r.market}:{r.ticker}</span>
                                          <span className="text-[10px] font-semibold" style={r.confidence === "high" ? styles.okBadge : r.confidence === "low" ? styles.warnBadge : styles.badge}>
                                            {r.confidence.toUpperCase()}
                                          </span>
                                        </div>
                                        {r.thesis && (
                                          <div className="mt-1" style={styles.muted}>
                                            {r.thesis}
                                          </div>
                                        )}
                                        {r.evidence && (
                                          <div className="mt-1 text-[10px]" style={styles.muted}>
                                            근거 라인: {r.evidence}
                                          </div>
                                        )}
                                      </div>
                                    ))}
                                  </div>
                                </details>
                              )}
                            </div>
                          )}
                          {rows.length > 0 ? (
                            <details className="mt-2 rounded-md p-2" style={styles.card2}>
                              <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                                후보 목록 보기 ({rows.length})
                              </summary>
                              <div className="mt-2 space-y-2">
                                {rows.slice(0, 15).map((r) => (
                                  <div key={r.id} className="rounded-md p-2" style={styles.subpanel}>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="text-[10px] font-semibold" style={styles.badge}>{r.market}:{r.ticker}</span>
                                      <span className="text-[10px] font-semibold" style={badgeForStatus(r.status)}>
                                        {getInvestmentCandidateStatusLabel(r.status)}
                                      </span>
                                      <span className="text-[10px]" style={styles.muted}>
                                        source={r.sourceMode === "manual" ? "수동" : getInvestmentModeLabel(r.sourceMode)}
                                      </span>
                                      <span className="text-[10px]" style={styles.muted}>
                                        {new Date(r.updatedAt).toLocaleTimeString()}
                                      </span>
                                    </div>
                                    {r.thesis && (
                                      <div className="mt-1 text-[11px]" style={styles.muted}>
                                        {r.thesis}
                                      </div>
                                    )}
                                    {r.notes && (
                                      <details className="mt-2 rounded-md p-2" style={styles.card2}>
                                        <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                          {(() => {
                                            const allNotes = String(r.notes).split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
                                            const filtered = allNotes.filter((line) => matchInvestmentCandidateNoteFilter(line, investmentCandidateNoteFilter));
                                            return `메모 보기 (${filtered.length}/${allNotes.length})`;
                                          })()}
                                        </summary>
                                        {(() => {
                                          const allNotes = String(r.notes).split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
                                          const filtered = allNotes
                                            .filter((line) => matchInvestmentCandidateNoteFilter(line, investmentCandidateNoteFilter))
                                            .slice(-8);
                                          const getPrefixStyle = (prefix: string) => {
                                            if (prefix === "risk") return styles.errBadge;
                                            if (prefix === "invalid") return styles.warnBadge;
                                            if (prefix === "check") return styles.okBadge;
                                            if (prefix === "verify" || prefix === "exec") return styles.badge;
                                            return styles.badge;
                                          };
                                          return filtered.length > 0 ? (
                                            <div className="mt-2 space-y-1 text-[10px]" style={styles.muted}>
                                              {filtered.map((line, idx) => {
                                                const prefix = getInvestmentCandidateNotePrefix(line);
                                                const body = prefix ? line.replace(new RegExp(`^${escapeRegExp(prefix)}:\\s*`, "i"), "") : line;
                                                return (
                                                  <div key={`${r.id}_note_${idx}`} className="flex flex-wrap items-start gap-1">
                                                    {prefix ? (
                                                      <span className="text-[9px] font-semibold" style={getPrefixStyle(prefix)}>
                                                        {prefix}
                                                      </span>
                                                    ) : null}
                                                    <span>{body}</span>
                                                  </div>
                                                );
                                              })}
                                            </div>
                                          ) : (
                                            <div className="mt-2 text-[10px]" style={styles.muted}>
                                              현재 필터(`{investmentCandidateNoteFilter}`)에 맞는 메모가 없습니다.
                                            </div>
                                          );
                                        })()}
                                      </details>
                                    )}
                                    <details className="mt-2 rounded-md p-2" style={styles.card2}>
                                      <summary className="cursor-pointer select-none text-[10px] font-semibold" style={styles.accent}>
                                        성과 추적
                                        {(() => {
                                          const perf = getInvestmentCandidatePerfMetrics(r);
                                          return perf.hasTracking ? ` · 수익률 ${formatSignedPct(perf.returnPct)} / MDD ${formatSignedPct(perf.mddPct)}` : " · 미설정";
                                        })()}
                                      </summary>
                                      <div className="mt-2 grid gap-2 md:grid-cols-4">
                                        <label className="text-[10px]" style={styles.muted}>
                                          진입가
                                          <input
                                            className="mt-1 w-full rounded-md px-2 py-1 text-[10px] outline-none"
                                            style={styles.input}
                                            inputMode="decimal"
                                            value={typeof r.entryPrice === "number" ? String(r.entryPrice) : ""}
                                            onChange={(e) => updateInvestmentCandidatePerformanceField(r.id, "entryPrice", e.target.value)}
                                            placeholder="entry"
                                          />
                                        </label>
                                        <label className="text-[10px]" style={styles.muted}>
                                          현재가(last)
                                          <input
                                            className="mt-1 w-full rounded-md px-2 py-1 text-[10px] outline-none"
                                            style={styles.input}
                                            inputMode="decimal"
                                            value={typeof r.lastPrice === "number" ? String(r.lastPrice) : ""}
                                            onChange={(e) => updateInvestmentCandidatePerformanceField(r.id, "lastPrice", e.target.value)}
                                            placeholder="last"
                                          />
                                        </label>
                                        <label className="text-[10px]" style={styles.muted}>
                                          고점(peak)
                                          <input
                                            className="mt-1 w-full rounded-md px-2 py-1 text-[10px] outline-none"
                                            style={styles.input}
                                            inputMode="decimal"
                                            value={typeof r.peakPrice === "number" ? String(r.peakPrice) : ""}
                                            onChange={(e) => updateInvestmentCandidatePerformanceField(r.id, "peakPrice", e.target.value)}
                                            placeholder="peak"
                                          />
                                        </label>
                                        <label className="text-[10px]" style={styles.muted}>
                                          저점(trough)
                                          <input
                                            className="mt-1 w-full rounded-md px-2 py-1 text-[10px] outline-none"
                                            style={styles.input}
                                            inputMode="decimal"
                                            value={typeof r.troughPrice === "number" ? String(r.troughPrice) : ""}
                                            onChange={(e) => updateInvestmentCandidatePerformanceField(r.id, "troughPrice", e.target.value)}
                                            placeholder="trough"
                                          />
                                        </label>
                                      </div>
                                      {(() => {
                                        const perf = getInvestmentCandidatePerfMetrics(r);
                                        return (
                                          <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                                            <span className="font-semibold" style={styles.badge}>수익률 {formatSignedPct(perf.returnPct)}</span>
                                            <span className="font-semibold" style={styles.badge}>최대상승 {formatSignedPct(perf.maxGainPct)}</span>
                                            <span className="font-semibold" style={styles.badge}>관측 MDD {formatSignedPct(perf.mddPct)}</span>
                                            {r.performanceUpdatedAt ? (
                                              <span className="font-semibold" style={styles.card2}>
                                                갱신 {new Date(r.performanceUpdatedAt).toLocaleTimeString()}
                                              </span>
                                            ) : null}
                                          </div>
                                        );
                                      })()}
                                    </details>
                                    <div className="mt-2 flex flex-wrap gap-1">
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btn} disabled={busy} onClick={() => updateInvestmentCandidateStatus(r.id, "verifying")}>검증대기</button>
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btn} disabled={busy} onClick={() => updateInvestmentCandidateStatus(r.id, "verified")}>검증통과</button>
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btnPrimary} disabled={busy} onClick={() => updateInvestmentCandidateStatus(r.id, "execution_ready")}>집행후보</button>
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btn} disabled={busy} onClick={() => updateInvestmentCandidateStatus(r.id, "watch")}>관찰</button>
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btn} disabled={busy} onClick={() => updateInvestmentCandidateStatus(r.id, "rejected")}>제외</button>
                                      <button className="rounded-md px-2 py-0.5 text-[10px] font-medium" style={styles.btn} disabled={busy} onClick={() => removeInvestmentCandidate(r.id)}>삭제</button>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </details>
                          ) : (
                            <div className="mt-2 text-[11px]" style={styles.muted}>
                              아직 후보가 없습니다. 탐색 모드 실행 후 종목을 수동 등록하고 검증/집행으로 승격하세요.
                            </div>
                          )}
                        </div>
                      );
                    })()}
                    {showChatLegacyPresetPanel && (
                      <details className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                        <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                          고급 프리셋 열기 (기존 버튼)
                        </summary>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={busy || !connected} onClick={() => runPreset("오늘의 뉴스 핵심만 쉽게 정리해줘", { timeoutMs: 360000 }, "오늘 뉴스 요약")}>
                            오늘 뉴스 요약
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={busy || !connected} onClick={() => runPreset("오늘 뉴스와 연결해 KR/US 7종목, Top Pick, 대응 가이드를 보여줘", { contextMode: "news_stock", timeoutMs: 600000 }, "뉴스 기반 종목 대응 보기")}>
                            뉴스 기반 종목 대응 보기
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={busy || !connected} onClick={() => runPreset("창발적 아이디어를 주식 종목과 대응 전략으로 구체화해줘", { contextMode: "news_stock", timeoutMs: 600000 }, "종목 중심 창발 아이디어")}>
                            종목 중심 창발 아이디어
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={busy || !connected} onClick={() => runPreset("v34 상위 종목 기준으로 창발 아이디어를 구체화해줘", { contextMode: "v34_linked", timeoutMs: 600000 }, "v34 기반 창발 아이디어")}>
                            v34 기반 창발 아이디어
                          </button>
                        </div>
                      </details>
                    )}
                  </div>
                  )}
                </div>

                {showChatOpsPanel && (
                <div className="mt-3 rounded-2xl p-4" style={styles.panel}>
                  <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>운영 버튼 (v34 실행 / 상태 확인 / 지식 저장 점검)</div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btnPrimary} disabled={busy || !connected} onClick={() => runV34("am")}>
                      v34 실행하기 (오전)
                    </button>
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btnPrimary} disabled={busy || !connected} onClick={() => runV34("pm")}>
                      v34 실행하기 (오후)
                    </button>
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={busy || !connected}
                      onClick={() => {
                        void refreshV34RunLatest(false);
                        void refreshLatestResults();
                        void refreshKnowledgeAudit(true);
                      }}
                    >
                      상태/결과 새로고침
                    </button>
                  </div>
                  {(() => {
                    const summary = v34RunLatestMeta?.summary;
                    const active = summary?.active || null;
                    const latestTerminal = summary?.latest_terminal || null;
                    const latestSuccess = summary?.latest_success || null;
                    const latestFailure = summary?.latest_failure || null;
                    const latestFile = (summary?.latest_result_file || latestResults?.v34_xlsx || null) as LatestResultFile;
                    const shown = active || latestTerminal || v34Job || null;
                    const status = String(shown?.status || "unknown").toLowerCase();
                    const badgeStyle =
                      status === "completed"
                        ? styles.okBadge
                        : status === "failed"
                          ? styles.errBadge
                          : status === "running" || status === "queued"
                            ? styles.warnBadge
                            : styles.badge;
                    const statusLabel =
                      status === "completed"
                        ? "정상 완료"
                        : status === "failed"
                          ? "실패"
                          : status === "running"
                            ? "실행 중"
                            : status === "queued"
                              ? "대기열"
                              : "기록 없음";
                    const finishedAt = String(shown?.finished_at || latestTerminal?.finished_at || "");
                    const errorText = String(shown?.error || latestFailure?.error || "").trim();
                    return (
                      <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="text-[12px] font-semibold" style={styles.accent}>v34 실행 상태</div>
                          <span className="text-[10px] font-semibold" style={badgeStyle}>{statusLabel}</span>
                          {shown?.slot ? <span className="text-[10px] font-semibold" style={styles.badge}>slot {String(shown.slot).toUpperCase()}</span> : null}
                          {shown?.job_id ? <span className="text-[10px] font-semibold" style={styles.badge}>{String(shown.job_id)}</span> : null}
                        </div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>
                          {finishedAt
                            ? `마지막 종료 시각: ${new Date(finishedAt).toLocaleString()}`
                            : shown?.created_at
                              ? `마지막 요청 시각: ${new Date(String(shown.created_at)).toLocaleString()}`
                              : "아직 v34 실행 이력(job)이 없습니다. 결과 파일만 있을 수도 있습니다."}
                        </div>
                        {latestFile && typeof latestFile === "object" && (
                          <div className="mt-1 text-[11px]" style={styles.muted}>
                            최신 v34 결과 파일: {latestFile.name} {latestFile.mtime ? `(${new Date(latestFile.mtime).toLocaleString()})` : ""}
                          </div>
                        )}
                        {!shown?.job_id && latestFile && typeof latestFile === "object" && (
                          <div className="mt-2 rounded-md p-2 text-[11px]" style={{ background: "rgba(245,158,11,0.05)", border: "1px solid rgba(245,158,11,0.16)" }}>
                            실행 결과 파일은 존재하지만 현재 백엔드 메모리의 job 상태 기록은 비어 있습니다. `상태/결과 새로고침` 또는 백엔드 재시작 후 `/v34/run/latest` 복구 상태를 확인하세요.
                          </div>
                        )}
                        {errorText && (
                          <div className="mt-2 rounded-md p-2 text-[11px]" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                            <div className="font-semibold" style={{ color: "#991b1b" }}>마지막 실패 사유</div>
                            <div className="mt-1 break-all" style={styles.muted}>{errorText.slice(0, 300)}</div>
                          </div>
                        )}
                        {latestSuccess?.job_id && status !== "completed" && (
                          <div className="mt-2 text-[11px]" style={styles.muted}>
                            마지막 성공 이력: {String(latestSuccess.job_id)} {latestSuccess.finished_at ? `(${new Date(String(latestSuccess.finished_at)).toLocaleString()})` : ""}
                          </div>
                        )}
                      </div>
                    );
                  })()}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!latestResults?.v34_xlsx} onClick={() => openLatest("v34_xlsx")}>
                      v34 최신 결과 열기
                    </button>
                    <button
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={styles.btn}
                      disabled={knowledgeAuditBusy}
                      onClick={() => void refreshKnowledgeAudit(false)}
                    >
                      {knowledgeAuditBusy ? "지식 저장 점검 중..." : "지식 저장 점검 새로고침"}
                    </button>
                  </div>
                  {(() => {
                    const ka = knowledgeAudit;
                    const ks = ka?.summary;
                    const lensesCount = Number(ks?.lenses_count || 0);
                    const warningCount = Number(ks?.warning_count || 0);
                    const tone = ka?.status === "warn" || warningCount > 0
                      ? (lensesCount <= 0 ? styles.errBadge : styles.warnBadge)
                      : styles.okBadge;
                    const lensSample = Array.isArray(ka?.checks?.lenses?.sample) ? ka!.checks!.lenses!.sample! : [];
                    const warnings = Array.isArray(ks?.warnings) ? ks!.warnings! : [];
                    return (
                      <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="text-[12px] font-semibold" style={styles.accent}>여러학문 지식 저장 점검</div>
                          <span className="text-[10px] font-semibold" style={tone}>
                            {lensesCount > 0 ? `렌즈 ${lensesCount}개` : "렌즈 설정 경고"}
                          </span>
                          {typeof ks?.memory_dialogues_count === "number" && (
                            <span className="text-[10px] font-semibold" style={styles.badge}>대화기억 {Number(ks.memory_dialogues_count)}건</span>
                          )}
                          {typeof ks?.vault_v34_snapshots === "number" && (
                            <span className="text-[10px] font-semibold" style={styles.badge}>v34 스냅샷 {Number(ks.vault_v34_snapshots)}건</span>
                          )}
                        </div>
                        <div className="mt-1 text-[11px]" style={styles.muted}>
                          메모리/렌즈/Vault 저장 상태를 점검합니다. (학문 렌즈 수, 대화기억, 사실 메모, v34 스냅샷/성과 기록)
                        </div>
                        {knowledgeAuditError && (
                          <div className="mt-2 rounded-md p-2 text-[11px]" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                            <div className="font-semibold" style={{ color: "#991b1b" }}>점검 실패</div>
                            <div className="mt-1 break-all" style={styles.muted}>{knowledgeAuditError}</div>
                          </div>
                        )}
                        {!!ka && (
                          <>
                            <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]" style={styles.muted}>
                              <div>렌즈 설정: {lensesCount}개</div>
                              <div>메모리 사실: {Number(ks?.memory_facts_count || 0)}개</div>
                              <div>데이터셋 인덱스: {Number(ks?.dataset_index_count || 0)}개</div>
                              <div>최근 뉴스(48h): {Number(ks?.vault_news_48h || 0)}건</div>
                            </div>
                            {lensesCount <= 0 && (
                              <div className="mt-2 rounded-md p-2 text-[11px]" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)" }}>
                                <div className="font-semibold" style={{ color: "#991b1b" }}>중요: 학문 렌즈(prisms) 설정이 비어 있습니다</div>
                                <div className="mt-1" style={styles.muted}>
                                  현재 `backend/dna/prisms.json`의 렌즈 수가 0개로 감지됩니다. 이 상태면 스마트렌즈/통섭 분석 품질이 크게 떨어질 수 있습니다.
                                </div>
                              </div>
                            )}
                            {warningCount > 0 && (
                              <details className="mt-2 rounded-md p-2" style={styles.card2}>
                                <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                                  점검 경고 보기 ({warningCount})
                                </summary>
                                <div className="mt-2 space-y-1 text-[11px]" style={styles.muted}>
                                  {warnings.map((w, i) => <div key={`ka_warn_${i}`}>- {String(w)}</div>)}
                                </div>
                              </details>
                            )}
                            {lensSample.length > 0 && (
                              <div className="mt-2 text-[11px]" style={styles.muted}>
                                렌즈 샘플: {lensSample.map((x) => String(x?.id || x?.name || "")).filter(Boolean).join(", ")}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    );
                  })()}
                  <details className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                    <summary className="cursor-pointer select-none text-[12px] font-semibold" style={styles.accent}>
                      고급 운영/환경 열기 (추가 결과 열람, 환경 점검/설치)
                    </summary>
                    <div className="mt-2 flex flex-wrap gap-2">
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!latestResults?.deepdive_html} onClick={() => openLatest("deepdive_html")}>
                      DeepDive 최신 결과 열기
                    </button>
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!latestResults?.automl_latest} onClick={() => openLatest("automl_latest")}>
                      AutoML 최신 리포트 열기
                    </button>
                    <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!latestResults?.e2e_report} onClick={() => openLatest("e2e_report")}>
                      E2E 최신 리포트 열기
                    </button>
                    </div>
                    <div className="mt-4 border-t pt-3" style={{ borderColor: "rgba(200, 195, 185, 0.6)" }}>
                      <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>환경 관리 (초보자용)</div>
                      <div className="mt-2 flex flex-wrap gap-2">
                      <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={busy || envBusy || !connected} onClick={runEnvCheck}>
                        환경 상태 점검
                      </button>
                      <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btnPrimary} disabled={busy || envBusy || !connected} onClick={runEnvInstall}>
                        누락 패키지 설치
                      </button>
                      </div>
                      <label className="mt-2 flex items-center gap-2 text-[12px]" style={styles.muted}>
                      <input
                        type="checkbox"
                        checked={includeSystemPython}
                        onChange={(e) => setIncludeSystemPython(e.target.checked)}
                        disabled={busy || envBusy || !connected}
                      />
                      WSL 시스템 python3도 함께 설치 시도
                      </label>
                      <label className="mt-1 flex items-center gap-2 text-[12px]" style={styles.muted}>
                      <input
                        type="checkbox"
                        checked={includeAgentStack}
                        onChange={(e) => setIncludeAgentStack(e.target.checked)}
                        disabled={busy || envBusy || !connected}
                      />
                      자기진화 스택도 설치 (LangGraph/Langfuse/Ragas/Qdrant/Milvus)
                      </label>
                      <div className="mt-2 text-[12px]" style={styles.muted}>
                        상태: {envBusy ? "처리 중..." : envSummary}
                        {typeof envLastResult?.returncode === "number" ? ` · code=${envLastResult.returncode}` : ""}
                      </div>
                    </div>
                  </details>
                </div>
                )}

                {tab === "chat" && (
                  <div className="space-y-4">
                    <div className="rounded-2xl p-4" style={styles.panel}>
                      <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Pinned Context (스마트렌즈 입력/코드/메모)</div>
                      <textarea
                        className="mt-2 h-[120px] w-full resize-none rounded-xl px-3 py-2 text-[13px] outline-none focus:ring-1 focus:ring-amber-200/50"
                        style={styles.textarea}
                        value={pinned}
                        onChange={(e) => setPinned(e.target.value)}
                        placeholder="여기에 오늘의 추가 컨텍스트(업무 상황/관심 자산/보유 포지션/리스크 제한/코드 조각/관찰)를 붙여 넣으세요."
                      />
                    </div>

                    <div className="rounded-2xl p-4" style={styles.panel}>
                        <div className="flex flex-wrap items-center gap-2 text-[12px] font-semibold opacity-80" style={styles.accent}>
                          <span>실행 결과 (AI 응답)</span>
                          <span style={busy ? styles.warnBadge : styles.badge}>
                            {busy ? "실행 진행중" : "대기 중"}
                          </span>
                          {busy && <span style={styles.badge}>경과 {busyElapsedLabel}</span>}
                        </div>
                        <pre className="mt-2 whitespace-pre-wrap text-[13px]" style={styles.code}>
                          {assistantAnswer || "아직 응답이 없습니다."}
                        </pre>
                        {growthPulse.ready && (
                          <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className="text-[10px] font-semibold"
                                style={
                                  growthPulse.status === "warn"
                                    ? styles.errBadge
                                    : growthPulse.status === "growing"
                                      ? styles.okBadge
                                      : growthPulse.status === "stalled"
                                        ? styles.warnBadge
                                        : styles.badge
                                }
                              >
                                이번 턴 성장 상태: {growthPulse.statusLabel}
                              </span>
                              <span className="text-[10px] font-semibold" style={styles.badge}>
                                XP {growthPulse.xp}/100
                              </span>
                              {growthPulse.smoothingApplied && (
                                <span className="text-[10px] font-semibold" style={styles.badge} title={`원시 판정: ${growthPulse.rawStatusLabel}`}>
                                  최근 3턴 완화 적용
                                </span>
                              )}
                            </div>
                            <div className="mt-2 text-[12px]" style={styles.muted}>
                              {growthPulse.reason}
                            </div>
                            <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]" style={styles.muted}>
                              <div>Runtime +{growthPulse.runtimePoints} (지식 {growthPulse.knowledgeUpdates}, 재사용 {growthPulse.reuseCount})</div>
                              <div>Dev +{growthPulse.devPoints} (복구/수정 신호 {growthPulse.devOps})</div>
                              <div>Quality +{growthPulse.qualityPoints}</div>
                              <div>
                                Stability {growthPulse.stabilityPoints >= 0 ? "+" : ""}{growthPulse.stabilityPoints}
                                {growthPulse.degraded ? " · degraded" : " · normal"}
                                {growthPulse.retrySucceeded ? " · retry ok" : ""}
                              </div>
                              <div>
                                최근3턴 점수 변화 {typeof growthPulse.recent3Delta === "number" && Number.isFinite(growthPulse.recent3Delta)
                                  ? `${growthPulse.recent3Delta >= 0 ? "+" : ""}${growthPulse.recent3Delta.toFixed(2)}`
                                  : "데이터 부족"}
                              </div>
                            </div>
                            {growthPulse.badges.length > 0 && (
                              <div className="mt-2 flex flex-wrap gap-2">
                                {growthPulse.badges.map((b) => (
                                  <span key={`turn-${b}`} className="text-[10px] font-semibold" style={styles.badge}>
                                    {b}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                        {growthReport && (
                          <details className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                            <summary className="cursor-pointer text-[12px] font-semibold" style={styles.accent}>
                              📈 Growth Report {growthReport?.summary?.intent ? `(${String(growthReport.summary.intent)})` : ""}
                            </summary>
                            <div className="mt-3 space-y-3 text-[12px]" style={styles.muted}>
                              {growthReport?.snapshot && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-[11px] font-semibold" style={styles.badge}>
                                      {String(growthReport?.summary?.label || "Growth Report")}
                                    </span>
                                    {typeof growthReport?.summary?.evaluator_score === "number" && (
                                      <span
                                        className="text-[11px] font-semibold"
                                        style={
                                          Number(growthReport?.summary?.evaluator_delta || 0) >= 0
                                            ? styles.okBadge
                                            : styles.warnBadge
                                        }
                                      >
                                        eval {Number(growthReport.summary.evaluator_score).toFixed(2)}
                                        {typeof growthReport?.summary?.evaluator_delta === "number"
                                          ? ` (${Number(growthReport.summary.evaluator_delta) >= 0 ? "+" : ""}${Number(growthReport.summary.evaluator_delta).toFixed(2)})`
                                          : ""}
                                      </span>
                                    )}
                                  </div>
                                  <div className="mt-2 grid grid-cols-2 gap-2">
                                    <div>engine: {String(growthReport?.snapshot?.engine || "-")}</div>
                                    <div>events: {String(growthReport?.snapshot?.events ?? "-")}</div>
                                    <div>memory points: {String(growthReport?.snapshot?.memory_points ?? "-")}</div>
                                    <div>rules: {String(growthReport?.snapshot?.rules ?? "-")}</div>
                                    <div>reuse total: {String(growthReport?.snapshot?.reuse_total ?? "-")}</div>
                                    <div>
                                      eval recent20: {typeof growthReport?.snapshot?.eval_avg_recent20 === "number"
                                        ? Number(growthReport.snapshot.eval_avg_recent20).toFixed(2)
                                        : "-"}
                                      {typeof growthReport?.snapshot?.eval_delta_vs_prev20 === "number"
                                        ? ` (${Number(growthReport.snapshot.eval_delta_vs_prev20) >= 0 ? "+" : ""}${Number(growthReport.snapshot.eval_delta_vs_prev20).toFixed(2)})`
                                        : ""}
                                    </div>
                                  </div>
                                </div>
                              )}

                              {learningTrendDays.length > 0 && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="text-[11px] font-semibold" style={styles.accent}>Trend (최근 7일)</div>
                                  <div className="mt-2 space-y-1">
                                    {learningTrendDays.slice(-7).map((d: any, idx: number) => (
                                      <div key={`${String(d?.date || idx)}`} className="grid grid-cols-6 gap-2 text-[11px]">
                                        <div>{String(d?.date || "-").slice(5)}</div>
                                        <div>score {typeof d?.score_avg === "number" ? Number(d.score_avg).toFixed(2) : "-"}</div>
                                        <div>ev {String(d?.events ?? 0)}</div>
                                        <div>k+ {String(d?.knowledge_updates ?? 0)}</div>
                                        <div>reuse {String(d?.reuse ?? 0)}</div>
                                        <div>
                                          dev A/R/S {String(d?.dev_apply ?? 0)}/{String(d?.dev_recover ?? 0)}/{String(d?.dev_suggest ?? 0)}
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}

                              {growthReport?.runtime_learning && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="text-[11px] font-semibold" style={styles.accent}>Runtime Learning</div>
                                  <div className="mt-2 grid grid-cols-2 gap-2">
                                    <div>knowledge updates: +{String(growthReport.runtime_learning.knowledge_updates ?? 0)}</div>
                                    <div>reuse count: {String(growthReport.runtime_learning.reuse_count ?? 0)}</div>
                                    <div>rules added: {String(growthReport.runtime_learning.rules_added ?? 0)}</div>
                                    <div>facts added: {String(growthReport.runtime_learning.facts_added ?? 0)}</div>
                                  </div>
                                  <div className="mt-2">
                                    reused IDs: {Array.isArray(growthReport.runtime_learning.reused_memory_ids) && growthReport.runtime_learning.reused_memory_ids.length
                                      ? growthReport.runtime_learning.reused_memory_ids.join(", ")
                                      : "없음"}
                                  </div>
                                  <div className="mt-1">
                                    pinned context used: {growthReport.runtime_learning.pinned_context_used ? "YES" : "NO"}
                                  </div>
                                </div>
                              )}

                              {growthReport?.dev_learning && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="text-[11px] font-semibold" style={styles.accent}>Dev Learning</div>
                                  <div className="mt-2 grid grid-cols-2 gap-2">
                                    <div>activity: {growthReport.dev_learning.activity_detected ? String(growthReport.dev_learning.activity_type || "detected") : "none"}</div>
                                    <div>risk: {String(growthReport.dev_learning.risk_level || "-")}</div>
                                    <div>bugs fixed: {String(growthReport.dev_learning.bugs_fixed ?? 0)}</div>
                                    <div>regressions prevented: {String(growthReport.dev_learning.regressions_prevented ?? 0)}</div>
                                    <div>DevAssist apply: {String(growthReport.dev_learning.devassist_apply_count ?? 0)}</div>
                                    <div>DevAssist rollback: {String(growthReport.dev_learning.devassist_rollback_count ?? 0)}</div>
                                    <div>DevAssist recover: {String(growthReport.dev_learning.devassist_recover_count ?? 0)}</div>
                                    <div>DevAssist suggest: {String(growthReport.dev_learning.devassist_suggest_count ?? 0)}</div>
                                    <div>tests pass: {String(growthReport.dev_learning?.tests?.pass ?? 0)}</div>
                                    <div>tests fail: {String(growthReport.dev_learning?.tests?.fail ?? 0)}</div>
                                  </div>
                                  <div className="mt-2">
                                    changed modules: {Array.isArray(growthReport.dev_learning.changed_modules) && growthReport.dev_learning.changed_modules.length
                                      ? growthReport.dev_learning.changed_modules.join(", ")
                                      : "없음"}
                                  </div>
                                  {growthReport?.dev_learning?.devassist_recover_effects && (
                                    <div className="mt-2 grid grid-cols-2 gap-2">
                                      <div>recover cleaned v34: {String(growthReport.dev_learning.devassist_recover_effects.cleaned_v34_total ?? 0)}</div>
                                      <div>recover lm load ok: {String(growthReport.dev_learning.devassist_recover_effects.lm_load_ok_total ?? 0)}</div>
                                      <div>recover lm load fail: {String(growthReport.dev_learning.devassist_recover_effects.lm_load_fail_total ?? 0)}</div>
                                      <div>recover cooldown blocks: {String(growthReport.dev_learning.devassist_recover_effects.lm_load_cooldown_blocked_count ?? 0)}</div>
                                      <div>recover LM reachable YES: {String(growthReport.dev_learning.devassist_recover_effects.lmstudio_reachable_true_count ?? 0)}</div>
                                      <div>recover LM reachable NO: {String(growthReport.dev_learning.devassist_recover_effects.lmstudio_reachable_false_count ?? 0)}</div>
                                    </div>
                                  )}
                                  {growthReport?.dev_learning?.devassist_recover_effects?.action_counts && (
                                    <div className="mt-2 text-[11px]">
                                      recover actions: {Object.entries(growthReport.dev_learning.devassist_recover_effects.action_counts as Record<string, any>)
                                        .map(([k, v]) => `${k}:${v}`)
                                        .join(", ") || "없음"}
                                    </div>
                                  )}
                                  {growthReport?.dev_learning?.devassist_recover_effects?.action_outcomes && (
                                    <div className="mt-1 text-[11px]">
                                      recover action success: {Object.entries(growthReport.dev_learning.devassist_recover_effects.action_outcomes as Record<string, any>)
                                        .map(([k, v]: [string, any]) => {
                                          const runs = Number(v?.runs || 0);
                                          const success = Number(v?.success || 0);
                                          const partial = Number(v?.partial || 0);
                                          const fail = Number(v?.fail || 0);
                                          const unknown = Number(v?.unknown || 0);
                                          const denom = Math.max(1, runs);
                                          const rate = `${Math.round((success / denom) * 100)}%`;
                                          return `${k}:${rate} (${success}/${runs}, p${partial}, f${fail}, u${unknown})`;
                                        })
                                        .slice(0, 5)
                                        .join(" | ") || "없음"}
                                    </div>
                                  )}
                                  {growthReport?.dev_learning?.devassist_recover_effects?.subaction_counts && (
                                    <div className="mt-1 text-[11px]">
                                      recover subactions: {Object.entries(growthReport.dev_learning.devassist_recover_effects.subaction_counts as Record<string, any>)
                                        .slice(0, 6)
                                        .map(([k, v]) => `${k}:${v}`)
                                        .join(", ") || "없음"}
                                    </div>
                                  )}
                                  {Array.isArray(growthReport.dev_learning.recent_events) && growthReport.dev_learning.recent_events.length > 0 && (
                                    <div className="mt-2 space-y-1">
                                      {growthReport.dev_learning.recent_events.slice(-3).map((ev: any, idx: number) => (
                                        <div key={idx} className="text-[11px]">
                                          {String(ev?.ts || "-")} · {String(ev?.event_type || "-")}
                                        </div>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              )}

                              {growthReport?.quality && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="text-[11px] font-semibold" style={styles.accent}>Quality / Guards</div>
                                  <div className="mt-2 grid grid-cols-2 gap-2">
                                    <div>evaluator: {typeof growthReport.quality.evaluator_score === "number" ? Number(growthReport.quality.evaluator_score).toFixed(2) : "-"}</div>
                                    <div>
                                      delta: {typeof growthReport.quality.evaluator_delta === "number"
                                        ? `${Number(growthReport.quality.evaluator_delta) >= 0 ? "+" : ""}${Number(growthReport.quality.evaluator_delta).toFixed(2)}`
                                        : "-"}
                                    </div>
                                    <div>guard pass: {String(growthReport.quality.guard_pass ?? "-")}</div>
                                    <div>guard fail: {String(growthReport.quality.guard_fail ?? "-")}</div>
                                  </div>
                                  <div className="mt-2">
                                    uncertainty: {String(growthReport?.quality?.uncertainty?.level || "-")}
                                    {Array.isArray(growthReport?.quality?.uncertainty?.reasons) && growthReport.quality.uncertainty.reasons.length
                                      ? ` (${growthReport.quality.uncertainty.reasons.join(", ")})`
                                      : ""}
                                  </div>
                                </div>
                              )}

                              {growthReport?.storage && (
                                <div className="rounded-lg p-3" style={styles.card2}>
                                  <div className="text-[11px] font-semibold" style={styles.accent}>Storage Impact (로컬 PC)</div>
                                  <div className="mt-2 grid grid-cols-2 gap-2">
                                    <div>event: +{formatBytes(growthReport.storage.event_size_bytes)}</div>
                                    <div>events: {String(growthReport.storage.event_count ?? "-")}</div>
                                    <div>total: {formatBytes(growthReport.storage.total_bytes)}</div>
                                    <div>budget: {formatBytes(growthReport.storage.budget_bytes)}</div>
                                    <div>warm days: {String(growthReport.storage.warm_days ?? 0)}</div>
                                    <div>archive: {formatBytes(growthReport.storage.archive_bytes)}</div>
                                  </div>
                                  <div className="mt-2">
                                    usage: {typeof growthReport.storage.usage_ratio === "number"
                                      ? `${(Number(growthReport.storage.usage_ratio) * 100).toFixed(1)}%`
                                      : "-"}
                                  </div>
                                  <div className="mt-1">
                                    retention: detailed {String(growthReport?.storage?.retention?.detailed_days ?? "-")}d / summary {String(growthReport?.storage?.retention?.summary_days ?? "-")}d
                                  </div>
                                  {growthReport?.storage?.compaction?.compacted && (
                                    <div className="mt-1">
                                      compaction: YES · archived {String(growthReport.storage.compaction.archived_rows ?? 0)} rows ({formatBytes(growthReport.storage.compaction.archived_bytes)})
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          </details>
                        )}
                    </div>

                    {Array.isArray(ideas) && ideas.length > 0 && (
                      <div className="rounded-2xl p-4" style={styles.panel}>
                        <div className="flex items-center justify-between gap-2">
                          <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>
                            바로 보기: 종목/대응 아이디어 ({ideas.length}개)
                          </div>
                          {showAdvanced && (
                            <button className="rounded-xl px-3 py-1 text-[12px] font-medium" style={styles.btn} onClick={() => setTab("ideas")}>
                              상세 탭 열기
                            </button>
                          )}
                        </div>
                        <div className="mt-2 space-y-2">
                          {ideas.slice(0, 3).map((idea: any, idx: number) => {
                            const mapping = Array.isArray(idea?.asset_mapping) ? idea.asset_mapping : [];
                            return (
                              <div key={idx} className="rounded-xl p-3" style={styles.subpanel}>
                                <div className="text-[13px] font-semibold" style={styles.title}>
                                  {idea?.title || `아이디어 ${idx + 1}`}
                                </div>
                                <div className="mt-1 text-[12px]" style={styles.muted}>
                                  {idea?.thesis || "-"}
                                </div>
                                <div className="mt-2 text-[12px]" style={styles.muted}>
                                  {mapping.length > 0
                                    ? mapping
                                        .slice(0, 2)
                                        .map((m: any) => `${m?.asset_class || "-"}: ${m?.instrument || "-"}`)
                                        .join(" / ")
                                    : "자산 매핑 정보 없음"}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {showAdvanced && tab === "ideas" && (
                  <div className="space-y-4">
                    {ideas?.length ? (
                      ideas.map((idea: any) => (
                        <div key={idea.id} className="rounded-2xl p-4" style={styles.panel}>
                          <div className="flex items-center justify-between">
                            <div className="text-[16px] font-semibold" style={styles.title}>
                              {idea.id}. {idea.title}
                            </div>
                            <div className="text-[12px] opacity-70" style={styles.muted}>
                              Lenses: {Array.isArray(idea.lens_combo) ? idea.lens_combo.join(" + ") : "-"}
                            </div>
                          </div>

                          <div className="mt-2 text-[13px] leading-relaxed" style={styles.muted}>
                            <span className="font-semibold" style={styles.accent}>Thesis:</span> {idea.thesis}
                          </div>

                          <div className="mt-3 grid grid-cols-2 gap-3">
                            <div className="rounded-xl p-3" style={styles.subpanel}>
                              <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Economic Channels</div>
                              <div className="mt-2 text-[13px]" style={styles.muted}>
                                {Array.isArray(idea.economic_channels) ? idea.economic_channels.join(", ") : "-"}
                              </div>
                            </div>
                            <div className="rounded-xl p-3" style={styles.subpanel}>
                              <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Clusters Used</div>
                              <div className="mt-2 text-[13px]" style={styles.muted}>
                                {Array.isArray(idea.news_cluster_ids) ? idea.news_cluster_ids.join(", ") : "-"}
                              </div>
                            </div>
                          </div>

                          <div className="mt-3 rounded-xl p-3" style={styles.subpanel}>
                            <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Asset Mapping (구체 자산/종목)</div>
                            <div className="mt-2 space-y-3">
                              {(idea.asset_mapping || []).map((m: any, idx: number) => (
                                <div key={idx} className="rounded-xl p-3" style={styles.card2}>
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-[12px] font-semibold" style={styles.badge}>{m.asset_class}</span>
                                    <span className="text-[13px] font-semibold" style={styles.title}>{m.instrument}</span>
                                    <span className="text-[12px] opacity-70" style={styles.muted}>
                                      {m.direction} · {m.timeframe}
                                    </span>
                                  </div>
                                  <div className="mt-2 text-[13px]" style={styles.muted}>
                                    <div><b>Triggers</b>: {Array.isArray(m.entry_triggers) ? m.entry_triggers.join(" | ") : "-"}</div>
                                    <div className="mt-1"><b>Invalidators</b>: {Array.isArray(m.invalidators) ? m.invalidators.join(" | ") : "-"}</div>
                                    <div className="mt-2"><b>Execution</b>: {m.execution || "-"}</div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>

                          <div className="mt-3 grid grid-cols-2 gap-3">
                            <div className="rounded-xl p-3" style={styles.subpanel}>
                              <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Past Anchor (과거 패턴)</div>
                              <div className="mt-2 text-[13px] leading-relaxed" style={styles.muted}>{idea.past_anchor}</div>
                            </div>
                            <div className="rounded-xl p-3" style={styles.subpanel}>
                              <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Tests (검증 체크)</div>
                              <div className="mt-2 text-[13px] leading-relaxed" style={styles.muted}>
                                {Array.isArray(idea.tests) ? idea.tests.map((t: string, i: number) => <div key={i}>- {t}</div>) : "-"}
                              </div>
                            </div>
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-2xl p-4" style={styles.panel}>
                        <div className="text-[13px]" style={styles.muted}>아직 창발 아이디어 결과가 없습니다. 창발 요청 문장을 입력해 실행하세요.</div>
                      </div>
                    )}
                  </div>
                )}

                {showAdvanced && tab === "clusters" && (
                  <div className="space-y-4">
                    {clusters?.length ? (
                      clusters.map((c: any) => (
                        <div key={c.id} className="rounded-2xl p-4" style={styles.panel}>
                          <div className="flex items-center justify-between">
                            <div className="text-[15px] font-semibold" style={styles.title}>{c.id}. {c.topic}</div>
                            <div className="text-[12px] opacity-70" style={styles.muted}>
                              {Array.isArray(c.economic_channels) ? c.economic_channels.join(", ") : ""}
                            </div>
                          </div>
                          <div className="mt-2 space-y-2 text-[13px]" style={styles.muted}>
                            {(c.facts || []).map((f: any, i: number) => (
                              <div key={i} className="rounded-xl p-3" style={styles.subpanel}>
                                <div><b>Claim</b>: {f.claim}</div>
                                <div className="mt-1 opacity-80">
                                  <b>Source</b>: {f.source_title} {f.url ? <a className="underline" href={f.url} target="_blank">링크</a> : ""}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-2xl p-4" style={styles.panel}>
                        <div className="text-[13px]" style={styles.muted}>클러스터가 없습니다.</div>
                      </div>
                    )}
                  </div>
                )}

                {showAdvanced && tab === "audit" && (
                  <div className="rounded-2xl p-4" style={styles.panel}>
                    <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Auditor 결과 (요약 금지 / PASS·FAIL 전용)</div>
                    <pre className="mt-3 whitespace-pre-wrap text-[12px]" style={styles.code}>
                      {audit ? JSON.stringify(audit, null, 2) : "없음"}
                    </pre>
                  </div>
                )}

                {showAdvanced && tab === "logs" && (
                  <div className="rounded-2xl p-4" style={styles.panel}>
                    <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Logs</div>
                    <div className="mt-3 space-y-2">
                      {logs.map((l, i) => (
                        <div key={i} className="rounded-xl px-3 py-2 text-[12px]" style={styles.subpanel}>
                          {l}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {showAdvanced && tab === "settings" && (
                  <div className="rounded-2xl p-4" style={styles.panel}>
                    <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>설정</div>
                    <div className="mt-3 text-[13px]" style={styles.muted}>
                      <div><b>NEXT_PUBLIC_API_BASE</b>: {DEFAULT_API_BASE}</div>
                      <div className="mt-2"><b>현재 API Base</b>: {apiBase}</div>
                      <div className="mt-2">
                        백엔드가 8000이 아니라면 여기 값을 바꾸면 된다.
                        (그리고 백엔드에 /api/health, /api/status가 살아있어야 함)
                      </div>
                      <div className="mt-4 rounded-xl p-3" style={styles.warn}>
                        ⚠️ 투자 출력은 “시나리오/트리거/무효화” 기반의 의사결정 보조이며, 손실 가능성이 있습니다.
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Inspector */}
            <div className="col-span-4 rounded-2xl p-5 shadow-sm" style={styles.card}>
              <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>INSPECTOR</div>

              <div className="mt-3 rounded-2xl p-4" style={styles.panel}>
                <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Backend / Models</div>
                <div className="mt-2 text-[13px]" style={styles.muted}>
                  {status ? (
                    <>
                      <div><b>API</b>: OK</div>
                      <div><b>LM</b>: {status.maestro?.lmstudio_base || "Unknown"}</div>
                      <div className="mt-2"><b>Learner</b>: {status.maestro?.models?.learner || "-"}</div>
                      <div><b>Builder</b>: {status.maestro?.models?.builder || "-"}</div>
                      <div><b>Auditor</b>: {status.maestro?.models?.auditor || "-"}</div>
                      <div><b>Vision</b>: {status.maestro?.models?.vision || "-"}</div>
                    </>
                  ) : (
                    <div>연결 전</div>
                  )}
                </div>
              </div>

              {showInspectorQuickActions && (
                <div className="mt-4 rounded-2xl p-4" style={styles.panel}>
                  <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Quick Actions</div>
                  <div className="mt-3 flex flex-col gap-2">
                    <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => runPreset("오늘의 뉴스 핵심만 쉽게 정리해줘", { timeoutMs: 360000 })} disabled={busy || !connected}>
                      오늘 뉴스 요약 실행
                    </button>
                    <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => runPreset("오늘 뉴스와 연결해 KR/US 7종목, Top Pick, 대응 가이드를 보여줘", { contextMode: "news_stock", timeoutMs: 600000 }, "뉴스 기반 종목 대응 보기 실행")} disabled={busy || !connected}>
                      뉴스 기반 종목 대응 보기 실행
                    </button>
                    <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => openLatest("v34_xlsx")} disabled={!latestResults?.v34_xlsx}>
                      최신 v34 열기
                    </button>
                    <details className="rounded-xl p-2" style={styles.subpanel}>
                      <summary className="cursor-pointer select-none text-[12px] font-semibold" style={styles.accent}>
                        고급 운영/환경
                      </summary>
                      <div className="mt-2 flex flex-col gap-2">
                        <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={() => setRun(null)} disabled={!run}>
                          대화 결과 초기화
                        </button>
                        <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btn} onClick={runEnvCheck} disabled={busy || envBusy || !connected}>
                          환경 상태 점검
                        </button>
                        <button className="rounded-xl px-3 py-2 text-[13px] font-medium transition-colors hover:bg-black/5" style={styles.btnPrimary} onClick={runEnvInstall} disabled={busy || envBusy || !connected}>
                          누락 패키지 설치
                        </button>
                        <div className="text-[11px] px-1" style={styles.muted}>
                          시스템 python3 포함 설치: {includeSystemPython ? "ON" : "OFF"}
                        </div>
                        <div className="text-[11px] px-1" style={styles.muted}>
                          자기진화 스택 설치: {includeAgentStack ? "ON" : "OFF"}
                        </div>
                      </div>
                    </details>
                  </div>
                </div>
              )}

              <div
                ref={devAssistPanelRef}
                className="mt-4 rounded-2xl p-4"
                style={
                  devAssistPanelCue
                    ? {
                        ...styles.panel,
                        border: "1px solid rgba(245, 158, 11, 0.30)",
                        boxShadow: "0 0 0 2px rgba(245,158,11,0.08), 0 8px 20px rgba(146,64,14,0.06)",
                      }
                    : styles.panel
                }
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>
                    Dev Assist (L1-L4) {devAssistBusy ? "(처리 중)" : ""}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {devAssistPanelCue && (
                      <span className="text-[10px] font-semibold" style={styles.warnBadge}>
                        {devAssistPanelCue}
                      </span>
                    )}
                    <div className="text-[11px]" style={styles.muted}>
                      L1/L2 active · L3 limited apply
                    </div>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <span className="text-[10px] font-semibold" style={styles.badge}>
                    진단 {devAssistFindings.length}건
                  </span>
                  <span className="text-[10px] font-semibold" style={devAssistProposals.length > 0 ? styles.okBadge : styles.badge}>
                    L3 제안 {devAssistProposals.length}건
                  </span>
                  <span className="text-[10px] font-semibold" style={devAssistApplyTx?.validation?.ok === true ? styles.okBadge : devAssistApplyTx ? styles.errBadge : styles.badge}>
                    자동 수정 적용 {devAssistApplyTx ? (devAssistApplyTx?.validation?.ok ? "PASS" : "FAIL") : "대기"}
                  </span>
                </div>

                {devAssistLevels ? (
                  <details className="mt-2 rounded-lg p-2" style={styles.subpanel}>
                    <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                      L1-L4 상태 상세 보기
                    </summary>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                      {(["L1", "L2", "L3", "L4"] as const).map((k) => {
                        const row = (devAssistLevels as any)?.[k] || {};
                        const statusText = String(row?.status || "-");
                        const isOn = statusText === "on";
                        const isPartial = statusText === "partial" || statusText === "proposal_only";
                        return (
                          <div
                            key={k}
                            className="rounded-lg px-2 py-2"
                            style={
                              isOn
                                ? { background: "rgba(16, 185, 129, 0.10)", border: "1px solid rgba(16,185,129,0.28)" }
                                : isPartial
                                  ? { background: "rgba(245, 158, 11, 0.10)", border: "1px solid rgba(245,158,11,0.24)" }
                                  : { background: "rgba(107,114,128,0.08)", border: "1px solid rgba(107,114,128,0.18)" }
                            }
                          >
                            <div className="font-semibold">{k} · {row?.name || "-"}</div>
                            <div className="opacity-80 mt-1">status: {statusText}</div>
                          </div>
                        );
                      })}
                    </div>
                  </details>
                ) : (
                  <div className="mt-2 text-[12px]" style={styles.muted}>진단 전</div>
                )}

                <div className="mt-3 space-y-2">
                  <div className="rounded-xl px-3 py-2 text-[11px]" style={styles.card2}>
                    <div className="font-semibold" style={styles.accent}>빠른 사용 순서</div>
                    <div className="mt-1" style={styles.muted}>
                      {directCodexMode
                        ? "1) 오류 확인 시작(자동) → 2) 오류 원문 복사 → 3) Codex 창에 붙여넣기"
                        : "1) 상태 점검 새로고침 → 2) 수정 제안 다시 만들기 → 3) 오류 원문 복사 후 Codex 창에 붙여넣기"}
                    </div>
                  </div>
                  <button className="w-full rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!connected || devAssistBusy} onClick={() => refreshDevAssist(false)}>
                    상태 점검 새로고침
                  </button>
                  {!directCodexMode && (
                    <>
                      <button className="w-full rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btnPrimary} disabled={!connected || devAssistSuggestBusy} onClick={runDevAssistSuggest}>
                        수정 제안 다시 만들기
                      </button>
                      <details className="rounded-lg p-2" style={styles.subpanel}>
                        <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                          고급 복구 도구 (필요할 때만)
                        </summary>
                        <div className="mt-2 grid gap-2 md:grid-cols-2">
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!connected || devAssistBusy} onClick={() => runDevAssistRecover("probe_lmstudio", false)}>
                            LM 연결 확인
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!connected || devAssistBusy} onClick={() => runDevAssistRecover("load_lmstudio_models", false)}>
                            모델 다시 로드
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium md:col-span-2" style={styles.btn} disabled={!connected || devAssistBusy} onClick={() => runDevAssistRecover("auto_safe", false)}>
                            안전 복구 실행 (멈춘 v34 정리)
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!connected || devAssistApplyBusy} onClick={runDevAssistRollbackLast}>
                            마지막 코드 변경 되돌리기
                          </button>
                          <button className="rounded-xl px-3 py-2 text-[12px] font-medium" style={styles.btn} disabled={!connected || devAssistBusy} onClick={() => refreshDevAssistHistory(false)}>
                            복구 이력 새로고침
                          </button>
                        </div>
                        <div className="mt-2 text-[10px]" style={styles.muted}>
                          고급 지원 패킷은 오류 자동 확인 카드의 구조화 오류 원문을 기준으로 연결할 수 있습니다.
                        </div>
                      </details>
                    </>
                  )}
                </div>

                <details className="mt-4 rounded-lg p-3" style={styles.subpanel}>
                  <summary className="cursor-pointer select-none text-[11px] font-semibold" style={styles.accent}>
                    고급 상세 보기 (Ops / 진단 / L3 제안 / 이력)
                  </summary>
                  <div className="mt-2">
                <div className="rounded-lg p-3" style={styles.subpanel}>
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[11px] font-semibold" style={styles.accent}>
                      Ops Monitor (최근 7일) {opsMetricsBusy ? "(새로고침 중)" : ""}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        className="rounded-lg px-2 py-1 text-[10px] font-medium"
                        style={styles.btn}
                        disabled={!connected || opsMetricsBusy}
                        onClick={() => window.open(`${apiBase}/api/ops/metrics/latest`, "_blank")}
                      >
                        원본 지표(JSON) 열기
                      </button>
                      <button
                        className="rounded-lg px-2 py-1 text-[10px] font-medium"
                        style={styles.btn}
                        disabled={!connected || opsMetricsBusy}
                        onClick={() => refreshOpsMetrics(false)}
                      >
                        운영 지표 새로고침
                      </button>
                    </div>
                  </div>
                  {opsMonitorMetrics ? (
                    <div className="mt-2 space-y-2 text-[11px]">
                      <div className="text-[10px]" style={styles.muted}>
                        fetched: {opsMetricsFetchedAt || "-"} · generated: {String(opsMonitorMetrics?.generated_at || "-")}
                      </div>
                      {opsHealthBadges.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {opsHealthBadges.map((b, i) => (
                            <span
                              key={`${b.kind}_${i}`}
                              className="text-[10px]"
                              style={b.kind === "err" ? styles.errBadge : b.kind === "warn" ? styles.warnBadge : styles.okBadge}
                            >
                              {b.text}
                            </span>
                          ))}
                        </div>
                      )}
                      {opsRecommendedActions.length > 0 && (
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div className="text-[10px] font-semibold mb-1" style={styles.accent}>권장 대응</div>
                          <div className="space-y-2">
                            {opsRecommendedActions.map((a) => (
                              <div key={a.id} className="flex items-center justify-between gap-2">
                                <div className="min-w-0">
                                  <div className="text-[10px] font-semibold" style={styles.title}>{a.label}</div>
                                  <div className="text-[10px] truncate" style={styles.muted}>{a.description}</div>
                                </div>
                                {a.id === "devassist_diag" && (
                                  <button
                                    className="shrink-0 rounded-lg px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={!connected || devAssistBusy}
                                    onClick={() => refreshDevAssist(false)}
                                  >
                                    실행
                                  </button>
                                )}
                                {a.id === "lm_probe" && (
                                  <button
                                    className="shrink-0 rounded-lg px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={!connected || devAssistBusy}
                                    onClick={() => runDevAssistRecover("probe_lmstudio", false)}
                                  >
                                    실행
                                  </button>
                                )}
                                {a.id === "lm_load" && (
                                  <button
                                    className="shrink-0 rounded-lg px-2 py-1 text-[10px] font-medium"
                                    style={styles.btn}
                                    disabled={!connected || devAssistBusy}
                                    onClick={() => runDevAssistRecover("load_lmstudio_models", false)}
                                  >
                                    실행
                                  </button>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      <div className="grid grid-cols-2 gap-2">
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div style={styles.muted}>Emergence runs</div>
                          <div className="font-semibold" style={styles.title}>{Number(opsEmergenceMetrics?.runs || 0)}</div>
                          <div className="mt-1" style={styles.muted}>
                            fail {Math.round(Number(opsEmergenceMetrics?.fail_rate || 0) * 100)}% · timeout {Math.round(Number(opsEmergenceMetrics?.timeout_rate || 0) * 100)}%
                          </div>
                        </div>
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div style={styles.muted}>V34 runs</div>
                          <div className="font-semibold" style={styles.title}>{Number(opsV34Metrics?.runs || 0)}</div>
                          <div className="mt-1" style={styles.muted}>
                            fail {Math.round(Number(opsV34Metrics?.fail_rate || 0) * 100)}% · inflight {Number(opsV34Metrics?.inflight || 0)}
                          </div>
                        </div>
                      </div>
                      {opsP95Pairs.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {opsP95Pairs.map(([k, v]) => (
                            <span
                              key={k}
                              className="text-[10px]"
                              style={opsBottleneckP95?.key === k ? styles.warnBadge : styles.badge}
                            >
                              p95 {k} {v}ms{opsBottleneckP95?.key === k ? " · bottleneck" : ""}
                            </span>
                          ))}
                        </div>
                      )}
                      {opsLlmP95Pairs.length > 0 && (
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div className="text-[10px] font-semibold mb-1" style={styles.accent}>LLM p95 (top)</div>
                          <div className="flex flex-wrap gap-1">
                            {opsLlmP95Pairs.map(([k, v]) => (
                              <span key={`llm_${k}`} className="text-[10px]" style={styles.badge}>
                                {k} {v}ms
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                      <div className="flex flex-wrap gap-1">
                        <span className="text-[10px]" style={styles.badge}>audit skip {Math.round(Number(opsEmergenceMetrics?.audit_skipped_rate || 0) * 100)}%</span>
                        <span className="text-[10px]" style={styles.badge}>DQG warn {Number(opsEmergenceMetrics?.dqg_warning_total || 0)}</span>
                        <span className="text-[10px]" style={styles.badge}>DQG err {Number(opsEmergenceMetrics?.dqg_error_total || 0)}</span>
                        {Number(opsMonitorMetrics?.events_total_recent || 0) > 0 && (
                          <span className="text-[10px]" style={styles.badge}>events {Number(opsMonitorMetrics?.events_total_recent || 0)}</span>
                        )}
                      </div>
                      {opsEmergenceMetrics?.news_count_stats && (
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div className="text-[10px] font-semibold mb-1" style={styles.accent}>News Count Drift</div>
                          <div style={styles.muted}>
                            avg {String(opsEmergenceMetrics.news_count_stats?.avg ?? "-")} · min {String(opsEmergenceMetrics.news_count_stats?.min ?? "-")} · max {String(opsEmergenceMetrics.news_count_stats?.max ?? "-")}
                            {" "}· span {String(opsEmergenceMetrics.news_count_stats?.drift_span ?? "-")}
                          </div>
                        </div>
                      )}
                      {(opsContextModeTop.length > 0 || opsStrategyTop.length > 0) && (
                        <div className="grid grid-cols-1 gap-2">
                          {opsContextModeTop.length > 0 && (
                            <div className="rounded-lg p-2" style={styles.panel}>
                              <div className="text-[10px] font-semibold mb-1" style={styles.accent}>Context Modes</div>
                              <div className="flex flex-wrap gap-1">
                                {opsContextModeTop.map((s) => (
                                  <span key={s} className="text-[10px]" style={styles.badge}>{s}</span>
                                ))}
                              </div>
                            </div>
                          )}
                          {opsStrategyTop.length > 0 && (
                            <div className="rounded-lg p-2" style={styles.panel}>
                              <div className="text-[10px] font-semibold mb-1" style={styles.accent}>Map Strategies</div>
                              <div className="flex flex-wrap gap-1">
                                {opsStrategyTop.map((s) => (
                                  <span key={s} className="text-[10px]" style={styles.badge}>{s}</span>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                      {opsLatestEmergence && (
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div className="flex items-center justify-between gap-2">
                            <div className="text-[10px] font-semibold" style={styles.accent}>Latest Emergence Run</div>
                            <span
                              className="text-[10px]"
                              style={opsLatestEmergence?.ok ? styles.okBadge : styles.errBadge}
                            >
                              {opsLatestEmergence?.ok ? "OK" : "FAIL"}
                            </span>
                          </div>
                          {opsLatestEmergenceSummaryBadges.length > 0 && (
                            <div className="mt-2 flex flex-wrap gap-1">
                              {opsLatestEmergenceSummaryBadges.map((s) => (
                                <span key={s} className="text-[10px]" style={styles.badge}>{s}</span>
                              ))}
                            </div>
                          )}
                          {opsLatestEmergenceStage && (
                            <div className="mt-2 text-[10px]" style={styles.muted}>
                              total {String(opsLatestEmergenceStage?.total ?? "-")}ms · map {String(opsLatestEmergenceStage?.map_reduce ?? "-")}ms · reasoner {String(opsLatestEmergenceStage?.reasoner ?? "-")}ms
                            </div>
                          )}
                          {String(opsLatestEmergence?.error || "").trim() && (
                            <div className="mt-2 rounded-md px-2 py-1 text-[10px]" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)", color: "#991b1b" }}>
                              {String(opsLatestEmergence.error).slice(0, 180)}
                            </div>
                          )}
                          {opsLatestEvent?.ts && (
                            <div className="mt-1 text-[10px]" style={styles.muted}>
                              latest event: {String(opsLatestEvent.ts)}
                            </div>
                          )}
                        </div>
                      )}
                      {opsLatestV34Job && (
                        <div className="rounded-lg p-2" style={styles.panel}>
                          <div className="flex items-center justify-between gap-2">
                            <div className="text-[10px] font-semibold" style={styles.accent}>Latest V34 Job</div>
                            <span
                              className="text-[10px]"
                              style={
                                String(opsLatestV34Job?.status || "").toLowerCase() === "completed"
                                  ? styles.okBadge
                                  : String(opsLatestV34Job?.status || "").toLowerCase() === "failed"
                                    ? styles.errBadge
                                    : styles.warnBadge
                              }
                            >
                              {String(opsLatestV34Job?.status || "-")}
                            </span>
                          </div>
                          <div className="mt-1 text-[10px]" style={styles.muted}>
                            slot {String(opsLatestV34Job?.slot || "-")} · created {String(opsLatestV34Job?.created_at || "-")}
                          </div>
                          {opsLatestV34Job?.finished_at && (
                            <div className="text-[10px]" style={styles.muted}>
                              finished {String(opsLatestV34Job.finished_at)}
                            </div>
                          )}
                          {String(opsLatestV34Job?.error || "").trim() && (
                            <div className="mt-2 rounded-md px-2 py-1 text-[10px]" style={{ background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.14)", color: "#991b1b" }}>
                              {String(opsLatestV34Job.error).slice(0, 160)}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="mt-2 text-[11px]" style={styles.muted}>아직 Ops Metrics를 불러오지 않았습니다.</div>
                  )}
                </div>

                {devAssistFindings.length > 0 && (
                  <div className="mt-3">
                    <div className="text-[11px] mb-1" style={styles.muted}>최근 진단 결과</div>
                    <div className="space-y-1">
                      {devAssistFindings.slice(0, 5).map((f, i) => (
                        <div key={i} className="rounded-lg px-2 py-2 text-[11px]" style={styles.subpanel}>
                          <span className="font-semibold">[{String(f?.severity || "info").toUpperCase()}]</span> {f?.message || "-"}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {devAssist?.lmstudio_probe && (
                  <div className="mt-3 rounded-lg p-2" style={styles.code}>
                    <div className="text-[11px] font-semibold">L2 LM Studio Probe</div>
                    <div className="mt-1 text-[11px]">reachable: {devAssist.lmstudio_probe?.reachable ? "YES" : "NO"}</div>
                    <div className="text-[11px]">match rate: {Math.round(Number(devAssist.lmstudio_probe?.configured_match_rate || 0) * 100)}%</div>
                    <div className="text-[11px]">loaded: {Array.isArray(devAssist.lmstudio_probe?.loaded_models) ? devAssist.lmstudio_probe.loaded_models.length : 0}</div>
                    {Array.isArray(devAssist.lmstudio_probe?.missing_configured) && devAssist.lmstudio_probe.missing_configured.length > 0 && (
                      <div className="mt-1 text-[10px] opacity-90">
                        missing configured: {devAssist.lmstudio_probe.missing_configured.slice(0, 3).join(", ")}
                      </div>
                    )}
                  </div>
                )}

                {devAssistRecoverResult && (
                  <div className="mt-3 rounded-lg p-2" style={styles.code}>
                    <div className="text-[11px] font-semibold">L2 Last Recovery</div>
                    <div className="mt-1 text-[11px]">action: {String(devAssistRecoverResult.action || "-")}</div>
                    <div className="text-[11px]">dry_run: {devAssistRecoverResult.dry_run ? "YES" : "NO"}</div>
                    <div className="text-[11px]">steps: {devAssistRecoverActions.length}</div>
                    {devAssistRecoverActions.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {devAssistRecoverActions.slice(0, 6).map((row: any, i: number) => {
                          const act = String(row?.action || "-");
                          const res = row?.result || {};
                          let summary = "";
                          if (act === "cleanup_stale_v34") {
                            summary = `cleaned=${Number(res?.count || 0)} stale_minutes=${Number(res?.stale_minutes || 0)}`;
                          } else if (act.includes("probe_lmstudio")) {
                            summary = `reachable=${res?.reachable ? "YES" : "NO"} loaded=${Array.isArray(res?.loaded_models) ? res.loaded_models.length : 0} match=${Math.round(Number(res?.configured_match_rate || 0) * 100)}%`;
                          } else if (act === "launch_lmstudio_soft") {
                            summary = `attempted=${res?.attempted ? "YES" : "NO"} ok=${res?.ok ? "YES" : "NO"} ${String(res?.message || "")}`.trim();
                          } else if (act === "load_lmstudio_models") {
                            summary = res?.cooldown_blocked
                              ? `COOLDOWN ${Number(res?.cooldown_remaining_sec || 0)}s / targets=${Array.isArray(res?.targets) ? res.targets.length : 0}`
                              : `targets=${Array.isArray(res?.targets) ? res.targets.length : 0} ok=${Number(res?.load_ok_count || 0)} fail=${Number(res?.load_fail_count || 0)}`;
                          } else {
                            summary = Object.keys(res || {}).slice(0, 4).join(", ");
                          }
                          return (
                            <div key={i} className="rounded px-2 py-1 text-[10px]" style={styles.subpanel}>
                              <div className="font-semibold">{act}</div>
                              <div className="opacity-80 mt-0.5">{summary || "-"}</div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {!!devAssist?.error_class_counts && Object.keys(devAssist.error_class_counts).length > 0 && (
                  <div className="mt-3 rounded-lg p-2" style={styles.code}>
                    <div className="text-[11px] mb-1">error class counts</div>
                    <div className="space-y-1">
                      {Object.entries(devAssist.error_class_counts).map(([k, v]) => (
                        <div key={k} className="flex items-center justify-between text-[11px]">
                          <span>{k}</span>
                          <span className="font-semibold">{Number(v)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {showLegacyDevAssistPanels && devAssistProposals.length > 0 && (
                  <div className="mt-3" ref={devAssistProposalsRef}>
                    <div className="text-[11px] mb-1" style={styles.muted}>L3 제안형 패치 (승인형 적용 · MVP는 일부만 허용)</div>
                    <div className="space-y-2">
                      {devAssistProposals.slice(0, 4).map((p: any, idx: number) => {
                        const pidOuter = String(p?.proposal_id || "");
                        const isCuedCard = !!pidOuter && devAssistProposalCueId === pidOuter;
                        return (
                        <div
                          key={p?.id || idx}
                          ref={(el) => {
                            if (!pidOuter) return;
                            devAssistProposalCardRefs.current[pidOuter] = el;
                          }}
                          className="rounded-lg p-2"
                          style={
                            isCuedCard
                              ? {
                                  ...styles.subpanel,
                                  border: "1px solid rgba(245, 158, 11, 0.34)",
                                  boxShadow: "0 0 0 2px rgba(245,158,11,0.10), 0 8px 20px rgba(146,64,14,0.07)",
                                  background: "linear-gradient(180deg, rgba(245,158,11,0.05), rgba(255,255,255,0.72))",
                                }
                              : styles.subpanel
                          }
                        >
                          {(() => {
                            const pid = pidOuter;
                            const cardPreview = pid ? devAssistPreviewMap[pid] : null;
                            const previewBlocked = !!cardPreview && !cardPreview?.preview?.allowed;
                            const proposalMeaningText = p?.why
                              ? String(p.why)
                              : `이 제안은 ${String(p?.title || "설정/코드 변경")} 관련 문제를 줄이기 위한 수정안입니다.`;
                            return (
                              <>
                          <div className="flex items-center justify-between gap-2">
                            <div className="text-[11px] font-semibold" style={styles.title}>
                              <span>{p?.title || p?.id || `proposal-${idx + 1}`}</span>
                              {isCuedCard && (
                                <button
                                  type="button"
                                  className="ml-2 text-[10px] font-semibold rounded-full px-2 py-0.5"
                                  style={styles.warnBadge}
                                  onClick={() => {
                                    if (pid) {
                                      focusDevAssistProposals(`3단계 제안 ${pid} 확인`, pid);
                                    }
                                  }}
                                  title="이 제안 카드 위치로 이동"
                                >
                                  방금 생성된 제안
                                </button>
                              )}
                            </div>
                            <span className="rounded-full px-2 py-1 text-[10px] font-semibold" style={styles.badge}>참고용 제안</span>
                          </div>
                          <div className="mt-1 text-[10px]" style={styles.muted}>
                            proposal_id: {String(p?.proposal_id || "-")} · scope: {String(p?.scope || "-")} · risk: {String(p?.risk || "-")}
                          </div>
                          <div className="mt-1 text-[11px]" style={styles.muted}>
                            <span className="font-semibold" style={styles.accent}>좋아지는 점(요약)</span>: {proposalMeaningText}
                          </div>
                          {cardPreview?.preview?.touched_files && Array.isArray(cardPreview.preview.touched_files) && cardPreview.preview.touched_files.length > 0 && (
                            <div className="mt-1 text-[10px]" style={styles.muted}>
                              touched: {cardPreview.preview.touched_files.slice(0, 2).join(", ")}
                            </div>
                          )}
                          <div
                            className="mt-1 rounded-md px-2 py-1 text-[10px]"
                            style={{ background: "rgba(107,114,128,0.05)", border: "1px solid rgba(107,114,128,0.12)", color: "#4b5563" }}
                          >
                            다음 단계: 상단의 `오류 확인 시작 (자동)` 실행 후 `오류 원문 복사` 버튼으로 패킷을 복사해 Codex 창에 붙여넣으세요.
                          </div>
                          {previewBlocked && Array.isArray(cardPreview?.preview?.reasons) && cardPreview!.preview!.reasons!.length > 0 && (
                            <div className="mt-2 rounded-md px-2 py-1 text-[10px]" style={{ background: "rgba(239,68,68,0.06)", border: "1px solid rgba(239,68,68,0.14)", color: "#991b1b" }}>
                              {cardPreview!.preview!.reasons!.slice(0, 3).map((r: any, i: number) => (
                                <div key={i}>- {String(r)}</div>
                              ))}
                            </div>
                          )}
                          {p?.diff_preview && (
                            <pre className="mt-2 whitespace-pre-wrap text-[10px]" style={styles.code}>
{String(p.diff_preview)}
                            </pre>
                          )}
                              </>
                            );
                          })()}
                        </div>
                      );})}
                    </div>
                  </div>
                )}

                {showLegacyDevAssistPanels && devAssistPreview && (
                  <div
                    className="mt-3 rounded-lg p-2"
                    style={
                      devAssistPreview?.preview?.allowed
                        ? { ...styles.code, border: "1px solid rgba(16,185,129,0.24)", background: "rgba(16,185,129,0.05)" }
                        : { ...styles.code, border: "1px solid rgba(239,68,68,0.20)", background: "rgba(239,68,68,0.04)" }
                    }
                  >
                    <div className="text-[11px] font-semibold">
                      L3 Preview {devAssistPreviewBusy ? "(검사 중)" : ""}
                    </div>
                    <div className="mt-1 text-[11px]">
                      proposal: {String(devAssistPreview?.proposal?.proposal_id || "-")}
                    </div>
                    <div className="text-[11px]">
                        result: {devAssistPreview?.preview?.allowed ? "적용 가능 (ALLOWED)" : "자동 적용 차단 (BLOCKED)"}
                    </div>
                    {Array.isArray(devAssistPreview?.preview?.touched_files) && devAssistPreview!.preview!.touched_files!.length > 0 && (
                      <div className="text-[11px]">
                        touched: {devAssistPreview!.preview!.touched_files!.slice(0, 3).join(", ")}
                      </div>
                    )}
                    {Array.isArray(devAssistPreview?.preview?.reasons) && devAssistPreview!.preview!.reasons!.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {devAssistPreview!.preview!.reasons!.slice(0, 5).map((r: any, i: number) => (
                          <div key={i} className="text-[10px] opacity-90">- {String(r)}</div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {showLegacyDevAssistPanels && devAssistApplyTx && (
                  <div
                    ref={devAssistApplyResultRef}
                    tabIndex={-1}
                    className="mt-3 rounded-lg p-2"
                    style={
                      devAssistApplyTx?.validation?.ok
                        ? {
                            ...styles.code,
                            border: devAssistApplyResultCueStatus ? "1px solid rgba(16,185,129,0.36)" : "1px solid rgba(16,185,129,0.22)",
                            background: devAssistApplyResultCueStatus
                              ? "linear-gradient(180deg, rgba(16,185,129,0.08), rgba(255,255,255,0.72))"
                              : "rgba(16,185,129,0.04)",
                            boxShadow: devAssistApplyResultCueStatus ? "0 0 0 2px rgba(16,185,129,0.10), 0 8px 20px rgba(6,95,70,0.08)" : undefined,
                          }
                        : {
                            ...styles.code,
                            border: devAssistApplyResultCueStatus ? "1px solid rgba(239,68,68,0.28)" : "1px solid rgba(239,68,68,0.18)",
                            background: devAssistApplyResultCueStatus
                              ? "linear-gradient(180deg, rgba(239,68,68,0.08), rgba(255,255,255,0.72))"
                              : "rgba(239,68,68,0.04)",
                            boxShadow: devAssistApplyResultCueStatus ? "0 0 0 2px rgba(239,68,68,0.08), 0 8px 20px rgba(127,29,29,0.08)" : undefined,
                          }
                    }
                  >
                    <div className="flex items-center gap-2 text-[11px] font-semibold">
                      <span>L3 Apply Result {devAssistApplyBusy ? "(적용 중)" : ""}</span>
                      {!!devAssistApplyResultCueStatus && (
                        <span
                          className="rounded-full px-2 py-0.5 text-[10px] font-semibold"
                          style={
                            devAssistApplyResultCueStatus === "PASS"
                              ? { background: "rgba(16,185,129,0.12)", border: "1px solid rgba(16,185,129,0.28)", color: "#047857" }
                              : { background: "rgba(239,68,68,0.10)", border: "1px solid rgba(239,68,68,0.24)", color: "#b91c1c" }
                          }
                        >
                          방금 적용 결과 · {devAssistApplyResultCueStatus}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                      <div className="rounded px-2 py-1" style={styles.subpanel}>tx: {String(devAssistApplyTx?.tx_id || "-")}</div>
                      <div className="rounded px-2 py-1" style={styles.subpanel}>status: {String(devAssistApplyTx?.status || devAssistApplyResult?.status || "-")}</div>
                      <div className="rounded px-2 py-1" style={styles.subpanel}>rolled_back: {devAssistApplyTx?.rolled_back ? "YES" : "NO"}</div>
                      <div className="rounded px-2 py-1" style={styles.subpanel}>validation: {devAssistApplyTx?.validation?.ok ? "PASS" : "FAIL"}</div>
                      <div className="rounded px-2 py-1" style={styles.subpanel}>patch_type: {String(devAssistApplyTx?.patch_type || "-")}</div>
                      <div className="rounded px-2 py-1" style={styles.subpanel}>created_at: {String(devAssistApplyTx?.created_at || "-")}</div>
                    </div>
                    {Array.isArray(devAssistApplyTx?.touched_files) && devAssistApplyTx.touched_files.length > 0 && (
                      <div className="mt-2 text-[11px]">
                        touched: {devAssistApplyTx.touched_files.slice(0, 3).join(", ")}
                      </div>
                    )}
                    {devAssistCurrentTxHistory.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {devAssistCurrentTxHistory.slice(-3).reverse().map((e: any, i: number) => (
                          <div key={i} className="rounded px-2 py-1 text-[10px]" style={styles.subpanel}>
                            current-tx history: {String(e?.ts || "-")} · {String(e?.event_type || "-")}
                          </div>
                        ))}
                      </div>
                    )}
                    {Array.isArray(devAssistApplyTx?.validation?.checks) && devAssistApplyTx.validation.checks.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {devAssistApplyTx.validation.checks.slice(0, 8).map((c: any, i: number) => (
                          <div
                            key={i}
                            className="rounded px-2 py-1 text-[10px]"
                            style={
                              c?.ok
                                ? { background: "rgba(16,185,129,0.08)", border: "1px solid rgba(16,185,129,0.18)" }
                                : { background: "rgba(239,68,68,0.06)", border: "1px solid rgba(239,68,68,0.14)" }
                            }
                          >
                            {String(c?.check || "check")} · {c?.ok ? "PASS" : "FAIL"}
                            {c?.file ? ` · ${String(c.file)}` : ""}
                            {Array.isArray(c?.files) ? ` · ${c.files.length} files` : ""}
                          </div>
                        ))}
                      </div>
                    )}
                    {Array.isArray(devAssistApplyTx?.validation?.errors) && devAssistApplyTx.validation.errors.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {devAssistApplyTx.validation.errors.slice(0, 4).map((err: any, i: number) => (
                          <div key={i} className="text-[10px]" style={{ color: "#991b1b" }}>
                            - {String(err)}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {showLegacyDevAssistPanels && devAssistHistory?.apply_events && Array.isArray(devAssistHistory.apply_events) && devAssistHistory.apply_events.length > 0 && (
                  <div className="mt-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-[11px]" style={styles.muted}>Dev Assist 최근 이력</div>
                      <div className="text-[10px]" style={styles.muted}>
                        showing {devAssistFilteredApplyEvents.length} / {devAssistRecentApplyEvents.length}
                      </div>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {([
                        ["all", "전체"],
                        ["apply", "apply"],
                        ["rollback", "rollback"],
                        ["current_tx", "현재 tx"],
                      ] as const).map(([k, label]) => {
                        const disabled = k === "current_tx" && !devAssistApplyTxId;
                        const active = devAssistHistoryFilter === k;
                        return (
                          <button
                            key={k}
                            className="rounded-lg px-2 py-1 text-[10px] font-medium"
                            style={
                              active
                                ? { ...styles.badge, border: "1px solid rgba(245,158,11,0.28)", background: "rgba(245,158,11,0.10)" }
                                : styles.btn
                            }
                            disabled={disabled}
                            onClick={() => setDevAssistHistoryFilter(k as any)}
                          >
                            {label}
                          </button>
                        );
                      })}
                    </div>
                    <div className="space-y-1">
                      {devAssistFilteredApplyEvents.slice(0, 10).map((e: any, i: number) => {
                        const eventType = String(e?.event_type || "-");
                        const txId = String(e?.payload?.tx_id || "");
                        const isCurrentTx = !!devAssistApplyTxId && txId === devAssistApplyTxId;
                        return (
                        <div
                          key={i}
                          className="rounded-lg px-2 py-1 text-[10px]"
                          style={
                            isCurrentTx
                              ? { background: "rgba(59,130,246,0.08)", border: "1px solid rgba(59,130,246,0.18)" }
                              : eventType === "rollback"
                                ? { background: "rgba(239,68,68,0.05)", border: "1px solid rgba(239,68,68,0.12)" }
                                : styles.subpanel
                          }
                        >
                          <div className="font-semibold">
                            {String(e?.ts || "-")} · {eventType} {isCurrentTx ? "(current tx)" : ""}
                          </div>
                          <div className="opacity-80 mt-0.5">
                            {txId || String(e?.payload?.proposal_id || "-")}
                          </div>
                          {eventType === "apply" && (
                            <div className="opacity-70 mt-0.5">
                              status: {String(e?.payload?.status || "-")}
                            </div>
                          )}
                          {eventType === "rollback" && (
                            <div className="opacity-70 mt-0.5">
                              restored_count: {String(e?.payload?.restored_count ?? "-")}
                            </div>
                          )}
                        </div>
                      )})}
                    </div>
                  </div>
                )}
                  </div>
                </details>
              </div>

              <div className="mt-4 rounded-2xl p-4" style={styles.panel}>
                <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Pinned Context</div>
                <pre className="mt-2 whitespace-pre-wrap text-[12px]" style={styles.code}>
                  {pinned || "없음"}
                </pre>
              </div>

              <div className="mt-4 rounded-2xl p-4" style={styles.panel}>
                <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Latest Files</div>
                <div className="mt-2 text-[12px] space-y-1" style={styles.muted}>
                  <div>v34: {latestResults?.v34_xlsx?.name || "-"}</div>
                  <div>DeepDive: {latestResults?.deepdive_html?.name || "-"}</div>
                  <div>AutoML: {latestResults?.automl_latest?.name || "-"}</div>
                  <div>E2E: {latestResults?.e2e_report?.name || "-"}</div>
                </div>
              </div>

              <div className="mt-4 rounded-2xl p-4" style={styles.panel}>
                <div className="text-[12px] font-semibold opacity-80" style={styles.accent}>Last Run Timing</div>
                <div className="mt-2 text-[12px] space-y-1" style={styles.muted}>
                  <div>intent: {activeIntent || "-"}</div>
                  <div>context: {runDebug?.context_mode || "-"}</div>
                  <div>news source: {runDebug?.news_source_mode || "-"}</div>
                  <div>
                    news: {runDebug?.news_count_selected ?? runDebug?.news_count ?? "-"}
                    {runDebug?.news_count_harvested ? ` / harvested ${runDebug.news_count_harvested}` : ""}
                  </div>
                  <div>map strategy: {runDebug?.map_reduce_strategy || "-"}</div>
                  <div>map role: {runDebug?.map_reduce_role || "-"}</div>
                  <div>post-reasoner parallel: {runDebug?.post_reasoner_parallel ? "ON" : "OFF"}</div>
                  <div>audit skipped: {runDebug?.audit_skipped ? "YES" : "NO"}</div>
                </div>
                {stageTimings && (
                  <div className="mt-3">
                    {bottleneckStage && (
                      <div className="mb-2 text-[11px] font-semibold" style={styles.warnBadge}>
                        병목 단계: {bottleneckStage.key} ({bottleneckStage.ms} ms)
                      </div>
                    )}
                    <div className="rounded-lg p-2" style={styles.code}>
                      <div className="text-[11px] mb-1">stage(ms)</div>
                      <div className="space-y-1">
                        {stageTimingEntries.map(([k, v]) => {
                          const isBottleneck = bottleneckStage?.key === k;
                          const isTotal = k === "total";
                          const p95 = Number(opsP95ByStage[k] || 0);
                          const ratio = p95 > 0 ? v / p95 : 0;
                          const stageHealth =
                            p95 <= 0
                              ? null
                              : ratio >= 1.5
                                ? { kind: "err" as const, text: `spike ${ratio.toFixed(1)}x p95` }
                                : ratio >= 1.15
                                  ? { kind: "warn" as const, text: `high ${ratio.toFixed(1)}x p95` }
                                  : { kind: "ok" as const, text: `normal ${ratio.toFixed(1)}x p95` };
                          return (
                            <div
                              key={k}
                              className="flex items-center justify-between rounded px-2 py-1 text-[11px]"
                              style={
                                isBottleneck
                                  ? { background: "rgba(245, 158, 11, 0.12)", border: "1px solid rgba(245, 158, 11, 0.28)" }
                                  : isTotal
                                    ? { background: "rgba(43, 40, 38, 0.06)", border: "1px solid rgba(43, 40, 38, 0.12)" }
                                    : { background: "rgba(255,255,255,0.25)", border: "1px solid rgba(220, 215, 205, 0.35)" }
                              }
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <span>{k}</span>
                                {stageHealth && (
                                  <span
                                    className="text-[10px]"
                                    style={
                                      stageHealth.kind === "err"
                                        ? styles.errBadge
                                        : stageHealth.kind === "warn"
                                          ? styles.warnBadge
                                          : styles.okBadge
                                    }
                                  >
                                    {stageHealth.text}
                                  </span>
                                )}
                                {p95 > 0 && (
                                  <span className="text-[10px]" style={styles.muted}>
                                    p95 {p95}
                                  </span>
                                )}
                              </div>
                              <span className="font-semibold">{v}</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}
                {llmTimings && (
                  <div className="mt-3">
                    {bottleneckLlm && (
                      <div className="mb-2 text-[11px] font-semibold" style={styles.warnBadge}>
                        가장 느린 LLM 호출: {bottleneckLlm.key} ({bottleneckLlm.ms} ms)
                      </div>
                    )}
                    <div className="rounded-lg p-2" style={styles.code}>
                      <div className="text-[11px] mb-1">llm(ms)</div>
                      <div className="space-y-1">
                        {llmTimingEntries.map(([k, v]) => {
                          const isBottleneck = bottleneckLlm?.key === k;
                          const p95 = Number(opsLlmP95ByKey[k] || 0);
                          const ratio = p95 > 0 ? v / p95 : 0;
                          const llmHealth =
                            p95 <= 0
                              ? null
                              : ratio >= 1.5
                                ? { kind: "err" as const, text: `spike ${ratio.toFixed(1)}x p95` }
                                : ratio >= 1.15
                                  ? { kind: "warn" as const, text: `high ${ratio.toFixed(1)}x p95` }
                                  : { kind: "ok" as const, text: `normal ${ratio.toFixed(1)}x p95` };
                          return (
                            <div
                              key={k}
                              className="flex items-center justify-between rounded px-2 py-1 text-[11px]"
                              style={
                                isBottleneck
                                  ? { background: "rgba(245, 158, 11, 0.12)", border: "1px solid rgba(245, 158, 11, 0.28)" }
                                  : { background: "rgba(255,255,255,0.25)", border: "1px solid rgba(220, 215, 205, 0.35)" }
                              }
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <span>{k}</span>
                                {llmHealth && (
                                  <span
                                    className="text-[10px]"
                                    style={
                                      llmHealth.kind === "err"
                                        ? styles.errBadge
                                        : llmHealth.kind === "warn"
                                          ? styles.warnBadge
                                          : styles.okBadge
                                    }
                                  >
                                    {llmHealth.text}
                                  </span>
                                )}
                                {p95 > 0 && (
                                  <span className="text-[10px]" style={styles.muted}>
                                    p95 {p95}
                                  </span>
                                )}
                              </div>
                              <span className="font-semibold">{v}</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </ErrorBoundary>
  );
}

// Light Beige / Antigravity Theme
const styles: Record<string, React.CSSProperties> = {
  bg: {
    background:
      "radial-gradient(1280px 760px at -5% -15%, rgba(205,187,156,0.28), transparent 58%), radial-gradient(980px 540px at 102% -8%, rgba(130,114,93,0.14), transparent 62%), linear-gradient(180deg, #f9f7f2 0%, #f1ece3 56%, #e8e1d6 100%)",
    color: "#2b2826",
    fontFamily:
      '"Pretendard Variable", "Pretendard", "SUIT Variable", -apple-system, BlinkMacSystemFont, "Segoe UI", "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", sans-serif',
  },
  card: {
    background: "linear-gradient(168deg, rgba(255,255,255,0.86), rgba(248,244,237,0.70))",
    border: "1px solid rgba(165,148,122,0.26)",
    backdropFilter: "blur(16px)",
    boxShadow: "0 20px 44px rgba(43,37,30,0.10), 0 2px 10px rgba(43,37,30,0.04)",
  },
  card2: {
    background: "linear-gradient(180deg, rgba(255,255,255,0.74), rgba(246,240,232,0.54))",
    border: "1px solid rgba(169,152,126,0.22)",
  },
  panel: {
    background: "linear-gradient(182deg, rgba(239,232,221,0.64), rgba(250,246,240,0.52))",
    border: "1px solid rgba(170,152,125,0.26)",
    boxShadow: "inset 0 1px 0 rgba(255,255,255,0.60), 0 6px 18px rgba(54,46,35,0.04)",
  },
  subpanel: {
    background: "linear-gradient(182deg, rgba(255,255,255,0.64), rgba(247,242,235,0.46))",
    border: "1px solid rgba(171,153,127,0.22)",
    boxShadow: "0 3px 10px rgba(0,0,0,0.04)",
  },
  title: { color: "#1f1b18" },
  muted: { color: "#6a635c" },
  accent: { color: "#745a40" },

  input: {
    background: "rgba(255, 255, 255, 0.90)",
    border: "1px solid rgba(163,145,118,0.34)",
    color: "#1f1b18",
    boxShadow: "inset 0 1px 2px rgba(0,0,0,0.02), 0 1px 0 rgba(255,255,255,0.45)",
  },
  textarea: {
    background: "rgba(255, 255, 255, 0.90)",
    border: "1px solid rgba(163,145,118,0.34)",
    color: "#1f1b18",
    boxShadow: "inset 0 1px 2px rgba(0,0,0,0.02), 0 1px 0 rgba(255,255,255,0.45)",
  },
  btn: {
    background: "linear-gradient(180deg, rgba(255,255,255,0.82), rgba(244,238,230,0.66))",
    border: "1px solid rgba(162,144,116,0.34)",
    color: "#2b2826",
    boxShadow: "0 4px 10px rgba(0,0,0,0.05), inset 0 1px 0 rgba(255,255,255,0.48)",
    transition: "all 160ms ease",
  },
  btnPrimary: {
    background: "linear-gradient(146deg, #2d2620 0%, #463a31 54%, #5a4a3e 100%)",
    border: "1px solid rgba(33, 27, 22, 0.34)",
    color: "#f9f5ed",
    boxShadow: "0 10px 20px rgba(35,29,24,0.24), inset 0 1px 0 rgba(255,255,255,0.12)",
    transition: "all 160ms ease",
  },
  btnWarn: {
    background: "rgba(245, 158, 11, 0.10)",
    border: "1px solid rgba(245, 158, 11, 0.30)",
    color: "#92400e",
    boxShadow: "0 1px 2px rgba(0,0,0,0.03)",
  },
  tab: {
    background: "transparent",
    border: "1px solid transparent",
    color: "#7f776f",
  },
  tabActive: {
    background: "linear-gradient(180deg, rgba(255,255,255,0.88), rgba(245,239,232,0.76))",
    border: "1px solid rgba(160,142,113,0.36)",
    color: "#1f1b18",
    boxShadow: "0 6px 12px rgba(0,0,0,0.05)",
  },
  badge: {
    background: "rgba(202, 184, 149, 0.25)",
    border: "1px solid rgba(176, 154, 118, 0.42)",
    color: "#4a433b",
    padding: "2px 8px",
    borderRadius: 999,
  },
  okBadge: {
    background: "rgba(16, 185, 129, 0.12)",
    border: "1px solid rgba(16, 185, 129, 0.35)",
    color: "#065f46",
    padding: "2px 8px",
    borderRadius: 999,
  },
  warnBadge: {
    background: "rgba(245, 158, 11, 0.12)",
    border: "1px solid rgba(245, 158, 11, 0.35)",
    color: "#92400e",
    padding: "2px 8px",
    borderRadius: 999,
  },
  errBadge: {
    background: "rgba(239, 68, 68, 0.10)",
    border: "1px solid rgba(239, 68, 68, 0.28)",
    color: "#991b1b",
    padding: "2px 8px",
    borderRadius: 999,
  },
  warn: {
    background: "rgba(220, 38, 38, 0.05)",
    border: "1px solid rgba(220, 38, 38, 0.15)",
    color: "#991b1b",
  },
  code: {
    background: "linear-gradient(180deg, rgba(255,255,255,0.80), rgba(245,240,233,0.62))",
    border: "1px solid rgba(166,148,120,0.28)",
    padding: 12,
    borderRadius: 10,
    color: "#4a433b",
    fontFamily: '"JetBrains Mono", "SFMono-Regular", Menlo, Monaco, Consolas, monospace',
  },
};
