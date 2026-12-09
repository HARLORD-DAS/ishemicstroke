import React, { useState } from 'react';
import { HeartPulse, ShieldAlert } from 'lucide-react';
import { api } from '../services/api';

const GBD_REGIONS = [
  'Andean Latin America', 'Australasia', 'Caribbean', 'Central Asia', 'Central Europe',
  'Central Latin America', 'Central Sub-Saharan Africa', 'East Asia', 'Eastern Europe',
  'Eastern Sub-Saharan Africa', 'High-income Asia Pacific', 'High-income North America',
  'North Africa and Middle East', 'Oceania', 'South Asia', 'South-East Asia',
  'Southern Latin America', 'Southern Sub-Saharan Africa', 'Tropical Latin America',
  'Western Europe', 'Western Sub-Saharan Africa',
];

export default function ClinicalModule({ activeCase, clinicalResult, onClinicalAnalyzed }) {
  const [form, setForm] = useState({
    patient_age_years: '',
    patient_sex: 'unknown',
    smoking_status: 'unknown',
    diabetes_history: '',
    prior_cvd_or_stroke: '',
    who_gbd_region: '',
    systolic_bp: '',
    diastolic_bp: '',
    heart_rate: '',
    ecg_rhythm: '',
    ecg_findings: '',
    glucose_value: '',
    glucose_unit: 'mg/dL',
    glucose_fasting_status: 'fasting',
    hemoglobin: '',
    rbc_count: '',
    wbc_count: '',
    platelet_count: '',
    total_cholesterol: '',
    ldl_cholesterol: '',
    hdl_cholesterol: '',
    triglycerides: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const setField = (k, v) => setForm((prev) => ({ ...prev, [k]: v }));
  const numOrNull = (v) => (v === '' || v === null || v === undefined ? null : Number(v));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        mri_case_id: activeCase?.case_id || null,
        patient_age_years: numOrNull(form.patient_age_years),
        patient_sex: form.patient_sex,
        smoking_status: form.smoking_status,
        diabetes_history: form.diabetes_history === '' ? null : form.diabetes_history === 'true',
        prior_cvd_or_stroke: form.prior_cvd_or_stroke === '' ? null : form.prior_cvd_or_stroke === 'true',
        who_gbd_region: form.who_gbd_region || null,
        systolic_bp: numOrNull(form.systolic_bp),
        diastolic_bp: numOrNull(form.diastolic_bp),
        heart_rate: numOrNull(form.heart_rate),
        ecg_rhythm: form.ecg_rhythm || null,
        ecg_findings: form.ecg_findings || null,
        glucose_value: numOrNull(form.glucose_value),
        glucose_unit: form.glucose_unit,
        glucose_fasting_status: form.glucose_fasting_status || null,
        hemoglobin: numOrNull(form.hemoglobin),
        rbc_count: numOrNull(form.rbc_count),
        wbc_count: numOrNull(form.wbc_count),
        platelet_count: numOrNull(form.platelet_count),
        total_cholesterol: numOrNull(form.total_cholesterol),
        ldl_cholesterol: numOrNull(form.ldl_cholesterol),
        hdl_cholesterol: numOrNull(form.hdl_cholesterol),
        triglycerides: numOrNull(form.triglycerides),
      };
      const res = await api.analyzeClinical(payload);
      onClinicalAnalyzed(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title"><HeartPulse size={20} /> Stage 6 — Clinical Parameter Entry &amp; Analysis</h2>
            <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              Patient-entered clinical measurements kept strictly separated from MRI lesion segmentation
            </div>
          </div>
          <span className="badge badge-blue">No Synthetic Values</span>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Demographics &amp; WHO CVD Framework Inputs</h4>
          <div className="grid-4" style={{ marginBottom: 14 }}>
            <div>
              <label className="field-label">Age (years)</label>
              <input className="input" type="number" min={0} max={125} value={form.patient_age_years} onChange={(e) => setField('patient_age_years', e.target.value)} />
            </div>
            <div>
              <label className="field-label">Biological Sex</label>
              <select className="select" value={form.patient_sex} onChange={(e) => setField('patient_sex', e.target.value)}>
                <option value="unknown">Unspecified</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="field-label">Smoking Status</label>
              <select className="select" value={form.smoking_status} onChange={(e) => setField('smoking_status', e.target.value)}>
                <option value="unknown">Unspecified</option>
                <option value="never">Never</option>
                <option value="former">Former</option>
                <option value="current">Current</option>
              </select>
            </div>
            <div>
              <label className="field-label">Prior CVD / Stroke History</label>
              <select className="select" value={form.prior_cvd_or_stroke} onChange={(e) => setField('prior_cvd_or_stroke', e.target.value)}>
                <option value="">Unspecified</option>
                <option value="true">Yes (Established CVD / Stroke)</option>
                <option value="false">No (Primary Prevention)</option>
              </select>
            </div>
            <div>
              <label className="field-label">Diabetes History</label>
              <select className="select" value={form.diabetes_history} onChange={(e) => setField('diabetes_history', e.target.value)}>
                <option value="">Unspecified</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </div>
            <div>
              <label className="field-label">WHO GBD Region</label>
              <select className="select" value={form.who_gbd_region} onChange={(e) => setField('who_gbd_region', e.target.value)}>
                <option value="">Select GBD Region</option>
                {GBD_REGIONS.map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid-2">
            <div>
              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Blood Pressure &amp; ECG</h4>
              <div className="grid-2" style={{ marginBottom: 12 }}>
                <div>
                  <label className="field-label">Systolic BP (mmHg)</label>
                  <input className="input" type="number" step="0.1" value={form.systolic_bp} onChange={(e) => setField('systolic_bp', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">Diastolic BP (mmHg)</label>
                  <input className="input" type="number" step="0.1" value={form.diastolic_bp} onChange={(e) => setField('diastolic_bp', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">Heart Rate (bpm)</label>
                  <input className="input" type="number" step="1" value={form.heart_rate} onChange={(e) => setField('heart_rate', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">ECG Rhythm</label>
                  <input className="input" type="text" placeholder="e.g., Sinus rhythm, AFib" value={form.ecg_rhythm} onChange={(e) => setField('ecg_rhythm', e.target.value)} />
                </div>
              </div>
              <div style={{ marginBottom: 12 }}>
                <label className="field-label">ECG Findings</label>
                <input className="input" type="text" placeholder="Optional ECG interpretation notes" value={form.ecg_findings} onChange={(e) => setField('ecg_findings', e.target.value)} />
              </div>

              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Blood Glucose</h4>
              <div className="grid-3">
                <div>
                  <label className="field-label">Glucose Value</label>
                  <input className="input" type="number" step="0.1" value={form.glucose_value} onChange={(e) => setField('glucose_value', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">Units</label>
                  <select className="select" value={form.glucose_unit} onChange={(e) => setField('glucose_unit', e.target.value)}>
                    <option value="mg/dL">mg/dL</option>
                    <option value="mmol/L">mmol/L</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Status</label>
                  <select className="select" value={form.glucose_fasting_status} onChange={(e) => setField('glucose_fasting_status', e.target.value)}>
                    <option value="fasting">Fasting</option>
                    <option value="random">Random</option>
                  </select>
                </div>
              </div>
            </div>

            <div>
              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Complete Blood Count (CBC)</h4>
              <div className="grid-2" style={{ marginBottom: 12 }}>
                <div>
                  <label className="field-label">Haemoglobin (g/dL)</label>
                  <input className="input" type="number" step="0.1" value={form.hemoglobin} onChange={(e) => setField('hemoglobin', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">RBC Count (10⁶/µL)</label>
                  <input className="input" type="number" step="0.01" value={form.rbc_count} onChange={(e) => setField('rbc_count', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">WBC Count (10³/µL)</label>
                  <input className="input" type="number" step="0.1" value={form.wbc_count} onChange={(e) => setField('wbc_count', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">Platelet Count (10³/µL)</label>
                  <input className="input" type="number" step="1" value={form.platelet_count} onChange={(e) => setField('platelet_count', e.target.value)} />
                </div>
              </div>

              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Lipid Profile (mg/dL)</h4>
              <div className="grid-2">
                <div>
                  <label className="field-label">Total Cholesterol</label>
                  <input className="input" type="number" step="1" value={form.total_cholesterol} onChange={(e) => setField('total_cholesterol', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">LDL Cholesterol</label>
                  <input className="input" type="number" step="1" value={form.ldl_cholesterol} onChange={(e) => setField('ldl_cholesterol', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">HDL Cholesterol</label>
                  <input className="input" type="number" step="1" value={form.hdl_cholesterol} onChange={(e) => setField('hdl_cholesterol', e.target.value)} />
                </div>
                <div>
                  <label className="field-label">Triglycerides</label>
                  <input className="input" type="number" step="1" value={form.triglycerides} onChange={(e) => setField('triglycerides', e.target.value)} />
                </div>
              </div>
            </div>
          </div>

          <div style={{ marginTop: 16 }}>
            <button className="btn btn-primary" type="submit" disabled={submitting}>
              {submitting ? 'Validating & Analyzing...' : 'Analyze Clinical Parameters'}
            </button>
          </div>
        </form>
      </div>

      {clinicalResult && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Clinical Parameter Reference Evaluation</h3>
            <div style={{ display: 'flex', gap: 8 }}>
              <span className="badge badge-green">Normal: {clinicalResult.normal_count}</span>
              <span className="badge badge-red">Abnormal / Borderline: {clinicalResult.abnormal_count}</span>
            </div>
          </div>

          {clinicalResult.abnormal_flags.length > 0 ? (
            <table className="table" style={{ marginBottom: 16 }}>
              <thead>
                <tr>
                  <th>Parameter</th>
                  <th>Measured</th>
                  <th>Reference Range</th>
                  <th>Status</th>
                  <th>Interpretation</th>
                </tr>
              </thead>
              <tbody>
                {clinicalResult.abnormal_flags.map((f) => (
                  <tr key={f.parameter}>
                    <td><strong>{f.display_name}</strong></td>
                    <td>{f.value} {f.unit}</td>
                    <td>{f.reference_range}</td>
                    <td>
                      <span
                        className={`badge ${
                          f.status === 'normal'
                            ? 'badge-green'
                            : f.status === 'borderline'
                            ? 'badge-amber'
                            : f.status === 'unclassified'
                            ? 'badge-slate'
                            : 'badge-red'
                        }`}
                      >
                        {f.status.toUpperCase()}
                      </span>
                    </td>
                    <td>{f.interpretation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ color: 'var(--text-secondary)' }}>No numeric clinical values entered to classify.</p>
          )}

          <div className="alert-box alert-info">
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, marginBottom: 6 }}>
              <ShieldAlert size={16} /> {clinicalResult.who_cvd_framework.framework_name}
            </div>
            <div style={{ fontSize: '0.83rem', marginBottom: 6 }}>
              <strong>Eligible Population:</strong> {clinicalResult.who_cvd_framework.eligible_population}
            </div>
            <div style={{ fontSize: '0.83rem', marginBottom: 6 }}>
              <strong>Applicable to Current Record:</strong>{' '}
              {clinicalResult.who_cvd_framework.is_applicable_to_current_record ? 'Input criteria met (Primary Prevention only)' : 'Not Applicable'}
            </div>
            <ul style={{ margin: '0 0 6px 18px', padding: 0, fontSize: '0.82rem' }}>
              {clinicalResult.who_cvd_framework.eligibility_reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
              {clinicalResult.who_cvd_framework.limitations_and_disclaimer.map((d, i) => (
                <li key={`d-${i}`}>{d}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
