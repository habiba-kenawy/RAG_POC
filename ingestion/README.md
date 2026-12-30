# Pilot ingestion job

This job reads the Blob-hosted register and ingests only rows marked
`Approved for pilot` and `Include`. It reports pending rows and fails if an
approved PDF is missing. Text is split within physical PDF pages, embedded,
and written to a dedicated Azure AI Search index with page and simulated
group metadata.

The group IDs are test data, not verified user authorization. An accessible
Blob URL and page fragment are recorded for citations, but whether Foundry
renders an accurate, usable page citation still needs end-to-end testing.
Pages with no extractable text are reported; tables and extraction quality
need separate review.

## Before running

No Azure resources are created by this code. Provisioning, role assignments,
model usage, and costs require separate approval. The job needs:

- Read access to the register and approved PDFs in Blob Storage.
- Permission to use the existing embedding model deployment.
- Read and write access to a **dedicated** Search index. The index must have
  the following retrievable fields: `id` (key), `source_id` (filterable),
  `document_id`, `title`, `source_url`, `page` (Edm.Int32), `content`
  (searchable), `allowed_group_ids` (filterable collection of strings), and
  `content_vector` (searchable vector of 1536 single-precision values).
  Its vector-search configuration and query vectorizer must be configured
  separately and verified for the Foundry hybrid-query path.

Use managed identity and appropriately scoped roles rather than keys. The
current POC index is `eu-rag-poc-index` on the existing Free Search service.
The Container Apps job's managed identity successfully ingested the approved
corpus. The index's vectorizer configuration is present, but live vectorizer
calls and the Foundry hybrid-query path have not yet been verified.

## Verified POC state

As of 30 December 2026, the hosted register selects all 13 approved PDFs and
the manual job has indexed 1,551 chunks. The latest index statistics were
22,161,698 bytes of storage and 10,099,328 bytes of vector index usage, below
the Free index limit of 50 MiB. Check the live statistics before future runs;
do not switch to a paid tier without explicit approval.

Direct Search checks confirmed page metadata and page-fragment URLs for every
chunk, retrieved one known page-5 evidence passage, and verified the expected
document sets for the three simulated group filters. Those filters do not
verify user identity or provide real authorization. Foundry citation rendering,
hybrid retrieval, and answer quality remain to be tested.

Configure these environment variables (no secrets):

| Variable | Purpose |
| --- | --- |
| `AZURE_STORAGE_ACCOUNT_URL` | HTTPS Blob account endpoint |
| `REGISTER_CONTAINER` | Container containing the register |
| `REGISTER_BLOB` | Blob path of the register workbook |
| `AZURE_OPENAI_BASE_URL` | Azure OpenAI v1 endpoint ending in `/openai/v1/` |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Embedding deployment name |
| `AZURE_SEARCH_ENDPOINT` | HTTPS Search service endpoint |
| `AZURE_SEARCH_INDEX` | Dedicated POC index name |

After all approved PDFs and embeddings have been prepared, the job uploads
chunks and removes obsolete chunks with its `source_id`. Do not run multiple
executions concurrently. A failed upload can leave partial changes, but
obsolete chunks are not deleted after an upload failure; inspect the error
and rerun. Each execution re-embeds the current approved corpus; it is not an
incremental change detector. The job must not be used as a production
authorization mechanism.

## Local checks

Install the requirements in an isolated Python environment and run:

```powershell
python -m unittest discover -s ingestion -p 'test_*.py'
```

The tests use the local pilot PDF and simulated Azure clients; they don't call
Azure or prove connectivity, permissions, embedding quality, or citations.
