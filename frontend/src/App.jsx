import React, { useEffect, useState } from 'react';
import {
  Brain,
  Cpu,
  Database,
  FileText,
  LogOut,
  Sparkles,
  User,
} from 'lucide-react';
import AuthView from './components/AuthView';
import DatasetAndUpload from './components/DatasetAndUpload';
import { IntegratedAndReport } from './components/EvaluationAndReport';
import PreprocessingAndInference from './components/PreprocessingAndInference';
import ProtectedRoute from './components/ProtectedRoute';
import StudioView from './components/StudioView';
import { api } from './services/api';
import { isSupabaseFrontendConfigured, supabase } from './services/supabaseClient';

const NAV_ITEMS = [
  { id: 'studio', label: 'Assessment Studio', icon: Sparkles },
  { id: 'dataset', label: 'ISLES 2022 Dataset', icon: Database },
  { id: 'history', label: 'Saved History', icon: FileText },
  { id: 'report', label: 'Research Report', icon: FileText },
  { id: 'model', label: 'DeepISLES & Account', icon: Cpu },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('studio');
  const [session, setSession] = useState(null);
  const [authLoading, setAuthLoading] = useState(Boolean(isSupabaseFrontendConfigured));
  const [activeCase, setActiveCase] = useState(null);
  const [interpretation, setInterpretation] = useState(null);
  const [segResult, setSegResult] = useState(null);
  const [clinicalResult, setClinicalResult] = useState(null);
  const [evalResult, setEvalResult] = useState(null);
  const [toast, setToast] = useState(null);

  useEffect(() => {
    if (supabase) {
      supabase.auth.getSession().then(async ({ data }) => {
        if (data?.session) {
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
    setTimeout(() => setToast(null), 4000);
  };

  const handleCaseActivated = async (c) => {
    setActiveCase(c);
    setSegResult(null);
    setEvalResult(null);
    setActiveTab('studio');
    try {
      const interp = await api.interpretCase(c.case_id);
      setInterpretation(interp);
    } catch {
      setInterpretation(null);
    }
    notify(`Loaded case: ${c.case_label}`);
  };

  return (
    <div className="cerebra-shell">
      <aside className="cerebra-sidebar">
        <div className="brand-box">
          <h1 className="brand-title"><Brain size={24} /> CEREBRA</h1>
          <div className="brand-subtitle">
            Ischemic Stroke MRI &amp; Clinical Platform
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {NAV_ITEMS.map((item) => {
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

        <div style={{ marginTop: 'auto', paddingTop: 14, borderTop: '1px solid rgba(255,255,255,0.14)', fontSize: '0.78rem', color: '#bfdbfe' }}>
          {session ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, wordBreak: 'break-all' }}>
                <User size={14} /> {session.user.email}
              </div>
              <button
                className="nav-btn"
                style={{ background: 'rgba(255,255,255,0.1)' }}
                onClick={() => supabase?.auth.signOut()}
              >
                <LogOut size={14} /> Sign Out
              </button>
            </div>
          ) : (
            <span>Research Account Required</span>
          )}
        </div>
      </aside>

      <div className="cerebra-main">
        <header className="topbar">
          <div className="topbar-meta">
            <strong style={{ color: 'var(--blue-900)', fontSize: '0.96rem' }}>
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label || 'Cerebra'}
            </strong>
            {activeCase && <span className="badge badge-blue">Case: {activeCase.case_label}</span>}
          </div>
          <div className="topbar-meta">
            {segResult?.ai_volume && (
              <span className="badge badge-red">AI Vol: {segResult.ai_volume.volume_ml.toFixed(2)} mL</span>
            )}
            {activeCase?.expert_volume && (
              <span className="badge badge-green">Expert Vol: {activeCase.expert_volume.volume_ml.toFixed(2)} mL</span>
            )}
          </div>
        </header>

        <main className="content-area">
          {toast && <div className="alert-box alert-info">{toast}</div>}

          <ProtectedRoute
            session={session}
            authLoading={authLoading}
            onContinueLocal={() => setActiveTab('studio')}
          >
            {activeTab === 'studio' && (
              <StudioView
                activeCase={activeCase}
                onCaseReady={(c) => {
                  setActiveCase(c);
                  setSegResult(null);
                  setEvalResult(null);
                }}
                interpretation={interpretation}
                onInterpretationReady={setInterpretation}
                segResult={segResult}
                onSegmented={setSegResult}
                clinicalResult={clinicalResult}
                onClinicalAnalyzed={(res) => {
                  setClinicalResult(res);
                  notify('Clinical parameters evaluated.');
                }}
                evalResult={evalResult}
                onEvaluated={setEvalResult}
                onNotify={notify}
              />
            )}

            {activeTab === 'dataset' && (
              <DatasetAndUpload mode="dataset" onCaseActivated={handleCaseActivated} />
            )}

            {(activeTab === 'history' || activeTab === 'report') && (
              <IntegratedAndReport
                mode={activeTab}
                activeCase={activeCase}
                segResult={segResult}
                clinicalResult={clinicalResult}
                evalResult={evalResult}
                onSaveSuccess={() => notify('Assessment snapshot saved.')}
              />
            )}

            {activeTab === 'model' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <AuthView session={session} />
                <PreprocessingAndInference
                  mode="inference"
                  activeCase={activeCase}
                  onCaseUpdated={setActiveCase}
                  segResult={segResult}
                  onSegmented={(res) => {
                    setSegResult(res);
                    notify('DeepISLES mask loaded.');
                  }}
                />
              </div>
            )}
          </ProtectedRoute>

          <footer className="disclaimer-footer">
            <strong>Research &amp; Educational Use Only:</strong> Cerebra integrates ISLES 2022 and DeepISLES
            for neuroimaging research and is not intended for clinical diagnosis or treatment decisions.
          </footer>
        </main>
      </div>
    </div>
  );
}
