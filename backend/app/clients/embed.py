import httpx
import openai

from app.config import Settings

BATCH = 32


class EmbeddingModelChanged(Exception):
    pass


class Embedder:
    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        self.model = settings.embed_model
        self._client = openai.AsyncOpenAI(base_url=settings.embed_base_url, api_key="yok",
                                          http_client=http, max_retries=2, timeout=120)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), BATCH):
            response = await self._client.embeddings.create(model=self.model, input=texts[i:i + BATCH], encoding_format="float")
            vectors += [d.embedding for d in sorted(response.data, key=lambda d: d.index)]
        return vectors


def embedding_signature(settings: Settings) -> str:
    return f"{settings.embed_model}|{settings.embed_dim}"


async def check_embedding_model(conn, settings: Settings) -> None:
    """Kayıtlı vektörler başka modelle üretildiyse arama anlamsız sonuç verir; servis açılmaz."""
    row = await (await conn.execute("SELECT value FROM app_meta WHERE key = 'embedding'")).fetchone()
    if row and row[0] != embedding_signature(settings):
        raise EmbeddingModelChanged(
            f"Belgeler {row[0]} ile işlenmiş, ayar {embedding_signature(settings)}. "
            "Belgeleri yeniden işleyin: docker compose run --rm worker python -m app.ingest.reindex --all")
