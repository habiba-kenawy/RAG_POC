import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from azure.core.exceptions import ResourceNotFoundError
from openpyxl import Workbook

import ingest


GROUP = "11111111-1111-4111-8111-111111111111"
HEADERS = [
    "ID",
    "Document Name / Proposed Artifact",
    "Authorized Roles / Groups",
    "Source Container",
    "Source Document Path",
    "Status",
    "RAG Inclusion",
]


def register_bytes(rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Document Register"
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


PILOT = ["KB-004", "pilot.pdf", GROUP, "raw-documents", "pilot.pdf", "Approved for pilot", "Include"]
PENDING = ["KB-005", "pending.pdf", "", "raw-documents", "pending.pdf", "Proposed", "Pending review"]


class RegisterTests(unittest.TestCase):
    def test_selects_approved_and_reports_pending(self):
        documents, pending = ingest.read_register(register_bytes([PILOT, PENDING]))
        self.assertEqual(pending, ["KB-005"])
        self.assertEqual(documents, [ingest.Document("KB-004", "pilot.pdf", "raw-documents", "pilot.pdf", (GROUP,))])

    def test_rejects_bad_group_and_inconsistent_approval(self):
        bad_group = PILOT.copy()
        bad_group[2] = "shared (placeholder)"
        with self.assertRaisesRegex(ValueError, "Invalid test group ID"):
            ingest.read_register(register_bytes([bad_group]))
        bad_status = PILOT.copy()
        bad_status[5] = "Proposed"
        with self.assertRaisesRegex(ValueError, "Unexpected approval state"):
            ingest.read_register(register_bytes([bad_status]))

    def test_rejects_duplicate_ids_even_when_one_is_pending(self):
        duplicate = PENDING.copy()
        duplicate[0] = PILOT[0]
        with self.assertRaisesRegex(ValueError, "Duplicate document ID"):
            ingest.read_register(register_bytes([PILOT, duplicate]))


class ExtractionTests(unittest.TestCase):
    def test_real_pilot_preserves_page_and_evidence(self):
        path = Path(__file__).resolve().parent.parent / "data_EU" / "data_EU" / "2025_odm_methodology.pdf"
        document = ingest.Document("KB-004", path.name, "raw-documents", path.name, (GROUP,))
        chunks = ingest.extract_chunks(document, path.read_bytes(), "https://example.blob.core.windows.net/raw-documents/pilot.pdf")
        page_five = [chunk for chunk in chunks if chunk["page"] == 5]
        self.assertTrue(any("voluntary self-assessment questionnaire" in chunk["content"] for chunk in page_five))
        self.assertTrue(all(chunk["source_url"].endswith("#page=5") for chunk in page_five))
        self.assertEqual(len(chunks), len({chunk["id"] for chunk in chunks}))

    def test_rejects_pdf_with_no_extractable_text(self):
        document = ingest.Document("KB-004", "blank.pdf", "raw", "blank.pdf", (GROUP,))
        page = SimpleNamespace(extract_text=lambda: "")
        with patch.object(ingest, "PdfReader", return_value=SimpleNamespace(pages=[page])):
            with self.assertRaisesRegex(ValueError, "No text could be extracted"):
                ingest.extract_chunks(document, b"pdf", "https://example.test/blank.pdf")


class FakeBlob:
    def __init__(self, data, name):
        self.data = data
        self.url = f"https://example.blob.core.windows.net/raw-documents/{name}"

    def download_blob(self):
        if self.data is None:
            raise ResourceNotFoundError(message="Not found")
        return SimpleNamespace(readall=lambda: self.data)


class FakeBlobs:
    def __init__(self, register, pdf):
        self.register = register
        self.pdf = pdf

    def get_blob_client(self, container, blob):
        return FakeBlob(self.register if blob == "register.xlsx" else self.pdf, blob)


class FakeEmbeddings:
    def create(self, model, input):
        return SimpleNamespace(data=[SimpleNamespace(index=i, embedding=[0.0] * 1536) for i in range(len(input))])


class FakeSearch:
    def __init__(self):
        self.uploaded = []
        self.deleted = []

    def search(self, **kwargs):
        return [{"id": "stale"}]

    def upload_documents(self, documents):
        self.uploaded.extend(documents)
        return [SimpleNamespace(succeeded=True) for _ in documents]

    def delete_documents(self, documents):
        self.deleted.extend(documents)
        return [SimpleNamespace(succeeded=True) for _ in documents]


class PipelineTests(unittest.TestCase):
    def test_missing_approved_blob_fails_before_indexing(self):
        search = FakeSearch()
        with self.assertRaisesRegex(FileNotFoundError, "pilot.pdf"):
            ingest.run(FakeBlobs(register_bytes([PILOT, PENDING]), None), FakeEmbeddings(), search, "raw", "register.xlsx", "model")
        self.assertEqual(search.uploaded, [])
        self.assertEqual(search.deleted, [])

    def test_uploads_approved_chunks_then_removes_stale_chunks(self):
        path = Path(__file__).resolve().parent.parent / "data_EU" / "data_EU" / "2025_odm_methodology.pdf"
        search = FakeSearch()
        ingest.run(FakeBlobs(register_bytes([PILOT, PENDING]), path.read_bytes()), FakeEmbeddings(), search, "raw", "register.xlsx", "model")
        self.assertTrue(search.uploaded)
        self.assertTrue(all(chunk["document_id"] == "KB-004" for chunk in search.uploaded))
        self.assertTrue(all(chunk["allowed_group_ids"] == [GROUP] for chunk in search.uploaded))
        self.assertEqual(search.deleted, [{"id": "stale"}])

    def test_failed_upload_does_not_remove_stale_chunks(self):
        path = Path(__file__).resolve().parent.parent / "data_EU" / "data_EU" / "2025_odm_methodology.pdf"
        search = FakeSearch()
        search.upload_documents = lambda documents: [
            SimpleNamespace(succeeded=False, key=doc["id"], error_message="failed") for doc in documents
        ]
        with self.assertRaisesRegex(RuntimeError, "Search upload failed"):
            ingest.run(FakeBlobs(register_bytes([PILOT]), path.read_bytes()), FakeEmbeddings(), search, "raw", "register.xlsx", "model")
        self.assertEqual(search.deleted, [])

    def test_rejects_endpoint_with_query_credentials(self):
        with self.assertRaisesRegex(ValueError, "without credentials"):
            ingest.validate_url("AZURE_STORAGE_ACCOUNT_URL", "https://example.blob.core.windows.net/?sig=secret", (".blob.core.windows.net",))

    def test_incomplete_upload_result_fails(self):
        with self.assertRaisesRegex(RuntimeError, "incomplete result"):
            ingest.require_success([], "upload", 1)


if __name__ == "__main__":
    unittest.main()
