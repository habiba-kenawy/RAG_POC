# RAG advisor POC: progress log

## 22 December 2026

### Goal and scope

- Agreed to build a learning POC that answers questions about European open-data maturity documents in the Microsoft Foundry playground.
- Chose a flow using Blob Storage, an Azure Container Apps ingestion job, Azure AI Search and a Foundry agent. Answers must include verifiable PDF page citations.
- Deferred SharePoint integration, persistent memory, user sign-in, private networking and a separate application. This is not a production-ready governed advisor.
- Agreed to start with one PDF before expanding to all 13, subject to the capacity of the free Search service.

### Azure resources and budget

- Identified an existing Foundry project in UAE North.
- Found that the subscription's free Search quota was already in use. The owner granted access to the existing shared service, `advisor-search-lab-01`, in Central US, and approved creating a separate index.
- Confirmed that the service had one of three index slots in use. No POC index was created.
- Agreed to use the existing `stsharepointragpoc01` storage account in Sweden Central and its `raw-documents` container.
- Agreed that model processing may occur outside the UAE. The resulting data locations are Sweden for source PDFs, Central US for the Search index, and potentially other locations for model processing.
- Set a monthly resource-group budget of $50 with alerts at $25, $40 and $50. Alerts do not stop spending and do not cover the Search service in the owner's resource group.
- Reported approximately $49.99 of credit remaining and 22 days left at that time.

### Evaluation

- Created a draft workbook with 20 questions based on the EU documents, including three questions designed to test when the advisor should say it lacks evidence.
- Used the original reference workbook for question structure only; its answers are not an answer key for the EU documents.

## 23 December 2026

### Pilot document and evaluation

- Uploaded and verified `2025_odm_methodology.pdf` in the existing Blob container.
- Reviewed two rows of the draft evaluation workbook. A fuller review is deferred, so the questions remain draft.

### Azure setup

- The subscription owner registered the `Microsoft.App` resource provider, enabling Container Apps setup.
- Checked for existing Container Apps environments; none were visible in the subscription.
- Deployed `gpt-4.1-mini` and `text-embedding-3-small` in the existing Foundry project using Global Standard. Both deployments report success.
- Used the Azure pricing calculator for an illustrative chat workload of 1 million input tokens and 200,000 output tokens per month. The displayed estimate was $0.72 per month; actual usage and costs may differ.
- The calculator displayed **“Pricing is not available for your selection in this region”** for the embedding model. Its price remains to be confirmed; this message alone does not establish that the deployed model is unavailable.
- Clarified that UAE North is the Foundry resource's region, while Global Standard model requests can be processed in other Azure regions. General availability and deployment geography are different concepts.
- Created a Foundry connection to the shared Search service using project managed identity. The portal reported that it could not assign the required `Search Index Data Contributor` role, so the connection is not yet verified.
- Confirmed that the owner assigned the Search contributor roles to the user's account; the Foundry project managed identity still needs separately approved access.
- With the user's approval, assigned `Search Index Data Contributor` on the shared Search service to the project managed identity. The assignment is visible, but the connection has not yet been tested end to end. This service-level role permits data changes across the shared service's indexes.
- Added a document register as the starting point for ingestion. The planned job will read the hosted register and process registered PDFs found in Blob; missing PDFs must be reported.
- Agreed to test actual group-ID filters with simulated users. This demonstrates retrieval filtering but is not real document security because user group membership is not verified.
- Agreed fictional test scopes for two specialist documents; the rest are shared. Three dedicated Entra test groups are needed, but none have been created yet.
- Tried to check the hosted workbook through Microsoft Graph. The current CLI directory reported that it lacks a SharePoint license; access from the workbook's own directory remains to be verified.
- Paused before editing the register because the local file may sync to the hosted copy; the user has not yet confirmed whether to edit it in place or create a separate draft.

## 24 December 2026

- Created a separate local register draft outside the synced project folder; the original and hosted register were not modified.
- The user created three test groups and supplied their object IDs, which were added to the draft. Azure CLI verified the group names, IDs and security-group status in the POC subscription directory.
- The draft assigns 11 shared documents and two fictional specialist scopes. Retrieval tests remain unrun; simulated group filters do not verify user membership or provide real authorization.
- The user confirmed that the hosted register opens in their browser. This does not establish programmatic access for the ingestion job.
- **SharePoint limitation:** The attempted Microsoft Graph access from the POC directory failed because that directory reported no SharePoint license. Browser access through the work account succeeds, but unattended access from the job remains unproven and may need organizational approval. The user chose to explore storing the register in Azure Blob Storage instead; this would not demonstrate SharePoint integration.
- After the user confirmed the draft may be stored in the POC Azure account, uploaded it to `stsharepointragpoc01`, container `raw-documents`, blob `register/EU_Document_Register_DRAFT.xlsx`. Downloaded and verified that it matches the local draft. The ingestion job and its managed-identity access have not yet been set up.
- Agreed to use the Blob-hosted register for the pilot and defer SharePoint integration.
- Tested local text extraction for the pilot PDF: all 18 physical pages produced text, and three sample evidence phrases were found on the expected pages. This does not yet verify table extraction or generated citations.
- The user approved `2025_odm_methodology.pdf` for the pilot. Updated and verified the local and Blob register drafts: the pilot is included and the other 12 documents remain pending.
- Selected Azure Container Registry for the job image and reviewed its estimated cost before creation.
- Prepared local ingestion code and a Dockerfile. Ten local tests passed, including preserving a sample PDF page reference, reporting a missing approved file, and avoiding stale-chunk deletion after a failed upload. A separate check parsed the actual register. Azure connectivity, the container image, the Search index, hybrid retrieval and citations have not yet been tested end to end.
- The user created Basic Azure Container Registry `ragpochatest` in UAE North, resource group `rg-ai-training-user2`. Azure reports the deployment succeeded and the registry admin account is disabled. The registry incurs charges while it exists; no image has been built yet.
- The user's `az acr build` upload failed with a certificate-chain error. A temporary Azure CLI process using `truststore.inject_into_ssl()` passed a read-only Blob request, but the build retry returned `TasksOperationsNotAllowed`; the original upload's TLS issue has not been conclusively resolved. No image was built.

### Learning

- Reviewed the ingestion pipeline: the register selects approved PDFs, page-aware extraction produces text chunks, the embedding model creates vectors, and Search stores the vectors alongside text and source metadata.
- Learned that fixed-size chunking with overlap is a starting point, not a proven optimum; retrieval quality and page citations must be evaluated using reviewed questions and evidence.
- Distinguished the container image (packaged code), Container Registry (image storage), and the Container Apps job (runs the image).
- Explored a pipeline-style design, single responsibility and dependency injection, including how simulated clients allow local tests without changing Azure data.
- Clarified that simulated group-ID filters do not verify membership or provide production authorization.

## 25 December 2026

- The ingestion image `pilot-v2` was built and pushed to `ragpochatest` outside ACR Tasks. The user reports that it targets Linux AMD64 and runs as non-root UID 10001; the registry digest `sha256:45299f586a89474ba8312b31a75d72e2d29c3117aaa89f257280e8bdc34e30bf` was verified. The image has not yet been run in Container Apps.
- Pulled the Dockerfile and build-context updates from the repository. The user chose the `pilot-v2` tag for the pilot after discussing digest pinning; check the tag against the verified digest before running.
- With the user's confirmation of owner approval, the user enabled a system-assigned identity on the shared Search service and granted it `Cognitive Services OpenAI User` on the Foundry resource. Both settings were verified; vectorizer connectivity remains untested.
- The user created the separate `eu-rag-poc-index` on the shared Free Search service. Verified its fields, 1536-dimensional HNSW vector profile and keyless vectorizer configuration using `text-embedding-3-small`; actual vectorizer calls and retrieval remain untested. The index is not yet populated.
- Configured a manual Consumption job and submitted deployment of `rag-poc-env` and `rag-poc-ingestion` in UAE North. At the last check, the deployment was Running, the environment was Waiting, and the job was not yet visible; completion is unverified. No ingestion run has been started.
- The environment is configured for Azure Monitor. Configure diagnostic routing to the existing Log Analytics workspace and verify the job's identity, image-pull role, runtime permissions and environment variables before starting the job.

### Learning

- Explored Search index attributes: retrievable returns evidence, searchable supports matching, and filterable restricts results. Vector fields aid similarity search, while passage text supplies evidence.
- Distinguished embeddings for indexed PDF chunks from the query-time vectorizer, which embeds the user's question using the same model.
- Compared manual and scheduled jobs: manual execution enables a controlled first test, while the current job re-embeds all approved PDFs on each run and does not detect changes.
- Distinguished an image tag from a digest: a tag can be moved to another image, while a digest identifies a specific image.

## 28 December 2026

### Pilot ingestion and validation

- Deployed the manual `rag-poc-ingestion` Container Apps job from the verified `pilot-v2` image, configured managed-identity access to Blob Storage, the embedding model and Search, and connected logs to the existing Log Analytics workspace.
- The first execution failed without a definitive error in the available logs. Updated the embedding endpoint to the supported Azure OpenAI URL, then ran the job successfully. The original failure cause was not confirmed.
- Confirmed that `eu-rag-poc-index` contained 39 chunks. In Azure AI Search's Search Explorer JSON view, found the voluntary self-assessment questionnaire passage and compared it with physical page 5 of `2025_odm_methodology.pdf`. The passage matched, `page` was `5`, `source_url` ended in `#page=5`, and the chunk contained test group metadata. This verified one passage, not the whole PDF or group filtering.

### Foundry agent and citation blocker

- Created `eu-rag-advisor` in the Foundry portal using `gpt-4.1-mini`. Added the existing index through **Tools > Azure AI Search**, not as a separate Knowledge entry. The inspected agent version used `query_type: simple` (keyword search); hybrid retrieval has not been demonstrated.
- Initial Playground calls failed with `tool_user_error`. Checked the traces and managed-identity permissions, then verified the `Search Index Data Contributor` and `Search Service Contributor` assignments. A later retry returned the expected answer about the voluntary self-assessment questionnaire, but its built-in citation opened the Search service instead of the PDF.
- Checked the indexed `source_url` again in Search Explorer. Opening it directly returned `PublicAccessNotPermitted`; downloading the same PDF through the Azure portal succeeded. Blob public access remains disabled and must stay disabled.
- Could not find a citation field-mapping control in the Foundry portal for this setup. The proposed next step is to register the existing index as a Foundry project index asset, map URL to `source_url`, title to `title`, and content to `content`, then point the Search tool at that asset. The mapping was not applied. Drafted a summary for the tech lead covering the failed citation, the checks already done, and the separate private PDF access requirement.

### Learning

- A successful ingestion run, a verified Search result, a correct Playground answer, and a working citation are separate checks. In this pilot the first three passed for one test case, but the citation did not.
- The direct Azure AI Search tool retrieves from the existing index without a separate Foundry IQ knowledge base. Linking the index does not prove hybrid retrieval; check the configured query type.
- A correct URL in Search does not mean Foundry uses it in the citation. The project index asset's field mapping tells the Search tool which existing fields to use without re-ingesting the PDF.
- A citation URL identifies a document and page; it does not authorize access. An authorized portal download can verify the evidence without making the Blob public. Opening private PDFs from citation clicks would need a separate authenticated access path.

## 30 December 2026

### Full-corpus ingestion

- The user approved the remaining 12 documents for the POC. Uploaded those PDFs to the existing `raw-documents` Blob container and updated only the Blob-hosted draft register to mark all 13 documents `Approved for pilot` and `Include`. The original local register was left unchanged.
- Verified that the register has 13 approved rows, no pending rows, and the intended three simulated group assignments: 11 shared documents, one fictional Entity A specialist document (`KB-005`), and one fictional Entity B specialist document (`KB-012`).
- Checked the manual Container Apps job configuration: managed identity, existing verified image digest, and the intended register, embedding deployment, Search service and index settings were present.
- Started execution `rag-poc-ingestion-cybbtu8`; it succeeded. The job reported 1,551 chunks indexed and zero stale chunks removed.
- Verified the Search index contains all 1,551 chunks for 13 document IDs. Every chunk has a physical page value and a `source_url` fragment matching that page. Direct Search retrieved the known voluntary self-assessment questionnaire evidence on PDF page 5.
- Tested each simulated Search group filter against the hosted register. The shared group returned the expected 11 documents; each specialist group returned only its expected document. This tests Search filtering only, not verified identity or authorization.
- Measured `eu-rag-poc-index` at 22,161,698 bytes of storage and 10,099,328 bytes of vector index usage, below the Free index limit of 50 MiB. No paid Search tier was selected. Embedding spend was not separately measured.
- The two factsheets each had one page with no extractable text (pages 140 and 148); `pypdf` also warned about malformed PDF objects in one report. No OCR was used.

### Remaining end-to-end checks

- The Foundry Playground citation still points to the Search service instead of a PDF. The user chose to proceed with ingestion and refine citations later; Blob public access remains disabled.
- The last inspected Foundry Search tool used `query_type: simple`. Hybrid retrieval, Foundry-side group filtering, answer grounding, abstention, follow-up questions, clickable citations and the full draft evaluation set remain to be verified.
- The evaluation workbook remains a draft; only two questions were reviewed. Do not treat the current direct Search checks as a complete answer-quality evaluation.

## Overall progress

- **Working pilot:** All 13 approved PDFs are indexed into 1,551 chunks. Index page metadata, one known page-specific evidence passage, and all three simulated Search group filters were verified.
- **Current refinement:** Foundry's built-in citation still points to the Search service instead of a PDF, and the inspected query type is `simple`. Continue with Foundry retrieval and answer validation; do not make Blob data public.
- **Still to prove:** Hybrid retrieval in Foundry, correct citation rendering, end-user answer grounding and abstention, follow-up behavior, and evaluation across reviewed questions. The workbook remains a draft.
- **Cost controls:** Budget alerts are configured, but they do not stop charges. Confirm embedding and infrastructure costs before creating further resources.
