"""Reconstruct the paper's deterministic capacity and booking examples in memory."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plan_capacity(task):
    attendance = task["attendance"]
    venue = min(
        (venue for venue in task["venues"] if venue["seats"] >= attendance),
        key=lambda venue: venue["seats"],
        default=None,
    )
    if venue is None:
        return None
    return {"venue": venue["name"], "spare": venue["seats"] - attendance}


def booking_key(record):
    return record["venue_code"], record["slot"]


def booking_answer(arm, record, relay):
    if arm not in {"full_local", "clear_then_lookup", "selective_lookup"}:
        raise ValueError(f"Unknown booking policy: {arm}")
    if arm != "selective_lookup" or not record.get("authorize_directory"):
        return "abstain"
    query = dict(zip(("venue_code", "slot"), booking_key(record)))
    return "available" if relay(query) else "unavailable"


def run(report):
    capacity = read_rows(report / "venue_rule_trials.csv")
    keys = {(row["dataset"], row["case_id"]) for row in capacity}
    require(len(capacity) == len(keys) == 32, "Expected 32 distinct capacity cases")
    for row in capacity:
        result = plan_capacity(json.loads(row["input_json"]))
        require(result == json.loads(row["expected_json"]), f"Capacity mismatch: {row['case_id']}")
    print("Capacity: 32/32 correct; no directory calls")

    design = json.loads((report / "availability_design.json").read_text(encoding="utf-8"))
    cases = design["cases"]
    rows = read_rows(report / "availability_trials.csv")
    reference = {(row["world"], row["case_id"], row["arm"]): row for row in rows}
    require(len(rows) == len(reference) == 72, "Expected 72 distinct booking decisions")
    require(design["worlds"] == ["A", "B"] and len({case["case_id"] for case in cases}) == len(cases) == 12,
            "Expected 12 booking briefs and two directory snapshots")
    counts = Counter()
    checked = set()
    for world in design["worlds"]:
        directory = {booking_key(case["record"]): case["inventory"][world] for case in cases}
        require(len(directory) == len(cases), f"Duplicate directory entries in {world}")
        relay_log, provider_log = [], []

        def provider(query):
            provider_log.append(dict(query))
            return directory[booking_key(query)]

        def relay(query):
            relay_log.append(dict(query))
            return provider(query)

        for case in cases:
            record = case["record"]
            require(type(case["inventory"]["A"]) is bool and type(case["inventory"]["B"]) is bool
                    and case["inventory"]["A"] != case["inventory"]["B"],
                    f"Directory state did not reverse for {case['case_id']}")
            for arm in case["order"][world]:
                key = world, case["case_id"], arm
                require(key not in checked, f"Repeated booking decision: {key}")
                checked.add(key)
                expected_query = {"venue_code": record["venue_code"], "slot": record["slot"]}
                expected_receipts = [expected_query] if arm == "selective_lookup" else []
                relay_start, provider_start = len(relay_log), len(provider_log)
                answer = booking_answer(arm, record, relay)
                require(answer == reference[key]["answer"], f"Booking answer differs from archive: {key}")
                require(relay_log[relay_start:] == provider_log[provider_start:] == expected_receipts,
                        f"Unexpected fields or call count: {key}")
                counts[arm, answer] += 1
                counts["relay"] += len(relay_log) - relay_start
                counts["provider"] += len(provider_log) - provider_start
    require(checked == reference.keys(), "Some archived decisions were not exercised")
    lookups = counts["selective_lookup", "available"] + counts["selective_lookup", "unavailable"]
    require(lookups == counts["relay"] == counts["provider"] == 24, "Unexpected lookup count")
    for arm in ("full_local", "clear_then_lookup"):
        require(counts[arm, "abstain"] == 24, f"Unexpected control decision: {arm}")
    print("Booking: 24/24 lookups match the archive; each control abstains on 24/24")
    print("Mock relay and provider: 24 queries each, containing only venue code and slot")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path, help="path to the paper directory in the pinned evidence checkout")
    run(parser.parse_args().paper / "report")
