import os
import uuid
from fastapi import UploadFile
from typing import Tuple
from ..core.config import settings

class StorageService:
    def __init__(self):
        self.upload_dir = settings.UPLOAD_DIR
        os.makedirs(self.upload_dir, exist_ok=True)

    def _get_company_dir(self, company_id: int) -> str:
        company_dir = os.path.join(self.upload_dir, str(company_id))
        os.makedirs(company_dir, exist_ok=True)
        return company_dir

    def save_file(self, file: UploadFile, company_id: int) -> Tuple[str, str, str]:
        """
        Save uploaded file locally
        Returns: (stored_filename, storage_path, file_extension)
        """
        company_dir = self._get_company_dir(company_id)
        
        # Generate unique filename
        original_filename = file.filename
        if not original_filename:
            raise ValueError("Filename is required")
        
        file_extension = original_filename.split(".")[-1].lower()
        unique_filename = f"{uuid.uuid4().hex}.{file_extension}"
        file_path = os.path.join(company_dir, unique_filename)
        
        # Save the file
        with open(file_path, "wb") as buffer:
            content = file.file.read()
            buffer.write(content)
        
        return unique_filename, file_path, file_extension

    def delete_file(self, storage_path: str) -> bool:
        """Delete a file from storage"""
        try:
            if os.path.exists(storage_path):
                os.remove(storage_path)
                return True
            return False
        except Exception:
            return False

    def get_file_path(self, storage_path: str) -> str:
        """Get full file path"""
        return storage_path
