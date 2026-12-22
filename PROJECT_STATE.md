# ATLAS handoff

2026-12-22 · Node marker detail loading deployment

- Release — commit `a0c90a2` was pushed to `origin/main` and deployed with the
  guarded web build. The bundle was built with the protected runtime Carto key
  and explicit revision `a0c90a2`; the key was never printed or committed.
- Deployment — only `/opt/atlas/web/dist` was replaced and only
  `atlas-web.service` was restarted. The service is active with PID `3930819`.
- Verification — the installed bundle contains `a0c90a2`; local and public
  `/`, `/messages`, and `/telemetry` each returned HTTP 200 after restart.
- Rollback — `/opt/atlas/rollback/atlas-web-dist-before-20261222T174746Z.tar.gz`
  contains the prior installed web bundle.
- Safety — no API, collector, MQTT broker, radio, RF transmission, or unrelated
  service was changed.

2026-12-22 · Node marker detail loading fix

- Finding — map markers initialize the panel from lightweight node summaries,
  which do not include `rf_evidence`. Re-selecting the same node could leave
  the detail effect keyed to an unchanged node number and therefore omit the
  full recency cards or packet activity until another refresh.
- Changed — node selection now tracks the selected node number independently
  and starts a fresh detail/activity request for every marker, search, list,
  and deep-link selection. This does not add work to initial page load; it
  only changes the request made after a node is selected.
- Validation — `git diff --check` passed and the guarded production web build
  passed with the existing large-chunk and route-classification notices. The
  focused page lint remains subject to the repository's existing React purity,
  hook, and ref diagnostics; no new TypeScript/build failure was introduced.

2026-12-22 · Help and guided-tour evidence semantics

- Changed — aligned Help Center FAQs, the trust section, and the guided tour
  with the current Node Evidence labels and semantics: unique transmission,
  addressed packet, latest unique-or-duplicate capture, and last node activity
  with its source.
- Documented — category-specific `NO EVIDENCE`, incoming/outgoing direction,
  full packet and Recently Heard By timestamps, observer-versus-node scope,
  local metadata, delivery uncertainty, and telemetry node-time versus capture-
  time.
- Changed — renamed the Network View summary label from `LAST HEARD` to
  `LAST ACTIVITY` to avoid teaching the old ambiguous term.
- Validation — focused `atlas-help.tsx` ESLint passed; the guarded production
  web build passed with the existing large-chunk and route-classification
  notices. No deployment or runtime service change was performed.

2026-12-22 · Carto key and footer revision deployment correction

- Finding — the legacy installed wrapper's plain `npm run build` preserved the
  protected `NEXT_PUBLIC_CARTO_API_KEY` file and symlink but did not inject the
  Vite-prefixed variable consumed by the map. Its build also could not read Git
  metadata under `/opt/atlas`, producing the fallback `REV DEV` value.
- Correction — rebuilt the source checkout with
  `deploy/build-web-with-runtime-env.sh`, explicitly set revision `531aa90`,
  verified the Carto key and revision were embedded without printing the key,
  and installed only the resulting `web/dist` after creating a rollback archive.
- Verification — only `atlas-web.service` was restarted; it is active with PID
  `3882442`. Public `/`, `/messages`, and `/telemetry` return HTTP 200. The
  installed bundle contains both the protected Carto key and revision marker.
- Documentation — expanded `deploy/WEB-DEPLOYMENT.md` with the failure mode,
  fail-closed compiled-output checks, and the explicit revision procedure.
- Rollback — `/opt/atlas/rollback/atlas-web-dist-before-20261222T170412Z.tar.gz`
  contains the prior installed `dist` bundle.

2026-12-22 · Node Evidence card clarity deployment

- Release — commit `7784fd2` was pushed to `origin/main` with the compact,
  category-specific Node Evidence cards, updated help copy, and the guarded
  web build validation record.
- Deployment — the approved `/usr/local/sbin/atlas-deploy` wrapper was run
  through `sudo -n` after its unprivileged `runuser` step correctly stopped the
  first attempt before build/restart. The root run built the pushed revision,
  preserved rollback archives, synced the web bundle, and restarted only
  `atlas-web.service`.
- Verification — the wrapper's immediate Cloudflare probe saw the known
  transient HTTP 502 during restart. Independent verification afterward found
  `atlas-web.service` active with PID `3876808`, local `/` HTTP 200, and public
  `/`, `/messages`, and `/telemetry` HTTP 200. The installed bundle contains
  `LAST UNIQUE RF TX`, `LAST ADDRESSED PACKET`, and `LATEST RF CAPTURE`.
- Rollback — the deployment archives are
  `/opt/atlas/rollback/atlas-web-before-20261222T165803Z.tar.gz` and
  `/opt/atlas/rollback/atlas-web-before-20261222T165902Z.tar.gz`.
- Safety — no API, collector, MQTT broker, radio, RF transmission, or
  unrelated service was changed.

2026-12-22 · Node Evidence card clarity refinement

- Changed — the Node Evidence panel now calls the broad recency field `LAST
  NODE ACTIVITY` and displays its actual source (`LOCAL TX`, `RF OBSERVED`,
  `MQTT NETWORK`, or `LOCAL METADATA`). The four recency cards use shorter,
  consistent headings and a common age/timestamp/result/context layout.
- Changed — category absence is now explicit: `NO UNIQUE PACKET WITH NODE AS
  SENDER`, `NO PACKET WITH NODE AS DESTINATION`, and `NO RF CAPTURE INVOLVING
  NODE`, rather than the ambiguous `NOT OBSERVED`.
- Documentation — updated the Node Evidence help copy and added the user-
  visible change to `CHANGELOG.md` under Unreleased.
- Validation — guarded web build passed; focused `atlas-help.tsx` lint passed.
  `page.tsx` lint still reports the repository's pre-existing React hooks/purity
  errors and warnings; no new diagnostic points to the card/help changes. No
  observer panel, backend, collector, MQTT, radio, or runtime service was
  changed.

2026-12-22 · BCE2 RF activity scope investigation

- Finding — BCE2 is producing frequent `LOCAL_TX` telemetry and position
  events. Its latest node event was at `2026-12-22T16:28:23.395Z`; this is
  local node activity, not remote RF reception evidence.
- RF evidence — BCE2's latest unique RF capture was
  `2026-12-22T15:27:45.707Z`, an outgoing BCE2 packet captured by remote
  gateway `!80f3ba43` and carried through MQTT as
  `REMOTE_GATEWAY_RF_VIA_MQTT`. BCE2 also has 3,070 historical remote RF
  observations and 119 direct RF observations; the latest direct observation
  credited to a non-MQTT observer is `2026-12-08T09:40:40.256Z`.
- Scope distinction — the Observers panel's `LAST RF OBSERVATION` for BCE2
  was `2026-12-22T16:18:54.124Z`, but that capture was a packet from node
  `2859949913` heard by the BCE2 radio. It is an observer-health timestamp,
  not BCE2-node evidence. The node activity API's current 250-item window
  contained 245 `LOCAL_TX` events, 4 `LOCAL_METADATA` events, and 1
  `RF_OBSERVED` event, so local activity naturally dominates the list.
- Conclusion — no data-loss or RF-filtering bug was found in this check. The
  apparent mismatch is a UI terminology/scope ambiguity: observer-level
  `LAST RF OBSERVATION` and node-level `LATEST RF CAPTURE` describe different
  subjects. No runtime, service, collector, MQTT, radio, or UI code was
  changed during this investigation.

2026-12-22 · Atlas API backend RF evidence rollout

- Finding — the web bundle was already serving the new Node Evidence UI, but
  `atlas-api.service` was still running the older installed `store.py`. That
  mismatch caused the new evidence fields to appear as `NOT OBSERVED` even
  though the underlying node and RF data was present.
- Deployment — installed the pushed backend `store.py` from the current
  checkout (implementation commit `a72eb97`) at
  `/opt/atlas/server/src/atlas_server/store.py`. The previous installed file
  is preserved at
  `/opt/atlas/rollback/atlas-api-before-a72eb97-20261222T160815Z/store.py`.
  No database migration or data rewrite was performed.
- Validation — restarted only `atlas-api.service`; it is active with PID
  `3817938`. Local and public health endpoints return HTTP 200. The public
  LZG2 node endpoint now returns populated `rf_evidence`, including a unique
  outgoing RF transmission, a unique addressed incoming RF packet, the latest
  RF capture, `RF_OBSERVED` provenance, `REMOTE_GATEWAY_RF_VIA_MQTT` path, and
  `UNIQUE` capture status. Public `/`, `/messages`, and `/telemetry` also
  return HTTP 200.
- Safety — collectors, MQTT brokers, radios, RF transmissions, the web
  service, and unrelated services were not changed.
- Next — monitor the live cards and retain the API rollback file until the
  evidence presentation is accepted.

2026-12-22 · Truthful RF evidence and footer revision (local implementation)

- Objective — make Node Evidence answer whether a node transmitted, whether a
  packet was addressed to it, whether another gateway heard it, whether the
  path used MQTT, and whether the latest capture was a duplicate; show decoded
  telemetry in Packet Evidence; and identify the displayed source revision.
- Changed — the node-detail API now exposes separate unique-transmission,
  addressed-packet, latest-capture, and last-node-event records, including
  gateway/MQTT path and duplicate metadata. The map UI renders those records,
  telemetry node-time versus capture-time, updated help/tour content, and a
  non-link `REV <short-id>` footer identifier on all web pages.
- Validation — the full Python test suite passed; the focused evidence test
  covers multiple gateways, addressed traffic, and a later duplicate capture.
  The production web build passed and `git diff --check` passed. Repository
  lint/type checks still report pre-existing React effect/purity lint errors
  and existing Carto/telemetry TypeScript errors; no new error was reported in
  the changed evidence/help code, aside from existing warnings.
- Deployment — implementation commit `a72eb97` and the state-recording commit
  `3dde43b` were pushed to `origin/main`. The final guarded web build loaded
  the protected Carto environment without printing its value. The prior
  installed bundles are preserved at
  `/opt/atlas/rollback/node-evidence-before-a72eb97-20261222T155411Z/` and
  `/opt/atlas/rollback/node-evidence-final-before-3dde43b-20261222T155544Z/`;
  only `atlas-web.service` was restarted. The service is active with PID
  `3803461`, local and public `/`, `/messages`, and `/telemetry` routes return
  HTTP 200, and the public root contains revision `3dde43b`.
- Safety — no collectors, MQTT brokers, radios, RF transmissions, or unrelated
  services were changed. The first unprivileged restart was rejected by systemd
  authentication; the authorized non-interactive sudo restart then succeeded.
- Next — monitor the node evidence presentation and retain the rollback bundle
  until the release is accepted.

2026-12-20 · Carto key build guard and Unified Messaging help

- Incident — the protected Carto key at `/etc/atlas/atlas-web.env` remained
  present, but the source-checkout build had no `.env.local`, so the client
  bundle omitted the key. The prior deployment copied that incomplete bundle.
- Changed — added `deploy/build-web-with-runtime-env.sh`, a fail-closed build
  wrapper that loads the protected env only in memory and refuses to build
  without `NEXT_PUBLIC_CARTO_API_KEY`. `run-framework.mjs` now enforces the
  same guard when requested. Updated web deployment documentation with the
  required procedure and rollback boundary.
- Changed — added Unified Messaging to the map help center, quick-start cards,
  and guided tour; the header link now has a tour target.
- Next — rebuild through the guarded wrapper, verify the key-bearing map tile
  URLs without exposing the key, then restart only `atlas-web.service`.
- Deployment — guarded rebuild completed; the client bundle was verified to
  contain the protected key without printing its value. Only `atlas-web.service`
  was restarted. The service is active with a fresh PID, local and public `/`
  and `/messages` routes return HTTP 200, and the installed help/tour markers
  are present.
- Rollback — `/opt/atlas/rollback/cartokey-help-before-20261220T092554-0600/`
  contains the pre-deployment `dist.tar.gz` archive.

2026-12-20 · Unified Messaging map navigation

- Changed — added a chat-icon button beside the map's Live Verified Data
  indicator linking to the same-origin `/messages` page. The button uses the
  existing Atlas header styling and collapses to an icon on narrow screens.
- Documentation — recorded the user-visible navigation change in
  `CHANGELOG.md` under Unreleased.
- Validation — the production web build passed and `git diff --check` passed.
  Focused ESLint remains blocked by 12 pre-existing React lint errors in
  `web/app/page.tsx` plus existing image warnings; no new error was reported
  for the navigation addition.
- Deployment — commit `e2ec30c` was pushed to `main`; the rebuilt web `dist`
  was installed and only `atlas-web.service` was restarted after explicit
  approval. The service is active with a fresh PID, local `/` and `/messages`
  both return HTTP 200, and the public `/` and `/messages` routes both return
  HTTP 200. The protected runtime environment remains present.
- Rollback — `/opt/atlas/rollback/messages-nav-before-20261220T091541-0600/`
  contains the pre-deployment `dist.tar.gz` archive.
- Next — monitor the header link on desktop and mobile; no API, collector,
  broker, radio, or message-data services were changed.

2026-12-20 · BCE2 DNS validation

- Finding — BCE2's Tailscale resolver returned stable A and AAAA records for
  `atlas.lzmesh.com` across repeated lookups. Direct queries through public
  resolvers agreed.
- Validation — HTTPS to the public readiness endpoint returned HTTP 200 over
  IPv4. IPv6 DNS records exist, but BCE2 has no working IPv6 path; `curl -6`
  failed immediately. The observer should use IPv4 fallback, but this is worth
  hardening in a later delivery-client change if IPv6 preference causes delays.
- Conclusion — the single `Temporary failure in name resolution` was
  transient. It does not explain the sustained delivery problem: an HTTP 422
  was logged before and after it, caused by the rejected `PezMesh` companion
  blocking the FIFO private-message queue. Do not edit BCE2's Tailscale-managed
  `/etc/resolv.conf`.

2026-12-19 · BCE2 private-message queue rejection diagnosis

- Finding — BCE2 `v0.3.66` successfully extracted a Channel 0 text frame with
  RF metrics. The central API journal separately recorded a queued BCE2
  `PezMesh` companion rejected with HTTP 422 because `PezMesh` is not in the
  central public-message allowlist.
- Scope — BCE2's channel mapping remains unchanged. The server currently uses
  its default public allowlist `Default,LZMesh,LZRF`; BCEM and PezMesh are not
  public projections. The transient DNS error in the same capture was not the
  sustained failure.
- Impact — `DeliveryQueue.flush()` retries the first failed row and stops, so a
  valid later Default message can be blocked behind a permanently rejected
  PezMesh companion. The normal heartbeat queue depth does not include the
  separate private-message spool, so it is not a reliable measure of this
  backlog.
- Next — make permanent HTTP 4xx responses terminal/dead-lettered (while
  retaining retries for network, 408, 429, and 5xx failures), then drain only
  the invalid BCE2 private-message row. Do not change the physical collector or
  BCE2 channel mapping unless the public-channel policy is intentionally
  expanded.

2026-12-20 · Observer delivery queue safety release

- Changed — the observer delivery queue now preserves terminal HTTP 4xx
  events in a bounded, local `dead_letters` table and continues with later
  events. Authentication, rate-limit, timeout, network, and 5xx failures
  remain retryable.
- Safety — the update changes only the versioned observer application. It does
  not rewrite observer.env, tokens, channel mappings, spools, systemd drop-ins,
  or Meshtastic TCP MUX services. The one-shot updater retains its pre/post
  configuration hashes, MUX-state guard, health check, and rollback.
- Validation — full repository tests passed; focused Ruff, Python compilation,
  shell syntax, and whitespace checks passed. The release has not yet been
  installed on BCE2; a fresh Channel 0 and Channel 3 end-to-end test remains
  required after the one-shot runs.

2026-12-19 · Observer updater staging validation

- Finding — BCE2 retained the expected message-enabled environment, but its
  active release remained `/opt/atlas-observer/releases/0.3.63` with package
  version `0.3.62`. The `v0.3.65` one-shot did not activate because its staged
  observer `--check-config` lacked the required identity/API variables.
- Changed — the updater command now passes only `ATLAS_OBSERVER_ID`,
  `ATLAS_LOCAL_NODE`, and `ATLAS_API_URL` to the staged validation process. It
  does not source, rewrite, or expose the ingest-token environment file.
- Evidence — BCE2's MUX/RF path is healthy and logged PezTag as a
  `TEXT_MESSAGE_APP` frame with valid RF metrics, while no private companion
  event was produced. This is an observer deployment/companion-path issue,
  not a MUX transport failure.
- Validation — release `v0.3.66` publishes the corrected wheel and manifest;
  the full test suite and shell syntax pass, and the downloaded wheel matches
  its manifest SHA-256.
- Next — rerun the pinned `v0.3.66` one-shot on BCE2 and verify the active
  release version before sending another external Channel 0 test.

2026-12-19 · Meshtastic 2.8 observer compatibility rollout

- Finding — the reported Channel 0 message was present in the RF/MUX evidence,
  while the private-message companion path did not accept it. A separate
  MQTT-based consumer decoded the same radio traffic, so the failure boundary
  is the observer-side companion extraction, not the physical collector or
  Meshtastic TCP MUX.
- Decision — keep the MUX unchanged and make the observer tolerate both legacy
  protobuf scalar fields and Meshtastic 2.8 explicit-presence RSSI fields.
  Apply the same observer release to all message-enabled collectors; do not
  rewrite their environment, identity, channel mapping, token, spool, or
  systemd drop-ins.
- Changed — added presence-aware reception metrics, non-sensitive skip-reason
  logging, compact/JSON channel-map parsing, and a pinned one-shot observer
  updater with checksum verification, environment/drop-in/MUX-state guards,
  health validation, and observer-only rollback.
- Validation — all 137 repository tests pass; changed-file Ruff checks,
  Python compilation, shell syntax, and whitespace checks pass. The full Ruff
  run still reports one pre-existing import-order issue in
  `tests/test_record_repair.py`, outside this change.
- Release status — commit `6518d38` is pushed to `main` and release `v0.3.65`
  publishes the wheel plus `observer-manifest.json`; the downloaded wheel's
  SHA-256 matches the manifest. No collector, MUX, radio, broker, or production
  service was changed from this checkout.
- Next — run the pinned one-shot command on BCE2, validate one Channel 0 and
  one Channel 3 message, then roll it out to other message-enabled collectors.
  A live BCE2 test remains required after release.

2026-12-19 · Unified messaging legacy companion compatibility

- Finding — BCE2 RF packets on Channel 0/Default and Channel 3/LZMesh were
  received, but the older private-message companion request was rejected with
  HTTP 422 because it omitted the derived `observer_node_id`. The LZMesh
  message previously visible in Discord came through the HVG2 MQTT path, not
  BCE2 Unified Messaging.
- Changed — the API now derives `observer_node_id` from the authenticated
  event's `observer_node_num` only when that field is absent. Observer/token
  authorization, channel allowlists, message history, and other collectors are
  unchanged.
- Validation — focused API tests, compile checks, and whitespace checks pass;
  commit `44849f8` is pushed to `main`; the deployed API source hash matches
  the repository; `/api/v1/readyz` is `ok`; and only `atlas-api.service` was
  restarted. The service required its normal 10-second stop timeout before
  systemd killed the previous process, then came up healthy. No post-release
  private-message 422 has appeared yet. BCE2's immediate health read remains
  `degraded` with no current heartbeat/RF timestamps, so a fresh collector
  message test is still required to confirm end-to-end delivery.
- Rollback — restore
  `/opt/atlas/rollback/api-private-message-compat-before-20261219T190930Z.tar.gz`
  over `/opt/atlas/server/src/atlas_server`, then restart only
  `atlas-api.service`; the change is isolated to the API normalizer and has no
  collector or MUX configuration dependency.

2026-12-19 · Follow-up rejection diagnostics

- Finding — a BCE2 request after the compatibility release reached
  `/api/v1/messages/events` but still returned HTTP 422, proving the failure is
  server-side validation rather than delivery/connectivity. The original API
  did not log the validation reason.
- Changed — added a non-sensitive warning containing only observer, channel,
  packet, sender, and validation-reason fields. Message text and ingest tokens
  are never logged.
- Deployment — commit `4a365d2` is pushed to `main`; `atlas-api.service` was
  restarted and `/api/v1/readyz` is healthy. A new BCE2 test is required to
  capture the exact remaining validation mismatch before applying another
  compatibility rule.

2026-12-19 · BCE2 central observer registration update

- Changed — updated only the central `ATLAS_OBSERVER_CONFIG` entry for logical
  observer `BCE2`: `observer_node_num` `1770200792` → `3179322675` and
  `node_id` `!69831ed8` → `!bd809d33`. `ATLAS_OBSERVER_ID` remains `BCE2`.
- Preserved — the BCE2 channel mapping, ingest token, historical messages,
  coordinates, and all other observer registrations were not changed. PezWX
  remains `!5b9046e3`.
- Validation — `atlas-api.service` is active and `/api/v1/readyz` is healthy;
  BCE2 is online with an active MUX and current RF observations; public API
  checks for Channel 0/Default and Channel 3/LZMesh both returned RF samples.
- Follow-up — BCE2 separately updated its collector-only `ATLAS_LOCAL_NODE` to
  `!bd809d33` and restarted `atlas-observer.service`; the channel mapping was
  preserved. A fresh Atlas heartbeat now reports `!bd809d33` and
  `3179322675`, with `status=online`, `radio_status=active`, MUX connected,
  queue depth 0, and current RF activity.
- Rollback — restore
  `/etc/systemd/system/atlas-api.service.d/observer.conf.before-bce2-node-id-20261219T123441-0600`,
  run `systemctl daemon-reload`, and restart only `atlas-api.service`.
- Next — monitor BCE2 and keep the central registration and collector identity
  aligned on future Meshtastic node-ID changes; do not alter its channel map
  during identity-only updates.

2026-12-19 · Unified messaging light-mode readability

- Changed — matched light-mode message URLs to Atlas's darker blue, added light
  scrollbar track/thumb colors, and raised sender names and subtitles to 12px
  at the 100% scale baseline.
- Validation — focused messaging ESLint has no errors, the web production build
  passed, and `git diff --check` passed. The build retains only the existing
  `<img>` performance warnings.
- Deployment — commit `8c62813` was pushed to `main`; the installed web CSS
  was updated, the bundle rebuilt, and only `atlas-web.service` was restarted.
  Rollback: `/opt/atlas/rollback/messages-light-readability-before-20261219T180624Z.tar.gz`.
- Release evidence — the protected runtime env remains present; installed and
  source CSS hashes match; the service is active with a fresh PID; readiness is
  healthy; and the public page serves the updated light-theme scrollbar rules.
- Next — monitor light-mode readability on desktop and mobile; no API,
  collector, broker, radio, or message-data changes were made.

2026-12-19 · Unified messaging preview failure handling

- Changed — preview fetch failures now return a normal structured response and
  render an in-card `PREVIEW UNAVAILABLE` state instead of a browser-visible
  400 error. Successful metadata previews and the hostname/path fallback remain
  unchanged.
- Data maintenance — removed one confirmed malformed public message and its
  single reception in a transaction after exact message-ID, channel, and text
  matching. A targeted SQL rollback file is retained on the server.
- Validation — focused messaging ESLint has no errors, Python source
  compilation passed, the web production build passed, and the deleted message
  is absent from both SQLite and the public messages API.
- Deployment — commit `3ce5712` was pushed to `main`; the API and web sources
  were installed, the web bundle rebuilt, and only `atlas-api.service` and
  `atlas-web.service` were restarted. Rollbacks:
  `/opt/atlas/rollback/api-preview-failure-before-20261219T174856Z.tar.gz` and
  `/opt/atlas/rollback/messages-preview-failure-before-20261219T174856Z.tar.gz`.
- Release evidence — local and public preview requests for the bad host return
  HTTP 200 with `unavailable: true`; readiness is healthy; both services are
  active with fresh PIDs; installed API/page/CSS hashes match the checkout; and
  the deleted message remains absent from the public API.
- Next — monitor normal browser use; no collector, broker, radio, or unrelated
  service changes were made.

2026-12-19 · Unified messaging scale and OpenGraph previews

- Changed — made the messaging text slider affect the full message window while
  retaining Atlas's 100% typography baseline; added server-side OpenGraph/Twitter
  metadata enrichment for URL cards.
- Guardrails — preview fetching permits only public HTTP(S) targets, rejects
  credentials/private or reserved addresses, limits redirects to three, times
  out after five seconds, and caps HTML reads at 512 KiB. Failed fetches retain
  the existing hostname/path fallback.
- Validation — focused messaging ESLint has no errors, web production build
  passed, Python source compilation passed, and server pytest could not run in
  this checkout because pytest and the server virtualenv are unavailable.
- Deployment — commit `f6e9f27` was pushed to `main`; the API and web sources
  were installed, the web bundle rebuilt, and only `atlas-api.service` and
  `atlas-web.service` were restarted. Rollbacks:
  `/opt/atlas/rollback/api-main-before-20261219T173956Z.tar.gz` and
  `/opt/atlas/rollback/messages-og-scale-before-20261219T173956Z.tar.gz`.
- Release evidence — installed API/page/CSS hashes match the checkout; both
  services are active; local readiness is healthy; `127.0.0.1` preview targets
  return 400; `https://ogp.me/` returns title, description, and image metadata;
  and the public `/messages` page contains the new messaging markers.
- Next — monitor normal browser use for preview failures or unusual source URLs;
  no collector, broker, radio, or message-data changes were made.

2026-12-19 · Unified messaging responsive/live improvements

- Changed — the messaging page now uses a mobile channel selector, SSE-triggered
  updates instead of polling, Atlas navigation from the logo and return button,
  persisted text scaling, safe URL preview cards, and green RF/purple MQTT
  transport labels.
- Validation — `npm run lint`, `npm run build`, and `git diff --check` passed in
  `web/`. The build emitted only the existing large-chunk warning.
- Scope — no deployment, service restart, collector, broker, radio, or message
  data changes were made.
- Deployment — commit `79a7646` was pushed to `origin/codex/ui-scale-140`.
  The web source was installed to `/opt/atlas/web`, rebuilt, and
  `atlas-web.service` restarted successfully. Rollback archive:
  `/opt/atlas/rollback/messages-before-20261219T111040.tar.gz`.
- Release evidence — source hashes match between the checkout and installed
  web files; the public `/messages` page contains Unified Messaging and Back to
  Atlas; `/api/v1/readyz` reports healthy; `/api/v1/live` emitted an SSE event.
- Next — review desktop/mobile behavior and URL cards in normal browser use.

2026-12-19 · Unified messaging follow-up

- Changed — reset the messaging scale to Atlas's 100% baseline, made Atlas
  navigation explicit, and fixed private-message ingestion to publish accepted
  events to the SSE broker.
- Validation — messaging-page ESLint has no errors and the web production build
  passed; the repository-wide lint retains unrelated existing warnings/errors.
- Deployment — commit `04de43c` was fast-forwarded and pushed to `main`.
  The web and API sources were installed, rebuilt/restarted, and both services
  are active. Rollbacks:
  `/opt/atlas/rollback/messages-main-before-20261219T112052.tar.gz` and
  `/opt/atlas/rollback/api-main-before-20261219T112052.tar.gz`.
- Release evidence — installed source hashes match `main`; public navigation
  markers are present; local and public readiness returned healthy after a
  transient public 502 during API warm-up; the public SSE endpoint emits
  events. OpenGraph fetching remains a follow-up; current previews are safe
  hostname/path cards.

2026-12-19 · Unified messaging navigation and light mode repair

- Changed — removed the messaging page's `next/link` dependency that was
  triggering vinext RSC prefetch errors, added explicit Atlas navigation, added
  the shared Atlas light/dark theme toggle, and increased message typography.
- Validation — focused messaging ESLint has no errors, web build passed, the
  installed source hashes match the checkout, the service is active, public
  navigation/theme markers are present, and API readiness is healthy.
- Deployment — commit `f0ee8ab` is on `main`; rollback archive is
  `/opt/atlas/rollback/messages-light-mode-before-20261219T112907.tar.gz`.

2026-12-18 · Web deployment deleted runtime map configuration

- Failure — the mobile evidence deployment used a source-to-install
  `rsync --delete`. The source checkout did not contain the production-only
  map API environment file, so the sync removed that file from `/opt/atlas/web`
  before rebuilding. The map key was runtime configuration, not application
  source, and must never be managed by a destructive source mirror.
- Guardrail — deployment must preserve all runtime environment/configuration
  files explicitly, or build from source and inject production configuration
  from a root-owned service environment at runtime. A deployment preflight must
  list protected runtime files and fail if any would be deleted; `rsync
  --delete` must not be used against a directory containing secrets unless
  every protected path is excluded and verified.
- Verification — after deployment, check that the expected map configuration is
  present without printing its value, rebuild/restart only the web service, and
  exercise map initialization from the public site. Rollback archives must not
  be treated as a substitute for secret management.
- Security follow-up — audit legacy deployment/repair scripts for embedded
  credentials and rotate any credential found there through the normal secret
  owner. Do not commit credentials or place them in the source checkout.
- Next — repair the missing production map configuration through the approved
  secret-management path, then replace the deployment wrapper's unguarded
  mirror with a protected-config deployment procedure.

2026-12-18 · Map key restored; web process restart pending

- Restored — regenerated `/opt/atlas/web/.env.local` from the protected legacy
  map source without displaying the key, and rebuilt the installed web bundle.
- Finding — the panel still appeared unchanged because `atlas-web.service`
  could not be restarted from the non-root session; the active process may
  still be serving the previous bundle.
- Decision — document `/etc/atlas/atlas-web.env` as the durable server-only
  location, migrate the restored value there, remove the temporary web-local
  file, and load it through the service environment. Keep the key out of Git
  and out of `rsync --delete` source trees.
- Next — run the root-only migration and restart command in
  `deploy/WEB-DEPLOYMENT.md`, then verify the service start time and the mobile
  panel bundle marker.

2026-12-18 · Observer alerting ownership handoff

- Decision — Atlas owns the observer-health contract; ArrBot owns Discord
  alert delivery; the infrastructure-dashboard project owns dashboard
  presentation and refresh. Do not duplicate the status rules in consumers.
- Changed — added `docs/ALERTING_HANDOFF.md` with the current heartbeat, MUX,
  RF-quiet, timeout, recovery, and synthetic-test contract.
- Correction — recent RF is one hour. The earlier 30-minute wording below is
  historical and no longer describes the production rule.
- Next — inspect the ArrBot Discord adapter and the dashboard refresh/receive
  path against the handoff, using synthetic observer states and no physical
  collector or MUX changes.

2026-12-18 · Central observer liveness and radio health separation

- Decision — keep physical collectors and MUX deployments unchanged; central
  Atlas now determines collector liveness from server receipt time and reports
  RF activity independently.
- Changed — added an event receipt timestamp with safe migration/backfill,
  changed observer-health expiry to use it, and exposed `radio_status` as
  `active`, `quiet`, or `mux_disconnected`. The observer panel now displays
  radio activity separately from collector heartbeat health.
- Validation — focused tests pending; pytest is unavailable in this session.
  Python syntax and diff checks remain to be run.
- Release evidence — commit `8022ec8` was pushed to
  `origin/codex/ui-scale-140`. Deployment was blocked because this session
  cannot write `/opt/atlas/server/src`; rollback archive creation succeeded,
  but the synchronized server source and `atlas-api.service` restart did not
  occur. No collector or MUX service was touched.
- Next — run the privileged server sync/restart, then verify `/api/v1/healthz`
  and `/api/v1/observer-health`; Discord alerts remain a separate follow-up.

2026-12-18 · Deployment startup migration correction

- Finding — the first server deployment became active but never opened port
  18081 because its startup migration attempted a bulk update of the large
  historical events table.
- Changed — removed the bulk backfill; existing rows use a read-time fallback,
  future-dated historical timestamps fail closed, and only newly ingested rows
  receive server receipt timestamps.
- Next — commit and redeploy this startup-safe correction, then verify the API.

2026-12-18 · Observer RF quiet state

- Decision — direct RF evidence is recent for one hour; a healthy collector
  without that evidence is explicitly `RF QUIET`.
- Changed — server status now distinguishes `online`, `rf_quiet`, `degraded`,
  and `offline`; the observer panel exposes the new state.
- Next — run focused tests and deploy the server/UI changes after approval.

2026-12-18 · Deployment and Observer-panel failure lessons

- Release evidence — the RF-quiet styling is live after rebuilding the
  installed `/opt/atlas/web/dist` bundle and restarting `atlas-web.service`.
  The public site returned HTTP 200.
- Failure recorded — source synchronization alone did not update the active
  web bundle; future web releases must verify bundle timestamps/content and
  confirm the service main PID/start time changed after restart.
- Failure recorded — the first RF-quiet panel build omitted the `Activity`
  icon import. The panel crashed only when an RF-quiet observer was selected.
  Future UI releases must run a production build and exercise newly reachable
  conditional states, not only the default page.
- Failure recorded — the first observer database migration bulk-updated the
  historical events table during API startup and left port 18081 unavailable.
  Future migrations must avoid large startup rewrites; use bounded/background
  maintenance or read-time fallbacks and verify the readiness endpoint after
  restart.
- Decision — deployment evidence must include source-to-bundle marker checks,
  service readiness, and one conditional UI smoke check before declaring go-live.

2026-12-18 · Observer load and mobile evidence follow-up

- Decision — recent RF is one hour; RF quiet remains a collector-health state.
- Changed — optimized latest-heartbeat selection with a receipt-time index and
  legacy fallback, and constrained mobile node evidence to the viewport with
  safe-area-aware bounds.
- Next — run server/web checks and deploy after review.

2026-12-17 · Simple Map collector legend marker

- Decision — the legend should use the same diamond shape for collectors as the
  map marker.
- Changed — added a rotated-square collector marker style to the legend.
- Validation — `git diff --check` and inline JavaScript syntax passed. Commit
  `63d8365` pushed to `origin/codex/ui-scale-140`. Deployed to
  `/opt/atlas/maps/lzmesh-public` with rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T192209Z.tar.gz`; deployed and
  source `new.html` hashes match. Public `https://map.lzmesh.com/` returned
  HTTP 200 and included the collector legend class and diamond style. Health
  returned `status: ok`. Service restart remained denied by interactive
  authentication, but the active template-serving process picked up the
  synchronized template.
- Next — none for this change; the collector legend now uses a diamond marker.

2026-12-17 · Simple Map node-list name tooltips

- Decision — truncated node-list labels should expose the complete short and
  long names on hover.
- Changed — added native hover titles using the full `[short] long` node label.
- Validation — `git diff --check` and inline JavaScript syntax passed. Commit
  `4b8b274` pushed to `origin/codex/ui-scale-140`. Deployed to
  `/opt/atlas/maps/lzmesh-public` with rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T190252Z.tar.gz`; deployed and
  source `new.html` hashes match. Public `https://map.lzmesh.com/` returned
  HTTP 200 and included both tooltip markers. Health returned `status: ok`.
  Service restart remained denied by interactive authentication, but the
  active template-serving process picked up the synchronized template.
- Next — none for this change; native browser tooltips now expose the full
  `[short] long` label on node-list hover.

2026-12-17 · Simple Map header age windows

- Decision — the header should expose only the capped age windows used by the
  map: live, 24 hours, 72 hours, and 90 days.
- Changed — removed ATLAS ALL TIME, added a 72-hour total, and added the
  three-day summary field to the public map API. Added a client-side fallback
  that derives the 72-hour count from loaded node ages while an already-running
  service process awaits its next authorized restart.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T185203Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  so the running `/new/summary` route still exposes its old `all` field until
  an authorized restart. The active Flask process served the updated template
  per request; the public endpoint returned HTTP 200, `/healthz` was healthy,
  source and deployed template hashes matched, and the public HTML contained
  the 72-hour header and client-side fallback markers.
- Release evidence — commits `18e4d2f` and `2e3f6a9` are pushed to
  `codex/ui-scale-140`; the 72-hour header is live at
  `https://map.lzmesh.com/` with fallback coverage pending the authorized
  Python restart.
- Next — obtain host authorization for a service restart so `/new/summary`
  begins returning `three_day` and stops returning `all`.

2026-12-17 · Simple Map age legend consistency

- Decision — DOT AGE swatches should match the marker palette in both themes.
- Changed — fixed the live, 24-hour, 72-hour, and older legend swatches to the
  same green, amber, red, and gray colors used by markers.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T184237Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the fixed
  green, amber, and red age-legend markers.
- Release evidence — commit `eecef74` is pushed to `codex/ui-scale-140` and
  the age-legend consistency fix is live at `https://map.lzmesh.com/`.
- Next — review the DOT AGE legend in both themes during normal browser use;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map collector timestamp layout

- Decision — collector timestamps must remain fully inside the popup at narrow
  viewport widths.
- Changed — rendered collector last-observed date and time on separate lines
  inside the metric cell.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T183728Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained separate
  date/time timestamp formatter markers.
- Release evidence — commit `52e2fc8` is pushed to `codex/ui-scale-140` and
  the collector timestamp fix is live at `https://map.lzmesh.com/`.
- Next — review a collector popup at narrow and desktop widths; obtain host
  authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map collector diamonds

- Decision — collectors should remain visually distinct from nodes while using
  the same age semantics as node dots.
- Changed — replaced collector circles with age-colored diamond symbols and a
  dark halo/outline; collector labels remain orange and popup values wrap.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T183423Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the
  age-colored diamond, popup wrapping, and collector styling markers.
- Release evidence — commit `922aa9e` is pushed to `codex/ui-scale-140` and
  the collector diamond and popup fixes are live at `https://map.lzmesh.com/`.
- Next — review collector diamonds and popup values in both themes during
  normal browser use; obtain host authorization for a service restart if one
  becomes necessary.

2026-12-17 · Simple Map popup value wrapping

- Decision — collector popup values must stay inside their metric cells at
  compact map widths.
- Changed — made popup grid columns shrinkable and allowed long metric values
  and timestamps to wrap within the popup.
- Validation — pending focused syntax checks and deployment.
- Next — commit, push, deploy, and verify the public map.

2026-12-17 · Simple Map collector popup contrast

- Decision — collector details should remain readable without a blown-out
  light-mode overlay.
- Changed — added a collector-specific popup class and reduced its shadow in
  both themes, with a tighter light-mode shadow.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T183031Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the
  collector popup class and reduced light-mode shadow markers.
- Release evidence — commit `ea3b5f2` is pushed to `codex/ui-scale-140` and
  the collector popup contrast fix is live at `https://map.lzmesh.com/`.
- Next — review a collector popup in light mode during normal browser use;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map collector markers

- Decision — collectors should read as infrastructure markers without
  competing with circular, age-colored node dots.
- Changed — reduced collectors to small orange markers with a 1px dark outline,
  pale center, no glow, and orange theme-aware labels.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T182655Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the smaller
  orange collector marker and theme-aware collector label markers.
- Release evidence — commit `7bdec06` is pushed to `codex/ui-scale-140` and
  the differentiated collector styling is live at `https://map.lzmesh.com/`.
- Next — review collector markers in both themes during normal browser use;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map Atlas node markers

- Decision — simple-map node markers should match Atlas sizing and retain a
  crisp black outline; label colors should communicate provenance in both themes.
- Changed — matched age-based marker radii to Atlas’s 4.25/3.85/3.5px scale,
  set a 1px black outline, restored RF/mixed/MQTT label colors in light mode,
  and made light-mode clusters semi-transparent dark blue with white counts.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T182316Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the Atlas
  dot-size/outline, provenance-label, and transparent-cluster markers.
- Release evidence — commit `011ce19` is pushed to `codex/ui-scale-140` and
  the marker, label, and cluster styling changes are live at
  `https://map.lzmesh.com/`.
- Next — review marker sizing, provenance labels, and transparent clusters in
  both themes during normal browser use; obtain host authorization for a
  service restart if one becomes necessary.

2026-12-17 · Simple Map initial light-mode cluster styling

- Decision — the saved light theme must style grouped data layers on first
  load, not only after a manual theme switch.
- Changed — initialize MapLibre data layers through a shared handler that
  immediately reapplies the saved theme on both initial and style loads.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T181329Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the shared
  initial layer/theme initialization handler.
- Release evidence — commit `d36557f` is pushed to `codex/ui-scale-140` and
  the initial light-mode cluster styling fix is live at
  `https://map.lzmesh.com/`.
- Next — perform a fresh browser load with saved light mode and confirm grouped
  counts begin with dark-blue styling; obtain host authorization for a service
  restart if one becomes necessary.

2026-12-17 · Simple Map light-mode cluster counts

- Decision — grouped-node counts need strong contrast against the light
  basemap.
- Changed — light-mode cluster circles now use dark blue with white counts;
  dark mode remains unchanged.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T181134Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the dark
  blue cluster and white count markers.
- Release evidence — commit `a097159` is pushed to `codex/ui-scale-140` and
  the light-mode grouped-count fix is live at `https://map.lzmesh.com/`.
- Next — review grouped counts in light mode during normal browser use; obtain
  host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map mixed provenance color

- Decision — mixed RF/MQTT provenance should remain distinct but use a darker
  blue for improved contrast.
- Changed — updated the shared mixed provenance color to `#2878b8` across the
  map UI, source indicators, lines, legend, and details.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T180745Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the darker
  mixed-blue CSS and JavaScript markers.
- Release evidence — commit `bebcaa2` is pushed to `codex/ui-scale-140` and
  the darker mixed provenance color is live at `https://map.lzmesh.com/`.
- Next — review mixed RF/MQTT labels in both themes during normal browser use;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map light-mode node colors

- Decision — light-mode node markers should use the age/time palette rather
  than the default light-blue outline.
- Changed — light-mode node outlines and selected-node rings now follow the
  green, amber, red, and gray age colors used by the map dots. Node labels
  follow that same age color in light mode; dark mode is unchanged.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T180513Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the
  light-mode age-colored label marker.
- Release evidence — commit `77faf3a` is pushed to `codex/ui-scale-140` and
  the light-mode label color fix is live at `https://map.lzmesh.com/`.
- Next — review the age colors in light mode during normal browser use; obtain
  host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map plain node labels

- Decision — node names should use the same quiet, plain-text treatment as
  Atlas, without a black shadow, outline, or label plate.
- Changed — removed the MapLibre node-label plate and text halo while retaining
  theme-aware label colors and hover tooltips for short and long names.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  documented Python environment remains inaccessible from this session. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T175846Z.tar.gz`; host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, source and
  deployed template hashes matched, and the public HTML contained the plain
  label marker without the old label-plate marker.
- Release evidence — commit `e537842` is pushed to `codex/ui-scale-140` and
  the plain node-label fix is live at `https://map.lzmesh.com/`.
- Next — review node labels in both themes during normal browser use; obtain
  host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map refresh and node hover follow-up

- Decision — the saved theme must choose the initial MapLibre basemap, and
  node interaction should provide visible, readable feedback without relying
  on a white hand cursor or an obscured map label.
- Changed — initial map style now honors saved light mode, the map uses a
  default cursor with a crosshair over interactive nodes, and node hover shows
  a themed short/long-name tooltip.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T175043Z.tar.gz`. Host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, and the public
  HTML contained initial theme selection, default/crosshair cursor behavior,
  and node hover tooltip code.
- Release evidence — commit `04d0c37` is pushed to `codex/ui-scale-140` and
  the fixes are live at `https://map.lzmesh.com/`.
- Next — review light-mode refresh and node hover behavior in a browser;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map refresh and cursor contrast follow-up

- Decision — saved light mode must cover native controls and MapLibre label
  colors, and map interaction feedback must remain visible on light basemaps.
- Changed — applied `color-scheme` during pre-paint and theme updates, changed
  light-mode node labels to a dark readable color, and replaced the white hand
  cursor with a map crosshair.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  map subtree was synced after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T174718Z.tar.gz`. Host policy
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, and the public
  HTML contained the color-scheme, readable light label, and crosshair fixes.
- Release evidence — commit `454898b` is pushed to `codex/ui-scale-140` and
  the fixes are live at `https://map.lzmesh.com/`.
- Next — review refresh persistence and pointer visibility in both themes;
  obtain host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map label contrast follow-up

- Decision — Simple Map node labels should use the same quiet, solid label
  treatment as Atlas in both themes; the light basemap must not expose the
  dark label plate.
- Changed — made the MapLibre label plate pixels and text halo theme-aware,
  retaining the dark surface in dark mode and using a light solid surface with
  restrained halo in light mode. Added a regression assertion.
- Validation — inline map JavaScript syntax and `git diff --check` passed; the
  documented Python environment remains inaccessible from this session.
- Validation — the committed change was synced to the installed map after
  creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T174340Z.tar.gz`. The host
  denied the service restart because interactive authentication is required,
  but the active Flask process served the updated template per request. The
  public endpoint returned HTTP 200, `/healthz` was healthy, and the public
  HTML contained the new light label plate and theme-update code.
- Release evidence — commit `28eb382` is pushed to
  `codex/ui-scale-140` and the label contrast fix is live at
  `https://map.lzmesh.com/`.
- Next — review node labels in both themes during normal browser use; obtain
  host authorization for a service restart if one becomes necessary.

2026-12-17 · Simple Map text scale and theme controls

- Verified — the public map is the tracked `maps/lzmesh-public` component in
  this repository, deployed at `/opt/atlas/maps/lzmesh-public` behind the
  active `lzmesh-map.service` and currently served at `https://map.lzmesh.com/`.
  The requested `maps.lzmesh.com` hostname did not resolve; do not treat it as
  a deployment target without DNS or routing confirmation.
- Verified — source map files and the installed map files matched before this
  change. The installed `/opt/atlas` checkout contains unrelated dirty Atlas
  changes and was not modified.
- Changed — added a persisted 70–130% text slider with 100% as the existing
  baseline, pre-paint theme initialization, a light/dark toggle, readable
  light-mode surfaces, and synchronized light/dark Carto basemaps. Added map
  tests, README guidance, and the Unreleased changelog entry.
- Validation — inline map JavaScript syntax and `git diff --check` passed. The
  Python map suite could not run because the documented `/opt/lzmesh-map/venv`
  is not executable from this session and the base Python environment lacks
  Flask. Deployment synced the map subtree after creating rollback archive
  `/opt/atlas/rollback/lzmesh-map-before-20261217T172348Z.tar.gz`; the service
  restart was denied by host policy, but the active Flask process reads the
  template per request and served the new controls immediately. The public
  endpoint returned HTTP 200, `/healthz` returned healthy, and the public HTML
  contained the slider/theme markers. No collector, broker, bridge, device, or
  radio access performed.
- Release evidence — commit `265f054` is pushed to
  `codex/ui-scale-140`; the Simple Map UI is live at `https://map.lzmesh.com/`.
- Next — review the map at desktop/mobile widths and obtain host authorization
  for a service restart if a process restart is required later.

2026-12-17 · Source baseline main @ 6468f3a324 in Hoser01/meshtastic-atlas

- Completed — verified source identity and established this repository handoff. No application code changed.
- Decision — use this repository for its component. Keep installed services separate from the development checkout.
- Open — existing tasks outside this checkout and deployed revision have not been reconciled. Do not infer completion from a clean Git tree.
- Next — Confirm which collector, API or map behavior is affected. Compare docs/API.md with the component and choose a synthetic regression test.
- Validation — repository and documentation checks only. No application tests, live checks or deployment performed.

2026-12-17 · UI text scale adjustment

- Decision — keep the existing 140% rendering scale as the interface control's 100% baseline; allow actual rendering scales from 100% to 180% in 5% rendering increments.
- Changed — the web client defaults to the 140% rendering scale and displays the selected value relative to that baseline; persisted values outside the new rendering range fall back to the default. Added the Unreleased changelog entry.
- Validation — `npm run lint`, `npm run build`, and `git diff --check` passed. Build emitted only the existing large-chunk warning and vinext dynamic-route classification notice.
- Release evidence — live production deployment completed on `w0wcsrv`: `/opt/atlas/web` was updated, built, and `atlas-web.service` was restarted. `https://atlas.lzmesh.com/` returned HTTP 200 and server-rendered HTML showed the `100%` baseline. Rollback archive: `/opt/atlas/rollback/ui-scale-140-before-20261217T145447Z.tar.gz`. No device, broker, bridge, or radio access performed.
- Next — monitor the live UI for user feedback; restore the rollback archive and restart only `atlas-web.service` if reversal is required.

2026-12-17 · UI scale slider and panel overflow follow-up

- Decision — expose a relative 70–130% slider while retaining the prior 140% rendering size at the displayed 100% setting; migrate the previous `atlas-ui-scale` values into the new preference key.
- Changed — provenance and map-layer titles now use a 9px base, long filter labels can shrink and wrap within their grid, and the left network panel owns scrolling instead of clipping expanded provenance or layer sections.
- Validation — `npm run build` and `git diff --check` passed. `npm run lint` still reports the repository's existing React hook/purity errors (including pre-existing lines in `web/app/page.tsx` and other pages); no new warning specific to the slider was reported beyond the existing page diagnostics.
- Release evidence — not deployed; production remains on the previously recorded revision until go-live is explicitly requested.
- Next — review the slider and expanded panel at narrow/mobile and desktop widths, then deploy only after approval.

2026-12-17 · Provenance density, node names, and theme

- Decision — keep provenance rows compact at narrow widths, expose complete node names through native hover tooltips, and make light mode a persisted interface preference with a matching light Carto basemap.
- Changed — provenance titles and descriptions now stay on one ellipsized line, node list buttons expose the complete short/long name in `title` and accessible labeling, and the header theme control switches shell colors plus the raster basemap.
- Validation — `npm run build` and `git diff --check` passed. Build retained only the existing large-chunk and route-classification notices.
- Release evidence — not deployed; the prior production revision remains live until this follow-up is committed, pushed, and deployed.
- Next — commit and push after review, then use an approved deployment wrapper or manually run the deployment commands on `w0wcsrv`.

2026-12-17 · Light-mode contrast follow-up

- Decision — keep the light basemap and correct remaining hard-coded dark-theme text/surfaces so header, footer, evidence, dialogs, and controls remain readable; use native tooltips for truncated provenance labels.
- Changed — light-mode contrast overrides now cover the ATLAS wordmark, header metrics, footer copy/links, node evidence cards, provenance callouts, help, and legend surfaces. Provenance buttons expose their complete label and description in `title` attributes.
- Validation — the live endpoint recovered to HTTP 200 after the reported deployment-time 502; the 502 was observed during the service restart probe and was not treated as successful deployment evidence. Follow-up changes are not deployed.
- Next — run `npm run build`, commit/push this follow-up, then deploy with `/usr/local/sbin/atlas-deploy` and verify a post-restart HTTP 200 after a short readiness wait.

2026-12-17 · Packet evidence navigation

- Decision — selecting packet activity should open a focused evidence popout so users can browse the current node's packet history without repeatedly reopening rows.
- Changed — packet evidence now has FIRST/PREV/NEXT/LAST controls, retains the follow-on-map action, marks the activity section for the guided tour, and updates Help Center guidance for packet browsing, text scaling, and theme switching.
- Validation — `npm run build` and `git diff --check` passed. The restricted wrapper built and restarted the installed web service; its immediate Cloudflare probe saw a transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200. Live HTML included the `100%` text-scale baseline.
- Release evidence — production revision `0be0854` is live on `atlas.lzmesh.com`; rollback archive creation was handled by `/usr/local/sbin/atlas-deploy`. No collector, broker, bridge, device, or radio access performed.
- Next — update the deployment wrapper to retry readiness before returning failure, then continue monitoring packet-evidence navigation and theme contrast.

2026-12-17 · Light-mode and packet-popout correction

- Decision — light mode must restyle all visible controls and labels, not only the shell; packet evidence must render outside the blurred evidence panel's containing block.
- Changed — added light-mode overrides for map controls, MapLibre labels/attribution, status pills, quality metrics, activity text, and related surfaces. Rendered packet evidence with a document-level portal so its fixed popout is independent of the right sidebar.
- Validation — `npm run build` and `git diff --check` passed. The restricted wrapper built and restarted the installed web service; its immediate Cloudflare probe again saw a transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — production revision `3719ef7` is live on `atlas.lzmesh.com`; the packet popout is now rendered through a document-level portal outside the sidebar's backdrop-filter containing block.
- Next — update the deployment wrapper to retry readiness before returning failure, then monitor light-mode contrast and packet-popout behavior.

2026-12-17 · Remaining light contrast and evidence typography

- Decision — light mode must include dynamic MapLibre cluster paint and status surfaces, while packet evidence needs a solid dark surface and larger independent typography.
- Changed — light-mode cluster circles/counts, RF-live/follow status, node metadata, recently-heard rows, activity headings, quality/observer overlays, event rail, timeline, legend/help dialogs, and guided-tour cards now use readable light surfaces. Packet evidence uses an opaque dark surface in dark mode and 9px/12px label/value sizes at the displayed 100% setting. The topbar tour now explains the 70–130% slider and theme/basemap toggle.
- Validation — `npm run build` and `git diff --check` passed for the overlay audit. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `a50a8d8` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify both theme variants and packet evidence at desktop/mobile widths during normal use.

2026-12-17 · Node hover and guided-tour contrast correction

- Decision — highlighted tour targets must remain clear in both themes, and node-list names should use the same compact visual hierarchy as the other navigation labels.
- Changed — reduced node-list name sizing, added light hover/selected states, corrected Help Center card/navigation/FAQ/trust surfaces, and removed the light-mode full-screen tour background so only the surrounding mask is shaded.
- Validation — `npm run build` and `git diff --check` passed. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `7e2bc25` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify the guided tour, Help Center, and node hover states in both themes during normal use.

2026-12-17 · Packet evidence popout typography correction

- Decision — packet evidence should read as an independent popout with a conventional top-right close control and the same user-controlled text scaling as the rest of the site.
- Changed — strengthened light-mode marker-label overrides for focused and observer nodes, moved the packet-evidence close control to the top-right, and increased packet-evidence labels/values at the 100% baseline while retaining the 70–130% slider relationship.
- Validation — `npm run build` and `git diff --check` passed. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `f599d9f` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify node evidence and packet evidence in both themes during normal use.

2026-12-17 · Map node hover popup contrast correction

- Decision — all node hover implementations, including MapLibre-rendered hit-layer popups, must follow the selected theme.
- Changed — added light-mode background, text, border, shadow, and pointer styling for the `node-hover-popup` that appears over rendered nodes.
- Validation — `git diff --check` remains clean; this correction is not committed or deployed yet.
- Next — commit and deploy after review, then verify hover behavior across clustered and expanded map nodes.

2026-12-17 · Theme refresh stability

- Decision — the saved theme preference must be applied before first paint so a refresh does not visibly initialize in dark mode before switching to light.
- Changed — added a small pre-paint theme initializer in the root layout and initialized the client theme state from the document preference, while retaining the existing local-storage synchronization.
- Validation — `npm run build` and `git diff --check` passed. Build emitted only the existing large-chunk and vinext dynamic-route classification notices. The deployment wrapper's immediate Cloudflare probe saw a transient HTTP 502 during restart; an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `668a5dc` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify a saved light-mode refresh in a normal browser session.

2026-12-17 · Packet evidence typography follow-up

- Decision — packet evidence needs a larger readable baseline across its body copy, field values, and navigation controls while remaining responsive to the shared text slider.
- Changed — increased packet-evidence body and navigation typography; the MapLibre node hover popup now also follows the light theme.
- Validation — `npm run build` and `git diff --check` passed. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `c9aaa2c` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify packet evidence at 70%, 100%, and 130% during normal use.

2026-12-17 · Packet evidence header and baseline sizing

- Decision — the packet-evidence close control must be unambiguous at the popout's top-right, and packet content must remain comfortably readable at the 100% slider setting.
- Changed — separated the close X from the PACKET EVIDENCE title, anchored it to the top-right, and increased labels, values, navigation controls, and body copy using the shared UI scale.
- Validation — `npm run build` and `git diff --check` passed. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `60a96a4` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify packet evidence at 70%, 100%, and 130% during normal use.

2026-12-17 · Packet evidence slider binding

- Decision — portaled packet evidence must receive the same computed UI scale as the main shell.
- Changed — passed the computed 70–130% scale directly to the document-level packet-evidence portal and increased its navigation controls.
- Validation — `npm run build` and `git diff --check` passed. The restricted deployment wrapper built and restarted the installed web service; its immediate Cloudflare probe saw the expected transient HTTP 502, while an independent check after five seconds confirmed `atlas-web.service` active and `https://atlas.lzmesh.com/` HTTP 200.
- Release evidence — commit `05239fd` is pushed to `codex/ui-scale-140` and is live on `atlas.lzmesh.com`. No collector, broker, bridge, device, or radio access performed.
- Next — verify packet evidence at 70%, 100%, and 130% during normal use.
