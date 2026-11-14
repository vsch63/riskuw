"""Contract tests for the medical document intelligence safety boundary."""

from services.medical_validation_service import apply_corrections, map_verified_extraction


def _extraction():
    return {
        "applicant_id": "SYN-001",
        "document_id": "DOC-001",
        "document_type": "medical_report",
        "extraction_status": "completed",
        "medical_conditions": [
            {"condition": "Hypertension", "status": "reported", "source_page": 1,
             "source_text": "History of hypertension"},
        ],
        "medical_history": [],
        "measurements": {
            "height": {"value": 180, "unit": "cm", "source_page": 1},
            "weight": {"value": 90, "unit": "kg", "source_page": 1},
            "systolic_bp": {"value": 140, "unit": "mmHg", "source_page": 1},
        },
        "diabetes": {"diabetes_type": "Type 2", "hba1c": {"value": 7.2, "unit": "%", "source_page": 1}},
        "medications": [],
        "laboratory_findings": [],
        "other_findings": [],
        "missing_information": ["diagnosis date"],
        "conflicts": [],
        "review_required": True,
    }


def test_verified_mapping_converts_units_and_keeps_source_profile():
    profile = map_verified_extraction(_extraction())

    fields = profile["underwriting_fields"]
    assert fields["systolic_bp"] == 140
    assert round(fields["height_inches"], 1) == 70.9
    assert round(fields["weight_lbs"], 1) == 198.4
    assert fields["heart_condition"] == "HYPERTENSION"
    assert fields["diabetes_type"] == "TYPE2"
    assert fields["a1c"] == 7.2
    assert profile["missing_information"] == ["diagnosis date"]


def test_missing_diabetes_type_is_not_invented():
    extraction = _extraction()
    extraction["diabetes"] = {"hba1c": {"value": 7.2, "unit": "%"}}
    extraction["medical_conditions"].append({"condition": "Diabetes", "status": "reported"})

    profile = map_verified_extraction(extraction)

    assert "diabetes_type" not in profile["underwriting_fields"]
    assert any("type" in warning.lower() for warning in profile["mapping_warnings"])


def test_reviewer_correction_does_not_mutate_original_extraction():
    original = _extraction()
    corrected = apply_corrections(original, [{
        "path": "measurements.systolic_bp.value",
        "action": "edit",
        "value": 130,
    }])

    assert corrected["measurements"]["systolic_bp"]["value"] == 130
    assert original["measurements"]["systolic_bp"]["value"] == 140
    assert corrected["review_required"] is False
