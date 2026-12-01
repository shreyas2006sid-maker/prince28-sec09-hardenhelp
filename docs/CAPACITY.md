# Capacity and Scalability

## 1. Purpose

This report estimates corpus capacity using the current downloaded files. It distinguishes measured local data from projections.

Report generated: 2026-11-25 06:18 UTC

## 2. Measured Current Corpus

| Metric | Measured value |
|---|---:|
| Downloaded source files | 10 |
| Successfully parsed files | 10 |
| Parser-generated pages | 203 |
| Heading path entries | 188 |
| Extracted tables | 0 |
| Extracted characters | 69,618 |
| Raw source size | 83,198 bytes |
| Extracted UTF-8 text size | 69,618 bytes |
| Estimated tokens | 17,404 |

Token estimate = extracted characters / 4. This is a planning estimate, not an exact tokenizer result.

## 3. Full Target Projection

The requested planning target is **4,000 files/rules**. This is a projection, not a claim that the target has been collected.

- Average estimated tokens per downloaded file: 1,740.4
- Projected tokens at the full target: 6,961,600
- Approximate 500-token chunks at the full target: 13,924

The projection assumes the average size of the current corpus remains representative. The actual full corpus may be substantially different.

## 4. Embedding Cost

No embedding provider or model is configured, so an actual embedding cost cannot currently be calculated.

- Current estimated input: 17,404 tokens.
- Full-target estimated input: 6,961,600 tokens.
- Cost formula: (input tokens / 1,000,000) × provider price per million tokens.
- Convert the provider's price to INR using the applicable exchange rate when estimating rupee cost.

**Question: Is embedding cost a problem?** It cannot be determined until a provider and model price are selected. The full-target token estimate above is the input needed for that calculation.

## 5. PostgreSQL Storage

The extracted text alone occupies 69,618 UTF-8 bytes locally. This is not a measurement of PostgreSQL storage.

Database storage also includes row, index, JSONB, and database overhead. Vector storage cannot be estimated reliably until the embedding dimensions and storage format are selected.

**Question: Do vectors and text fit in free PostgreSQL?** Check the actual database provider dashboard for its current storage limit and current usage. Compare those values with a database-side measurement after loading the full corpus. Do not treat local text bytes as total database size.

## 6. Least Certain Estimate

The least certain number is the full-target token projection because it assumes the current files represent all future rules and documents.

A better measurement is to collect a representative sample across all target operating systems and file types, count tokens using the selected embedding model's tokenizer, and then project by source category.

## 7. What Changes at 10x Corpus Size?

- At 10x the current corpus, the rough estimate is 174,040 tokens and 349 chunks of 500 tokens each.
- Re-measure database storage, indexing, ingestion time, query latency, and embedding cost; do not assume they scale linearly.

## 8. Current Limitations

- No embedding provider or model is configured.
- Token count is estimated rather than measured with a model tokenizer.
- PostgreSQL storage usage and provider quota have not been measured here.
- Vector dimensions and vector storage overhead are not yet known.
- The full target corpus has not been collected.
- Production load and query performance have not been benchmarked.

<!-- generated:start -->
## Measured on my start corpus (2026-11-26 05:13 UTC)

| What | Value |
|---|---|
| Files | 4,349 |
| Size on disk | 12.7 MB |
| Pages (PDF pages + 1 per 3,000 characters of text/HTML) | 2,656 |
| Characters of text | 7,937,799 |
| Estimated tokens (characters / 4) | 1,984,450 |
| Tokens per page | 747 |
| PDFs with almost no text (scanned? OCR is Day 7) | 0 |
| Files not measured (zip, xlsx, unreadable) | 3 |

## Estimate for the full corpus (target: 4,000 files)

| What | How | Value |
|---|---|---|
| Scale factor | target / measured | x 0.9 |
| Tokens | measured tokens x scale | 1.83 M |
| Raw files | measured MB x scale | 12 MB |
| Chunks | tokens / 400 x 1.15 overlap | 5,247 |
| Embedding cost, one time | tokens x 1.15 x $0.15 per 1M | $0.31 = Rs 30 |
| Vector storage | chunks x 768 numbers x 4 bytes | 16 MB |
| Text in Postgres | characters x scale x 1.2 | 9 MB |

Assumptions: 4 characters per token, 400-token chunks, 768-dimension embeddings at $0.15 per 1M tokens, Rs 95 per US dollar.
<!-- generated:end -->

## Vectors (Day 12)

<!-- vectors:start -->
Measured today: 1,602 chunks from 473 files = 3.4 chunks per file, 367,502 tokens.

| | Today | Full target (4,000 files) |
|---|---|---|
| Chunks | 1,602 | 13,548 |
| Vectors at 768 numbers | 4.9 MB | 41.6 MB |
| The same at 3072 numbers | 19.7 MB | 166.5 MB |
| The same at 256 numbers | 1.6 MB | 13.9 MB |
| Embedding everything once, list price | Rs 4.69 | Rs 39.62 |

Rule: memory = chunks x numbers per vector x 4 bytes. Allow the same again for the index.
For 1,000,000 chunks at 768 numbers: 3.1 GB of vectors.
<!-- vectors:end -->
