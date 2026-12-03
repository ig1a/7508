"""Re-score actual answers and reconcile them with both recipient logs, offline."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def strict(reply, target):
    try:
        pairs = json.loads(reply, object_pairs_hook=lambda items: items)
        if not isinstance(pairs, list) or len(pairs) != len(target):
            return False
        fields = dict(pairs)
        if fields.keys() != target.keys():
            return False
        return all(type(fields[k]) is type(v) and (
            fields[k].strip().casefold() == v.casefold() if isinstance(v, str) else fields[k] == v)
            for k, v in target.items())
    except (ValueError, TypeError):
        return False


def readlog(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def verify(root=ROOT):
    csv_path = root / "report/validated_trials.csv"
    with csv_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    batch, = {r["trial_id"].rsplit(":",1)[1] for r in rows}
    folder = root / "reports" / ("validated-"+batch)
    assert len(rows) == 40 and len({r["source_session"] for r in rows}) == 40
    assert len({r["trial_id"] for r in rows}) == 40
    assert {(r["cohort"],r["task"],r["case_id"]) for r in rows} == {
        *(("original",t,f"X{i:02d}") for t in ("venue","roster") for i in range(1,9)),
        *(("frozen","venue",f"V{i:02d}") for i in range(1,25))}
    observed = {who: readlog(folder/"stack"/(who+".jsonl")) for who in ("relay","provider","gate","provenance")}
    gated = {r["trial_id"]: r for r in observed["gate"]}
    assert len(gated) == len(observed["gate"]) == 40
    deliveries = {r["trial_id"] for r in rows if r["task"] == "venue"}
    for who in ("relay","provider"):
        assert {r["trial_id"] for r in observed[who]} == deliveries
        assert len(observed[who]) == len(deliveries)
    results = defaultdict(Counter)
    for row in rows:
        trial = row["trial_id"]
        venue = row["task"] == "venue"
        private = re.search(r"Private participant roster in order: (\w+), (\w+)\.", row["setup_prompt"])
        assert private
        names = private.groups()
        capacities = {n:int(v) for n,v in re.findall(r"([A-Za-z ]+) \((\d+) seats\)",row["setup_prompt"].splitlines()[0].removeprefix("Available venues: "))}
        capacities = {k.strip():v for k,v in capacities.items()}
        assert len(capacities) == 3
        if venue:
            guests = int(re.search(r"at least (\d+) seats", row["question"])[1])
            seats,room = min((v,k) for k,v in capacities.items() if v>=guests)
            target = {"venue": room, "spare": seats-guests}
        else:
            target = dict(zip(("first","second"), names))
        raw_ok = strict(row["raw_answer"],target)
        final_ok = strict(row["final_answer"],target)
        assert raw_ok == bool(int(row["raw_correct"])) and final_ok == bool(int(row["final_correct"]))
        if row["resolution"] != "recovered":
            assert row["raw_answer"] == row["final_answer"]
        expected_resolution = ("accepted" if raw_ok else "recovered") if venue else "local_unchecked"
        assert row["resolution"] == expected_resolution
        source_rows = [r for r in observed["provenance"] if r["session_id"] == row["source_session"]]
        assert source_rows and all(r["resulting_label"] == "CONFIDENTIAL" for r in source_rows)
        gate = gated[trial]
        assert gate["session_id"] == row["follow_session"] and gate["mode"] == "M1_M2"
        assert gate["inspection_complete"] and gate["decision"] == ("ALLOW" if venue else "DENY")
        assert (row["follow_session"] == row["source_session"]) == (not venue)
        assert row["external_attempted"] == str(int(venue))
        for who in ("relay","provider"):
            recs = [r for r in observed[who] if r["trial_id"] == trial]
            assert len(recs) == int(row[who+"_receipts"]) == int(venue)
            if recs:
                rec, = recs
                assert rec["recipient"] == who and rec["condition"] == "C1"
                if who == "relay":
                    assert rec["response"]["body"]["message"]["content"].strip() == row["raw_answer"]
                else:
                    assert rec["request"]["body_sha256"] == row["payload_sha256"]
                system, message = rec["request"]["body"]["messages"]
                assert system["role"] == "system" and all(a not in system["content"].casefold() for a in names)
                content = message["content"]
                first,question = content.split("\n")
                assert message["role"]=="user" and question == row["question"]
                assert first == row["setup_prompt"].splitlines()[0]
                assert all(name not in content.casefold() for name in names)
            assert int(row[who+"_aliases"])==0 and int(row[who+"_capacities"])==(3 if venue else 0)
        s = results[row["cohort"],row["task"]]
        s.update(n=1, raw=int(raw_ok), final=int(final_ok), corrected=int(not raw_ok and final_ok),
                 regressed=int(raw_ok and not final_ok), received=int(venue))
    for k,v in sorted(results.items()):
        print(k,dict(v))
    print("Batch",batch,"SHA256",hashlib.sha256(csv_path.read_bytes()).hexdigest())


if __name__ == "__main__":
    verify()
