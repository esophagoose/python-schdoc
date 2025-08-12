import logging
from typing import Dict, List, Set, Optional, Union

import file_handler
import records as types
from pydantic.alias_generators import to_snake

logging.basicConfig(level=logging.INFO)

EXPECTED_DIRECTORIES = {"Storage", "Additional", "FileHeader"}

END_TERMINATION_TYPES = [types.PowerPortRecord, types.JunctionRecord]
DUAL_END_TERMINATION_TYPES = [types.WireRecord]

result = {
    "VBUS": [
        "C3.1",
        "C4.1",
        "C5.2",
        "D1.2",
        "D6.2",
        "J1.VBUS",
        "P1.5",
        "U1A.REGIN",
        "U1A.VBUS",
    ],
    "GND": [
        "C1.2",
        "C2.2",
        "C3.2",
        "C4.2",
        "C5.1",
        "D1.1",
        "D2.1",
        "D3.1",
        "D4.1",
        "D5.1",
        "D6.1",
        "D7.1",
        "J1.GND" "J1.Shield",
        "P1.2",
        "U1A.GND",
    ],
    "VDD": ["C1.1", "C2.1", "D7.2", "P1.1", "U1A.VDD"],
    "UnknownNet<27>": ["D4.2", "P1.4", "U1A.RXD"],
    "UnknownNet<28>": ["D5.2", "P1.3", "U1A.TXD"],
    "DATA_N": ["D2.2", "J1.D-", "U1A.D-"],
    "DATA_P": ["D3.2", "J1.D+", "U1A.D+"],
}


class Net:
    def __init__(self, name: str) -> None:
        self.name = name
        self.connections: Set[types.Record] = set()
        self.points: List[List[Dict[str, float]]] = []

    def __repr__(self) -> str:
        return f"Net<{self.name}:{len(self.connections)}>"

    def add(self, item: types.Record):
        item.net = self
        if isinstance(item, types.PinRecord):
            item = f"{item.parent.refdes}.{item.name}"
        self.connections.add(item)
        return self

    def merge(self, net: "Net"):
        if not net:
            return self
        self.connections.update(net.connections)
        self.points.extend(net.points)
        return self


class NetContainer:
    def __init__(self) -> None:
        self.nets: Dict[Net] = {}

    def generate_net(self, name: str):
        self.nets[name] = Net(name)
        return self.nets[name]

    def rename(self, old_name: str, new_name: str) -> Net:
        old_net = self.nets.pop(old_name)
        self.nets.setdefault(new_name, old_net).merge(old_net)
        self.nets[new_name].name = new_name
        return self.nets[new_name]

    def merge(self, net_1: Optional[Net], net_2: Optional[Net]) -> Net:
        if not net_1 and not net_2:
            raise ValueError("Cannot merge two nets of type: None!")
        elif not net_1 or not net_2:
            valid_net = (net_1 or net_2)
            self.nets.setdefault(valid_net.name, valid_net).merge(valid_net)
            return self.nets[valid_net.name]
        elif net_1 == net_2:
            return self.nets[net_1.name]
        else:
            all_nets = (net_1, net_2)
            nets = [n for n in all_nets if not n.name.startswith("UnknownNet")]
            nets = nets or [net_1]
            valid_net = sorted(nets, key=lambda n: n.name)[0]
            other = all_nets[1 - all_nets.index(valid_net)]
            return self.rename(other.name, valid_net.name)

class AltiumSchematic:
    def __init__(self):
        self.name = None
        self.sheet = None
        self.nets = NetContainer()
        self.records = types.RecordStorage()
        self.file_handler = None

    def __str__(self) -> str:
        return f"Schematic<{self.name}>"

    def __repr__(self) -> str:
        return f"Schematic<{self.name}>"

    def check_header(self, header: str) -> bool:
        return "Protel for Windows - Schematic Capture Binary File" in header

    def read(self, path: str):
        self.file_handler = file_handler.AltiumFileHandler.read(path)

        # Parse records
        for i, record_dict in enumerate(self.file_handler.records):
            record_dict["index"] = i
            record = types.RECORD_MAP[record_dict["id"]](**record_dict)
            self.records.add(record)
        return self.handle_records()

    def handle_records(self):
        # Find the schematic sheet record
        sheets = self.records.get_by_type(types.SheetRecord)
        assert len(sheets) == 1, "There should only be one sheet!"
        self.sheet = sheets[0]

        # Build all parent / child relationships
        for record in self.records:
            if (
                record.owner_index is None and isinstance(record, types.ParameterRecord)
            ) or record.owner_index == (self.sheet.index + 1):
                self.sheet.children.append(record)
            elif record.owner_index is not None:
                self.records[record.owner_index].add_child(record)

        # Get component list now that reference designators are set
        self.components = {
            c.refdes: c for c in self.records.get_by_type(types.ComponentRecord)
        }

        # Connect wires
        connections = {}
        for junction in self.records.get_by_type(types.JunctionRecord):
            point = types.Point(x=junction.x, y=junction.y)
            connections[point] = []
            for wire in self.records.get_by_type(types.WireRecord):
                if wire.on(point):
                    connections[point].append(list(wire.points))
                    wire.points = []

        # Build netlist
        matches: Dict[str, Set] = {}
        for rtype in END_TERMINATION_TYPES:
            for record in self.records.get_by_type(rtype):
                point = types.Point(x=record.x, y=record.y)
                matches.setdefault(point, set()).add(record)
        for record in self.records.get_by_type(types.WireRecord):
            if not record.points:
                continue
            for point in [record.points[0], record.points[-1]]:
                matches.setdefault(point, set()).add(record)
        for wire_list in connections.values():
            for wire in wire_list:
                for point in [wire[0], wire[-1]]:
                    matches.setdefault(point, set()).add(record)



        for component in self.records.get_by_type(types.ComponentRecord):
            for pin in component.pins.values():
                point = types.Point(x=pin.x, y=pin.y)
                matches.setdefault(point, set()).add(pin)

        for i, items in enumerate(matches.values()):
            net = self.nets.generate_net(f"UnknownNet<{i}>")
            print(f"\nMADE: UnknownNet<{i}>: {items}")
            print("="*50)
            for record in items:
                print(f"    --> record:{record}  net:{net}  record_net:{getattr(record, "net", "None")}")
                if isinstance(record, types.PowerPortRecord):
                    net = self.nets.rename(net.name, record.text)
                elif isinstance(record, types.PinRecord):
                    net.add(record)
                elif isinstance(record, types.WireRecord):
                    net = self.nets.merge(record.net, net)
                    record.net = net
                elif isinstance(record, types.JunctionRecord):
                    for wire in self.records.get_by_type(types.WireRecord):
                        pt = types.Point(x=wire.x, y=wire.y)
                        # if wire.on(pt):
                        #     net = wire.net = self.nets.merge(wire.net, net)

        for net_label in self.records.get_by_type(types.NetLabelRecord):
            for wire in self.records.get_by_type(types.WireRecord):
                if wire.on(net_label.point):
                    wire.net = self.nets.rename(wire.net.name, net_label.text)
        for name, net in self.nets.nets.items():
            if net.connections and len(net.connections) > 1:
                if result.get(name) == sorted(net.connections):
                    print(name, "PASSED")
                else:
                    print(name, net.name, sorted(net.connections))
        return self
