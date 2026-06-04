/**
 * Services Index
 * 
 * Central export point for all service modules.
 * Provides clean imports: import { AuthService } from '@/services'
 * 
 * @module services
 * @version 2.0.0
 */

export { AuthService } from './auth.service';
export { ChildrenService } from './children.service';
export { ScreeningService } from './screening.service';
export { FollowUpService } from './followup.service';
export { api, apiClient, checkAPIHealth, APIClientError } from './api';

// Re-export types for convenience
export type { AuthSession } from '@/lib/auth';
export type { ScreeningUploadOptions, VideoValidationResult } from './screening.service';