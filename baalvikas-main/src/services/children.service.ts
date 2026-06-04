/**
 * Children Service
 * 
 * Handles children-related operations
 */

import { API_ENDPOINTS } from '@/constants';
import type { Child, ScreeningResult } from '@/types/frontend.types';
import { getCenterId } from '@/lib/auth';
import {
  adaptChildData,
  adaptChildrenList,
  adaptScreeningHistory,
} from '@/services/adapters';
import type {
  APIChild,
  APIChildCreateRequest,
  APIChildCreateResponse,
  APIScreeningHistory,
} from '@/types/api.types';
import api from './api';

export class ChildrenService {
  /**
   * Get all children for the current center
   */
  static async getChildren(options?: { includeLastScreening?: boolean }): Promise<Child[]> {
    try {
      const centerId = getCenterId();
      if (!centerId) {
        throw new Error('Center ID not found. Please login again.');
      }
      const includeLastScreening = options?.includeLastScreening ?? false;

      // FIXED: Backend returns { children: [...], total_count: N, center_id: "..." }
      const response = await api.get<{ children: APIChild[]; total_count: number; center_id: string }>(
        API_ENDPOINTS.CHILDREN.LIST,
        {
          params: { center_id: centerId, include_last_screening: includeLastScreening },
        }
      );

      // Extract the children array from the response
      const apiChildren = response.children || [];

      // Transform to frontend format
      const children = adaptChildrenList(apiChildren);

      console.log(
        `[Children] Loaded ${children.length} children from center ${centerId} (include_last_screening=${includeLastScreening})`
      );
      return children;
    } catch (error: any) {
      console.error('[Children] Failed to load children:', error);
      throw error;
    }
  }

  /**
   * Get children filtered by risk level
   */
  static async getChildrenByRisk(
    riskLevels: ('low' | 'medium' | 'high')[]
  ): Promise<Child[]> {
    const allChildren = await this.getChildrenWithLastScreening();
    return allChildren.filter(
      (child) => child.riskLevel && riskLevels.includes(child.riskLevel)
    );
  }

  /**
   * Get high-risk children (needs immediate attention)
   */
  static async getHighRiskChildren(): Promise<Child[]> {
    return this.getChildrenByRisk(['high']);
  }

  /**
   * Get a specific child by ID
   */
  static async getChildById(childId: string): Promise<Child> {
    try {
      const apiChild = await api.get<APIChild>(
        API_ENDPOINTS.CHILDREN.DETAIL(childId)
      );

      // Transform to frontend format
      const child = adaptChildData(apiChild);

      console.log(`[Children] Loaded child: ${child.name}`);
      return child;
    } catch (error: any) {
      console.error(`[Children] Failed to load child ${childId}:`, error);
      throw error;
    }
  }

  /**
   * Get screening history for a child
   */
  static async getScreeningHistory(childId: string): Promise<ScreeningResult[]> {
    try {
      const response = await api.get<APIScreeningHistory>(
        API_ENDPOINTS.CHILDREN.SCREENING_HISTORY(childId)
      );

      // Transform to frontend format
      const history = adaptScreeningHistory(response.screenings);

      console.log(
        `[Children] Loaded ${history.length} screening sessions for child ${childId}`
      );
      return history;
    } catch (error: any) {
      console.error(
        `[Children] Failed to load screening history for ${childId}:`,
        error
      );
      throw error;
    }
  }

  /**
   * Get child with full screening history
   * ADDED: Combines child details and screening history in one call
   */
  static async getChildWithHistory(childId: string): Promise<{
    child: Child;
    history: ScreeningResult[];
  }> {
    try {
      // Fetch child details and history in parallel
      const [child, history] = await Promise.all([
        this.getChildById(childId),
        this.getScreeningHistory(childId),
      ]);

      console.log(
        `[Children] Loaded child ${child.name} with ${history.length} screenings`
      );
      
      return { child, history };
    } catch (error: any) {
      console.error(
        `[Children] Failed to load child with history ${childId}:`,
        error
      );
      throw error;
    }
  }

  /**
   * Get children stats for dashboard
   */
  static async getChildrenStats(): Promise<{
    total: number;
    highRisk: number;
    screenedThisMonth: number;
  }> {
    try {
      const children = await this.getChildrenWithLastScreening();
      const highRiskCount = children.filter(
        (child) => child.riskLevel === 'high'
      ).length;

      // Count children screened this month
      const now = new Date();
      const thisMonth = now.getMonth();
      const thisYear = now.getFullYear();

      const screenedThisMonth = children.filter((child) => {
        const rawDate = child.lastScreeningISO || child.lastScreening;
        if (!rawDate) return false;
        const screeningDate = new Date(rawDate);
        return (
          screeningDate.getMonth() === thisMonth &&
          screeningDate.getFullYear() === thisYear
        );
      }).length;

      return {
        total: children.length,
        highRisk: highRiskCount,
        screenedThisMonth,
      };
    } catch (error: any) {
      console.error('[Children] Failed to load children stats:', error);
      throw error;
    }
  }

  /**
   * Get recently screened children (last 7 days)
   */
  static async getRecentlyScreened(): Promise<Child[]> {
    try {
      const hydrated = await this.getChildrenWithLastScreening();
      // Return ALL children who have at least one screening, newest first
      return hydrated
        .filter((child) => child.lastScreening)
        .sort((a, b) => {
          // lastScreening is a formatted string — compare raw epoch via original ISO
          const aTime = a.lastScreeningISO
            ? new Date(a.lastScreeningISO).getTime()
            : new Date(a.lastScreening!).getTime();
          const bTime = b.lastScreeningISO
            ? new Date(b.lastScreeningISO).getTime()
            : new Date(b.lastScreening!).getTime();
          return bTime - aTime;
        });
    } catch (error: any) {
      console.error('[Children] Failed to load recently screened:', error);
      throw error;
    }
  }

  /**
   * Get children with last screening info hydrated
   * Falls back to per-child screening history if list response lacks last_* fields
   */
  static async getChildrenWithLastScreening(): Promise<Child[]> {
    return this.getChildren({ includeLastScreening: true });
  }

  /**
   * Hydrate last screening fields for children missing them
   */
  private static async hydrateLastScreening(children: Child[]): Promise<Child[]> {
    const needsHydration = children.filter((child) => !child.lastScreening);
    if (needsHydration.length === 0) {
      return children;
    }

    const hydrated = await Promise.all(
      children.map(async (child) => {
        if (child.lastScreening) {
          return child;
        }

        try {
          const history = await this.getScreeningHistory(child.id);
          if (history.length === 0) {
            return child;
          }

          const latest = [...history].sort(
            (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime()
          )[0];

          return {
            ...child,
            lastScreening: latest.date,
            riskLevel: latest.riskLevel,
            lastScore: latest.score,
          };
        } catch (error) {
          console.warn(
            `[Children] Failed to hydrate screening history for ${child.id}:`,
            error
          );
          return child;
        }
      })
    );

    return hydrated;
  }

  /**
   * Create a new child
   */
  static async createChild(
    childData: APIChildCreateRequest
  ): Promise<APIChildCreateResponse> {
    try {
      const response = await api.post<APIChildCreateResponse>(
        API_ENDPOINTS.CHILDREN.CREATE,
        childData
      );

      console.log(
        `[Children] Created child: ${response.full_name} (${response.student_id})`
      );
      return response;
    } catch (error: any) {
      console.error('[Children] Failed to create child:', error);
      throw error;
    }
  }
}

export default ChildrenService;