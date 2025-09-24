"""
Record information comes as vertical bars (|) separated key-value pairs.
This module parses the record information into a dictionary and sanitizes the data
"""

from typing import Any, Dict, Optional, Tuple

import pydantic.alias_generators as alias_generators

FRAC_SCALAR = 10_000


def _split_data_and_convert_to_snake(data: str) -> Dict[str, Any]:
    record_dict = {}
    for param in data.strip().split("|"):
        if not param:
            continue
        key, value = param.split("=", 1)
        key = alias_generators.to_snake(key).replace(".", "_")
        record_dict[key] = value
    return record_dict


def _handle_utf8_entries(key, value, records) -> Tuple[Optional[str], Optional[str]]:
    utf8_key = key.split("%utf8%")
    if len(utf8_key) > 1:
        utf8_value = value.encode("cp1252").decode("utf8")
        records[utf8_key[1]] = utf8_value
        return None, key
    return None, None


def _handle_fractional_entries(
    key, value, records
) -> Tuple[Optional[str], Optional[str]]:
    frac_key = key.split("_frac")
    if len(frac_key) > 1:
        whole_value = int(records.get(frac_key[0], 0))
        frac_value = int(value) / FRAC_SCALAR
        if frac_key[0] not in records:
            added = (frac_key[0], whole_value + frac_value)
            return added, key
        records[frac_key[0]] = whole_value + frac_value
        return None, key
    return None, None


def parse(record_block: str) -> Tuple[int, Dict[str, Any]]:
    record = _split_data_and_convert_to_snake(record_block)
    record["id"] = int(record["record"])
    keys_to_add = []
    keys_to_remove = ["record"]
    for key, value in record.items():
        for func in [_handle_utf8_entries, _handle_fractional_entries]:
            added, removed = func(key, value, record)
            if added:
                keys_to_add.append(added)
            if removed:
                keys_to_remove.append(removed)
    for key in keys_to_remove:
        del record[key]
    for key, value in keys_to_add:
        record[key] = value
    return record
