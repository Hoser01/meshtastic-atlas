"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Radio } from "lucide-react";
import type { ECharts, EChartsOption } from "echarts";

type Collector = { observer_id: string; observer_node_num?: number; status: string; available_metrics: string[]; short_name?: string; long_name?: string };
type Point = { observer_id: string; node_num: number; metric: string; unit: string; bucket_start_ms: number; avg: number; min: number; max: number; count: number };
const API = () => (process.env.NEXT_PUBLIC_ATLAS_API_URL || window.location.origin).replace(/\/$/, "");
const label = (c: Collector) => c.long_name || c.short_name || c.observer_id;
const ranges = [{ label: "1H", ms: 3600000 }, { label: "6H", ms: 21600000 }, { label: "24H", ms: 86400000 }, { label: "7D", ms: 604800000 }, { label: "30D", ms: 2592000000 }, { label: "90D", ms: 7776000000 }, { label: "1Y", ms: 31536000000 }, { label: "3Y", ms: 94608000000 }];
const colors = ["#45e06f", "#ff9a4d", "#a56bff", "#55c7ff", "#f5d547", "#ff5d7d"];

function Chart({ points, metric }: { points: Point[]; metric: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let chart: ECharts | undefined;
    let disposed = false;
    void import("echarts").then(({ init }) => {
      if (!ref.current || disposed) return;
      chart = init(ref.current, undefined, { renderer: "canvas" });
      const groups = [...new Set(points.map((p) => `${p.observer_id} · ${p.node_num}`))];
      const option: EChartsOption = {
        backgroundColor: "transparent", animation: false,
        tooltip: { trigger: "axis" }, legend: { textStyle: { color: "#a2b1b5" } },
        grid: { left: 48, right: 22, top: 34, bottom: 48 },
        xAxis: { type: "time", axisLabel: { color: "#71858a" }, axisLine: { lineStyle: { color: "#26343a" } } },
        yAxis: { type: "value", name: points[0]?.unit || "", nameTextStyle: { color: "#71858a" }, axisLabel: { color: "#71858a" }, splitLine: { lineStyle: { color: "#18242a" } } },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 14, bottom: 5, borderColor: "#26343a", textStyle: { color: "#71858a" } }],
        series: groups.map((group, index) => ({ name: group, type: "line", connectNulls: false, showSymbol: false, itemStyle: { color: colors[index % colors.length] }, data: points.filter((p) => `${p.observer_id} · ${p.node_num}` === group).map((p) => [p.bucket_start_ms, p.avg]) })),
      };
      chart.setOption(option);
      const resize = () => chart?.resize(); window.addEventListener("resize", resize);
      return () => window.removeEventListener("resize", resize);
    });
    return () => { disposed = true; chart?.dispose(); };
  }, [points, metric]);
  return <div ref={ref} className="telemetry-chart" aria-label={`${metric} chart`} />;
}

export default function TelemetryPage() {
  const [collectors, setCollectors] = useState<Collector[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [range, setRange] = useState(ranges[2]);
  const [points, setPoints] = useState<Point[]>([]);
  const [latest, setLatest] = useState<Point[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshToken, setRefreshToken] = useState(0);
  useEffect(() => { fetch(`${API()}/api/v1/telemetry/collectors`, { cache: "no-store" }).then((r) => r.json() as Promise<Collector[]>).then((rows) => { setCollectors(rows); setSelected(rows.map((r) => r.observer_id)); }).catch(() => setError("Collector registry unavailable")).finally(() => setLoading(false)); }, []);
  useEffect(() => {
    if (!selected.length) return;
    let closed = false;
    const load = async () => { try { const end = Date.now(); const query = new URLSearchParams({ collectorIds: selected.join(","), start: new Date(end - range.ms).toISOString(), end: new Date(end).toISOString() }); const [a, b] = await Promise.all([fetch(`${API()}/api/v1/telemetry/latest?collectorIds=${encodeURIComponent(selected.join(","))}`, { cache: "no-store" }), fetch(`${API()}/api/v1/telemetry/series?${query}`, { cache: "no-store" })]); if (!a.ok || !b.ok) throw new Error(); const latestRows = await a.json() as Array<Point & { value?: number }>; const series = await b.json() as { points: Point[] }; if (!closed) { setLatest(latestRows.map((row) => ({ ...row, avg: row.avg ?? row.value ?? 0 }))); setPoints(series.points); setError(null); } } catch { if (!closed) setError("Telemetry history unavailable"); } };
    void load(); const timer = window.setInterval(() => void load(), 60_000); return () => { closed = true; window.clearInterval(timer); };
  }, [selected, range, refreshToken]);
  const metrics = useMemo(() => [...new Set(points.map((p) => p.metric))].sort(), [points]);
  const selectedCollector = (observerId: string) => collectors.find((c) => c.observer_id === observerId) ?? { observer_id: observerId, status: "unknown", available_metrics: [] };
  return <main className="atlas-shell telemetry-shell"><header className="topbar"><div className="brand-block"><div className="brand-mark"><Radio size={18} strokeWidth={2.3} /></div><div><div className="brand">ATLAS</div><div className="brand-sub">COLLECTOR TELEMETRY</div></div></div><div className="top-stats"><div><strong>{collectors.length}</strong><span>COLLECTORS</span></div><div><strong>{metrics.length}</strong><span>METRICS</span></div><div><strong>LIVE</strong><span>REFRESH 60s</span></div></div><div className="top-actions"><Link className="simple-map-link" href="/"><span>Back to map</span></Link></div></header><section className="telemetry-workspace"><header className="telemetry-heading"><div><span className="eyebrow">ATLAS NETWORK OPERATIONS</span><h1>Collector Telemetry</h1><p>Managed collectors and their associated radio readings.</p></div><button className="telemetry-refresh" onClick={() => setRefreshToken((value) => value + 1)}>REFRESH</button></header><section className="telemetry-controls"><div><span className="eyebrow">COLLECTORS</span><div className="collector-pills">{collectors.map((c) => <button key={c.observer_id} className={selected.includes(c.observer_id) ? "selected" : ""} onClick={() => setSelected((current) => current.includes(c.observer_id) ? current.filter((id) => id !== c.observer_id) : [...current, c.observer_id])}><i className={`observer-health-dot ${c.status}`} />{label(c)}</button>)}</div></div><div className="range-pills">{ranges.map((r) => <button key={r.label} className={range.label === r.label ? "selected" : ""} onClick={() => setRange(r)}>{r.label}</button>)}</div></section>{loading && <div className="subpage-empty">Loading collector registry…</div>}{error && <div className="subpage-error">{error}</div>} {!loading && !error && <><section className="telemetry-latest"><span className="eyebrow">LATEST READINGS</span><div className="latest-grid">{latest.map((row) => <article key={`${row.observer_id}-${row.node_num}-${row.metric}`}><small>{row.metric.replaceAll("_", " ")}</small><strong>{Number(row.avg).toFixed(2)} <em>{row.unit}</em></strong><span>{label(selectedCollector(row.observer_id))} · node {row.node_num}</span></article>)}</div></section><section className="telemetry-charts">{metrics.map((metric) => <article className="telemetry-panel" key={metric}><header><span>{metric.replaceAll("_", " ")}</span><small>{points.find((p) => p.metric === metric)?.unit}</small></header><Chart points={points.filter((p) => p.metric === metric)} metric={metric} /></article>)}{!metrics.length && <div className="subpage-empty">No supported telemetry is available for the selected collectors and range.</div>}</section></>}</section><footer className="atlas-footer"><a className="atlas-footer-logo" href="https://lzmesh.com/" aria-label="Return to the LZMesh website"><img src="https://lzmesh.com/logos/lzmesh.png" alt="LZMesh — Off-Grid Communication" /></a><p>© 2026 LZMesh - An <a href="https://lzarc.com/" target="_blank" rel="noopener noreferrer"><span className="lzarc-wordmark"><i>LZ</i><b>ARC</b></span></a> project.</p><nav aria-label="LZMesh community links"><a href="https://discord.lzarc.com" target="_blank" rel="noopener noreferrer">Discord</a></nav></footer></main>;
}
