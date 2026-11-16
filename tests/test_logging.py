from loguru import logger

from src.utils.logging import LOG_LEVELS, intercept_filter


def test_sql_log_category_is_emitted(monkeypatch) -> None:
    monkeypatch.setitem(LOG_LEVELS, "SQL", "DEBUG")
    messages: list[str] = []
    sink_id = logger.add(
        lambda message: messages.append(str(message)),
        filter=intercept_filter,
        level="DEBUG",
    )
    try:
        logger.bind(log_type="SQL").debug("SQL logging smoke check")
    finally:
        logger.remove(sink_id)

    assert any("SQL logging smoke check" in message for message in messages)
