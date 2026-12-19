"""Evidence-grounded applicability questions, separate from notice discovery.

Student facts are context, never notice search terms or source evidence.
A matched individual rule is not a guarantee of overall eligibility.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from notice_dates import official_issue_date

ORDINALS = dict(zip(
    ("first", "second", "third", "fourth", "fifth", "sixth", "seventh",
     "eighth", "ninth", "tenth", "eleventh", "twelfth"),
    range(1, 13),
))
_NUMBER = r"(?:\d{1,2}(?:st|nd|rd|th)?|" + "|".join(ORDINALS) + r")"
_SEMESTER = re.compile(
    rf"\b(?:(?P<before>{_NUMBER})\s*[- ]?\s*(?:semester|sem)"
    rf"|(?:semester|sem)\s*[- ]?\s*(?P<after>{_NUMBER}))\b", re.I,
)
_APPLICABILITY = re.compile(
    r"\b(?:eligible|eligibility|applicable|qualif(?:y|ies|ied)|"
    r"(?:can|may|could|am|is|are|will|would)\s+(?:i|we|she|he|they|my\s+friend|"
    r"(?:a|an|the)\s+[^?.!,]{1,60}?)\s+(?:be\s+)?(?:apply|avail|receive|"
    r"eligible|applicable|qualify|get\s+(?:the|this)\s+(?:benefit|scholarship)))\b", re.I,
)
_PERSON = re.compile(r"\b(?:i|me|my|we|our|she|her|he|him|they|their|friend|sister|brother)\b", re.I)
_PROFILE = re.compile(
    r"\b(?:\d{1,2}\s*(?:years?\s+old|[- ]year[- ]old)|\d{1,3}(?:\.\d+)?\s*%|"
    r"unmarried|married|domicile|resident|b\.?\s*tech|b\.?\s*sc|undergraduate|"
    r"postgraduate|diploma|final[- ]year)\b", re.I,
)
_GENERIC_TARGET = re.compile(
    r"\b(?:this|that|the|same|above|said)\s+(?:notice|scheme|scholarship|"
    r"circular|programme|program|benefit)\b", re.I,
)


def is_personal_eligibility(question):
    q = str(question or "")
    return bool(_APPLICABILITY.search(q) and (
        _PERSON.search(q) or _SEMESTER.search(q) or _PROFILE.search(q)
        or re.search(r"\b(?:can|may|could|would)\s+(?:a|an|the)\b", q, re.I)
    ))


def is_profile_followup(question, state):
    q = str(question or "").strip()
    if not state.get_active_notice() or not _PERSON.search(q):
        return False
    if re.search(r"\b(?:what|when|where|why|how|which|exam|examination|routine|"
                 r"notice|deadline|fees?|compare|search|show)\b", q, re.I):
        return False
    return bool(_SEMESTER.search(q) and len(q.split()) <= 16
                and re.search(r"\b(?:is|am|are|studies?|studying|currently)\b", q, re.I))


def semester_number(text):
    match = _SEMESTER.search(str(text or ""))
    if not match:
        return None
    value = (match.group("before") or match.group("after")).lower()
    number = ORDINALS.get(value)
    if number is None:
        number = int(re.match(r"\d+", value).group())
    return number if 1 <= number <= 12 else None


def policy_search_query(question):
    # A student's semester is not an examination-notice topic. Keep the
    # subject itself (e.g. examination, scholarship, hostel, named scheme).
    text = _SEMESTER.sub(" ", str(question or ""))
    text = re.sub(
        r"\b(?:age\s+at\s+admission\s*(?:is|was|:)?\s*\d{1,2}|"
        r"(?:was|aged)\s+\d{1,2}(?:\s+years?\s+old)?\s+(?:at|on)\s+admission)\b",
        " ", text, flags=re.I,
    )
    text = re.sub(r"\b(?:admitted|took\s+admission|enrolled)\s+in\s+20\d{2}\b",
                  " ", text, flags=re.I)
    return " ".join(text.split())


def _title(record):
    sd = record.get("structured_data") or {}
    return str(sd.get("title") or record.get("title") or "Untitled notice")


def _url_key(value):
    try:
        u = urlsplit(str(value or ""))
    except ValueError:
        return None
    if u.scheme != "https" or u.username or u.password:
        return None
    return u.hostname, u.path


@lru_cache(maxsize=1)
def reviewed_guidelines():
    path = Path(__file__).with_name("reviewed_guidelines.json")
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def guideline_for(record):
    """Only explicitly reviewed document associations; no arbitrary web fetch."""
    for guideline in reviewed_guidelines():
        if (_url_key(record.get("url")) == _url_key(guideline["notice_url"])
                and guideline["notice_title_contains"] in
                (str(record.get("title") or "") + " " + _title(record)).casefold()):
            data = record.get("structured_data") or {}
            ref = str(data.get("reference_no") or "").strip()
            issued = official_issue_date(record)
            if ref and ref.casefold() != guideline["notice_reference"].casefold():
                continue
            if issued and issued.strftime("%d-%m-%Y") != guideline["notice_issue_date"]:
                continue
            return guideline
    return None


def related_source(record):
    if not record.get("_reviewed_guideline_used"):
        return None
    guideline = guideline_for(record)
    if not guideline:
        return None
    return {"title": guideline["source_title"], "url": guideline["source_url"],
            "date": guideline["source_date"], "source_type": "reviewed_guideline"}


def _policy_lines(record):
    sd = record.get("structured_data") or {}
    raw = str(record.get("raw_text") or "")
    structured = [sd.get("target_audience"), sd.get("summary"), sd.get("action_required"),
                  *(sd.get("key_points") or [])]
    parts = re.split(r"\n+|(?<=[.!?])\s+", raw)
    parts.extend(str(x).strip() for x in structured if x)
    lines = []
    for part in parts:
        part = " ".join(part.split()).strip()
        if not part or len(part) > 900:
            continue
        if (re.search(r"\b(?:eligible|eligibility|unmarried|qualification|"
                      r"must\s+(?:be|have|possess|pass)|at\s+least|"
                      r"minimum|only\s+(?:students?|applicants?|candidates?)|"
                      r"not\s+eligible|not\s+permitted)\b", part, re.I)
                and re.search(r"\b(?:semester|sem|year|age|marks|degree|"
                              r"undergraduate|postgraduate|unmarried|married|"
                              r"resident|passed|qualification|admission|"
                              r"course|diploma|citizen|income|category)\b", part, re.I)
                and part not in lines):
            # A reference to an enclosure is not itself an eligibility rule.
            if not re.search(r"\b(?:criteria|guidelines)\b.{0,45}\b(?:enclosed|attached|separately)\b", part, re.I):
                lines.append(part)
    return lines[:8]


def _explicit_semester_rule(lines, semester):
    """Compare only explicit single-semester exclusivity, never payment milestones."""
    if semester is None:
        return None
    matches = []
    for line in lines:
        if re.search(r"\b(?:payment|install?ment|instalment|disburs|after\s+passing|"
                     r"marksheet|mark\s+sheet)\w*\b", line, re.I):
            continue
        # A single semester and explicit exclusivity are both required.
        if len(list(_SEMESTER.finditer(line))) != 1:
            continue
        if not re.search(
            rf"\bonly\s+(?:students?|candidates?|applicants?)\s+(?:"
            rf"in|enrolled\s+in|studying\s+in)\s+(?:the\s+)?{_NUMBER}\s+(?:semester|sem)"
            rf"|\b(?:students?|candidates?|applicants?)\s+(?:in|of|enrolled\s+in)\s+"
            rf"(?:the\s+)?{_NUMBER}\s+(?:semester|sem)\s+only\b",
            line, re.I,
        ):
            continue
        if not re.search(r"\b(?:eligible|may\s+apply|can\s+apply|permitted\s+to\s+apply)\b", line, re.I):
            continue
        if re.search(r"\b(?:not\s+eligible|ineligible|except|unless|or|and|through)\b", line, re.I):
            continue
        allowed = semester_number(line)
        if allowed:
            matches.append((allowed == semester, line))
    if not matches or len({allowed for allowed, _ in matches}) != 1:
        return None  # conflicting rules must be reviewed
    return matches[0]


def _age_at_admission(question):
    m = re.search(r"\b(?:age\s+at\s+admission\s*(?:was|is|:)?\s*(\d{1,2})"
                  r"|(?:was|aged)\s+(\d{1,2})(?:\s+years?\s+old)?\s+(?:at|on)\s+admission)\b",
                  question, re.I)
    return int(m.group(1) or m.group(2)) if m else None


def _marks_in_class_xii(question):
    m = re.search(r"\b(\d{1,3}(?:\.\d+)?)\s*%\s+(?:marks\s+)?"
                  r"(?:in|at)\s+(?:class\s+)?(?:xii|12th|12|higher secondary)\b", question, re.I)
    if not m:
        return None
    value = float(m.group(1))
    return value if 0 <= value <= 100 else None


def _explicit_marks_rule(lines, marks):
    """Only compare an unqualified, explicit Class XII percentage threshold."""
    if marks is None:
        return None
    candidates = []
    for line in lines:
        # Do not treat a reservation, subject-specific or conditional threshold
        # as the general class-XII aggregate requirement.
        if re.search(r"\b(?:reserved|category|sc|st|obc|ews|pwd|subject|"
                     r"except|unless|or|relaxation|merit\s+list)\b", line, re.I):
            continue
        if not re.search(r"\b(?:eligible|eligibility|must|required|requirement)\b", line, re.I):
            continue
        m = re.search(
            r"\b(?:at\s+least|minimum(?:\s+of)?)\s+(\d{1,3}(?:\.\d+)?)"
            r"\s*%\s+(?:aggregate\s+)?(?:marks\s+)?in\s+(?:class\s+)?"
            r"(?:xii|12th|12|higher secondary)\b", line, re.I,
        )
        if m and 0 <= float(m.group(1)) <= 100:
            candidates.append((float(m.group(1)), line))
    if candidates and len({t for t, _ in candidates}) == 1:
        threshold, line = candidates[0]
        return marks >= threshold, line
    return None


def answer_applicability(question, record):
    """Render a direct, conditional assessment and cited policy evidence."""
    semester = semester_number(question)
    title = _title(record)
    url = record.get("url")
    lines = _policy_lines(record)
    reviewed = guideline_for(record)
    if reviewed:
        rules = reviewed["criteria"]
        age = _age_at_admission(question)
        age_rule = reviewed.get("age_at_admission")
        age_result = None
        if age is not None and age_rule:
            age_result = age_rule["min_inclusive"] <= age < age_rule["max_exclusive"]
        answer = [
            f"**Eligibility assessment — {title}**",
            (f"Being in semester {semester} alone does not confirm eligibility or make the student ineligible."
             if semester else "The student must satisfy the scheme's eligibility conditions; the available details do not establish all of them."),
            *( [reviewed["semester_note"]] if semester is not None else [] ),
            *( [f"The stated age of {age} at admission "
                 + ("meets the scheme's age condition; other requirements remain to be verified."
                    if age_result else "does not meet the scheme's age condition.")]
               if age_result is not None else [] ),
            "The other eligibility conditions to check are:",
            *(f"- {rule}" for rule in rules),
            "Please confirm the admission year, course/institution and whether the other conditions are satisfied. "
            "Do not share identity documents or account numbers in chat.",
            f"University announcement: {url}",
            f"Supplementary government guidelines (college-hosted Gazette copy, reviewed {reviewed['reviewed_on']}): "
            f"{reviewed['source_url']}",
        ]
        # The API uses this explicit flag only to expose the exact reviewed link.
        return "\n\n".join(answer), {**record, "_reviewed_guideline_used": True}
    # A definitive condition comparison must come from actual PDF/OCR text,
    # not a potentially lossy or hallucinated generated summary.
    direct_lines = _policy_lines({"raw_text": record.get("raw_text")})
    decision = _explicit_semester_rule(direct_lines, semester)
    marks = _marks_in_class_xii(question)
    marks_decision = _explicit_marks_rule(direct_lines, marks)
    answer = [f"**Eligibility assessment — {title}**"]
    if decision:
        meets, rule = decision
        answer.append(
            f"For the stated semester {semester}, the student "
            + ("meets the explicitly stated semester condition. Other eligibility requirements still need checking."
               if meets else "does not meet the explicitly stated semester condition for this notice.")
        )
        answer.append(f"Supporting rule: {rule}")
    elif semester:
        answer.append(
            f"Semester {semester} by itself does not establish eligibility. "
            "I couldn't verify an explicit rule deciding this student's semester from the available notice."
        )
    else:
        answer.append("I cannot confirm the student's overall eligibility from the provided details alone.")
    if marks_decision:
        meets, rule = marks_decision
        answer.append(f"The stated Class XII score of {marks:g}% "
                      + ("meets the explicit minimum marks requirement. Other conditions remain to be checked."
                         if meets else "is below the explicit minimum marks requirement."))
        answer.append(f"Supporting rule: {rule}")
    if lines:
        answer.extend(["Relevant stated conditions or eligibility information:",
                       "\n".join(f"- {line}" for line in lines[:5])])
    else:
        answer.append("The available extraction does not establish specific eligibility conditions.")
    text = " ".join([str(record.get("raw_text") or ""), str(record.get("structured_data") or {})])
    if re.search(r"\b(?:detailed\s+)?(?:guidelines|enclosure|enclo|annexure)\b", text, re.I):
        answer.append("The notice refers to further guidelines or an enclosure; verify the complete document before deciding.")
    if not decision or decision[0]:
        answer.append("Please confirm the course/admission year and the specific eligibility conditions above, or obtain the full guidelines from the institution.")
    if url:
        answer.append(f"Official source: {url}")
    return "\n\n".join(answer), record


def route_applicability(question, state, retrieve_filtered, retrieve_semantic,
                        detect_topics, enforce_scope, changes_topic, ordinal=None):
    """Resolve the policy independently of the student's profile.

    Returns answer, supporting records and selected active notice. A new
    explicit subject overrides old context; no subject requires clarification.
    """
    scope = policy_search_query(question)
    active = state.get_active_notice()
    named_topics = detect_topics(scope)
    # Remove generic eligibility references from target detection.
    generic = _GENERIC_TARGET.search(scope)
    explicit_target = re.search(
        r"\b(?:for|under)\s+(?P<target>[^?.!,]{2,110})", scope, re.I
    )
    if explicit_target:
        target = explicit_target.group("target")
        if (re.search(r"\b(?:students?|girls?|applicants?|candidates?)\b", target, re.I)
                and not re.search(r"\b(?:scheme|scholarship|britti|notice|exam|admission|"
                                  r"hostel|wbjeeb?|jelet|jeca|pget|cet|registration)\b", target, re.I)):
            # "Applicable for B.Tech seventh-semester students?" describes
            # the applicant; it is not a request for a different policy.
            explicit_target = None
    unrelated_target = False
    if explicit_target and active:
        target = explicit_target.group("target")
        if not _GENERIC_TARGET.search(target) and not re.fullmatch(
            r"(?:it|this|that|the same)", target.strip(), re.I
        ):
            words = set(re.findall(r"[a-z]{3,}", target.casefold())) - {
                "the", "this", "that", "scheme", "scholarship", "notice", "admission",
                "student", "students", "apply", "eligible", "applicable", "not", "and"
            }
            identity = (str(active.get("title") or "") + " " + _title(active)).casefold()
            unrelated_target = bool(words and not any(re.search(rf"\b{re.escape(w)}\b", identity) for w in words))
    if ordinal is not None:
        previous = state.get_last_notice_records()
        index = len(previous) - 1 if ordinal == -1 else ordinal - 1
        if index < 0 or index >= len(previous):
            return "Please select a valid notice number from the earlier results.", [], None
        active = previous[index]
    elif active and (changes_topic(scope, active) or unrelated_target):
        active = None
    elif active and named_topics and not generic and re.search(r"\b(?:latest|new|recent|202[0-9])\b", scope, re.I):
        active = None

    if active:
        answer, cited = answer_applicability(question, active)
        return answer, [cited], active

    if not named_topics and not (explicit_target and not generic):
        return ("Which notice or scheme are you asking about? Tell me its name or choose it from the previous notices. "
                "Your student's semester alone does not identify an eligibility policy."), [], None
    if named_topics:
        records = retrieve_filtered(scope, top_k=5, sort_latest=bool(
            re.search(r"\b(?:latest|recent|new)\b", scope, re.I)))
    else:
        records = retrieve_semantic(scope, top_k=5)
    records = enforce_scope(scope, records)
    if not named_topics and explicit_target and not generic:
        target_words = set(re.findall(r"[a-z]{3,}", explicit_target.group("target").casefold())) - {
            "the", "this", "that", "scheme", "scholarship", "notice", "student", "students", "and"
        }
        if target_words:
            records = [r for r in records if target_words & set(
                re.findall(r"[a-z]{3,}", _title(r).casefold())
            )]
    if not records:
        return ("I couldn't locate the relevant processed policy. Please provide its official notice link or exact scheme name; "
                "this does not mean the student is ineligible."), [], None
    if len(records) > 1:
        # Exact distinctive scheme-name tokens can disambiguate several
        # scholarship results; otherwise let the student select.
        tokens = set(re.findall(r"[a-z]{4,}", scope.casefold())) - {
            "eligible", "applicable", "eligibility", "scholarship", "scheme", "notice",
            "friend", "student", "students", "could", "would", "under", "apply", "latest",
            "recent", "unmarried", "girls", "girl", "government", "financial", "assistance",
            "undergraduate", "course", "degree"
        }
        matching = [r for r in records if len(tokens & set(re.findall(r"[a-z]{4,}", _title(r).casefold()))) >= 2]
        if len(matching) == 1:
            records = matching
        else:
            return ("Which policy do you mean? I found multiple possible notices:\n"
                    + "\n".join(f"{i}. {_title(r)} — {r.get('url', '')}" for i, r in enumerate(records, 1))), records, None
    answer, cited = answer_applicability(question, records[0])
    return answer, [cited], records[0]
