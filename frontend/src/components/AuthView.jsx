import React, { useState } from 'react';
import { Lock, LogIn, ShieldCheck, UserPlus } from 'lucide-react';
import { isSupabaseFrontendConfigured, supabase } from '../services/supabaseClient';

export default function AuthView({ session, onContinueLocal }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [institution, setInstitution] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!supabase) {
      setError('Supabase frontend credentials (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY) are not configured.');
      return;
    }

    setLoading(true);
    try {
      if (mode === 'login') {
        const { error: signInErr } = await supabase.auth.signInWithPassword({ email, password });
        if (signInErr) throw signInErr;
      } else {
        const { data, error: signUpErr } = await supabase.auth.signUp({
          email,
          password,
          options: {
            data: { full_name: fullName, institution },
          },
        });
        if (signUpErr) throw signUpErr;
        if (!data.session) {
          setMessage('Registration submitted. Check your email to confirm your Supabase account, then sign in.');
        }
      }
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  if (session) {
    return (
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><ShieldCheck size={20} /> Authenticated Research Session</h2>
          <span className="badge badge-green">Supabase Auth Active</span>
        </div>
        <p style={{ margin: '0 0 12px' }}>
          Signed in as <strong>{session.user.email}</strong> (User ID: <code>{session.user.id}</code>).
        </p>
        <button className="btn btn-secondary" onClick={() => supabase?.auth.signOut()}>
          Sign Out
        </button>
      </div>
    );
  }

  return (
    <div style={{ maxWidth: 520, margin: '28px auto' }}>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">
            <Lock size={20} /> {mode === 'login' ? 'Sign In to Cerebra' : 'Create Researcher Account'}
          </h2>
          <span className={`badge ${isSupabaseFrontendConfigured ? 'badge-blue' : 'badge-amber'}`}>
            {isSupabaseFrontendConfigured ? 'Supabase Auth' : 'Supabase Env Pending'}
          </span>
        </div>

        {!isSupabaseFrontendConfigured && (
          <div className="alert-box alert-warn">
            <strong>Supabase frontend env variables not yet populated.</strong> Add{' '}
            <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code> to{' '}
            <code>frontend/.env</code> to enable cloud authentication and PostgreSQL persistence.
            You can continue in local CPU research mode below.
          </div>
        )}

        {error && <div className="alert-box alert-error">{error}</div>}
        {message && <div className="alert-box alert-info">{message}</div>}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {mode === 'register' && (
            <>
              <div>
                <label className="field-label">Full Name</label>
                <input
                  className="input"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Dr. / MSc Researcher"
                  required
                />
              </div>
              <div>
                <label className="field-label">Institution / Lab</label>
                <input
                  className="input"
                  type="text"
                  value={institution}
                  onChange={(e) => setInstitution(e.target.value)}
                  placeholder="Neuroimaging Research Lab"
                />
              </div>
            </>
          )}

          <div>
            <label className="field-label">Email Address</label>
            <input
              className="input"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="researcher@university.edu"
              required
            />
          </div>

          <div>
            <label className="field-label">Password</label>
            <input
              className="input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={6}
              required
            />
          </div>

          <div style={{ display: 'flex', gap: 10, marginTop: 6, flexWrap: 'wrap' }}>
            <button className="btn btn-primary" type="submit" disabled={loading || !isSupabaseFrontendConfigured}>
              {mode === 'login' ? <LogIn size={16} /> : <UserPlus size={16} />}
              {loading ? 'Processing...' : mode === 'login' ? 'Sign In' : 'Register'}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => setMode(mode === 'login' ? 'register' : 'login')}
            >
              {mode === 'login' ? 'Need an account? Register' : 'Already registered? Sign In'}
            </button>
            {!isSupabaseFrontendConfigured && onContinueLocal && (
              <button className="btn btn-secondary" type="button" onClick={onContinueLocal}>
                Continue Local Research Mode
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
