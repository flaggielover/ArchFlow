"""Read-only offline reconciliation of a reviewed EXP simulation. Never dispatch a job."""
import argparse
import json
from pathlib import Path

from . import analysis as qa, weights

# Reviewed 512 CPU smoke plan. Changing backend, code, sample or config requires fresh review.
REVIEWED = {
    ("exp-abc-512-smoke-0e02f49677b8",
        "c268020204ef95e1e9c84f6a67cf72b19856f20d7a5c07d003769c1b7377465d",
        "d180add434f66c3cb0d58ee4e85218c9f3ad0328aa9db5e407f938385c3a7f69"),
    ("exp-abc-512-smoke-157609829a43",
        "8a6953ee58fde2e5568006ab1dcb1defe6d8329732983976c5d5787a96bd8304",
        "9af7e523f4e6e2eb905893e47c7258365a5d2e7ed612b98709d39fd3ef92e00c"),
    ("exp-abc-512-smoke-157609829a43",
        "428c0d0e99af7bd7be638c42be0986390528e278b9db05f6f6f3ab66132cbea6",
        "b3f0252238fdd008e73f4985f997b6dc62facfd0141bb8e66078ad60e402f2ce"),
    ("exp-abc-512-smoke-157609829a43",
        "428c0d0e99af7bd7be638c42be0986390528e278b9db05f6f6f3ab66132cbea6",
        "2bbb6488e3ca3c48462b5d45af61c85606689237151c29d42ea9fa50a38dc094"),
}


def reconcile_models(repos):
    """Check executable model assets by upstream name, revision, byte count and digest."""
    expected = {(r["repo"], r["path"]): (r["revision"], r["bytes"], r["sha256"] or r["blob"])
                for r in weights.files() if r["sha256"]}
    found = {}
    for repo in repos:
        for f in repo["files"]:
            key = (repo["model_id"], f["path"])
            qa.require(key not in found, "duplicate model asset")
            found[key] = (repo["revision"], f["bytes"], f["sha256"])
    qa.require(found == expected, "different model assets")
    return len(found)


def slots():
    cfg = qa.config(qa.HERE / "technical.json")
    return [(arm, run, cfg["seed"]) for arm in ("none", "canny", "depth") for run in cfg["passes"]]


def check_events(events):
    qa.require([(e["arm"], e["run_phase"], e["seed"]) for e in events] == slots(), "pairing")
    qa.require(len({e["run_id"] for e in events}) == 6 and
               len({e["env_ref"] for e in events}) == 1 and events[0]["env_ref"], "identity")
    for e in events:
        qa.require(e["mode"] == "simulation" and e["status"] == "succeeded"
                   and e["output_valid"] is True, "only successful simulation allowed")


def audit(folder):
    # Import only from the reviewed checkout. No paths or modules supplied by the evidence.
    from packages.B.EXP import config, report, records, handoff
    plan = config.make_plan(config.HERE / "configs/abc-512-smoke.json", "mock")
    qa.require((plan.experiment_id,
        config.text_sha256(config.HERE / "report.py"),
        config.text_sha256(config.HERE / "handoff.py")) in REVIEWED, "unreviewed EXP revision")
    identity = {"experiment_id": plan.experiment_id, **plan.identity}
    for name, value in (("identity.json", identity), ("config.json", plan.config)):
        path = folder / name
        qa.require(not path.is_symlink() and config.load_json(path) == value, "plan mismatch")
    qa.require(handoff.technical(plan) == qa.config(qa.HERE / "technical.json"), "configuration drift")
    count = reconcile_models(plan.weights["repos"])
    journal = folder / "journal.jsonl"
    qa.require(not journal.is_symlink(), "linked journal")
    rows, tail, damaged = records.read_journal(journal)
    qa.require(rows and not damaged and rows[-1]["kind"] == "session_end"
               and rows[-1]["succeeded"] == rows[-1]["planned"] == 6
               and rows[-1]["stopped"] is None, "incomplete session")
    finals = [r for r in rows if r["kind"] == "attempt" and r["event"]["status"] in report.FINAL]
    check_events([r["event"] for r in finals])
    qa.require(len({r["env_ref"] for r in rows if r["kind"] == "environment"}
                   | {finals[0]["event"]["env_ref"]}) == 1
               and any(r["kind"] == "environment" for r in rows), "environment")
    for field in report.SHARED:
        qa.require(all(r["detail"][field] == finals[0]["detail"][field] for r in finals), "unpaired")
    repeat_delta = {}
    for i, block in enumerate(plan.blocks):
        pair = []
        for n in range(2):
            row = finals[i * 2 + n]
            e = row["event"]
            qa.require(e["batch_id"] == plan.batch_id(block.pair)
                       and e["run_id"] == plan.run_id(block, n)
                       and row["detail"]["effective"] == records.expected_effective(plan, block)
                       and e["evidence_ref"] == f"attempts/{block.key}-a1/r{n}.png", "effective settings")
            raw = report.output(folder, e)
            qa.require(config.png_array(raw).shape == (512, 512, 3), "image shape")
            pair.append(raw)
        repeat_delta[block.arm] = report.difference(*pair)
    return dict(experiment_id=plan.experiment_id, simulation=True, comparable=False, gpu_authorized=False,
                journal_tail=tail, model_files=count, verified_outputs=len(finals),
                repeat_delta=repeat_delta, structural_accuracy=None,
                separate_profiles=["sample", "geometry_reference"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.folder), indent=2))
    except (ImportError, ValueError, KeyError, OSError, TypeError, IndexError, AttributeError):
        parser.exit(2, "EXP simulation unavailable or inconsistent. Inspect the local evidence.\n")
