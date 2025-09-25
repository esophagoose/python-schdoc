from enum import Enum
from typing import Annotated, Any, ClassVar, Dict, List, Optional

from pydantic import (BaseModel, BeforeValidator, ConfigDict, Field,
                      computed_field, field_validator, model_validator)

from models.utils import Point, convert_points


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


class Record(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    id: int
    index: int
    owner_index: Optional[int] = None
    index_in_sheet: Optional[int] = Field(alias="indexinsheet", default=None)
    owner_part_id: Optional[int] = Field(alias="ownerpartid", default=None)
    current_part_id: Optional[int] = None
    owner_part_display_mode: Optional[int] = None
    parent: Optional["Record"] = None
    unique_id: Optional[str] = None
    # Note: alias spelling error is intentional
    is_not_accessible: bool = Field(alias="is_not_accesible", default=False)
    children: List["Record"] = Field(default_factory=list)

    def add_child(self, record: "Record"):
        record.parent = self
        self.children.append(record)


class ComponentRecord(Record):
    id: ClassVar[int] = 1
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    library_reference: Optional[str] = Field(alias="libreference", default=None)
    design_item_id: Optional[str] = Field(alias="designitemid", default=None)
    description: str = Field(alias="componentdescription", default="")
    display_mode_count: Optional[int] = Field(alias="displaymodecount", default=None)
    part_count: int = Field(alias="partcount")
    refdes: str = "?"
    pins: Dict[str, "PinRecord"] = Field(default_factory=dict)
    orientation: int = Field(alias="orientation", default=0)
    source_library_name: str = Field(alias="sourcelibraryname")
    target_file_name: str = Field(alias="targetfilename")
    area_color: int = Field(alias="areacolor")
    color: int
    part_id_locked: bool = Field(alias="partidlocked", default=False)
    vault_guid: Optional[str] = Field(alias="vaultguid", default=None)
    item_guid: Optional[str] = Field(alias="itemguid", default=None)
    revision_guid: Optional[str] = Field(alias="revisionguid", default=None)
    symbol_vault_guid: Optional[str] = Field(alias="symbolvaultguid", default=None)
    symbol_item_guid: Optional[str] = Field(alias="symbolitemguid", default=None)
    symbol_revision_guid: Optional[str] = Field(alias="symbolrevisionguid", default=None)

    def add_child(self, record: "Record"):
        record.parent = self
        if isinstance(record, DesignatorRecord):
            assert self.refdes == "?", "Double refdes!"
            self.refdes = record.refdes
        elif isinstance(record, PinRecord):
            if self.current_part_id == record.owner_part_id:
                self.pins[record.designator] = record
        else:
            self.children.append(record)


class PinRecord(Record):
    id: ClassVar[int] = 2
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y", default=0)
    length: float = Field(alias="pinlength")
    pin_conglomerate: int = Field(alias="pinconglomerate")
    name: str = Field(alias="name", default="")
    designator: str = Field(alias="designator", default="")
    name_orientation: int = Field(alias="pinname_positionconglomerate", default=0)
    electrical: Optional[int] = None
    pin_propagation_delay: Optional[float] = None
    description: Optional[str] = None
    formal_type: Optional[int] = None  # ???
    swap_id_part: Optional[str] = None  # ???

    @computed_field
    @property
    def orientation(self) -> int:
        return self.pinconglomerate & 3

    @computed_field
    @property
    def angle(self) -> int:
        return 90 * self.orientation

    @computed_field
    @property
    def show_name(self) -> bool:
        return (self.pinconglomerate & 0x8) == 0x8

    @computed_field
    @property
    def show_designator(self) -> bool:
        return (self.pinconglomerate & 0x10) == 0x10

    @computed_field
    @property
    def angle_vec(self) -> List[int]:
        angle_vec_table = [[1, 0], [0, 1], [-1, 0], [0, -1]]
        return angle_vec_table[self.orientation]

    @computed_field
    @property
    def end_x(self) -> int:
        return self.x + (self.angle_vec[0] * self.length)

    @computed_field
    @property
    def end_y(self) -> int:
        return self.y + (self.angle_vec[1] * self.length)

    @computed_field
    @property
    def connection_point(self) -> Point:
        return Point(x=self.end_x, y=self.end_y)


class IEEESymbolRecord(Record):
    id: ClassVar[int] = 3


class LabelRecord(Record):
    id: ClassVar[int] = 4
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    text: str = Field(alias="text", default="")
    hidden: bool = Field(alias="is_hidden", default=False)
    color: int = Field(default=0)
    orientation: Optional[int] = None
    justification: Optional[int] = None
    font_id: int = Field(alias="fontid", default=1)


class BezierRecord(Record):
    id: ClassVar[int] = 5


class PolylineRecord(Record):
    id: ClassVar[int] = 6
    points: List[Point]
    width: int = Field(alias="linewidth", default=0)
    color: int = Field(default=0)
    start_shape: int = Field(alias="start_line_shape", default=0)
    end_shape: int = Field(alias="end_line_shape", default=0)
    shape_size: int = Field(alias="line_shape_size", default=0)
    line_style: Annotated[LineStyle, BeforeValidator(lambda v: int(v))] = Field(
        default=LineStyle.SOLID
    )

    @model_validator(mode="before")
    @classmethod
    def convert_points(cls, data):
        return convert_points(data)


class PolygonRecord(Record):
    id: ClassVar[int] = 7
    points: List[Point]
    width: int = Field(alias="linewidth", default=0)
    line_color: int = Field(alias="color", default=0)
    fill_color: int = Field(alias="area_color", default=0)

    @model_validator(mode="before")
    @classmethod
    def convert_points(cls, data):
        return convert_points(data)


class EllipseRecord(Record):
    id: ClassVar[int] = 8
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    radius_x: float = Field(alias="radius")
    radius_y: Optional[float] = Field(alias="secondary_radius", default=None)
    width: int = Field(alias="linewidth", default=1)
    line_color: int = Field(alias="color", default=0)
    fill_color: int = Field(alias="area_color", default=0)
    filled: bool = Field(alias="issolid", default=True)
    transparent: bool = False


class PiechartRecord(Record):
    id: ClassVar[int] = 9


class RoundedRectangleRecord(Record):
    id: ClassVar[int] = 10


class EllipticalArcRecord(Record):
    id: ClassVar[int] = 11
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    radius: float = Field(alias="radius")
    secondary_radius: float = Field(alias="secondaryradius")
    start_angle: float = Field(alias="startangle")
    end_angle: float = Field(alias="endangle")
    width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)


class ArcRecord(Record):
    id: ClassVar[int] = 12
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    radius: float = Field(alias="radius")
    start_angle: float = Field(alias="startangle", default=0.0)
    end_angle: float = Field(alias="endangle", default=360.0)
    width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)


class LineRecord(Record):
    id: ClassVar[int] = 13
    x1: float = Field(alias="location_x")
    x2: float = Field(alias="corner_x")
    y1: float = Field(alias="corner_y")
    y2: float = Field(alias="location_y")
    width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)


class RectangleRecord(Record):
    id: ClassVar[int] = 14
    left: float = Field(alias="location_x")
    right: float = Field(alias="corner_x")
    top: float = Field(alias="corner_y")
    bottom: float = Field(alias="location_y")
    line_color: int = Field(alias="color", default=0)
    fill_color: int = Field(alias="area_color", default=0)
    owner_display_mode: int = Field(alias="ownerpartdisplaymode", default=0)
    filled: bool = Field(alias="issolid", default=True)
    transparent: bool = Field(default=False)


class SheetSymbolRecord(Record):
    id: ClassVar[int] = 15
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    width: int = Field(alias="xsize")
    height: int = Field(alias="ysize")
    fill_color: int = Field(default=0)
    line_color: int = Field(default=0)


class SheetEntryRecord(Record):
    id: ClassVar[int] = 16
    name: str = Field(alias="name")
    distance_from_top: int = Field(alias="distancefromtop")
    font_id: int = Field(alias="textfontid")
    side: int = Field(alias="side", default=0)
    text_style: str = Field(alias="textstyle")
    color: int = Field(default=0)
    text_color: int = Field(alias="textcolor", default=0)
    fill_color: int = Field(alias="areacolor", default=0)
    harness_type: Optional[str] = Field(alias="harnesstype", default=None)
    arrow_kind: str = Field(alias="arrowkind")
    iotype: Optional[int] = Field(default=None)
    style: Optional[int] = Field(default=None)

class PowerPortRecord(Record):
    id: ClassVar[int] = 17
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)
    show_text: bool = Field(alias="show_net_name", default=False)
    font_id: int = Field(alias="fontid", default=1)
    text: str = Field(alias="text", default="")
    style: Annotated[Style, BeforeValidator(lambda v: int(v))]
    justification: int = Field(alias="orientation", default=0)
    is_off_sheet_connector: bool = Field(alias="iscrosssheetconnector", default=False)


class PortRecord(Record):
    id: ClassVar[int] = 18
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    width: int = Field(alias="width")
    height: int = Field(alias="height")
    border_color: int = Field(default=0)
    fill_color: int = Field(default_factory=lambda: int(16777215))
    color: int = Field(alias="textcolor", default_factory=lambda: int(0))
    text: str = Field(alias="name", default="")
    iotype: int = Field(alias="iotype", default=0)
    orientation: int = Field(default=0)

    @field_validator("orientation")
    @classmethod
    def set_orientation(cls, v, info):
        # Would need access to "style" field and bit shifting logic
        return v


class NoERCRecord(Record):
    id: ClassVar[int] = 22
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)
    orientation: int = Field(alias="orientation", default=0)
    symbol: str = Field(alias="symbol")
    active: bool = Field(alias="isactive")
    suppress_all: bool = Field(alias="suppressall")


class NetLabelRecord(Record):
    id: ClassVar[int] = 25
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)
    text: str = Field(alias="text", default="")
    orientation: int = Field(alias="orientation", default=0)
    justification: int = Field(alias="justification", default=0)
    font_id: int = Field(alias="fontid", default=1)

    @computed_field
    @property
    def point(self) -> Point:
        return Point(x=self.x, y=self.y)


class BusRecord(Record):
    id: ClassVar[int] = 26
    points: List[Point] = Field(default_factory=list)
    color: int = Field(default=0)
    width: int = Field(default=0)


class WireRecord(Record):
    id: ClassVar[int] = 27
    points: List[Point]
    net: Optional[Any] = None
    color: int = Field(default=0)
    width: int = Field(alias="linewidth")

    @model_validator(mode="before")
    @classmethod
    def convert_points(cls, data):
        return convert_points(data)

    def on(self, point: Point) -> bool:
        if not self.points:
            return False
        # Check if point lies on any axis-aligned segment in the wire polyline
        for i in range(len(self.points) - 1):
            p1 = self.points[i]
            p2 = self.points[i + 1]
            if p1.x == p2.x:  # vertical
                if point.x == p1.x and min(p1.y, p2.y) <= point.y <= max(p1.y, p2.y):
                    return True
            elif p1.y == p2.y:  # horizontal
                if point.y == p1.y and min(p1.x, p2.x) <= point.x <= max(p1.x, p2.x):
                    return True
        return False


class TextFrameRecord(Record):
    id: ClassVar[int] = 28
    left: float = Field(alias="location_x")
    bottom: float = Field(alias="location_y")
    right: float = Field(alias="corner_x")
    top: float = Field(alias="corner_y")
    border_color: int = Field(default=0)
    text_color: int = Field(alias="textcolor", default_factory=lambda: int(0))
    fill_color: int = Field(alias="areacolor", default=16777215)
    text: str = Field(alias="text", default="")
    orientation: int = Field(alias="orientation", default=0)
    alignment: int = Field(alias="alignment", default=0)
    show_border: bool = Field(alias="showborder", default=False)
    transparent: bool = Field(default=True)
    text_margin: int = Field(alias="textmargin", default=2)
    word_wrap: bool = Field(alias="wordwrap", default=False)
    font_id: int = Field(alias="fontid")


class JunctionRecord(Record):
    id: ClassVar[int] = 29
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)


class ImageRecord(Record):
    id: ClassVar[int] = 30
    left: float = Field(alias="location_x")
    bottom: float = Field(alias="location_y")
    right: float = Field(alias="corner_x")
    top: float = Field(alias="corner_y")
    keep_aspect: bool = Field(default=False)
    embedded: bool = Field(alias="embedimage", default=False)
    filename: str = Field(alias="file_name")


class SheetRecord(Record):
    id: ClassVar[int] = 31

    SHEET_SIZES: ClassVar[List[List[int]]] = [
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

    grid_size: int = Field(alias="visiblegridsize", default=10)
    show_grid: bool = Field(default=True)
    areacolor: int = Field(default=0)
    width: int = Field(default=0)
    height: int = Field(default=0)
    fonts: Dict[int, Dict[str, Any]] = Field(default_factory=dict)

    # def __init__(self, record):
    #     super().__init__(record, self.id)

    #     self.grid_size = self.get("visiblegridsize", int, 10)
    #     self.show_grid = self.get("visiblegridon", str, "") != "F"
    #     self.areacolor = int(self.get("areacolor", int, 0))

    #     if self.get("usecustomsheet") == "T":
    #         self.width = self.get("customx", int)
    #         self.height = self.get("customy", int)
    #     else:
    #         paper_size = self.get("sheetstyle", int, 0)
    #         self.width = self.SHEET_SIZES[paper_size][0]
    #         self.height = self.SHEET_SIZES[paper_size][1]

    #     f = 1
    #     self.fonts = {}
    #     while self.parameters.get(f"fontname{f}"):
    #         name = self.parameters[f"fontname{f}"]
    #         size = self.get(f"size{f}", int, 12)
    #         bold = self.get(f"bold{f}", str, "") == "T"
    #         italics = self.get(f"italics{f}", str, "") == "T"
    #         self.fonts[f] = {
    #             name: name,
    #             size: size,
    #             bold: bold,
    #             italics: bold,
    #         }
    #         f += 1


class SheetNameRecord(Record):
    id: ClassVar[int] = 32
    x: float = Field(alias="location_x", default=0)
    y: float = Field(alias="location_y", default=0)
    color: int = Field(default=0)
    text: str = Field(alias="text", default="")
    font_id: int = Field(alias="fontid", default=1)


class SheetFilenameRecord(Record):
    id: ClassVar[int] = 33
    x: float = Field(alias="location_x", default=0)
    y: float = Field(alias="location_y", default=0)
    color: int = Field(default=0)
    text: str = Field(alias="text", default="")
    font_id: int = Field(alias="fontid", default=1)


class DesignatorRecord(Record):
    id: ClassVar[int] = 34
    x: float = Field(alias="location_x", default=0)
    y: float = Field(alias="location_y", default=0)
    name: str
    read_only: bool = Field(alias="read_only_state", default=False)
    color: int = Field(default=0)
    hidden: bool = Field(alias="is_hidden", default=False)
    text: str = Field(alias="text", default="")
    mirrored: bool = Field(alias="is_mirrored", default=False)
    orientation: int = Field(alias="orientation", default=0)
    font_id: int = Field(alias="fontid")

    @computed_field
    @property
    def refdes(self) -> str:
        # Return text if parent is only 1 part (docs say partcount = parts + 1)
        if not self.parent or self.parent.part_count == 2:
            return self.text.strip()

        if 0 < self.parent.current_part_id <= 26:
            letter = chr(self.parent.current_part_id + ord("A") - 1)
            return f"{self.text.strip()}{letter}"
        elif self.parent.current_part_id > 26:
            return f"{self.text.strip()}[{self.parent.current_part_id}]"
        return self.text.strip()


class BusEntryRecord(Record):
    id: ClassVar[int] = 37
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    corner_x: float = Field(alias="corner_x")
    corner_y: float = Field(alias="corner_y")
    width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)


class TemplateFileRecord(Record):
    id: ClassVar[int] = 39


class ParameterRecord(Record):
    id: ClassVar[int] = 41
    x: float = Field(alias="location_x", default=0)
    y: float = Field(alias="location_y", default=0)
    color: int = Field(default=0)
    name: str = Field(alias="name", default="")
    text: str = Field(alias="text", default="")
    hidden: bool = Field(alias="ishidden", default=False)
    mirrored: bool = Field(alias="ismirrored", default=False)
    orientation: int = Field(alias="orientation", default=0)
    font_id: int = Field(alias="fontid")
    read_only: bool = Field(alias="read_only_state", default=False)


class WarningSignRecord(Record):
    id: ClassVar[int] = 43
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)
    name: str


class ImplementationListRecord(Record):
    id: ClassVar[int] = 44


class ImplementationRecord(Record):
    id: ClassVar[int] = 45
    current: bool = Field(alias="is_current", default=False)
    description: Optional[str] = None
    model_name: str = Field(alias="modelname")
    model_type: str = Field(alias="modeltype")


class ImplementationPinAssociationRecord(Record):
    id: ClassVar[int] = 46


class ImplementationPinRecord(Record):
    id: ClassVar[int] = 47
    pin_name: str = Field(alias="desintf")


class ImplementationParameterListRecord(Record):
    id: ClassVar[int] = 48


class HarnessConnectorRecord(Record):
    id: ClassVar[int] = 215
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    width: int = Field(alias="xsize")
    height: int = Field(alias="ysize")
    line_width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)
    area_color: int = Field(alias="areacolor", default=0)
    primary_connection_position: int = Field(alias="primaryconnectionposition")
    harness_connector_side: int = Field(alias="harnessconnectorside", default=0)


class HarnessEntryRecord(Record):
    id: ClassVar[int] = 216
    distance_from_top: int = Field(alias="distancefromtop", default=1)
    color: int = Field(default=7354880)
    area_color: int = Field(alias="areacolor", default=8454143)
    text_color: int = Field(alias="textcolor", default=7354880)
    font_id: int = Field(alias="textfontid", default=1)
    text_style: str = Field(alias="textstyle")
    name: str = Field(alias="name")


class HarnessTypeRecord(Record):
    id: ClassVar[int] = 217
    owner_index_additional_list: bool = Field(
        alias="ownerindexadditionallist", default=False
    )
    x: float = Field(alias="location_x")
    y: float = Field(alias="location_y")
    color: int = Field(default=0)
    font_id: int = Field(alias="fontid", default=1)
    text: str = Field(alias="text", default="")


class SignalHarnessRecord(Record):
    id: ClassVar[int] = 218
    line_width: int = Field(alias="linewidth", default=1)
    color: int = Field(default=0)
    points: List[Point]

    @model_validator(mode="before")
    @classmethod
    def convert_points(cls, data):
        return convert_points(data)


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
    BusEntryRecord,
    TemplateFileRecord,
    ParameterRecord,
    WarningSignRecord,
    ImplementationListRecord,
    ImplementationRecord,
    ImplementationPinAssociationRecord,
    ImplementationPinRecord,
    ImplementationParameterListRecord,
    HarnessConnectorRecord,
    HarnessEntryRecord,
    HarnessTypeRecord,
    SignalHarnessRecord,
]

RECORD_MAP = {rtype.id: rtype for rtype in RECORD_TYPES}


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
