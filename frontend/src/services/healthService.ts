import { useQuery } from '@tanstack/react-query';
import { apiClient } from './api';

export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  database: 'connected' | 'disconnected';
  version: string;
  environment: string;
  timestamp: string;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health');
  return data;
}

export function useHealthCheck(pollInterval: number = 10000) {
  return useQuery({
    queryKey: ['system-health'],
    queryFn: fetchHealth,
    refetchInterval: pollInterval,
    retry: 2,
    staleTime: 5000,
  });
}
