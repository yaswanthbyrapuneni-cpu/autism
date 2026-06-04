/**
 * Data Adapters
 * 
 * Transforms data between backend API format and frontend component format.
 * Maintains separation of concerns and allows backend changes without breaking UI.
 * 
 * @module adapters
 * @version 2.0.0
 */

import type {
  Child as APIChild,
  ChildDetails as APIChildDetails,
  ScreeningSession as APIScreeningSession,
  ScreeningResponse as APIScreeningResponse,
  FollowUp as APIFollowUp,
  RiskCategory as APIRiskCategory,
} from '@/types/api.types';

// Frontend types
import type { Child, ScreeningResult, FollowUp } from '@/types/frontend.types';

// ==========================================
// RISK CATEGORY MAPPING
// ==========================================

/**
 * Map backend risk category to frontend format
 */
export const mapRiskCategory = (
  backendCategory: string
): 'low' | 'medium' | 'high' => {
  switch (backendCategory) {
    // Hearing screening categories
    case 'LOW_RISK':       return 'low';
    case 'MEDIUM_RISK':    return 'medium';
    case 'HIGH_RISK':      return 'high';
    // Autism screening directions
    case 'Progressing':    return 'low';
    case 'Stable':         return 'medium';
    case 'Needs Attention':return 'high';
    default:               return 'low';
  }
};

/**
 * Map frontend risk level to backend category
 */
export const mapToBackendCategory = (
  frontendLevel: 'low' | 'medium' | 'high'
): APIRiskCategory => {
  switch (frontendLevel) {
    case 'low':
      return 'LOW_RISK';
    case 'medium':
      return 'MEDIUM_RISK';
    case 'high':
      return 'HIGH_RISK';
    default:
      return 'LOW_RISK';
  }
};

// ==========================================
// SCORE CALCULATION
// ==========================================

/**
 * Calculate overall score from individual component scores
 * Backend provides: speech, attention, hearing (0-1)
 * Frontend expects: single score (0-100)
 */
export const calculateOverallScore = (
  speechScore: number,
  attentionScore: number,
  hearingScore: number,
  expressionScore?: number
): number => {
  // Prefer 4-signal weighted average when expression is available (matches backend fallback mix).
  const weighted =
    expressionScore !== undefined
      ? (speechScore * 0.35) + (attentionScore * 0.30) + (hearingScore * 0.20) + (expressionScore * 0.15)
      : (speechScore * 0.4) + (attentionScore * 0.4) + (hearingScore * 0.2);
  return Math.round(weighted * 100);
};

/**
 * Map backend scores to frontend detail scores
 * Backend: speech, attention, hearing
 * Frontend: visualTracking, motorSkills, socialResponse, languageSkills
 */
export const mapDetailedScores = (
  speechScore: number,
  attentionScore: number,
  hearingScore: number
): {
  visualTracking: number;
  motorSkills: number;
  socialResponse: number;
  languageSkills: number;
} => {
  // Map backend scores to frontend categories
  // This is a simplified mapping - adjust based on actual clinical correlation
  return {
    visualTracking: Math.round(attentionScore * 100),
    motorSkills: Math.round(((attentionScore + hearingScore) / 2) * 100),
    socialResponse: Math.round(((speechScore + attentionScore) / 2) * 100),
    languageSkills: Math.round(speechScore * 100),
  };
};

// ==========================================
// CHILD DATA ADAPTERS
// ==========================================

/**
 * Transform API child data to frontend child format
 */
export const adaptChildData = (apiChild: APIChild | APIChildDetails): Child => {
  const baseChild: Child = {
    id: apiChild.student_id,
    name: apiChild.full_name || apiChild.student_name, // FIXED: Handle both field names
    age: formatAge(apiChild.age_months),
    ageMonths: apiChild.age_months,
    gender: apiChild.gender,
    parentName: apiChild.parent_name,
    parentPhone: apiChild.parent_phone,
    address: apiChild.address,
    screeningHistory: [],
  };

  // Add optional screening info (list or detail endpoints may include these fields)
  if ((apiChild as APIChildDetails).last_screening_date) {
    const isoDate = (apiChild as APIChildDetails).last_screening_date!;
    baseChild.lastScreening    = formatDate(isoDate);
    baseChild.lastScreeningISO = isoDate;   // keep raw ISO for reliable date math
  }
  if ((apiChild as APIChildDetails).last_risk_level) {
    baseChild.riskLevel = mapRiskCategory((apiChild as APIChildDetails).last_risk_level!);
  }
  if ((apiChild as APIChildDetails).last_score !== undefined) {
    baseChild.lastScore = (apiChild as APIChildDetails).last_score;
  }

  return baseChild;
};

/**
 * Transform API child list to frontend format
 */
export const adaptChildrenList = (apiChildren: APIChild[]): Child[] => {
  return apiChildren.map(adaptChildData);
};

// ==========================================
// SCREENING DATA ADAPTERS
// ==========================================

/**
 * Transform API screening session to frontend screening result
 */
export const adaptScreeningSession = (
  session: APIScreeningSession
): ScreeningResult => {
  const overallScore = calculateOverallScore(
    session.speech_language_score,
    session.attention_engagement_score,
    session.hearing_response_score,
    session.expression_engagement_score
  );

  return {
    id: session.id,
    date: formatDate(session.screened_at),
    score: overallScore,
    riskLevel: mapRiskCategory(session.final_category),
    details: mapDetailedScores(
      session.speech_language_score,
      session.attention_engagement_score,
      session.hearing_response_score
    ),
    recommendations: session.top_reasons || [],
    speechScore: Math.round(session.speech_language_score * 100),
    attentionScore: Math.round(session.attention_engagement_score * 100),
    hearingScore: Math.round(session.hearing_response_score * 100),
    expressionScore:
      session.expression_engagement_score !== undefined
        ? Math.round(session.expression_engagement_score * 100)
        : undefined,
    predictionMethod: session.prediction_method || undefined,
    summary: session.output_summary || undefined,
    reasons: session.top_reasons || [],
    recommendationsWorker: session.recommendations_worker_te || undefined,
    recommendationsParent: session.recommendations_parent_te || undefined,
    recommendationsDoctor: session.recommendations_doctor_te || undefined,
    location: session.capture_lat && session.capture_lng
      ? `${session.capture_lat.toFixed(4)}, ${session.capture_lng.toFixed(4)}`
      : undefined,
  };
};

/**
 * Transform screening response to screening result
 */
export const adaptScreeningResponse = (
  response: APIScreeningResponse
): ScreeningResult => {
  const overallScore = calculateOverallScore(
    response.speech_language_score,
    response.attention_engagement_score,
    response.hearing_response_score,
    response.expression_engagement_score
  );

  return {
    id: response.session_id || (response as any).id,
    date: (response as any).screened_at
      ? formatDate((response as any).screened_at)
      : formatDate(new Date().toISOString()),
    score: overallScore,
    riskLevel: mapRiskCategory(response.final_category),
    details: mapDetailedScores(
      response.speech_language_score,
      response.attention_engagement_score,
      response.hearing_response_score
    ),
    recommendations: response.top_reasons || [],
    speechScore: Math.round(response.speech_language_score * 100),
    attentionScore: Math.round(response.attention_engagement_score * 100),
    hearingScore: Math.round(response.hearing_response_score * 100),
    expressionScore:
      response.expression_engagement_score !== undefined
        ? Math.round(response.expression_engagement_score * 100)
        : undefined,
    predictionMethod: response.prediction_method || undefined,
    summary: response.output_summary || undefined,
    reasons: response.top_reasons || [],
    recommendationsWorker: response.recommendations_worker_te || undefined,
    recommendationsParent: response.recommendations_parent_te || undefined,
    recommendationsDoctor: response.recommendations_doctor_te || undefined,
    location: (response as any).capture_lat && (response as any).capture_lng
      ? `${((response as any).capture_lat as number).toFixed(4)}, ${((response as any).capture_lng as number).toFixed(4)}`
      : undefined,
  };
};

/**
 * Transform screening history list
 */
export const adaptScreeningHistory = (
  sessions: APIScreeningSession[]
): ScreeningResult[] => {
  return sessions.map(adaptScreeningSession);
};

// ==========================================
// FOLLOW-UP DATA ADAPTERS
// ==========================================

/**
 * Transform API follow-up to frontend format
 */
export const adaptFollowUp = (apiFollowUp: APIFollowUp): FollowUp => {
  return {
    id: apiFollowUp.id,
    childId: apiFollowUp.child_id,
    childName: apiFollowUp.child_name,
    dueDate: formatDate(apiFollowUp.screened_at),
    status: apiFollowUp.followup_completed
      ? 'completed'
      : isOverdue(apiFollowUp.screened_at)
      ? 'overdue'
      : 'pending',
    reason: getRiskReason(apiFollowUp.final_category),
    notes: apiFollowUp.followup_notes || undefined,
  };
};

/**
 * Transform follow-up list
 */
export const adaptFollowUpList = (apiFollowUps: APIFollowUp[]): FollowUp[] => {
  return apiFollowUps.map(adaptFollowUp);
};

// ==========================================
// DATE FORMATTING HELPERS
// ==========================================

/**
 * Format ISO date string to display format
 */
export const formatDate = (isoDate: string): string => {
  const date = new Date(isoDate);
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return `${months[date.getMonth()]} ${date.getDate()}, ${date.getFullYear()}`;
};

/**
 * Format age in months to human-readable format
 */
export const formatAge = (months: number): string => {
  const years = Math.floor(months / 12);
  const remainingMonths = months % 12;
  
  if (years === 0) {
    return `${months} months`;
  } else if (remainingMonths === 0) {
    return `${years} ${years === 1 ? 'year' : 'years'}`;
  } else {
    return `${years} ${years === 1 ? 'year' : 'years'} ${remainingMonths} ${remainingMonths === 1 ? 'month' : 'months'}`;
  }
};

/**
 * Check if date is overdue (more than 2 weeks ago)
 */
export const isOverdue = (isoDate: string): boolean => {
  const date = new Date(isoDate);
  const twoWeeksAgo = new Date();
  twoWeeksAgo.setDate(twoWeeksAgo.getDate() - 14);
  return date < twoWeeksAgo;
};

/**
 * Get follow-up reason from risk category
 */
export const getRiskReason = (category: APIRiskCategory): string => {
  switch (category) {
    case 'HIGH_RISK':
      return 'High risk - requires follow-up';
    case 'MEDIUM_RISK':
      return 'Medium risk - monitor and follow-up';
    case 'LOW_RISK':
    default:
      return 'Routine follow-up';
  }
};