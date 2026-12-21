from collections.abc import Mapping, Sequence

Command = tuple[object, ...]
FD = int  # a file descriptor
Environ = Mapping[str, str]

JsonPrimitive = str | int | float | bool | None
JsonValue = JsonPrimitive | Sequence["JsonValue"] | Mapping[str, "JsonValue"]
