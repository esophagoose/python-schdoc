# Altium Parser Pipeline

This directory contains the core processing pipeline for parsing Altium schematic files (.schdoc).

## Overview

The pipeline processes Altium schematic files through several stages:

1. **File Reading** (`parser/pipeline/altium_ole_handler.py`) - Extracts data from OLE compound documents
2. **Record Parsing** (`parser/pipeline/record_parser.py`) - Converts raw record blocks into python dictionaries
3. **Model Creation** (`models/records.py`) - Parses the dictionaries into structured data using Pydantic models
4. **Schematic Processing** (`parser/schdoc.py`) - Builds complete schematic representation with nets and connections

## Components

### AltiumFileHandler (`altium_ole_handler.py`)
- Reads OLE compound document structure from .schdoc files
- Extracts FileHeader, Storage, and Additional streams
- Handles binary data decompression and block parsing
- Returns raw record strings for further processing

### Record Parser (`record_parser.py`)
- Parses pipe-delimited key-value pairs from raw record strings
- Converts CamelCase keys to snake_case format
- Handles special data types:
  - UTF-8 encoded strings (marked with `%utf8%`)
  - Fractional values (marked with `_frac` suffix)
- Returns structured dictionaries with sanitized data

### Pydantic Models (`../../models/records.py`)
- Defines Pydantic models for each Altium record type (e.g., `FileHeader`, `Record`, `Wire`, `Port`)
- Validates and normalizes parsed dictionaries
- Provides typed accessors and helpers for downstream processing

### Schematic Processor (`../schdoc.py`)
- Orchestrates the pipeline to produce a high-level schematic representation
- Builds connectivity: nets, component pins, ports, and wire relationships
- Resolves references across pages/rooms where applicable

## Data Flow

1. Read `.SchDoc` as an OLE container and extract record streams
2. Parse each record stream into a dictionary with normalized keys/values
3. Validate dictionaries into Pydantic models
4. Aggregate models into schematic-level structures (nets, components, connectivity)
