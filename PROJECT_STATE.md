# ATLAS handoff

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
- Release evidence — Sites production deployment succeeded for ATLAS Live RF Map at https://atlas-live-rf-map.hoser01.chatgpt.site; deployment ID `appgdep_6b23f65e30e48191b2cc413c9e14ec41`, published Site source commit `0c2302fff6fdece56cebaa3784623ea0d801b3e3`. No device, broker, bridge, or radio access performed.
- Next — verify the live control visually at the deployed URL; rollback is available through the prior Site version if needed.
