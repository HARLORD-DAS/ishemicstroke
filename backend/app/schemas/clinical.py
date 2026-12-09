"""Pydantic schemas for clinical parameters and WHO CVD risk framework analysis."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class ClinicalParametersInput(BaseModel):
    mri_case_id: Optional[str] = None
    patient_age_years: Optional[int] = Field(default=None, ge=0, le=125)
    patient_sex: Optional[Literal["male", "female", "other", "unknown"]] = None
    smoking_status: Optional[Literal["current", "former", "never", "unknown"]] = None
    diabetes_history: Optional[bool] = None
    prior_cvd_or_stroke: Optional[bool] = None
    who_gbd_region: Optional[str] = None

    # Blood Pressure
    systolic_bp: Optional[float] = Field(default=None, gt=30, lt=350, description="mmHg")
    diastolic_bp: Optional[float] = Field(default=None, gt=20, lt=250, description="mmHg")

    # ECG
    heart_rate: Optional[float] = Field(default=None, gt=15, lt=300, description="bpm")
    ecg_rhythm: Optional[str] = Field(default=None, max_length=120)
    ecg_findings: Optional[str] = Field(default=None, max_length=500)

    # Blood Glucose
    glucose_value: Optional[float] = Field(default=None, ge=0, le=2000)
    glucose_unit: Literal["mg/dL", "mmol/L"] = "mg/dL"
    glucose_fasting_status: Optional[Literal["fasting", "random"]] = None

    # CBC
    hemoglobin: Optional[float] = Field(default=None, ge=0, le=30, description="g/dL")
    rbc_count: Optional[float] = Field(default=None, ge=0, le=15, description="10^6/uL (millions/mm3)")
    wbc_count: Optional[float] = Field(default=None, ge=0, le=500, description="10^3/uL")
    platelet_count: Optional[float] = Field(default=None, ge=0, le=3000, description="10^3/uL")

    # Lipid Profile
    total_cholesterol: Optional[float] = Field(default=None, ge=0, le=2000, description="mg/dL")
    ldl_cholesterol: Optional[float] = Field(default=None, ge=0, le=1500, description="mg/dL")
    hdl_cholesterol: Optional[float] = Field(default=None, ge=0, le=500, description="mg/dL")
    triglycerides: Optional[float] = Field(default=None, ge=0, le=5000, description="mg/dL")

    @model_validator(mode="after")
    def validate_bp_order(self) -> "ClinicalParametersInput":
        if self.systolic_bp is not None and self.diastolic_bp is not None:
            if self.systolic_bp <= self.diastolic_bp:
                raise ValueError("Systolic BP must be greater than Diastolic BP.")
        return self


class ClinicalFlag(BaseModel):
    parameter: str
    display_name: str
    value: float
    unit: str
    status: Literal["normal", "borderline", "high", "low", "critical", "unclassified"]
    reference_range: str
    guideline_source: str
    interpretation: str


class WHOCVDRiskAssessmentNote(BaseModel):
    framework_name: str
    publication_reference: str
    model_versions: List[str]
    eligible_population: str
    applicable_regions_count: int
    applicable_regions_sample: List[str]
    required_inputs: Dict[str, List[str]]
    is_applicable_to_current_record: bool
    eligibility_reasons: List[str]
    is_stroke_prediction_model: bool = False
    limitations_and_disclaimer: List[str]


class ClinicalAnalysisResponse(BaseModel):
    record_id: str
    mri_case_id: Optional[str] = None
    data_source: str = "User-Entered Clinical Parameters (Separated from MRI Segmentation)"
    abnormal_flags: List[ClinicalFlag]
    normal_count: int
    abnormal_count: int
    who_cvd_framework: WHOCVDRiskAssessmentNote
    normalized_values: Dict[str, Optional[float]]
    research_disclaimer: str
