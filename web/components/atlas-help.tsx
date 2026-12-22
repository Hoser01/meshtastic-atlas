"use client";

import { Activity, CircleHelp, Crosshair, Layers3, List, MessageCircle, RadioTower, Search, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

type HelpSection = "start" | "map" | "how" | "trust" | "observers" | "fix";

const sections: Array<{ id: HelpSection; label: string }> = [
  { id: "start", label: "START HERE" },
  { id: "map", label: "MAP GUIDE" },
  { id: "how", label: "HOW DO I?" },
  { id: "trust", label: "DATA & TRUST" },
  { id: "observers", label: "OBSERVERS" },
  { id: "fix", label: "TROUBLESHOOT" },
];

const faqs = [
  ["Replay a timeline minute", "Select any timeline bin and replay starts immediately. The timeline play button pauses and resumes that replay. Click the top REPLAY indicator or press NOW to clear it and return to current activity."],
  ["Find or link to a node", "Type its name, short name, or !node ID in Network View. Select the result to open its evidence. A direct URL can use ?nodeID=!4478d329. If it has a valid retained position, the map moves to it."],
  ["Isolate a focused node", "Open Map Layers and enable Show Focused Only. Other map markers and clusters are hidden while the focused node remains highlighted with a blue ring. The network list is unchanged."],
  ["See what one node has been doing", "Select the node on the map or in Network View. Its panel shows identity, position age, unique RF gateways with observation count, relative age, full date/time, RSSI, SNR, and hops, plus recent packets with full date and time. Node Evidence separates LAST UNIQUE RF TX, LAST ADDRESSED PACKET, LATEST RF CAPTURE, and LAST NODE ACTIVITY; the last activity source is shown explicitly."],
  ["Understand a cluster number", "The number is how many positioned nodes are grouped there. Click the cluster to zoom and split it into smaller clusters or individual dots."],
  ["Return to the LZMesh region", "Press the crosshair button. It frames Joplin, Springfield, and Fayetteville. ATLAS will not force you back after you manually move the map."],
  ["Show only direct ATLAS reception", "Open Provenance and leave RF observed enabled. Turn off Remote gateway RF and MQTT network."],
  ["See recent packet movement", "Enable Live Packet Paths under Map Layers. Lines and moving dots appear only when both required endpoints have usable positions, and they expire quickly."],
  ["Inspect packet evidence", "Select a packet from Packet activity. Each row includes the full local date and time, direction, and source. Its evidence opens in a popout with FIRST, PREV, NEXT, and LAST controls, plus FROM/TO, RF/MQTT path, gateway, capture status, delivery uncertainty, and decoded telemetry details when available."],
  ["Follow a packet", "Open a packet from Packet activity, then choose Follow Packet. ATLAS highlights the known sender, destination, observer, and any explicit traceroute segments."],
  ["Make text easier to read", "Use the TEXT slider in the title bar. It changes interface text and panels without changing the map zoom; 100% keeps the standard ATLAS size."],
  ["Switch map theme", "Use the moon or sun button in the title bar to switch between dark and light interface themes. The Carto basemap changes with it."],
  ["Open the simpler LZMesh map", "Select Simple Map beside the text-size controls. It opens map.lzmesh.com for a cleaner, traditional node-map view without ATLAS evidence and analysis tools."],
  ["Open Unified Messaging", "Select the speech-bubble Unified Messaging button beside Live Verified Data in the title bar. It opens the live, channel-separated message board at /messages."],
  ["Tell whether a node is live", "Brightness and glow follow recent packet activity. Position age is shown separately in Node Evidence; an old position does not automatically mean the node is active."],
  ["Use the heatmaps", "RF Reachability summarizes observed ability to reach collectors, weighted by hops. Activity Heatmap shows where recent packets concentrate. Neither one is a terrain prediction."],
];

function Plain({ children }: { children: ReactNode }) {
  return <p className="plain-language"><b>PLAIN ENGLISH</b><span>{children}</span></p>;
}

function AnnotatedMap() {
  return <div className="annotated-map" aria-label="Annotated ATLAS screen layout">
      <div className="annotated-top"><b>ATLAS</b><i /><i /><span>● LIVE</span><em>− &nbsp; + &nbsp; SIMPLE MAP &nbsp; ?</em></div>
    <div className="annotated-body">
      <div className="annotated-network"><small>NETWORK VIEW</small><span><Search size={10} /> Find node…</span><hr /><b>Nodes by last heard</b></div>
      <div className="annotated-controls"><Crosshair size={11} /><SlidersHorizontal size={11} /><Layers3 size={11} /></div>
      <div className="annotated-quality">UNIQUE&nbsp;&nbsp; REPEATS&nbsp;&nbsp; DECRYPT&nbsp;&nbsp; GATEWAYS&nbsp;&nbsp; ERRORS</div>
      <div className="annotated-node one" /><div className="annotated-node two" /><div className="annotated-node three" />
      <div className="annotated-feed"><small>PACKET ACTIVITY</small><p /><p /><p /></div>
      <div className="annotated-time">LAST 15 MINUTES <i /><i /><i /><i /></div>
      <b className="guide-pin pin-1">1</b><b className="guide-pin pin-2">2</b><b className="guide-pin pin-3">3</b><b className="guide-pin pin-4">4</b><b className="guide-pin pin-5">5</b><b className="guide-pin pin-6">6</b>
    </div>
    <ol className="annotated-key">
      <li><b>1</b><span><strong>Network View</strong> Find nodes and open their evidence.</span></li>
      <li><b>2</b><span><strong>Map controls</strong> Reset view, filter provenance, choose layers, and zoom.</span></li>
      <li><b>3</b><span><strong>Data quality</strong> Unique packets, repeats, decrypt rate, gateways, and warnings.</span></li>
      <li><b>4</b><span><strong>Map</strong> Nodes, clusters, heatmaps, and short-lived packet paths.</span></li>
      <li><b>5</b><span><strong>Packet activity</strong> The newest decoded events with full date/time; select one for evidence.</span></li>
      <li><b>6</b><span><strong>Timeline</strong> Fifteen one-minute bins; select a bin to inspect it.</span></li>
    </ol>
  </div>;
}

export function HelpCenter({ onClose, onStartTour, legend }: { onClose: () => void; onStartTour: () => void; legend: ReactNode }) {
  const [section, setSection] = useState<HelpSection>("start");
  return <div className="help-backdrop" role="presentation" onClick={onClose}>
    <section className="help-dialog help-center glass-panel" role="dialog" aria-modal="true" aria-labelledby="atlas-help-title" onClick={(event) => event.stopPropagation()}>
      <button className="detail-close" onClick={onClose} aria-label="Close help"><X size={17} /></button>
      <div className="help-heading"><span className="help-icon"><CircleHelp size={20} /></span><span><small>ATLAS HELP CENTER</small><h2 id="atlas-help-title">What would you like to do?</h2></span></div>
      <nav className="help-nav" aria-label="Help topics">{sections.map((item) => <button key={item.id} className={section === item.id ? "active" : ""} onClick={() => setSection(item.id)}>{item.label}</button>)}</nav>
      <div className="help-body">
        {section === "start" && <>
          <div className="help-hero"><span><b>NEW TO ATLAS?</b><h3>Take the two-minute map tour</h3><p>ATLAS will point to the real controls and explain them one at a time. The tour never starts automatically.</p></span><button onClick={onStartTour}>START GUIDED TOUR <Activity size={14} /></button></div>
          <h3>WHAT ATLAS IS</h3>
          <div className="help-copy"><p>ATLAS is a live evidence map for LZMesh. It combines observations from read-only radio collectors and Meshtastic MQTT, then keeps the provenance of every observation.</p><Plain>It shows where nodes are and what the mesh has recently seen—while telling you how ATLAS learned each fact.</Plain></div>
          <h3>THREE THINGS TO TRY</h3>
          <div className="help-cards"><span><Search size={16} /><b>Find a node</b><small>Search by name or !node ID, then select it.</small></span><span><Layers3 size={16} /><b>Choose a layer</b><small>Turn packet paths or either heatmap on and off.</small></span><span><List size={16} /><b>Inspect activity</b><small>Select a recent packet to open navigable evidence.</small></span><span><MessageCircle size={16} /><b>Read messages</b><small>Open Unified Messaging for live, channel-separated messages.</small></span></div>
          <h3>LIVE, REPLAY, AND PAUSED</h3>
          <div className="help-copy"><p><b>LIVE</b> uses a pulsing red dot with green text. <b>REPLAY</b> is purple and appears whenever a timeline minute is selected. <b>PAUSED</b> is yellow. The status indicator is also a button: click it at any time to clear replay and return to live activity.</p><Plain>Red pulse means you are watching now. Purple means you are looking back. Yellow means updates are paused. Click the label to get back to now.</Plain></div>
          <div className="help-caution"><b>REMEMBER</b><p>ATLAS reports evidence, not certainty it does not possess. Missing animation does not mean missing traffic; an endpoint may simply lack a usable position.</p></div>
        </>}
        {section === "map" && <>
          <h3>THE SCREEN AT A GLANCE</h3><AnnotatedMap />
          <h3>COLORS, LINES, AND LAYERS</h3>{legend}
        </>}
        {section === "how" && <><h3>COMMON QUESTIONS</h3><div className="how-list">{faqs.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}</div></>}
        {section === "trust" && <>
          <h3>PROVENANCE: WHERE DID THIS COME FROM?</h3>
          <div className="trust-grid">
            <article className="rf"><b>RF OBSERVED</b><p>A radio attached to an ATLAS collector directly received the packet.</p><Plain>An ATLAS station actually heard it over the air.</Plain></article>
            <article className="remote"><b>REMOTE GATEWAY RF</b><p>A trusted MQTT gateway reported that its radio directly received the packet.</p><Plain>Another trusted station says it heard it over the air.</Plain></article>
            <article className="mqtt"><b>MQTT NETWORK</b><p>The packet arrived through the broker without direct-RF proof at an ATLAS collector.</p><Plain>We saw it online, but cannot claim our radio heard it.</Plain></article>
            <article className="local"><b>LOCAL TRANSMISSION</b><p>A connected observer radio originated or queued the packet.</p><Plain>One of our stations was sending it.</Plain></article>
            <article className="metadata"><b>LOCAL METADATA</b><p>ATLAS recorded node metadata such as position or identity without RF packet evidence.</p><Plain>ATLAS learned something about the node, but this row is not proof of a radio packet.</Plain></article>
          </div>
          <h3>RF EVIDENCE STATES</h3>
          <div className="help-copy"><p><b>LAST UNIQUE RF TX</b> means a unique packet was observed with this node as the sender. <b>LAST ADDRESSED PACKET</b> means the packet destination matched the node; it does not prove delivery. <b>LATEST RF CAPTURE</b> may be unique or a duplicate of an older packet and involves this node as sender or destination. <b>LAST NODE ACTIVITY</b> is broader and shows the actual source, such as local TX, RF observed, MQTT network, or local metadata. “NO EVIDENCE” and its category-specific explanation mean no qualifying record was found for that category in ATLAS; they do not mean the node was never seen.</p><Plain>“Heard” tells you what a gateway captured. “Addressed” tells you where the packet was aimed. “Duplicate” means the capture was retained even though the packet was seen earlier. Neither hearing nor addressing alone proves that the destination radio received, processed, or acknowledged it.</Plain></div>
          <h3>TELEMETRY IN PACKET EVIDENCE</h3>
          <div className="help-copy"><p>Decoded telemetry is shown inside PACKET EVIDENCE when the packet carries it. ATLAS keeps the node&apos;s measurement time separate from the gateway capture time, so delayed or replayed data is not mistaken for a current reading.</p></div>
          <h3>MEASURED, INFERRED, AND PREDICTED</h3>
          <div className="help-copy"><p><b>Measured</b> means collector evidence such as RSSI and SNR from a direct reception. <b>Inferred reachability</b> uses reported hops to show that a positioned node reached a collector, but does not invent the relay route. <b>Predicted RF coverage</b> starts with nightly terrain models from collectors and a capped set of stable, geographically distributed RF-active mesh anchors. Secondary anchors use shorter range, lower antenna height, and additional loss. A deeper RF history calibrates the result; only dense multihop evidence corroborated by multiple observers may add a small one-cell marginal footprint. Activity alone never creates coverage. Up to fifteen yellow stars identify separated, uncovered planning areas selected from corroborated RF demand, nearby modeled coverage, and local 3DEP elevation; five slots are reserved for closer southwest Missouri infill.</p><Plain>Measured is what a radio heard. Inferred is what packets repeatedly prove about reaching the mesh. Predicted uses collectors and trustworthy fixed mesh nodes, then cautiously fills small gaps where repeated RF history supports it. A yellow star says “this general area may be worth surveying for another node,” not “install at this exact spot.” It is still an estimate—not a promise that a radio will work there.</Plain></div>
          <div className="help-caution"><b>ATLAS DOES NOT CLAIM</b><p>A sender and receiver prove every relay between them; MQTT proves local RF reception; NeighborInfo is a collector measurement; or a heatmap is a precise signal boundary.</p></div>
        </>}
        {section === "observers" && <>
          <div className="help-hero"><span><b>NETWORK OPERATIONS</b><h3>Is every observer healthy?</h3><p>Open the radio-tower icon in the title bar for live collector, MUX, delivery, and RF status.</p></span><RadioTower size={28} /></div>
          <h3>OBSERVER STATES</h3>
          <div className="trust-grid">
            <article className="local"><b>ONLINE</b><p>The heartbeat is current, the MUX is connected, and no events are waiting for delivery.</p><Plain>The collector and its radio connection are working.</Plain></article>
            <article className="remote"><b>DEGRADED</b><p>The heartbeat is current, but the MUX is disconnected or the delivery queue is not empty.</p><Plain>The collector called home, but one part needs attention.</Plain></article>
            <article className="rf"><b>OFFLINE</b><p>No collector heartbeat has arrived for more than 180 seconds.</p><Plain>ATLAS has not heard from this observer recently.</Plain></article>
            <article className="mqtt"><b>QUIET</b><p>The observer is online, but it has not contributed a unique direct-RF observation within the last hour.</p><Plain>It is connected; the radio simply has not reported recent RF traffic.</Plain></article>
          </div>
          <h3>WHAT THE NUMBERS MEAN</h3>
          <div className="how-list">
            <details open><summary>MUX frames and connection epoch</summary><p>MUX frames count data seen during the current collector connection. The connection epoch increases when the collector reconnects to the MUX. A frame count that remains frozen while local device telemetry is expected can indicate a stale radio connection.</p></details>
            <details><summary>Delivery queue</summary><p>Events are retained locally when ATLAS cannot be reached. A temporary nonzero queue is expected during an outage; it should return to zero after connectivity recovers.</p></details>
            <details><summary>Last RF observation</summary><p>The newest unique direct-radio reception credited to that observer. MQTT-only traffic does not refresh this value. It describes what the observer heard, not necessarily RF evidence involving the observer node itself; use Node Evidence for node-specific RF truth.</p></details>
            <details><summary>Warnings</summary><p>Collector connection errors recorded during the last 24 hours. Old warnings can remain visible after the underlying problem has recovered.</p></details>
          </div>
        </>}
        {section === "fix" && <>
          <h3>QUICK FIXES</h3>
          <div className="how-list">
            <details open><summary>The map is blank or slow to appear</summary><p>Give the initial data synchronization a moment, then reload once. Check that map tiles are not blocked by a content blocker or restrictive network.</p></details>
            <details><summary>A node has no marker</summary><p>Open its evidence. It may have no valid position, may be outside the current view, or may have aged out of live-map visibility. ATLAS still retains its identity and last valid position when known.</p></details>
            <details><summary>I see no moving packet dots</summary><p>Enable Live Packet Paths. Animation also needs usable positions for the endpoints. It lasts about 15 seconds and is intentionally not a permanent route display.</p></details>
            <details><summary>A line does not show the real relay path</summary><p>Most packets provide endpoints and hop counts, not every relay identity. Dashed logical lines do not claim a physical route. Explicit traceroute segments use the thin blue style.</p></details>
            <details><summary>A node shows the wrong place</summary><p>Check Position Age in Node Evidence. ATLAS retains the last valid position until the node reports a newer one. A reported 0,0 is rejected as incorrectly configured.</p></details>
            <details><summary>The mobile screen is crowded</summary><p>Close Node Evidence or Network View when finished. The timeline is intentionally hidden on small screens so it does not cover map controls.</p></details>
          </div>
          <p className="help-version">HELP CONTENT · ATLAS WEB 0.3.55</p>
        </>}
      </div>
    </section>
  </div>;
}

type TourStep = { target: string; title: string; text: string; opensNode?: boolean; opensLayers?: boolean; opensObservers?: boolean };
const tourSteps: TourStep[] = [
  { target: "[data-tour='topbar']", title: "Status and display", text: "A pulsing red dot means LIVE, purple means REPLAY, and yellow means PAUSED. Click the status indicator to return to live activity. Use TEXT for 70–130% interface sizing, with 100% as the standard size, and the moon/sun button for dark or light interface and map themes. This bar also shows network totals, Simple Map, observer health, Help, and the legend." },
  { target: "[data-tour='simple-map']", title: "Simple Map", text: "Use this button when you want the cleaner, traditional LZMesh node map at map.lzmesh.com instead of ATLAS evidence, provenance, packet, and coverage tools." },
  { target: "[data-tour='unified-messaging']", title: "Unified Messaging", text: "The speech-bubble button beside Live Verified Data opens Unified Messaging at /messages. It shows approved messages continuously, separated by channel, with RF and MQTT transport labels and safe link previews." },
  { target: "[data-tour='observer-control']", title: "Observer health", text: "The radio-tower button opens network operations. It shows whether each remote collector, its MUX connection, and delivery path are healthy." },
  { target: "[data-tour='observer-detail']", title: "Observer details", text: "ATLAS opened the dashboard and selected an observer. Online means its heartbeat, MUX, and queue are healthy. Quiet means it is connected but has not supplied unique direct-RF evidence within an hour. Inspect uptime, frame progress, reconnect epoch, queue depth, recent RF, warnings, and registered site information here.", opensObservers: true },
  { target: "[data-tour='network']", title: "Find and filter nodes", text: "Search by name or ID. The list has one row per known node, ordered by when it was last heard." },
  { target: "[data-tour='map-tools']", title: "Map controls", text: "Reset the regional view, open provenance or layers, and change map zoom." },
  { target: "[data-tour='layers']", title: "Map layers", text: "Layers has been opened for you. Toggle nodes, Predicted RF Coverage and its yellow opportunity stars, RF Reachability, recent Activity Heatmap, or Live Packet Paths. These overlays answer different questions and can be combined.", opensLayers: true },
  { target: "[data-tour='quality']", title: "Data quality", text: "Open this strip to inspect unique packets, repeats, decrypt success, gateways, and data warnings." },
  { target: "[data-tour='node-evidence']", title: "Node Evidence", text: "This popout answers four separate questions: LAST UNIQUE RF TX asks whether a unique RF packet had this node as sender; LAST ADDRESSED PACKET asks whether a packet destination matched it; LATEST RF CAPTURE is the newest capture involving it and may be UNIQUE or DUPLICATE; LAST NODE ACTIVITY is broader and shows the actual source, such as LOCAL TX, RF OBSERVED, MQTT NETWORK, or LOCAL METADATA. Each card shows age, full date/time, result, and context. A category-specific NO EVIDENCE message means no qualifying ATLAS record for that question—not that the node was never seen. Packet evidence also includes direction, gateway/MQTT path, delivery uncertainty, and decoded telemetry with node time versus capture time.", opensNode: true },
  { target: "[data-tour='activity']", title: "Packet activity", text: "Each packet row includes its full local date and time, direction, and evidence source. Select a recent event to open the packet-evidence popout, which shows FROM/TO, RF gateway evidence, MQTT transport, UNIQUE or DUPLICATE capture status, delivery uncertainty, and decoded telemetry when present. Use FIRST, PREV, NEXT, and LAST to browse the node's packet history, or follow known endpoints on the map." },
  { target: "[data-tour='timeline']", title: "Recent history", text: "Each bar is one minute. Select a bin to start its replay immediately. The play button pauses or resumes it. Press NOW—or click the purple REPLAY indicator—to return to live activity." },
  { target: "[data-tour='footer']", title: "LZMesh links and revision", text: "The LZMesh badge returns to the main community website. REV identifies the short source revision currently displayed by ATLAS; it is an identifier, not a link. The copyright identifies ATLAS as an LZMesh project, and desktop links open the community channels." },
];

export function GuidedTour({ onClose, onShowNode, onShowLayers, onShowObservers }: { onClose: () => void; onShowNode: () => void; onShowLayers: () => void; onShowObservers: (open: boolean) => void }) {
  const showNode = useRef(onShowNode);
  const showLayers = useRef(onShowLayers);
  const showObservers = useRef(onShowObservers);
  useEffect(() => { showNode.current = onShowNode; }, [onShowNode]);
  useEffect(() => { showLayers.current = onShowLayers; }, [onShowLayers]);
  useEffect(() => { showObservers.current = onShowObservers; }, [onShowObservers]);
  const [visibleSteps, setVisibleSteps] = useState<TourStep[]>([]);
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const step = visibleSteps[index];
  // Resolve responsive targets after mount; hidden mobile controls are skipped.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setVisibleSteps(tourSteps.filter((candidate) => {
    if (candidate.opensNode || candidate.opensObservers) return true;
    const element = document.querySelector(candidate.target);
    if (!(element instanceof HTMLElement)) return false;
    const bounds = element.getBoundingClientRect();
    return bounds.width > 0 && bounds.height > 0 && bounds.right > 0 && bounds.left < window.innerWidth;
  })), []);
  useEffect(() => {
    if (!step) return;
    showObservers.current(Boolean(step.opensObservers));
    if (step.opensNode) showNode.current();
    if (step.opensLayers) showLayers.current();
    const update = () => setRect(document.querySelector(step.target)?.getBoundingClientRect() ?? null);
    const frame = window.setTimeout(update, step.opensNode || step.opensLayers || step.opensObservers ? 550 : 0);
    window.addEventListener("resize", update);
    return () => { window.clearTimeout(frame); window.removeEventListener("resize", update); };
  }, [step]);
  if (!step || !rect) return null;
  return <div className="tour-layer" role="dialog" aria-modal="true" aria-label="ATLAS guided tour">
    <div className="tour-highlight" style={{ left: Math.max(5, rect.left - 5), top: Math.max(5, rect.top - 5), width: Math.min(window.innerWidth - 10, rect.width + 10), height: rect.height + 10 }} />
    <div className="tour-card glass-panel"><button className="detail-close" onClick={onClose} aria-label="End tour"><X size={16} /></button><small>GUIDED TOUR · {index + 1} OF {visibleSteps.length}</small><h2>{step.title}</h2><p>{step.text}</p><div><button onClick={onClose}>END TOUR</button><span /><button disabled={index === 0} onClick={() => setIndex(index - 1)}>BACK</button><button className="primary" onClick={() => index + 1 === visibleSteps.length ? onClose() : setIndex(index + 1)}>{index + 1 === visibleSteps.length ? "FINISH" : "NEXT"}</button></div></div>
  </div>;
}
