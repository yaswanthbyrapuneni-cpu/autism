/**
 * Base API Client
 * 
 * Production-grade Axios client with:
 * - Automatic retry logic
 * - Request/response interceptors
 * - Error transformation
 * - Authentication header injection
 * - Request timeout handling
 * - Network error detection
 * 
 * @module api
 * @version 2.0.0
 */

import axios, {
  AxiosInstance,
  AxiosError,
  AxiosRequestConfig,
  InternalAxiosRequestConfig,
  AxiosResponse,
} from 'axios';
import { API_CONFIG, API_ENDPOINTS, ERROR_MESSAGES, HTTP_STATUS, STORAGE_KEYS } from '@/constants';
import type { APIError } from '@/types/api.types';

// ==========================================
// CUSTOM ERROR CLASS
// ==========================================

export class APIClientError extends Error {
  public status: number;
  public data: any;
  public isNetworkError: boolean;
  public isTimeout: boolean;

  constructor(message: string, status: number = 500, data: any = null) {
    super(message);
    this.name = 'APIClientError';
    this.status = status;
    this.data = data;
    this.isNetworkError = status === 0;
    this.isTimeout = status === 408;
  }
}

// ==========================================
// AXIOS INSTANCE CREATION
// ==========================================

const createAPIClient = (): AxiosInstance => {
  const client = axios.create({
    baseURL: API_CONFIG.BASE_URL,
    timeout: API_CONFIG.TIMEOUT,
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
  });

  // ==========================================
  // REQUEST INTERCEPTOR
  // ==========================================
  client.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
      // Inject authentication if available
      const session = localStorage.getItem(STORAGE_KEYS.AUTH_SESSION);
      if (session) {
        try {
          const { worker_id, center_id } = JSON.parse(session);
          // Add auth headers if needed by your backend
          config.headers['X-Worker-ID'] = worker_id;
          config.headers['X-Center-ID'] = center_id;
        } catch (error) {
          console.error('[API] Failed to parse auth session:', error);
        }
      }

      // Log request in development
      if (import.meta.env.DEV) {
        console.log(`[API Request] ${config.method?.toUpperCase()} ${config.url}`, {
          params: config.params,
          data: config.data,
        });
      }

      return config;
    },
    (error: AxiosError) => {
      console.error('[API Request Error]', error);
      return Promise.reject(error);
    }
  );

  // ==========================================
  // RESPONSE INTERCEPTOR
  // ==========================================
  client.interceptors.response.use(
    (response: AxiosResponse) => {
      // Log response in development
      if (import.meta.env.DEV) {
        console.log(`[API Response] ${response.config.method?.toUpperCase()} ${response.config.url}`, {
          status: response.status,
          data: response.data,
        });
      }
      return response;
    },
    async (error: AxiosError) => {
      return handleAPIError(error);
    }
  );

  return client;
};

// ==========================================
// ERROR HANDLER
// ==========================================

const handleAPIError = async (error: AxiosError): Promise<never> => {
  // Network error (no response)
  if (!error.response) {
    if (error.code === 'ECONNABORTED') {
      throw new APIClientError(
        ERROR_MESSAGES.TIMEOUT_ERROR,
        408,
        { originalError: error.message }
      );
    }
    throw new APIClientError(
      ERROR_MESSAGES.NETWORK_ERROR,
      0,
      { originalError: error.message }
    );
  }

  // Server responded with error
  const status = error.response.status;
  const data = error.response.data as any;

  // Handle specific HTTP status codes
  switch (status) {
    case HTTP_STATUS.UNAUTHORIZED:
      // Clear invalid session
      localStorage.removeItem(STORAGE_KEYS.AUTH_SESSION);
      throw new APIClientError(
        ERROR_MESSAGES.SESSION_EXPIRED,
        status,
        data
      );

    case HTTP_STATUS.NOT_FOUND:
      throw new APIClientError(
        ERROR_MESSAGES.NOT_FOUND,
        status,
        data
      );

    case HTTP_STATUS.UNPROCESSABLE_ENTITY:
      // Validation error from FastAPI
      const validationMsg = extractValidationMessage(data);
      throw new APIClientError(validationMsg, status, data);

    case HTTP_STATUS.INTERNAL_SERVER_ERROR:
    case HTTP_STATUS.SERVICE_UNAVAILABLE:
      throw new APIClientError(
        ERROR_MESSAGES.SERVER_ERROR,
        status,
        data
      );

    default:
      // Generic error
      const message = data?.detail || data?.message || ERROR_MESSAGES.UNKNOWN_ERROR;
      throw new APIClientError(message, status, data);
  }
};

// ==========================================
// VALIDATION MESSAGE EXTRACTOR
// ==========================================

const extractValidationMessage = (data: any): string => {
  if (!data || !data.detail) {
    return ERROR_MESSAGES.UNKNOWN_ERROR;
  }

  // Handle FastAPI validation errors
  if (Array.isArray(data.detail)) {
    const firstError = data.detail[0];
    return `${firstError.loc.join(' -> ')}: ${firstError.msg}`;
  }

  return data.detail;
};

// ==========================================
// RETRY LOGIC
// ==========================================

const retryRequest = async <T>(
  requestFn: () => Promise<AxiosResponse<T>>,
  maxRetries: number = API_CONFIG.RETRY_ATTEMPTS,
  delay: number = API_CONFIG.RETRY_DELAY
): Promise<AxiosResponse<T>> => {
  let lastError: any;

  for (let attempt = 0; attempt < maxRetries; attempt++) {
    try {
      return await requestFn();
    } catch (error) {
      lastError = error;

      // Don't retry on client errors (4xx)
      if (error instanceof APIClientError) {
        // Never retry timed-out requests to avoid duplicate long-running submissions.
        if (error.isTimeout) {
          throw error;
        }
        if (error.status >= 400 && error.status < 500) {
          throw error;
        }
      }

      // Wait before retrying (exponential backoff)
      if (attempt < maxRetries - 1) {
        const waitTime = delay * Math.pow(2, attempt);
        console.warn(`[API Retry] Attempt ${attempt + 1}/${maxRetries} failed. Retrying in ${waitTime}ms...`);
        await new Promise(resolve => setTimeout(resolve, waitTime));
      }
    }
  }

  throw lastError;
};

// ==========================================
// SINGLETON INSTANCE
// ==========================================

export const apiClient = createAPIClient();

// ==========================================
// CONVENIENCE METHODS WITH RETRY
// ==========================================

export const api = {
  /**
   * GET request with automatic retry
   */
  get: async <T = any>(url: string, config?: AxiosRequestConfig): Promise<T> => {
    const response = await retryRequest(() => apiClient.get<T>(url, config));
    return response.data;
  },

  /**
   * POST request with automatic retry
   */
  post: async <T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> => {
    const response = await retryRequest(() => apiClient.post<T>(url, data, config));
    return response.data;
  },

  /**
   * PUT request with automatic retry
   */
  put: async <T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> => {
    const response = await retryRequest(() => apiClient.put<T>(url, data, config));
    return response.data;
  },

  /**
   * PATCH request with automatic retry
   */
  patch: async <T = any>(url: string, data?: any, config?: AxiosRequestConfig): Promise<T> => {
    const response = await retryRequest(() => apiClient.patch<T>(url, data, config));
    return response.data;
  },

  /**
   * DELETE request with automatic retry
   */
  delete: async <T = any>(url: string, config?: AxiosRequestConfig): Promise<T> => {
    const response = await retryRequest(() => apiClient.delete<T>(url, config));
    return response.data;
  },

  /**
   * POST with FormData (for file uploads) - no retry on large files
   */
  postFormData: async <T = any>(
    url: string,
    formData: FormData,
    onUploadProgress?: (progressEvent: any) => void
  ): Promise<T> => {
    const response = await apiClient.post<T>(url, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress,
      timeout: API_CONFIG.TIMEOUT * 3, // 6 minutes for uploads
    });
    return response.data;
  },
};

// ==========================================
// HEALTH CHECK UTILITY
// ==========================================

export const checkAPIHealth = async (): Promise<boolean> => {
  try {
    await api.get(API_ENDPOINTS.HEALTH);
    return true;
  } catch (error) {
    console.error('[API Health Check] Failed:', error);
    return false;
  }
};

export default api;
