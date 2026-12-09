"""PDF save-in-place: validate completed output and atomically replace original."""
from __future__ import annotations
import os
from pathlib import Path
import fitz


def check_pdf(path: str) -> None:
    target = Path(path)
    if not target.is_file() or target.stat().st_size < 100:
        raise ValueError('Oluşturulan PDF boş veya eksik. Orijinal dosya değiştirilmedi.')
    with fitz.open(str(target)) as document:
        if not document.is_pdf or document.page_count < 1:
            raise ValueError('Oluşturulan dosya geçerli bir PDF değil.')
        # Do not save a damaged or unreadable page tree.
        for page in document:
            _ = page.rect


def replace_verified_pdf(temporary: str, original: str) -> None:
    source = Path(original).resolve()
    draft = Path(temporary).resolve()
    if source == draft:
        raise ValueError('Geçici dosya kaynak dosyayla aynı olamaz.')
    if source.parent != draft.parent:
        raise ValueError('Güvenli kayıt için geçici PDF aynı klasörde olmalıdır.')
    if not source.is_file():
        raise FileNotFoundError('Orijinal PDF bulunamadı.')
    check_pdf(str(draft))
    os.replace(str(draft), str(source))
