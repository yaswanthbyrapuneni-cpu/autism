/**
 * Application Constants - Updated with CREATE endpoint
 * 
 * Centralized configuration and constants for the application.
 * Environment-specific values should be set via environment variables.
 * 
 * @module constants
 * @version 2.1.0
 */

// ==========================================
// HTTP STATUS CODES
// ==========================================

export const HTTP_STATUS = {
  OK: 200,
  CREATED: 201,
  NO_CONTENT: 204,
  BAD_REQUEST: 400,
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  CONFLICT: 409,
  TIMEOUT: 408,
  INTERNAL_SERVER_ERROR: 500,
  SERVICE_UNAVAILABLE: 503,
} as const;

// ==========================================
// API CONFIGURATION
// ==========================================

export const API_CONFIG = {
  BASE_URL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  TIMEOUT: 120000, // 120 seconds
  RETRY_ATTEMPTS: 3,
  RETRY_DELAY: 1000, // 1 second
} as const;

// ==========================================
// API ENDPOINTS
// ==========================================

export const API_ENDPOINTS = {
  // Health checks
  HEALTH: '/',
  SCREENING_HEALTH: '/api/screening/health',
  CHILDREN_HEALTH: '/api/children/health',
  USERS_HEALTH: '/api/users/health',
  FOLLOWUPS_HEALTH: '/api/followups/health',

  // Authentication
  AUTH: {
    LOGIN: '/api/users/login',
    LOGOUT: '/api/users/logout',
    ME: '/api/users/me',
    PROFILE: '/api/users/profile',
  },

    // Children - UPDATED with CREATE
  // Children - UPDATED with CREATE
  CHILDREN: {
    CREATE: '/api/children/',
    LIST: '/api/children/',
    DETAIL: (childId: string) => `/api/children/${childId}`,  // ADD THIS LINE (alias)
    DETAILS: (childId: string) => `/api/children/${childId}`,
    SCREENING_HISTORY: (childId: string) => `/api/children/${childId}/screening-history`,
  },

  // Screening
  SCREENING: {
    ANALYZE: '/api/screening/analyze',
  },

  // Follow-ups
  FOLLOWUPS: {
    LIST: '/api/followups/',
    PENDING: '/api/followups/pending',
    DETAILS: (sessionId: string) => `/api/followups/${sessionId}`,
    SUBMIT: '/api/followups/submit',
  },
} as const;

// ==========================================
// LOCAL STORAGE KEYS
// ==========================================

export const STORAGE_KEYS = {
  AUTH_SESSION: 'baal_vikas_auth_session',
  WORKER_ID: 'baal_vikas_worker_id',
  CENTER_ID: 'baal_vikas_center_id',
  THEME: 'baal_vikas_theme',
} as const;

// ==========================================
// ERROR MESSAGES
// ==========================================

export const ERROR_MESSAGES = {
  // Network errors
  NETWORK_ERROR: 'Network error. Please check your internet connection.',
  TIMEOUT_ERROR: 'Request timeout. Please try again.',
  SERVER_ERROR: 'Server error. Please try again later.',
  
  // Authentication errors
  AUTH_REQUIRED: 'Please login to continue.',
  SESSION_EXPIRED: 'Your session has expired. Please login again.',
  INVALID_CREDENTIALS: 'Invalid phone number or OTP.',
  
  // Validation errors
  INVALID_PHONE: 'Please enter a valid 10-digit phone number.',
  INVALID_OTP: 'Please enter a valid 4-digit OTP.',
  REQUIRED_FIELD: 'This field is required.',
  
  // Upload errors
  FILE_TOO_LARGE: 'Video file is too large. Maximum size is 100MB.',
  INVALID_FILE_TYPE: 'Invalid file type. Please upload a video file.',
  UPLOAD_FAILED: 'Failed to upload video. Please try again.',
  
  // GPS errors
  GPS_PERMISSION_DENIED: 'Location permission denied. Please enable GPS.',
  GPS_UNAVAILABLE: 'GPS is not available on this device.',
  GPS_TIMEOUT: 'Failed to get location. Please try again.',
  
  // Child registration errors - NEW
  CHILD_CREATE_FAILED: 'Failed to register child. Please try again.',
  INVALID_CHILD_DATA: 'Invalid child data provided.',
  CHILD_ALREADY_EXISTS: 'A child with this information already exists.',
} as const;

// ==========================================
// SUCCESS MESSAGES
// ==========================================

export const SUCCESS_MESSAGES = {
  CHILD_CREATED: 'Child registered successfully!',
  SCREENING_COMPLETE: 'Screening completed successfully!',
  FOLLOWUP_SUBMITTED: 'Follow-up notes submitted successfully!',
  LOGIN_SUCCESS: 'Login successful!',
} as const;

// ==========================================
// VALIDATION RULES
// ==========================================

export const VALIDATION_RULES = {
  CHILD: {
    NAME_MIN_LENGTH: 2,
    NAME_MAX_LENGTH: 100,
    AGE_MIN_MONTHS: 1,   // 1 month
    AGE_MAX_MONTHS: 72,  // 6 years
    PHONE_LENGTH: 10,
    ADDRESS_MIN_LENGTH: 5,
    ADDRESS_MAX_LENGTH: 500,
  },
  VIDEO: {
    MIN_DURATION: 15,    // seconds
    MAX_DURATION: 45,    // seconds
    MAX_SIZE_MB: 100,
  },
} as const;

// ==========================================
// SCREENING CONFIGURATION
// ==========================================

export const SCREENING_CONFIG = {
  MAX_VIDEO_SIZE: 100 * 1024 * 1024,
  SUPPORTED_VIDEO_TYPES: [
    'video/webm',
    'video/mp4',
    'video/quicktime',
    'video/avi',
    'video/x-matroska',
  ],
  MIN_VIDEO_DURATION: 15,
  MAX_VIDEO_DURATION: 45,
  MIN_AGE_MONTHS: 1,    // Changed from 36 for testing
  MAX_AGE_MONTHS: 72,
  VIDEO_DURATION: 30,
  CUE_TIMINGS: {
    LEFT_START: 2.0,
    LEFT_END: 3.0,
    RIGHT_START: 4.5,
    RIGHT_END: 5.8,
  },
  THRESHOLDS: {
    AT_RISK: 0.5,
    HIGH_POTENTIAL: 0.8,
  },
} as const;
