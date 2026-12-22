"""Dosyaların diskteki yeri. Ad kullanıcıdan gelmez, belge kimliğidir."""

from pathlib import Path
from uuid import UUID


def original_path(files_dir: Path, document_id: UUID) -> Path:
    return files_dir / "originals" / str(document_id)


def page_image_path(files_dir: Path, document_id: UUID, page: int) -> Path:
    return files_dir / "pages" / str(document_id) / f"{page}.webp"
