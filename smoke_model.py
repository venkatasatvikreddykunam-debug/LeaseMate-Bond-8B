"""Optional real-inference check. No Agentverse registration or secrets needed."""
import json
import tempfile
from pathlib import Path

import pymupdf
from coordinator import Coordinator
from engine import Store, validate_trace
import services


def main():
    metadata = services.assert_8b()
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        bond = Coordinator(store, metadata)
        bond.run("model-smoke", "/demo")
        plan = bond.plan("model-smoke", "My budget is now 1400 dollars. I prefer apparently wide windows. Update my criteria and compare the existing candidates. Do not search for new listings.")
        assert any(x["tool"] == "set_preferences" for x in plan["actions"]), plan
        assert any(x["tool"] == "compare_listings" for x in plan["actions"]), plan
        assert not any(x["tool"] in {"search_listings", "import_listing"} for x in plan["actions"]), plan
        for action in plan["actions"]:
            bond.execute("model-smoke", action["tool"], action["arguments"])
        comparison = store.compare("model-smoke")
        assert [x["id"] for x in comparison["shortlist"]] == ["L1"], comparison
        path = Path(directory) / "sample-lease.pdf"
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((72,72), "SAMPLE LEASE FOR TESTING ONLY\nSubletting requires prior written landlord consent.\nElectricity and internet are paid by the tenant.")
            document.save(path)
        pages, _ = services.lease_pages(path)
        criteria = [{"text": "landlord consent requirement", "importance": "preferred"}]
        review = services.trace_review(pages, criteria)
        accepted, rejected = validate_trace(review, pages, criteria)
        assert any(x["page"] == 1 and "consent" in x["quote"].lower() for x in accepted), {"review": review, "rejected": rejected}
        output = {"model": metadata, "routing": plan, "comparison_ids": [x["id"] for x in comparison["shortlist"]],
                  "verified_lease_findings": accepted, "rejected": rejected, "status": "PASS"}
        print(json.dumps(output, indent=2))
        store.db.close()


if __name__ == "__main__":
    main()
