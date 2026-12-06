# Future Backlog — macOS & Site (`blackboard-sync`)

Extracted from `firstmate/data/backlog.md` (status as of 2026-12-06).

## Pending Items

- **`bbsync-release-172` — Desktop 2.0.0 post-store-approval site update**
  - Desktop shipped as `2.0.0` (PR #206) and was submitted to the Mac App Store (record `6840591544`) and Microsoft Store on 2026-12-02.
  - Remaining after Mac App Store approval: set `site/min-version.json` `mas_url` (currently `id<TBD>`) and switch the site download button to the Mac App Store; later set `dmg_retired=true` so `.dmg` users are routed to the store. Free; licensing code inert.

- **`bbsync-site-redesign` — Website major refresh**
  - Trigger: after desktop `2.0.0` is live on Mac App Store and Microsoft Store.
  - Reference: `docs/future/site-redesign-plan.md` (Section 10 lists 15 open decisions, including URLs `/mac`, `/windows`, `/get/*`, `dmg_retired` timing, macOS 11-12 handling, iPad pricing display, light/dark themes).
  - iPad app (Blackboard Sync Pro) is live at `https://apps.apple.com/app/id6834083945`.
  - Phases 1-2 (design system + `/ipad` page) can start before store approval; Phase 3+ after approval.

- **`bbsync-promo-video` — App promo videos (iPad first, then Mac/Windows)**
  - Reference: `docs/future/promo-video-research.md` (13 repos reviewed; HyperFrames + `hyperframes-launches` `01-ui-sting` template recommended; 24s, 1920x1080, 60 fps).
  - Needs clean demo-data screen recordings from iPad first, then desktop. Tool choice and timing pending.
