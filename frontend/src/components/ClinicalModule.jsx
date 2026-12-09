import React, { useState } from 'react';
import { HeartPulse } from 'lucide-react';
import { api } from '../services/api';

export default function ClinicalModule({ activeCase, clinicalResult, onClinicalAnalyzed }) {
  const [form, setForm] = useState({
    patient_age_years: '',
    patient_sex: 'unknown',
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
            <h2 className="card-title"><HeartPulse size={20} /> Clinical Parameters</h2>
            <div style={{ fontSize: '0.83rem', color: 'var(--text-secondary)' }}>
              Enter vital signs, ECG, blood glucose, CBC, and lipid profile to check for abnormal findings alongside the MRI scan
            </div>
          </div>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="grid-2" style={{ marginBottom: 14 }}>
            <div>
              <label className="field-label">Patient Age (years)</label>
              <input className="input" type="number" min={0} max={125} value={form.patient_age_years} onChange={(e) => setField('patient_age_years', e.target.value)} placeholder="Optional" />
            </div>
            <div>
              <label className="field-label">Sex</label>
              <select className="select" value={form.patient_sex} onChange={(e) => setField('patient_sex', e.target.value)}>
                <option value="unknown">Prefer not to specify</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div className="grid-2">
            <div>
              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Blood Pressure &amp; ECG</h4>
              <div className="grid-2" style={{ marginBottom: 12 }}>
                <div>
                  <label className="field-label">Systolic BP (mmHg)</label>
                  <input className="input" type="number" step="0.1" value={form.systolic_bp} onChange={(e) => setField('systolic_bp', e.target.value)} placeholder="e.g. 120" />
                </div>
                <div>
                  <label className="field-label">Diastolic BP (mmHg)</label>
                  <input className="input" type="number" step="0.1" value={form.diastolic_bp} onChange={(e) => setField('diastolic_bp', e.target.value)} placeholder="e.g. 80" />
                </div>
                <div>
                  <label className="field-label">Heart Rate (bpm)</label>
                  <input className="input" type="number" step="1" value={form.heart_rate} onChange={(e) => setField('heart_rate', e.target.value)} placeholder="e.g. 72" />
                </div>
                <div>
                  <label className="field-label">ECG Rhythm</label>
                  <input className="input" type="text" placeholder="e.g. Normal sinus, AFib" value={form.ecg_rhythm} onChange={(e) => setField('ecg_rhythm', e.target.value)} />
                </div>
              </div>
              <div style={{ marginBottom: 12 }}>
                <label className="field-label">ECG Notes</label>
                <input className="input" type="text" placeholder="Any ST/T wave or conduction findings" value={form.ecg_findings} onChange={(e) => setField('ecg_findings', e.target.value)} />
              </div>

              <h4 style={{ color: 'var(--blue-900)', margin: '0 0 8px' }}>Blood Glucose</h4>
              <div className="grid-3">
                <div>
                  <label className="field-label">Glucose Level</label>
                  <input className="input" type="number" step="0.1" value={form.glucose_value} onChange={(e) => setField('glucose_value', e.target.value)} placeholder="e.g. 95" />
                </div>
                <div>
                  <label className="field-label">Units</label>
                  <select className="select" value={form.glucose_unit} onChange={(e) => setField('glucose_unit', e.target.value)}>
                    <option value="mg/dL">mg/dL</option>
                    <option value="mmol/L">mmol/L</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Test Type</label>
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
              {submitting ? 'Evaluating Clinical Parameters...' : 'Evaluate Clinical Findings'}
            </button>
          </div>
        </form>
      </div>

      {clinicalResult && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Clinical Parameter Findings</h3>
            <div style={{ display: 'flex', gap: 8 }}>
              <span className="badge badge-green">Normal: {clinicalResult.normal_count}</span>
              <span className="badge badge-red">Flagged: {clinicalResult.abnormal_count}</span>
            </div>
          </div>

          {clinicalResult.abnormal_flags.length > 0 ? (
            <table className="table">
              <thead>
                <tr>
                  <th>Measurement</th>
                  <th>Result</th>
                  <th>Normal Range</th>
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
            <p style={{ color: 'var(--text-secondary)', margin: 0 }}>
              Enter one or more measurements above to view clinical interpretations.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
