"""Pydantic schemas for the Patient Portal Dynamic AI Care Assistant."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PatientAiChatTurn(BaseModel):
    """Single message turn in the patient's AI conversation history."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class PatientAiChatRequest(BaseModel):
    """Request payload for the Patient AI Care Assistant."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    history: list[PatientAiChatTurn] = Field(default_factory=list, max_length=12)


class PatientAiSuggestedDoctor(BaseModel):
    """Real active doctor matched dynamically from Azure SQL."""

    doctor_id: int
    doctor_name: str
    qualifications: str | None = None
    hospital_id: int
    hospital_name: str
    specialties: list[str] = Field(default_factory=list)
    is_online_enabled: bool = False


class PatientAiSuggestedAction(BaseModel):
    """Actionable deep-link inside the Patient Portal."""

    label: str
    route: str


class PatientAiChatResponse(BaseModel):
    """Dynamic grounded response from the Patient AI Care Assistant."""

    reply: str
    intent: str
    urgency_level: Literal["routine", "soon", "urgent_emergency"] = "routine"
    ai_engine: Literal["azure_openai", "openai", "gemini", "clinical_nlp_grounded"] = (
        "clinical_nlp_grounded"
    )
    suggested_doctors: list[PatientAiSuggestedDoctor] = Field(default_factory=list)
    suggested_actions: list[PatientAiSuggestedAction] = Field(default_factory=list)
    follow_up_prompts: list[str] = Field(default_factory=list)
    disclaimer: str


class PatientAiHealthBriefResponse(BaseModel):
    """Dynamic personalized daily care brief computed from live patient records."""

    greeting: str
    summary: str
    highlights: list[str] = Field(default_factory=list)
    recommended_actions: list[PatientAiSuggestedAction] = Field(default_factory=list)
    ai_engine: Literal["azure_openai", "openai", "gemini", "clinical_nlp_grounded"] = (
        "clinical_nlp_grounded"
    )
