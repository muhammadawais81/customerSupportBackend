import re
from pathlib import Path
from typing import Optional
from pypdf import PdfReader
from docx import Document as DocxDocument
import pandas as pd

class ParserService:
    def extract_text(self, file_path: str, file_type: str) -> str:
        file_type = file_type.lower()
        
        if file_type == "pdf":
            return self._extract_pdf_text(file_path)
        elif file_type == "docx":
            return self._extract_docx_text(file_path)
        elif file_type == "txt":
            return self._extract_txt_text(file_path)
        elif file_type == "csv":
            return self._extract_csv_text(file_path)
        elif file_type == "md":
            return self._extract_txt_text(file_path)  # Treat markdown as text
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def _extract_pdf_text(self, file_path: str) -> str:
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            text += page.extract_text() or ""
        return self._clean_text(text)

    def _extract_docx_text(self, file_path: str) -> str:
        doc = DocxDocument(file_path)
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
        return self._clean_text(text)

    def _extract_txt_text(self, file_path: str) -> str:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        return self._clean_text(text)

    def _extract_csv_text(self, file_path: str) -> str:
        df = pd.read_csv(file_path)
        text = df.to_string(index=False)
        return self._clean_text(text)

    def _clean_text(self, text: str) -> str:
        # Remove extra whitespace and normalize
        text = re.sub(r"\s+", " ", text)
        return text.strip()
