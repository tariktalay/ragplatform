import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from uuid import UUID

import psycopg
from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection, sql
from psycopg_pool import AsyncConnectionPool

log = logging.getLogger(__name__)


class Database:
    def __init__(self, url: str, max_size: int = 10):
        self.url = url
        self.pool = AsyncConnectionPool(url, min_size=1, max_size=max_size, open=False, configure=self._configure)

    @staticmethod
    async def _configure(conn: AsyncConnection) -> None:
        await register_vector_async(conn)
        await conn.commit()

    async def open(self) -> None:
        await self.pool.open(wait=True, timeout=30)

    async def close(self) -> None:
        await self.pool.close()

    @asynccontextmanager
    async def tx(self) -> AsyncIterator[AsyncConnection]:
        """Kullanıcı kimliği olmayan işlem: kullanıcı tablolarında hiçbir satır görünmez."""
        async with self.pool.connection() as conn, conn.transaction():
            yield conn

    @asynccontextmanager
    async def user_tx(self, user_id: UUID) -> AsyncIterator[AsyncConnection]:
        """Bütün okuma ve yazmalar bu kullanıcının yetkisiyle yapılır; kimlik işlemle birlikte silinir."""
        async with self.tx() as conn:
            await conn.execute("SELECT set_config('app.user_id', %s, true)", (str(user_id),))
            yield conn


async def listen(url: str, channels: tuple[str, ...], heard: Callable[[str, str], None]) -> None:
    """Bildirim kanallarını dinler. Bağlantı koparsa yeniden bağlanır; arada kaçan haber için dinleyenler ayrıca yoklama yapar."""
    while True:
        try:
            async with await AsyncConnection.connect(url, autocommit=True) as conn:
                for channel in channels:
                    await conn.execute(sql.SQL("LISTEN {}").format(sql.Identifier(channel)))
                for channel in channels:
                    heard(channel, "")  # bağlantı yokken olanlara bakılsın
                async for n in conn.notifies():
                    heard(n.channel, n.payload)
        except psycopg.Error as e:
            log.warning("bildirim bağlantısı koptu: %s", type(e).__name__)
        await asyncio.sleep(1)
