from pgvector.psycopg import register_vector_async
from psycopg_pool import AsyncConnectionPool


async def _configure_connection(conn) -> None:
    """Register pgvector codecs on each pooled async connection."""
    await register_vector_async(conn)


def create_db_pool(database_url: str) -> AsyncConnectionPool:
    """Create a lazily opened async PostgreSQL connection pool with pgvector support."""
    return AsyncConnectionPool(
        conninfo=database_url,
        min_size=1,
        max_size=10,
        open=False,
        configure=_configure_connection,
    )
