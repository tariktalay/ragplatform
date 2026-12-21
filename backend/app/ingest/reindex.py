"""Eski ayarla işlenmiş belgeleri yeniden sıraya koyar.

    python -m app.ingest.reindex         parça ayarı değişince: eski parçalar, yenisi hazır olana kadar aranır
    python -m app.ingest.reindex --all   arama modeli değişince: vektörler uyuşmaz, bütün belgeler baştan işlenir
"""

import argparse
import asyncio

from app.clients.embed import embedding_signature
from app.config import Settings
from app.rag_config import RagConfig


async def reindex(conn, cfg: RagConfig, settings: Settings, everything: bool = False) -> int:
    if everything:
        await conn.execute("DELETE FROM chunks")
        await conn.execute("UPDATE documents SET status = 'queued', index_profile = NULL WHERE status IN ('ready', 'processing')")
        await conn.execute("INSERT INTO app_meta VALUES ('embedding', %s) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                           (embedding_signature(settings),))
    result = await conn.execute(
        """INSERT INTO ingestion_jobs (document_id)
           SELECT id FROM documents d
           WHERE status IN ('ready', 'queued') AND index_profile IS DISTINCT FROM %s
             AND NOT EXISTS (SELECT 1 FROM ingestion_jobs j WHERE j.document_id = d.id AND j.status IN ('queued', 'running'))""",
        (cfg.index_profile(),))
    return result.rowcount


async def main() -> None:
    from app.config import get_rag_config, get_settings
    from app.db import Database

    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--all", action="store_true")
    everything = args.parse_args().all
    settings = get_settings()
    db = Database(settings.database_url, max_size=1)
    await db.open()
    async with db.tx() as c:
        print(await reindex(c, get_rag_config(), settings, everything), "belge sıraya eklendi")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
