import io
import re
from pdf_reader import read_pdf


def read_document(file_bytes, filename):
    """Return the text of a PDF, DOCX or TXT file."""
    name = filename.lower()
    if name.endswith(".pdf"):
        text = read_pdf(file_bytes)
    elif name.endswith(".docx"):
        from docx import Document
        doc = Document(io.BytesIO(file_bytes))
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
    elif name.endswith(".txt"):
        text = file_bytes.decode("utf-8", errors="ignore")
    else:
        raise ValueError("Unsupported file type. Please upload a PDF, DOCX or TXT file.")

    # Some journals write decimals with a raised dot (0·00014). Turn them into normal decimals.
    return re.sub(r"(?<=\d)·(?=\d)", ".", text)