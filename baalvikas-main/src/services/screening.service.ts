/**
 * Screening Service
 * 
 * Handles screening video upload and analysis:
 * - Video file validation
 * - Multi-part upload with progress tracking
 * - GPS coordinate capture
 * - Audio cue timestamp management
 * - Result retrieval
 * 
 * @module screening.service
 * @version 2.0.0
 */

import { API_ENDPOINTS, ERROR_MESSAGES, SCREENING_CONFIG } from '@/constants';
import type { ScreeningResult } from '@/types/frontend.types';
import { getWorkerId } from '@/lib/auth';
import { adaptScreeningResponse } from '@/services/adapters';
import type {
  ScreeningResponse as APIScreeningResponse,
  CueData,
  ScreeningRequest,
} from '@/types/api.types';
import { getCoordinatesOrThrow } from '@/utils/geolocation';
import api from './api';

// ==========================================
// TYPES
// ==========================================

export interface ScreeningUploadOptions {
  childId: string;
  ageMonths: number;
  videoBlob: Blob;
  cues: CueData[];
  onProgress?: (progress: number) => void;
}

export interface VideoValidationResult {
  isValid: boolean;
  error?: string;
}

// ==========================================
// SCREENING SERVICE
// ==========================================

export class ScreeningService {
  /**
   * Validate video file before upload
   */
  static validateVideo(videoBlob: Blob): VideoValidationResult {
    // Check file size
    if (videoBlob.size > SCREENING_CONFIG.MAX_VIDEO_SIZE) {
      return {
        isValid: false,
        error: ERROR_MESSAGES.FILE_TOO_LARGE,
      };
    }

    // Check file type
    // MediaRecorder may produce codec-qualified MIME types like
    // "video/webm;codecs=vp8,opus", so compare normalized base type.
    const rawMimeType = (videoBlob.type || "").toLowerCase().trim();
    const baseMimeType = rawMimeType.split(";")[0].trim();
    const isSupportedVideo =
      baseMimeType.startsWith("video/") &&
      SCREENING_CONFIG.SUPPORTED_VIDEO_TYPES.includes(baseMimeType);

    if (!isSupportedVideo) {
      return {
        isValid: false,
        error: ERROR_MESSAGES.INVALID_FILE_TYPE,
      };
    }

    return { isValid: true };
  }

  /**
   * Validate screening parameters
   */
  static validateScreeningParams(options: ScreeningUploadOptions): void {
    // Validate age
    if (
      options.ageMonths < SCREENING_CONFIG.MIN_AGE_MONTHS ||
      options.ageMonths > SCREENING_CONFIG.MAX_AGE_MONTHS
    ) {
      throw new Error(
        `Child age must be between ${SCREENING_CONFIG.MIN_AGE_MONTHS} and ${SCREENING_CONFIG.MAX_AGE_MONTHS} months`
      );
    }

    // Validate cues
    if (!options.cues || options.cues.length === 0) {
      throw new Error('Audio cues are required');
    }

    // Validate cue format
    for (const cue of options.cues) {
      if (cue.t_end <= cue.t_start) {
        throw new Error('Invalid cue timing: end time must be after start time');
      }
      if (!['L', 'R'].includes(cue.side)) {
        throw new Error('Invalid cue side: must be L or R');
      }
    }
  }

  /**
   * Analyze screening video
   * 
   * Uploads video with metadata and receives AI analysis results
   */
  static async analyzeScreening(
    options: ScreeningUploadOptions
  ): Promise<ScreeningResult> {
    try {
      console.log('[Screening] Starting analysis for child:', options.childId);

      // Validate video
      const validation = this.validateVideo(options.videoBlob);
      if (!validation.isValid) {
        throw new Error(validation.error);
      }

      // Validate screening parameters
      this.validateScreeningParams(options);

      // Get worker ID
      const workerId = getWorkerId();
      if (!workerId) {
        throw new Error('Worker ID not found. Please login again.');
      }

      // Get GPS coordinates
      console.log('[Screening] Getting GPS coordinates...');
      const coordinates = await getCoordinatesOrThrow();
      console.log('[Screening] GPS:', coordinates);

      // Create FormData for multipart upload
      const formData = new FormData();
      
      // Add video file
      formData.append('video', options.videoBlob, 'screening_video.webm');
      
      // Add metadata as JSON string
      const metadata: ScreeningRequest = {
        child_id: options.childId,
        worker_id: workerId,
        age_months: options.ageMonths,
        cues: options.cues,
        capture_lat: coordinates.lat,
        capture_lng: coordinates.lng,
      };
      
      // Add each field separately (FastAPI multipart form)
      formData.append('child_id', metadata.child_id);
      formData.append('worker_id', metadata.worker_id);
      formData.append('age_months', metadata.age_months.toString());
      formData.append('cues', JSON.stringify(metadata.cues));
      formData.append('capture_lat', metadata.capture_lat.toString());
      formData.append('capture_lng', metadata.capture_lng.toString());

      console.log('[Screening] Uploading video...');
      
      // Upload with progress tracking
      const response = await api.postFormData<APIScreeningResponse>(
        API_ENDPOINTS.SCREENING.ANALYZE,
        formData,
        (progressEvent) => {
          if (progressEvent.total) {
            const percentComplete = Math.round(
              (progressEvent.loaded * 100) / progressEvent.total
            );
            console.log(`[Screening] Upload progress: ${percentComplete}%`);
            options.onProgress?.(percentComplete);
          }
        }
      );

      console.log('[Screening] Analysis complete:', response.final_category);

      // Transform to frontend format
      const result = adaptScreeningResponse(response);
      
      return result;
    } catch (error: any) {
      console.error('[Screening] Analysis failed:', error);
      throw error;
    }
  }

  /**
   * Get screening result by session ID
   * ADDED: Fetch detailed screening results for the Results page
   */
  static async getScreeningResult(sessionId: string): Promise<ScreeningResult> {
    try {
      console.log('[Screening] Fetching result for session:', sessionId);

      const response = await api.get<APIScreeningResponse>(
        `/api/screening/results/${sessionId}`
      );

      console.log('[Screening] Loaded screening result:', sessionId);
      
      // Transform to frontend format
      return adaptScreeningResponse(response);
    } catch (error: any) {
      console.error(`[Screening] Failed to load result ${sessionId}:`, error);
      throw new Error(ERROR_MESSAGES.SCREENING_NOT_FOUND);
    }
  }

  /**
   * Generate standard audio cue timestamps
   * Based on your configuration: Left at 5-7s, Right at 15-17s
   */
  static generateStandardCues(): CueData[] {
    return [
      {
        t_start: SCREENING_CONFIG.CUE_TIMINGS.LEFT_START,
        t_end: SCREENING_CONFIG.CUE_TIMINGS.LEFT_END,
        side: 'L',
      },
      {
        t_start: SCREENING_CONFIG.CUE_TIMINGS.RIGHT_START,
        t_end: SCREENING_CONFIG.CUE_TIMINGS.RIGHT_END,
        side: 'R',
      },
    ];
  }

  /**
   * Estimate video duration from blob
   */
  static async getVideoDuration(videoBlob: Blob): Promise<number> {
    return new Promise((resolve, reject) => {
      const video = document.createElement('video');
      video.preload = 'metadata';

      video.onloadedmetadata = () => {
        window.URL.revokeObjectURL(video.src);
        resolve(video.duration);
      };

      video.onerror = () => {
        reject(new Error('Failed to load video metadata'));
      };

      video.src = URL.createObjectURL(videoBlob);
    });
  }

  /**
   * Validate video duration
   */
  static async validateVideoDuration(videoBlob: Blob): Promise<VideoValidationResult> {
    try {
      const duration = await this.getVideoDuration(videoBlob);
      
      if (duration < SCREENING_CONFIG.MIN_VIDEO_DURATION) {
        return {
          isValid: false,
          error: `Video is too short. Minimum duration is ${SCREENING_CONFIG.MIN_VIDEO_DURATION} seconds.`,
        };
      }

      if (duration > SCREENING_CONFIG.MAX_VIDEO_DURATION) {
        return {
          isValid: false,
          error: `Video is too long. Maximum duration is ${SCREENING_CONFIG.MAX_VIDEO_DURATION} seconds.`,
        };
      }

      return { isValid: true };
    } catch (error) {
      return {
        isValid: false,
        error: 'Failed to validate video duration',
      };
    }
  }

  /**
   * Comprehensive video validation (size + type + duration)
   */
  static async validateVideoComprehensive(
    videoBlob: Blob
  ): Promise<VideoValidationResult> {
    // Check size and type
    const basicValidation = this.validateVideo(videoBlob);
    if (!basicValidation.isValid) {
      return basicValidation;
    }

    // Check duration
    const durationValidation = await this.validateVideoDuration(videoBlob);
    return durationValidation;
  }
}

export default ScreeningService;
