# ATLAS changelog

This file is the running record of user-visible, operational, schema, deployment,
and performance changes. Every production change should add an entry under
`Unreleased` before it is committed. At release time, move those entries beneath
a dated version heading. Record behavior and migration impact, but never tokens,
channel keys, private addresses, packet payloads, or other secrets.

The repository version is authoritative. Deployment-specific incident evidence
and rollback archives stay on the server and are not committed.

## Unreleased

### Node detail loading

- Fixed map-marker node selection so the panel always requests the full node
  detail and packet activity records, including when the same node is selected
  again. Lightweight map summaries are no longer allowed to leave the panel
  stuck without the RF evidence fields.

### Web deployment guard

- Documented the required guarded build, explicit revision injection, and
  compiled-output checks that prevent a keyless Carto map or `REV DEV` footer
  from being deployed by the legacy installed wrapper.

### Node evidence card clarity

- Cleaned up the four Node Evidence recency cards with consistent category,
  age, timestamp, result, and context rows. The panel now says `LAST NODE
  ACTIVITY` and shows its actual source instead of implying that every recent
  event was RF reception.
- Replaced generic `NOT OBSERVED` states with category-specific absence
  messages such as `NO UNIQUE PACKET WITH NODE AS SENDER` and `NO RF CAPTURE
  INVOLVING NODE`.
- Updated the Help Center and guided tour to explain the narrower RF
  categories, category-specific absence, actual activity source, packet
  direction, observer-versus-node scope, duplicate captures, and full
  timestamps.

### Truthful RF evidence and build revision

- Added separate node evidence for the last unique RF transmission, the last
  packet addressed to the node, the latest RF capture, and the broader last
  node activity. RF records now expose gateway count, whether another gateway
  heard the packet, the RF/MQTT evidence path, and unique-versus-duplicate
  capture status without claiming delivery.
- Packet Evidence now renders decoded telemetry metrics and keeps the node's
  measurement timestamp separate from the gateway capture timestamp.
- Added a short source revision identifier beside the LZMesh footer badge on
  the map, messaging, and telemetry pages. The identifier is text only, not a
  link, and is derived from the build's Git revision when not explicitly set.
- Updated the help center and guided tour to explain the evidence states,
  telemetry timestamps, delivery limits, and footer revision identifier.

### Node evidence timestamps

- Renamed the node-evidence labels to distinguish RF evidence from the node's
  own latest event, and added absolute date/time values beneath both recency
  values.
- Packet activity entries now show the full local date and time instead of only
  a clock time.
- Recently heard-by entries now show the full local date and time beneath their
  observation counts.
- Node evidence now labels the latest RF evidence as incoming, outgoing, or both;
  the direction badge includes a hover explanation and does not treat outgoing
  transmission as proof that the destination received the packet.

### Observer delivery reliability

- Permanent private-message HTTP 4xx responses, including the rejected-channel
  HTTP 422 that previously blocked BCE2, are now retained in a bounded local
  dead-letter table and removed from the active FIFO so later valid messages
  can be delivered. Authentication, rate-limit, timeout, network, and 5xx
  failures remain retryable.
- The pinned observer one-shot continues to update only the versioned observer
  application, preserving `observer.env`, systemd drop-ins, channel mappings,
  ingest tokens, spools, and Meshtastic TCP MUX services.

### Unified messaging usability

- Added a matching Unified Messaging button with a chat icon beside the map's
  Live Verified Data indicator; it navigates to the same-origin `/messages`
  page and remains compact on mobile.
- Made the unified messaging page responsive with a mobile channel selector.
- Replaced ten-second polling with SSE-triggered live updates.
- Added Atlas navigation from the logo and renamed the return action to Back to Atlas.
- Added persisted text scaling, safe clickable URL previews, and green RF/purple MQTT labels.
- Matched messaging text scaling to Atlas's 100% baseline and corrected same-origin navigation.
- Published accepted private-message events to the live SSE broker.
- Made the text slider scale the message cards' channel, sender, timestamp, body,
  observation, and transport typography.
- Added best-effort OpenGraph/Twitter metadata previews through a server-side
  public-URL-only fetcher with redirect, timeout, response-size, and private-network guards.
- Preview fetch failures now return a normal in-card unavailable state instead
  of a browser-visible 400 error.
- Darkened light-mode message URLs to match Atlas's readable blue, corrected
  light-mode scrollbar contrast, and increased sender name/subtitle text to 12px
  at the Atlas 100% baseline.

### Deployment safety

- Documented and guarded the web build against losing the Carto map API key:
  production builds must load `/etc/atlas/atlas-web.env` through the protected
  wrapper, fail when the key is absent, and deploy only the resulting `dist`.
- Documented a production incident where a destructive web source sync removed
  a production-only map API configuration file. Runtime secrets must be
  preserved outside the source mirror, validated without exposing values, and
  injected through the service environment.
- Added the server-only runtime configuration procedure and required web
  service restart evidence to `deploy/WEB-DEPLOYMENT.md`.

### Observer alerting handoff

- Documented the Atlas observer-health contract and split ownership between
  Atlas, ArrBot Discord delivery, and the infrastructure dashboard.
- Corrected the operational documentation to state that recent RF means one
  hour; the previous 30-minute entry is historical.

### Observer and node-evidence usability

- Restored the recent RF threshold to one hour.
- Added an index and legacy-safe latest-heartbeat query path for faster
  observer health loading.
- Corrected mobile node-evidence bounds so the panel fits between the viewport
  edges and safe-area inset.

### Observer RF quiet threshold

- Changed recent RF activity from one hour to 30 minutes.
- Healthy collectors without recent RF evidence now receive an explicit
  `RF QUIET` observer status while offline and degraded remain separate.

### Observer liveness and radio health

- Base collector liveness on the server receipt time of heartbeats, preventing
  future-dated observer clocks from keeping a disconnected collector online.
- Expose radio activity separately as active, quiet, or MUX disconnected so a
  live Raspberry Pi with a disconnected radio is not mistaken for a healthy RF
  observer.

### Simple Map collector legend marker

- Updated the collector legend marker to use the same diamond shape as collector
  markers on the map.

### Simple Map node-list name tooltips

- Added full `[short name] long name` hover tooltips to node-list entries when
  the visible label is truncated.

### Simple Map header age windows

- Replaced the unbounded ATLAS ALL TIME header total with a capped 72 HOURS
  total, leaving the header aligned with the 30-minute, 24-hour, and 90-day
  windows supported by the map.
- Added a client-side 72-hour fallback while an already-running service is
  awaiting its next authorized restart.

### Simple Map age legend consistency

- Kept the DOT AGE legend swatches identical in light and dark modes so they
  match the node and collector age colors.

### Simple Map popup value wrapping

- Fixed long collector popup values, including last-observed timestamps, so
  they wrap inside their metric cells instead of extending beyond the popup.
- Changed collectors to age-colored diamond symbols so they remain distinct
  from circular node dots while conveying collector freshness.
- Split collector last-observed date and time onto separate lines for narrow
  popup widths.

### Simple Map collector popup contrast

- Reduced the collector popup shadow, especially in light mode, so the popup
  and collector marker no longer create an overexposed overlay.

### Simple Map collector markers

- Reduced collector marker size, removed the heavy appearance, and made
  collectors orange with a dark outline, pale center, and distinct labels.

### Simple Map Atlas node markers

- Matched simple-map node dot sizing to Atlas activity markers, including a
  1px black outline, and restored light-mode label colors to RF/MQTT provenance.
- Made light-mode grouped clusters semi-transparent dark blue with white counts.

### Simple Map initial light-mode cluster styling

- Applied the saved theme to data-layer styling during initial MapLibre layer
  creation, so light-mode grouped clusters no longer flash or remain dark until toggled.

### Simple Map light-mode cluster counts

- Changed grouped-node circles to dark blue with white counts in light mode
  for clearer contrast; dark mode remains unchanged.

### Simple Map mixed provenance color

- Changed the mixed RF/MQTT provenance color to a darker blue for clearer
  contrast, while keeping the provenance meaning and other source colors intact.

### Simple Map light-mode node colors

- Made light-mode node marker outlines and selected-node rings use the same
  age colors as the time dots, while preserving the existing dark-mode styling.
- Made light-mode node labels use those same age colors instead of the
  provenance light-blue label color.

### Simple Map plain node labels

- Removed the dark label plate and MapLibre text halo so node names render as
  plain theme-aware text; hover tooltips remain available for short and long names.

### Simple Map refresh and node hover

- Honored the saved light theme when constructing the initial map style,
  changed the map pointer to a default/crosshair pair, and added hover tooltips
  with short and long node names.

### Simple Map refresh and cursor contrast

- Applied the saved theme to native controls on first paint, used dark readable
  node labels in light mode, and replaced the low-contrast white hand cursor
  with a visible map crosshair.

### Simple Map label contrast

- Made MapLibre node label plates and text halos follow the selected theme so
  light mode no longer renders dark, glowing label badges.

### Simple Map display controls

- Added a persisted 70–130% interface text-size slider with 100% as the
  existing baseline, plus a persisted light/dark theme toggle that switches
  the map shell and Carto basemap together.

### Theme refresh stability

- Apply the saved light/dark preference before the document paints and initialize
  the client from that preference, preventing a dark-mode flash on refresh.

## 0.3.66 — 2026-12-19

### Observer updater validation

- Passed the existing observer identity and API URL to the staged
  `--check-config` validation without sourcing or rewriting the observer
  environment, so the one-shot updater can activate a release from a plain
  root shell.

## 0.3.65 — 2026-12-19

### Meshtastic 2.8 observer compatibility

- Made public-message extraction tolerate both legacy protobuf scalar fields
  and Meshtastic 2.8 explicit-presence RSSI fields, including a real `0 dBm`
  reading.
- Added non-sensitive collector diagnostics for skipped public-message frames;
  logs contain packet metadata and a reason code, never message text, keys, or
  ingest tokens.
- Added a guarded one-shot observer application updater that verifies the
  release checksum, preserves the existing environment and systemd drop-ins,
  leaves all MUX services untouched, and rolls back the observer release when
  post-update health validation fails.

## 0.3.59 — 2026-12-15

### MQTT message extraction fix

- Accept decoded MQTT packets marked `via_mqtt=true` for the MQTT companion
  stream and restrict private extraction to packet topics, allowing PZTG
  replies to reach the public message projection without noisy parse errors.

## 0.3.58 — 2026-12-15

### MQTT message collection

- Extended the one-shot public-message installer to support the optional
  `atlas-mqttdiag.service`, preserving its existing MQTT configuration while
  adding a separate private-message spool.

## 0.3.57 — 2026-12-15

### Collector delivery fix

- Fixed the approved-message companion endpoint URL for collectors configured
  with the standard `/api/v1/events` API URL.

## 0.3.56 — 2026-12-15

### Public message board and telemetry

- Added public `/messages` and `/telemetry` pages with server-side APIs for
  approved-channel message projection, reception evidence, telemetry latest
  values, and bounded time-series rollups.
- Added opt-in RF and MQTT private-message extraction for the approved
  `Default`, `LZMesh`, and `LZRF` channels without placing message bodies in the
  general safe event archive.
- Added a one-shot `deploy/enable-public-messages.sh` installer that creates a
  collector systemd drop-in with a separate private spool.
- Added 30-day message retention maintenance and its daily systemd timer.
- Restored the missing local Sites Vite plugin and made generated Wrangler
  configuration compatible with current Wrangler releases.

## Unreleased

- Changed the interface text-size control to a 70–130% slider whose 100% setting preserves the existing 140% rendering scale, with legacy preferences migrated automatically.
- Reduced provenance and map-layer titles to a 9px base and moved overflow handling to the network panel so larger text remains accessible without clipped nested scroll areas.
- Compacted provenance rows with ellipsized descriptions, added full-name hover tooltips to network nodes, and added a persisted dark/light theme toggle that switches the Carto basemap with the interface.
- Improved light-mode contrast across the header, statistics, footer, evidence cards, dialogs, and controls; provenance rows now expose their full label and description through hover tooltips.
- Added a packet-evidence popout with first, previous, next, and last navigation through the selected node's packet activity, and updated Help Center FAQs and guided-tour copy for the workflow, text slider, and theme toggle.
- Fixed light-mode contrast for map controls, status and quality indicators, map labels, activity text, and other controls; moved packet evidence into a document-level popout so it is no longer constrained by the right evidence sidebar.
- Improved light-mode contrast for RF-live/follow status, clusters, node metadata, and recently-heard panels; made packet evidence opaque in dark mode and raised its typography to a readable 100%-baseline size.
- Audited the remaining overlays for light mode, including quality metrics, observer operations, event rail, timeline, legend/help dialogs, and guided-tour cards; updated the topbar tour to explain the 70–130% text slider and theme/basemap toggle.
- Reduced node-list name sizing, corrected light-mode Help Center surfaces, and removed the guided-tour mask from highlighted targets in light mode.
- Corrected light-mode focused and observer marker labels, moved packet-evidence Close to the popout's top-right, and increased packet-evidence typography while retaining slider scaling.
- Added a light-mode style for the MapLibre node hover popup, including its popup pointer.
- Increased packet-evidence body and navigation typography while retaining the shared text-slider scaling.
- Made the packet-evidence X a standalone top-right close control and increased its labels, values, controls, and body copy again.
- Fixed the portaled packet-evidence card so it receives the shared UI scale; enlarged its navigation controls again.
- Added Simple Map node deep links using `?nodeID=!4478d329` (with lowercase
  `nodeid` and decimal IDs also accepted); the map selects the node, opens its
  details, chooses its age window, and moves to its retained position, with
  brief messages for unknown nodes or missing positions.
- Added the ATLAS-style pulsing cyan focus ring to selected Simple Map nodes and
  increased the selection zoom so deep-linked, list-selected, and map-selected
  nodes remain prominent even when their surrounding nodes are clustered.
- Added an opt-in, responsive guided tour to the simplified LZMesh map covering
  its status, node search and filters, map styles and tools, provenance legend,
  node details, and footer; expanded its Help content and added a radio-wave RF
  glyph to the header link back to the full ATLAS evidence map.
- Added a compact **Simple Map** link beside the interface text-size controls,
  with a mobile icon treatment, Help Center guidance, and a dedicated guided-tour
  step explaining the simpler map at map.lzmesh.com.
- Fixed a React hydration mismatch by keeping the server-rendered fallback
  timeline deterministic and applying browser-local live timestamps only after
  hydration.
- Expanded the public site metadata with a descriptive Meshtastic title and
  regional summary, relevant Joplin, Springfield, Branson, and LZMesh search
  terms, a canonical URL, crawler guidance, and Open Graph/Twitter link-preview
  information.
- Ensured the prominent blue focus ring also appears when an observer or other
  node is selected from Network View, overriding the observer marker's legacy
  suppression of its secondary ring.

## 0.3.55 — 2026-12-11

### Node focus and deep links

- Added node deep links using `?nodeID=!4478d329`; ATLAS loads the node directly,
  opens Node Evidence, and moves the map to its retained position without waiting
  for the complete network list.
- Added brief, nonblocking messages for invalid node IDs, missing node evidence,
  unavailable evidence, and nodes without retained positions.
- Added an off-by-default **Show Focused Only** map layer that hides unrelated map
  nodes and clusters while preserving the complete Network View list.
- Added a persistent blue focus ring and elevated rendering priority for the
  selected node at every zoom level, plus corresponding Help and legend guidance.

## 0.3.54 — 2026-11-26

### Performance and reliability

- Bounded node activity reads to the newest indexed sender and recipient
  candidates before merging them, preserving ordering and filtering while
  avoiding large temporary sorts.
- Moved node detail and activity reads to independent read-only WAL connections
  so concurrent dashboard requests cannot hold or wait on the ingestion lock.
- Changed quality packet listing to identify the requested recent packet keys
  first, then decode evidence only for those keys instead of the full window.
- Added a time-ordered network-packet index for bounded quality windows.
- Added a five-minute, stale-while-refresh serialized reachability cache. The
  public cache is persisted beside the database so API restarts do not force a
  350,000-row cold rebuild; responses advertise the freshness interval.
- Added rate-limited database/materialization timing diagnostics that report
  operation names, durations, and row counts without payloads or secrets.
- Added regression tests for quality limits, persistent reachability caching,
  and writer progress during a stalled node activity read.

## 0.3.53 — 2026-11-25

### Map accuracy

- Distinguished incomplete traceroute requests from completed RouteDiscovery
  replies. MQTT gateways can report separate flooded copies of one request;
  those partial paths now stop at their last evidenced relay instead of being
  joined to the intended destination.
- Added a dotted blue partial-trace style and clarified the map legend. Solid
  blue is reserved for completed traceroute responses.
- Added regression coverage using the duplicate-gateway route pattern that
  exposed the issue.

## 0.3.52 — 2026-11-25

### Documentation

- Established this running changelog as a required part of the production
  change workflow.
- Documented the production SQLite WAL concurrency model, independent dashboard
  readers, health-check roles, retry idempotency, performance diagnostics,
  validation steps, and release/rollback workflow.
- Removed stale single-observer and development-only SQLite descriptions.

## 0.3.51 — 2026-11-25

### Performance and reliability

- Isolated dashboard and reporting reads from ingestion with short-lived,
  read-only SQLite WAL connections. The shared connection and lock remain the
  serialized writer path.
- Rewrote the transmission list to select the requested recent transmissions
  before aggregating their observations.
- Added targeted indexes for transmission recency, collector heartbeats, and
  observer connection errors.
- Moved SQLite ingestion work off the asyncio event loop while retaining the
  writer lock and idempotent event processing.
- Moved observations, positions, nodes, telemetry, activity, observer health,
  quality, gateway, and map-support reads away from the writer lock.
- Added cold-cache single-flight behavior and a brief gateway-quality cache so
  identical expensive dashboard requests share one calculation.
- Added concurrency regression coverage proving a stalled dashboard read does
  not hold the writer lock or delay ingestion.

### Measured result

- Reduced the production transmission list from approximately 2.66 seconds to
  0.28 seconds and observer health from approximately 2.30 seconds to 0.11
  seconds in the deployment validation run.
- Concurrent dashboard load produced no slow ingestion or store-lock warnings;
  collector outboxes remained empty.

## 0.3.50 — 2026-11-20

- Eliminated a duplicate 24-hour packet materialization in quality warnings.
- Added a 60-second stale-while-refresh cache for repeated quality-warning reads.
- Reduced a measured quality-warning request from approximately 10.2 seconds to
  4.9 seconds cold and milliseconds when cached.

## 0.3.49 — 2026-11-20

- Added rate-limited slow-request and shared store-lock wait diagnostics. Logs
  include method, path, status, and duration, but omit payloads, query strings,
  headers, client addresses, and secrets.
- Added a narrow partial index for the network-packet health summary and briefly
  cached that expensive aggregate while keeping inexpensive table counts fresh.
- Reduced a measured health request from roughly 1.5–2.3 seconds to about
  0.2 seconds, including while a coverage export was running.

## 0.3.48 — 2026-11-20

- Moved reachability/coverage exports to an independent read-only SQLite WAL
  connection so long exports no longer hold ingestion's shared writer lock.
- Added regression tests for concurrent coverage reads, writer progress, reader
  cleanup on failure, and in-memory database behavior.
