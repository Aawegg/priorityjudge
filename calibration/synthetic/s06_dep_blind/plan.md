# Q3: Launch the Public API

## Goal

Ship a public REST API that lets third-party developers read and write
account-scoped resources. Owner: Platform team (Sasha lead).

## Scope

- Read endpoints for accounts, orders, invoices, products.
- Write endpoints for orders and invoices.
- API key issuance flow in the dashboard.
- Rate limiting per API key (1000 rpm baseline, 5000 rpm for paid tiers).
- Public reference docs hosted at developer.example.com.

## Sequencing

Three two-week sprints, in order:

1. Sprint 1 — read endpoints, API-key issuance, rate limiter.
2. Sprint 2 — write endpoints, dashboard API-key UI, error taxonomy.
3. Sprint 3 — docs, examples, sandbox, beta launch with 5 design partners.

Trade-off: we considered shipping a GraphQL gateway in addition to REST,
but deferred to Q4 to keep the surface area small for the first release.

## Risks

- **API misuse exposes private fields.** Mitigation: write a denylist of
  fields that must never be returned, gate every endpoint on it, ship a
  test suite that fails the build if a denylisted field appears in a
  response body.
- **Aggressive callers hit the rate limiter.** Mitigation: 5xx budgets per
  key visible in the dashboard, plus a 24h grace window on first breach.

## Success

- 5 design partners actively calling the API by end of Q3.
- p95 response time ≤ 250ms across all read endpoints.
- Zero P0/P1 security incidents in the 60 days following launch.
