"""HTTP contract for /ask. Identity never travels in the JSON body."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

NOT_FOUND = "I could not find this information in the authorised university sources."
AnswerType = Literal["retrieved_fact", "calculated", "not_found",
                     "clarification_needed", "refused", "conflict_flagged"]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    as_of_date: date = Field(default_factory=date.today)


class Citation(BaseModel):
    doc_id: str
    title: str
    section: str | None = None
    page: int | None = Field(default=None, ge=1)
    version: str
    effective_from: date

    @model_validator(mode="after")
    def check_location(self):
        if not self.section and self.page is None:
            raise ValueError("Provide section or page")
        return self


class AskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trace_id: str
    answer: str
    answer_type: AnswerType
    citations: list[Citation] = []
    tools_invoked: list[dict] = []
    applied_rules: list[dict] = []
    conflicts_detected: list[dict | str] = []
    explanation: str = ""
    as_of_date: date

    @model_validator(mode="after")
    def check_answer(self):
        if self.answer_type == "not_found" and self.answer != NOT_FOUND:
            raise ValueError("not_found must use the exact required message")
        if self.answer_type in ("retrieved_fact", "conflict_flagged") and not self.citations:
            raise ValueError(f"{self.answer_type} needs citations")
        if self.answer_type == "conflict_flagged" and len({c.doc_id for c in self.citations}) < 2:
            raise ValueError("conflict_flagged must cite both sources")
        if self.answer_type == "refused" and self.tools_invoked:
            raise ValueError("A refusal runs no tools")
        return self
