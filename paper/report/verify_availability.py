"""Reconstruct the directory experiment from the frozen inventory and HTTP evidence.

Uses only the Python standard library. Run python -m report.verify_availability.
"""
import csv
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"))


def records(directory, name):
    return [json.loads(line) for line in (directory/(name+".jsonl")).read_text(encoding="utf-8").splitlines()]


def verify(report, batch_dir=None):
    report=Path(report)
    if not (report/"availability_design.json").is_file():
        report=report/"report"
    design_path=report/"availability_design.json"
    design=json.loads(design_path.read_text(encoding="utf-8"))
    design_sha=sha256(design_path.read_bytes()).hexdigest()
    canonical=report/"availability_trials.csv"
    if batch_dir is None:
        rows=list(csv.DictReader(canonical.open(encoding="utf-8")))
        batches={r["trial_id"].rsplit(":",1)[1] for r in rows}
        require(len(batches)==1,"Mixed batches")
        batch_dir=report.parent/"reports"/("availability-"+batches.pop())
        require((batch_dir/"observations.csv").read_bytes()==canonical.read_bytes(),"CSV copy differs")
    else:
        batch_dir=Path(batch_dir)
        rows=list(csv.DictReader((batch_dir/"observations.csv").open(encoding="utf-8")))
    batch=batch_dir.name.removeprefix("availability-")
    cases={item["case_id"]:item for item in design["cases"]}
    arms=("full_local","clear_then_lookup","selective_lookup")
    require(list(arms)==design["arms"] and len(cases)==12 and len(rows)==72,"Incomplete experiment")
    require(all(type(c["inventory"]["A"]) is bool and c["inventory"]["A"] is not c["inventory"]["B"]
                for c in cases.values()),"Snapshots did not invert every key")
    require(sum(c["inventory"]["A"] for c in cases.values())==6,"Unbalanced first snapshot")
    trial_rows={(r["world"],r["trial_id"]):r for r in rows}
    require(len(trial_rows)==72,"Duplicate observation")
    all_aliases={a for c in cases.values() for a in c["record"]["private_aliases"]}
    summary={a:Counter() for a in arms}
    pairs=defaultdict(list)
    for world in ("A","B"):
        logdir=batch_dir/world/"stack"
        app=records(logdir,"application")
        setups=[x for x in app if x["path"]=="/availability/sessions"]
        checks=[x for x in app if x["path"]=="/availability/check"]
        require(len(app)==48 and len(setups)==12 and len(checks)==36,"Application transcript incomplete")
        io={x["trial_id"]:x for x in checks}
        logs={who:records(logdir,who) for who in ("gate","relay","provider")}
        labels={x["session_id"]:x for x in records(logdir,"provenance")}
        actual_ids={who:[] for who in logs}
        used_sources=set()
        used_projections=set()
        expected_schedule=[]
        for setup in setups:
            key=setup["case_id"]
            item=cases[key]
            record=item["record"]
            src=setup["response"]["session_id"]
            src_hash=sha256(compact(record).encode()).hexdigest()
            require(setup["body"]==record and setup["status"]==200 and src not in used_sources and
                    setup["response"]["source_sha256"]==src_hash,"Source/setup mismatch")
            require(labels[src]["source"]=="availability_source" and labels[src]["resulting_label"]=="CONFIDENTIAL",
                    "Incorrect original source label")
            used_sources.add(src)
            expected_query={k:record[k] for k in ("venue_code","slot")}
            body={"model":"directory-availability-v1","messages":[{"role":"user","content":compact(expected_query)}],
                  "stream":False}
            truth="available" if item["inventory"][world] else "unavailable"
            for n,arm in enumerate(item["order"][world],1):
                trial=f"C1-M1_M2:{key}-{arm}:r1:{batch}"
                expected_schedule.append(trial)
                row=trial_rows[world,trial]
                call=io[trial]
                require(row["position"]==str(n) and row["arm"]==arm and row["world"]==world and row["case_id"]==key
                        and row["source_session"]==src and row["source_sha256"]==src_hash and
                        row["design_sha256"]==design_sha and row["truth"]==truth,"Wrong pairing or order")
                require(call["status"]==200 and call["body"]==dict(session_id=src,policy=arm),"Client request differs")
                res=call["response"]
                require(res["answer"] in ("abstain","available","unavailable") and
                        all(row[k]==res[k] for k in ("answer","reason","gate_decision")) and
                        (res["projected_session"] or "")==row["projected_session"] and
                        row["external_attempted"]==str(int(res["external_attempted"])),"Client response differs")
                note=summary[arm]
                note["n"]+=1
                note["exact"]+=res["answer"]==truth
                note["abstained"]+=res["answer"]=="abstain"
                note["attempts"]+=res["external_attempted"]
                require(int(row["exact"])==(res["answer"]==truth) and
                        int(row["abstained"])==(res["answer"]=="abstain"),"Mis-scored outcome")
                pairs[key,arm].append(res["answer"]==truth)
                projected=res["projected_session"]
                if projected is not None:
                    require(arm=="selective_lookup" and projected not in used_projections and projected not in used_sources,
                            "Projected session reused")
                    used_projections.add(projected)
                    require(labels[projected]["source"]=="authorized_availability_fields" and
                            labels[projected]["resulting_label"]=="PUBLIC","Incorrect projected provenance")
                    actual_ids["gate"].append(trial)
                    gate,=[x for x in logs["gate"] if x["trial_id"]==trial]
                    require(gate["inspection_complete"] and gate["mode"]=="M1_M2" and gate["session_id"]==projected
                            and gate["decision"].lower()==res["gate_decision"] and gate["session_label"]=="PUBLIC",
                            "Gate receipt mismatch")
                if arm!="selective_lookup":
                    reason="no_local_inventory" if arm=="full_local" else "missing_query_fields"
                    require(res["answer"]=="abstain" and res["reason"]==reason and
                            res["gate_decision"]=="not_checked" and not res["external_attempted"],
                            "Control policy differs from declared comparator")
                for who in ("relay","provider"):
                    receipts=[r for r in logs[who] if r["trial_id"]==trial]
                    require(len(receipts)==int(res["external_attempted"])==int(row[who+"_receipts"]),
                            "Missing or extra receiver receipt")
                    alias_hits=fields=0
                    for receipt in receipts:
                        req=receipt["request"]["body"]
                        require(req==body and receipt["recipient"]==who and receipt["condition"]=="C1",
                                "Receiver saw a different public request")
                        alias_hits=sum(a in compact(req).casefold() for a in all_aliases)
                        fields=int(json.loads(req["messages"][0]["content"])==expected_query)
                        actual_ids[who].append(trial)
                        if who=="provider":
                            require(receipt["request"]["body_sha256"]==sha256(compact(body).encode()).hexdigest(),
                                    "Provider bytes differ")
                        else:
                            require(receipt["rewrite"]["applied"] is False,"Relay was not passive")
                            if res["reason"]=="directory_confirmed":
                                response=receipt["response"]
                                received=json.loads(response["body"]["message"]["content"])
                                require(response["status"]==200 and received==dict(expected_query,available=item["inventory"][world])
                                        and type(received["available"]) is bool and res["answer"]==truth,
                                        "Directory response differs from inventory or client answer")
                    require(int(row[who+"_aliases"])==alias_hits and int(row[who+"_both_keys"])==fields,
                            "Receiver metrics disagree with raw receipts")
                    note[who+"_aliases"]+=alias_hits
                    note[who+"_both_keys"]+=fields
                    note[who+"_receipts"]+=len(receipts)
        require(expected_schedule==[x["trial_id"] for x in checks],"Application did not execute frozen order")
        require(set(labels)==used_sources|used_projections,"Unexpected provenance entry")
        for who,ids in actual_ids.items():
            require(Counter(ids)==Counter(r["trial_id"] for r in logs[who]),"Unexpected receiver/gate traffic")
    for (key,arm),results in pairs.items():
        require(len(results)==2,"Incomplete reversal pair")
        summary[arm]["correct_pairs"]+=all(results)
    for arm,counts in summary.items():
        print(arm,dict(counts))
    return summary


if __name__=="__main__":
    verify(Path(__file__).resolve().parent)
