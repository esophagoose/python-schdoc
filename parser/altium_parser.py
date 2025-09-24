from typing import List, Set

import schdoc

import models.records as types

# s = schdoc.SchDoc().read("./example/USBDevice.SchDoc")
s = schdoc.AltiumSchematic().read("./USBUART-001-RevA/USBUART-001.SchDoc")


from dataclasses import dataclass
from typing import Dict, List


@dataclass
class Net:
    name: str
    connections: Set[types.Record]
    points: List[List[Dict[str, float]]]

    def merge(self, net: "Net"):
        self.connections.update(net.connections)
        self.points.extend(net.points)
        return self

    def within(self, x, y):
        for points in self.points:
            if len(points) == 1:
                return x == points[0].x and y == points[0].y
            for i in range(0, len(points) - 1):
                p1, p2 = points[i : i + 2]
                valid_x = min(p1.x, p2.x) <= x <= max(p1.x, p2.x)
                valid_y = min(p1.y, p2.y) <= y <= max(p1.y, p2.y)
                if valid_x and valid_y:
                    return True
        return False


@dataclass
class NetContainer:
    nets: List[Net]

    def add_net(self, net: Net):
        self.nets.append(net)

    def find_net_by_name(self, name: str) -> Net:
        for net in self.nets:
            if net.name == name:
                return net
        return None

    def merge_nets(self, net1: Net, net2: Net):
        net1.merge(net2)
        self.nets.remove(net2)

    def find_net_by_point(self, x: float, y: float) -> Net:
        for net in self.nets:
            if net.within(x, y):
                return net
        return None


END_TERMINATION_TYPES = [types.PowerPortRecord, types.PinRecord, types.JunctionRecord]
DUAL_END_TERMINATION_TYPES = [types.WireRecord]


def parse():
    matches = {}
    for type in END_TERMINATION_TYPES:
        for record in s.records[type]:
            pt = record.get_connection_point()
            if pt not in matches:
                matches[pt] = []
            matches[pt].append(record)
    for type in DUAL_END_TERMINATION_TYPES:
        for record in s.records[type]:
            for pt in [record.points[0], record.points[-1]]:
                if pt not in matches:
                    matches[pt] = []
                matches[pt].append(record)
    for k, v in matches.items():
        if len(v) <= 1:
            continue
        print(k, v)

    print("=" * 52)

    nets = {}
    for i, items in enumerate(matches.values()):
        net = Net(f"UnknownNet<{i}>", set(), [])
        add_net = True
        for record in items:
            if isinstance(record, types.PowerPortRecord):
                net.name = record.text
            elif isinstance(record, types.PinRecord):
                net.connections.add(f"{record.parent.refdes}.{record.designator}")
            elif isinstance(record, types.WireRecord):
                if not record.net:
                    record.net = net
                else:
                    if net.name in nets:
                        del nets[net.name]
                    net = record.net.merge(net)
            elif isinstance(record, types.JunctionRecord):
                for wire in s.records[types.WireRecord]:
                    pt = record.get_connection_point()
                    if wire.on(pt) and pt not in (wire.points[0], wire.points[-1]):
                        if not wire.net:
                            wire.net = net
                        else:
                            net = wire.net.merge(net)

        if add_net:
            if net.name in nets:
                nets[net.name].merge(net)
                continue
            nets[net.name] = net

    for net_label in s.records[types.NetLabelRecord]:
        for wire in s.records[types.WireRecord]:
            if wire.on(net_label.point):
                wire.net.name = net_label.text
    for net in nets.values():
        if net.connections and len(net.connections) > 1:
            print(net.name, sorted(net.connections))
    return matches, list(nets.values())
