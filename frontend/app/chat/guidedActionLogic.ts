import type { CSSProperties } from "react";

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
type DevAssistRepairBadgeTone = "idle" | "ok" | "warn" | "err";
type GuidedActionStepDecisionStatus = "" | "do_now" | "skip_ok" | "blocked" | "wait";

type GuidedActionStepPhaseDisplay = {
  label: string;
  tone: DevAssistRepairBadgeTone;
};

type GuidedActionStepProgressSummary = {
  firstRunningIndex: number;
  firstErrorIndex: number;
  nextPendingIndex: number;
  allDone: boolean;
};

type GuidedActionStepProgressHeadline = {
  text: string;
  tone: DevAssistRepairBadgeTone;
} | null;

type GuidedActionDecisionBadge = {
  label: string;
  tone: DevAssistRepairBadgeTone;
} | null;

type GuidedActionStepDecision = {
  title: string;
  body: string;
  status: GuidedActionStepDecisionStatus;
};

type DevAssistSuggestStepDecisionInput = {
  diagStepPhase: GuidedActionStepPhase;
  devAssistBusy: boolean;
  hasDiagData: boolean;
  devAssistSuggestBusy: boolean;
  devAssistSuggestError: string;
  warnErrFindingCount: number;
  recentTraceFailCount: number;
  suggestStepPhase: GuidedActionStepPhase;
  l3ProposalCount: number;
};

type LmReloadStepDecisionInput = {
  devAssistBusy: boolean;
  lmReachable: boolean | null;
  lmMissingConfigured: number;
};

type GuidedActionBannerSeverity = GuidedActionBanner["severity"];

type GuidedActionBannerPanelVisibilityInput = {
  actionCount: number;
  actionKeys: GuidedActionKey[];
  hasDiagThenSuggest: boolean;
  diagStepPhase: GuidedActionStepPhase;
  hasDiagData: boolean;
  suggestStepPhase: GuidedActionStepPhase;
  devAssistSuggestBusy: boolean;
  devAssistSuggestError: string;
  l3ProposalCount: number;
  isNearInput: boolean;
  hasStepDecisionTitle: boolean;
};

type GuidedActionBannerPanelVisibility = {
  showSequenceHint: boolean;
  showStepProgressPanel: boolean;
  showStepDecisionPanel: boolean;
  showDiagSummaryCard: boolean;
  showL3JumpLink: boolean;
  showSuggestResultSummaryPanel: boolean;
  showSuggestZeroResultPanel: boolean;
  showSuggestErrorPanel: boolean;
  showNearInputFooterNote: boolean;
};

type GuidedActionStepPhaseMap = Record<string, { phase?: GuidedActionStepPhase } | undefined>;

type GuidedActionBannerRuntimeSummary = {
  seqText: string;
  stepStates: GuidedActionStepPhase[];
  stepProgressSummary: GuidedActionStepProgressSummary;
  actionKeys: GuidedActionKey[];
  hasDiagThenSuggest: boolean;
  hasLmProbeThenLoad: boolean;
  diagStepPhase: GuidedActionStepPhase;
  suggestStepPhase: GuidedActionStepPhase;
};

export const GUIDED_ACTION_PRIMARY_CHIP_STYLE: CSSProperties = {
  background: "rgba(255,255,255,0.18)",
  border: "1px solid rgba(255,255,255,0.25)",
  color: "#fff",
};

export function getGuidedActionStepPhaseDisplay(
  phase: GuidedActionStepPhase,
  opts?: { errorLabel?: string }
): GuidedActionStepPhaseDisplay {
  if (phase === "running") return { label: "진행중", tone: "warn" };
  if (phase === "done") return { label: "완료", tone: "ok" };
  if (phase === "error") return { label: opts?.errorLabel || "확인 필요", tone: "err" };
  return { label: "대기", tone: "idle" };
}

export function summarizeGuidedActionStepStates(stepStates: GuidedActionStepPhase[]): GuidedActionStepProgressSummary {
  const firstRunningIndex = stepStates.findIndex((s) => s === "running");
  const firstErrorIndex = stepStates.findIndex((s) => s === "error");
  const nextPendingIndex = stepStates.findIndex((s) => s !== "done");
  const allDone = stepStates.length > 0 && stepStates.every((s) => s === "done");
  return { firstRunningIndex, firstErrorIndex, nextPendingIndex, allDone };
}

export function getGuidedActionStepProgressHeadline(summary: GuidedActionStepProgressSummary): GuidedActionStepProgressHeadline {
  if (summary.firstRunningIndex >= 0) return { text: `${summary.firstRunningIndex + 1}번 진행중`, tone: "warn" };
  if (summary.firstErrorIndex >= 0) return { text: `${summary.firstErrorIndex + 1}번 확인 필요`, tone: "err" };
  if (summary.allDone) return { text: "권장 단계 완료", tone: "ok" };
  if (summary.nextPendingIndex >= 0) return { text: `다음: ${summary.nextPendingIndex + 1}번 누르세요`, tone: "warn" };
  return null;
}

export function getGuidedActionDecisionBadge(status: GuidedActionStepDecisionStatus): GuidedActionDecisionBadge {
  if (!status) return null;
  if (status === "do_now") return { label: "지금 2번 누르세요", tone: "warn" };
  if (status === "skip_ok") return { label: "2번 생략 가능", tone: "ok" };
  if (status === "blocked") return { label: "먼저 오류 해결 필요", tone: "err" };
  return { label: "1번 결과 대기", tone: "idle" };
}

export function getDefaultGuidedActionStepDecision(): GuidedActionStepDecision {
  return { title: "", body: "", status: "" };
}

export function getDevAssistSuggestStepDecision(input: DevAssistSuggestStepDecisionInput): GuidedActionStepDecision {
  const {
    diagStepPhase,
    devAssistBusy,
    hasDiagData,
    devAssistSuggestBusy,
    devAssistSuggestError,
    warnErrFindingCount,
    recentTraceFailCount,
    suggestStepPhase,
    l3ProposalCount,
  } = input;
  const title = "2번(3단계 코드 수정 제안 보기)을 언제 누르나요?";
  if (diagStepPhase === "running" || devAssistBusy) {
    return {
      title,
      body: "1단계 상태 진단 실행 중입니다. 완료되면 아래 판단이 자동으로 갱신됩니다.",
      status: "wait",
    };
  }
  if (diagStepPhase !== "done") {
    return {
      title,
      body: "먼저 1번 '1단계 상태 진단 새로고침'을 누르세요. 진단 결과(경고/실패 신호) 기준으로 2번 필요 여부를 판단합니다.",
      status: "wait",
    };
  }
  if (!hasDiagData) {
    return {
      title,
      body: "1단계는 완료되었지만 진단 데이터가 비어 있습니다. 1번을 다시 눌러 진단을 재조회하거나 백엔드 상태를 확인하세요.",
      status: "blocked",
    };
  }
  if (devAssistSuggestBusy) {
    return {
      title,
      body: "2번 '3단계 코드 수정 제안 보기' 실행 중입니다. 완료되면 제안 개수가 표시됩니다.",
      status: "wait",
    };
  }
  if (devAssistSuggestError) {
    return {
      title,
      body: `2번 실행 실패: ${devAssistSuggestError.slice(0, 180)}${devAssistSuggestError.length > 180 ? "..." : ""}`,
      status: "blocked",
    };
  }
  if (warnErrFindingCount > 0 || recentTraceFailCount > 0) {
    return {
      title,
      body:
        suggestStepPhase === "done" && l3ProposalCount > 0
          ? `진단에서 경고/실패 신호가 보여 2번이 권장됩니다. (이번 실행) 제안 ${l3ProposalCount}건 준비됨. 아래 요약/이동 버튼을 사용하세요.`
          : `진단에서 경고/실패 신호 ${warnErrFindingCount}건${recentTraceFailCount > 0 ? ` + 최근 실패 기록 ${recentTraceFailCount}건` : ""}이 있어 2번을 누르는 것이 맞습니다.`,
      status: "do_now",
    };
  }
  return {
    title,
    body: "진단 결과 즉시 수정 필요 신호가 크지 않습니다. 2번은 지금 생략하고 먼저 동일 요청을 다시 실행해도 됩니다.",
    status: "skip_ok",
  };
}

export function getLmReloadStepDecision(input: LmReloadStepDecisionInput): GuidedActionStepDecision {
  const { devAssistBusy, lmReachable, lmMissingConfigured } = input;
  const title = "2번(2단계 LM 모델 다시 로드)을 언제 누르나요?";
  if (devAssistBusy) {
    return {
      title,
      body: "1번 LM Studio 상태 확인 실행 중입니다. 완료되면 reachable/missing configured 기준으로 갱신됩니다.",
      status: "wait",
    };
  }
  if (lmReachable === false) {
    return {
      title,
      body: "1번 결과에서 LM Studio reachable=NO 입니다. 2번(모델 다시 로드) 전에 LM Studio 실행 상태/연결부터 먼저 확인하세요.",
      status: "blocked",
    };
  }
  if (lmReachable === true && lmMissingConfigured > 0) {
    return {
      title,
      body: `1번 결과에서 missing configured ${lmMissingConfigured}개가 보입니다. 지금 2번을 눌러도 됩니다.`,
      status: "do_now",
    };
  }
  if (lmReachable === true && lmMissingConfigured === 0) {
    return {
      title,
      body: "1번 결과에서 연결/모델 상태가 정상으로 보입니다. 2번은 생략하고 먼저 요청을 다시 실행해보세요.",
      status: "skip_ok",
    };
  }
  return {
    title,
    body: "기준: 1번 결과에서 reachable=NO 또는 missing configured>0 이면 2번을 누르세요.",
    status: "wait",
  };
}

export function getGuidedActionBannerBadgeTone(severity: GuidedActionBannerSeverity): DevAssistRepairBadgeTone {
  if (severity === "error") return "err";
  if (severity === "warn") return "warn";
  return "ok";
}

export function getGuidedActionNearInputLabelTone(severity: GuidedActionBannerSeverity): DevAssistRepairBadgeTone {
  return severity === "error" ? "err" : "warn";
}

export function getGuidedActionNearInputHighlightStyle(severity: GuidedActionBannerSeverity): CSSProperties {
  if (severity === "error") {
    return {
      background: "linear-gradient(180deg, rgba(239,68,68,0.08), rgba(255,255,255,0.7))",
      border: "1px solid rgba(239,68,68,0.28)",
      boxShadow: "0 0 0 2px rgba(239,68,68,0.08), 0 6px 18px rgba(220,38,38,0.06)",
    };
  }
  if (severity === "warn") {
    return {
      background: "linear-gradient(180deg, rgba(245,158,11,0.08), rgba(255,255,255,0.7))",
      border: "1px solid rgba(245,158,11,0.28)",
      boxShadow: "0 0 0 2px rgba(245,158,11,0.08), 0 6px 18px rgba(146,64,14,0.05)",
    };
  }
  return {
    background: "linear-gradient(180deg, rgba(16,185,129,0.06), rgba(255,255,255,0.7))",
    border: "1px solid rgba(16,185,129,0.24)",
    boxShadow: "0 0 0 2px rgba(16,185,129,0.06), 0 6px 18px rgba(6,95,70,0.04)",
  };
}

export function getGuidedActionPanelStyle(
  severity: GuidedActionBannerSeverity,
  isNearInput: boolean,
  baseSubpanelStyle: CSSProperties,
  warnPanelStyle: CSSProperties
): CSSProperties {
  const basePanelStyle = severity === "error"
    ? warnPanelStyle
    : ({ ...baseSubpanelStyle, border: "1px solid rgba(245, 158, 11, 0.18)" } as CSSProperties);
  if (!isNearInput) return basePanelStyle;
  return { ...basePanelStyle, ...getGuidedActionNearInputHighlightStyle(severity) };
}

export function getGuidedActionBannerPanelVisibility(
  input: GuidedActionBannerPanelVisibilityInput
): GuidedActionBannerPanelVisibility {
  const hasSuggestAction = input.actionKeys.includes("devassist_suggest");
  const hasDiagRefreshAction = input.actionKeys.includes("devassist_diag_refresh");
  const suggestDone = input.suggestStepPhase === "done";
  const suggestError = input.suggestStepPhase === "error";
  const hasSuggestErrorText = !!String(input.devAssistSuggestError || "").trim();
  const showSequenceHint = input.actionCount > 1;
  return {
    showSequenceHint,
    showStepProgressPanel: showSequenceHint,
    showStepDecisionPanel: input.hasStepDecisionTitle,
    showDiagSummaryCard: hasDiagRefreshAction && input.diagStepPhase === "done" && input.hasDiagData && input.isNearInput,
    showL3JumpLink: input.hasDiagThenSuggest && suggestDone && !input.devAssistSuggestBusy && !hasSuggestErrorText && input.l3ProposalCount > 0,
    showSuggestResultSummaryPanel: hasSuggestAction && suggestDone && !hasSuggestErrorText && input.l3ProposalCount > 0 && input.isNearInput,
    showSuggestZeroResultPanel: hasSuggestAction && suggestDone && !hasSuggestErrorText && input.l3ProposalCount === 0 && input.isNearInput,
    showSuggestErrorPanel: hasSuggestAction && suggestError && hasSuggestErrorText,
    showNearInputFooterNote: input.isNearInput,
  };
}

export function getGuidedActionBannerRuntimeSummary(
  banner: GuidedActionBanner,
  stepPhaseMap: GuidedActionStepPhaseMap
): GuidedActionBannerRuntimeSummary {
  const seqText = banner.actions.map((a, idx) => `${idx + 1}) ${a.label}`).join("  →  ");
  const stepStates = banner.actions.map((a) => stepPhaseMap[`${banner.id}:${a.key}`]?.phase || ("idle" as GuidedActionStepPhase));
  const stepProgressSummary = summarizeGuidedActionStepStates(stepStates);
  const actionKeys = banner.actions.map((a) => a.key);
  const hasDiagThenSuggest = actionKeys.includes("devassist_diag_refresh") && actionKeys.includes("devassist_suggest");
  const hasLmProbeThenLoad = actionKeys.includes("devassist_probe_lmstudio") && actionKeys.includes("devassist_load_lm");
  const diagStepPhase = (stepPhaseMap[`${banner.id}:devassist_diag_refresh`]?.phase || "idle") as GuidedActionStepPhase;
  const suggestStepPhase = (stepPhaseMap[`${banner.id}:devassist_suggest`]?.phase || "idle") as GuidedActionStepPhase;
  return {
    seqText,
    stepStates,
    stepProgressSummary,
    actionKeys,
    hasDiagThenSuggest,
    hasLmProbeThenLoad,
    diagStepPhase,
    suggestStepPhase,
  };
}
