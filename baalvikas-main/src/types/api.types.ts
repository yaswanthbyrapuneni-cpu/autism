/**
 * API Type Definitions - Backend Contract
 * 
 * These types match the FastAPI backend responses exactly.
 * DO NOT modify without coordinating with backend team.
 * 
 * @module api.types
 * @version 2.0.0
 */

// ==========================================
// AUTHENTICATION & USER TYPES
// ==========================================

export interface LoginRequest {
  phone: string;
}

export interface LoginResponse {
  success: boolean;
  message: string;
  worker_id?: string;
  worker_name?: string;
  center_id?: string;
  center_name?: string;
}

export interface WorkerProfile {
  worker_id: string;
  worker_name: string;
  phone: string;
  center_id: string;
  center_name: string;
  district: string;
  total_children: number;
  total_screenings: number;
  high_risk_count: number;
  medium_risk_count: number;
  pending_followups: number;
}

// ==========================================
// CHILDREN TYPES
// ==========================================

export interface Child {
  id: string;              // UUID
  student_id: string;      // Human-readable ID (e.g., "CHILD_001")
  student_name: string;    // Backend uses student_name
  full_name?: string;      // Optional: For compatibility
  age_months: number;
  gender: "M" | "F";
  parent_name: string;
  parent_phone: string;
  address: string;
  center_id: string;
  created_at: string;      // ISO datetime
}

export interface ChildDetails extends Child {
  screening_count: number;
  last_screening_date?: string;
  last_risk_level?: RiskCategory;
  last_score?: number;
}

export interface ChildCreateRequest {
  full_name: string;
  age_months: number;
  gender: "M" | "F";
  parent_name: string;
  parent_phone: string;
  address: string;
  center_id: string;
}

export interface ChildCreateResponse {
  id: string;              // UUID
  student_id: string;      // Human-readable ID (e.g., "CHILD_001")
  full_name: string;
  age_months: number;
  gender: "M" | "F";
  parent_name: string;
  parent_phone: string;
  address: string;
  center_id: string;
  created_at: string;
}

// Type aliases for consistency
export type APIChild = Child;
export type APIChildDetails = ChildDetails;
export type APIChildCreateRequest = ChildCreateRequest;
export type APIChildCreateResponse = ChildCreateResponse;
export type APIScreeningHistory = ScreeningHistory;

// ==========================================
// SCREENING TYPES
// ==========================================

export type RiskCategory = "LOW_RISK" | "MEDIUM_RISK" | "HIGH_RISK";

export interface CueData {
  t_start: number;         // Start time in seconds
  t_end: number;           // End time in seconds
  side: "L" | "R";         // Left or Right audio cue
}

export interface ScreeningRequest {
  child_id: string;        // Can be UUID or TEXT (e.g., "CHILD_001")
  worker_id: string;       // Can be UUID or TEXT (e.g., "WORKER_123")
  age_months: number;      // 1-72 months
  cues: CueData[];         // Audio cue timestamps
  capture_lat: number;     // GPS latitude
  capture_lng: number;     // GPS longitude
}

export interface ScreeningResponse {
  speech_language_score: number;        // 0-1
  attention_engagement_score: number;   // 0-1
  hearing_response_score: number;       // 0-1
  expression_engagement_score?: number; // 0-1
  final_category: RiskCategory;
  top_reasons: string[];                // Key indicators
  output_summary: string;
  recommendations_worker_te: string;    // Telugu recommendations
  recommendations_parent_te: string;    // Telugu recommendations
  recommendations_doctor_te?: string;   // Telugu doctor referral recommendation
  prediction_method?: "ML_MODEL" | "RULE_BASED";
  session_id: string;                   // UUID of screening session
}

export interface ScreeningSession {
  id: string;                           // UUID
  child_id: string;                     // UUID
  worker_id: string;                    // UUID
  screened_at: string;                  // ISO datetime
  speech_language_score: number;
  attention_engagement_score: number;
  hearing_response_score: number;
  expression_engagement_score?: number;
  final_category: RiskCategory;
  output_summary: string;
  recommendations_worker_te: string;
  recommendations_parent_te: string;
  recommendations_doctor_te?: string;
  prediction_method?: "ML_MODEL" | "RULE_BASED";
  followup_required: boolean;
  followup_notes: string | null;
  followup_completed: boolean;
  followup_completed_at: string | null;
  created_at: string;
  age_months: number;
  top_reasons: string[];
  capture_lat: number;
  capture_lng: number;
  cues: CueData[];
}

export interface ScreeningHistory {
  child_id: string;
  total_screenings: number;
  screenings: ScreeningSession[];
}

// ==========================================
// FOLLOW-UP TYPES
// ==========================================

export interface FollowUp {
  id: string;                           // Session UUID
  child_id: string;
  child_name: string;
  screened_at: string;
  final_category: RiskCategory;
  followup_required: boolean;
  followup_completed: boolean;
  followup_notes: string | null;
  followup_completed_at: string | null;
  worker_id: string;
}

export interface FollowUpSubmitRequest {
  session_id: string;                   // UUID
  notes: string;
  completed: boolean;
}

export interface FollowUpSubmitResponse {
  success: boolean;
  message: string;
  session_id: string;
}

// ==========================================
// API ERROR TYPES
// ==========================================

export interface APIError {
  detail: string | Record<string, any>;
  status: number;
  message: string;
}

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
}

// ==========================================
// HEALTH CHECK TYPES
// ==========================================

export interface HealthResponse {
  status: "healthy" | "unhealthy";
  service: string;
  version?: string;
}

// ==========================================
// PAGINATION & LIST TYPES
// ==========================================

export interface PaginatedResponse<T> {
  data: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

// ==========================================
// UTILITY TYPES
// ==========================================

export type APIResponse<T> = {
  success: true;
  data: T;
} | {
  success: false;
  error: APIError;
};
