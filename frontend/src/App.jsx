import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Box,
  Brain,
  CheckSquare,
  Cpu,
  Database,
  FileText,
  HeartPulse,
  History,
  Layers,
  LayoutDashboard,
  Lock,
  Upload,
} from 'lucide-react';
import AuthView from './components/AuthView';
import ClinicalModule from './components/ClinicalModule';
import DatasetAndUpload from './components/DatasetAndUpload';
import { EvaluationPanel, IntegratedAndReport, VolumePanel } from './components/EvaluationAndReport';
import LesionViewer3D from './components/LesionViewer3D';
import MriViewer2D from './components/MriViewer2D';
import PreprocessingAndInference from './components/PreprocessingAndInference';
import ProtectedRoute from './components/ProtectedRoute';
import WorkflowBanner from './components/WorkflowBanner';
import { api } from './services/api';
import { isSupabaseFrontendConfigured, supabase } from './services/supabaseClient';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Main Dashboard', icon: LayoutDashboard, section: 'Overview' },
  { id: 'auth', label: 'Account & Auth', icon: Lock, section: 'Overview' },
  { id: 'dataset', label: 'Dataset Selection', icon: Database, section: 'Stage 1 & 2' },
  { id: 'upload', label: 'MRI Upload', icon: Upload, section: 'Stage 1 & 2' },
  { id: 'analysis', label: 'MRI Preprocessing', icon: Activity, section: 'Stage 1 & 2' },
  { id: 'inference', label: 'DeepISLES Inference', icon: Cpu, section: 'Stage 3 & 4' },
  { id: 'viewer2d', label: '2D MRI Viewer', icon: Layers, section: 'Stage 5' },
  { id: 'viewer3d', label: '3D Lesion View', icon: Box, section: 'Stage 5' },
  { id: 'volume', label: 'Lesion Volume', icon: BarChart3, section: 'Stage 5' },
  { id: 'clinical', label: 'Clinical Parameters', icon: HeartPulse, section: 'Stage 6' },
  { id: 'integrated', label: 'Integrated Analysis', icon: Brain, section: 'Stage 6' },
  { id: 'evaluation', label: 'Segmentation Eval', icon: CheckSquare, section: 'Stage 7' },
  { id: 'history', label: 'Saved History', icon: History, section: 'Records' },
  { id: 'report', label: 'Research Report', icon: FileText, section: 'Records' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [session, setSession] = useState(null);
  const [authLoading, setAuthLoading] = useState(Boolean(isSupabaseFrontendConfigured));
  const [health, setHealth] = useState(null);
  const [activeCase, setActiveCase] = useState(null);
  const [segResult, setSegResult] = useState(null);
  const [clinicalResult, setClinicalResult] = useState(null);
  const [evalResult, setEvalResult] = useState(null);
  const [toast, setToast] = useState(null);

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => setHealth({ status: 'unreachable' }));
    if (supabase) {
      supabase.auth.getSession().then(async ({ data }) => {
        if (data?.session) {
          // Verify session against Supabase Auth server (handles deleted/revoked users)
          const { data: userCheck, error } = await supabase.auth.getUser();
          setSession(error || !userCheck?.user ? null : data.session);
        } else {
          setSession(null);
        }
        setAuthLoading(false);
      });
      const { data: sub } = supabase.auth.onAuthStateChange((_ev, s) => {
        setSession(s);
        setAuthLoading(false);
      });
      return () => sub.subscription.unsubscribe();
    }
    setAuthLoading(false);
  }, []);

  const notify = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4500);
  };

  const handleCaseActivated = (c) => {
    setActiveCase(c);
    setSegResult(null);
    setEvalResult(null);
    notify(`Loaded & preprocessed case: ${c.case_label}`);
    setActiveTab('analysis');
  };

  const handleSegmented = (res) => {
    setSegResult(res);
    notify('AI-predicted lesion mask loaded.');
  };

  const sections = [...new Set(NAV_ITEMS.map((i) => i.section))];

  return (
    <div className="cerebra-shell">
      <aside className="cerebra-sidebar">
        <div className="brand-box">
          <h1 className="brand-title"><Brain size={24} /> CEREBRA</h1>
          <div className="brand-subtitle">
            Ischemic Stroke Lesion Detection &amp; Assessment Platform
          </div>
        </div>

        {sections.map((sec) => (
          <div key={sec}>
            <div className="nav-section-label">{sec}</div>
            {NAV_ITEMS.filter((i) => i.section === sec).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  className={`nav-btn ${activeTab === item.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(item.id)}
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        ))}
      </aside>

      <div className="cerebra-main">
        <header className="topbar">
          <div className="topbar-meta">
            <span className={`badge ${health?.status === 'ok' ? 'badge-green' : 'badge-red'}`}>
              Backend: {health?.status === 'ok' ? 'Online (CPU Mode)' : 'Checking...'}
            </span>
            <span className={`badge ${health?.supabase?.connected ? 'badge-green' : 'badge-amber'}`}>
              Supabase: {health?.supabase?.connected ? 'Connected' : isSupabaseFrontendConfigured ? 'Configured' : 'Env Pending'}
            </span>
            <span className={`badge ${health?.deepisles_ready ? 'badge-green' : 'badge-amber'}`}>
              DeepISLES: {health?.deepisles_ready ? 'Ready' : 'Remote Colab / Import Mode'}
            </span>
          </div>
          <div className="topbar-meta">
            {activeCase && <span className="badge badge-blue">Case: {activeCase.case_label}</span>}
            <button className="btn btn-secondary" style={{ padding: '5px 11px' }} onClick={() => setActiveTab('auth')}>
              {session ? session.user.email : 'Local Research Session'}
            </button>
          </div>
        </header>

        <main className="content-area">
          {toast && <div className="alert-box alert-info">{toast}</div>}

          <WorkflowBanner
            activeCase={activeCase}
            segResult={segResult}
            clinicalResult={clinicalResult}
            evalResult={evalResult}
            onNavigate={setActiveTab}
          />

          {activeTab === 'auth' && (
            <AuthView session={session} onContinueLocal={() => setActiveTab('dashboard')} />
          )}

          {activeTab !== 'auth' && (
            <ProtectedRoute
              session={session}
              authLoading={authLoading}
              onContinueLocal={() => setActiveTab('dashboard')}
            >
              {activeTab === 'dashboard' && (
                <div>
                  <div className="grid-2">
                    <div className="card">
                      <h2 className="card-title"><Database size={20} /> Getting Started</h2>
                      <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                        Cerebra implements the complete 7-stage MSc research workflow for ischemic stroke MRI
                        analysis using the official <strong>ISLES 2022</strong> dataset and{' '}
                        <strong>ezequieldlrosa/DeepIsles</strong>.
                      </p>
                      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                        <button className="btn btn-primary" onClick={() => setActiveTab('dataset')}>
                          Browse ISLES 2022 / Sample
                        </button>
                        <button className="btn btn-secondary" onClick={() => setActiveTab('upload')}>
                          Upload DWI / ADC / FLAIR
                        </button>
                      </div>
                    </div>

                    <div className="card">
                      <h2 className="card-title"><Cpu size={20} /> Active Case Summary</h2>
                      {activeCase ? (
                        <div style={{ fontSize: '0.86rem' }}>
                          <div><strong>Case:</strong> {activeCase.case_label}</div>
                          <div><strong>Grid:</strong> {activeCase.spatial_metadata?.dimensions?.join(' × ')}</div>
                          <div><strong>Spacing:</strong> {activeCase.spatial_metadata?.voxel_spacing_mm?.join(' × ')} mm</div>
                          <div><strong>Expert Volume:</strong> {activeCase.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(3)} mL` : 'Not attached'}</div>
                          <div><strong>AI Volume:</strong> {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(3)} mL` : 'Pending inference'}</div>
                        </div>
                      ) : (
                        <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)' }}>
                          No MRI case loaded yet. Start at Stage 1 by selecting a dataset case or uploading scans.
                        </p>
                      )}
                    </div>
                  </div>
                  <VolumePanel activeCase={activeCase} segResult={segResult} />
                  <IntegratedAndReport
                    mode="integrated"
                    activeCase={activeCase}
                    segResult={segResult}
                    clinicalResult={clinicalResult}
                    evalResult={evalResult}
                    onSaveSuccess={() => notify('Analysis snapshot saved.')}
                  />
                </div>
              )}

              {(activeTab === 'dataset' || activeTab === 'upload') && (
                <DatasetAndUpload mode={activeTab} onCaseActivated={handleCaseActivated} />
              )}

              {(activeTab === 'analysis' || activeTab === 'inference') && (
                <PreprocessingAndInference
                  mode={activeTab}
                  activeCase={activeCase}
                  onCaseUpdated={setActiveCase}
                  segResult={segResult}
                  onSegmented={handleSegmented}
                />
              )}

              {activeTab === 'viewer2d' && <MriViewer2D activeCase={activeCase} segResult={segResult} />}
              {activeTab === 'viewer3d' && <LesionViewer3D activeCase={activeCase} segResult={segResult} />}
              {activeTab === 'volume' && <VolumePanel activeCase={activeCase} segResult={segResult} />}

              {activeTab === 'clinical' && (
                <ClinicalModule
                  activeCase={activeCase}
                  clinicalResult={clinicalResult}
                  onClinicalAnalyzed={(res) => {
                    setClinicalResult(res);
                    notify('Clinical parameters validated and analyzed.');
                  }}
                />
              )}

              {(activeTab === 'integrated' || activeTab === 'history' || activeTab === 'report') && (
                <IntegratedAndReport
                  mode={activeTab}
                  activeCase={activeCase}
                  segResult={segResult}
                  clinicalResult={clinicalResult}
                  evalResult={evalResult}
                  onSaveSuccess={() => notify('Analysis snapshot saved.')}
                />
              )}

              {activeTab === 'evaluation' && (
                <EvaluationPanel
                  activeCase={activeCase}
                  segResult={segResult}
                  evalResult={evalResult}
                  onEvaluated={(res) => {
                    setEvalResult(res);
                    notify('Segmentation evaluation metrics computed.');
                  }}
                />
              )}
            </ProtectedRoute>
          )}

          <footer className="disclaimer-footer">
            <strong>Research &amp; Educational Use Only:</strong> Cerebra is an MSc research platform built on
            ISLES 2022 and DeepISLES. It is not a certified medical device and must not be used for clinical
            diagnosis or acute stroke treatment decisions.
          </footer>
        </main>
      </div>
    </div>
  );
}
