from pathlib import Path

from pgvector.psycopg import register_vector
from psycopg import connect
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import Config


def open_pool(config: Config) -> ConnectionPool:
    schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with connect(config.database_url) as connection:
        # Two servers that start together must not create the tables at the same moment.
        connection.execute("SELECT pg_advisory_xact_lock(7201)")
        connection.execute(schema.replace("EMBED_SIZE", str(config.embed_size)))
        size = connection.execute("SELECT atttypmod FROM pg_attribute WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'").fetchone()[0]
        if size != config.embed_size:
            raise SystemExit(f"This database holds embeddings of size {size}, but EMBED_SIZE is {config.embed_size}. "
                             "Empty the chunks table and send the documents again after changing the model.")
    return ConnectionPool(config.database_url, configure=register_vector, kwargs={"row_factory": dict_row}, open=True)
