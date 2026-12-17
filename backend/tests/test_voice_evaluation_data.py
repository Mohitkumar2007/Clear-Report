import json
from pathlib import Path


def test_synthetic_voice_evaluation_cases_cover_languages_and_safety_categories():
    path = Path(__file__).parents[2] / "docs" / "evaluation" / "voice-cases.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len(cases) >= 30
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["language"] for case in cases} == {"en-IN", "kn-IN", "hi-IN"}
    assert {"medication_name", "quantity", "decimal_value", "measurement_unit",
            "mixed_language", "unanswerable"} <= {case["category"] for case in cases}
    assert all(case["transcript"].strip() and case["tts_text"].strip() for case in cases)
