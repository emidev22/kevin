"""Versioned configuration and validation for private consent questionnaires."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConsentQuestion(BaseModel):
    """A question with stable option keys and editable display text."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    options: dict[str, str] = Field(min_length=2)


class ConsentQuestionnaire(BaseModel):
    """A specific questionnaire version retained with every submission."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1)
    questions: list[ConsentQuestion] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_keys(self) -> ConsentQuestionnaire:
        """Reject ambiguous question identifiers."""
        if len({question.key for question in self.questions}) != len(self.questions):
            raise ValueError("Consent question keys must be unique")
        return self

    def validate_answers(self, answers: dict[str, str]) -> None:
        """Require one configured answer per question without revealing answers on failure."""
        if answers.keys() != {question.key for question in self.questions}:
            raise ValueError("Consent answers must cover the configured questions")
        if any(answers[question.key] not in question.options for question in self.questions):
            raise ValueError("A consent answer is outside the configured options")
