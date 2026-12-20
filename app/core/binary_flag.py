from typing import Annotated

from pydantic import PlainSerializer, WithJsonSchema

BinaryFlag = Annotated[
    bool,
    PlainSerializer(int, return_type=int),
    WithJsonSchema({"type": "integer", "enum": [0, 1]}, mode="serialization"),
]
