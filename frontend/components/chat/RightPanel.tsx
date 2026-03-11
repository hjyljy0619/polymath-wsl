"use client";

import React from "react";
import { theme } from "@/lib/theme";

type Tab = string;
type Level = string;
type StatusResp = {
    last_patch_session?: unknown;
    last_gate_at?: number | null;
    [key: string]: unknown;
};
type TrainingStatusResp = Record<string, unknown>;
type VaultStatsResp = Record<string, unknown>;

// === Local UI Components (Miniaturized) ===

function Pill({ text, color }: { text: string; color: string }) {
    return (
        <span
            style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                padding: "4px 8px", // Reduced padding
                borderRadius: 999,
                background: theme.bg_ghost,
                border: `1px solid ${theme.border}`,
                color,
                fontSize: 11, // Reduced font
                fontWeight: 800, // Bold
            }}
        >
            <span style={{ width: 6, height: 6, borderRadius: 999, background: color }} />
            {text}
        </span>
    );
}

function Button({
    children,
    onClick,
    kind = "primary",
    disabled,
}: {
    children: React.ReactNode;
    onClick?: () => void;
    kind?: "primary" | "ghost" | "danger";
    disabled?: boolean;
}) {
    const base: React.CSSProperties = {
        padding: "8px 10px", // Reduced
        borderRadius: 10,
        border: `1px solid ${theme.border}`,
        background: theme.card,
        color: theme.text,
        fontWeight: 700, // Semi-bold
        fontSize: 12, // Reduced
        cursor: disabled ? "not-allowed" : "pointer",
        opacity: disabled ? 0.6 : 1,
        boxShadow: "none",
        transition: "transform 0.06s ease",
        userSelect: "none",
        whiteSpace: "nowrap",
        flex: 1,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
    };

    if (kind === "primary") {
        base.border = `1px solid ${theme.accent}50`;
        base.background = theme.bg_accent_light;
        base.fontWeight = 800; // Important buttons are bolder
    }
    if (kind === "danger") {
        base.border = `1px solid ${theme.bad}50`;
        base.background = theme.bg_bad_light;
    }
    if (kind === "ghost") {
        base.background = theme.bg_ghost;
        base.fontWeight = 600; // Less important
    }

    return (
        <button
            disabled={disabled}
            onClick={disabled ? undefined : onClick}
            style={base}
            onMouseDown={(e) => {
                (e.currentTarget as HTMLButtonElement).style.transform = "scale(0.98)";
            }}
            onMouseUp={(e) => {
                (e.currentTarget as HTMLButtonElement).style.transform = "scale(1)";
            }}
        >
            {children}
        </button>
    );
}

function Toggle({
    label,
    value,
    onChange,
    hint,
}: {
    label: string;
    value: boolean;
    onChange: (v: boolean) => void;
    hint?: string;
}) {
    return (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 1 }}>
                <div style={{ color: theme.text, fontWeight: 800, fontSize: 12 }}>{label}</div>
                {hint ? <div style={{ color: theme.muted, fontSize: 10 }}>{hint}</div> : null}
            </div>
            <button
                onClick={() => onChange(!value)}
                style={{
                    width: 36, // Smaller
                    height: 20, // Smaller
                    borderRadius: 999,
                    border: `1px solid ${theme.border}`,
                    background: value ? theme.bg_good_light : theme.bg_ghost,
                    position: "relative",
                    cursor: "pointer",
                }}
            >
                <span
                    style={{
                        position: "absolute",
                        top: 2,
                        left: value ? 18 : 2,
                        width: 14,
                        height: 14,
                        borderRadius: 999,
                        background: value ? theme.good : theme.muted,
                        transition: "left 0.12s ease",
                    }}
                />
            </button>
        </div>
    );
}

// Props Definition
interface RightPanelProps {
    tab: Tab;
    setTab: (t: Tab) => void;
    status: StatusResp | null;
    connected: boolean;
    selectedEngineLabel: string;
    gateOk: boolean | null;
    busy: boolean;

    // Settings
    includeContextPack: boolean;
    setIncludeContextPack: (v: boolean) => void;
    runTestsBeforeAnswer: boolean;
    setRunTestsBeforeAnswer: (v: boolean) => void;
    auditMode: boolean;
    setAuditMode: (v: boolean) => void;
    autoMode: boolean;
    setAutoMode: (v: boolean) => void;

    // Data
    auditNotes: string;
    setAuditNotes: (s: string) => void;
    logs: { at: number; src: string; level: Level; msg: string }[];
    setLogs: (logs: any[]) => void;
    trainingStatus: TrainingStatusResp | null; // Used in Training Tab in Main, but maybe Logs here?
    vaultStats: VaultStatsResp | null;
}

export function RightPanel(props: RightPanelProps) {
    const {
        tab, setTab, status, connected, selectedEngineLabel, gateOk,
        includeContextPack, setIncludeContextPack,
        runTestsBeforeAnswer, setRunTestsBeforeAnswer,
        auditMode, setAuditMode,
        autoMode, setAutoMode,
        auditNotes, setAuditNotes,
        logs, setLogs,
    } = props;

    const statusPill = connected
        ? { text: "CONNECTED", color: theme.good }
        : { text: "DISCONNECTED", color: theme.bad };

    // Common container style for section cards
    const sectionStyle: React.CSSProperties = {
        padding: 10, // Compact padding
        borderRadius: 12,
        border: `1px solid ${theme.border}`,
        background: theme.card,
        display: "flex",
        flexDirection: "column",
        gap: 8, // Reduced gap
    };

    const headerStyle: React.CSSProperties = {
        fontWeight: 900,
        fontSize: 12, // Compact font
        color: theme.text,
        marginBottom: 2,
    };

    return (
        <div
            style={{
                background: theme.panel,
                borderLeft: `1px solid ${theme.border}`,
                display: "flex",
                flexDirection: "column",
                height: "100%",
                minWidth: 300,
                maxWidth: 320,
            }}
        >
            <div style={{ padding: 12, borderBottom: `1px solid ${theme.border}` }}>
                <div style={{ fontWeight: 950, fontSize: 13 }}>Inspector</div>
            </div>

            <div style={{ padding: 12, overflowY: "auto", display: "flex", flexDirection: "column", gap: 12, flex: 1 }}>

                {/* Runtime Status */}
                <div style={sectionStyle}>
                    <div style={headerStyle}>Runtime</div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                        <Pill text={statusPill.text} color={statusPill.color} />
                        <Pill text={`Engine:${selectedEngineLabel}`} color={theme.accent} />
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        <Pill
                            text={status?.last_patch_session ? "patch:ACTIVE" : "patch:NONE"}
                            color={status?.last_patch_session ? theme.warn : theme.muted}
                        />
                        <Pill
                            text={gateOk !== null ? (gateOk ? "gate:PASS" : "gate:FAIL") : "gate:N/A"}
                            color={gateOk ? theme.good : (gateOk === false ? theme.bad : theme.muted)}
                        />
                    </div>

                    <div style={{ color: theme.muted, fontSize: 11, lineHeight: 1.4 }}>
                        last_gate: <b>{status?.last_gate_at ? new Date(status.last_gate_at * 1000).toLocaleTimeString() : "-"}</b>
                    </div>
                </div>

                {/* Quick Actions */}
                <div style={sectionStyle}>
                    <div style={headerStyle}>Quick Actions</div>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6 }}>
                        <Button kind="ghost" onClick={() => setTab("chat")}>Chat</Button>
                        <Button kind="ghost" onClick={() => setTab("patch")}>Patch</Button>
                        <Button kind="ghost" onClick={() => setTab("tests")}>Tests</Button>
                        <Button kind="ghost" onClick={() => setTab("vault")}>Vault</Button>
                        <Button kind="ghost" onClick={() => setTab("training")}>Train</Button>
                    </div>
                </div>

                {/* Audit Notes */}
                <div style={sectionStyle}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <div style={headerStyle}>Audit Notes</div>
                        <Button kind="ghost" onClick={() => setAuditNotes("")}>Clear</Button>
                    </div>
                    <textarea
                        value={auditNotes}
                        onChange={(e) => setAuditNotes(e.target.value)}
                        placeholder="감리 기록"
                        style={{
                            width: "100%",
                            background: theme.bg_input,
                            border: `1px solid ${theme.border}`,
                            padding: 8,
                            borderRadius: 8,
                            fontFamily: theme.mono,
                            fontSize: 11,
                            color: theme.text,
                            minHeight: 100,
                            resize: "vertical",
                            lineHeight: 1.4,
                        }}
                    />
                </div>

                {/* Quality Controls */}
                <div style={sectionStyle}>
                    <div style={headerStyle}>Controls</div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                        <Toggle
                            label="🤖 Auto Mode"
                            value={autoMode}
                            onChange={setAutoMode}
                            hint="질문에 따라 모델/설정 자동 결정"
                        />

                        {autoMode ? (
                            /* Auto Mode ON: 수동 토글 숨기고 안내 표시 */
                            <div style={{
                                padding: 10,
                                borderRadius: 8,
                                background: "rgba(53,208,127,0.1)",
                                border: "1px solid rgba(53,208,127,0.3)",
                                fontSize: 11,
                                color: theme.good,
                                lineHeight: 1.5
                            }}>
                                ✅ <b>완전 자동화 활성화</b><br />
                                • 질문 분석 → 모델 자동 선택<br />
                                • 인사 → Context Pack 생략<br />
                                • 버그 검토 → 테스트 자동 실행
                            </div>
                        ) : (
                            /* Auto Mode OFF: 수동 토글 표시 */
                            <>
                                <div style={{ height: 1, background: theme.border, margin: "2px 0" }} />
                                <Toggle
                                    label="Include Context Pack"
                                    value={includeContextPack}
                                    onChange={setIncludeContextPack}
                                />
                                <Toggle
                                    label="Pre-Run Quick Tests"
                                    value={runTestsBeforeAnswer}
                                    onChange={setRunTestsBeforeAnswer}
                                />
                                <Toggle
                                    label="Audit Mode (Critical)"
                                    value={auditMode}
                                    onChange={setAuditMode}
                                />
                            </>
                        )}
                    </div>
                </div>

                {/* Logs Preview (if active) */}
                {tab === "logs" && (
                    <div style={sectionStyle}>
                        <div style={headerStyle}>Logs</div>
                        <Button kind="ghost" onClick={() => setLogs([])}>Clear</Button>
                        <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 6, maxHeight: 200, overflowY: "auto" }}>
                            {logs.length === 0 ? (
                                <div style={{ color: theme.muted, fontSize: 11 }}>Empty.</div>
                            ) : (
                                logs.map((l, i) => (
                                    <div key={i} style={{ padding: 6, borderRadius: 6, background: theme.bg_ghost, fontSize: 10, fontFamily: theme.mono }}>
                                        <span style={{ fontWeight: 800 }}>[{l.level}]</span> {l.msg}
                                    </div>
                                ))
                            )}
                        </div>
                    </div>
                )}

            </div>
        </div>
    );
}
