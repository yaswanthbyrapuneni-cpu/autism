/**
 * autism_service.ts
 * ------------------
 * Frontend service for Early Autism Screening.
 * Mirrors the pattern of screening_service.ts.
 *
 * Covers:
 *   - createSession
 *   - analyzeSession (video upload + task executions)
 *   - getResults
 *   - submitFollowup
 */

import api from "./api";
import { getWorkerId } from "@/lib/auth";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface AutismSessionOptions {
  childId:    string;
  ageMonths:  number;
  source:     "live" | "upload";
  language?:  string;
  setting?:   string;
}

export interface TaskExecution {
  task_name:   string;
  task_number: number;
  start_time:  number;
  end_time:    number;
  trial_data:  { trials: { trial: number; prompt_time: number }[] };
}

export interface AutismAnalyzeOptions {
  sessionId:      string;
  videoBlob:      Blob;
  taskExecutions: TaskExecution[];
  onProgress?:    (pct: number) => void;
}

export interface DomainScores {
  social_communication: number;
  rrb:                  number;
  sensory_regulation:   number;
  language_pragmatics:  number;
}

export interface AutismResult {
  session_id:      string;
  status:          string;
  child_id:        string;
  age_months:      number;
  screening_date:  string;
  risk_tier:       "LOW" | "MEDIUM" | "HIGH";
  overall_score:   number;
  domain_scores:   DomainScores;
  evidence:        Record<string, string[]>;
  next_steps:      string;
  uncertainty:     number;
  activity_plan:   any;
}

export interface FollowupSubmission {
  sessionId:      string;
  week:           number;
  taskResponses:  Record<string, "better" | "same" | "harder">;
  notes:          string;
}

// ---------------------------------------------------------------------------
// Service
// ---------------------------------------------------------------------------

export class AutismService {

  /**
   * Step 1: Create a session before video upload starts.
   * Returns session_id used for all subsequent calls.
   */
  static async createSession(options: AutismSessionOptions): Promise<string> {
    const form = new FormData();
    form.append("child_id",   options.childId);
    form.append("worker_id",  getWorkerId() ?? "current");
    form.append("age_months", String(options.ageMonths));
    form.append("source",     options.source);
    form.append("language",   options.language  ?? "en");
    form.append("setting",    options.setting   ?? "school");

    const res = await api.post("/api/autism-screening/sessions", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });

    return res.data.session_id as string;
  }

  /**
   * Step 2: Upload video + task timestamps and run full pipeline.
   * Calls onProgress with 0–100 as upload progresses.
   */
  static async analyzeSession(options: AutismAnalyzeOptions): Promise<{
    risk_tier:      string;
    overall_score:  number;
    domain_scores:  DomainScores;
    quality_passed: boolean;
    quality_issues: string[];
    plan_id:        string | null;
  }> {
    const { sessionId, videoBlob, taskExecutions, onProgress } = options;

    const form = new FormData();
    form.append("video",           videoBlob, `autism_${sessionId}.webm`);
    form.append("task_executions", JSON.stringify(taskExecutions));

    const res = await api.post(
      `/api/autism-screening/sessions/${sessionId}/analyze`,
      form,
      {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 1_800_000, // 30 min — long analyses can exceed 10 min
        onUploadProgress: (e) => {
          if (onProgress && e.total) {
            onProgress(Math.round((e.loaded / e.total) * 100));
          }
        },
      }
    );

    return res.data;
  }

  /**
   * Fetch complete results for a session.
   * Returns domain scores, risk tier, activity plan, followup schedule.
   */
  static async getResults(sessionId: string): Promise<AutismResult> {
    const res = await api.get(`/api/autism-screening/sessions/${sessionId}/results`);
    return res.data as AutismResult;
  }

  /**
   * Submit a weekly followup check-in.
   */
  static async submitFollowup(options: FollowupSubmission): Promise<void> {
    await api.post(
      `/api/autism-screening/sessions/${options.sessionId}/followup`,
      {
        week:           options.week,
        task_responses: options.taskResponses,
        notes:          options.notes,
      }
    );
  }

  /**
   * Convenience: store child context in sessionStorage before navigating
   * to the autism screening session page.
   */
  static prepareChildContext(child: {
    id:        string;
    name:      string;
    ageMonths: number;
  }): void {
    sessionStorage.setItem("screeningChildId",   child.id);
    sessionStorage.setItem("screeningChildName", child.name);
    sessionStorage.setItem("screeningChildAge",  String(child.ageMonths));
  }
}
