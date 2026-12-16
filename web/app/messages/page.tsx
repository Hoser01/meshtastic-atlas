"use client";

import Link from "next/link";
import { Radio } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

type Reception = { observer_id: string; observed_at: string; source: string; rx_rssi?: number | null; rx_snr?: number | null };
type Message = { message_id: string; channel_name: string; message_text: string; from_node: number; from_short_name?: string | null; from_long_name?: string | null; last_seen: string; receptions: Reception[] };
type Transport = "both" | "rf" | "mqtt";
const channels = ["Default", "LZMesh", "LZRF"];
const API = () => (process.env.NEXT_PUBLIC_ATLAS_API_URL || window.location.origin).replace(/\/$/, "");
const sourceLabel = (source: Transport) => source === "both" ? "RF + MQTT" : source.toUpperCase();
const hasSource = (message: Message, source: Transport) => source === "both" || message.receptions.some((reception) => reception.source === (source === "rf" ? "RF_OBSERVED" : "MQTT_NETWORK"));

function MessageCard({ message, source }: { message: Message; source: Transport }) {
  const receptions = source === "both" ? message.receptions : message.receptions.filter((reception) => reception.source === (source === "rf" ? "RF_OBSERVED" : "MQTT_NETWORK"));
  const shortName = message.from_short_name || "Unnamed";
  const longName = message.from_long_name || "Long name unavailable";
  return <article className="message-card"><header><div className="message-sender"><strong>{shortName}</strong><small>{longName}</small></div><div><span>{new Date(message.last_seen).toLocaleTimeString()}</span><time>{new Date(message.last_seen).toLocaleDateString()}</time></div></header><p>{message.message_text}</p><footer><span>FROM !{message.from_node.toString(16).padStart(8, "0")}</span><span>{receptions.length} {receptions.length === 1 ? "observation" : "observations"}</span><span>{[...new Set(receptions.map((reception) => reception.source === "RF_OBSERVED" ? "RF" : "MQTT"))].join(" + ")}</span></footer></article>;
}

export default function MessagesPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [sources, setSources] = useState<Record<string, Transport>>(() => Object.fromEntries(channels.map((channel) => [channel, "both"])));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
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
    const timer = window.setInterval(() => void load(), 10_000);
    return () => { closed = true; window.clearInterval(timer); };
  }, []);
  const grouped = useMemo(() => Object.fromEntries(channels.map((channel) => [channel, messages.filter((message) => message.channel_name.toLowerCase() === channel.toLowerCase())])), [messages]);

  return <main className="atlas-shell messages-shell">
    <header className="topbar"><div className="brand-block"><div className="brand-mark"><Radio size={18} strokeWidth={2.3} /></div><div><div className="brand">ATLAS</div><div className="brand-sub">UNIFIED MESSAGING</div></div></div><div className="top-stats"><div><strong>{messages.length}</strong><span>MESSAGES</span></div><div><strong>{channels.length}</strong><span>CHANNELS</span></div><div><strong>LIVE</strong><span>REFRESH 10s</span></div></div><div className="top-actions"><Link className="simple-map-link" href="/"><span>Back to map</span></Link></div></header>
    <section className="messages-workspace"><header className="messages-heading"><div><span className="eyebrow">ATLAS NETWORK OPERATIONS</span><h1>Unified Messaging</h1><p>Approved broadcast observations, separated by channel and transport.</p></div><div className="messages-legend"><span><i className="transport-dot rf" /> RF</span><span><i className="transport-dot mqtt" /> MQTT</span></div></header>
      {loading && <div className="subpage-empty">Loading approved channels…</div>}{error && <div className="subpage-error">{error}</div>}
      {!loading && !error && <section className="message-columns" aria-label="Approved message channels">{channels.map((channel) => { const source = sources[channel]; const channelMessages = grouped[channel].filter((message) => hasSource(message, source)); return <article className="message-column" key={channel}><header className="message-column-header"><div><span className="eyebrow">CHANNEL {String(channels.indexOf(channel)).padStart(2, "0")}</span><h2>{channel}</h2></div><strong>{channelMessages.length}</strong></header><nav className="message-column-filters" aria-label={`${channel} transport filter`}>{(["both", "rf", "mqtt"] as Transport[]).map((value) => <button key={value} className={source === value ? "selected" : ""} onClick={() => setSources((current) => ({ ...current, [channel]: value }))}>{sourceLabel(value)}</button>)}</nav><div className="message-column-scroll">{channelMessages.map((message) => <MessageCard key={message.message_id} message={message} source={source} />)}{!channelMessages.length && <div className="message-column-empty">No {source === "both" ? "approved" : sourceLabel(source)} messages yet.</div>}</div></article>; })}</section>}
    </section>
    <footer className="atlas-footer"><a className="atlas-footer-logo" href="https://lzmesh.com/" aria-label="Return to the LZMesh website"><img src="https://lzmesh.com/logos/lzmesh.png" alt="LZMesh — Off-Grid Communication" /></a><p>© 2026 LZMesh - An <a href="https://lzarc.com/" target="_blank" rel="noopener noreferrer"><span className="lzarc-wordmark"><i>LZ</i><b>ARC</b></span></a> project.</p><nav aria-label="LZMesh community links"><a href="https://discord.lzarc.com" target="_blank" rel="noopener noreferrer">Discord</a><a href="https://www.facebook.com/groups/lzmesh" target="_blank" rel="noopener noreferrer">Facebook</a><a href="https://www.instagram.com/lzmesh_lzarc/" target="_blank" rel="noopener noreferrer">Instagram</a></nav></footer>
  </main>;
}
