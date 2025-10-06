#!/usr/bin/env python3
# csv_to_xml.py
import argparse
import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any, List, Union

# ---- Types for clarity ----
ElementSpec = Dict[str, Any]
HierarchySpec = Dict[str, Any]

def load_hierarchy(path: Path) -> HierarchySpec:
    with path.open("r", encoding="utf-8") as f:
        spec = json.load(f)

    # Basic validation & defaults
    if "root" not in spec or not spec["root"]:
        raise ValueError("Hierarchy JSON must include a non-empty 'root' string.")
    spec.setdefault("groups", [])
    if "row" not in spec or "tag" not in spec["row"]:
        raise ValueError("Hierarchy JSON must include 'row' with a 'tag', e.g. {'row': {'tag': 'Item'}}")
    spec["row"].setdefault("attributes", [])
    spec["row"].setdefault("elements", [])
    for g in spec["groups"]:
        if "by" not in g:
            raise ValueError("Each group must include a 'by' field naming the CSV column to group by.")
        g.setdefault("tag", g["by"])           # default tag name = column name
        g.setdefault("attr_name", "name")      # attribute name to hold the grouping value
    spec.setdefault("pretty", True)
    return spec


def indent(elem: ET.Element, level: int = 0) -> None:
    """Pretty-print in-place (ElementTree recipe)."""
    i = "\n" + level * "  "
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = i + "  "
        for child in elem:
            indent(child, level + 1)
        if not elem.tail or not elem.tail.strip():
            elem.tail = i
    else:
        if level and (not elem.tail or not elem.tail.strip()):
            elem.tail = i


def find_child_by_attr(parent: ET.Element, tag: str, attr: str, value: str) -> Union[ET.Element, None]:
    for child in parent.findall(tag):
        if child.get(attr) == value:
            return child
    return None


def coerce_elements_list(elems: List[Union[str, Dict[str, str]]]) -> List[Dict[str, str]]:
    """
    Normalize the 'elements' list so each entry is a dict: {'tag': <xml_tag>, 'column': <csv_column>}
    Accepts strings (imply tag == column) or dicts with 'tag' and 'column'.
    """
    normalized = []
    for e in elems:
        if isinstance(e, str):
            normalized.append({"tag": e, "column": e})
        elif isinstance(e, dict) and "tag" in e and "column" in e:
            normalized.append({"tag": e["tag"], "column": e["column"]})
        else:
            raise ValueError("Each 'elements' item must be a string or a dict with 'tag' and 'column'.")
    return normalized


def build_xml(csv_path: Path, spec: HierarchySpec) -> ET.ElementTree:
    root_tag = spec["root"]
    groups: List[Dict[str, str]] = spec["groups"]
    row_spec: ElementSpec = spec["row"]

    # Normalize row elements mapping
    row_elements = coerce_elements_list(row_spec.get("elements", []))
    row_tag = row_spec["tag"]
    row_attrs: List[str] = row_spec.get("attributes", [])

    root = ET.Element(root_tag)

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing_from_header = set()

        for i, row in enumerate(reader, start=1):
            parent = root

            # Walk/create group levels
            for g in groups:
                by_col = g["by"]
                tag = g["tag"]
                attr_name = g["attr_name"]
                if by_col not in row:
                    missing_from_header.add(by_col)
                    value = ""
                else:
                    value = "" if row[by_col] is None else str(row[by_col])

                # Find or create node for this group value
                node = find_child_by_attr(parent, tag, attr_name, value)
                if node is None:
                    node = ET.SubElement(parent, tag)
                    node.set(attr_name, value)
                parent = node

            # Create the row leaf element
            leaf = ET.SubElement(parent, row_tag)

            # Set attributes on the row element
            for attr in row_attrs:
                if attr in row:
                    leaf.set(attr, "" if row[attr] is None else str(row[attr]))
                else:
                    missing_from_header.add(attr)

            # Create child elements for the row element
            for e in row_elements:
                col = e["column"]
                tag = e["tag"]
                if col in row:
                    value = "" if row[col] is None else str(row[col])
                    sub = ET.SubElement(leaf, tag)
                    sub.text = value
                else:
                    missing_from_header.add(col)

        if missing_from_header:
            sys.stderr.write(
                "[warning] The following columns referenced in the hierarchy or row spec "
                f"were not found in the CSV header: {sorted(missing_from_header)}\n"
            )

    tree = ET.ElementTree(root)
    if spec.get("pretty", True):
        indent(root)
    return tree


def main():
    parser = argparse.ArgumentParser(
        description="Convert a CSV file to XML using a JSON hierarchy definition."
    )
    parser.add_argument("csv", type=Path, help="Path to the input CSV file")
    parser.add_argument("hierarchy", type=Path, help="Path to JSON hierarchy definition")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output XML file (default: stdout)")
    args = parser.parse_args()

    spec = load_hierarchy(args.hierarchy)
    tree = build_xml(args.csv, spec)

    if args.output:
        tree.write(args.output, encoding="utf-8", xml_declaration=True)
    else:
        # Write to stdout
        sys.stdout.write('<?xml version="1.0" encoding="utf-8"?>\n')
        sys.stdout.write(ET.tostring(tree.getroot(), encoding="unicode"))


if __name__ == "__main__":
    main()



