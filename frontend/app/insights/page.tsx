"use client";

import { useEffect, useMemo, useState } from "react";
import { fetchDatasets, fetchRuns, fetchRun, RunSummary } from "@/lib/api";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

type DatasetItem = { name: string; kind: string };

function MetricCard({ title, value }: { title: string; value: string }){
  return (
    <div className="card p-4 min-h-[88px]">
      <div className="text-xs text-[color:var(--muted)]">{title}</div>
      <div className="text-xl font-semibold mt-2">{value || "—"}</div>
    </div>
  );
}

export default function InsightsPage(){
  const [q, setQ] = useState("");
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [selectedRun, setSelectedRun] = useState<string>("");
  const [run, setRun] = useState<any>(null);
  const [tab, setTab] = useState<"Overview"|"Equity Curve"|"Drawdown"|"Correlation"|"HRP Tree"|"Table">("Overview");

  useEffect(() => {
    fetchDatasets().then(setDatasets).catch(()=>setDatasets([]));
    fetchRuns().then(setRuns).catch(()=>setRuns([]));
  }, []);

  useEffect(() => {
    if(!selectedRun) return;
    fetchRun(selectedRun).then(setRun).catch(()=>setRun(null));
  }, [selectedRun]);

  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    if(!s) return datasets;
    return datasets.filter(d => d.name.toLowerCase().includes(s));
  }, [datasets, q]);

  const eq = run?.series?.equity ?? [];
  const dd = run?.series?.drawdown ?? [];

  const metrics = useMemo(() => {
    // you can map your real portfolio/backtest metrics here
    const m = run?.metrics?.portfolio ?? {};
    return {
      cagr: m.cagr ?? "",
      mdd: m.mdd ?? "",
      sharpe: m.sharpe ?? "",
      hit: m.hit_rate ?? "",
      turnover: m.turnover ?? "",
    };
  }, [run]);

  return (
    <div className="mt-4">
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        {/* LEFT: Datasets */}
        <div>
          <div className="font-semibold mb-2">Datasets</div>
          <div className="card p-3">
            <input
              className="w-full btn px-3 py-2 text-sm"
              placeholder="Search datasets…"
              value={q}
              onChange={(e)=>setQ(e.target.value)}
            />
            <div className="mt-3 space-y-2">
              <div className="text-xs text-[color:var(--muted)]">Runs</div>
              <select
                className="w-full btn px-3 py-2 text-sm"
                value={selectedRun}
                onChange={(e)=>setSelectedRun(e.target.value)}
              >
                <option value="">—</option>
                {runs.map(r => (
                  <option key={r.id} value={r.id}>{r.timestamp} · {r.message.slice(0, 24)}</option>
                ))}
              </select>
              <div className="text-xs text-[color:var(--muted)] mt-3">Files</div>
              <div className="max-h-[380px] overflow-auto space-y-2 pr-1">
                {filtered.map(d => (
                  <button key={d.name} className="w-full card px-3 py-3 text-left hover:opacity-90">
                    <div className="text-sm">{d.name}</div>
                    <div className="text-xs text-[color:var(--muted)]">{d.kind}</div>
                  </button>
                ))}
                {filtered.length === 0 && (
                  <div className="text-xs text-[color:var(--muted)]">No datasets found.</div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT: Insights / Charts */}
        <div>
          <div className="font-semibold mb-2">Insights / Charts</div>

          <div className="flex gap-2 mb-3 flex-wrap">
            {(["Overview","Equity Curve","Drawdown","Correlation","HRP Tree","Table"] as const).map(t => (
              <button key={t} onClick={() => setTab(t)} className={`tab ${tab===t ? "tabActive":""}`}>
                {t}
              </button>
            ))}
          </div>

          <div className="card p-4">
            <div className="text-sm font-semibold mb-3">Key Metrics (auto from run logs)</div>
            <div className="grid gap-3 md:grid-cols-5">
              <MetricCard title="CAGR" value={metrics.cagr} />
              <MetricCard title="MDD" value={metrics.mdd} />
              <MetricCard title="Sharpe" value={metrics.sharpe} />
              <MetricCard title="Hit Rate" value={metrics.hit} />
              <MetricCard title="Turnover" value={metrics.turnover} />
            </div>
          </div>

          <div className="card p-4 mt-4">
            <div className="text-sm font-semibold mb-3">Chart Area (render from CSV/JSON)</div>

            {tab === "Overview" && (
              <div className="text-sm text-[color:var(--muted)]">
                선택한 Run / Dataset 기반으로 차트·표·리포트를 자동 생성합니다.
              </div>
            )}

            {tab === "Equity Curve" && (
              <div style={{ height: 360 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={eq}>
                    <XAxis dataKey="t" hide />
                    <YAxis hide />
                    <Tooltip />
                    <Line type="monotone" dataKey="v" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}

            {tab === "Drawdown" && (
              <div style={{ height: 360 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dd}>
                    <XAxis dataKey="t" hide />
                    <YAxis hide />
                    <Tooltip />
                    <Line type="monotone" dataKey="v" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}

            {tab === "Correlation" && (
              <div className="text-sm text-[color:var(--muted)]">
                Correlation Heatmap 영역 (run.series.corr_matrix가 있으면 렌더링 확장).
              </div>
            )}

            {tab === "HRP Tree" && (
              <div className="text-sm text-[color:var(--muted)]">
                HRP Tree / dendrogram 영역 (run.series.hrp_tree로 확장).
              </div>
            )}

            {tab === "Table" && (
              <div className="text-sm text-[color:var(--muted)]">
                선택 데이터 테이블(상위 N행) 표시 영역 (CSV/JSON 파서로 확장).
              </div>
            )}

            <div className="text-xs text-[color:var(--muted)] text-right mt-2">
              Zoom / Hover / Export PNG
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-3 mt-4">
            <button className="btn px-5 py-4 text-left text-sm hover:opacity-90">Add Chart</button>
            <button className="btn px-5 py-4 text-left text-sm hover:opacity-90">Link to Chat (explain)</button>
            <button className="btn px-5 py-4 text-center text-sm hover:opacity-90" style={{background:"var(--blue)"}}>Export Report</button>
          </div>
        </div>
      </div>
    </div>
  );
}
