
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, ConfigDict , field_validator


class ImportantDates(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: Optional[str] = None
    last_date: Optional[str] = None


class Fees(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Optional[str] = None
    currency: Optional[str] = None
    # Optional for compatibility with notices extracted before this field existed.
    type: Optional[Literal[
        "application", "admission", "registration", "examination",
        "tuition", "processing", "counselling", "other"
    ]] = None

    @field_validator("amount", mode="before")
    @classmethod
    def normalize_amount(cls, value):
        if value is None:
            return None

        if isinstance(value, bool):
            raise ValueError("Fee amount cannot be boolean")

        if isinstance(value, (int, float, str)):
            return str(value)

        raise ValueError("Invalid fee amount")


class NoticeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notice_type: Literal[
        "Examination",
        "Admission",
        "Scholarship",
        "Discipline",
        "Administrative",
        "Academic Calendar",
        "General"
    ]

    title: str
    reference_no: Optional[str] = None
    issue_date: Optional[str] = None
    target_audience: Optional[str] = None
    important_dates: ImportantDates = Field(default_factory=ImportantDates)
    fees: Fees = Field(default_factory=Fees)
    action_required: Optional[str] = None
    # Empty on older notice records; never infer a document list.
    required_documents: List[str] = Field(default_factory=list)
    key_points: List[str]
    issued_by: Optional[str] = None
    summary: str


class ChunkExtractionSchema(NoticeSchema):
    """Partial evidence from one segment, not a complete notice."""
    notice_type: Optional[Literal[
        "Examination", "Admission", "Scholarship", "Discipline",
        "Administrative", "Academic Calendar", "General"
    ]] = None
    title: Optional[str] = None
    summary: Optional[str] = None
    key_points: List[str] = Field(default_factory=list)
