from typing import Annotated

from fastapi import Depends

from app.repositories.chunks import ChunkRepository
from app.repositories.documents import DocumentRepository
from app.services.documents.delete import DeleteDocumentService
from app.services.documents.ingest import IngestDocumentService
from app.services.documents.list import ListDocumentsService


def get_ingest_document_service() -> IngestDocumentService:
    return IngestDocumentService(documents=DocumentRepository(), chunks=ChunkRepository())


def get_list_documents_service() -> ListDocumentsService:
    return ListDocumentsService(documents=DocumentRepository())


def get_delete_document_service() -> DeleteDocumentService:
    return DeleteDocumentService(documents=DocumentRepository())


IngestDocumentServiceDep = Annotated[IngestDocumentService, Depends(get_ingest_document_service)]
ListDocumentsServiceDep = Annotated[ListDocumentsService, Depends(get_list_documents_service)]
DeleteDocumentServiceDep = Annotated[DeleteDocumentService, Depends(get_delete_document_service)]
