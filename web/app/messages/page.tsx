"use client";

import { Moon, Radio, Sun } from "lucide-react";
import { CSSProperties, useEffect, useMemo, useState } from "react";
import { ATLAS_REVISION } from "../../lib/build-info";

type Reception = { observer_id: string; observed_at: string; source: string; rx_rssi?: number | null; rx_snr?: number | null };
type Message = { message_id: string; channel_name: string; message_text: string; from_node: number; from_short_name?: string | null; from_long_name?: string | null; last_seen: string; receptions: Reception[] };
type LinkPreview = { url: string; title?: string | null; description?: string | null; image?: string | null; unavailable?: boolean };
type Transport = "both" | "rf" | "mqtt";
const channels = ["Default", "LZMesh", "LZRF"];
const API = () => (process.env.NEXT_PUBLIC_ATLAS_API_URL || window.location.origin).replace(/\/$/, "");
const sourceLabel = (source: Transport) => source === "both" ? "RF + MQTT" : source.toUpperCase();
const hasSource = (message: Message, source: Transport) => source === "both" || message.receptions.some((reception) => reception.source === (source === "rf" ? "RF_OBSERVED" : "MQTT_NETWORK"));
const urlPattern = /https?:\/\/[^\s<]+/gi;

function LinkPreviewCard({ url }: { url: string }) {
  const [preview, setPreview] = useState<LinkPreview | null>(null);
  useEffect(() => {
    let closed = false;
    void fetch(`${API()}/api/v1/link-preview?url=${encodeURIComponent(url)}`, { cache: "force-cache" })
      .then((response) => response.ok ? response.json() as Promise<LinkPreview> : null)
      .then((value) => { if (!closed && value) setPreview(value); })
      .catch(() => { if (!closed) setPreview({ url, unavailable: true }); });
    return () => { closed = true; };
  }, [url]);
  let parsed: URL;
  try { parsed = new URL(url); } catch { return null; }
  const unavailable = preview?.unavailable === true;
  return <a className={`message-link-preview${unavailable ? " unavailable" : ""}`} href={parsed.toString()} target="_blank" rel="noopener noreferrer">
    {!unavailable && preview?.image && <img src={preview.image} alt="" loading="lazy" />}
    <span className="message-link-preview-label">{unavailable ? "PREVIEW UNAVAILABLE" : "LINK PREVIEW"}</span>
    <strong>{unavailable ? "Preview unavailable" : (preview?.title || parsed.hostname)}</strong>
    <small>{unavailable ? "This link could not be previewed." : (preview?.description || (parsed.pathname === "/" ? "Open link" : parsed.pathname))}</small>
  </a>;
}

function MessageBody({ text }: { text: string }) {
  const parts = text.split(urlPattern);
  const urls = text.match(urlPattern) || [];
  return <>
    <p>{parts.map((part, index) => <span key={`${part}-${index}`}>{part}{urls[index] && <a className="message-link" href={urls[index]} target="_blank" rel="noopener noreferrer">{urls[index]}</a>}</span>)}</p>
    {urls.map((value) => {
      return <LinkPreviewCard url={value} key={value} />;
    })}
  </>;
}

function MessageCard({ message, source }: { message: Message; source: Transport }) {
  const receptions = source === "both" ? message.receptions : message.receptions.filter((reception) => reception.source === (source === "rf" ? "RF_OBSERVED" : "MQTT_NETWORK"));
  const shortName = message.from_short_name || "Unnamed";
  const longName = message.from_long_name || "Long name unavailable";
  const transports = [...new Set(receptions.map((reception) => reception.source === "RF_OBSERVED" ? "RF" : "MQTT"))];
  return <article className="message-card"><header><div className="message-sender"><strong>{shortName}</strong><small>{longName}</small></div><div><span>{new Date(message.last_seen).toLocaleTimeString()}</span><time>{new Date(message.last_seen).toLocaleDateString()}</time></div></header><MessageBody text={message.message_text} /><footer><span>FROM !{message.from_node.toString(16).padStart(8, "0")}</span><span>{receptions.length} {receptions.length === 1 ? "observation" : "observations"}</span><span className={`message-transport ${transports.length === 1 ? transports[0].toLowerCase() : "mixed"}`}>{transports.join(" + ")}</span></footer></article>;
}

export default function MessagesPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [sources, setSources] = useState<Record<string, Transport>>(() => Object.fromEntries(channels.map((channel) => [channel, "both"])));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [channel, setChannel] = useState(channels[0]);
  const [scale, setScale] = useState(() => {
    if (typeof window === "undefined") return 100;
    const stored = Number(window.localStorage.getItem("atlas-ui-scale-v2"));
    return Number.isFinite(stored) && stored >= 70 && stored <= 130 ? stored : 100;
  });
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    if (typeof document !== "undefined" && document.documentElement.dataset.theme === "light") return "light";
    if (typeof window !== "undefined" && window.localStorage.getItem("atlas-theme") === "light") return "light";
    return "dark";
  });
  useEffect(() => {
    let closed = false;
    const load = async () => {
      try {
        const response = await fetch(`${API()}/api/v1/messages?source=both&limit=200`, { cache: "no-store" });
        if (!response.ok) throw new Error(`Messaging API returned ${response.status}`);
        const body = await response.json() as { messages: Message[] };
        if (!closed) { setMessages(body.messages); setError(null); }
      } catch (reason) { if (!closed) setError(reason instanceof Error ? reason.message : "Messaging unavailable"); }
      finally { if (!closed) setLoading(false); }
    };
    void load();
    const stream = new EventSource(`${API()}/api/v1/live`);
    let refreshTimer: number | undefined;
    const scheduleLoad = () => {
      if (refreshTimer !== undefined) return;
      refreshTimer = window.setTimeout(() => { refreshTimer = undefined; void load(); }, 250);
    };
    stream.onmessage = scheduleLoad;
    stream.addEventListener("private_message", scheduleLoad);
    return () => { closed = true; stream.close(); if (refreshTimer !== undefined) window.clearTimeout(refreshTimer); };
  }, []);
  useEffect(() => {
    window.localStorage.setItem("atlas-ui-scale-v2", String(scale));
  }, [scale]);
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    window.localStorage.setItem("atlas-theme", next);
    setTheme(next);
  };
  const grouped = useMemo(() => Object.fromEntries(channels.map((channel) => [channel, messages.filter((message) => message.channel_name.toLowerCase() === channel.toLowerCase())])), [messages]);

  return <main className="atlas-shell messages-shell" style={{ "--ui-scale": (scale / 100) * 1.4 } as CSSProperties}>
    <header className="topbar"><a className="brand-block messages-brand-link" href="https://atlas.lzmesh.com/" aria-label="Back to Atlas"><div className="brand-mark"><Radio size={18} strokeWidth={2.3} /></div><div><div className="brand">ATLAS</div><div className="brand-sub">UNIFIED MESSAGING</div></div></a><div className="top-stats"><div><strong>{messages.length}</strong><span>MESSAGES</span></div><div><strong>{channels.length}</strong><span>CHANNELS</span></div><div><strong>LIVE</strong><span>STREAM</span></div></div><div className="top-actions"><label className="text-scale-control"><span>TEXT</span><input aria-label="Text scale" type="range" min="70" max="130" step="5" value={scale} onChange={(event) => setScale(Number(event.target.value))} /><output>{scale}%</output></label><button className="icon-button theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`} title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}>{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</button><a className="simple-map-link" href="https://atlas.lzmesh.com/"><span>Back to Atlas</span></a></div></header>
    <section className="messages-workspace"><header className="messages-heading"><div><span className="eyebrow">ATLAS NETWORK OPERATIONS</span><h1>Unified Messaging</h1><p>Approved broadcast observations, separated by channel and transport.</p></div><div className="messages-legend"><span><i className="transport-dot rf" /> RF</span><span><i className="transport-dot mqtt" /> MQTT</span></div></header>
      {loading && <div className="subpage-empty">Loading approved channels…</div>}{error && <div className="subpage-error">{error}</div>}
      {!loading && !error && <><nav className="mobile-channel-selector" aria-label="Message channel selector">{channels.map((name) => <button key={name} className={channel === name ? "selected" : ""} onClick={() => setChannel(name)}>{name}<strong>{grouped[name].length}</strong></button>)}</nav><section className="message-columns" aria-label="Approved message channels">{channels.map((name) => { const source = sources[name]; const channelMessages = grouped[name].filter((message) => hasSource(message, source)); return <article className={`message-column ${channel === name ? "active-mobile-channel" : ""}`} key={name}><header className="message-column-header"><div><span className="eyebrow">CHANNEL {String(channels.indexOf(name)).padStart(2, "0")}</span><h2>{name}</h2></div><strong>{channelMessages.length}</strong></header><nav className="message-column-filters" aria-label={`${name} transport filter`}>{(["both", "rf", "mqtt"] as Transport[]).map((value) => <button key={value} className={source === value ? "selected" : ""} onClick={() => setSources((current) => ({ ...current, [name]: value }))}>{sourceLabel(value)}</button>)}</nav><div className="message-column-scroll">{channelMessages.map((message) => <MessageCard key={message.message_id} message={message} source={source} />)}{!channelMessages.length && <div className="message-column-empty">No {source === "both" ? "approved" : sourceLabel(source)} messages yet.</div>}</div></article>; })}</section></>}
    </section>
    <footer className="atlas-footer"><div className="atlas-footer-brand"><a className="atlas-footer-logo" href="https://lzmesh.com/" aria-label="Return to the LZMesh website"><img src="https://lzmesh.com/logos/lzmesh.png" alt="LZMesh — Off-Grid Communication" /></a><span className="atlas-revision" title="ATLAS source revision">REV {ATLAS_REVISION}</span></div><p>© 2026 LZMesh - An <a href="https://lzarc.com/" target="_blank" rel="noopener noreferrer"><span className="lzarc-wordmark"><i>LZ</i><b>ARC</b></span></a> project.</p><nav aria-label="LZMesh community links"><a href="https://discord.lzarc.com" target="_blank" rel="noopener noreferrer">Discord</a><a href="https://www.facebook.com/groups/lzmesh" target="_blank" rel="noopener noreferrer">Facebook</a><a href="https://www.instagram.com/lzmesh_lzarc/" target="_blank" rel="noopener noreferrer">Instagram</a></nav></footer>
  </main>;
}
