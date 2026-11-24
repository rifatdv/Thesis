# Decision Log

| # | Date | Decision | Reason / evidence |
|---|------|----------|-------------------|
| D1 | 2026-11-24 | Crop scope changed from the original CLAUDE.md candidates (wheat, potato; Boro optional) to rice only: Aus, Aman, Boro. | Confirmed scope in user brief of 2026-11-24. Original copied to `docs/CLAUDE_original.md`. |
| D2 | 2026-11-24 | Study point 24.80 N, 88.93 E (Naogaon Sadar vicinity), single grid point; results not generalised to the district. | Instruction not to generalise point/grid data. |
| D3 | 2026-11-24 | Study period 2001–2025 (POWER hourly availability starts 2001). Forecast test years 2015–2025, rolling origin. | Data availability; protocol §4. |
| D4 | 2026-11-24 | Hourly POWER re-downloaded in UTC; label = start of hour (profile symmetric about 06:00 UTC ≈ solar noon 06:04 UTC). LST files kept but unused. | Avoid ambiguity in solar geometry. |
| D5 | 2026-11-24 | Reference Crossref verification of all DOIs; one candidate DOI (Mainuddin et al. 2015, `10.1007/s00271-014-0451-4`) returned HTTP 404 and was dropped. | No unverified citation enters the bibliography. |
| D6 | 2026-11-24 | AWD-R baseline bug fixed: the rain-reduced refill target is held for the whole refill event. | Found on development years 2010–2014 (not test years). |
| D7 | 2026-11-24 | SA-MPC: "opportunistic" rule added — when the LP projects an energy-limited deficit, pump at the day's full actual PV capacity (never above the refill target). | Development years 2010–2014: without it, derated forecast capacity caused avoidable deficits (Boro median violation days 37 → 10). |
| D8 | 2026-11-24 | SA-MPC: terminal storage buffer = max cumulative climatological demand–supply deficit over 30 days beyond the horizon (sequent-peak principle). | Development years: Boro median violation days 10 → 7 at design PV size; remaining violations are mostly land-preparation shortfall common to all strategies. Design frozen after this change; ablations of D7/D8 are reported on test years. |
| D9 | 2026-11-24 | Pre-registered H3 retained unchanged even though development years suggest the Boro non-inferiority criterion may fail. | Report negative results honestly. |
