"""Kanıtların modele sunuluşu. Belge metni veridir; hiçbir zaman talimat mesajına girmez."""

import re

from app.retrieval.core import Evidence

_SOURCES = {"chat": "sohbete eklenen belge", "mine": "kullanıcının belgesi", "shared": "ortak belge"}


class EvidenceBook:
    """Koşu boyunca getirilen kanıtlar. Model yalnızca buradaki kimliklere dayanabilir."""

    def __init__(self) -> None:
        self.items: dict[str, Evidence] = {}
        self._by_chunks: dict[tuple, str] = {}

    def add(self, found: list[Evidence]) -> list[Evidence]:
        for e in found:
            key = (e.document_id, tuple(e.chunk_ids), len(e.text))
            if key not in self._by_chunks:
                self._by_chunks[key] = f"K{len(self.items) + 1}"
                self.items[self._by_chunks[key]] = e
            e.id = self._by_chunks[key]
        return found


def as_data(text: str) -> str:
    """Belge ya da soru metni kendi <kanit> etiketini açıp kapatamaz."""
    return re.sub(r"<(/?\s*kanit)", r"‹\1", text, flags=re.IGNORECASE)


def _attribute(text: str) -> str:
    return as_data(text).replace('"', "'").replace("\n", " ")


def render(e: Evidence) -> str:
    return (f'<kanit id="{e.id}" belge="{_attribute(e.document_name)}" sayfa="{e.page}" baslik="{_attribute(e.heading)}" '
            f'kaynak="{_SOURCES[e.source]}" ekleyen="{_attribute(e.added_by)}" tarih="{e.added_at:%Y-%m-%d}">\n{as_data(e.text)}\n</kanit>')


def order_for_prompt(items: list[Evidence], order: str) -> list[Evidence]:
    """Modeller uzun girdinin ortasını daha az kullanır: en iyi kanıt başa, ikincisi sona konur."""
    if order == "score":
        return items
    return items[::2] + items[1::2][::-1]
