import React from 'react';
import { CheckCircle2, Circle } from 'lucide-react';

export default function WorkflowBanner({ activeCase, segResult, clinicalResult, evalResult, onNavigate }) {
  const stages = [
    {
      num: 'Stage 1',
      title: 'Brain MRI Scan',
      subtitle: 'DWI, ADC, FLAIR',
      done: Boolean(activeCase?.has_dwi),
      tab: 'dataset',
    },
    {
      num: 'Stage 2',
      title: 'MRI Preprocessing',
      subtitle: 'Normalize & Align',
      done: activeCase?.preprocessing_status === 'completed',
      tab: 'analysis',
    },
    {
      num: 'Stage 3',
      title: 'DeepISLES Model',
      subtitle: 'Pretrained Ensemble',
      done: Boolean(segResult),
      tab: 'inference',
    },
    {
      num: 'Stage 4',
      title: 'AI Lesion Mask',
      subtitle: 'Predicted vs Expert',
      done: Boolean(segResult || activeCase?.has_expert_mask),
      tab: 'viewer2d',
    },
    {
      num: 'Stage 5',
      title: 'Lesion Analysis',
      subtitle: '2D, 3D & Volume',
      done: Boolean(activeCase?.expert_volume || segResult?.ai_volume),
      tab: 'viewer3d',
    },
    {
      num: 'Stage 6',
      title: 'MRI + Clinical',
      subtitle: 'BP, ECG, Labs',
      done: Boolean(clinicalResult),
      tab: 'integrated',
    },
    {
      num: 'Stage 7',
      title: 'Evaluation',
      subtitle: 'Dice, Sens, Prec, F1',
      done: Boolean(evalResult),
      tab: 'evaluation',
    },
  ];

  return (
    <div className="card">
      <div className="card-header" style={{ marginBottom: 10 }}>
        <h3 className="card-title" style={{ fontSize: '0.95rem' }}>
          AI-Powered Ischemic Stroke Lesion Detection and Assessment Workflow
        </h3>
        <span className="badge badge-blue">7-Stage Research Pipeline</span>
      </div>
      <div className="workflow-strip">
        {stages.map((st) => (
          <div
            key={st.num}
            className={`stage-node ${st.done ? 'done' : ''}`}
            onClick={() => onNavigate(st.tab)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === 'Enter' && onNavigate(st.tab)}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="stage-num">{st.num}</span>
              {st.done ? (
                <CheckCircle2 size={15} color="#1565c0" />
              ) : (
                <Circle size={15} color="#94a3b8" />
              )}
            </div>
            <div className="stage-title">{st.title}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{st.subtitle}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
