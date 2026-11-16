from sqlalchemy.engine import make_url

from src.config import Settings


def test_database_url_escapes_reserved_credentials() -> None:
    settings = Settings.model_validate(
        {
            "DISCORD_TOKEN": "test-token",
            "POSTGRES_USER": "user@name",
            "POSTGRES_PASSWORD": "p@ss:/%word",
        }
    )

    url = make_url(settings.database_url)

    assert url.username == "user@name"
    assert url.password == "p@ss:/%word"
