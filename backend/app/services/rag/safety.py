import re

from app.schemas.providers import Answer

TREATMENT_REQUEST = re.compile(
    r"\b(?:diagnos(?:e|is|ing)|prescrib\w*|dos(?:e|age)|"
    r"should i (?:start|stop|change|take|increase|decrease)|"
    r"can i (?:stop|start|change|take)|what medicine should i)\b",
    re.IGNORECASE,
)

MESSAGES = {
    "en-IN": {
        "disabled": "A grounded report response is not enabled. Please review the cited report text with a clinician.",
        "missing": "No authorized report excerpt was found for this question. Select or upload the relevant report.",
        "unsupported": "I can’t make diagnosis, treatment, or dosage decisions. Please contact your clinician or pharmacist.",
    },
    "hi-IN": {
        "disabled": "रिपोर्ट पर आधारित उत्तर सेवा चालू नहीं है। कृपया रिपोर्ट के पाठ की समीक्षा डॉक्टर के साथ करें।",
        "missing": "इस प्रश्न के लिए अधिकृत रिपोर्ट अंश नहीं मिला। कृपया संबंधित रिपोर्ट चुनें या अपलोड करें।",
        "unsupported": "मैं निदान, इलाज या खुराक का निर्णय नहीं दे सकता। कृपया अपने डॉक्टर या फार्मासिस्ट से संपर्क करें।",
    },
    "kn-IN": {
        "disabled": "ವರದಿಯನ್ನು ಆಧರಿಸಿದ ಉತ್ತರ ಸೇವೆ ಸಕ್ರಿಯವಾಗಿಲ್ಲ. ದಯವಿಟ್ಟು ವರದಿಯ ಪಠ್ಯವನ್ನು ವೈದ್ಯರೊಂದಿಗೆ ಪರಿಶೀಲಿಸಿ.",
        "missing": "ಈ ಪ್ರಶ್ನೆಗೆ ಹೊಂದುವ ಅನುಮತಿಸಲಾದ ವರದಿ ಪಠ್ಯ ಸಿಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಸಂಬಂಧಿತ ವರದಿಯನ್ನು ಆಯ್ಕೆಮಾಡಿ ಅಥವಾ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        "unsupported": "ರೋಗನಿರ್ಣಯ, ಚಿಕಿತ್ಸೆ ಅಥವಾ ಔಷಧದ ಪ್ರಮಾಣದ ನಿರ್ಧಾರವನ್ನು ನಾನು ನೀಡಲು ಸಾಧ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ವೈದ್ಯರು ಅಥವಾ ಔಷಧಿಕಾರರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
    },
}


def abstention(question: str, language: str, evidence_available=True) -> Answer:
    messages = MESSAGES[language]
    unsupported = bool(TREATMENT_REQUEST.search(question))
    status = "unsupported_request" if unsupported else (
        "review_required" if evidence_available else "insufficient_evidence"
    )
    return Answer(
        answer=messages["unsupported"] if unsupported else (
            messages["disabled"] if evidence_available else messages["missing"]
        ),
        language=language,
        status=status,
        review_required=True,
        uncertainties=["No validated response model is enabled; report claims are not generated."],
    )
