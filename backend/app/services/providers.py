"""No SDKs or outbound provider calls in Phase 0, even with configured keys."""
from app.schemas.providers import Answer, PageExtraction


class ProviderNotImplemented(RuntimeError):
    pass


class MockProviders:
    async def extract(self, page: bytes, page_number: int) -> PageExtraction:
        # Never pretend bytes have been read or fabricate a source excerpt.
        return PageExtraction(
            page_number=page_number, text="",
            uncertainties=["Mock provider: no extraction performed."],
        )

    async def answer(self, question: str, language: str = "en-IN") -> Answer:
        messages = {
            "en-IN": "Mock mode: no report evidence has been processed. A report answer is unavailable.",
            "kn-IN": "ಮಾಕ್ ಮೋಡ್: ವರದಿಯ ಸಾಕ್ಷ್ಯವನ್ನು ಪ್ರಕ್ರಿಯೆಗೊಳಿಸಿಲ್ಲ. ವರದಿಯ ಉತ್ತರ ಲಭ್ಯವಿಲ್ಲ.",
            "hi-IN": "मॉक मोड: रिपोर्ट के साक्ष्य संसाधित नहीं किए गए हैं। रिपोर्ट का उत्तर उपलब्ध नहीं है।",
        }
        if language not in messages:
            raise ValueError("Unsupported language")
        return Answer(
            answer=messages[language], language=language,
            status="insufficient_evidence",
            uncertainties=["No extraction, retrieval or clinical validation in Phase 0."],
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise ProviderNotImplemented("Embeddings are deferred to Phase 3; no fabricated vectors")

    async def transcribe(self, audio: bytes, language: str) -> str:
        raise ProviderNotImplemented("Speech is deferred to Phase 5")

    async def synthesize(self, answer: Answer) -> bytes:
        raise ProviderNotImplemented("Speech is deferred to Phase 5")
