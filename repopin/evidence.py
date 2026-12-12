"""A local ledger of retrieved excerpts. Never read a path supplied by a model."""
from hashlib import sha256
from pathlib import Path

from .search import analyze, rank, sources


def validate_claims(generated, allowed_ids, *, max_claims=6, max_text_length=600):
    """Validate shape and membership only. This cannot establish entailment."""
    claims = generated.get("claims") if isinstance(generated, dict) else None
    if not isinstance(claims, list) or not 0 < len(claims) <= max_claims:
        raise ValueError("Expected 1–6 claims")
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"text", "evidence_ids"}:
            raise ValueError("Expected text and evidence_ids")
        text, ids = claim["text"], claim["evidence_ids"]
        if not isinstance(text, str) or not text.strip() or len(text) > max_text_length:
            raise ValueError("Empty or oversized claim")
        if not isinstance(ids, list) or not ids or any(
            not isinstance(sid, str) or sid not in allowed_ids for sid in ids
        ):
            raise ValueError("Unknown evidence ID. Run locate_issue again.")
    return claims


class Ledger:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        self.records = {}

    def locate(self, issue, budget=6000):
        if not issue.strip() or len(issue) > 24000 or not 512 <= budget <= 24000:
            raise ValueError("Expected a 1–24000 character issue and 512–24000 character budget")
        results = rank(analyze(sources(self.root), issue), budget=budget)
        current = {}
        for r in results:
            if r["markdown"]:
                sid = "E-" + sha256(r["markdown"].encode()).hexdigest()[:16]
                current[sid] = {k: r[k] for k in ("path", "start", "end", "code")}
        self.records = current
        return {"evidence": current, "candidate_count": len(results)}

    def check(self, claims):
        valid = validate_claims({"claims": claims}, self.records)
        # Re-check the current files, so edits cannot silently invalidate old citations.
        paths = {self.records[i]["path"] for c in valid for i in c["evidence_ids"]}
        latest = {p: src.splitlines() for p, src in sources(self.root) if p in paths}
        checked = []
        for claim in valid:
            refs = []
            for sid in claim["evidence_ids"]:
                item = self.records[sid]
                path, start, end = item["path"], item["start"], item["end"]
                if path not in latest or "\n".join(latest[path][start-1:end]) != item["code"]:
                    raise ValueError("Stale evidence. Run locate_issue again.")
                refs.append(f"{path}:L{start}-L{end}")
            checked.append({"text": claim["text"], "sources": refs})
        return {"citations": checked, "scope": "IDs and source lines only. Claims may still be wrong."}
