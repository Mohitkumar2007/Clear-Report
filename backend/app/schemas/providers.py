from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Citation(Contract):
    source_id: str = Field(min_length=1)
    page: int = Field(ge=1)


class GroundedClaim(Contract):
    text: str = Field(min_length=1, max_length=1000)
    citations: list[Citation] = Field(min_length=1, max_length=10)


class Answer(Contract):
    answer: str = Field(min_length=1, max_length=8000)
    answer_type: Literal["report_qa"] = "report_qa"
    language: Literal["en-IN", "kn-IN", "hi-IN"] = "en-IN"
    citations: list[Citation] = Field(default_factory=list, max_length=20)
    claims: list[GroundedClaim] = Field(default_factory=list, max_length=20)
    uncertainties: list[str] = Field(default_factory=list, max_length=20)
    review_required: bool = True
    follow_up_questions: list[str] = Field(default_factory=list, max_length=5)
    status: Literal[
        "answered", "insufficient_evidence", "review_required",
        "unsupported_request", "urgent_safety_notice"
    ]


class PageExtraction(Contract):
    page_number: int = Field(ge=1)
    text: str
    review_required: bool = True
    uncertainties: list[str]
    observations: list[dict] = Field(default_factory=list)
    medications: list[dict] = Field(default_factory=list)
    findings: list[dict] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)


class ExtractionProvider(Protocol):
    async def extract(self, page: bytes, page_number: int) -> PageExtraction: ...


class ConversationProvider(Protocol):
    async def answer(self, question: str, language: str = "en-IN") -> Answer: ...


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class ChatRequest(Contract):
    question: str
    language: Literal["en-IN", "kn-IN", "hi-IN"] = "en-IN"
    mode: Literal["patient", "doctor"] = "patient"


class ConversationCreate(Contract):
    mode: Literal["patient", "doctor"] = "patient"


class ExternalAiConsentRequest(Contract):
    accepted: Literal[True]
    policy_version: str = Field(min_length=1, max_length=100)


class SpeechConsentRequest(Contract):
    accepted: Literal[True]
    policy_version: str = Field(min_length=1, max_length=100)


class SpeechTranscription(Contract):
    transcript: str = Field(max_length=8000)
    detected_language: Literal["en-IN", "kn-IN", "hi-IN"] | None = None
    requested_language: Literal["en-IN", "kn-IN", "hi-IN"]
    review_required: Literal[True] = True
    status: Literal["transcribed", "mocked"]


class SpeechSynthesisRequest(Contract):
    conversation_id: UUID
    message_id: UUID
    language: Literal["en-IN", "kn-IN", "hi-IN"]


class ConversationResponse(Contract):
    answer: Answer
    retrieved_evidence: list[dict] = Field(default_factory=list)
    assistant_message_id: UUID
    processing: dict[str, str] = Field(default_factory=dict)


class SpeechProvider(Protocol):
    async def transcribe(self, audio: bytes, language: str) -> str: ...
    async def synthesize(self, answer: Answer) -> bytes: ...
