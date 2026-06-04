/**
 * Authentication Service
 * 
 * Handles authentication with phone-based login
 */

import api from './api';
import { API_ENDPOINTS } from '@/constants';
import {
  saveAuthSession,
  clearAuthSession,
  type AuthSession,
} from '@/lib/auth';
import type { LoginResponse } from '@/types/api.types';

export class AuthService {
  /**
   * Send OTP (mock - just validates phone)
   */
  static async sendOTP(phone: string): Promise<void> {
    if (!phone || phone.length !== 10) {
      throw new Error('Invalid phone number');
    }
    
    // Simulate API delay
    await new Promise(resolve => setTimeout(resolve, 500));
    console.log('[Auth] OTP sent to:', phone);
  }

  /**
   * Login with phone and OTP
   */
  static async login(phone: string, otp: string): Promise<AuthSession> {
    try {
      if (!phone || phone.length !== 10) {
        throw new Error('Invalid phone number');
      }
      if (!otp || otp.length !== 4) {
        throw new Error('Invalid OTP');
      }

      // Call backend login API
      const response = await api.post<LoginResponse>(
        API_ENDPOINTS.AUTH.LOGIN,
        { phone }
      );

      if (!response.success || !response.worker_id) {
        throw new Error(response.message || 'Login failed');
      }

      // Create auth session
      const session: AuthSession = {
        worker_id: response.worker_id,
        worker_name: response.worker_name || 'Worker',
        center_id: response.center_id || '',
        center_name: response.center_name || '',
        phone: phone,
        loginTime: new Date().toISOString(),
      };

      // Save session
      saveAuthSession(session);

      // CRITICAL FIX: Explicitly save center_id to localStorage
      if (response.center_id) {
        localStorage.setItem('center_id', response.center_id);
        localStorage.setItem('worker_id', response.worker_id);
        localStorage.setItem('worker_name', response.worker_name || '');
        localStorage.setItem('center_name', response.center_name || '');
        console.log('[Auth] Saved center_id to localStorage:', response.center_id);
      } else {
        console.error('[Auth] WARNING: center_id is missing from login response!');
      }

      console.log('[Auth] Login successful:', session.worker_name);
      return session;
    } catch (error: any) {
      console.error('[Auth] Login failed:', error);
      throw error;
    }
  }

  /**
   * Logout current user
   */
  static async logout(): Promise<void> {
    try {
      await api.post(API_ENDPOINTS.AUTH.LOGOUT);
      console.log('[Auth] Logout successful');
    } catch (error: any) {
      console.warn('[Auth] Logout API failed:', error);
    } finally {
      clearAuthSession();
      // Clear explicit localStorage items
      localStorage.removeItem('center_id');
      localStorage.removeItem('worker_id');
      localStorage.removeItem('worker_name');
      localStorage.removeItem('center_name');
    }
  }

  /**
   * Get worker profile
   */
  static async getProfile(): Promise<any> {
    try {
      const profile = await api.get(API_ENDPOINTS.AUTH.PROFILE);
      console.log('[Auth] Profile loaded');
      return profile;
    } catch (error: any) {
      console.error('[Auth] Failed to load profile:', error);
      throw error;
    }
  }
}

export default AuthService;