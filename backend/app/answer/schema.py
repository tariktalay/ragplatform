"""Modelin doldurduğu şema ve kullanıcıya giden sonuç."""

from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.clients.llm import Usage
from app.retrieval.core import Evidence, Source
from app.talk import Talk

# Modelin doldurdukları ------------------------------------------------------------------


class Citation(BaseModel):
    evidence_id: str
    quote: str


class Sentence(BaseModel):
    text: str
    citations: Annotated[list[Citation], Field(min_length=1)]


class Input(BaseModel):
    value: str
    citation: Citation


class Calculation(BaseModel):
    label: str
    op: Literal["sum", "difference", "product", "ratio", "percent"]
    inputs: list[Input]
    unit: str | None = None


class Answer(BaseModel):
    coverage: Literal["full", "partial", "none"] = "full"  # ilk alan: model önce cevabın bulunup bulunmadığına karar verir
    sentences: list[Sentence]
    calculations: list[Calculation] = []
    missing: str | None = None


# Kullanıcıya gidenler -------------------------------------------------------------------

Reason = Literal["unknown_evidence", "quote_not_found", "number_mismatch", "not_supported", "absence_claim", "off_topic", "different_documents",
                 "foreign_subject", "wrong_document", "invalid_calculation"]


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: Reason | None = None
    detail: str = ""  # alıntıda bulunamayan sayı ya da belgede geçmeyen ad
    documents: frozenset[UUID] = frozenset()  # foreign_subject: adın geçmediği belgeler


@dataclass
class Place:
    """Alıntının belgedeki gerçek yeri."""
    evidence_id: str
    document_id: UUID
    document_name: str
    source: Source
    added_by: str
    added_at: str
    page: int
    heading: str
    quote: str
    boxes: list[list[float]]


@dataclass
class ShownSentence:
    text: str
    citations: list[Place]


@dataclass
class Calculated:
    label: str
    shown: str
    formula: str
    citations: list[Place]


@dataclass
class ImageAnswer:
    """Resme bakılarak verilen cevap. Alıntısı olmadığı için doğrulanamaz; doğrulanmış cümlelerle karıştırılmaz."""
    text: str
    documents: list[str]  # bakılan resimlerin adları


# chat: belge sorusu değil, sabit cevap. image: belgelerde yoktu, sohbete eklenen resme bakıldı
Status = Literal["answered", "partial", "not_found", "chat", "image", "error"]
Suggestion = Literal["agent", "wide"]
Error = Literal["model_unavailable", "budget_exceeded", "invalid_output", "search_unavailable"]


@dataclass
class Result:
    status: Status
    question: str
    sentences: list[ShownSentence] = field(default_factory=list)
    calculations: list[Calculated] = field(default_factory=list)
    missing: str | None = None
    dropped: int = 0  # doğrulanamadığı için gösterilmeyen cümle sayısı
    nearest: list[Place] = field(default_factory=list)
    suggestion: Suggestion | None = None
    error: Error | None = None
    talk: Talk | None = None
    reply: str | None = None  # app.talk içindeki sabit metin; model yazmaz
    image: ImageAnswer | None = None  # yalnızca status "image" iken doludur
    table: dict[str, Any] | None = None  # karşılaştırma tablosu (ajan modu)
    incomplete: bool = False  # sınır yüzünden eksik olabilir: ajan yarıda kesildi ya da özet belgenin bir kısmından çıkarıldı
    usage: Usage = field(default_factory=Usage)
    # Aşağıdakiler ölçüm ve kayıt içindir, kullanıcıya gitmez.
    evidence: list[Evidence] = field(default_factory=list, repr=False)
    rejected: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def to_json(self) -> dict[str, Any]:
        def plain(value: Any) -> Any:
            if is_dataclass(value):
                value = asdict(value)
            if isinstance(value, dict):
                return {k: plain(v) for k, v in value.items()}
            if isinstance(value, list):
                return [plain(v) for v in value]
            return str(value) if isinstance(value, UUID) else value

        return plain({k: v for k, v in self.__dict__.items() if k not in ("evidence", "rejected", "usage")})
