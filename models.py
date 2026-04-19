from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class LanguagePair(BaseModel):
    source_code: str = "sv"
    target_code: str = "es"
    source_name: str = "Swedish"
    target_name: str = "Spanish"
    target_locale: str | None = "es-ES"

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "LanguagePair":
        self.source_code = self.source_code.strip().lower()
        self.target_code = self.target_code.strip().lower()
        self.source_name = self.source_name.strip()
        self.target_name = self.target_name.strip()
        self.target_locale = self.target_locale.strip() if self.target_locale else None

        if not self.source_code or not self.target_code:
            raise ValueError("Source and target language codes are required.")
        if not self.source_name or not self.target_name:
            raise ValueError("Source and target language names are required.")
        if self.source_code == self.target_code:
            raise ValueError("Source and target languages must be different.")

        return self


class GenerationContext(BaseModel):
    focus_words: list[str] = Field(default_factory=list)
    language_pair: LanguagePair = Field(default_factory=LanguagePair)
    proficiency_level: Literal["A1", "A2", "B1", "B2", "C1", "C2", "A1-A2"] = "A1-A2"

    @model_validator(mode="after")
    def normalize_fields(self) -> "GenerationContext":
        self.proficiency_level = self.proficiency_level.strip().upper()
        clean_focus_words = [word.strip() for word in self.focus_words if word.strip()]
        clean_focus_words = list(dict.fromkeys(clean_focus_words))
        self.focus_words = clean_focus_words
        return self


class FlashCardSet(BaseModel):
    id: str
    name: str
    description: str | None = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class CardValidationResult(BaseModel):
    is_valid: bool
    reason: str | None = None

    @model_validator(mode="after")
    def normalize_reason(self) -> "CardValidationResult":
        self.reason = self.reason.strip() if self.reason else None
        return self


class CardValidationMetadata(BaseModel):
    validator_role: Literal["strict"] = "strict"
    validator_model: str | None = None
    attempt: int = 0
    result: CardValidationResult
    checked_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "CardValidationMetadata":
        self.validator_model = self.validator_model.strip() if self.validator_model else None
        if self.attempt < 0:
            raise ValueError("Validation attempt cannot be negative.")
        return self


class FlashCard(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    front_text: str
    back_text: str
    set_ids: list[str] = Field(default_factory=list)
    source: Literal["manual", "llm"] = "manual"
    generation_context: GenerationContext | None = None
    validation_status: Literal["valid", "invalid"] | None = None
    validation_metadata: CardValidationMetadata | None = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @model_validator(mode="after")
    def normalize_fields(self) -> "FlashCard":
        clean_set_ids = [set_id.strip() for set_id in self.set_ids if set_id and set_id.strip()]
        self.set_ids = list(dict.fromkeys(clean_set_ids))

        if self.source == "llm":
            if self.generation_context is None:
                raise ValueError("LLM cards must include generation_context.")
            if self.validation_status is None:
                raise ValueError("LLM cards must include validation_status.")
            if self.validation_metadata is None:
                raise ValueError("LLM cards must include validation_metadata.")

            status_from_metadata = "valid" if self.validation_metadata.result.is_valid else "invalid"
            if self.validation_status != status_from_metadata:
                raise ValueError("validation_status must match validation_metadata.result.is_valid.")

        return self
