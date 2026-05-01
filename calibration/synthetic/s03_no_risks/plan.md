# Migration: Move Billing from Stripe to Adyen

## Owner

Payments team — Priya leads, Anders reviews.

## Why now

Adyen's interchange-plus pricing saves us an estimated 0.4% on EU card volume.
On our current EU run-rate ($120M/year), that's $480k/year. Stripe's renewal
is up in 90 days; switching during the renewal cycle avoids early-termination
fees.

## Scope

In scope:

- Move EU card payments to Adyen.
- Keep US card payments on Stripe for the next two quarters.
- Re-implement subscription billing on Adyen's recurring API.
- Reconcile invoices generated during the cutover window.

Out of scope:

- Non-card payment methods (SEPA, iDEAL) — separate workstream in Q3.
- US card volume — staying on Stripe through end of Q2.

## Sequencing

1. Week 1-2: Build Adyen sandbox integration; pass Adyen's certification.
2. Week 3: Dual-write to both processors in production for 7 days.
3. Week 4: Cut new EU subscriptions to Adyen.
4. Week 5-6: Migrate existing EU subscriptions in 10% batches.
5. Week 7: Decommission Stripe EU.

## Success criteria

- 0 charge failures attributable to the migration during cutover.
- EU card auth-rate within 0.3 percentage points of Stripe baseline.
- All in-flight invoices reconciled with `unmatched_count == 0`.
- Migration complete by end of week 7.
