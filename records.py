import logging
from dataclasses import dataclass
from enum import Enum
from typing import List


@dataclass(frozen=True)
class Point:
    x: float
    y: float


class Record:
    def __init__(self, parameters, record_id):
        self.id = record_id
        self.index = -1
        self.parameters = {}
        for name, value in parameters.items():
            normalized_name = name.lower().replace("%", "_")
            normalized_name = normalized_name.replace(".", "_").replace("_utf8_", "")
            self.parameters[normalized_name] = value

        self.ownerindex = self.get("ownerindex", int)
        self.indexinsheet = self.get("indexinsheet", int)
        self.ownerpartid = self.get("ownerpartid", int)
        self.currentpartid = self.get("currentpartid", int)
        self.ownerpartdisplaymode = self.get("ownerpartdisplaymode", int)
        self.parent = None
        self.index = 0
        self.children = []
        self.visual_records = []

    def __str__(self):
        return f"{self.__class__.__name__}<{self.index}>"

    def __repr__(self):
        return str(self)

    def add_child(self, record: "Record"):
        record.parent = self
        self.children.append(record)

    def get(self, name, type=str, default_value=None):
        value = self.parameters.get(name, default_value)
        return type(value) if value else value

    def parse(data: str):
        record_id = None
        parameters = {}
        for field in data.split("|"):
            if field:
                (name, value) = field.split("=", 1)
                if name == "RECORD":
                    record_id = int(value)
                parameters[name] = value
        if not record_id or record_id not in RECORD_MAP:
            logging.error(data)
            return None
        return RECORD_MAP[record_id](parameters)

    def serialize(self) -> str:
        out = f"|RECORD={self.RECORD_ID}"
        for key, value in self.parameters.items():
            out += f"|{key}={value}"
        return out


class ComponentRecord(Record):
    RECORD_ID = 1

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.library_reference = self.get("libreference")
        self.design_item_id = self.get("designitemid")
        self.description = self.get("componentdescription", str, "")
        self.display_mode = self.get("displaymode", int)
        self.part_count = self.get("partcount", int, 1)
        self.refdes = "?"
        self.pins = {}

    def add_child(self, record: Record):
        record.parent = self
        if isinstance(record, DesignatorRecord):
            assert self.refdes == "?", "Double refdes!"
            self.refdes = record.get_refdes()
        elif isinstance(record, PinRecord):
            if self.currentpartid == record.ownerpartid:
                self.pins[record.designator] = record
        else:
            self.children.append(record)


class PinRecord(Record):
    RECORD_ID = 2

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.length = self.get("pinlength", int)
        self.owner_display_mode = self.get("ownerpartdisplaymode", int)
        conglomerate = self.get("pinconglomerate", int)
        self.orientation = conglomerate & 3
        self.angle = 90 * self.orientation
        self.name = self.get("name", str, "")
        self.show_name = (conglomerate & 0x8) == 0x8
        self.designator = self.get("designator") or ""
        self.show_designator = (conglomerate & 0x10) == 0x10
        angle_vec_table = [[1, 0], [0, 1], [-1, 0], [0, -1]]
        self.angle_vec = angle_vec_table[self.orientation]
        self.name_orientation = self.get("pinname_positionconglomerate", int, 0)
        self.end_x = self.x + (self.angle_vec[0] * self.length)
        self.end_y = self.y + (self.angle_vec[1] * self.length)

    def get_connection_point(self):
        return Point(self.end_x, self.end_y)


class IEEESymbolRecord(Record):
    RECORD_ID = 3

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class LabelRecord(Record):
    RECORD_ID = 4

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.text = self.get("text")
        self.hidden = self.get("ishidden", str, "") == "T"
        self.color = Color(self.get("color", int, 0))
        self.orientation = self.get("orientation", int, 0)
        self.justification = self.get("justification", int, 0)
        self.font_id = self.get("fontid", int)


class BezierRecord(Record):
    RECORD_ID = 5

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class PolylineRecord(Record):
    RECORD_ID = 6

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.points: List[Point] = []
        idx = 1
        while self.get(f"x{idx}"):
            x = self.get(f"x{idx}", int)
            y = self.get(f"y{idx}", int)
            self.points.append(Point(x, y))
            idx += 1
        self.width = self.get("linewidth", int, 0)
        self.color = Color(self.get("color", int, 0))
        self.start_shape = self.get("startlineshape", int, 0)
        self.end_shape = self.get("endlineshape", int, 0)
        self.shape_size = self.get("lineshapesize", int, 0)
        self.line_style = LineStyle(self.get("linestyle", int, 0))


class PolygonRecord(Record):
    RECORD_ID = 7

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.points = []
        idx = 1
        while self.get(f"x{idx}"):
            x = self.get(f"x{idx}", int)
            y = self.get(f"y{idx}", int)
            self.points.append(Point(x, y))
            idx += 1
        self.width = self.get("linewidth", int, 0)
        self.line_color = Color(self.get("color", int, 0))
        self.fill_color = Color(self.get("areacolor", int, 0))


class EllipseRecord(Record):
    RECORD_ID = 8

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.radius_x = self.get("radius", int)
        if self.get("secondaryradius"):
            self.radius_y = self.get("secondaryradius", int)
        else:
            self.radius_y = self.radius_x
        self.width = self.get("linewidth", int, 1)
        self.line_color = Color(self.get("color", int, 0))
        self.fill_color = Color(self.get("areacolor", int, 0))
        self.transparent = self.get("issolid", str, "") != "T"


class PiechartRecord(Record):
    RECORD_ID = 9

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class RoundedRectangleRecord(Record):
    RECORD_ID = 10

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class EllipticalArcRecord(Record):
    RECORD_ID = 11

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.radius = self.get("radius", int)
        self.secondary_radius = self.get("secondaryradius", int)
        self.start_angle = float(self.get("startangle") or "0")
        self.end_angle = float(self.get("endangle") or "360")
        self.width = self.get("linewidth", int, 1)
        self.color = Color(self.get("color", int, 0))


class ArcRecord(Record):
    RECORD_ID = 12

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.radius = self.get("radius", int)
        self.start_angle = float(self.get("startangle") or "0")
        self.end_angle = float(self.get("endangle") or "360")
        self.width = self.get("linewidth", int, 1)
        self.color = Color(self.get("color", int, 0))


class LineRecord(Record):
    RECORD_ID = 13

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x1 = self.get("location_x", int)
        self.x2 = self.get("corner_x", int)
        self.y1 = self.get("corner_y", int)
        self.y2 = self.get("location_y", int)
        self.width = self.get("linewidth", int, 1)
        self.color = Color(self.get("color", int, 0))


class RectangleRecord(Record):
    RECORD_ID = 14

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.left = self.get("location_x", int)
        self.right = self.get("corner_x", int)
        self.top = self.get("corner_y", int)
        self.bottom = self.get("location_y", int)
        self.line_color = Color(self.get("color", int, 0))
        self.fill_color = Color(self.get("areacolor", int, 0))
        self.owner_display_mode = self.get("ownerpartdisplaymode", int, 0)
        self.transparent = (
            self.get("issolid", str, "F") != "T"
            or self.get("transparent", str, "F") == "T"
            and self.owner_display_mode < 1
        )


class SheetSymbolRecord(Record):
    RECORD_ID = 15

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.width = self.get("xsize", int)
        self.height = self.get("ysize", int)
        self.fill_color = Color(self.get("areacolor", int, 0))
        self.line_color = Color(self.get("color", int, 0))


class SheetEntryRecord(Record):
    RECORD_ID = 16

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.from_top = 10 * self.get("distancefromtop", int)
        self.iotype = self.get("iotype", int)
        self.font_id = self.get("textfontid", int)
        self.side = self.get("side", int, 0)
        self.style = self.get("style", int)
        self.color = Color(self.get("color", int, 0))
        self.text_color = Color(self.get("textcolor", int, 0))
        self.fill_color = Color(self.get("areacolor", int, 0))
        self.name = self.get("name")
        self.type = self.get("arrowkind")


class PowerPortRecord(Record):
    RECORD_ID = 17

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.color = Color(self.get("color", int, 0))
        self.show_text = self.get("shownetname", str, "") == "T"
        self.text = self.get("text", str, "")
        self.style = Style(self.get("style", int, 0))
        self.justification = self.get("orientation", int, 0)
        self.is_off_sheet_connector = self.get("iscrosssheetconnector", str, "") == "T"

    def get_connection_point(self):
        return Point(self.x, self.y)


class PortRecord(Record):
    RECORD_ID = 18

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)

        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.width = self.get("width", int)
        self.height = self.get("height", int)
        self.border_color = Color(self.get("color", int, 0))
        self.fill_color = Color(self.get("areacolor") or "16777215")
        self.color = Color(self.get("textcolor", int, 0))
        self.text = self.get("name") or ""
        self.iotype = self.get("iotype", int, 0)
        self.orientation = self.get("style", int, 0) >> 2


class NoERCRecord(Record):
    RECORD_ID = 22

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)

        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.color = Color(self.get("color", int, 0))
        self.orientation = self.get("orientation", int, 0)
        self.symbol = self.get("symbol")


class NetLabelRecord(Record):
    RECORD_ID = 25

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.point = Point(self.x, self.y)
        self.color = Color(self.get("color", int, 0))
        self.text = self.get("text", str, "")
        self.orientation = self.get("orientation", int, 0)
        self.justification = self.get("justification", int, 0)
        self.font_id = self.get("font_id", int, 1)


class BusRecord(Record):
    RECORD_ID = 26

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)

        self.points = []
        idx = 1
        while self.get(f"x{idx}"):
            x = self.get(f"x{idx}", int)
            y = self.get(f"y{idx}", int)
            self.points.append(Point(x, y))
            idx += 1
        self.color = Color(self.get("color", int, 0))
        self.width = 3 * self.get("linewidth", int)


class WireRecord(Record):
    RECORD_ID = 27

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.points = []
        self.net = None
        idx = 1
        while self.get(f"x{idx}"):
            x = self.get(f"x{idx}", int)
            y = self.get(f"y{idx}", int)
            self.points.append(Point(x, y))
            idx += 1
        self.color = Color(self.get("color", int, 0))

    def on(self, point: Point):
        if len(self.points) < 2:
            return False
        for i in range(0, len(self.points) - 1):
            p1, p2 = self.points[i : i + 2]
            valid_x = min(p1.x, p2.x) <= point.x <= max(p1.x, p2.x)
            valid_y = min(p1.y, p2.y) <= point.y <= max(p1.y, p2.y)
            if valid_x and valid_y:
                return True
        return False


class TextFrameRecord(Record):
    RECORD_ID = 28

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)

        self.left = self.get("location_x", int)
        self.bottom = self.get("location_y", int)
        self.right = self.get("corner_x", int)
        self.top = self.get("corner_y", int)
        self.border_color = Color(self.get("color", int, 0))
        self.text_color = Color(self.get("textcolor", int, 0))
        self.fill_color = self.get("areacolor", int, "16777215")
        self.text = self.get("text", str, "")
        self.orientation = self.get("orientation", int, 0)
        self.alignment = self.get("alignment", int, 0)
        self.show_border = self.get("showborder", str, "") == "T"
        self.transparent = self.get("issolid", str, "") != "F"
        self.text_margin = self.get("textmargin", int, 2)
        self.word_wrap = self.get("wordwrap", str, "F") == "T"
        self.font_id = self.get("fontid", int)


class JunctionRecord(Record):
    RECORD_ID = 29

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.color = Color(self.get("color", int, 0))

    def get_connection_point(self):
        return Point(self.x, self.y)


class ImageRecord(Record):
    RECORD_ID = 30

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int)
        self.y = self.get("location_y", int)
        self.corner_x = self.get("corner_x", int)
        self.corner_y = self.get("corner_y", int)
        self.corner_x_frac = self.get("corner_x_frac", int)
        self.corner_y_frac = self.get("corner_y_frac", int)
        self.keep_aspect = self.get("keepaspect", str, "F") == "T"
        self.embedded = self.get("embedimage", str, "F") == "T"
        self.filename = self.get("filename")


class SheetRecord(Record):
    RECORD_ID = 31

    SHEET_SIZES = [
        [1150, 760],
        [1550, 1110],
        [2230, 1570],
        [3150, 2230],
        [4460, 3150],
        [950, 750],
        [1500, 950],
        [2000, 1500],
        [3200, 2000],
        [4200, 3200],
        [1100, 850],
        [1400, 850],
        [1700, 1100],
        [990, 790],
        [1540, 990],
        [2060, 1560],
        [3260, 2060],
        [4280, 3280],
    ]

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)

        self.grid_size = self.get("visiblegridsize", int, 10)
        self.show_grid = self.get("visiblegridon", str, "") != "F"
        self.areacolor = Color(self.get("areacolor", int, 0))

        if self.get("usecustomsheet") == "T":
            self.width = self.get("customx", int)
            self.height = self.get("customy", int)
        else:
            paper_size = self.get("sheetstyle", int, 0)
            self.width = self.SHEET_SIZES[paper_size][0]
            self.height = self.SHEET_SIZES[paper_size][1]

        f = 1
        self.fonts = {}
        while self.parameters.get(f"fontname{f}"):
            name = self.parameters[f"fontname{f}"]
            size = self.get(f"size{f}", int, 12)
            bold = self.get(f"bold{f}", str, "") == "T"
            italics = self.get(f"italics{f}", str, "") == "T"
            self.fonts[f] = {
                name: name,
                size: size,
                bold: bold,
                italics: bold,
            }
            f += 1


class SheetNameRecord(Record):
    RECORD_ID = 32

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int, 0)
        self.y = self.get("location_y", int, 0)
        self.color = Color(self.get("color", int, 0))
        self.text = self.get("text", str, "")
        self.font_id = self.get("fontid", int, 1)


class SheetFilenameRecord(Record):
    RECORD_ID = 33

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int, 0)
        self.y = self.get("location_y", int, 0)
        self.color = Color(self.get("color", int, 0))
        self.text = self.get("text", str, "")
        self.font_id = self.get("fontid", int, 1)


class DesignatorRecord(Record):
    RECORD_ID = 34

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int, 0)
        self.y = self.get("location_y", int, 0)
        self.color = Color(self.get("color", int, 0))
        self.hidden = self.get("ishidden", str, "") == "T"
        self.text = self.get("text", str, "")
        self.mirrored = self.get("ismirrored", str, "") == "T"
        self.orientation = self.get("orientation", int, 0)
        self.font_id = self.get("font_id", int, 1)
        self.owner_display_mode = self.get("ownerpartdisplaymode", int)

    def get_refdes(self):
        # Return text if parent is only 1 part (docs say partcount = parts + 1)
        if not self.parent or self.parent.part_count == 2:
            return self.text

        if 0 < self.parent.currentpartid <= 26:
            letter = chr(self.parent.currentpartid + ord("A") - 1)
            return self.text + letter
        elif self.parent.currentpartid > 26:
            return f"{self.text}[{self.parent.currentpartid}]"
        return self.text


class TemplateFileRecord(Record):
    RECORD_ID = 39

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class ParameterRecord(Record):
    RECORD_ID = 41

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.x = self.get("location_x", int, 0)
        self.y = self.get("location_y", int, 0)
        self.color = Color(self.get("color", int, 0))
        self.name = self.get("name", str, "")
        self.text = self.get("text", str, "")
        self.hidden = self.get("ishidden", str, "") == "T"
        self.mirrored = self.get("ismirrored", str, "") == "T"
        self.orientation = self.get("orientation", int, 0)
        self.font_id = self.get("font_id", int, 1)
        self.owner_display_mode = self.get("ownerpartdisplaymode", int)

    def __repr__(self):
        return f"Parameter - {self.name}: {self.text}"


class WarningSignRecord(Record):
    RECORD_ID = 43

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class ImplementationListRecord(Record):
    RECORD_ID = 44

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class ImplementationRecord(Record):
    RECORD_ID = 45

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.iscurrent = self.get("iscurrent", str, "") == "T"
        self.description = self.get("description")
        self.modelname = self.get("modelname")
        self.model_type = self.get("modeltype")


class ImplementationPinAssociationRecord(Record):
    RECORD_ID = 46

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


class ImplementationPinRecord(Record):
    RECORD_ID = 47

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)
        self.pin_name = self.get("desintf")


class ImplementationParameterListRecord(Record):
    RECORD_ID = 48

    def __init__(self, record):
        super().__init__(record, self.RECORD_ID)


RECORD_TYPES = [
    ComponentRecord,
    PinRecord,
    IEEESymbolRecord,
    LabelRecord,
    BezierRecord,
    PolylineRecord,
    PolygonRecord,
    EllipseRecord,
    PiechartRecord,
    RoundedRectangleRecord,
    EllipticalArcRecord,
    ArcRecord,
    LineRecord,
    RectangleRecord,
    SheetSymbolRecord,
    SheetEntryRecord,
    PowerPortRecord,
    PortRecord,
    NoERCRecord,
    NetLabelRecord,
    BusRecord,
    WireRecord,
    TextFrameRecord,
    JunctionRecord,
    ImageRecord,
    SheetRecord,
    SheetNameRecord,
    SheetFilenameRecord,
    DesignatorRecord,
    TemplateFileRecord,
    ParameterRecord,
    WarningSignRecord,
    ImplementationListRecord,
    ImplementationRecord,
    ImplementationPinAssociationRecord,
    ImplementationPinRecord,
    ImplementationParameterListRecord,
]

RECORD_MAP = {rtype.RECORD_ID: rtype for rtype in RECORD_TYPES}


class RecordStorage:
    def __init__(self) -> None:
        self._records = []

    def add(self, record: "Record"):
        self._records.append(record)

    def get_by_type(self, record_type: RECORD_TYPES):
        return [r for r in self._records if isinstance(r, record_type)]

    def __iter__(self):
        return iter(self._records)

    def __getitem__(self, index):
        return self._records[index]

    def __len__(self):
        return len(self._records)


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


class LineStyle(Enum):
    SOLID = 0
    DASHED = 1
    DOTTED = 2
    DASH_DOTTED = 3


class Style(Enum):
    DEFAULT = 0
    ARROW = 1
    BAR = 2
    WAVE = 3
    POWER_GND = 4
    SIGNAL_GND = 5
    EARTH = 6
    GOST_ARROW = 7
    GOST_POWER_GND = 8
    GOST_EARTH = 9
    GOST_BAR = 10
