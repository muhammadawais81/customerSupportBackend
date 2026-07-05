from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from typing import List
from sqlalchemy.orm import Session
from ...db.session import get_db
from ...models import User, UserRole
from ...core.security import get_current_user
from ...services import DocumentService
from ...schemas import (
    DocumentResponse,
    StandardResponse,
    DocumentUploadResponseData
)

router = APIRouter(prefix="/api/admin/documents", tags=["admin-documents"])

def get_document_service(db: Session = Depends(get_db)) -> DocumentService:
    return DocumentService(db)

def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admin users can access this endpoint"
        )
    return current_user

@router.post("/upload", response_model=StandardResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_admin_user),
    document_service: DocumentService = Depends(get_document_service)
):
    try:
        documents = await document_service.upload_documents(files, current_user.company_id)
        response_data = [
            DocumentUploadResponseData(
                id=doc.id,
                filename=doc.original_filename,
                status=doc.status
            )
            for doc in documents
        ]
        return StandardResponse(
            success=True,
            message="Documents uploaded successfully",
            data={"documents": response_data}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

@router.get("", response_model=StandardResponse)
async def get_documents(
    current_user: User = Depends(get_admin_user),
    document_service: DocumentService = Depends(get_document_service)
):
    documents = await document_service.get_all_documents(current_user.company_id)
    return StandardResponse(
        success=True,
        message="Documents retrieved successfully",
        data={"documents": [DocumentResponse.model_validate(doc) for doc in documents]}
    )

@router.get("/{document_id}", response_model=StandardResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(get_admin_user),
    document_service: DocumentService = Depends(get_document_service)
):
    try:
        document = await document_service.get_document(document_id, current_user.company_id)
        return StandardResponse(
            success=True,
            message="Document retrieved successfully",
            data={"document": DocumentResponse.model_validate(document)}
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )

@router.delete("/{document_id}", response_model=StandardResponse)
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_admin_user),
    document_service: DocumentService = Depends(get_document_service)
):
    try:
        await document_service.delete_document(document_id, current_user.company_id)
        return StandardResponse(
            success=True,
            message="Document deleted successfully"
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )

@router.post("/{document_id}/reprocess", response_model=StandardResponse)
async def reprocess_document(
    document_id: int,
    current_user: User = Depends(get_admin_user),
    document_service: DocumentService = Depends(get_document_service)
):
    try:
        document = await document_service.reprocess_document(document_id, current_user.company_id)
        return StandardResponse(
            success=True,
            message="Document reprocessing started",
            data={"document": DocumentResponse.model_validate(document)}
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
