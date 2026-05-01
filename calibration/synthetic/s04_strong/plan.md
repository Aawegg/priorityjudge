# Reduce p99 API Latency from 850ms to 250ms by 2026-08-01

**Owner:** Platform team — Jules (lead), Mei (reviewer).
**Tracking:** PROJ-4421.

## Why this is the team's #1 priority

p99 latency is the single biggest driver of customer-reported timeouts (62%
of last quarter's "is it down?" tickets) and blocks the enterprise-tier SLA
launch (contract requires p99 < 300ms). Every other Platform initiative is
gated behind hitting 250ms.

## Sequencing and rationale

1. **Week 1: Measure** — instrument the gateway with per-route p99 buckets.
   Without this, every later step is guessing. Owner: Jules.
2. **Week 2-3: Eliminate top-1 hotspot** — based on internal data, the
   `GET /v1/orders` aggregation is responsible for ~40% of p99 time. Owner:
   Mei. Trade-off: the proposed cache adds 30s of staleness; product has
   confirmed this is acceptable for this endpoint (see Risk 2).
3. **Week 4-5: Connection-pool tuning across services** — second-largest
   contributor (~20%). Lower-confidence ROI; if measurement after week 2
   shows we're already under 350ms, we skip this step and move to step 4.
4. **Week 6-7: Async fan-out for `POST /v1/checkout`** — third-largest
   contributor (~15%). Highest engineering cost of any step here.

Items explicitly deferred (not deleted): query plan rewrites for the
analytics endpoints (separate quota), CDN edge caching (Q3 initiative),
gRPC migration (architecture council, not a latency project).

## Risks

1. **Measurement reveals a different distribution** than the one above.
   Mitigation: end of week 1 we hold a go/no-go review and re-prioritise
   steps 2-4 based on actual data.
2. **30s cache staleness on `/v1/orders` causes a customer regression.**
   Mitigation: cache only the aggregation, not per-order fields; ship
   behind a feature flag with 1% canary for 48h before full rollout.
3. **Connection-pool tuning destabilises a downstream service.** Mitigation:
   each service change is a separate PR with its own canary; revert is
   one-click.

## Assumptions

- Current p99 baseline (850ms) is measured at the gateway, not at the
  client. If client-side p99 is materially worse, this plan does not
  cover it; we would need a separate workstream.
- Traffic shape during the project window remains within ±20% of last
  month's. A traffic spike that changes the dominant hotspot invalidates
  the sequencing.

## Open questions

- Do we want to keep the `GET /v1/orders` cache once latency is fixed, or
  remove it? Decision deferred to retrospective.

## Dependencies

- **Upstream:** Observability team must finish the histogram-bucket export
  (PROJ-4310) before week 1. Confirmed in writing on 2026-04-22.
- **Downstream:** Enterprise launch (PROJ-4500) is waiting on this hitting
  250ms. They are aware of the 2026-08-01 target and have planned
  accordingly.

## Success criteria

- Gateway-measured p99 ≤ 250ms over a rolling 7-day window by 2026-08-01.
- p99 over the last 24h ≤ 300ms continuously for the 30 days following
  rollout (no regression).
- No related SEV-2 or SEV-1 incidents during the project window.

## Out of scope

- p50 and p90 latency (already within target).
- Endpoints under `/v1/internal/*` (not customer-visible).
- Mobile-client connection optimisation (separate Mobile team workstream).
