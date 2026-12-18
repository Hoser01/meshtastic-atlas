# Observer alerting handoff

This is a cross-project concern. Keep the observer-state contract in Atlas,
but discuss Discord delivery in ArrBot and dashboard presentation/refresh in
the infrastructure-dashboard project.

## Atlas contract

Consume `GET /api/v1/observer-health` from Atlas. The endpoint reports two
independent dimensions:

- `status` — collector service health: `online`, `rf_quiet`, `degraded`, or
  `offline`.
- `radio_status` — RF path health: `active`, `quiet`, or
  `mux_disconnected`.

Current rules:

- `offline`: no server-received heartbeat, or the most recent server-received
  heartbeat is older than 180 seconds.
- `degraded`: heartbeat is current, but the MUX is disconnected or the delivery
  queue is non-empty.
- `rf_quiet`: heartbeat and MUX are healthy, but no unique RF observation has
  arrived for more than one hour, or there is no RF observation yet.
- `online`: heartbeat and MUX are healthy and unique RF evidence arrived within
  the last hour.
- `radio_status=mux_disconnected` takes precedence over RF activity when the
  MUX is disconnected.

Heartbeat age is based on server receipt time, not the collector's client clock.
Consumers should use `status` for observer outage alerts and may use
`radio_status`/`rf_activity_age_seconds` for RF-quiet notifications. Do not
infer liveness from `last_heartbeat` alone.

## Ownership and handoff

### ArrBot / Discord

Repository: `Hoser01/LZ-ArrBot`

ArrBot should own fetching or receiving this state, Discord message formatting,
per-observer alert policy, deduplication/cooldown, recovery messages, and
channel routing. The ArrBot conversation should answer:

- Which Atlas endpoint or event source is currently consumed?
- Does it distinguish `offline`, `degraded`, and `rf_quiet`?
- What are the alert and recovery cooldowns?
- How are Discord outages or Atlas API timeouts surfaced?

### Infrastructure dashboard

The registry identifies `infra-dashboard` at `dashboard.lzarc.com` on `web01`,
with `lz-dashboard-auth.service`, `nginx.service`, and the dashboard refresh/
receive helpers. That project should own the adapter that imports observer
health, dashboard severity/color mapping, refresh cadence, and stale-data
indicators. It should not recreate heartbeat or RF-quiet rules independently.

## Acceptance checks

For either consumer, test synthetic states for each of the four `status`
values, plus MUX-disconnected radio state, stale/future client timestamps, API
timeout, and recovery. Verify that a healthy-but-RF-quiet collector is not
reported as offline and that an offline collector is not kept online by a
future-dated client heartbeat.

Do not put tokens, Discord credentials, private addresses, packet payloads, or
incident evidence in this handoff.
