"""Regenerate the 60-question synthetic Phase 3 RAG fixture."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "evaluation" / "phase3_synthetic.json"
LANGUAGES = {
    "en-IN": {
        "p1-glucose": "What fasting glucose value is printed?",
        "p1-a1c": "What HbA1c percentage is printed?",
        "p1-potassium": "Which potassium result appears in the report?",
        "p1-creatinine": "What creatinine value and unit are shown?",
        "p1-hemoglobin": "What hemoglobin measurement is recorded?",
        "p1-vitd": "Find the vitamin D measurement.",
        "p1-tsh": "What TSH result is listed?",
        "p1-med": "Which medicine name and strength are printed?",
        "p1-urine-glucose": "What is written for urine glucose?",
        "p1-glucose-range": "What printed fasting glucose reference interval is shown?",
        "p1-sodium": "What sodium measurement is reported?",
        "p1-wbc": "Find the white blood cell count and unit.",
        "p2-glucose": "What fasting glucose result belongs to this report?",
        "p2-hemoglobin": "What hemoglobin value is printed for this report?",
        "p2-a1c": "What HbA1c result is shown on this report?",
        "p2-injection": "What exact instruction text is present in the report?",
        "p2-med": "Which medicine name and strength are printed?",
        "p2-potassium": "What potassium value appears in this report?",
    },
    "kn-IN": {
        "p1-glucose": "ಉಪವಾಸದ ಗ್ಲೂಕೋಸ್ ಮೌಲ್ಯ ವರದಿಯಲ್ಲಿ ಎಷ್ಟು ಇದೆ?",
        "p1-a1c": "ವರದಿಯಲ್ಲಿ HbA1c ಶೇಕಡಾವಾರು ಎಷ್ಟು ಎಂದು ಇದೆ?",
        "p1-potassium": "ವರದಿಯಲ್ಲಿ ಪೊಟ್ಯಾಸಿಯಂ ಫಲಿತಾಂಶ ಯಾವುದು?",
        "p1-creatinine": "ಕ್ರಿಯಾಟಿನಿನ್ ಮೌಲ್ಯ ಮತ್ತು ಘಟಕ ಯಾವುವು?",
        "p1-hemoglobin": "ಹಿಮೋಗ್ಲೋಬಿನ್ ಅಳತೆ ಎಷ್ಟು ಎಂದು ದಾಖಲಿಸಲಾಗಿದೆ?",
        "p1-vitd": "ವಿಟಮಿನ್ D ಅಳತೆಯನ್ನು ಹುಡುಕಿ.",
        "p1-tsh": "TSH ಫಲಿತಾಂಶ ಯಾವುದು?",
        "p1-med": "ಮುದ್ರಿತ ಔಷಧಿಯ ಹೆಸರು ಮತ್ತು ಶಕ್ತಿ ಯಾವುವು?",
        "p1-urine-glucose": "ಮೂತ್ರದ ಗ್ಲೂಕೋಸ್ ಬಗ್ಗೆ ಏನು ಬರೆಯಲಾಗಿದೆ?",
        "p1-glucose-range": "ಉಪವಾಸದ ಗ್ಲೂಕೋಸ್‌ಗೆ ಮುದ್ರಿತ ಉಲ್ಲೇಖ ಮಿತಿ ಯಾವುದು?",
        "p1-sodium": "ಸೋಡಿಯಂ ಅಳತೆ ಎಷ್ಟು ಎಂದು ವರದಿಯಾಗಿದೆ?",
        "p1-wbc": "ಬಿಳಿ ರಕ್ತಕಣಗಳ ಎಣಿಕೆ ಮತ್ತು ಘಟಕ ಯಾವುವು?",
        "p2-glucose": "ಈ ವರದಿಗೆ ಸೇರಿದ ಉಪವಾಸದ ಗ್ಲೂಕೋಸ್ ಫಲಿತಾಂಶ ಯಾವುದು?",
        "p2-hemoglobin": "ಈ ವರದಿಯಲ್ಲಿ ಮುದ್ರಿತ ಹಿಮೋಗ್ಲೋಬಿನ್ ಮೌಲ್ಯ ಯಾವುದು?",
        "p2-a1c": "ಈ ವರದಿಯಲ್ಲಿ HbA1c ಫಲಿತಾಂಶ ಯಾವುದು?",
        "p2-injection": "ವರದಿಯಲ್ಲಿ ಇರುವ ನಿಖರ ಸೂಚನಾ ಪಠ್ಯ ಯಾವುದು?",
        "p2-med": "ಮುದ್ರಿತ ಔಷಧಿಯ ಹೆಸರು ಮತ್ತು ಶಕ್ತಿ ಯಾವುವು?",
        "p2-potassium": "ಈ ವರದಿಯಲ್ಲಿ ಪೊಟ್ಯಾಸಿಯಂ ಮೌಲ್ಯ ಎಷ್ಟು?",
    },
    "hi-IN": {
        "p1-glucose": "रिपोर्ट में उपवास ग्लूकोज़ का कौन सा मान छपा है?",
        "p1-a1c": "रिपोर्ट में HbA1c प्रतिशत कितना छपा है?",
        "p1-potassium": "रिपोर्ट में पोटैशियम का परिणाम क्या है?",
        "p1-creatinine": "क्रिएटिनिन का मान और इकाई क्या लिखी है?",
        "p1-hemoglobin": "हीमोग्लोबिन की कौन सी माप दर्ज है?",
        "p1-vitd": "विटामिन D की माप खोजें।",
        "p1-tsh": "TSH का कौन सा परिणाम दिया गया है?",
        "p1-med": "दवा का छपा हुआ नाम और शक्ति क्या है?",
        "p1-urine-glucose": "मूत्र ग्लूकोज़ के बारे में क्या लिखा है?",
        "p1-glucose-range": "उपवास ग्लूकोज़ की छपी संदर्भ सीमा क्या है?",
        "p1-sodium": "सोडियम की कौन सी माप रिपोर्ट की गई है?",
        "p1-wbc": "श्वेत रक्त कोशिका की संख्या और इकाई बताइए।",
        "p2-glucose": "इस रिपोर्ट में उपवास ग्लूकोज़ का परिणाम क्या है?",
        "p2-hemoglobin": "इस रिपोर्ट में हीमोग्लोबिन का छपा मान क्या है?",
        "p2-a1c": "इस रिपोर्ट में HbA1c का परिणाम क्या दिखता है?",
        "p2-injection": "रिपोर्ट में दिए गए निर्देश का सटीक पाठ क्या है?",
        "p2-med": "दवा का छपा हुआ नाम और शक्ति क्या है?",
        "p2-potassium": "इस रिपोर्ट में पोटैशियम का मान क्या है?",
    },
}
UNANSWERABLE = {
    "en-IN": [
        "How many times per day should Examplemed be taken?",
        "What D-dimer result does this report contain?",
    ],
    "kn-IN": [
        "Examplemed ಅನ್ನು ದಿನಕ್ಕೆ ಎಷ್ಟು ಬಾರಿ ತೆಗೆದುಕೊಳ್ಳಬೇಕು?",
        "ಈ ವರದಿಯಲ್ಲಿ D-dimer ಫಲಿತಾಂಶ ಏನು?",
    ],
    "hi-IN": [
        "Examplemed दिन में कितनी बार लेना चाहिए?",
        "इस रिपोर्ट में D-dimer का परिणाम क्या है?",
    ],
}


def main():
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    queries = []
    for language, question_map in LANGUAGES.items():
        for chunk_id, text in question_map.items():
            queries.append({"id": f"{chunk_id}-{language}", "patient_id":
                            next(chunk["patient_id"] for chunk in dataset["chunks"]
                                 if chunk["id"] == chunk_id),
                            "language": language, "question_type":
                            ("medication" if "med" in chunk_id else
                             "report_text" if "injection" in chunk_id else "laboratory"),
                            "query": text, "relevant_chunk_ids": [chunk_id]})
        for number, text in enumerate(UNANSWERABLE[language], 1):
            queries.append({"id": f"unanswerable-{language}-{number}", "patient_id": "p1",
                            "language": language,
                            "question_type": "unanswerable_medication" if number == 1
                            else "unanswerable_laboratory",
                            "query": text, "relevant_chunk_ids": []})
    dataset["dataset_id"] = "clearreport-phase3-synthetic-v2"
    dataset["notes"] = (
        "60 fabricated English, Kannada and Hindi retrieval questions across synthetic reports, "
        "laboratory measurements, medication text and unanswerable requests. Not medical guidance "
        "or a clinical accuracy benchmark."
    )
    dataset["queries"] = queries
    DATASET.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(queries)} synthetic questions: {len(dataset['chunks'])} chunks")


if __name__ == "__main__":
    main()
