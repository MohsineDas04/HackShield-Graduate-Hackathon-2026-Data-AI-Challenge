import os
import re
from typing import List
from pypdf import PdfReader
from schemas.pydantic import EvidenceItem

def sniff_and_extract_text(file_path: str) -> str:
    """
    Reads the file signature to determine the true format, ignoring the extension.
    Returns the extracted text.
    """
    try:
        # Sniff the first 4 bytes for the PDF magic number
        with open(file_path, 'rb') as f:
            header = f.read(4)
        
        if header == b"%PDF":
            reader = PdfReader(file_path)
            text = "\n".join([page.extract_text() for page in reader.pages if page.extract_text()])
            return text
        else:
            # Fallback to reading as a standard text file
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
    except Exception as e:
        print(f"Warning: Failed to read {file_path} - {e}")
        return ""

def extract_document_evidence(claim_data: dict) -> List[EvidenceItem]:
    """
    Scans attachments for documents, extracts the text, and uses regex 
    to pull the quote date and Total TTC amount.
    """
    evidence = []
    attachments = claim_data.get("attachments", [])

    combined_text = ""
    for file_path in attachments:
        # Skip known image formats (the Vision Specialist will handle these)
        if str(file_path).lower().endswith(('.svg', '.jpg', '.jpeg', '.png')):
            continue

        if os.path.exists(file_path):
            combined_text += sniff_and_extract_text(file_path) + "\n"

    if not combined_text.strip():
        return evidence

    # Extract Quote Date (Looking for YYYY-MM-DD or DD/MM/YYYY)
    date_match = re.search(r'Date.*?:\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})', combined_text, re.IGNORECASE)
    if date_match:
        evidence.append(EvidenceItem(
            id="ev-pdf-quote-date",
            source_type="pdf",
            key="quote_date",
            value=date_match.group(1),
            raw_text_reference=date_match.group(0).strip()
        ))

    # Extract Total TTC Amount (Looking for amounts near "TTC", "Devis", or "Total")
    amount_match = re.search(r'(?:Total\s*TTC|Montant|Devis).*?(\d+[.,]\d+)', combined_text, re.IGNORECASE)
    if amount_match:
        # Standardize comma decimals to dots for float casting
        clean_amount = amount_match.group(1).replace(',', '.')
        evidence.append(EvidenceItem(
            id="ev-pdf-total-ttc",
            source_type="pdf",
            key="quote_amount_eur",
            value=float(clean_amount),
            raw_text_reference=amount_match.group(0).strip()
        ))

    return evidence
