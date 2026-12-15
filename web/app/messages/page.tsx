"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

type Reception = { observer_id: string; observed_at: string; source: string; rx_rssi?: number | null; rx_snr?: number | null };
type Message = { message_id: string; channel_name: string; message_text: string; from_node: number; last_seen: string; receptions: Reception[] };
const API = () => (process.env.NEXT_PUBLIC_ATLAS_API_URL || window.location.origin).replace(/\/$/, "");

export default function MessagesPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [source, setSource] = useState("both");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let closed = false;
    const load = async () => {
      try {
        const response = await fetch(`${API()}/api/v1/messages?source=${source}&limit=100`, { cache: "no-store" });
        if (!response.ok) throw new Error(`Messaging API returned ${response.status}`);
        const body = await response.json() as { messages: Message[] };
        if (!closed) { setMessages(body.messages); setError(null); }
      } catch (reason) { if (!closed) setError(reason instanceof Error ? reason.message : "Messaging unavailable"); }
      finally { if (!closed) setLoading(false); }
    };
    void load();
    const timer = window.setInterval(() => void load(), 10_000);
    return () => { closed = true; window.clearInterval(timer); };
  }, [source]);
  return <main className="atlas-subpage"><header className="subpage-header"><div><span className="eyebrow">ATLAS NETWORK OPERATIONS</span><h1>Unified Messaging</h1><p>Public broadcast observations from approved Atlas RF and MQTT channels.</p></div><Link href="/">Back to map</Link></header><section className="message-controls"><span className="eyebrow">TRANSPORT</span>{["both", "rf", "mqtt"].map((value) => <button key={value} className={source === value ? "selected" : ""} onClick={() => setSource(value)}>{value === "both" ? "RF + MQTT" : value.toUpperCase()}</button>)}</section>{loading && <div className="subpage-empty">Loading approved channels…</div>}{error && <div className="subpage-error">{error}</div>}{!loading && !error && <section className="message-feed">{messages.map((message) => <article className="message-card" key={message.message_id}><header><span>{message.channel_name}</span><time>{new Date(message.last_seen).toLocaleString()}</time></header><p>{message.message_text}</p><footer><span>FROM !{message.from_node.toString(16).padStart(8, "0")}</span><span>{message.receptions.length} observation{message.receptions.length === 1 ? "" : "s"}</span><span>{[...new Set(message.receptions.map((reception) => reception.source === "RF_OBSERVED" ? "RF" : "MQTT"))].join(" + ")}</span></footer></article>)}{!messages.length && <div className="message-board"><div className="message-board-icon">▣</div><span className="eyebrow">APPROVED CHANNELS</span><h2>No messages captured yet</h2><p>Default, LZMesh, and LZRF are enabled. New broadcast messages will appear here when an opted-in collector delivers a private companion observation.</p><small>Direct messages and unapproved channels remain excluded.</small></div>}</section>}</main>;
}
