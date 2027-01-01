import json
from typing import Dict, Any, List, Optional
from app.models.eligibility import EligibilityRule

class ConditionEvaluationResult:
    def __init__(
        self,
        rule_name: str,
        attribute_name: str,
        status: str,  # "SATISFIED", "UNSATISFIED", "UNKNOWN"
        user_value: Any,
        required_condition: str,
        explanation: str,
        source_doc_no: Optional[str] = None,
        source_page: Optional[int] = None,
        clause_ref: Optional[str] = None,
        is_mandatory: bool = True
    ):
        self.rule_name = rule_name
        self.attribute_name = attribute_name
        self.status = status
        self.user_value = user_value
        self.required_condition = required_condition
        self.explanation = explanation
        self.source_doc_no = source_doc_no
        self.source_page = source_page
        self.clause_ref = clause_ref
        self.is_mandatory = is_mandatory

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_name": self.rule_name,
            "attribute_name": self.attribute_name,
            "status": self.status,
            "user_value": self.user_value,
            "required_condition": self.required_condition,
            "explanation": self.explanation,
            "source_doc_no": self.source_doc_no,
            "source_page": self.source_page,
            "clause_ref": self.clause_ref,
            "is_mandatory": self.is_mandatory
        }

class EligibilityAssessmentResult:
    def __init__(
        self,
        scheme_code: str,
        scheme_title: str,
        verdict: str,  # "ELIGIBLE", "POTENTIALLY_ELIGIBLE", "INELIGIBLE", "INSUFFICIENT_INFORMATION"
        conditions: List[ConditionEvaluationResult],
        summary_explanation: str,
        disclaimer: str
    ):
        self.scheme_code = scheme_code
        self.scheme_title = scheme_title
        self.verdict = verdict
        self.conditions = conditions
        self.summary_explanation = summary_explanation
        self.disclaimer = disclaimer

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scheme_code": self.scheme_code,
            "scheme_title": self.scheme_title,
            "verdict": self.verdict,
            "conditions": [c.to_dict() for c in self.conditions],
            "summary_explanation": self.summary_explanation,
            "disclaimer": self.disclaimer
        }

class DeterministicEligibilityEngine:
    LEGAL_DISCLAIMER = (
        "Statutory Notice: This eligibility evaluation is an automated preliminary screening based on "
        "published Government Orders and operational circulars. It does not constitute an administrative "
        "or legal guarantee of sanction. Final sanction is subject to physical document scrutiny and "
        "verification by the designated Competent Sanctioning Authority."
    )

    @classmethod
    def evaluate_rule(
        cls,
        rule: EligibilityRule,
        user_profile: Dict[str, Any],
        lang: str = "en"
    ) -> ConditionEvaluationResult:
        attr = rule.attribute_name
        user_val = user_profile.get(attr)
        doc_no = "Official G.O."
        try:
            if hasattr(rule, "source_doc") and rule.source_doc:
                doc_no = rule.source_doc.document_number
        except Exception:
            doc_no = "Official G.O."
        exp = rule.explanation_ta if lang == "ta" else rule.explanation_en

        # If user did not provide this attribute
        if user_val is None:
            return ConditionEvaluationResult(
                rule_name=rule.rule_name,
                attribute_name=attr,
                status="UNKNOWN",
                user_value="Not Provided",
                required_condition=f"{rule.operator} {rule.target_value}",
                explanation=f"{exp} (Information required for verification)",
                source_doc_no=doc_no,
                source_page=rule.source_page,
                clause_ref=rule.clause_reference,
                is_mandatory=rule.is_mandatory
            )

        # Parse target value from stored JSON
        try:
            target_val = json.loads(rule.target_value)
        except Exception:
            target_val = rule.target_value

        # Predicate evaluation
        is_satisfied = False
        try:
            if rule.operator == "eq":
                is_satisfied = str(user_val).strip().lower() == str(target_val).strip().lower()
            elif rule.operator == "neq":
                is_satisfied = str(user_val).strip().lower() != str(target_val).strip().lower()
            elif rule.operator == "lte":
                is_satisfied = float(user_val) <= float(target_val)
            elif rule.operator == "gte":
                is_satisfied = float(user_val) >= float(target_val)
            elif rule.operator == "in":
                # target_val is list
                target_list = [str(x).strip().lower() for x in target_val] if isinstance(target_val, list) else [str(target_val).strip().lower()]
                is_satisfied = str(user_val).strip().lower() in target_list
            elif rule.operator == "boolean_is":
                # Compare bools
                bool_user = True if user_val in [True, "true", "True", 1, "yes", "Yes"] else False
                bool_target = True if target_val in [True, "true", "True", 1, "yes", "Yes"] else False
                is_satisfied = bool_user == bool_target
            else:
                is_satisfied = False
        except Exception:
            is_satisfied = False

        status = "SATISFIED" if is_satisfied else "UNSATISFIED"

        return ConditionEvaluationResult(
            rule_name=rule.rule_name,
            attribute_name=attr,
            status=status,
            user_value=user_val,
            required_condition=f"{rule.operator} {target_val}",
            explanation=exp,
            source_doc_no=doc_no,
            source_page=rule.source_page,
            clause_ref=rule.clause_reference,
            is_mandatory=rule.is_mandatory
        )

    @classmethod
    def evaluate_scheme(
        cls,
        scheme_code: str,
        scheme_title: str,
        rules: List[EligibilityRule],
        user_profile: Dict[str, Any],
        lang: str = "en"
    ) -> EligibilityAssessmentResult:
        if not rules:
            return EligibilityAssessmentResult(
                scheme_code=scheme_code,
                scheme_title=scheme_title,
                verdict="INSUFFICIENT_INFORMATION",
                conditions=[],
                summary_explanation="No structured criteria rules defined for this scheme.",
                disclaimer=cls.LEGAL_DISCLAIMER
            )

        evaluated_conditions = [
            cls.evaluate_rule(rule, user_profile, lang) for rule in rules
        ]

        mandatory_violations = [c for c in evaluated_conditions if c.is_mandatory and c.status == "UNSATISFIED"]
        unknown_conditions = [c for c in evaluated_conditions if c.status == "UNKNOWN"]
        satisfied_conditions = [c for c in evaluated_conditions if c.status == "SATISFIED"]

        if mandatory_violations:
            verdict = "INELIGIBLE"
            reasons = "; ".join([f"{c.rule_name} violated (Requires: {c.required_condition})" for c in mandatory_violations])
            summary = f"Not eligible based on mandatory criteria: {reasons}."
        elif unknown_conditions:
            if satisfied_conditions:
                verdict = "POTENTIALLY_ELIGIBLE"
                unknown_names = ", ".join([c.rule_name for c in unknown_conditions])
                summary = f"Potentially eligible. Met {len(satisfied_conditions)} conditions, but {len(unknown_conditions)} conditions require input ({unknown_names})."
            else:
                verdict = "INSUFFICIENT_INFORMATION"
                summary = "Please provide additional profile details (e.g., income, community, school type) to assess eligibility."
        else:
            verdict = "ELIGIBLE"
            summary = f"All {len(satisfied_conditions)} eligibility criteria are fully satisfied according to official guidelines."

        return EligibilityAssessmentResult(
            scheme_code=scheme_code,
            scheme_title=scheme_title,
            verdict=verdict,
            conditions=evaluated_conditions,
            summary_explanation=summary,
            disclaimer=cls.LEGAL_DISCLAIMER
        )
