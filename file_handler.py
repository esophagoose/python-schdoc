import logging
from typing import Any, Dict, Tuple
import zlib

import olefile

from pydantic import alias_generators
logging.basicConfig(level=logging.INFO)

EXPECTED_DIRECTORIES = {"Storage", "Additional", "FileHeader"}

FRAC_SCALAR = 10_000


def handle_utf8_entries(key, value, records) -> bool:
    removed = False
    utf8_key = key.split("%utf8%")
    if len(utf8_key) > 1:
        utf8_value = value.encode('cp1252').decode('utf8')
        records[utf8_key[1]] = utf8_value
        removed = True
    return removed

def handle_fractional_entries(key, value, records) -> bool:
    removed = False
    frac_key = key.split("_frac")
    if len(frac_key) > 1:
        frac_value = int(value) / FRAC_SCALAR
        records[frac_key[0]] = float(records[frac_key[0]]) + frac_value
        removed = True
    return removed

def _parse_record(record: str) -> Tuple[int, Dict[str, Any]]:
    record_dict = {}
    removed_keys = ["record"]
    record = record[1:] if record.startswith("|") else record
    for param in record.strip().split("|"):
        if not param:
            continue
        key, value = param.split("=", 1)
        key = alias_generators.to_snake(key).replace(".", "_")
        record_dict[key] = value
    for key, value in record_dict.items():
        if any([
            handle_utf8_entries(key, value, record_dict),
            handle_fractional_entries(key, value, record_dict),
        ]):
            removed_keys.append(key)
    record_dict["id"] = int(record_dict["record"])
    for key in removed_keys:
        del record_dict[key]
    return record_dict


class AltiumFileHandler:
    def __init__(self):
        self.name = None
        self.sheet = None
        self.content = None
        self.storage = None
        self.additional = None
        self.records = []
        self.files = {}

    def check_header(self, header: str) -> bool:
        return "Protel for Windows - Schematic Capture Binary File" in header

    @classmethod
    def read(cls, path: str):
        return cls()._read_schdoc(path)

    def _read_schdoc(self, path):
        self.name = path.split("/")[-1].upper()
        with open(path, "rb") as datastream:
            ole = olefile.OleFileIO(datastream)
            self.content = ole.openstream("FileHeader").read()
            self.storage = ole.openstream("Storage").read()
            self.additional = ole.openstream("Additional").read()
            records = self.read_block(self.content)
            records += self.read_block(self.additional)
            self.files = self.read_storage(self.storage)
            self.records = [_parse_record(r) for r in records]

            directories = set(["".join(dir) for dir in ole.listdir()])
            if directories - EXPECTED_DIRECTORIES:
                diff = directories - EXPECTED_DIRECTORIES
                logging.warn(f"Extra OLE file streams - didn't expect: {diff}")
            logging.info(f"Finished reading in {self.name}")
        return self

    def write(self):
        binary = bytearray()
        # create header
        for record in self.records:
            raw_record = record.serialize().encode("cp1252")
            payload_size = len(raw_record).to_bytes(2, "little")
            binary += payload_size
            binary += 0  # Padding
            binary += 0  # Data type
            binary += raw_record
            binary += 0  # Null terminator

    def read_block(self, data):
        blocks = []
        streamer = DataStreamer(data)
        while not streamer.eof():
            payload_size = streamer.read_int(2)
            assert streamer.read_int(1) == 0, "Bad pad in header"
            assert streamer.read_int(1) == 0, "Bad type in header"
            payload = streamer.read(payload_size)
            assert payload[-1] == 0, "Invalid ending byte"
            blocks.append(payload[:-1].decode('cp1252'))
        if self.check_header(blocks[0]):
            return blocks[1:]
        return blocks

    def read_storage(self, data):
        streamer = DataStreamer(data)
        payload_size = streamer.read_int(2)
        assert streamer.read_int(1) == 0, "Bad pad in header"
        assert streamer.read_int(1) == 0, "Bad type in header"
        header = streamer.read(payload_size)
        if b"|HEADER=Icon storage" not in header or header[-1] != 0:
            raise ValueError(f"Invalid header: {header}")

        # Read in data
        images = {}
        while not streamer.eof():
            streamer.read_int(2)  # payload size; not used
            if streamer.read_int(1) == 0:
                logging.warning("Bad padding found!")
            if streamer.read_int(1) == 1:
                logging.warning("Bad type found!")
            if streamer.read_int(1) == 0xD0:
                logging.warning("Bad magic value found!")
            filename_length = streamer.read_int(1)
            filename = streamer.read(filename_length)
            compressed_size = streamer.read_int(4)
            image = zlib.decompress(streamer.read(compressed_size))
            images[filename] = image
        return images


class DataStreamer:
    def __init__(self, data) -> None:
        self.data = data
        self.pos = 0

    def read(self, length) -> bytes:
        self.pos += length
        return self.data[self.pos - length : self.pos]

    def read_int(self, length) -> int:
        return int.from_bytes(self.read(length), "little")

    def eof(self) -> bool:
        return self.pos + 1 >= len(self.data)
