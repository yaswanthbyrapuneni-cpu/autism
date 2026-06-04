/**
 * Geolocation Utilities
 * 
 * Handles GPS coordinate retrieval with proper error handling,
 * permission management, and fallback strategies.
 * 
 * @module geolocation
 * @version 2.0.0
 */

import { ERROR_MESSAGES } from '@/constants';

// ==========================================
// TYPES
// ==========================================

export interface Coordinates {
  lat: number;
  lng: number;
}

export interface GeolocationResult {
  success: boolean;
  coordinates?: Coordinates;
  error?: string;
}

// ==========================================
// CONFIGURATION
// ==========================================

const GEOLOCATION_OPTIONS: PositionOptions = {
  enableHighAccuracy: true,    // Request GPS instead of network location
  timeout: 10000,              // 10 second timeout
  maximumAge: 0,               // Don't use cached positions
};

// Default coordinates (Vijayawada, Andhra Pradesh)
const DEFAULT_COORDINATES: Coordinates = {
  lat: 16.5062,
  lng: 80.6480,
};

// ==========================================
// PERMISSION CHECKING
// ==========================================

/**
 * Check if geolocation is supported
 */
export const isGeolocationSupported = (): boolean => {
  return 'geolocation' in navigator;
};

/**
 * Check geolocation permission status
 */
export const checkGeolocationPermission = async (): Promise<PermissionState | null> => {
  if (!('permissions' in navigator)) {
    return null;
  }

  try {
    const result = await navigator.permissions.query({ name: 'geolocation' as PermissionName });
    return result.state;
  } catch (error) {
    console.warn('[Geolocation] Permission API not supported:', error);
    return null;
  }
};

// ==========================================
// COORDINATE RETRIEVAL
// ==========================================

/**
 * Get current GPS coordinates
 */
export const getCurrentPosition = (): Promise<GeolocationResult> => {
  return new Promise((resolve) => {
    // Check if geolocation is supported
    if (!isGeolocationSupported()) {
      resolve({
        success: false,
        error: ERROR_MESSAGES.GPS_UNAVAILABLE,
      });
      return;
    }

    // Get current position
    navigator.geolocation.getCurrentPosition(
      // Success callback
      (position) => {
        resolve({
          success: true,
          coordinates: {
            lat: position.coords.latitude,
            lng: position.coords.longitude,
          },
        });
      },
      // Error callback
      (error) => {
        let errorMessage: string;

        switch (error.code) {
          case error.PERMISSION_DENIED:
            errorMessage = ERROR_MESSAGES.GPS_PERMISSION_DENIED;
            break;
          case error.POSITION_UNAVAILABLE:
            errorMessage = ERROR_MESSAGES.GPS_UNAVAILABLE;
            break;
          case error.TIMEOUT:
            errorMessage = ERROR_MESSAGES.GPS_TIMEOUT;
            break;
          default:
            errorMessage = ERROR_MESSAGES.UNKNOWN_ERROR;
        }

        console.error('[Geolocation] Error:', error);
        resolve({
          success: false,
          error: errorMessage,
        });
      },
      // Options
      GEOLOCATION_OPTIONS
    );
  });
};

/**
 * Get coordinates with fallback to default
 * Use this when GPS is optional but you need some coordinates
 */
export const getCoordinatesWithFallback = async (): Promise<Coordinates> => {
  const result = await getCurrentPosition();
  
  if (result.success && result.coordinates) {
    return result.coordinates;
  }

  console.warn('[Geolocation] Using default coordinates:', DEFAULT_COORDINATES);
  return DEFAULT_COORDINATES;
};

/**
 * Get coordinates or throw error
 * Use this when GPS is mandatory
 */
export const getCoordinatesOrThrow = async (): Promise<Coordinates> => {
  const result = await getCurrentPosition();
  
  if (!result.success || !result.coordinates) {
    throw new Error(result.error || ERROR_MESSAGES.GPS_UNAVAILABLE);
  }

  return result.coordinates;
};

// ==========================================
// VALIDATION
// ==========================================

/**
 * Validate if coordinates are within India
 * India bounds: lat 8-35, lng 68-97
 */
export const isValidIndianCoordinates = (coords: Coordinates): boolean => {
  return (
    coords.lat >= 8 && coords.lat <= 35 &&
    coords.lng >= 68 && coords.lng <= 97
  );
};

/**
 * Validate if coordinates are within Andhra Pradesh
 * Approximate bounds
 */
export const isValidAPCoordinates = (coords: Coordinates): boolean => {
  return (
    coords.lat >= 12.6 && coords.lat <= 19.9 &&
    coords.lng >= 76.8 && coords.lng <= 84.8
  );
};

// ==========================================
// COORDINATE FORMATTING
// ==========================================

/**
 * Format coordinates for display
 */
export const formatCoordinates = (coords: Coordinates): string => {
  return `${coords.lat.toFixed(6)}, ${coords.lng.toFixed(6)}`;
};

/**
 * Calculate distance between two coordinates (in kilometers)
 * Using Haversine formula
 */
export const calculateDistance = (
  coord1: Coordinates,
  coord2: Coordinates
): number => {
  const R = 6371; // Earth's radius in km
  const dLat = toRad(coord2.lat - coord1.lat);
  const dLng = toRad(coord2.lng - coord1.lng);

  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(coord1.lat)) *
      Math.cos(toRad(coord2.lat)) *
      Math.sin(dLng / 2) *
      Math.sin(dLng / 2);

  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
};

const toRad = (degrees: number): number => {
  return degrees * (Math.PI / 180);
};