/**
 * RiskUW Versioned API Client
 *
 * Provides a client that automatically handles API versioning,
 * including deprecation warnings and fallback logic.
 */

import axios, { AxiosInstance, AxiosRequestConfig, AxiosResponse } from 'axios';
import { useState, useEffect } from 'react';
import { apiClient } from './client';

// API Version configuration
export type APIVersion = 'v1' | 'v2';
export const DEFAULT_API_VERSION: APIVersion = 'v2';
export const SUPPORTED_VERSIONS: APIVersion[] = ['v1', 'v2'];

interface VersionInfo {
  version: APIVersion;
  deprecated: boolean;
  sunsetDate?: string;
  successorVersion?: APIVersion;
}

interface DeprecationWarning {
  version: APIVersion;
  message: string;
  sunsetDate: string;
  successorVersion: APIVersion;
}

class VersionedAPIClient {
  private clients: Map<APIVersion, AxiosInstance> = new Map();
  private currentVersion: APIVersion = DEFAULT_API_VERSION;
  private deprecationWarnings: Map<APIVersion, DeprecationWarning> = new Map();

  constructor() {
    this.initializeClients();
  }

  private initializeClients() {
    // Create axios instances for each version
    SUPPORTED_VERSIONS.forEach(version => {
      const client = axios.create({
        baseURL: `${import.meta.env.VITE_API_BASE || ''}/api/${version}`,
        timeout: 30000,
        headers: {
          'Content-Type': 'application/json',
          'X-API-Version': version,
        },
      });

      // Add response interceptor to capture deprecation headers
      client.interceptors.response.use(
        (response: AxiosResponse) => {
          this.handleDeprecationHeaders(response, version);
          return response;
        },
        (error) => {
          if (error.response) {
            this.handleDeprecationHeaders(error.response, version);
          }
          return Promise.reject(error);
        }
      );

      this.clients.set(version, client);
    });
  }

  private handleDeprecationHeaders(response: AxiosResponse, version: APIVersion) {
    const deprecation = response.headers['deprecation'];
    const sunset = response.headers['sunset'];
    const link = response.headers['link'];
    const warning = response.headers['warning'];

    if (deprecation === 'true' || sunset || warning) {
      // Parse successor version from Link header
      let successorVersion: APIVersion = DEFAULT_API_VERSION;
      if (link) {
        const match = link.match(/\/api\/(v\d+)/);
        if (match && SUPPORTED_VERSIONS.includes(match[1] as APIVersion)) {
          successorVersion = match[1] as APIVersion;
        }
      }

      this.deprecationWarnings.set(version, {
        version,
        message: warning || `API version ${version} is deprecated`,
        sunsetDate: sunset || '',
        successorVersion,
      });

      // Log warning in development
      if (import.meta.env.DEV) {
        console.warn(
          `⚠️ API Deprecation Warning: Version ${version} is deprecated. ` +
          `Sunset: ${sunset || 'Unknown'}. ` +
          `Migrate to ${successorVersion}.`
        );
      }
    }
  }

  /**
   * Set the default API version for requests
   */
  setVersion(version: APIVersion) {
    if (!SUPPORTED_VERSIONS.includes(version)) {
      throw new Error(`Unsupported API version: ${version}`);
    }
    this.currentVersion = version;
  }

  /**
   * Get the current API version
   */
  getVersion(): APIVersion {
    return this.currentVersion;
  }

  /**
   * Get the axios client for a specific version
   */
  getClient(version?: APIVersion): AxiosInstance {
    const ver = version || this.currentVersion;
    const client = this.clients.get(ver);
    if (!client) {
      throw new Error(`No client found for version ${ver}`);
    }
    return client;
  }

  /**
   * Get deprecation warning for a version
   */
  getDeprecationWarning(version: APIVersion): DeprecationWarning | undefined {
    return this.deprecationWarnings.get(version);
  }

  /**
   * Check if a version is deprecated
   */
  isDeprecated(version: APIVersion): boolean {
    return this.deprecationWarnings.has(version);
  }

  /**
   * Make a request with automatic version handling
   */
  async request<T = any>(config: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    const client = this.getClient(version);
    const response = await client.request<T>(config);
    return response.data;
  }

  /**
   * Convenience methods
   */
  async get<T = any>(url: string, config?: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    return this.request<T>({ ...config, method: 'GET', url }, version);
  }

  async post<T = any>(url: string, data?: any, config?: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    return this.request<T>({ ...config, method: 'POST', url, data }, version);
  }

  async put<T = any>(url: string, data?: any, config?: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    return this.request<T>({ ...config, method: 'PUT', url, data }, version);
  }

  async patch<T = any>(url: string, data?: any, config?: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    return this.request<T>({ ...config, method: 'PATCH', url, data }, version);
  }

  async delete<T = any>(url: string, config?: AxiosRequestConfig, version?: APIVersion): Promise<T> {
    return this.request<T>({ ...config, method: 'DELETE', url }, version);
  }

  /**
   * Get version info from the server
   */
  async getVersionInfo(): Promise<Record<APIVersion, VersionInfo>> {
    const info: Record<APIVersion, VersionInfo> = {} as Record<APIVersion, VersionInfo>;

    for (const version of SUPPORTED_VERSIONS) {
      const warning = this.getDeprecationWarning(version);
      info[version] = {
        version,
        deprecated: !!warning,
        sunsetDate: warning?.sunsetDate,
        successorVersion: warning?.successorVersion,
      };
    }

    return info;
  }

  /**
   * Migrate a request from deprecated version to current
   */
  async migrateRequest<T = any>(
    url: string,
    config: AxiosRequestConfig,
    fromVersion: APIVersion
  ): Promise<T> {
    const warning = this.getDeprecationWarning(fromVersion);
    if (warning && warning.successorVersion) {
      console.log(`Migrating request from ${fromVersion} to ${warning.successorVersion}`);
      return this.request<T>(config, warning.successorVersion);
    }
    return this.request<T>(config, fromVersion);
  }
}

// Export singleton instance
export const versionedApiClient = new VersionedAPIClient();

// Export a version-aware wrapper around the existing apiClient
export function createVersionedClient(version: APIVersion = DEFAULT_API_VERSION) {
  return {
    get: <T = any>(url: string, config?: AxiosRequestConfig) =>
      versionedApiClient.get<T>(url, config, version),
    post: <T = any>(url: string, data?: any, config?: AxiosRequestConfig) =>
      versionedApiClient.post<T>(url, data, config, version),
    put: <T = any>(url: string, data?: any, config?: AxiosRequestConfig) =>
      versionedApiClient.put<T>(url, data, config, version),
    patch: <T = any>(url: string, data?: any, config?: AxiosRequestConfig) =>
      versionedApiClient.patch<T>(url, data, config, version),
    delete: <T = any>(url: string, config?: AxiosRequestConfig) =>
      versionedApiClient.delete<T>(url, config, version),
    getVersion: () => versionedApiClient.getVersion(),
    setVersion: (v: APIVersion) => versionedApiClient.setVersion(v),
    isDeprecated: (v: APIVersion) => versionedApiClient.isDeprecated(v),
    getDeprecationWarning: (v: APIVersion) => versionedApiClient.getDeprecationWarning(v),
  };
}

// Hook for React components
export function useAPIVersion() {
  const [version, setVersion] = useState<APIVersion>(DEFAULT_API_VERSION);
  const [warnings, setWarnings] = useState<DeprecationWarning[]>([]);

  useEffect(() => {
    // Check for deprecation warnings on version change
    const checkWarnings = () => {
      const allWarnings: DeprecationWarning[] = [];
      SUPPORTED_VERSIONS.forEach(v => {
        const warning = versionedApiClient.getDeprecationWarning(v);
        if (warning) allWarnings.push(warning);
      });
      setWarnings(allWarnings);
    };

    checkWarnings();

    // Poll for warnings (in case they come from async responses)
    const interval = setInterval(checkWarnings, 30000);
    return () => clearInterval(interval);
  }, [version]);

  return {
    version,
    setVersion,
    warnings,
    client: createVersionedClient(version),
  };
}