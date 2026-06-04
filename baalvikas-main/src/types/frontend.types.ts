/**
 * Frontend UI Types
 *
 * Shapes used by components and services after adapters transform
 * the raw API responses.  These live here (not in mockData) so nothing
 * ties the app to test fixtures.
 */

export interface Child {
  id: string;
  name: string;
  age: string;
  ageMonths: number;
  gender: "M" | "F";
  parentName: string;
  parentPhone: string;
  address: string;
  lastScreening?: string;    // formatted display string
  lastScreeningISO?: string; // raw ISO for date math
  lastScore?: number;
  riskLevel?: "low" | "medium" | "high";
  screeningHistory: ScreeningResult[];
}

export interface ScreeningResult {
  id: string;
  date: string;
  score: number;
  riskLevel: "low" | "medium" | "high";
  videoUrl?: string;
  details: {
    visualTracking: number;
    motorSkills: number;
    socialResponse: number;
    languageSkills: number;
  };
  recommendations: string[];
  speechScore?: number;
  attentionScore?: number;
  hearingScore?: number;
  expressionScore?: number;
  predictionMethod?: "ML_MODEL" | "RULE_BASED";
  summary?: string;
  reasons?: string[];
  recommendationsWorker?: string;
  recommendationsParent?: string;
  recommendationsDoctor?: string;
  location?: string;
}

export interface FollowUp {
  id: string;
  childId: string;
  childName: string;
  dueDate: string;
  status: "pending" | "completed" | "overdue";
  reason: string;
  notes?: string;
}