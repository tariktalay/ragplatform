from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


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
