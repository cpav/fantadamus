# ADR-0010: The approved pages, read once from AWS to learn whether the sites accept it

- **Status:** Accepted by the owner, 2026-12-14, for the probe (Proposed the same day); on 2026-12-15, for reading
  from AWS the three sites its Result names
- **Deciders:** the owner
- **Specs affected:** `mvp-online`; extends [ADR-0006](0006-mvp-fantadamus-collects-round-facts.md)

## Context

ADR-0006 lets Fantadamus fetch the approved pages from the player's Mac, under ADR-0004's rules. Phase 3 runs the
collection in a Lambda, from an AWS address, which ADR-0006 doesn't cover. Some sites refuse or challenge cloud
addresses. The owner chose, on 2026-12-14, to learn rather than guess: one probe during the first deploy (`mvp-online`'s
decision 2).

## Options

| Option | For | Against |
|---|---|---|
| A. One probe from AWS, then read from AWS each site that answers | One read of each approved page, under ADR-0004's rules; each site's answer decides, site by site | A new route, approved here first |
| B. Keep all reading on the owner's Mac | No new route | The friend's answers are as fresh as the Mac's last run, and the Mac must stay on |
| C. Read from AWS without a probe | Simplest | A site that refuses AWS fails silently, round after round |

## Decision

**A.** Once the stack is deployed, the owner runs `make probe`. The collector reads each page on the MVP reading list
once, with robots.txt honoured, at most one request a second per host, and the identifying user agent; it stores
nothing. For each page it reports the status, the size, the time, and whether the reader recognised the page. Until
this ADR lists a site under "Result", the collector reads nothing from AWS (`FANTADAMUS_READ_FROM_AWS` off).

- A site whose pages all answer as from the Mac is read from AWS, on demand and on the schedule, under ADR-0004's
  rules, as ADR-0006 reads it from the Mac.
- A site that refuses, challenges or doesn't answer stays on the owner's Mac, which writes its facts into the home's
  inbox on S3 (`mvp-online` design C5).

## Result

**2026-12-15, `make probe`, from `eu-north-1`:** every page on the MVP reading list answered from AWS as it does from
the Mac, and its reader recognised it.

| Site | Pages | Answered | Recognised | Time a page |
|---|---|---|---|---|
| `www.fantacalcio-online.com` | 2: the round page, the ratings | 2, status 200 | 2 | 0.9 to 1.3 s |
| `www.fantacalcio.it` | 5: statistics, penalty takers, table, injuries, suspensions | 5, status 200 | 5 | 0.1 to 1.0 s |
| `en.wikipedia.org` | 4: the three European competitions' league phases, the Coppa Italia | 4, status 200 | 4 | 0.4 to 1.0 s |

The owner's decision the same day ("Yes, all three"): all three sites are read from AWS (`[online] read_from_aws`), on
the schedule. No site stays on the Mac, so the home's inbox (`mvp-online` task 7.4) isn't built. The probe's full
answer, counts and sizes only, is kept in the owner's git-ignored `data/private/`. While the account's Lambda quota
keeps the endpoint without a collector (`mvp-online` design C3, as deployed), the sites are read by the schedule only,
every 15 minutes.

## Consequences

- ADR-0006's guardrails hold on AWS: the approved pages only, ADR-0004's rules, no page text stored.
- If a site later refuses AWS, its reads fail as a page that gets no answer (`mvp-fixes`), the collection log shows it,
  and this ADR is revisited.

## Sources

- [ADR-0004](0004-mvp-on-demand-web-ingestion.md) and [ADR-0006](0006-mvp-fantadamus-collects-round-facts.md): the
  rules for fetching, and the route from the Mac.
- [The review before Phase 3](../reports/review-before-phase-3.md), section 9 and R14: "fetch the approved pages once
  from a Lambda".
- [The source registry](../source-registry.md): the MVP reading list.
