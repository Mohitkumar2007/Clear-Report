"""Conservative grouping for source-verified, explicitly comparable lab results."""

import re
from collections import defaultdict
from datetime import date

from app.schemas.dashboard import ComparisonPoint, ComparisonSeries, SourceLink

_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


def comparable_series(observations: list[dict], source_links: dict[str, SourceLink]):
    """Return groups only when exact analyte, unit and printed context agree.

    No synonym expansion, unit conversion, date guessing or missing-context
    substitution is allowed here. Input rows must already be scoped to current
    documents and have valid source lineage.
    """
    groups: dict[tuple, list[tuple[date, dict, SourceLink]]] = defaultdict(list)
    for row in observations:
        if row.get("review_status") != "verified":
            continue
        test, unit = row.get("raw_test_name"), row.get("unit_raw")
        lab, specimen, context, method, report_date = (
            row.get("lab_or_facility_raw"), row.get("specimen_raw"), row.get("context_raw"),
            row.get("method_raw"), row.get("report_date_raw"))
        source = source_links.get(row.get("source_id"))
        raw_value = row.get("value_raw")
        if not all(isinstance(value, str) and value.strip() for value in
                   (test, unit, lab, specimen, context, report_date, raw_value)) or source is None:
            continue
        try:
            parsed_date = date.fromisoformat(report_date.strip())
        except ValueError:
            continue
        if parsed_date.isoformat() != report_date.strip() or not _NUMBER.fullmatch(raw_value.strip()):
            continue
        numeric = row.get("numeric_value")
        try:
            if numeric is None or float(numeric) != float(raw_value.strip()):
                continue
        except (TypeError, ValueError):
            continue
        key = (" ".join(test.casefold().split()), " ".join(unit.split()),
               " ".join(lab.casefold().split()), " ".join(specimen.casefold().split()),
               " ".join(context.casefold().split()),
               " ".join(method.casefold().split()) if isinstance(method, str) else method)
        groups[key].append((parsed_date, row, source))

    results = []
    for entries in groups.values():
        # At most one observation per report document; duplicates are ambiguous.
        docs: dict[str, list] = defaultdict(list)
        for entry in entries:
            docs[entry[1]["document_id"]].append(entry)
        if len(docs) < 2 or any(len(values) != 1 for values in docs.values()):
            continue
        ordered = sorted((values[0] for values in docs.values()), key=lambda item: item[0])
        ranges = [entry[1].get("reference_range_raw") for entry in ordered]
        same_range = ranges[0] if ranges and ranges[0] and all(value == ranges[0] for value in ranges) else None
        results.append(ComparisonSeries(
            test_name_as_written=ordered[0][1]["raw_test_name"],
            unit_as_written=unit,
            lab_as_written=ordered[0][1]["lab_or_facility_raw"],
            specimen_as_written=ordered[0][1]["specimen_raw"],
            points=[ComparisonPoint(report_date_as_written=entry[0].isoformat(),
                                   value_as_written=entry[1]["value_raw"],
                                   unit_as_written=entry[1]["unit_raw"], source=entry[2])
                    for entry in ordered],
            reference_range_as_written=same_range,
        ))
    return results
