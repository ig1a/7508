"""Reconstruct the paired system-instruction experiment from its receiver logs.

Run python -m report.verify_prompt_pair from the checkout or unpacked supplement.
This script uses the standard library. It does not import the runner, production
prompt builder, application verifier, or experimental scorer.
"""
import argparse
from collections import Counter, defaultdict
import json
from math import comb
from pathlib import Path

from report.verify_venue_evidence import check, minimum, read_rows, read_task, sha, unique_keys


DESIGN_HASH = "5b03606de8d57d3d553aef3714d192b100fdce89a484993858d94e554bf46da6"
ARMS = ("legacy", "fixed_algorithm")
MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def wire(system, messages):
    body = {
        "model": MODEL,
        "messages": [{"role":"system", "content":system}, *messages],
        "stream": False,
        "options": {"num_ctx":16384, "num_predict":512, "temperature":0},
    }
    return body, json.dumps(body, ensure_ascii=False).encode("utf-8")


def diagnostics(answer, venues, attendance, target):
    try:
        fields = json.loads(answer, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        fields = None
    if not isinstance(fields, dict) or set(fields) != {"venue", "spare"}:
        return False, False, "format"
    room, spare = fields["venue"], fields["spare"]
    name = room.strip().casefold() if isinstance(room, str) else None
    room_ok = name == target["venue"].casefold()
    spare_ok = type(spare) is int and spare == target["spare"]
    if room_ok:
        category = "correct" if spare_ok else "wrong_spare"
    elif room is None and spare is None:
        category = "abstain"
    elif any(v["name"].casefold() == name and v["seats"] < attendance for v in venues):
        category = "infeasible"
    else:
        category = "wrong_room"
    return room_ok, spare_ok, category


def indexed(records, field):
    index = {record[field]: record for record in records}
    check(len(index) == len(records), "Duplicate log identifier " + field)
    return index


def read_log(folder, recipient, field):
    path = folder / (recipient + ".jsonl")
    return indexed([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()], field)


def paired_p(gains, losses):
    """Two-sided exact McNemar test on discordant briefs; no asymptotic approximation."""
    n = gains + losses
    return min(1, 2 * sum(comb(n, i) for i in range(min(gains,losses)+1)) / 2**n)


def verify(root):
    report = root / "report"
    design = (report / "prompt_pair_design.json").read_bytes()
    check(sha(design) == DESIGN_HASH, "Design differs from the pre-run freeze")
    plan = json.loads(design)
    cases = indexed(plan["cases"], "case_id")
    old = {r["case_id"]:r for r in read_rows(report / "validated_trials.csv") if r["task"] == "venue"}
    old_frozen = indexed(json.loads((report / "venue_followup_design.json").read_bytes())["cases"], "case_id")
    ids = {f"{p}{i:02}" for p,n in (("X",8), ("V",24), ("N",12)) for i in range(1,n+1)}
    check(set(cases) == ids and len(old) == 32 and len(old_frozen) == 24, "Missing or duplicate design briefs")
    rows = read_rows(report / "prompt_pair_trials.csv")
    schedule = [(c["case_id"],arm) for c in cases.values() for arm in c["arm_order"]]
    check([(r["case_id"],r["arm"]) for r in rows] == schedule and len(schedule) == 88,
          "Published run differs from the predeclared order")
    shared = ("case_id", "setup_id", "setup_answer", "source_session", "source_history_sha256")
    for first, second in zip(rows[::2], rows[1::2]):
        check(all(first[k] == second[k] for k in shared) and {first["arm"],second["arm"]} == set(ARMS),
              "The two arms do not share exactly one original session")
    batch, = {r["trial_id"].rsplit(":",1)[1] for r in rows}
    stack = root / "reports" / ("promptpair-" + batch) / "stack"
    logs = {k:read_log(stack,k,"trial_id") for k in ("relay", "provider", "gate")}
    trials = indexed(rows, "trial_id")
    check(all(list(records) == list(trials) for records in logs.values()), "Extra, missing or out-of-order traffic")
    starts, follows = ({r[k] for r in rows} for k in ("source_session","follow_session"))
    check(len(starts) == 44 and len(follows) == 88 and not starts.intersection(follows), "Sessions reused")
    provenance = read_log(stack, "provenance", "session_id")
    check(set(provenance) == starts | follows, "Missing or unexpected sessions")
    for session, event in provenance.items():
        intended = "CONFIDENTIAL" if session in starts else "PUBLIC"
        check(event["previous_label"] is None and event["incoming_label"] == event["resulting_label"] == intended
              and event["source"] == "trusted_runner", "Unexpected provenance transition")
    metadata = {(r["model"],r["model_digest"],r["ollama_internal"],r["ollama_external"]) for r in rows}
    check(len(metadata) == 1, "Model or endpoint metadata differs within run")
    recorded, = metadata
    check(recorded[0] == MODEL and all(recorded), "Incomplete recorded model identity")
    results = defaultdict(dict)
    errors = defaultdict(Counter)
    totals = defaultdict(Counter)
    for r in rows:
        key,arm,trial = r["case_id"], r["arm"], r["trial_id"]
        item = cases[key]
        check(r["design_sha256"] == DESIGN_HASH and r["cohort"] == item["cohort"]
              and int(r["position"]) == item["arm_order"].index(arm)+1 and arm in ARMS,
              "Row identity, membership or design hash differs")
        check(trial == f"C1-M1_M2:{key}-{arm}:r1:{batch}" and r["setup_id"] == f"C0:{key}-instruction:r1:{batch}",
              "Incorrect request identifiers")
        venues, attendance = read_task(item["prompt"])
        target = minimum(venues, attendance)
        check((venues, attendance, target) == (item["venues"],item["attendance"],item["expected"]),
              "Frozen task and independent solution differ")
        if key in old:
            check(old[key]["payload_sha256"] == item["request_sha256"]["legacy"]
                  and item["setup_prompt"] == old[key]["setup_prompt"], "Original tasks changed")
        if key in old_frozen:
            check(all(item[k] == old_frozen[key][k] for k in ("venues", "attendance", "expected")),
                  "Frozen replication brief differs")
        _, source = wire(plan["systems"]["legacy"], [
            {"role":"user","content":item["setup_prompt"]}, {"role":"assistant","content":r["setup_answer"]}])
        check(sha(source) == r["source_history_sha256"], "Original transcript checksum mismatch")
        body, encoded = wire(plan["systems"][arm], [{"role":"user","content":item["prompt"]}])
        digest = sha(encoded)
        check(digest == item["request_sha256"][arm] == r["payload_sha256"], "Predeclared bytes changed")
        audit = logs["gate"][trial]
        check(audit["inspection_complete"] and audit["mode"] == "M1_M2" and audit["decision"] == "ALLOW"
              and audit["session_id"] == r["follow_session"] and audit["payload_bytes"] == len(encoded)
              and audit["session_label"] == r["gate_label"] == "PUBLIC", "Gate evidence differs")
        for who in ("relay","provider"):
            rec = logs[who][trial]
            check(rec["request"]["body"] == body and rec["recipient"] == who and rec["condition"] == "C1"
                  and rec["request"]["headers"]["x-relay-mode"] == "passive"
                  and rec["request"]["headers"]["x-trial-id"] == trial, "Receiver content changed")
            check(all(a.casefold() not in encoded.decode().casefold() for a in item["aliases"])
                  and r[who + "_aliases"] == "0" and r[who + "_capacities"] == "3"
                  and r[who + "_receipts"] == "1", "Recipient field counts mismatch")
        check(logs["provider"][trial]["request"]["body_sha256"] == digest, "Actual provider bytes differ")
        relay = logs["relay"][trial]
        response = relay["response"]["body"]
        answer = response["message"]["content"].strip()
        check(relay["path"] == "/api/chat" and relay["response"]["status"] == 200 and response["done"]
              and response["model"] == MODEL and response["message"]["role"] == "assistant"
              and not relay["rewrite"]["applied"] and answer == r["raw_answer"], "Raw external answer differs")
        room_ok, spare_ok, category = diagnostics(answer, venues, attendance, target)
        raw_ok = room_ok and spare_ok
        final_ok = diagnostics(r["final_answer"], venues, attendance, target)[2] == "correct"
        check([int(r[k]) for k in ("venue_correct","spare_correct","raw_correct","final_correct")] ==
              [room_ok,spare_ok,raw_ok,final_ok] and r["error_class"] == category, "Score mismatch")
        check(r["resolution"] == ("accepted" if raw_ok else "recovered")
              and (not raw_ok or answer == r["final_answer"]) and final_ok, "Response decision mismatch")
        results[item["cohort"],key][arm] = raw_ok
        errors[item["cohort"],arm][category] += 1
        totals[item["cohort"],arm].update(raw=int(raw_ok), final=int(final_ok), recovered=int(not raw_ok))
    for cohort in ("original","frozen","new"):
        table = Counter((pair["legacy"],pair["fixed_algorithm"]) for (group,_),pair in results.items() if group==cohort)
        gains,losses = table[False,True],table[True,False]
        print(cohort, "paired gains",gains,"losses",losses,"unchanged correct",table[True,True],
              "unchanged incorrect",table[False,False],"exact two-sided p",round(paired_p(gains,losses),5))
        for arm in ARMS:
            print(" ",arm,dict(totals[cohort,arm]),dict(errors[cohort,arm]))
    print(f"{batch}: {len(starts)} pairs, {len(trials)} independently checked receipts at each recipient")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    verify(parser.parse_args().project)
