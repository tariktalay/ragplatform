"""Ajanın araçları. Arama alanı ve kullanıcı sunucudadır; modelin gönderdiği fazladan alanlar yok sayılır."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.answer.evidence import EvidenceBook, render
from app.clients.llm import ToolCall, strict_schema
from app.retrieval.core import MAX_PAGES_PER_READ, DocumentInfo, Evidence, Retriever, Scope
from app.text.turkish import fold

MAX_DOCUMENTS = 5  # bir karşılaştırmada
MAX_LISTED = 50
MAX_RESULT_TOKENS = 6000


class ToolError(Exception):
    """Modele geri söylenecek hata."""


class _Args(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ListDocuments(_Args):
    name: str | None = None


class Search(_Args):
    queries: Annotated[list[str], Field(min_length=1, max_length=8)]
    documents: list[str] | None = None
    per_document: bool = False


class FindText(_Args):
    phrase: Annotated[str, Field(min_length=2)]
    document: str | None = None


class ReadPages(_Args):
    document: str
    first: Annotated[int, Field(ge=1)]
    last: Annotated[int, Field(ge=1)]


def tool(name: str, description: str, schema: type[BaseModel]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": strict_schema(schema.model_json_schema())}}


TOOLS = [
    tool("search", "Belgelerde anlamca ve kelimece arar. queries: aynı bilgiyi arayan 1-3 yazım, en açık olanı başta. documents: belge kodları (B1 gibi) "
         "ya da null. per_document true ise queries'teki her başlık her belgede ayrı aranır; karşılaştırmada bunu kullan.", Search),
    tool("find_text", "Birebir geçen ifadeyi bulur: parça numarası, sözleşme numarası, madde adı gibi. document: belge kodu ya da null.", FindText),
    tool("read_pages", f"Bir belgenin sayfalarını okur, en fazla {MAX_PAGES_PER_READ} sayfa.", ReadPages),
    tool("list_documents", "Aranabilen belgeleri kodlarıyla listeler. name: dosya adında geçen kelimeler ya da null.", ListDocuments),
]

_SOURCES = {"chat": "sohbete eklenen", "mine": "kullanıcının belgesi", "shared": "ortak"}


def parse(schema: type[BaseModel], arguments: dict[str, Any] | None) -> Any:
    if arguments is None:
        raise ToolError("Parametreler geçerli JSON değil.")
    try:
        return schema.model_validate(arguments)
    except ValidationError as e:
        raise ToolError("; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])) from e


class Toolbox:
    """Bir koşunun araçları. Model belgeleri kısa kodla (B1), kanıtları kimlikle (K1) anar; veritabanı kimliklerini görmez."""

    def __init__(self, retriever: Retriever, scope: Scope):
        self.retriever, self.scope = retriever, scope
        self.book = EvidenceBook()
        self.documents: dict[str, DocumentInfo] = {}
        self._shown: set[str] = set()
        self._run: dict[str, tuple[type[BaseModel], Callable[[Any], Awaitable[str]]]] = {
            "search": (Search, self._search), "find_text": (FindText, self._find_text),
            "read_pages": (ReadPages, self._read_pages), "list_documents": (ListDocuments, self._list_documents)}

    async def open(self) -> None:
        self.documents = {f"B{i}": d for i, d in enumerate(await self.retriever.list_documents(self.scope), 1)}

    async def run(self, call: ToolCall) -> str:
        if call.name not in self._run:
            raise ToolError(f"{call.name} diye bir araç yok.")
        schema, action = self._run[call.name]
        return await action(parse(schema, call.arguments))

    def document(self, code: str) -> DocumentInfo:
        if found := self.documents.get(code.strip()):
            return found
        if same := [d for d in self.documents.values() if fold(d.name) == fold(code.strip())]:
            return same[0]
        raise ToolError(f"{code} diye bir belge yok. Kodları list_documents verir.")

    def code(self, document_id: UUID) -> str:
        return next(k for k, d in self.documents.items() if d.id == document_id)

    def describe(self, limit: int = 20) -> str:
        """İlk mesajdaki belge listesi: azsa hepsi, çoksa sohbete eklenenler."""
        shown = self.documents if len(self.documents) <= limit else {k: d for k, d in self.documents.items() if d.source == "chat"}
        rest = len(self.documents) - len(shown)
        return self._lines(shown) + (f"\n(Aranabilen {rest} belge daha var; ada göre bulmak için list_documents.)" if rest else "")

    def _lines(self, documents: dict[str, DocumentInfo]) -> str:
        return "\n".join(f"{k}: {d.name.replace(chr(10), ' ')} ({_SOURCES[d.source]}, {d.page_count or '?'} sayfa)" for k, d in documents.items())

    async def _list_documents(self, a: ListDocuments) -> str:
        wanted = fold(a.name or "").split()
        found = {k: d for k, d in self.documents.items() if all(w in fold(d.name) for w in wanted)}
        if not found:
            return "Eşleşen belge yok."
        shown = dict(list(found.items())[:MAX_LISTED])
        return self._lines(shown) + (f"\n(Toplam {len(found)} belge; daha dar bir ad ver.)" if len(found) > MAX_LISTED else "")

    async def _search(self, a: Search) -> str:
        queries = [q.strip()[:300] for q in a.queries if q.strip()]
        if not queries:
            raise ToolError("queries boş.")
        ids = [self.document(code).id for code in a.documents] if a.documents else None
        if a.per_document:
            if len(ids or self.documents) > MAX_DOCUMENTS:
                raise ToolError(f"per_document için en fazla {MAX_DOCUMENTS} belge seç (documents).")
            found = await self.retriever.search(self.scope, queries[0], queries, ids, grouped=True)
        else:
            found = await self.retriever.search(self.scope, queries[0], queries[1:3], ids)
        return self._show(found.items)

    async def _find_text(self, a: FindText) -> str:
        return self._show(await self.retriever.find_text(self.scope, a.phrase, self.document(a.document).id if a.document else None))

    async def _read_pages(self, a: ReadPages) -> str:
        return self._show(await self.retriever.read_pages(self.scope, self.document(a.document).id, a.first, min(a.last, a.first + MAX_PAGES_PER_READ - 1)))

    def _show(self, items: list[Evidence]) -> str:
        if not items:
            return "Sonuç yok."
        parts, repeated, used = [], [], 0
        for e in self.book.add(items):
            if e.id in self._shown:
                repeated.append(e.id)  # aynı metin için ikinci kez token harcanmaz
            elif parts and used + e.token_count > MAX_RESULT_TOKENS:
                parts.append("(Sonuçların kalanı sığmadı; daha dar ara.)")
                break
            else:
                self._shown.add(e.id)
                used += e.token_count
                parts.append(render(e))
        if repeated:
            parts.append(f"(Daha önce gösterilenler: {', '.join(repeated)})")
        return "\n\n".join(parts)
