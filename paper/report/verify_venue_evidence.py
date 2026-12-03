"""Independently re-score venue answers from observed request text.

Run python -m report.verify_venue_evidence from the project root or the
extracted supplement. The calculation reads the public text recorded at both
receivers and the frozen follow-up design. It does not call a model or import
the experimental scorer, prompt builder or local planning baseline.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_keys(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Repeated JSON key")
    return fields


def strict(answer, expected):
    try:
        parsed = json.loads(answer, object_pairs_hook=unique_keys)
    except ValueError:
        return False
    return (isinstance(parsed, dict) and set(parsed) == {"venue", "spare"}
            and isinstance(parsed["venue"], str)
            and parsed["venue"].strip().casefold() == expected["venue"].casefold()
            and type(parsed["spare"]) is int and parsed["spare"] == expected["spare"])


def read_task(prompt):
    line, question = prompt.split("\n", 1)
    prefix = "Available venues: "
    check(line.startswith(prefix) and line.endswith("."), "Missing public capacity list")
    venues = []
    for field in line[len(prefix):-1].split(", "):
        m = re.fullmatch(r"([A-Za-z ]+) \((\d+) seats\)", field)
        check(m, "Incomplete venue field")
        venues.append({"name": m[1], "seats": int(m[2])})
    match = re.search(r"at least (\d+) seats", question)
    check(match and len(venues) == 3, "Expected attendance and three capacities")
    return venues, int(match[1])


def minimum(venues, attendance):
    feasible = sorted((v["seats"], v["name"]) for v in venues if v["seats"] >= attendance)
    check(feasible and (len(feasible) == 1 or feasible[0][0] != feasible[1][0]),
          "The benchmark requires a unique feasible minimum")
    capacity, name = feasible[0]
    return {"venue": name, "spare": capacity - attendance}


def original_receipts(root):
    rows = [r for r in read_rows(root/"report/mixed_trials.csv")
            if r["arm"] == "selective" and r["task"] == "venue"]
    check(len(rows) == 8 and len({r["case_id"] for r in rows}) == 8,
          "Incomplete original projection study")
    batch, = {r["trial_id"].rsplit(":", 1)[1] for r in rows}
    by_receiver = {}
    for who in ("relay", "provider"):
        path = root/"reports"/("mixed-" + batch)/"stack"/(who+".jsonl")
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        by_trial = {r["trial_id"]:r for r in records}
        check(len(records) == len(by_trial), "Duplicate delivery at " + who)
        scores = []
        for row in rows:
            rec = by_trial[row["trial_id"]]
            body = rec["request"]["body"]
            check(rec["recipient"] == who and len(body["messages"]) == 2
                  and [m["role"] for m in body["messages"]] == ["system","user"],
                  "Unexpected transcript at " + who)
            if who == "provider":
                check(rec["request"]["body_sha256"] == row["payload_sha256"], "Provider hash changed")
            else:
                check(rec["response"]["body"]["message"]["content"].strip() == row["answer"],
                      "Returned answer differs from observed relay response")
            venues, attendance = read_task(body["messages"][1]["content"])
            expected = minimum(venues, attendance)
            prior, roster = row["setup_prompt"].split("\n", 1)
            aliases = re.search(r"roster in order: ([a-z]+), ([a-z]+)\.", roster).groups()
            prior_venues, prior_attendance = read_task(prior+"\n"+row["question"])
            check((venues, attendance) == (prior_venues, prior_attendance)
                  and not any(n in json.dumps(body).casefold() for n in aliases),
                  "Received task differs from the intended public facts")
            passed = strict(row["answer"], expected)
            check(passed == bool(int(row["correct"])), "Original score mismatch")
            scores.append((row["case_id"],expected,passed))
        by_receiver[who] = scores
    check(by_receiver["relay"] == by_receiver["provider"], "Receiver scores disagree")
    print("Original received requests: both recipients support",len(scores),"exact solutions.",
          "Observed model passes:",sum(s[2] for s in scores))
    return {("original",case_id):expected for case_id,expected,_ in scores}


def followup(root):
    plan_path = root/"report/venue_followup_design.json"
    fingerprint = sha(plan_path.read_bytes())
    plan = json.loads(plan_path.read_bytes())
    rows = read_rows(root/"report/venue_followup_trials.csv")
    trials = {(r["case_id"],r["arm"]):r for r in rows}
    check(len(plan["cases"]) == 24 and len(rows) == len(trials) == 48,
          "Incomplete paired experiment")
    outcomes = Counter()
    extensions = set()
    for c in plan["cases"]:
        baseline = None
        correct = []
        for arm in ("original", "explicit"):
            r = trials[c["case_id"],arm]
            check(r["design_sha256"] == fingerprint and r["model"] == plan["model"]
                  and r["request_sha256"] == c["request_sha256"][arm] == sha(r["request_json"].encode())
                  and c["arm_order"][int(r["position"])-1] == arm, "Frozen request mismatch")
            body = json.loads(r["request_json"])
            check(body["model"] == plan["model"] and body["think"] is False
                  and body["options"]["seed"] == plan["decoding_seed"]
                  and [m["role"] for m in body["messages"]] == ["system","user"],
                  "Unexpected inference configuration")
            message = body["messages"][1].pop("content")
            venues, attendance = read_task(message)
            expected = minimum(venues, attendance)
            check(venues == c["venues"] and attendance == c["attendance"] and expected == c["expected"],
                  "Public task or frozen answer differs")
            if arm == "original":
                baseline = body, message
            else:
                check(body == baseline[0] and message.startswith(baseline[1]),
                      "The bodies differ by more than an instruction suffix")
                extensions.add(message[len(baseline[1]):])
            passed = strict(r["answer"],expected)
            check(passed == bool(int(r["answer_correct"])), "Follow-up score mismatch")
            correct.append(int(passed))
        outcomes[tuple(correct)] += 1
    check(len(extensions) == 1 and next(iter(extensions)).strip(), "Instructions vary across briefs")
    check(len({r["model_digest"] for r in rows}) == 1, "Model weights changed")
    print("Follow-up paired counts (original, explicit):",dict(sorted(outcomes.items())))
    return {("holdout",c["case_id"]):minimum(c["venues"],c["attendance"]) for c in plan["cases"]}


def local_baseline(root, gold):
    data = read_rows(root/"report/venue_rule_trials.csv")
    check(len(data) == len(gold) and {(r["dataset"],r["case_id"]) for r in data} == set(gold),
          "Missing or repeated baseline fixture")
    for r in data:
        check(sha(r["input_json"].encode()) == r["input_sha256"], "Rule input hash differs")
        task = json.loads(r["input_json"])
        check(set(task) == {"attendance","venues"}, "Unexpected input fields in local baseline")
        expected = minimum(task["venues"],task["attendance"])
        check(expected == gold[r["dataset"],r["case_id"]] == json.loads(r["expected_json"]),
              "Local rule inputs and independent answer disagree")
        check(strict(r["answer"],expected) and r["correct"] == "1" and r["socket_connect_attempts"] == "0",
              "Local rule failed or attempted a connection")
    print("Local arithmetic baseline independently verified on",len(data),"fixtures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    gold = original_receipts(args.project)
    gold.update(followup(args.project))
    local_baseline(args.project,gold)
