import React from 'react';
import AuthView from './AuthView';
import { isSupabaseFrontendConfigured } from '../services/supabaseClient';

/**
 * Guards protected research modules when Supabase Auth is configured.
 * Allows local research mode only when Supabase env variables are unconfigured.
 */
export default function ProtectedRoute({ session, authLoading, children, onContinueLocal }) {
  if (authLoading) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
          Verifying Supabase authentication session...
        </p>
      </div>
    );
  }

  if (isSupabaseFrontendConfigured && !session) {
    return (
      <div>
        <div className="alert-box alert-info">
          <strong>Protected Route:</strong> Sign in with your Supabase account to access MRI analysis,
          clinical parameters, and saved research records.
        </div>
        <AuthView session={session} onContinueLocal={onContinueLocal} />
      </div>
    );
  }

  return children;
}
