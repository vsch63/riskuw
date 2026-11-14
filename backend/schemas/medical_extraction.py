"""Validated contract for medical-document extraction.

The extraction contract deliberately contains source evidence on every finding.
It is an information-extraction result, not an underwriting decision and not a
clinical diagnosis.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SourceEvidence(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_page: int | None = Field(default=None, ge=1)
    source_text: str | None = Field(default=None, max_length=4000)
    uncertain: bool = False


class MedicalCondition(SourceEvidence):
    condition: str = Field(min_length=1, max_length=300)
    status: str | None = Field(default=None, max_length=100)


class MedicalHistory(SourceEvidence):
    history: str = Field(min_length=1, max_length=300)
    status: str | None = Field(default=None, max_length=100)


class Measurement(SourceEvidence):
    value: float | int | str | None = None
    unit: str | None = Field(default=None, max_length=50)


class MedicalMeasurements(BaseModel):
    model_config = ConfigDict(extra="ignore")

    systolic_bp: Measurement | None = None
    diastolic_bp: Measurement | None = None
    height: Measurement | None = None
    weight: Measurement | None = None
    bmi: Measurement | None = None


class DiabetesFinding(SourceEvidence):
    diabetes_type: str | None = Field(default=None, max_length=80)
    glucose: Measurement | None = None
    hba1c: Measurement | None = None


class Medication(SourceEvidence):
    name: str = Field(min_length=1, max_length=300)
    dosage: str | None = Field(default=None, max_length=200)
    frequency: str | None = Field(default=None, max_length=200)


class LaboratoryFinding(SourceEvidence):
    test: str = Field(min_length=1, max_length=300)
    value: float | int | str | None = None
    unit: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=100)


class MedicalExtraction(BaseModel):
    """Strictly reviewable extraction payload returned by the MDIS."""

    model_config = ConfigDict(extra="ignore")

    applicant_id: str = Field(min_length=1, max_length=100)
    document_id: str = Field(min_length=1, max_length=80)
    document_type: str = Field(min_length=1, max_length=60)
    report_date: str | None = None
    extraction_status: Literal["completed"] = "completed"
    medical_conditions: list[MedicalCondition] = Field(default_factory=list)
    medical_history: list[MedicalHistory] = Field(default_factory=list)
    measurements: MedicalMeasurements = Field(default_factory=MedicalMeasurements)
    diabetes: DiabetesFinding | None = None
    medications: list[Medication] = Field(default_factory=list)
    laboratory_findings: list[LaboratoryFinding] = Field(default_factory=list)
    other_findings: list[MedicalCondition] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    review_required: bool = True


def extraction_to_dict(extraction: MedicalExtraction | dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-ready extraction without exposing model internals."""
    if isinstance(extraction, MedicalExtraction):
        return extraction.model_dump(mode="json")
    return MedicalExtraction.model_validate(extraction).model_dump(mode="json")
