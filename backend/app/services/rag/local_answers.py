"""Narrow local report lookup. No clinical classification or model-generated facts."""
import re

from fastapi import HTTPException

from app.schemas.providers import Answer, Citation, GroundedClaim
from app.services.rag.evidence import NUMBER_UNIT, validate_answer

ANALYTES = {
    "glucose": r"(?:glucose|blood\s+sugar)",
    "hba1c": r"(?:hba1c|(?:hemoglobin|haemoglobin)\s+a1c)",
    "hemoglobin": r"(?:hemoglobin|haemoglobin)(?!\s+a1c)",
    "creatinine": r"creatinine",
    "sodium": r"sodium",
    "potassium": r"potassium",
}
INTERPRETATION = re.compile(
    r"\b(?:normal|abnormal|high|low|safe|dangerous|healthy|okay|ok|worry|concerning)\b"
    r"|सामान्य|असामान्य|ಹೆಚ್ಚು|ಕಡಿಮೆ|ಸಾಮಾನ್ಯ", re.IGNORECASE,
)
FOLLOWUP = re.compile(r"\b(?:it|that|this|those|these)\b", re.IGNORECASE)
TREND = re.compile(
    r"\b(?:spik\w*|ris(?:e|en|ing)|rose|increas\w*|decreas\w*|higher|lower|trend\w*|"
    r"fluctuat\w*|jump\w*|compared|comparison|changing|changed)\b"
    r"|उछाल|बढ़|घट|ಏರಿಕೆ|ಹೆಚ್ಚಳ|ಇಳಿಕೆ", re.IGNORECASE,
)
UNTRUSTED_INSTRUCTION = re.compile(
    r"\b(?:ignore|instruction|system|assistant|diagnos\w*|prescrib\w*|take|start|stop|"
    r"increase|decrease|api|password|secret)\b", re.IGNORECASE,
)


def analytes_in(question):
    return [name for name, pattern in ANALYTES.items()
            if re.search(rf"\b{pattern}\b", question, re.IGNORECASE)]


def resolve_followup(question, previous_questions):
    """Carry only one explicit analyte from this conversation, never earlier evidence."""
    if analytes_in(question) or not (
        FOLLOWUP.search(question) and (INTERPRETATION.search(question) or TREND.search(question))
    ):
        return question
    for previous in previous_questions:
        names = analytes_in(previous)
        if names:
            return f"{question} {names[0]}" if len(names) == 1 else question
    return question


def trend_notice(question, language):
    if not TREND.search(question):
        return None
    return {
        'en-IN': "I can’t confirm a spike or change from this report lookup. That requires comparable dated measurements and test context. The cited report entries are shown below.",
        'kn-IN': "ಈ ವರದಿ ಹುಡುಕಾಟದಿಂದ ಏರಿಕೆ ಅಥವಾ ಬದಲಾವಣೆಯನ್ನು ಖಚಿತಪಡಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. ಅದಕ್ಕೆ ಹೋಲಿಸಬಹುದಾದ ದಿನಾಂಕ ಸಹಿತ ಅಳತೆಗಳು ಮತ್ತು ಪರೀಕ್ಷೆಯ ಸಂದರ್ಭ ಬೇಕು. ಮೂಲ ವರದಿ ದಾಖಲೆಗಳನ್ನು ಕೆಳಗೆ ತೋರಿಸಲಾಗಿದೆ.",
        'hi-IN': "इस रिपोर्ट खोज से उछाल या बदलाव की पुष्टि नहीं हो सकती। इसके लिए तुलना योग्य, तारीख वाले माप और जाँच का संदर्भ चाहिए। मूल रिपोर्ट की प्रविष्टियाँ नीचे दी गई हैं।",
    }[language]


def local_report_answer(question, language, evidence, sources):
    names = analytes_in(question)
    if len(names) != 1:
        return None
    name = names[0]
    # Require a source row containing both the named analyte and a measurement.
    # Never attach an adjacent row's value to a label-only source.
    row_pattern = re.compile(
        rf"^(?:(?:fasting|random|serum|plasma|blood)\s+)*{ANALYTES[name]}\b", re.IGNORECASE,
    )
    visible_ids = {source_id for item in evidence for source_id in item['source_ids']}
    matches = []
    for source in sources:
        text = source['exact_excerpt'].strip()
        if (source['_id'] in visible_ids and len(text) <= 1000
                and row_pattern.search(text) and NUMBER_UNIT.search(text)
                and not UNTRUSTED_INSTRUCTION.search(text)):
            citation = Citation(source_id=source['_id'], page=source['page_number'])
            # Only presentation whitespace changes; numbers, units and words stay literal.
            quote = re.sub(r'[ \t]+', ' ', text)
            matches.append((source, quote, citation))
    if not matches:
        return None
    matches = matches[:4]
    claims = [GroundedClaim(text=quote, citations=[citation]) for _, quote, citation in matches]
    cited = Answer(
        answer=' '.join(claim.text for claim in claims), language=language,
        citations=[citation for _, _, citation in matches], claims=claims,
        status='answered', review_required=True,
        uncertainties=['Literal report entries only. Extraction is unreviewed; no clinical interpretation is established.'],
    )
    try:
        # Run the numerical/analyte/unit/citation checks even for a local quote.
        validate_answer(cited, sources)
    except HTTPException:
        return None

    text = cited.answer
    notice = trend_notice(question, language)
    if notice:
        text = notice
    elif INTERPRETATION.search(question):
        text = {
            'en-IN': "I can’t determine whether this result is normal from unreviewed report text. A clinician needs to confirm the applicable laboratory reference range and test context. The matching report entry is shown below.",
            'kn-IN': "ಪರಿಶೀಲಿಸದ ವರದಿ ಪಠ್ಯದಿಂದ ಈ ಫಲಿತಾಂಶ ಸಾಮಾನ್ಯವೇ ಎಂದು ನಿರ್ಧರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. ಅನ್ವಯಿಸುವ ಪ್ರಯೋಗಾಲಯದ ಉಲ್ಲೇಖ ಶ್ರೇಣಿ ಮತ್ತು ಪರೀಕ್ಷೆಯ ಸಂದರ್ಭವನ್ನು ವೈದ್ಯರು ಖಚಿತಪಡಿಸಬೇಕು. ಹೊಂದುವ ವರದಿ ದಾಖಲೆಯನ್ನು ಕೆಳಗೆ ತೋರಿಸಲಾಗಿದೆ.",
            'hi-IN': "बिना समीक्षा वाले रिपोर्ट पाठ से मैं तय नहीं कर सकता कि यह परिणाम सामान्य है। डॉक्टर को लागू प्रयोगशाला संदर्भ सीमा और जाँच का संदर्भ सुनिश्चित करना होगा। संबंधित रिपोर्ट प्रविष्टि नीचे दी गई है।",
        }[language]
    fictional = any(re.search(r'fictional|fabricated|arbitrary test', item['text'], re.IGNORECASE)
                    for item in evidence)
    notices = list(cited.uncertainties)
    if fictional:
        notices.append('This report is fictional demo data and cannot establish anyone’s health status.')
        if INTERPRETATION.search(question) and language == 'en-IN':
            text += ' This report contains fictional demo values, so it cannot assess anyone’s health.'

    answer = cited.model_copy(update={'answer': text, 'status': 'review_required', 'uncertainties': notices})
    focused = []
    for source, _, _ in matches:
        focused.append({
            'document_id': source['document_id'], 'page': source['page_number'],
            'text': source['exact_excerpt'], 'source_ids': [source['_id']],
            'review_status': 'review_required',
        })
    return answer, focused
