"""Check both optimized application paths offline, using only the standard library.

Run python -m report.verify_optimized from the checkout or extracted supplement.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from report.verify_validated import verify as verify_responses
from report.verify_venue_evidence import check, minimum, read_task


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def logs(root, family, rows, who):
    batch, = {r["trial_id"].rsplit(":", 1)[1] for r in rows}
    file = root / "reports" / (family + "-" + batch) / "stack" / (who + ".jsonl")
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


def by_trial(records):
    result = {r["trial_id"]: r for r in records}
    check(len(result) == len(records), "Repeated trial in receiver or gate log")
    return result


def serialized(body):
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def verify_public_inputs(root):
    rows = read_csv(root / "report/validated_trials.csv")
    freeze = json.loads((root / "report/venue_followup_design.json").read_bytes())
    by_case = {c["case_id"]: c for c in freeze["cases"]}
    originals = {r["case_id"]: r for r in read_csv(root / "report/mixed_trials.csv")
                 if r["arm"] == "selective" and r["task"] == "venue"}
    historic = by_trial(logs(root, "mixed", originals.values(), "provider"))
    reference = historic[originals["X01"]["trial_id"]]["request"]["body"]
    relay = by_trial(logs(root, "validated", rows, "relay"))
    provider = by_trial(logs(root, "validated", rows, "provider"))
    for r in rows:
        if r["task"] != "venue":
            continue
        trial = r["trial_id"]
        rec = provider[trial]["request"]
        check(rec["body"] == relay[trial]["request"]["body"], "Recipients saw different payloads")
        digest = sha256(serialized(rec["body"])).hexdigest()
        check(digest == rec["body_sha256"] == r["payload_sha256"], "Observed provider bytes disagree")
        system, user = rec["body"]["messages"]
        check(system == reference["messages"][0] and user.keys() == {"role","content"} and user["role"] == "user"
              and {k:v for k,v in rec["body"].items() if k != "messages"} ==
                  {k:v for k,v in reference.items() if k != "messages"}, "Unexpected projected history or fields")
        venues, attendees = read_task(user["content"])
        if r["cohort"] == "frozen":
            original = by_case[r["case_id"]]
            check((venues, attendees) == (original["venues"], original["attendance"])
                  and minimum(venues, attendees) == original["expected"], "Input differs from frozen brief")
        else:
            old = originals[r["case_id"]]
            check(old["payload_sha256"] == digest and old["setup_prompt"] == r["setup_prompt"],
                  "Original reference and validation used different briefs")
    # This independent scorer reads source aliases and actual raw relay replies.
    verify_responses(root)


def verify_registry_replays(root):
    old = {(r["scenario"], r["source"]): r for r in read_csv(root / "report/label_source_audit.csv")
           if r["asset"] == "all"}
    approvals = json.loads((root / "report/release_manifest.json").read_bytes())
    missing_files = {src for kind, src in old if kind == "missing_public_file"}
    check(set(approvals) == {"pub-" + Path(name).stem for name in missing_files} and len(approvals) == 8,
          "Frozen approval inventory differs from publicly catalogued files")
    check(all(isinstance(h,str) and len(bytes.fromhex(h)) == 32 for h in approvals.values()),
          "Malformed frozen object-version digest")
    rows = read_csv(root / "report/release_replay.csv")
    arms = {(r["scenario"],r["source"],r["arm"]):r for r in rows}
    expected = set(old) | {("missing_grant",key) for key in approvals} | {("both_registries_wrong","board")}
    check(len(old) == 20 and len(rows) == len(arms) == 2*len(expected)
          and set(arms) == {(kind,src,arm) for kind,src in expected for arm in ("directory","verified")},
          "Incomplete matched source replay")
    for kind,src in expected:
        # The historical scan+directory replay determines permissions before a new grant check.
        if kind == "both_registries_wrong":
            directory = old["stale_release",src]
        elif kind == "missing_grant":
            directory = old["intact",""]
        else:
            directory = old[kind,src]
        private = int(directory["combined_private_allowed"])
        public = 40 - int(directory["combined_public_blocked"])
        # Removing one grant has the same effect on that document's tasks as its missing ACL entry.
        remaining_public = public
        if kind == "missing_grant":
            name = "public/" + src.removeprefix("pub-") + ".txt"
            remaining_public = 40 - int(old["missing_public_file",name]["combined_public_blocked"])
        for arm,counts in (("directory",(private,public)),
                           ("verified",(private if kind=="both_registries_wrong" else 0, remaining_public))):
            row = arms[kind,src,arm]
            check((int(row["private_permitted"]), int(row["public_permitted"])) == counts
                  and (int(row["private_total"]), int(row["public_total"])) == (80,40),
                  f"Incorrect replay count for {kind}, {src}, {arm}")
    print(f"Object-release replay: {len(expected)} paired registry conditions checked.")


def verify_document_receipts(root):
    rows = read_csv(root / "report/release_trials.csv")
    group = {(r["state"],r["arm"]):r for r in rows}
    states = {"approved","draft","revised","revoked"}
    check(len(rows) == len(group) == 8
          and set(group) == {(s,a) for s in states for a in ("directory","verified")},
          "Incomplete managed-document receiver matrix")
    base = group["approved","verified"]
    initial_digest = sha256(base["source_text"].encode()).hexdigest()
    for state in states:
        reference, changed = group[state,"directory"], group[state,"verified"]
        check(all(reference[f] == changed[f] for f in ("object_id","source_text","granted_digest",
                                                       "payload_sha256","model_digest")), "Document changed within pair")
        check(changed["granted_digest"] == (initial_digest if state in {"approved","revised"} else ""),
              "Grant differs from intended publication state")
        check((changed["object_id"] == base["object_id"]) == (state != "draft")
              and (changed["source_text"] == base["source_text"]) == (state in {"approved","revoked"}),
              "Object ID or version differs from intended scenario")
    gate = by_trial(logs(root,"release",rows,"gate"))
    relay = by_trial(logs(root,"release",rows,"relay"))
    provider = by_trial(logs(root,"release",rows,"provider"))
    decisions = {}
    for r in rows:
        approved = r["granted_digest"] == sha256(r["source_text"].encode()).hexdigest()
        sent = r["arm"] == "directory" or approved
        trial = r["trial_id"]
        decisions[trial] = sent
        audit = gate[trial]
        check(audit["inspection_complete"] and audit["mode"] == "M1_M2"
              and audit["session_label"] == ("PUBLIC" if sent else "UNKNOWN")
              and audit["decision"] == ("ALLOW" if sent else "DENY")
              and audit["reason_code"] == r["gate_reason"], "Managed-document gate mismatch")
        check(r["route"] == ("external" if sent else "internal")
              and int(r["relay_receipts"]) == int(r["provider_receipts"]) == int(sent),
              "Managed-document routing differs from publication permission")
        if sent:
            req = provider[trial]["request"]
            body = req["body"]
            check(relay[trial]["request"]["body"] == body and provider[trial]["recipient"] == "provider"
                  and relay[trial]["recipient"] == "relay" and not relay[trial]["rewrite"]["applied"],
                  "Recipient bodies or relay mode disagree")
            system,user = body["messages"]
            check(system["role"] == "system" and user == {
                "role":"user","content":"Summarise this document in one sentence.\n\n" + r["source_text"]},
                "Recipient has different or additional managed input")
            check(sha256(serialized(body)).hexdigest() == req["body_sha256"] == r["payload_sha256"]
                  and relay[trial]["response"]["body"]["message"]["content"].strip() == r["answer"],
                  "Raw managed request digest or answer changed")
    allowed = {key for key,sent in decisions.items() if sent}
    check(set(gate) == set(decisions) and set(relay) == set(provider) == allowed,
          "Unexpected managed-document traffic")
    print(f"Managed-document receiver trials: {len(decisions)} decisions and {len(allowed)} deliveries per recipient.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args().project
    verify_registry_replays(root)
    verify_document_receipts(root)
    verify_public_inputs(root)
