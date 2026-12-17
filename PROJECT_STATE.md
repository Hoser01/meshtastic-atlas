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
- Release evidence — live production deployment completed on `w0wcsrv`: `/opt/atlas/web` was updated, built, and `atlas-web.service` was restarted. `https://atlas.lzmesh.com/` returned HTTP 200 and server-rendered HTML showed the `100%` baseline. Rollback archive: `/opt/atlas/rollback/ui-scale-140-before-20261217T145447Z.tar.gz`. No device, broker, bridge, or radio access performed.
- Next — monitor the live UI for user feedback; restore the rollback archive and restart only `atlas-web.service` if reversal is required.

2026-12-17 · UI scale slider and panel overflow follow-up

- Decision — expose a relative 70–130% slider while retaining the prior 140% rendering size at the displayed 100% setting; migrate the previous `atlas-ui-scale` values into the new preference key.
- Changed — provenance and map-layer titles now use a 9px base, long filter labels can shrink and wrap within their grid, and the left network panel owns scrolling instead of clipping expanded provenance or layer sections.
- Validation — `npm run build` and `git diff --check` passed. `npm run lint` still reports the repository's existing React hook/purity errors (including pre-existing lines in `web/app/page.tsx` and other pages); no new warning specific to the slider was reported beyond the existing page diagnostics.
- Release evidence — not deployed; production remains on the previously recorded revision until go-live is explicitly requested.
- Next — review the slider and expanded panel at narrow/mobile and desktop widths, then deploy only after approval.
