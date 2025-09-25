from typing import Any, Dict

from pydantic import BaseModel, ConfigDict


class Point(BaseModel):
    model_config = ConfigDict(frozen=True)
    x: float
    y: float

    def as_tuple(self):
        return (self.x, self.y)


class Color:
    def __init__(self, value):
        if isinstance(value, int):
            self._value = value
        elif isinstance(value, str) and value.startswith("#"):
            self._value = int.from_bytes(bytes.fromhex(value), byteorder="little")
        else:
            raise ValueError(f"Unparsable color: {value}")

    def html(self):
        return f"#{self._value.to_bytes(3, 'little').hex()}"

    def value(self):
        if self._value is not None:
            return self._value
        return 0


def convert_points(data: Dict[str, Any]) -> Dict[str, Any]:
    key = "location_count" if "location_count" in data else "locationcount"
    total = int(data[key]) + 1
    data["points"] = []
    for i in range(1, total):
        data["points"].append(Point(x=data[f"x{i}"], y=data[f"y{i}"]))
        del data[f"x{i}"]
        del data[f"y{i}"]
    del data[key]
    return data
