from pydantic import BaseModel

from app.core import BinaryFlag


class _BinaryFlagResponse(BaseModel):
    flag: BinaryFlag


def test_binary_flag_serializes_as_integer() -> None:
    for value, expected in ((True, 1), (False, 0)):
        serialized = _BinaryFlagResponse(flag=value).model_dump(mode="json")["flag"]

        assert serialized == expected
        assert type(serialized) is int


def test_binary_flag_serialization_schema_is_integer_enum() -> None:
    schema = _BinaryFlagResponse.model_json_schema(mode="serialization")

    assert schema["properties"]["flag"]["type"] == "integer"
    assert schema["properties"]["flag"]["enum"] == [0, 1]
