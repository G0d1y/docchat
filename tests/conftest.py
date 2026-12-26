import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from docchat.app import create_app
from docchat.config import Config

ORIGIN = "https://shop.example"
ADMIN = "test-admin-key-that-is-long-enough-32"


@pytest.fixture(scope="session")
def database(tmp_path_factory):
    """A real PostgreSQL: yours when TEST_DATABASE_URL is set, otherwise a throwaway one."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pgserver
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="delete")
    yield server.get_uri()
    server.cleanup()


@pytest.fixture
def make_client(database):
    clients = []

    def make(model=None, **settings):
        with psycopg.connect(database) as db:
            db.execute("DROP TABLE IF EXISTS usage, messages, conversations, chunks, documents, sites")
        config = Config(**{"database_url": database, "admin_key": ADMIN, "questions_per_minute": 1000, "min_score": 0.2} | settings)
        client = TestClient(create_app(config, model))
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


class Site:
    def __init__(self, client, name="فروشگاه", origin=ORIGIN):
        self.client, self.origin = client, origin
        made = client.post("/api/sites", json={"name": name, "origin": origin}, headers={"X-Admin-Key": ADMIN})
        assert made.status_code == 201, made.text
        self.id, self.owner = made.json()["id"], {"Authorization": f"Bearer {made.json()['key']}"}

    def put(self, name, text, **more):
        return self.client.put(f"/api/documents/{name}", json={"title": name, "text": text} | more, headers=self.owner)

    def ask(self, question, conversation=None, origin=None):
        return self.client.post(f"/public/{self.id}/chat", json={"question": question, "conversation": conversation},
                                headers={"Origin": origin or self.origin})


@pytest.fixture
def make_site():
    return Site
