"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Radio } from "lucide-react";
import type { ECharts, EChartsOption } from "echarts";
import { ATLAS_REVISION } from "../../lib/build-info";

type Collector = { observer_id: string; observer_node_num?: number; status: string; available_metrics: string[]; short_name?: string; long_name?: string };
type Point = { observer_id: string; node_num: number; metric: string; unit: string; bucket_start_ms: number; observed_at?: string; variant?: string; avg: number; min: number; max: number; count: number };
const API = () => (process.env.NEXT_PUBLIC_ATLAS_API_URL || window.location.origin).replace(/\/$/, "");
const label = (c: Collector) => c.long_name || c.short_name || c.observer_id;
const ranges = [{ label: "1H", ms: 3600000 }, { label: "6H", ms: 21600000 }, { label: "24H", ms: 86400000 }, { label: "7D", ms: 604800000 }, { label: "30D", ms: 2592000000 }, { label: "90D", ms: 7776000000 }, { label: "1Y", ms: 31536000000 }, { label: "3Y", ms: 94608000000 }];
const colors = ["#45e06f", "#ff9a4d", "#a56bff", "#55c7ff", "#f5d547", "#ff5d7d"];

function prettyMetric(metric: string) { return metric.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }

function Chart({ points }: { points: Point[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let chart: ECharts | undefined;
    let disposed = false;
    void import("echarts").then(({ init }) => {
      if (!ref.current || disposed) return;
      chart = init(ref.current, undefined, { renderer: "canvas" });
      const groups = [...new Set(points.map((p) => `${p.observer_id} · ${p.node_num}`))];
      const option: EChartsOption = {
        backgroundColor: "transparent", animation: false, color: colors,
        tooltip: { trigger: "axis", axisPointer: { type: "cross", label: { backgroundColor: "#26343a" } }, backgroundColor: "#071015", borderColor: "#45e06f88", textStyle: { color: "#d5eee5" }, valueFormatter: (value) => `${Number(value).toFixed(2)} ${points[0]?.unit || ""}` },
        legend: { type: "scroll", top: 2, left: 8, right: 8, icon: "roundRect", itemWidth: 14, itemHeight: 3, textStyle: { color: "#a2b1b5", fontSize: 10 } },
        grid: { left: 58, right: 20, top: groups.length > 1 ? 40 : 24, bottom: 52 },
        xAxis: { type: "time", boundaryGap: false, axisLabel: { color: "#71858a", hideOverlap: true }, axisPointer: { snap: true }, axisLine: { lineStyle: { color: "#26343a" } }, splitLine: { show: false } },
        yAxis: { type: "value", name: points[0]?.unit || "", nameLocation: "middle", nameGap: 38, nameTextStyle: { color: "#71858a" }, axisLabel: { color: "#71858a", formatter: (value) => Number(value).toFixed(1) }, splitLine: { lineStyle: { color: "#18242a", type: "dashed" } } },
        dataZoom: [{ type: "inside", filterMode: "none" }, { type: "slider", start: 0, end: 100, height: 12, bottom: 8, borderColor: "#26343a", fillerColor: "#45e06f22", handleStyle: { color: "#45e06f" }, textStyle: { color: "#71858a" } }],
        series: groups.map((group, index) => ({ name: group, type: "line", smooth: 0.25, connectNulls: false, showSymbol: false, symbol: "circle", emphasis: { focus: "series", lineStyle: { width: 3 } }, lineStyle: { width: 2, color: colors[index % colors.length] }, areaStyle: { color: colors[index % colors.length], opacity: 0.035 }, itemStyle: { color: colors[index % colors.length] }, data: points.filter((p) => `${p.observer_id} · ${p.node_num}` === group).map((p) => [p.bucket_start_ms, p.avg]) })),
      };
      chart.setOption(option);
      const resize = () => chart?.resize(); window.addEventListener("resize", resize);
      return () => window.removeEventListener("resize", resize);
    });
    return () => { disposed = true; chart?.dispose(); };
  }, [points]);
  return <div ref={ref} className="telemetry-chart telemetry-chart-primary" aria-label="Telemetry history chart" />;
}

export default function TelemetryPage() {
  const [collectors, setCollectors] = useState<Collector[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [range, setRange] = useState(ranges[2]);
  const [metric, setMetric] = useState("");
  const [points, setPoints] = useState<Point[]>([]);
  const [latest, setLatest] = useState<Point[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshToken, setRefreshToken] = useState(0);
  const [showAllCharts, setShowAllCharts] = useState(false);
  const [chartCollector, setChartCollector] = useState("all");

  useEffect(() => { fetch(`${API()}/api/v1/telemetry/collectors`, { cache: "no-store" }).then((r) => r.json() as Promise<Collector[]>).then((rows) => { setCollectors(rows); setSelected(rows.map((r) => r.observer_id)); setChartCollector(rows[0]?.observer_id || "all"); }).catch(() => setError("Collector registry unavailable")).finally(() => setLoading(false)); }, []);
  useEffect(() => {
    if (!selected.length) { setPoints([]); setLatest([]); return; }
    let closed = false;
    const load = async () => { try { const end = Date.now(); const nodeNums = collectors.filter((collector) => selected.includes(collector.observer_id) && collector.observer_node_num != null).map((collector) => String(collector.observer_node_num)); const query = new URLSearchParams({ collectorIds: selected.join(","), ...(nodeNums.length ? { nodeNums: nodeNums.join(",") } : {}), start: new Date(end - range.ms).toISOString(), end: new Date(end).toISOString() }); const latestUrl = new URL(`${API()}/api/v1/telemetry/latest`); latestUrl.searchParams.set("collectorIds", selected.join(",")); if (nodeNums.length) latestUrl.searchParams.set("nodeNums", nodeNums.join(",")); const [a, b] = await Promise.all([fetch(latestUrl, { cache: "no-store" }), fetch(`${API()}/api/v1/telemetry/series?${query}`, { cache: "no-store" })]); if (!a.ok || !b.ok) throw new Error(); const latestRows = await a.json() as Array<Point & { value?: number }>; const series = await b.json() as { points: Point[] }; if (!closed) { setLatest(latestRows.map((row) => ({ ...row, avg: row.avg ?? row.value ?? 0 }))); setPoints(series.points); setError(null); } } catch { if (!closed) setError("Telemetry history unavailable"); } };
    void load(); const timer = window.setInterval(() => void load(), 60_000); return () => { closed = true; window.clearInterval(timer); };
  }, [collectors, selected, range, refreshToken]);

  const metrics = useMemo(() => [...new Set([...latest, ...points].map((p) => p.metric))].sort(), [latest, points]);
  useEffect(() => { if (!metric && metrics.length) setMetric(metrics[0]); if (metric && !metrics.includes(metric)) setMetric(metrics[0] || ""); }, [metric, metrics]);
  const selectedCollector = (observerId: string) => collectors.find((c) => c.observer_id === observerId) ?? { observer_id: observerId, status: "unknown", available_metrics: [] };
  const preferred = (rows: Point[]) => rows.some((row) => row.variant === "device_metrics") ? rows.filter((row) => row.variant === "device_metrics") : rows;
  const chartPoints = preferred(points.filter((p) => p.metric === metric && (chartCollector === "all" || p.observer_id === chartCollector)));
  const summaryMetrics = ["battery_level", "voltage", "temperature", "channel_utilization"];
  const latestFor = (observerId: string, value: string) => preferred(latest.filter((row) => row.observer_id === observerId && row.metric === value)).sort((a, b) => String(b.observed_at || "").localeCompare(String(a.observed_at || "")))[0];
  const collectorSummary = selected.map((observerId) => ({ collector: selectedCollector(observerId), rows: summaryMetrics.map((value) => latestFor(observerId, value)).filter(Boolean) as Point[], nodes: new Set(latest.filter((row) => row.observer_id === observerId).map((row) => row.node_num)).size }));
  const featuredMetrics = ["battery_level", "voltage", "temperature", "channel_utilization"];
  const chartMetrics = showAllCharts ? metrics : metrics.filter((value) => featuredMetrics.includes(value) || value === metric);
  const online = collectors.filter((c) => c.status === "online").length;
  const toggle = (id: string) => setSelected((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id]);

  return <main className="atlas-shell telemetry-shell"><header className="topbar"><div className="brand-block"><div className="brand-mark"><Radio size={18} strokeWidth={2.3} /></div><div><div className="brand">ATLAS</div><div className="brand-sub">COLLECTOR TELEMETRY</div></div></div><div className="top-stats"><div><strong>{online}/{collectors.length}</strong><span>ONLINE</span></div><div><strong>{metrics.length}</strong><span>METRICS</span></div><div><strong>LIVE</strong><span>REFRESH 60s</span></div></div><div className="top-actions"><Link className="simple-map-link" href="/"><span>Back to map</span></Link></div></header>
    <section className="telemetry-workspace"><header className="telemetry-heading"><div><span className="eyebrow">ATLAS NETWORK OPERATIONS</span><h1>Collector Telemetry</h1><p>Radio health and readings from the managed collector fleet.</p></div><button className="telemetry-refresh" onClick={() => setRefreshToken((value) => value + 1)}>REFRESH</button></header>
      {loading && <div className="subpage-empty">Loading collector registry…</div>}{error && <div className="subpage-error">{error}</div>}
      {!loading && !error && <><section className="telemetry-summary"><article><small>COLLECTORS ONLINE</small><strong>{online}<em> / {collectors.length}</em></strong></article><article><small>SELECTED</small><strong>{selected.length}</strong></article><article><small>ACTIVE METRICS</small><strong>{metrics.length}</strong></article><article><small>VIEW RANGE</small><strong>{range.label}</strong></article></section>
        <section className="telemetry-controls telemetry-controls-clean"><div className="telemetry-collector-picker"><div className="control-heading"><span className="eyebrow">COLLECTORS</span><button onClick={() => setSelected(selected.length === collectors.length ? [] : collectors.map((c) => c.observer_id))}>{selected.length === collectors.length ? "CLEAR ALL" : "SELECT ALL"}</button></div><div className="collector-list"><button className={selected.length === collectors.length ? "selected" : ""} onClick={() => setSelected(collectors.map((c) => c.observer_id))}>ALL COLLECTORS <small>{collectors.length}</small></button>{collectors.map((c) => <button key={c.observer_id} className={selected.includes(c.observer_id) ? "selected" : ""} onClick={() => toggle(c.observer_id)}><i className={`observer-health-dot ${c.status}`} /><span>{label(c)}</span><small>{c.status}</small></button>)}</div></div><div className="telemetry-view-controls"><label>METRIC<select value={metric} onChange={(event) => setMetric(event.target.value)} disabled={!metrics.length}>{metrics.map((value) => <option key={value} value={value}>{prettyMetric(value)}</option>)}</select></label><div><span className="eyebrow">RANGE</span><div className="range-pills">{ranges.map((r) => <button key={r.label} className={range.label === r.label ? "selected" : ""} onClick={() => setRange(r)}>{r.label}</button>)}</div></div></div></section>
        <section className="telemetry-latest"><div className="section-heading"><span className="eyebrow">FLEET STATUS</span><small>One row per collector · {range.label} view</small></div>{collectorSummary.length ? <div className="latest-table fleet-table"><div className="latest-table-row latest-table-head"><span>COLLECTOR</span><span>STATUS</span><span>BATTERY</span><span>VOLTAGE</span><span>TEMP</span><span>NODES</span></div>{collectorSummary.map(({ collector, rows, nodes }) => { const value = (name: string) => rows.find((row) => row.metric === name); return <div className="latest-table-row" key={collector.observer_id}><strong><i className={`observer-health-dot ${collector.status}`} />{label(collector)}</strong><span className={`fleet-status ${collector.status}`}>{collector.status}</span><b>{value("battery_level") ? `${Number(value("battery_level")?.avg).toFixed(0)}%` : "—"}</b><b>{value("voltage") ? `${Number(value("voltage")?.avg).toFixed(2)}V` : "—"}</b><b>{value("temperature") ? `${Number(value("temperature")?.avg).toFixed(1)}°` : "—"}</b><small>{nodes || "—"}</small></div>; })}</div> : <div className="telemetry-inline-empty">Select at least one collector.</div>}</section>
        <div className="telemetry-section-bar"><span className="eyebrow">METRIC HISTORY</span><div><label className="chart-source-label">SOURCE<select value={chartCollector} onChange={(event) => setChartCollector(event.target.value)}><option value="all">All selected collectors</option>{selected.map((id) => <option key={id} value={id}>{label(selectedCollector(id))}</option>)}</select></label>{metrics.length > chartMetrics.length && <button onClick={() => setShowAllCharts((value) => !value)}>{showAllCharts ? "SHOW CORE METRICS" : `SHOW ALL ${metrics.length} METRICS`}</button>}</div></div><section className="telemetry-chart-grid">{chartMetrics.map((value) => { const metricPoints = preferred(points.filter((point) => point.metric === value && (chartCollector === "all" || point.observer_id === chartCollector))); return <article className={`telemetry-panel telemetry-chart-panel ${value === metric ? "focused" : ""}`} key={value}><header><div><span>{prettyMetric(value)}</span><small>{metricPoints.length ? `${metricPoints.length} readings` : "No readings in selected range"}</small></div><span>{metricPoints[0]?.unit || latest.find((row) => row.metric === value)?.unit || ""}</span></header>{metricPoints.length ? <Chart points={metricPoints} /> : <div className="telemetry-inline-empty chart-empty">No readings in selected range.</div>}</article>; })}{!metrics.length && <div className="telemetry-inline-empty chart-empty">Select an active collector or widen the time range to view history.</div>}</section>
      </>}
    </section><footer className="atlas-footer"><div className="atlas-footer-brand"><a className="atlas-footer-logo" href="https://lzmesh.com/" aria-label="Return to the LZMesh website"><img src="https://lzmesh.com/logos/lzmesh.png" alt="LZMesh — Off-Grid Communication" /></a><span className="atlas-revision" title="ATLAS source revision">REV {ATLAS_REVISION}</span></div><p>© 2026 LZMesh - An <a href="https://lzarc.com/" target="_blank" rel="noopener noreferrer"><span className="lzarc-wordmark"><i>LZ</i><b>ARC</b></span></a> project.</p><nav aria-label="LZMesh community links"><a href="https://discord.lzarc.com" target="_blank" rel="noopener noreferrer">Discord</a></nav></footer></main>;
}
