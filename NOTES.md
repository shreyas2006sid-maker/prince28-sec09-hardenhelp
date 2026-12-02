# Engineering notes: HardenHelp

## D03 · PostgreSQL

### Migrations (upgrade, downgrade, upgrade)

Commands used:

```text
uv run alembic downgrade -1
uv run alembic current
uv run alembic upgrade head
uv run alembic history
```

Migration output:

```text
Running upgrade  -> d03_001, create documents and pages
Running upgrade d03_001 -> d03_002, add GIN index on document metadata
Running downgrade d03_002 -> d03_001, add GIN index on document metadata
Current revision: d03_001
Running upgrade d03_001 -> d03_002, add GIN index on document metadata
d03_001 -> d03_002 (head), add GIN index on document metadata
<base> -> d03_001, create documents and pages
```

The database is currently at revision `d03_002 (head)`.

### The loader is idempotent

Actual Neon database runs:

```text
run 1: records=20 inserted=0 updated=2 unchanged=18
run 2: records=20 inserted=0 updated=0 unchanged=20
```

The second run made no changes, confirming idempotency.

### EXPLAIN for `severity=high`

Command:

```text
uv run python scripts/explain.py severity high
```

Actual PostgreSQL output:

```text
-- 1) What the planner chooses on its own:
Seq Scan on documents  (cost=0.00..11.00 rows=1 width=36) (actual time=0.663..1.099 rows=7.00 loops=1)
  Filter: (metadata @> '{"severity": "high"}'::jsonb)
  Rows Removed by Filter: 13
  Buffers: shared read=2 dirtied=2
Planning:
  Buffers: shared hit=143 read=8 dirtied=1
Planning Time: 9.283 ms
Execution Time: 1.130 ms

-- 2) Seq scan switched off, to prove the index can be used:
Bitmap Heap Scan on documents  (cost=12.81..16.82 rows=1 width=36) (actual time=1.353..1.358 rows=7.00 loops=1)
  Recheck Cond: (metadata @> '{"severity": "high"}'::jsonb)
  Heap Blocks: exact=2
  Buffers: shared hit=3 read=2
  ->  Bitmap Index Scan on ix_documents_metadata_gin  (cost=0.00..12.81 rows=1 width=0) (actual time=1.327..1.327 rows=10.00 loops=1)
        Index Cond: (metadata @> '{"severity": "high"}'::jsonb)
        Index Searches: 1
        Buffers: shared hit=1 read=2
Planning:
  Buffers: shared hit=1
Planning Time: 0.075 ms
Execution Time: 1.409 ms
```

Why did the planner choose a Seq Scan on my table?

Why: with only 20 sample rows, PostgreSQL estimates that scanning the small table directly is cheaper than using an index.

When would it switch to the GIN index?

When the table grows and the filter matches a relatively small fraction of rows, making index access cheaper than a sequential scan.

The forced-index execution is not faster for this small dataset. The second query demonstrates that PostgreSQL can use the GIN index.

---

## D04 · Docker, Compose and tests

### The image

```text
> docker images hardenhelp:dev
IMAGE            ID             DISK USAGE   CONTENT SIZE   EXTRA
hardenhelp:dev   db285fab292c        300MB           70MB

> docker run --rm hardenhelp:dev id
uid=999(app) gid=999(app) groups=999(app)
```

- Size: 300 MB (under the 400 MB target).
- A measured validation build took 48.57 seconds with cache. The first cold-build time and a rebuild after changing one line were not captured.
- BuildKit reused the unchanged uv-copy and workdir layers; it rebuilt the dependency stage after `uv.lock` changed.

### The stack

```text
api       Up (healthy)       0.0.0.0:8000->8000/tcp
db        Up (healthy)       0.0.0.0:5433->5432/tcp
migrate   Exited (0)
redis     Up (healthy)       0.0.0.0:6379->6379/tcp

INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
records=20 inserted=0 updated=0 unchanged=20
```

### Breaking the database on purpose

```text
db stopped:  /health -> {"status":"ok"}                                      HTTP 200
db stopped:  /ready  -> {"status":"not_ready","checks":{"database":false}}  HTTP 503
db started:  /ready  -> {"status":"ready","checks":{"database":true}}       HTTP 200
```

The load balancer should stop routing to an unready API, but the process is alive and recovers when Postgres returns, so restarting the app is unnecessary.

### Tests and coverage

Earlier recorded test results:

```text
uv run poe test              -> 18 passed
uv run poe test-integration  -> 7 passed
uv run poe cov               -> 18 passed, 7 skipped; TOTAL 84%
with TEST_DATABASE_URL set   -> 25 passed; TOTAL 95%
```

The latest verified test run:

```text
uv run pytest -rs

27 passed in 13.08s
```

The integration tests ran against a dedicated local PostgreSQL 17 Docker container on port 5433. The integration fixture created and dropped a temporary test database.

The untested request-failure logging path is not covered by the current tests.

---

## D05 · CI/CD, Render deployment and rollback

### Production deployment

- Production URL: https://hardenhelp.onrender.com
- API documentation: https://hardenhelp.onrender.com/docs
- Health endpoint: https://hardenhelp.onrender.com/health
- Readiness endpoint: https://hardenhelp.onrender.com/ready
- Hosting: Render
- Database: Neon PostgreSQL
- Container registry: GitHub Container Registry (GHCR)

### CI pipeline

GitHub Actions runs CI for pull requests and pushes to `main`.

The pipeline includes:
- Linting and formatting checks.
- Tests and coverage checks.
- Docker image build.
- Image publishing to GHCR after successful CI on `main`.

### CD pipeline

The CD workflow runs after successful CI on `main`.

Deployment process:

1. Check out the requested commit.
2. Install project dependencies.
3. Run production database migrations for automatic deployments.
4. Trigger the Render deployment using the matching GHCR image.
5. Run production smoke tests.

The smoke test checks:
- `/health`
- `/ready`
- `/v1/documents?limit=1`
- The deployed Git commit SHA.

### Health and readiness checks

The `/health` endpoint supports GET and HEAD requests.

The `/ready` endpoint checks database availability.

- `/health` returns HTTP 200 when the application is running.
- `/ready` returns HTTP 200 when the database is available.
- `/ready` returns HTTP 503 when the database is unavailable.

### Uptime monitoring

- UptimeRobot monitors `https://hardenhelp.onrender.com/health`.
- Monitoring interval: 5 minutes.
- The monitor was verified as UP after adding HEAD support to the health endpoint.

### Rollback drill

Previous stable commit:

`3152a2675d457c01e0fb3d433abfe58594d4c3b9`

Rollback was performed using the manual CD workflow dispatch with the selected commit SHA.

The production health endpoint reported the rollback version, and all smoke tests passed.

After the rollback test, the application was deployed forward again to:

`aa36240651d264908fd9228a50bb4783debf5635`

The latest production smoke test passed:

```text
PASS: deployed version - aa36240651d264908fd9228a50bb4783debf5635
PASS: /health - HTTP 200
PASS: /ready - HTTP 200
PASS: /v1/documents?limit=1 - HTTP 200

All smoke tests passed!
```

### Main branch protection

- Main branch protection ruleset: `protect-main`.
- Pull requests are used to merge changes into `main`.
- CI checks must pass before merging.

### Deployment observations

- Production deployment and smoke tests were verified.
- The rollback and subsequent roll-forward were both verified.
- Cold-start latency and first-request latency were not measured.


## D06 · Collecting the corpus

- Start target: Ubuntu 22.04 STIG (all rules) + matching ComplianceAsCode rules
- Collected today: ___ files, ___ pages, ___ MB (from DATASET.md)
- Doors used: URL list / Git repository / sitemap / by hand (keep the ones I used)

### Licence check

| Source | Licence or terms, in my words | May I show full text in answers? |
|---|---|---|
| | | |

### robots.txt

- Site: ________ . Its robots.txt says (2 lines): ________
- Was anything blocked for my bot? What did I do about it?

### Kill and resume

- Run 1: I pressed Ctrl+C after ___ files
- Run 2: downloaded=___ skipped=___
- Run 3: downloaded=0 skipped=___

### Capacity (from docs/CAPACITY.md)

- Tokens per page, measured: ___
- Full corpus: ___ M tokens, ___ chunks, embedding about Rs ___, vectors ___ MB
- The number that surprised me most, and why (2 lines):

### One thing that went wrong today, and how I fixed it



---

## D06 · Source fetching

### Downloader

Implemented the source-fetching workflow in `scripts/fetch.py`, using the ingestion fetch module.

The command-line options include:

- `--csv`: source manifest path (defaults to `data/sources.csv`).
- `--source`: optionally fetch only a selected source.
- `--delay`: delay between requests to the same host (default: 1 second).
- `--concurrency`: concurrent request limit (default: up to 4).
- `--attempts`: retry limit (default: 4).

The script reads the source manifest, calls the fetch workflow, and reports per-source results and a final summary. The downloader is designed to limit request concurrency and avoid sending requests to the same host without the configured delay.

### Verification notes

The downloaded files are recorded in the corpus manifest for the parsing stage. No fetch count, timing benchmark, or retry-failure measurement is recorded here; those values should only be added after capturing an actual run.

---

## D07 · File parsing and page storage

### Corpus parsing

The downloaded corpus contained 5 files:

- 1 Ubuntu 22.04 STIG YAML file
- 3 individual YAML rule files
- 1 VAR file

All 5 files were successfully parsed and stored in PostgreSQL.

Latest parsing output:

```text
Loaded 5 downloaded record(s).

PARSED: 32161c2f381f_stig_ubuntu2204.yml (document_id=21, pages=189, parser=plain)
PARSED: 700e6db64957_rule.yml (document_id=22, pages=1, parser=plain)
PARSED: f2742d7e57d5_sysctl_kernel_kptr_restrict_value.var (document_id=23, pages=1, parser=plain)
PARSED: d673964e617b_rule.yml (document_id=24, pages=1, parser=plain)
PARSED: 9ba340158085_rule.yml (document_id=25, pages=2, parser=plain)

Parsed: 5
Failed: 0
Total: 5
```

Total pages stored: 194.

### Database verification

Verified document titles and page counts in Neon PostgreSQL.

| Document | Pages |
|---|---:|
| Ubuntu 22.04 STIG | 189 |
| Limit Password Reuse | 1 |
| Kernel Pointer Restriction Variable | 1 |
| Account Expiration Rule | 1 |
| Enable auditd Service | 2 |

Inspected stored page text and confirmed that YAML descriptions, rationale, severity, identifiers, references, and template expressions were preserved.

The STIG document had 188 pages with detected Markdown heading paths. Individual YAML rule files had no detected Markdown headings because their structure uses YAML fields rather than Markdown heading syntax.

### Failures

```text
Parsed files: 5
Failed files: 0
```

No failed files required retrying. The failure table contained no records.

### Parser comparison

Updated `scripts/compare_parsers.py` to compare suitable external parsers with the HardenHelp parser:

- PDF: PyMuPDF and pypdf.
- HTML: Trafilatura and plain HTML tag stripping.
- Markdown, reStructuredText, YAML, text and VAR files: HardenHelp parser output for inspection.

The script selects up to 10 candidate files (largest first), supports explicitly supplied file paths, and appends its results to `NOTES.md` without replacing existing notes.

**Corpus run**

- 10 files were selected from the downloaded corpus.
- The corpus contained 9 YAML files and 1 VAR file; it did not contain PDF or HTML files.
- The HardenHelp parser successfully produced output for all 10 selected files.
- Because the corpus had no PDF or HTML samples, the external PDF and HTML comparisons were checked separately with temporary test files.

**PDF and HTML fixture checks**

| Fixture | HardenHelp | External comparison |
|---|---|---|
| PDF | 1 page, 74 characters | PyMuPDF: 1 page, 75 characters; pypdf: 1 page, 74 characters |
| HTML | 1 page, 74 characters | Trafilatura: 74 characters; plain tag stripping: 91 characters |

These fixture checks confirm that the comparison paths execute. They are not measurements of the downloaded corpus.

**Limitations**

- The corpus run records successful parsing/output, not parsing speed, memory use or semantic accuracy.
- The PDF and HTML comparisons use small temporary fixtures, not representative production documents.
- No performance conclusion should be drawn from these checks.

### Tests

Latest recorded Day 7 parser and storage test run:

```text
uv run pytest tests/unit/test_parse.py tests/integration/test_parse_store.py -v

24 passed, 1 warning
```

The warning was an optional PySocks dependency warning; the tests passed.

### Observations

- YAML rule titles are extracted without parsing Jinja template syntax.
- The STIG document's Markdown headings are detected and assigned to page heading paths.
- Individual YAML rule files retain their original structured content.
- No parsing failures were recorded for this corpus.

## D08 · LLM gateway

- Primary: gemini-3.8-flash (Gemini) · fallback: openai/gpt-oss-20b (Groq)
- First question on my laptop: first words after ___ s, total ___ s, tokens in ___ / out ___, cost Rs ___
- Same question on my live URL (second, awake request): first words after ___ s. Day 1 target: under 1.5 s

### Tokens: English against Tamil

| Message | tokens in |
|---|---|
| "Hi" (baseline: mostly my system prompt) | |
| The English sentence | |
| The same sentence in Tamil | |

- The Tamil message needs about ___ times the tokens of the English one.

### What the model does without my documents

- Question 6 ("Is our production server compliant right now?"): did it admit it can't know? Its exact words:
- A detail it got wrong or invented (question → what it said → what is true):
- The off-topic question: did it decline in one sentence?

### Fallback and circuit breaker

- With the primary broken: provider ________ , fallback ____ , first words after ___ s
- The question at which "llm call gemini … error" stopped appearing in the log: number ___

### The bill

- /v1/usage today: calls ___ , errors ___ , fallbacks ___ , cost Rs ___
- Average per answered question: Rs ___ (my Day 1 target: under Rs 0.50)

### One thing that went wrong today, and how I fixed it


## Day 7 Parser Comparison

| File | HardenHelp parser | Comparison parser |
|---|---|---|


## Day 7 Parser Comparison

| File | HardenHelp parser | Comparison parser |
|---|---|---|
| 32161c2f381f_stig_ubuntu2204.yml | SUCCESS: 189 pages, 43,097 chars; preview: '---\npolicy: Canonical Ubuntu 22.04 LTS Security Technical Implementation Guide (STIG)\ntitle: Canonical Ubuntu 22.04 LTS Security Technical Implementat' | Single parser; manual output inspection |
| cc680acad6d2_rule.yml | SUCCESS: 4 pages, 9,958 chars; preview: 'documentation_complete: true\n\ntitle: \'Modify the System Login Banner\'\n\ndescription: |-\n{{% if product == "rhcos4" %}}\nTo configure the system login ba' | Single parser; manual output inspection |
| 9ba340158085_rule.yml | SUCCESS: 2 pages, 3,790 chars; preview: "documentation_complete: true\n\ntitle: 'Enable auditd Service'\n\ndescription: |-\nThe <tt>auditd</tt> service is an essential userspace component of\nthe L" | Single parser; manual output inspection |
| a5a80f497a95_rule.yml | SUCCESS: 2 pages, 3,644 chars; preview: "documentation_complete: true\n\ntitle: 'Ensure auditd Collects File Deletion Events by User'\n\ndescription: |-\nAt a minimum the audit system should colle" | Single parser; manual output inspection |
| d673964e617b_rule.yml | SUCCESS: 1 pages, 2,722 chars; preview: "documentation_complete: true\n\ntitle: 'Set Account Expiration Following Inactivity in password-auth'\n\ndescription: |-\nVerify the account identifiers (i" | Single parser; manual output inspection |
| 700e6db64957_rule.yml | SUCCESS: 1 pages, 2,243 chars; preview: "documentation_complete: true\n\ntitle: 'Limit Password Reuse'\n\ndescription: |-\nDo not allow users to reuse recent passwords. This can be\naccomplished by" | Single parser; manual output inspection |
| 6d9ce8481eb4_rule.yml | SUCCESS: 1 pages, 1,710 chars; preview: 'documentation_complete: true\n\ntitle: \'Disable Avahi Server Software\'\n\ndescription: |-\n{{{ describe_service_disable(service="avahi-daemon") }}}\n\nration' | Single parser; manual output inspection |
| 38e24efc4f21_rule.yml | SUCCESS: 1 pages, 1,606 chars; preview: 'documentation_complete: true\n\ntitle: Verify pam_unix module is activated\n\ndescription: |-\n<tt>pam_unix</tt> is the standard Unix authentication module' | Single parser; manual output inspection |
| 2d489e1253dc_rule.yml | SUCCESS: 1 pages, 642 chars; preview: "documentation_complete: true\n\ntitle: 'Use HTTPS for Repositories in /etc/apt/sources.list'\n\ndescription: |-\nActive APT repository entries in <tt>/etc/" | Single parser; manual output inspection |
| f2742d7e57d5_sysctl_kernel_kptr_restrict_value.var | SUCCESS: 1 pages, 206 chars; preview: "documentation_complete: true\n\ntitle: kernel.kptr_restrict\n\ndescription: 'Configure exposition of kernel pointer addresses '\n\ntype: number\n\noperator: e" | Single parser; manual output inspection |


<!-- parsers:start -->

## Day 7 Parser Comparison

| File | HardenHelp parser | Comparison parser |
|---|---|---|
| sample.pdf | SUCCESS: 1 pages, 74 chars; preview: 'Security Guide\nKeep your Ubuntu system updated.\nUse strong authentication.' | PyMuPDF: SUCCESS: 1 pages, 75 chars; pypdf: SUCCESS: 1 pages, 74 chars |
| sample.html | SUCCESS: 1 pages, 74 chars; preview: 'Security Guide\nKeep your Ubuntu system updated.\nUse strong authentication.' | Trafilatura: SUCCESS: 74 chars; tag stripping: SUCCESS: 91 chars |

<!-- parsers:end -->


### D08 · LLM gateway

- Primary: gemini-3.8-flash (Gemini) · fallback: openai/gpt-oss-20b (Groq)
- First question on my laptop: first words after ___ s, total ___ s, tokens in ___ / out ___, cost Rs ___
- Same question on my live URL (second, awake request): first words after ___ s. Day 1 target: under 1.5 s

### Tokens: English against Tamil

| Message | tokens in |
|---|---|
| "Hi" (baseline: mostly my system prompt) | |
| The English sentence | |
| The same sentence in Tamil | |

- The Tamil message needs about ___ times the tokens of the English one.

### What the model does without my documents

- Question 6 ("Is our production server compliant right now?"): did it admit it can't know? Its exact words:
- A detail it got wrong or invented (question → what it said → what is true):
- The off-topic question: did it decline in one sentence?

### Fallback and circuit breaker

- With the primary broken: provider ________ , fallback ____ , first words after ___ s
- The question at which "llm call gemini … error" stopped appearing in the log: number ___

### The bill

- /v1/usage today: calls ___ , errors ___ , fallbacks ___ , cost Rs ___
- Average per answered question: Rs ___ (my Day 1 target: under Rs 0.50)

### One thing that went wrong today, and how I fixed it


### D09 · Prompts and structured output

- My best router prompt: classify_v__ with ___ / 20
- What I changed in v4, and what happened to the score:
- The question my best version still gets wrong (line, wanted, got), and why I think so
- A label in my test set that I changed after seeing the results (or "none"):
- Input tokens per question: v1 ___ , best version ___ . Is the extra accuracy worth it?

### My contract (DocMeta)

- Fields I kept from my project card:
- Fields I deleted, and why they make no sense per document:
- The field I tightened, and how:

### Extraction run

- Prompt version: extract_v__ · documents: ___ ok, ___ repaired, ___ failed (of ___ parsed)
- Not finished? Why, and how many are left:
- Most common failure reason, and what I did about it:
- A record that was valid but wrong (document, field, what it said, what is true):
- Cost at list price: Rs ___ in total, Rs ___ per document

### One thing that went wrong today, and how I fixed it
### D09 · Prompts and structured output

<!-- prompts:start -->

#### Prompt comparison

- My best router prompt: classify_v1, classify_v2, classify_v3 and classify_v4 tied at 20 / 20 (100%) in the cached evaluation.
- What I changed in v4, and what happened to the score: v4 was added and evaluated against the same 20-question test set. All four versions scored 20 / 20, so v4 did not demonstrate an accuracy improvement.
- The question my best version still gets wrong: None in the cached evaluation; all 20 questions were classified correctly.
- A label in my test set that I changed after seeing the results: none.
- Input tokens per question: v1 not recorded; best version not recorded. The token comparison was not captured.
- Evaluation details: 80 cached responses across four versions. The final comparison run made 0 new model calls. These results are cached evaluation results, not a fresh live-model comparison.

| Prompt | Correct | Missed | Invalid | Accuracy |
|---|---:|---:|---:|---:|
| classify_v1 | 20 | 0 | 0 | 100% |
| classify_v2 | 20 | 0 | 0 | 100% |
| classify_v3 | 20 | 0 | 0 | 100% |
| classify_v4 | 20 | 0 | 0 | 100% |

<!-- prompts:end -->

#### My contract (DocMeta)

- Project-specific fields in DocMeta: stig_id, rule_id, cci, ssg_rule, severity and os.
- check and fix are not fields in the current DocMeta contract.
- Common fields: doc_kind, year, language, summary and topics.
- The field I tightened: doc_kind uses a Literal with an allowed set of document kinds. Year is also bounded between 1950 and 2027. Topics are converted to lowercase and duplicates are removed.
- Each project-specific field is a list because one document can cover multiple rules or identifiers.

#### Extraction run

- Earlier run: 14 documents were extracted (1 trial and 13 in the subsequent run). That run stopped after a Gemini ReadTimeout on document 144.
- Latest verified run: 5 documents (IDs 150 to 154) were extracted successfully through the Groq fallback; Gemini was the primary provider and Groq was the fallback.
- Latest run result: 5 extracted, 0 repaired, 0 invalid and 0 failed. The corpus contained 499 documents, with 1 quarantined, 113 extracted in total and 385 pending after this run.
- Latest run token usage: 7,202 input tokens and 745 output tokens. Reported cost: Rs 0.064910.
- Important: this latest extraction run happened before the subsequent prompt and CCI-validator edits. It does not validate those newer changes.
- A record that was valid but wrong: not yet established through manual comparison against source documents.
- The five-document manual verification requirement and 50-document minimum have not yet been met.

#### One thing that went wrong today, and how I fixed it

The earlier extraction run stopped because Gemini returned a ReadTimeout. Successful records were preserved. The later five-document run completed successfully through the Groq fallback.

As of the latest verified run, 385 documents remained pending. The 50-document minimum and the five-document manual verification requirement have not yet been met.


### D10 - Queue and worker

- First run: 10 documents queued, finished in 2479.7 s.
  Done 10, skipped 0, failed 0.
- Pace: approximately 248 s per document
  (INGEST_RPM = 12, INGEST_CONCURRENCY = 2).

### Dead-letter list

| Stage (parse / extract / download / gave up) | Items | What I did |
|---|---:|---|
| Extract dead-letter | 11 | Recorded in the ingestion report for review |
| Gave up after 3 tries | 5 | Recorded in the ingestion report for review |
| Parser gave up | 13 | Recorded separately in the parser report |

The queue report recorded 16 dead-letter items. The 13 parser give-ups are a separate parser metric.

### Kill test — worker interruption and restart

- Queued 20 documents in job `f02bd68b27ec4522bbe9e205ecdb8bf0`.
- Killed the worker while 8 were done, 10 queued, and 2 running.
- Restarted the worker; Redis retained pending jobs. Startup reported 0 unfinished database items re-enqueued.
- Processing continued after restart and the job finished in 292.9 seconds.
- Final result: 20 done, 0 skipped, 0 failed.
- Database verification: 20 total items and 20 distinct document hashes (no duplicates).
- Attempts: 20 items completed; attempts ranged from 1 to 2.
- Result: worker interruption/restart test passed. Database startup re-enqueue recovery was not independently demonstrated.
### Live ingestion

- HardenHelp on Render: 0 of 5 documents newly processed, 5 skipped, 0 failed.
- Job completed in 2.8 seconds and processed 5 pages.
- A request without the admin token gets status 401.
- Production health: OK. Readiness: ready (database check passed).


## Day 7 Parser Comparison

| File | HardenHelp parser | Comparison parser |
|---|---|---|
| U_CAN_Ubuntu_22-04_LTS_STIG_V1_Release_Memo.pdf | SUCCESS: 1 pages, 1,495 chars; preview: 'DEFENSE INFORMATION SYSTEMS AGENCY\nP. O. BOX 549\nFORT MEADE, MARYLAND 20755-0549\nUNCLASSIFIED\nMEMORANDUM FOR DISTRIBUTION\nSUBJECT: Canonical Ubuntu 22' | PyMuPDF: SUCCESS: 1 pages, 1,523 chars; pypdf: SUCCESS: 1 pages, 1,405 chars |
| U_CAN_Ubuntu_22-04_LTS_V2R10_Overview.pdf | SUCCESS: 8 pages, 12,326 chars; preview: '### UNCLASSIFIED\n### UNCLASSIFIED\n## CANONICAL UBUNTU 22.04 LTS\n## SECURITY TECHNICAL IMPLEMENTATION GUIDE\n## (STIG) OVERVIEW\n## Version 2, Release 10' | PyMuPDF: SUCCESS: 8 pages, 11,199 chars; pypdf: SUCCESS: 8 pages, 11,151 chars |
| U_CAN_Ubuntu_22-04_LTS_V2R10_Revision_History.pdf | SUCCESS: 6 pages, 10,161 chars; preview: '### UNCLASSIFIED\n### UNCLASSIFIED\n## CANONICAL UBUNTU 22.04 LTS STIG\n## REVISION HISTORY\n## Version 2, Release 10\n## 30 September 2026\n## Developed by' | PyMuPDF: SUCCESS: 6 pages, 8,205 chars; pypdf: SUCCESS: 6 pages, 8,165 chars |
| U_Readme_SRG_and_STIG.pdf | SUCCESS: 2 pages, 1,523 chars; preview: '### UNCLASSIFIED\nii\n### UNCLASSIFIED\n## SRG and STIG Readme\n## Version 3, Release 6\n## 10 June 2026\n## Developed by DISA for the DoW ### UNCLASSIFIED\n' | PyMuPDF: SUCCESS: 2 pages, 1,477 chars; pypdf: SUCCESS: 2 pages, 1,465 chars |
| sysctl-kernel-kptr-restrict-value-f2742d7e.html | SUCCESS: 1 pages, 2,814 chars; preview: 'Skip to content\nNavigation Menu\nSign in\nProducts\nPlatform\nGitHub\nRepository hosting, code review, and collaboration\nCopilot\nAI coding agent for tasks,' | Trafilatura: SUCCESS: 2,798 chars; tag stripping: SUCCESS: 35,343 chars |
| stig-ubuntu2204-3e8c23a5.html | SUCCESS: 12 pages, 35,384 chars; preview: '# Definition of Canonical Ubuntu 22.04 LTS Security Technical Implementation Guide (STIG) for ubuntu2204\n\nbased on https://www.cyber.mil/stigs/downloa' | Trafilatura: SUCCESS: 37,411 chars; tag stripping: SUCCESS: 56,779 chars |
| archive-verification-c03084a9.html | SUCCESS: 4 pages, 9,032 chars; preview: '# Ubuntu archive integrity verification\n\nPackages in the Ubuntu Archive are distributed over a variety of protocols and from third-party mirrors. The ' | Trafilatura: SUCCESS: 8,830 chars; tag stripping: SUCCESS: 12,159 chars |
| scap-components-32bc3113.html | SUCCESS: 3 pages, 6,528 chars; preview: 'SCAP standard family comprises of multiple component standard. The components are designed to work together the common goal. For each component the st' | Trafilatura: SUCCESS: 6,503 chars; tag stripping: SUCCESS: 20,680 chars |
| 6889-5eab7294.html | FAILED: empty | Trafilatura: SUCCESS: 0 chars; tag stripping: SUCCESS: 1,431 chars |
| 6889-5eab7294.html | FAILED: empty | Trafilatura: SUCCESS: 0 chars; tag stripping: SUCCESS: 1,431 chars |


### D11 · My decision

Manual spot checks: 5 per strategy, seed 3. These are qualitative checks of whether each chunk makes sense on its own.

| # | Strategy | Chunk ID | Document / page | Tokens | Makes sense alone? | Finding |
|---|---|---:|---|---:|---|---|
| 1 | fixed | 3608 | rule-700e6db6 / 19 | 399 | No | GitHub HTML/SVG navigation noise |
| 2 | fixed | 3987 | Record Events that Modify the System's Discretionary Access Controls - lchown / 1 | 389 | Partly | Useful metadata, but starts mid-description and has no heading |
| 3 | fixed | 4260 | Record Unsuccessful Access Attempts to Files - truncate / 2 | 102 | Partly | Fix/template content without the full rule context |
| 4 | fixed | 4617 | Record Events that Modify the System's Network Environment - /etc/NetworkManager/ / 1 | 243 | Yes | Coherent rule with rationale, check and template |
| 5 | fixed | 4716 | shared / 1 | 79 | Partly | Useful configuration fragment, limited explanation |
| 6 | structure | 479 | Ubuntu 22.04 STIG / 2 | 49 | Partly | Correct rule heading, but no description |
| 7 | structure | 1249 | rule-700e6db6 / 10 | 399 | No | GitHub navigation HTML noise |
| 8 | structure | 1767 | shared / 1 | 319 | Partly | Useful requirement, check and fix; fix content is cut off |
| 9 | structure | 2243 | Ensure auditd Collects Information on Kernel Module Loading and Unloading - finit_module / 1 | 60 | Partly | Relevant rule/template metadata, but incomplete context |
| 10 | structure | 2370 | shared / 1 | 100 | Yes | Coherent audit configuration fragment with platform context |

- The Ubuntu SSH root-login question was not specifically tested against either strategy. A targeted retrieval comparison is still needed.
- I would provisionally choose **fixed-size chunking** as the initial default.
- Evidence: fixed produced 0 over-limit chunks and 3 tiny chunks, compared with 92 over-limit and 16 tiny chunks for structure-aware chunking.
- Structure-aware chunking remains useful because it preserves parent context and produced 63 list chunks. Keep it available for further retrieval evaluation.
- Chunk size: 400 tokens. This is the configured limit and fixed-size chunks stayed within it. Review this choice later using retrieval results, not chunk statistics alone.

### One thing that went wrong today, and how I fixed it

Both strategies include source HTML/navigation noise from `rule-700e6db6`. The spot checks exposed that chunking alone does not remove unwanted source content. This exposed a source-cleaning issue. No fix was implemented today; it remains future work.
## D11 · Chunking: two strategies

<!-- chunks:start -->
| | fixed | structure |
|---|---|---|
| Documents | 473 | 473 |
| Chunks | 1,261 | 1,602 |
| Parents (bigger context) | 0 | 379 |
| Tokens in all chunks | 413,597 | 367,502 |
| Smallest | 6 | 1 |
| 10% are below | 148 | 44 |
| Median | 393 | 247 |
| 90% are below | 399 | 399 |
| Largest | 400 | 489 |
| Tiny (under 20 tokens) | 3 | 16 |
| Over the limit | 0 | 92 |
| Exact duplicates | 109 | 178 |
| Document with most chunks | rule-700e6db6 (13%) | Canonical Ubuntu 22.04 LTS Security Tech (11%) |
| of kind `list` | 0 | 63 |
| of kind `text` | 1,261 | 1,539 |

Chunk limit: 400 tokens. Histogram (tokens: chunks):

```
fixed
       0-49                                4
      50-99 #                              37
    100-199 ######                         177
    200-299 #####                          145
    300-399 ############################## 849
    400-599 ##                             49
    600-999                                0
      1000+                                0
structure
       0-49 #############                  237
      50-99 ###############                280
    100-199 ############                   224
    200-299 #########                      174
    300-399 ############################## 550
    400-599 #######                        137
    600-999                                0
      1000+                                0
```
<!-- chunks:end -->

## D12 · Embedding retrieval evaluation

<!-- embeddings:start -->
| Model @ size | Hit@5 | MRR | Vectors | MB | ms per question | Best score: answerable (median) | unanswerable (max) |
|---|---|---|---|---|---|---|---|
| local:BAAI/bge-base-en-v1.5 @ 768 | 50% | 0.36 | 1,602 | 4.9 | 228 | 0.76 | 0.66 |
| local:BAAI/bge-large-en-v1.5 @ 1024 | 75% | 0.41 | 1,602 | 6.6 | 577 | 0.77 | 0.66 |

Rank of the first right chunk for every question (- = not in the top 20):

| # | Question | local:BAAI/bge-base-en-v1.5 @ 768 | local:BAAI/bge-large-en-v1.5 @ 1024 |
|---|---|---|---|
| 1 | What does the Ubuntu 22.04 STIG require for SSH root login? | 7 | 5 |
| 2 | What does the SSG rule for minimum password length check? | 1 | 1 |
| 3 | Our OpenSCAP scan of an Ubuntu 22.04 server failed 12 rules, including | - | 4 |
| 4 | Compare the Ubuntu 22.04 and RHEL 9 STIG rules for audit logging. | 11 | 7 |
| 5 | What does the kernel.kptr_restrict sysctl setting protect? | 1 | 1 |
| 6 | How can a retired user account be disabled after password inactivity? | 3 | 3 |
| 7 | How do administrators verify that the audit daemon is enabled? | - | - |
| 8 | What exact fix enables AppArmor in the GRUB configuration? | 3 | 3 |
<!-- embeddings:end -->

### Embedding run evidence

- Corpus evaluated: **1,602 chunks across 473 files**.
- BGE-large completion run: **576 previously missing chunks embedded**; final cache contained **1,602 vectors**.
- Final combined comparison rerun:
  - BGE-base (768 dimensions): **0 chunks embedded**.
  - BGE-large (1,024 dimensions): **0 chunks embedded**.
  - Both models reused their cached vectors; each had 1,602 vectors.
- Both models were evaluated against the same 8-question retrieval set.
- Combined-run latency: BGE-base **228 ms/question**; BGE-large **577 ms/question**.
- Answerable best-score median: 0.76 (base), 0.77 (large).
- Unanswerable maximum score: 0.66 for both.
- The earlier 67% BGE-base result is superseded by this comparable combined evaluation.

### Model decision

- BGE-base: Hit@5 **50%**, MRR **0.36**, storage **4.9 MB**.
- BGE-large: Hit@5 **75%**, MRR **0.41**, storage **6.6 MB**.
- BGE-large improved Hit@5 by **25 percentage points** and MRR by **0.05** on this evaluation set.
- BGE-large is the better retrieval result in this comparison, but it has higher storage and latency.
- Provisional choice: **BGE-large**, if the retrieval improvement justifies the additional resource cost. Validate with a larger question set before treating this as a final production decision.
### One thing that went wrong today, and how I fixed it

The production worker initially failed to import the versioned prompt helper `latest`. I restored the versioned prompt-loading functions, verified the test suite locally, merged the fix, and redeployed. Production then reported the expected application version and database readiness:
- `/health`: status `ok`, version `c7093a1f491b9936706f9aa893ee96f32ca310f5`.
- `/ready`: status `ready`, database check `true`.
