"""Clinical parameter validation, documented reference ranges, and WHO CVD framework assessment.

Keeps clinical parameter analysis strictly separated from MRI lesion segmentation.
Never fabricates patient values or clinical stroke risk scores.
"""

from typing import Dict, List, Optional
import uuid

from app.schemas.clinical import (
    ClinicalAnalysisResponse,
    ClinicalFlag,
    ClinicalParametersInput,
    WHOCVDRiskAssessmentNote,
)

WHO_GBD_21_REGIONS = [
    "Andean Latin America",
    "Australasia",
    "Caribbean",
    "Central Asia",
    "Central Europe",
    "Central Latin America",
    "Central Sub-Saharan Africa",
    "East Asia",
    "Eastern Europe",
    "Eastern Sub-Saharan Africa",
    "High-income Asia Pacific",
    "High-income North America",
    "North Africa and Middle East",
    "Oceania",
    "South Asia",
    "South-East Asia",
    "Southern Latin America",
    "Southern Sub-Saharan Africa",
    "Tropical Latin America",
    "Western Europe",
    "Western Sub-Saharan Africa",
]


def _classify_range(
    parameter: str,
    display_name: str,
    value: float,
    unit: str,
    low: Optional[float],
    high: Optional[float],
    ref_text: str,
    source: str,
    low_msg: str,
    normal_msg: str,
    high_msg: str,
    borderline_high: Optional[float] = None,
    borderline_msg: Optional[str] = None,
) -> ClinicalFlag:
    if low is not None and value < low:
        return ClinicalFlag(
            parameter=parameter,
            display_name=display_name,
            value=value,
            unit=unit,
            status="low",
            reference_range=ref_text,
            guideline_source=source,
            interpretation=low_msg,
        )
    if high is not None and value > high:
        return ClinicalFlag(
            parameter=parameter,
            display_name=display_name,
            value=value,
            unit=unit,
            status="high",
            reference_range=ref_text,
            guideline_source=source,
            interpretation=high_msg,
        )
    if borderline_high is not None and value >= borderline_high:
        return ClinicalFlag(
            parameter=parameter,
            display_name=display_name,
            value=value,
            unit=unit,
            status="borderline",
            reference_range=ref_text,
            guideline_source=source,
            interpretation=borderline_msg or high_msg,
        )
    return ClinicalFlag(
        parameter=parameter,
        display_name=display_name,
        value=value,
        unit=unit,
        status="normal",
        reference_range=ref_text,
        guideline_source=source,
        interpretation=normal_msg,
    )


def evaluate_who_cvd_suitability(data: ClinicalParametersInput) -> WHOCVDRiskAssessmentNote:
    """Assess whether the 2019 WHO CVD Risk Chart framework applies to this record."""
    reasons: List[str] = []
    applicable = True

    if data.prior_cvd_or_stroke is True:
        applicable = False
        reasons.append(
            "Ineligible: WHO 2019 CVD risk charts apply strictly to primary prevention and exclude "
            "patients with established CVD or prior/acute ischemic stroke."
        )
    elif data.prior_cvd_or_stroke is None:
        applicable = False
        reasons.append(
            "Unknown prior CVD/stroke history: primary-prevention eligibility cannot be confirmed."
        )

    if data.patient_age_years is None:
        applicable = False
        reasons.append("Missing age: WHO 2019 CVD charts are calibrated for adults aged 40-74 years.")
    elif not (40 <= data.patient_age_years <= 74):
        applicable = False
        reasons.append(
            f"Age {data.patient_age_years} years is outside the WHO 2019 chart calibration range (40-74 years)."
        )

    missing_core: List[str] = []
    if data.patient_sex not in ("male", "female"):
        missing_core.append("biological sex (male/female)")
    if data.smoking_status not in ("current", "former", "never"):
        missing_core.append("smoking status")
    if data.systolic_bp is None:
        missing_core.append("systolic blood pressure")
    if data.diabetes_history is None:
        missing_core.append("diabetes mellitus history")
    if data.total_cholesterol is None:
        missing_core.append("total cholesterol (required for lab-based chart; BMI required for non-lab chart)")
    if not data.who_gbd_region:
        missing_core.append("WHO GBD region (one of 21 calibrated regions)")

    if missing_core:
        applicable = False
        reasons.append("Missing WHO chart inputs: " + ", ".join(missing_core) + ".")

    if applicable:
        reasons.append(
            "Input criteria for primary-prevention WHO 2019 lab-based chart metadata are satisfied; "
            "however, Cerebra does not compute or report a clinical risk score in acute stroke MRI cohorts."
        )

    return WHOCVDRiskAssessmentNote(
        framework_name="WHO Cardiovascular Disease (CVD) Risk Charts (2019 Revised)",
        publication_reference="WHO CVD Risk Chart Working Group, The Lancet Global Health 2019; 7(10):e1332-e1345",
        model_versions=[
            "Laboratory-based model (Age, Sex, Smoking, Systolic BP, Diabetes, Total Cholesterol)",
            "Non-laboratory-based model (Age, Sex, Smoking, Systolic BP, BMI)",
        ],
        eligible_population="Adults aged 40-74 years WITHOUT pre-existing CVD or prior stroke (primary prevention only).",
        applicable_regions_count=len(WHO_GBD_21_REGIONS),
        applicable_regions_sample=WHO_GBD_21_REGIONS,
        required_inputs={
            "common": ["Age (40-74)", "Sex", "Smoking status", "Systolic BP (mmHg)", "Diabetes status"],
            "lab_model_addon": ["Total cholesterol (mmol/L or mg/dL)"],
            "non_lab_model_addon": ["BMI (kg/m2)"],
        },
        is_applicable_to_current_record=applicable,
        eligibility_reasons=reasons,
        is_stroke_prediction_model=False,
        limitations_and_disclaimer=[
            "Estimates 10-year combined fatal/non-fatal MI and stroke risk for primary prevention only.",
            "NOT validated for acute ischemic stroke diagnosis, infarct progression, or recurrent stroke prediction.",
            "Excludes neuroimaging features, atrial fibrillation/ECG findings, LDL/HDL subfractions, and renal markers.",
            "Cerebra intentionally withholds synthetic risk scores to preserve scientific validity.",
        ],
    )


def analyze_clinical_parameters(data: ClinicalParametersInput) -> ClinicalAnalysisResponse:
    """Validate and interpret user-entered clinical measurements against established ranges."""
    flags: List[ClinicalFlag] = []

    # 1. Blood Pressure (ACC/AHA 2017 Adult Guidelines)
    if data.systolic_bp is not None:
        if data.systolic_bp >= 180:
            flags.append(
                ClinicalFlag(
                    parameter="systolic_bp",
                    display_name="Systolic Blood Pressure",
                    value=data.systolic_bp,
                    unit="mmHg",
                    status="critical",
                    reference_range="< 120 mmHg (Normal); 120-129 Elevated; >=130 Hypertension",
                    guideline_source="ACC/AHA 2017 Hypertension Guideline",
                    interpretation="Severely elevated (>=180 mmHg, hypertensive crisis threshold).",
                )
            )
        else:
            flags.append(
                _classify_range(
                    "systolic_bp",
                    "Systolic Blood Pressure",
                    data.systolic_bp,
                    "mmHg",
                    low=90.0,
                    high=129.99,
                    borderline_high=120.0,
                    ref_text="< 120 mmHg (Normal)",
                    source="ACC/AHA 2017 Hypertension Guideline",
                    low_msg="Below 90 mmHg (hypotensive range).",
                    normal_msg="Within normal adult systolic BP range (<120 mmHg).",
                    borderline_msg="Elevated systolic BP (120-129 mmHg).",
                    high_msg="Hypertensive range (>=130 mmHg).",
                )
            )

    if data.diastolic_bp is not None:
        flags.append(
            _classify_range(
                "diastolic_bp",
                "Diastolic Blood Pressure",
                data.diastolic_bp,
                "mmHg",
                low=60.0,
                high=79.99,
                ref_text="60-79 mmHg (Normal)",
                source="ACC/AHA 2017 Hypertension Guideline",
                low_msg="Below 60 mmHg.",
                normal_msg="Within normal adult diastolic BP range (<80 mmHg).",
                high_msg="Hypertensive diastolic range (>=80 mmHg).",
            )
        )

    # 2. ECG Heart Rate (AHA Adult Resting Sinus Rate)
    if data.heart_rate is not None:
        flags.append(
            _classify_range(
                "heart_rate",
                "Heart Rate (ECG)",
                data.heart_rate,
                "bpm",
                low=60.0,
                high=100.0,
                ref_text="60-100 bpm (Adult resting)",
                source="AHA Resting Heart Rate Reference",
                low_msg="Bradycardic resting heart rate (<60 bpm).",
                normal_msg="Within normal resting sinus rate (60-100 bpm).",
                high_msg="Tachycardic resting heart rate (>100 bpm).",
            )
        )

    # 3. Blood Glucose (ADA Standards of Care)
    glucose_mg_dl: Optional[float] = None
    if data.glucose_value is not None:
        glucose_mg_dl = (
            data.glucose_value * 18.0182 if data.glucose_unit == "mmol/L" else data.glucose_value
        )
        if data.glucose_fasting_status == "fasting":
            flags.append(
                _classify_range(
                    "glucose",
                    "Blood Glucose (Fasting)",
                    round(glucose_mg_dl, 2),
                    "mg/dL",
                    low=70.0,
                    high=125.99,
                    borderline_high=100.0,
                    ref_text="70-99 mg/dL (Fasting Normal)",
                    source="ADA Standards of Care",
                    low_msg="Hypoglycemic fasting glucose (<70 mg/dL).",
                    normal_msg="Normal fasting plasma glucose (70-99 mg/dL).",
                    borderline_msg="Impaired fasting glucose range (100-125 mg/dL).",
                    high_msg="Diabetes-range fasting glucose (>=126 mg/dL).",
                )
            )
        elif data.glucose_fasting_status == "random":
            flags.append(
                _classify_range(
                    "glucose",
                    "Blood Glucose (Random)",
                    round(glucose_mg_dl, 2),
                    "mg/dL",
                    low=70.0,
                    high=199.99,
                    borderline_high=140.0,
                    ref_text="70-139 mg/dL (Typical random); >=200 mg/dL hyperglycemic",
                    source="ADA Standards of Care",
                    low_msg="Hypoglycemic glucose (<70 mg/dL).",
                    normal_msg="Within typical non-fasting range.",
                    borderline_msg="Moderately elevated random glucose (140-199 mg/dL).",
                    high_msg="Marked hyperglycemia (>=200 mg/dL).",
                )
            )
        else:
            flags.append(
                ClinicalFlag(
                    parameter="glucose",
                    display_name="Blood Glucose (Fasting/Random Unspecified)",
                    value=round(glucose_mg_dl, 2),
                    unit="mg/dL",
                    status="unclassified",
                    reference_range="Specify fasting vs random status for ADA threshold classification",
                    guideline_source="ADA Standards of Care",
                    interpretation="Converted to mg/dL; fasting/random status required for classification.",
                )
            )

    # 4. Complete Blood Count (Adult reference intervals)
    if data.hemoglobin is not None:
        # Sex-aware threshold when biological sex is male/female; otherwise conservative adult union
        hb_low = 13.5 if data.patient_sex == "male" else (12.0 if data.patient_sex == "female" else 12.0)
        hb_high = 17.5 if data.patient_sex == "male" else (15.5 if data.patient_sex == "female" else 17.5)
        flags.append(
            _classify_range(
                "hemoglobin",
                "Haemoglobin",
                data.hemoglobin,
                "g/dL",
                low=hb_low,
                high=hb_high,
                ref_text=f"{hb_low}-{hb_high} g/dL",
                source="Standard Adult Hematology Reference",
                low_msg="Below adult reference range.",
                normal_msg="Within adult reference range.",
                high_msg="Above adult reference range.",
            )
        )

    if data.rbc_count is not None:
        rbc_low = 4.5 if data.patient_sex == "male" else (4.0 if data.patient_sex == "female" else 4.0)
        rbc_high = 5.9 if data.patient_sex == "male" else (5.2 if data.patient_sex == "female" else 5.9)
        flags.append(
            _classify_range(
                "rbc_count",
                "RBC Count",
                data.rbc_count,
                "10^6/uL",
                low=rbc_low,
                high=rbc_high,
                ref_text=f"{rbc_low}-{rbc_high} x10^6/uL",
                source="Standard Adult Hematology Reference",
                low_msg="Below reference interval.",
                normal_msg="Within reference interval.",
                high_msg="Above reference interval.",
            )
        )

    if data.wbc_count is not None:
        flags.append(
            _classify_range(
                "wbc_count",
                "WBC Count",
                data.wbc_count,
                "10^3/uL",
                low=4.5,
                high=11.0,
                ref_text="4.5-11.0 x10^3/uL",
                source="Standard Adult Hematology Reference",
                low_msg="Leukopenia range (<4.5 x10^3/uL).",
                normal_msg="Within adult reference range.",
                high_msg="Leukocytosis range (>11.0 x10^3/uL).",
            )
        )

    if data.platelet_count is not None:
        flags.append(
            _classify_range(
                "platelet_count",
                "Platelet Count",
                data.platelet_count,
                "10^3/uL",
                low=150.0,
                high=450.0,
                ref_text="150-450 x10^3/uL",
                source="Standard Adult Hematology Reference",
                low_msg="Thrombocytopenia range (<150 x10^3/uL).",
                normal_msg="Within adult reference range.",
                high_msg="Thrombocytosis range (>450 x10^3/uL).",
            )
        )

    # 5. Lipid Profile (NCEP ATP III / ACC-AHA)
    if data.total_cholesterol is not None:
        flags.append(
            _classify_range(
                "total_cholesterol",
                "Total Cholesterol",
                data.total_cholesterol,
                "mg/dL",
                low=None,
                high=239.99,
                borderline_high=200.0,
                ref_text="< 200 mg/dL (Desirable)",
                source="NCEP ATP III",
                low_msg="Low.",
                normal_msg="Desirable total cholesterol (<200 mg/dL).",
                borderline_msg="Borderline high (200-239 mg/dL).",
                high_msg="High total cholesterol (>=240 mg/dL).",
            )
        )

    if data.ldl_cholesterol is not None:
        flags.append(
            _classify_range(
                "ldl_cholesterol",
                "LDL Cholesterol",
                data.ldl_cholesterol,
                "mg/dL",
                low=None,
                high=159.99,
                borderline_high=100.0,
                ref_text="< 100 mg/dL (Optimal)",
                source="NCEP ATP III",
                low_msg="Optimal.",
                normal_msg="Optimal LDL cholesterol (<100 mg/dL).",
                borderline_msg="Above optimal / borderline high (100-159 mg/dL).",
                high_msg="High LDL cholesterol (>=160 mg/dL).",
            )
        )

    if data.hdl_cholesterol is not None:
        flags.append(
            _classify_range(
                "hdl_cholesterol",
                "HDL Cholesterol",
                data.hdl_cholesterol,
                "mg/dL",
                low=40.0,
                high=None,
                ref_text=">= 40 mg/dL (>=60 protective)",
                source="NCEP ATP III",
                low_msg="Low HDL cholesterol (<40 mg/dL).",
                normal_msg="Within acceptable/protective HDL range (>=40 mg/dL).",
                high_msg="Protective HDL.",
            )
        )

    if data.triglycerides is not None:
        flags.append(
            _classify_range(
                "triglycerides",
                "Triglycerides",
                data.triglycerides,
                "mg/dL",
                low=None,
                high=199.99,
                borderline_high=150.0,
                ref_text="< 150 mg/dL (Normal)",
                source="NCEP ATP III",
                low_msg="Normal.",
                normal_msg="Normal triglycerides (<150 mg/dL).",
                borderline_msg="Borderline high (150-199 mg/dL).",
                high_msg="High triglycerides (>=200 mg/dL).",
            )
        )

    normal_count = sum(1 for f in flags if f.status == "normal")
    abnormal_count = sum(1 for f in flags if f.status in ("low", "high", "borderline", "critical"))

    return ClinicalAnalysisResponse(
        record_id=str(uuid.uuid4()),
        mri_case_id=data.mri_case_id,
        abnormal_flags=flags,
        normal_count=normal_count,
        abnormal_count=abnormal_count,
        who_cvd_framework=evaluate_who_cvd_suitability(data),
        normalized_values={
            "glucose_mg_dl": round(glucose_mg_dl, 2) if glucose_mg_dl is not None else None,
            "systolic_bp_mmhg": data.systolic_bp,
            "diastolic_bp_mmhg": data.diastolic_bp,
        },
        research_disclaimer=(
            "Clinical parameter summaries are for research and educational documentation only. "
            "Cerebra is not cleared for clinical diagnosis, acute stroke triage, or treatment decisions."
        ),
    )
