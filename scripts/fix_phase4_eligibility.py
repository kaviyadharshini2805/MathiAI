"""
Phase 4 Part A — Idempotent eligibility rule fixes verified against source PDFs.

Fixes applied:
1. TN_UZHAVAR_PATHUKAPPU / Wetland Holding Limit (Clause 2.2): is_mandatory 0 -> 1
   (G.O. (Ms) No. 265 Clause 2.2 caps wetland holding at 2.50 acres; EC_12 bug fix.)
   Caveat: Clause 2.3 exempts zero-landholding agricultural labourers; callers should
   pass wetland_acres=0 for landless labourers so they are not flagged UNKNOWN.
2. PM_KISAN / Cultivable Land Ownership (Clause 3.1): source_page 1 -> 2
   (F.No. 1-1/2019-Credit-II Clause 3.1 text appears on page 2, not page 1.)
3. TN_PUDHUMAI_PENN / Higher Education Enrollment: clause_reference
   'Section 2' -> 'Section 2 (Benefit Duration)'
   (G.O. (Ms) No. 12 Section 2 covers Financial Assistance & Benefit Disbursement
   until completion of UG/professional degree/polytechnic diploma/ITI.)

Documented limitations (NOT modified per Phase 4 scope):
- PM_KISAN Clause 4(c): MTS / Class IV / Group D exemption not modeled.
- PM_KISAN unmodeled clauses: 4(a) institutional landholders, 4(b) constitutional
  posts, 4(e) registered professionals, and 3.2 e-KYC requirement.
- TN_UZHAVAR_PATHUKAPPU Clause 2.2: dryland_acres <= 5.00 limit not modeled.
- TN_PUDHUMAI_PENN Clause 3.1: 'ordinarily resident in Tamil Nadu' not modeled separately.
"""
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Ensure SECRET_KEY exists only when importing settings for DB-only maintenance script
os.environ.setdefault("SECRET_KEY", "maintenance-script-unused-key")

from app.db.session import SessionLocal
from app.models.eligibility import EligibilityRule
from app.models.scheme import Scheme


def apply_fixes() -> None:
    db = SessionLocal()
    try:
        changes = []

        # 1. TN_UZHAVAR_PATHUKAPPU: Wetland Holding Limit is_mandatory=True
        uz = db.query(Scheme).filter(Scheme.code == "TN_UZHAVAR_PATHUKAPPU").first()
        r_wet = (
            db.query(EligibilityRule)
            .filter(EligibilityRule.scheme_id == uz.id, EligibilityRule.rule_name == "Wetland Holding Limit")
            .first()
        )
        if r_wet and not r_wet.is_mandatory:
            changes.append(f"{r_wet.rule_name}: is_mandatory {r_wet.is_mandatory} -> True")
            r_wet.is_mandatory = True

        # 2. PM_KISAN: Cultivable Land Ownership source_page 1 -> 2
        pk = db.query(Scheme).filter(Scheme.code == "PM_KISAN").first()
        r_land = (
            db.query(EligibilityRule)
            .filter(EligibilityRule.scheme_id == pk.id, EligibilityRule.rule_name == "Cultivable Land Ownership")
            .first()
        )
        if r_land and r_land.source_page != 2:
            changes.append(f"{r_land.rule_name}: source_page {r_land.source_page} -> 2")
            r_land.source_page = 2

        # 3. TN_PUDHUMAI_PENN: Higher Education Enrollment clause_reference clarification
        pp = db.query(Scheme).filter(Scheme.code == "TN_PUDHUMAI_PENN").first()
        r_he = (
            db.query(EligibilityRule)
            .filter(EligibilityRule.scheme_id == pp.id, EligibilityRule.rule_name == "Higher Education Enrollment")
            .first()
        )
        target_ref = "Section 2 (Benefit Duration)"
        if r_he and r_he.clause_reference != target_ref:
            changes.append(f"{r_he.rule_name}: clause_reference {r_he.clause_reference!r} -> {target_ref!r}")
            r_he.clause_reference = target_ref

        if changes:
            db.commit()
            print("Applied Phase 4 Part A eligibility fixes:")
            for ch in changes:
                print("  -", ch)
        else:
            print("No changes needed (already applied).")
    finally:
        db.close()


if __name__ == "__main__":
    apply_fixes()
