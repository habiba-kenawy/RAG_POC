# Learning note: PDF chunks and missing chart data

Date: 30 December 2026

## What we built first

The POC uses a Blob-hosted register to select approved PDFs. A manual Azure
Container Apps job reads those files, extracts their text with `pypdf`, creates
embeddings, and stores chunks and their metadata in Azure AI Search. A Foundry
agent can search the index to help answer questions.

The current extraction and chunking process is:

1. Extract text separately for each physical PDF page and normalize whitespace.
2. Split the extracted text into slices of up to 1,600 characters, with 200
   characters of overlap. Slices never cross a page boundary.
3. Prefix each chunk with its filename and page; attach a document ID, page,
   source URL and simulated group IDs.
4. Generate an embedding for each chunk and upload the text, embedding and
   metadata to the dedicated Search index.

This is **page-aware, fixed-length chunking**, not structural or layout-aware
chunking. It does not identify a chart, table, column or heading and preserve
its visual structure. An embedding represents the text that was extracted; it
cannot recover information that was omitted before embedding.

## Progress and obstacles

- The job successfully indexed all 13 approved PDFs into 1,551 chunks. The
  Search index stored physical page numbers and page-fragment source URLs.
- One earlier test retrieved a methodology passage from page 5 and compared it
  with the source PDF.
- The Foundry Playground answered a pilot question, but its built-in citation
  opened the Search service instead of the PDF. That remains unresolved; the
  private Blob container must not be made public.
- The three simulated group filters were checked directly in Search. These are
  filtering demonstrations, not verified user identity or authorization.
- Two factsheet pages had no extractable text, and a report produced PDF
  parser warnings. Extraction quality has not been verified for every page.

The project log has more details: [POC progress](../POC_Progress.md).

## Tests: charts in the 2024 factsheets

The user inspected indexed Search results and compared them with the original
pages from [2024_odm_factsheets.pdf](../data_EU/data_EU/2024_odm_factsheets.pdf).
The result `content` fields contained some surrounding text and headings, but
the chart scores shown below did not appear in those returned chunks.
The user confirmed that all seven selected values are missing; only some chart
axis labels and other surrounding text were captured, not the complete charts.

### Belgium: physical PDF page 7

![Belgium page 7 screenshot](belgium-page-7.png)

- Indexed document: `KB-001`; inspected chunk ID:
  `c1119ff606e65bf741769101a1f31d94f003754e4b45ed579955ad571141265d`.
- Extracted text included key questions and their Yes/No answers, plus chart
  headings such as `2024 quality maturity scores of Belgium`.
- The screenshot shows the overall **quality dimension score of 75.4%** and
  **impact dimension score of 59.5%**. Neither appears in the returned chunk.

### Bulgaria: physical PDF page 9

![Bulgaria page 9 screenshot](bulgaria-page-9.png)

- Indexed document: `KB-001`; inspected chunk ID:
  `d14842d48388a8fd58e69beb812731109350b6428b7910ccde020a57247796fd`.
- Extracted text included the assessment methodology and dimension
  descriptions, but not the maturity score values shown in the chart.
- The screenshot shows **overall 61.4%**, **policy 75.8%**, **portal 55.2%**,
  **quality 51.6%**, and **impact 62.9%**. None appears in the returned chunk.

These are observations about the two returned chunks, not a claim that the
figures cannot be found elsewhere in the full corpus. Chart data may be drawn
as graphics or represented in a form that text extraction does not recover.
OCR or a visual model can also miss or misassociate values; checking the
labels, values and units against the page is essential.

## Small comparison: current extraction vs. visual reading

**Goal:** Compare the current chunks with a manually verified transcription of
seven clearly labeled chart values. This small manual reference is a test
baseline, not a claim that manual transcription scales to the full corpus.

1. Open the two screenshots above alongside the corresponding Search result
   `content` fields. Confirm each value and label in the table yourself.
2. For each row, mark whether the current chunk contains the **correct label
   and value together**. A value from another country, metric, year or page is
   not a match. Record incorrect values separately from missing ones.
3. Create a plain-text manual transcription of the seven facts, including the
   PDF filename, physical page, country, year, metric and percentage.
4. Check the manual transcription against the screenshots. Count correct,
   incorrect and missing facts for each approach. Record the time taken.
5. If an authoritative machine-readable source for these scores is available,
   compare it as another approach. Alternatively, test a visual extraction
   service on only these two pages after confirming data-processing location,
   estimated cost and approval.

| PDF page | Country | Metric | Reference score | Current chunk | Alternative |
| --- | --- | --- | --- | --- | --- |
| 7 | Belgium | Quality dimension | 75.4% | Missing | To test |
| 7 | Belgium | Impact dimension | 59.5% | Missing | To test |
| 9 | Bulgaria | Overall maturity | 61.4% | Missing | To test |
| 9 | Bulgaria | Policy dimension | 75.8% | Missing | To test |
| 9 | Bulgaria | Portal dimension | 55.2% | Missing | To test |
| 9 | Bulgaria | Quality dimension | 51.6% | Missing | To test |
| 9 | Bulgaria | Impact dimension | 62.9% | Missing | To test |

For these seven selected facts, the baseline chunks show **0 correct, 0
incorrect and 7 missing**, as confirmed by the user. This is a narrow test and
does not measure overall page coverage, chart-trend accuracy or the accuracy of
other chunks.

### Local text-extraction comparison

We also tested `pypdf`'s `plain` and `layout` text-extraction modes locally on
the same two physical pages. We checked whether the seven reference number
strings appeared anywhere in the extracted page text:

| Page | Plain extracted characters | Layout extracted characters | Selected score numbers found |
| --- | ---: | ---: | --- |
| 7, Belgium | 685 | 1,624 | 0 of 2 in either mode |
| 9, Bulgaria | 1,325 | 2,354 | 0 of 5 in either mode |

The layout mode returned more characters, but none of the seven scores. Its
output includes layout whitespace, so character counts do not measure useful
information or accuracy. This number-string check did not test chart labels,
other values or visual extraction, and did not modify the index.

### Next: vision model comparison

The user chose to compare a vision-capable model against the screenshots.
Test one page per request using the existing `gpt-4.1-mini` Global Standard
deployment, if image upload is available. Check current pricing and estimated
usage first; Global Standard processing can occur outside the resource region.
Ask the model for only values explicitly printed on the image, without giving
it the reference answers, and mark unclear entries as unreadable. Compare each
response against the table above.

#### Belgium page 7: user-provided vision output

The user supplied the following output after the proposed image test. Compared
with the screenshot, all nine score values and all nine displayed change
values and directions match. This includes both selected Belgium reference
scores: **2 of 2 correct**, versus **0 of 2** in the inspected text chunk.

| Dimension | Score (%) | Displayed change YoY |
| --- | ---: | --- |
| Quality dimension (overall) | 75.4 | Up 5.2 |
| Metadata currency and completeness | 67.9 | Up 21.7 |
| Monitoring and measures | 84.4 | Down 4.4 |
| DCAT-AP compliance | 81.8 | Down 6.5 |
| Deployment quality and linked data | 66.7 | Up 13.9 |
| Impact dimension (overall) | 59.5 | Up 6.1 |
| Strategic awareness | 42.9 | Down 10.1 |
| Measuring reuse | 66.7 | Down 6.1 |
| Created impact | 64.1 | Up 17.2 |

This is one successful example, not a general accuracy measurement. The test
used a screenshot, not a whole PDF ingestion pipeline; no model output has
been indexed.

#### Bulgaria page 9: user-provided vision output

The user supplied the following output for the second screenshot. All five
score values and all five displayed change values and directions match the
screenshot. All **5 of 5** selected Bulgaria scores were correct, versus
**0 of 5** in the inspected text chunk.

| Dimension | Score (%) | Displayed change YoY |
| --- | ---: | --- |
| Overall maturity | 61.4 | Down 12.7 |
| Policy dimension | 75.8 | Down 7.3 |
| Portal dimension | 55.2 | Down 27.4 |
| Quality dimension | 51.6 | Down 11.3 |
| Impact dimension | 62.9 | Down 4.6 |

Across the two screenshots, the vision outputs recovered **7 of 7** selected
reference scores, compared with **0 of 7** in the inspected chunks. The model
also returned seven additional Belgium scores and the displayed changes for
all 14 returned rows, which match the screenshots.

This is a small, manually checked sample and does not establish accuracy on
other pages, all chart elements or the Bulgaria historical trend chart. The
test used screenshots rather than the ingestion pipeline; no model output has
been indexed. Comparison with an authoritative structured source is still
pending. Model deployment details, token usage and cost for these requests
have not been independently verified.

**Safety:** Keep the experiment local or in an approved service. Do not
re-ingest or modify the live index during this comparison. If a method works,
agree on costs, page provenance and the update strategy before changing the
ingestion job or index.
