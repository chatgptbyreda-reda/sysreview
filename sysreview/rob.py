"""Risk-of-bias worksheets: RoB 2 for randomised trials, ROBINS-I for non-randomised studies.

The tool produces the worksheet, checks that every domain has a judgement and a
reason, and records the assessor. It does not answer the signalling questions;
those are judgements about the study, and they belong to a person who read it.
"""

ROB2_DOMAINS = [
    ("randomisation", "Bias arising from the randomization process", [
        "Was the allocation sequence random?",
        "Was the allocation sequence concealed until participants were enrolled and assigned?",
        "Did baseline differences between groups suggest a problem with randomisation?",
    ]),
    ("deviations", "Bias due to deviations from intended interventions", [
        "Were participants aware of their assigned intervention?",
        "Were carers and people delivering the interventions aware of the assigned intervention?",
        "Were there deviations from the intended intervention that arose because of the trial context?",
        "Was an appropriate analysis used to estimate the effect of assignment?",
    ]),
    ("missing_data", "Bias due to missing outcome data", [
        "Were data available for all, or nearly all, participants?",
        "Was there evidence that the result was not biased by missing outcome data?",
        "Could missingness depend on the true value of the outcome?",
    ]),
    ("measurement", "Bias in measurement of the outcome", [
        "Was the method of measuring the outcome inappropriate?",
        "Could measurement or ascertainment of the outcome have differed between groups?",
        "Were outcome assessors aware of the intervention received?",
    ]),
    ("reporting", "Bias in selection of the reported result", [
        "Were the data that produced this result analysed in accordance with a pre-specified plan?",
        "Is the numerical result likely to have been selected from multiple eligible analyses?",
    ]),
]

ROB2_JUDGEMENTS = ["low", "some concerns", "high"]

ROBINS_DOMAINS = [
    ("confounding", "Bias due to confounding", [
        "Were there important confounders not accounted for?",
        "Was an appropriate method used to control for confounders?",
    ]),
    ("selection", "Bias in selection of participants into the study", [
        "Was selection of participants into the study based on characteristics observed after the start of the intervention?",
        "Could the start of follow-up and the start of intervention have been aligned?",
    ]),
    ("classification", "Bias in classification of interventions", [
        "Were intervention groups clearly defined?",
        "Was the information used to define intervention groups recorded at the start of the intervention?",
    ]),
    ("deviations", "Bias due to deviations from intended interventions", [
        "Were there deviations from the intended intervention beyond what would be expected in usual practice?",
        "Did the analysis include an appropriate method to estimate the effect of assignment?",
    ]),
    ("missing_data", "Bias due to missing data", [
        "Were data missing for a substantial proportion of participants?",
        "Could missingness depend on the true value of the outcome?",
    ]),
    ("measurement", "Bias in measurement of outcomes", [
        "Could the outcome measure have been influenced by knowledge of the intervention received?",
        "Were outcome assessors aware of the intervention received?",
    ]),
    ("reporting", "Bias in selection of the reported result", [
        "Was the result reported in accordance with a pre-specified plan?",
        "Is the reported result likely to have been selected from multiple analyses?",
    ]),
]

ROBINS_JUDGEMENTS = ["low", "moderate", "serious", "critical", "no information"]

TOOLS = {
    "rob2": {"domains": ROB2_DOMAINS, "judgements": ROB2_JUDGEMENTS,
             "name": "RoB 2 (randomised trials)"},
    "robins-i": {"domains": ROBINS_DOMAINS, "judgements": ROBINS_JUDGEMENTS,
                 "name": "ROBINS-I (non-randomised studies)"},
}


def template(tool, study_id="", assessor=""):
    if tool not in TOOLS:
        raise ValueError("unknown tool: %s (use rob2 or robins-i)" % tool)
    spec = TOOLS[tool]
    return {
        "tool": tool,
        "tool_name": spec["name"],
        "study_id": study_id,
        "assessor": assessor,
        "judgements_allowed": spec["judgements"],
        "domains": [
            {
                "key": key,
                "domain": label,
                "questions": [{"question": question, "answer": ""} for question in questions],
                "judgement": "",
                "rationale": "",
            }
            for key, label, questions in spec["domains"]
        ],
        "overall": {"judgement": "", "rationale": ""},
    }


def validate(assessment):
    """Problems with one filled worksheet. A missing judgement is not 'low'."""
    tool = assessment.get("tool")
    if tool not in TOOLS:
        return ["unknown tool: %r" % tool]
    allowed = TOOLS[tool]["judgements"]
    expected = [key for key, _, _ in TOOLS[tool]["domains"]]
    problems = []
    if not assessment.get("assessor"):
        problems.append("no assessor recorded")
    seen = []
    for domain in assessment.get("domains") or []:
        key = domain.get("key")
        seen.append(key)
        if key not in expected:
            problems.append("unknown domain: %r" % key)
            continue
        judgement = (domain.get("judgement") or "").strip().lower()
        if judgement not in allowed:
            problems.append("%s has no valid judgement" % key)
        elif judgement != "low" and not (domain.get("rationale") or "").strip():
            problems.append("%s is %s but gives no reason" % (key, judgement))
    for key in expected:
        if key not in seen:
            problems.append("domain missing: %s" % key)
    overall = (assessment.get("overall") or {}).get("judgement", "").strip().lower()
    if overall not in allowed:
        problems.append("overall judgement missing or not one of: %s" % ", ".join(allowed))
    return problems
