# Design Document: `mvp-cold-start` (between Phase 3 and v1)

Status: **Covered by the owner's approval of 2027-01-01** (decision 3) · From the approved
[requirements](requirements.md) · The endpoint's part (R1, R2) is `mvp-online` task 13; this is the collector's

## Overview

On a cold start the collector copies `silver/` and only lists `bronze/`. A record is fetched when something opens it: a
table written again, or a submission that may be a repeat. What it publishes, and when, doesn't change.

Three rules keep the records safe, whatever state the copy is in:

1. **One way in.** Records are opened through `LakeStore.bronze_files` alone, and it fetches before it looks.
2. **All or nothing.** A table is written again from every record S3 lists at that moment, or the run fails.
3. **Bronze only grows.** `publish` works out everything it would do before its first write, and refuses if that would
   delete or replace a record. S3 itself refuses a new record whose name is taken.

## Components

### C1. The store asks for records (`lake/duckdb_store.py`; R3.1 to R3.3, R3.5)

- `Records` is what a store needs of a copy that doesn't hold them all: `listed(source)`, the records' names as last
  listed, and `fetch(source, part)`, which puts in the folder every record whose name holds `part`, or raises.
  `LakeStore(root, records=copy)` uses it. On the Mac there is none, and nothing changes.
- `bronze_files(source, part="")` fetches first, then lists the folder. A rebuild opens every record through it, and a
  repeated submission only those with its content hash (`part`).
- `bronze_ids(source)` gives names without opening anything: the folder's and the listed ones. The alerts' look-back
  (`received`) needs no more.
- `append_bronze` takes a name neither in the folder nor listed.
- A test reads the source: no other module may build a path into `bronze/`, except `migrate.py`, which moves an old
  folder on the Mac. An empty folder can't be mistaken for an empty source.

### C2. The copy that lists bronze (`lake/s3_lake.py`; R3.1, R3.2, R3.4)

`LakeCopy(..., bronze_listed=True)`, for the collector only.

- **`refresh`** lists the whole lake once, one request for every 1,000 files. It fetches what isn't bronze, as before, and
  keeps the records' names and ETags in its state.
- **Its state file is its own,** `.listed.json`, written whole or not at all. Without one that can be read, the folder's
  contents aren't known to be the lake's: they're removed, and the copy starts as in a new container.
- **`fetch`** lists the source's records again, so that a rebuild never rests on an older list. It gets those the folder
  lacks, or holds with other bytes, 32 at a time, each checked against its ETag. It raises `RecordsError` if a record
  listed before is gone from S3, or if one can't be fetched. The table isn't touched until every record is there.
- **`publish`**, for every kind of copy, first compares and writes nothing:
  - a record known to be on S3 that it would delete or replace: `RecordsError`;
  - another run published since this copy's refresh (the marker moved): `RecordsError`, so that an old table never
    covers a newer one. With one collector at a time this doesn't happen.
  - a record cut short on disk, or a silver file that S3 still needs and the copy lost: `RecordsError`.

  A refusal drops the copy's state, so the next run starts from S3.

  Then it sends new records, with `If-None-Match: *`, then silver, each table's `_table.json` after its months' files,
  then the deletions in silver, then the marker. That order is today's. A record that S3 already has with the same bytes
  was sent by a publish that stopped half-way, and counts as sent. One with other bytes stops the publish.

### C3. The collector (`cli/lambda_collect.py`; R3.1, R3.2)

- It asks for the listing copy, in a folder of its own beside the former one (`lake-listed`). Neither version of the code
  then meets a folder the other left, in either direction. On S3 the files and the layout are the same.
- A `RecordsError` isn't a `ValueError`, so nothing takes it for a refused submission: the run fails before it publishes.

## When a run fails

| What stops | On S3 | The next run |
|---|---|---|
| A record can't be fetched, or is gone | Nothing changed | The same container rebuilds the table, the new record included; a new one starts from S3. A page is logged as read after it's stored, so it's still due |
| The same, while a round is scored | The new record, and the table marked as out of step, its rows as before (`mvp-online` R5.5: the run goes on) | The next store of that table writes it from every record |
| `publish` refuses | Nothing changed | Starts from S3, whichever container it's in: the copy's state is dropped. The pages the run read count as read, so they're read again when they're next due, as after any failed publish |
| `publish` stops while sending | Added records at most, or silver files no table names yet, or some tables newer; the marker hasn't moved | The same container sends the rest. In a new one, a submission sent again finds its record and writes the table again; a page is read and stored again. This is as before |
| The disk loses or damages a record that no publish had sent | Nothing is lost: its run was reported as failed. A record cut short is never sent, since S3 could never be rid of it | Lost, its row can be published without it; cut short, a rebuild fails until the container is replaced. Both are as before, and the one damage P2 leaves out |

## Properties

| | Property | Requirement |
|---|---|---|
| P1 (AT-5) | For any order of reads, submissions, repeats, stores and publishes that stop half-way, tables out of step, new containers and month ends, S3 holds the same records byte for byte, and tables with the same rows in the same order, as with a collector that copies everything | R3.2 to R3.4 |
| P2 | For any damage to the copy's folder or its state, any publish that stops half-way and any older container used again, every record on S3 stays as it was, every fact reported stored has its rows, and a table never has a row that a rebuild wouldn't, nor in another order | R3.2, R3.4 |

## The time budget and the cost

Measured on 2027-01-01 on the owner's Mac: a new container each time, on a copy of the home filled up to the online
lake's 3,481 records, through the real `boto3` client with S3's usual waits simulated. The last column adds the waits to
the processor time, at 3.1 times the Mac's (`mvp-submissions`, "The time budget"), and 1.2 seconds for the start.

| A cold run that | Requests to S3, before → after | Mac, processor, before → after | On AWS, estimated, before → after |
|---|---|---|---|
| has nothing to store | 3,557 → 76 | 7.1 s → 0.5 s | 24 s → 5 s |
| stores one submission | 3,535 → 58 | 6.9 s → 0.4 s | 23 s → 4 s |
| stores one and writes the largest table again, from 2,352 records | 3,539 → 2,415 | 11.0 s → 9.3 s | 35 s → 30 s |

- **A submission** (`mvp-submissions`, 50 seconds). It waits at most 40 for a busy collector and keeps 10 for the store,
  which now fits them from a cold container too. Before, that took a warm one.
- **Writing a table again isn't much faster,** because it needs every record: about 12 ms each on AWS. If the
  collector was free, a submission that has to do it still fits, until one table has some 3,700 records, around the end
  of January at today's pace. After a long wait for a busy collector it doesn't. Its player is then told that it isn't
  confirmed, as today; it's stored all the same, and submitting it again finds it. Only a store that stopped half-way, a
  record out of order or a change to a table's rows asks for it. A scheduled run has five minutes: some 23,000 records.
- **What still grows** in the other runs is the list: one request for every 1,000 records.
- **The cost:** 2,880 scheduled runs a month made about 10 million reads, an estimated 4 USD. Now it's about 220,000,
  under 0.10 USD. No new resource, permission, dependency or service.
- A scheduled run that reads pages also waits for the sites, at most one request a second each. That hasn't changed.

The times on AWS are estimates until the deploy (AT-8).

**Not done, for a later decision:** denying the collector's role the deletion of records would put rule 3 in AWS as well.
It changes the stack's plan, and the bucket already keeps deleted and replaced files for 30 days.
