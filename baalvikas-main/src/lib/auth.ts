/**
 * Authentication Utilities
 * 
 * Handles session management and localStorage operations
 * for authenticated users.
 * 
 * @module lib/auth
 * @version 1.0.0
 */

import { STORAGE_KEYS } from '@/constants';

// ==========================================
// TYPES
// ==========================================

export interface AuthSession {
  worker_id: string;
  worker_name: string;
  center_id: string;
  center_name: string;
  phone: string;
  loginTime: string;
}

// ==========================================
// SESSION MANAGEMENT
// ==========================================

/**
 * Save authentication session to localStorage
 */
export function saveAuthSession(session: AuthSession): void {
  try {
    // Save complete session
    localStorage.setItem(STORAGE_KEYS.AUTH_SESSION, JSON.stringify(session));
    
    // Also save individual values for quick access
    localStorage.setItem(STORAGE_KEYS.WORKER_ID, session.worker_id);
    localStorage.setItem(STORAGE_KEYS.CENTER_ID, session.center_id);
    
    console.log('[Auth] Session saved:', {
      worker_id: session.worker_id,
      center_id: session.center_id,
      worker_name: session.worker_name,
    });
  } catch (error) {
    console.error('[Auth] Failed to save session:', error);
    throw new Error('Failed to save authentication session');
  }
}

/**
 * Get current authentication session
 */
export function getAuthSession(): AuthSession | null {
  try {
    const sessionStr = localStorage.getItem(STORAGE_KEYS.AUTH_SESSION);
    if (!sessionStr) {
      return null;
    }
    
    const session = JSON.parse(sessionStr) as AuthSession;
    return session;
  } catch (error) {
    console.error('[Auth] Failed to get session:', error);
    return null;
  }
}

/**
 * Clear authentication session
 */
export function clearAuthSession(): void {
  try {
    localStorage.removeItem(STORAGE_KEYS.AUTH_SESSION);
    localStorage.removeItem(STORAGE_KEYS.WORKER_ID);
    localStorage.removeItem(STORAGE_KEYS.CENTER_ID);
    
    console.log('[Auth] Session cleared');
  } catch (error) {
    console.error('[Auth] Failed to clear session:', error);
  }
}

/**
 * Check if user is authenticated
 */
export function isAuthenticated(): boolean {
  const session = getAuthSession();
  return session !== null && !!session.worker_id && !!session.center_id;
}

// ==========================================
// QUICK ACCESS FUNCTIONS
// ==========================================

/**
 * Get current worker ID
 */
export function getWorkerId(): string | null {
  return localStorage.getItem(STORAGE_KEYS.WORKER_ID);
}

/**
 * Get current center ID
 */
export function getCenterId(): string | null {
  return localStorage.getItem(STORAGE_KEYS.CENTER_ID);
}

/**
 * Get worker name
 */
export function getWorkerName(): string | null {
  const session = getAuthSession();
  return session?.worker_name || null;
}

/**
 * Get center name
 */
export function getCenterName(): string | null {
  const session = getAuthSession();
  return session?.center_name || null;
}

// ==========================================
// VALIDATION
// ==========================================

/**
 * Validate session is complete and valid
 */
export function validateSession(session: AuthSession): boolean {
  return (
    !!session.worker_id &&
    !!session.center_id &&
    !!session.worker_name &&
    !!session.phone
  );
}

/**
 * Check if session is expired (24 hours)
 */
export function isSessionExpired(): boolean {
  const session = getAuthSession();
  if (!session || !session.loginTime) {
    return true;
  }
  
  const loginTime = new Date(session.loginTime).getTime();
  const now = new Date().getTime();
  const hoursSinceLogin = (now - loginTime) / (1000 * 60 * 60);
  
  return hoursSinceLogin > 24;
}

/**
 * Require authentication - throws if not authenticated
 */
export function requireAuth(): AuthSession {
  const session = getAuthSession();
  
  if (!session) {
    throw new Error('Not authenticated. Please login.');
  }
  
  if (!validateSession(session)) {
    throw new Error('Invalid session. Please login again.');
  }
  
  if (isSessionExpired()) {
    clearAuthSession();
    throw new Error('Session expired. Please login again.');
  }
  
  return session;
}