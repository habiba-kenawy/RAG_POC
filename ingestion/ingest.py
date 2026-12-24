"""Ingest approved register entries into a dedicated Azure AI Search index."""

import hashlib
import logging
import os
from dataclasses import dataclass
from io import BytesIO
from urllib.parse import urlsplit
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from openai import OpenAI
from openpyxl import load_workbook
from pypdf import PdfReader

LOGGER = logging.getLogger("ingestion")
SOURCE_ID = "eu-rag-poc"
CHUNK_SIZE = 1600
CHUNK_OVERLAP = 200
EMBEDDING_BATCH_SIZE = 16
INDEX_BATCH_SIZE = 100


@dataclass(frozen=True)
class Document:
    document_id: str
    name: str
    container: str
    path: str
    groups: tuple[str, ...]


def read_register(data: bytes) -> tuple[list[Document], list[str]]:
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        sheet = workbook["Document Register"]
        rows = sheet.iter_rows(values_only=True)
        headers = next(rows)
        columns = {name: index for index, name in enumerate(headers) if name}
        required = (
            "ID",
            "Document Name / Proposed Artifact",
            "Authorized Roles / Groups",
            "Source Container",
            "Source Document Path",
            "Status",
            "RAG Inclusion",
        )
        missing = [name for name in required if name not in columns]
        if missing:
            raise ValueError(f"Register is missing columns: {', '.join(missing)}")

        documents = []
        seen_ids = set()
        pending = []
        for row_number, row in enumerate(rows, start=2):
            def value(name: str) -> str:
                item = row[columns[name]]
                return str(item).strip() if item is not None else ""

            document_id = value("ID")
            if not document_id:
                if any(cell is not None and str(cell).strip() for cell in row):
                    raise ValueError(f"Register row {row_number} has no document ID")
                continue
            if document_id in seen_ids:
                raise ValueError(f"Duplicate document ID: {document_id}")
            seen_ids.add(document_id)
            status, inclusion = value("Status"), value("RAG Inclusion")
            if status == "Proposed" and inclusion == "Pending review":
                pending.append(document_id)
                continue
            if status != "Approved for pilot" or inclusion != "Include":
                raise ValueError(f"Unexpected approval state on row {row_number}")
            name = value("Document Name / Proposed Artifact")
            container = value("Source Container")
            path = value("Source Document Path")
            if not name or not container or not path or not path.lower().endswith(".pdf"):
                raise ValueError(f"Invalid PDF source on row {row_number}")
            group_values = value("Authorized Roles / Groups").split(";")
            try:
                groups = tuple(str(UUID(group.strip())) for group in group_values if group.strip())
            except ValueError as exc:
                raise ValueError(f"Invalid test group ID on row {row_number}") from exc
            if not groups:
                raise ValueError(f"Missing test group ID on row {row_number}")
            documents.append(Document(document_id, name, container, path, groups))
        if not documents:
            raise ValueError("The register has no approved, included documents")
        return documents, pending
    finally:
        workbook.close()


def extract_chunks(document: Document, data: bytes, blob_url: str) -> list[dict]:
    reader = PdfReader(BytesIO(data))
    chunks = []
    empty_pages = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = " ".join((page.extract_text() or "").split())
        if not text:
            empty_pages.append(page_number)
            continue
        start = 0
        while start < len(text):
            content = text[start : start + CHUNK_SIZE]
            key = f"{SOURCE_ID}\0{document.document_id}\0{page_number}\0{start}"
            chunks.append(
                {
                    "id": hashlib.sha256(key.encode("utf-8")).hexdigest(),
                    "source_id": SOURCE_ID,
                    "document_id": document.document_id,
                    "title": document.name,
                    "source_url": f"{blob_url}#page={page_number}",
                    "page": page_number,
                    "content": f"{document.name}, PDF page {page_number}\n{content}",
                    "allowed_group_ids": list(document.groups),
                }
            )
            if start + CHUNK_SIZE >= len(text):
                break
            start += CHUNK_SIZE - CHUNK_OVERLAP
    if empty_pages:
        LOGGER.warning("%s: no extractable text on PDF pages %s", document.name, empty_pages)
    if not chunks:
        raise ValueError(f"No text could be extracted from {document.name}")
    return chunks


def batches(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def require_success(results, operation: str, expected_count: int) -> None:
    if len(results) != expected_count:
        raise RuntimeError(f"Search {operation} returned an incomplete result")
    failures = [result for result in results if not result.succeeded]
    if failures:
        details = "; ".join(f"{result.key}: {result.error_message}" for result in failures)
        raise RuntimeError(f"Search {operation} failed: {details}")


def run(blob_service, embeddings, search, register_container: str, register_blob: str, model: str) -> None:
    register = blob_service.get_blob_client(container=register_container, blob=register_blob)
    documents, pending = read_register(register.download_blob().readall())
    LOGGER.info("Register: %d approved documents, %d pending", len(documents), len(pending))
    if pending:
        LOGGER.info("Pending document IDs: %s", ", ".join(pending))

    source_data = []
    missing = []
    for document in documents:
        blob = blob_service.get_blob_client(container=document.container, blob=document.path)
        try:
            data = blob.download_blob().readall()
        except ResourceNotFoundError:
            missing.append(f"{document.container}/{document.path}")
            continue
        source_data.append((document, data, blob.url))
    if missing:
        raise FileNotFoundError(f"Approved PDFs missing from Blob: {', '.join(missing)}")

    chunks = []
    for document, data, blob_url in source_data:
        document_chunks = extract_chunks(document, data, blob_url)
        LOGGER.info("%s: %d chunks", document.name, len(document_chunks))
        chunks.extend(document_chunks)

    for batch in batches(chunks, EMBEDDING_BATCH_SIZE):
        response = embeddings.create(model=model, input=[chunk["content"] for chunk in batch])
        vectors = {item.index: item.embedding for item in response.data}
        if set(vectors) != set(range(len(batch))):
            raise RuntimeError("Embedding response did not contain one vector per chunk")
        for index, chunk in enumerate(batch):
            if len(vectors[index]) != 1536:
                raise ValueError("Embedding dimension must be 1536 for this index")
            chunk["content_vector"] = vectors[index]

    existing = {
        item["id"]
        for item in search.search(
            search_text="*", filter=f"source_id eq '{SOURCE_ID}'", select=["id"]
        )
    }
    new_ids = {chunk["id"] for chunk in chunks}
    for batch in batches(chunks, INDEX_BATCH_SIZE):
        require_success(search.upload_documents(documents=batch), "upload", len(batch))
    stale = [{"id": key} for key in sorted(existing - new_ids)]
    for batch in batches(stale, INDEX_BATCH_SIZE):
        require_success(search.delete_documents(documents=batch), "deletion", len(batch))
    LOGGER.info("Indexed %d chunks; removed %d stale chunks", len(chunks), len(stale))


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Missing environment variable: {name}")
    return value


def validate_url(name: str, value: str, suffixes: tuple[str, ...]) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not any(parsed.hostname.endswith(suffix) for suffix in suffixes)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"{name} must be an HTTPS Azure endpoint without credentials or a query")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    LOGGER.setLevel(logging.INFO)
    storage_url = required_env("AZURE_STORAGE_ACCOUNT_URL")
    register_container = required_env("REGISTER_CONTAINER")
    register_blob = required_env("REGISTER_BLOB")
    openai_base_url = required_env("AZURE_OPENAI_BASE_URL")
    model = required_env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
    search_endpoint = required_env("AZURE_SEARCH_ENDPOINT")
    index_name = required_env("AZURE_SEARCH_INDEX")
    validate_url("AZURE_STORAGE_ACCOUNT_URL", storage_url, (".blob.core.windows.net",))
    validate_url("AZURE_OPENAI_BASE_URL", openai_base_url, (".openai.azure.com", ".services.ai.azure.com"))
    validate_url("AZURE_SEARCH_ENDPOINT", search_endpoint, (".search.windows.net",))
    if urlsplit(storage_url).path not in ("", "/") or urlsplit(search_endpoint).path not in ("", "/"):
        raise ValueError("Storage and Search endpoints must not contain a path")
    if urlsplit(openai_base_url).path != "/openai/v1/":
        raise ValueError("AZURE_OPENAI_BASE_URL must end in /openai/v1/")
    credential = DefaultAzureCredential()
    try:
        blob_service = BlobServiceClient(account_url=storage_url, credential=credential)
        token_provider = get_bearer_token_provider(credential, "https://ai.azure.com/.default")
        openai = OpenAI(base_url=openai_base_url, api_key=token_provider)
        search = SearchClient(endpoint=search_endpoint, index_name=index_name, credential=credential)
        try:
            run(blob_service, openai.embeddings, search, register_container, register_blob, model)
        finally:
            search.close()
            openai.close()
            blob_service.close()
    finally:
        credential.close()


if __name__ == "__main__":
    main()
