---
type: meeting
date: 2026-08-14
title: "Example ingestion pattern decision"
slug: example-ingestion-pattern-decision
domain: "example"
attendees: ["Dylan", "Priya", "Sam"]
tags: ["ingestion", "cdc", "recon"]
systems: ["orders", "order_lines", "Debezium", "silver layer"]
source: "hyprnote"
duration_minutes: 0
transcript: "../transcripts/2026/2026-08-14-example-ingestion-pattern-decision.txt"
decisions_count: 1
actions_count: 2
promoted: false
---
# Example ingestion pattern decision

**Date:** 2026-08-14  **Domain:** example  **Attendees:** Dylan, Priya, Sam

## Summary

Nightly batch ingestion is missing late-arriving returns, showing up as a 2% variance in
last week's reconciliation. The group agreed to move the `orders` and `order_lines` tables
to change data capture rather than tune the batch window. Open risk is whether the silver
layer merge keeps up with CDC volume; that is being benchmarked before the connector work
is committed to a sprint.

_This is an example note shipped with the template — replace it with your own._

## Decisions

| Decision | Owner | Rationale |
|---|---|---|
| Move `orders` and `order_lines` to CDC instead of nightly batch | Dylan | Batch misses late-arriving returns; 2% recon variance |

## Action items

| Action | Owner | Due |
|---|---|---|
| Spike the Debezium connector for orders | Sam | 2026-09-05 |
| Benchmark silver layer merge at CDC volume | Priya |  |

## Open questions

- Can the silver layer merge keep up with CDC volume?

## Systems and artifacts mentioned

- `orders` table
- `order_lines` table
- Debezium connector
- Silver layer merge

## Transcript

[Full speaker-labelled transcript](../transcripts/2026/2026-08-14-example-ingestion-pattern-decision.txt)

## Promotion checklist

- [ ] Domain details / discovery page
- [ ] Architecture design decisions
- [ ] Status blockers / next
- [ ] ADR for any durable decision above
