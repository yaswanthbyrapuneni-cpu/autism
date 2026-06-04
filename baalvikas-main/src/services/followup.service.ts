/**
 * Follow-up Service
 * 
 * Handles all follow-up related API calls:
 * - Fetching follow-up lists
 * - Getting pending follow-ups
 * - Submitting follow-up notes
 * - Marking follow-ups as complete
 * 
 * @module followup.service
 * @version 2.0.0
 */

import { API_ENDPOINTS } from '@/constants';
import type { FollowUp } from '@/types/frontend.types';
import { getCenterId } from '@/lib/auth';
import { adaptFollowUp, adaptFollowUpList } from '@/services/adapters';
import type {
  FollowUp as APIFollowUp,
  FollowUpSubmitRequest,
  FollowUpSubmitResponse,
} from '@/types/api.types';
import api from './api';

// ==========================================
// FOLLOW-UP SERVICE
// ==========================================

export class FollowUpService {
  /**
   * Get all follow-ups for the current center
   */
  static async getFollowUps(): Promise<FollowUp[]> {
    try {
      const centerId = getCenterId();
      if (!centerId) {
        throw new Error('Center ID not found. Please login again.');
      }

      // FIXED: Backend returns { followups: [...], pending_count: N, completed_count: N }
      const response = await api.get<{ 
        followups: APIFollowUp[]; 
        pending_count: number; 
        completed_count: number 
      }>(
        API_ENDPOINTS.FOLLOWUPS.LIST,
        {
          params: { center_id: centerId },
        }
      );

      // Extract the followups array from the response
      const apiFollowUps = response.followups || [];

      // Transform to frontend format
      const followUps = adaptFollowUpList(apiFollowUps);

      console.log(`[FollowUp] Loaded ${followUps.length} follow-ups`);
      return followUps;
    } catch (error: any) {
      console.error('[FollowUp] Failed to load follow-ups:', error);
      throw error;
    }
  }

  /**
   * Get pending follow-ups only
   */
  static async getPendingFollowUps(): Promise<FollowUp[]> {
    try {
      const centerId = getCenterId();
      if (!centerId) {
        throw new Error('Center ID not found. Please login again.');
      }

      // FIXED: Backend returns { followups: [...], pending_count: N, completed_count: N }
      const response = await api.get<{ 
        followups: APIFollowUp[]; 
        pending_count: number; 
        completed_count: number 
      }>(
        API_ENDPOINTS.FOLLOWUPS.PENDING,
        {
          params: { center_id: centerId },
        }
      );

      // Extract the followups array from the response
      const apiFollowUps = response.followups || [];

      // Transform to frontend format
      const followUps = adaptFollowUpList(apiFollowUps);

      console.log(`[FollowUp] Loaded ${followUps.length} pending follow-ups`);
      return followUps;
    } catch (error: any) {
      console.error('[FollowUp] Failed to load pending follow-ups:', error);
      throw error;
    }
  }

  /**
   * Get completed follow-ups only
   */
  static async getCompletedFollowUps(): Promise<FollowUp[]> {
    try {
      const allFollowUps = await this.getFollowUps();
      return allFollowUps.filter((followUp) => followUp.status === 'completed');
    } catch (error: any) {
      console.error('[FollowUp] Failed to load completed follow-ups:', error);
      throw error;
    }
  }

  /**
   * Get overdue follow-ups only
   */
  static async getOverdueFollowUps(): Promise<FollowUp[]> {
    try {
      const allFollowUps = await this.getFollowUps();
      return allFollowUps.filter((followUp) => followUp.status === 'overdue');
    } catch (error: any) {
      console.error('[FollowUp] Failed to load overdue follow-ups:', error);
      throw error;
    }
  }

  /**
   * Get a specific follow-up by ID
   */
  static async getFollowUpById(followUpId: string): Promise<FollowUp> {
    try {
      const apiFollowUp = await api.get<APIFollowUp>(
        API_ENDPOINTS.FOLLOWUPS.DETAIL(followUpId)
      );

      // Transform to frontend format
      const followUp = adaptFollowUp(apiFollowUp);

      console.log(`[FollowUp] Loaded follow-up: ${followUp.id}`);
      return followUp;
    } catch (error: any) {
      console.error(`[FollowUp] Failed to load follow-up ${followUpId}:`, error);
      throw error;
    }
  }

  /**
   * Submit follow-up notes and mark as complete
   */
  static async submitFollowUp(
    sessionId: string,
    notes: string
  ): Promise<FollowUpSubmitResponse> {
    try {
      const request: FollowUpSubmitRequest = {
        session_id: sessionId,
        followup_notes: notes,
        followup_completed: true,
      };

      const response = await api.post<FollowUpSubmitResponse>(
        API_ENDPOINTS.FOLLOWUPS.SUBMIT,
        request
      );

      console.log(
        `[FollowUp] Submitted follow-up for session ${sessionId}: ${response.message}`
      );
      return response;
    } catch (error: any) {
      console.error('[FollowUp] Failed to submit follow-up:', error);
      throw error;
    }
  }

  /**
   * Get follow-up statistics
   */
  static async getFollowUpStats(): Promise<{
    total: number;
    pending: number;
    completed: number;
    overdue: number;
  }> {
    try {
      const followUps = await this.getFollowUps();

      const pending = followUps.filter((f) => f.status === 'pending').length;
      const completed = followUps.filter((f) => f.status === 'completed').length;

      // Calculate overdue (more than 7 days since last screening)
      const now = new Date();
      const sevenDaysAgo = new Date(now);
      sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);

      const overdue = followUps.filter(
        (f) =>
          f.status === 'pending' &&
          f.lastScreening &&
          new Date(f.lastScreening) < sevenDaysAgo
      ).length;

      return {
        total: followUps.length,
        pending,
        completed,
        overdue,
      };
    } catch (error: any) {
      console.error('[FollowUp] Failed to load follow-up stats:', error);
      throw error;
    }
  }
}

export default FollowUpService;
