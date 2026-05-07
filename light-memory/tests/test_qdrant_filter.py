from datetime import datetime

from mem0.vector_stores.qdrant import Qdrant
from qdrant_client.models import DatetimeRange, MatchValue, Range


def assert_range_ops(range_obj, **expected) -> None:
    for key, value in expected.items():
        actual = getattr(range_obj, key)
        assert actual == value, f"{key} mismatch: expected={value!r}, actual={actual!r}"


def main() -> None:
    store = Qdrant.__new__(Qdrant)

    numeric_filter = store._create_filter(
        {
            "score": {"gte": 0.2, "lt": 0.9},
            "memory_layer": "fact",
        }
    )
    assert numeric_filter is not None
    assert len(numeric_filter.must) == 2
    numeric_condition = numeric_filter.must[0]
    assert isinstance(numeric_condition.range, Range)
    assert not isinstance(numeric_condition.range, DatetimeRange)
    assert_range_ops(numeric_condition.range, gte=0.2, lt=0.9)
    assert isinstance(numeric_filter.must[1].match, MatchValue)
    assert numeric_filter.must[1].match.value == "fact"

    datetime_filter = store._create_filter(
        {
            "created_at": {
                "gte": "2026-03-30T10:02:42.788399+00:00",
                "lte": "2026-03-31T10:02:42.788399+00:00",
                "gt": "2026-03-30T09:02:42.788399+00:00",
                "lt": "2026-03-31T11:02:42.788399+00:00",
            }
        }
    )
    assert datetime_filter is not None
    assert len(datetime_filter.must) == 1
    datetime_condition = datetime_filter.must[0]
    assert isinstance(datetime_condition.range, DatetimeRange)
    assert_range_ops(
        datetime_condition.range,
        gte=datetime.fromisoformat("2026-03-30T10:02:42.788399+00:00"),
        lte=datetime.fromisoformat("2026-03-31T10:02:42.788399+00:00"),
        gt=datetime.fromisoformat("2026-03-30T09:02:42.788399+00:00"),
        lt=datetime.fromisoformat("2026-03-31T11:02:42.788399+00:00"),
    )

    single_op_filter = store._create_filter({"created_at": {"gte": "2026-03-30T10:02:42.788399Z"}})
    assert single_op_filter is not None
    single_op_condition = single_op_filter.must[0]
    assert isinstance(single_op_condition.range, DatetimeRange)
    assert single_op_condition.range.gte == datetime.fromisoformat("2026-03-30T10:02:42.788399+00:00")

    print("qdrant filter range test passed")


if __name__ == "__main__":
    main()
