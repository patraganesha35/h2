import { useHealthCheck } from '@/services/healthService';
import { Badge } from '@/components/ui/badge';
import { Activity, CheckCircle2, AlertTriangle, XCircle, RefreshCw } from 'lucide-react';
import { useState } from 'react';

export function BackendStatusBadge() {
  const { data, isLoading, isError, refetch, isFetching } = useHealthCheck(15000);
  const [showDetails, setShowDetails] = useState(false);

  if (isLoading) {
    return (
      <Badge variant="outline" className="gap-1.5 py-1 px-2.5 text-xs font-medium text-muted-foreground animate-pulse">
        <Activity className="h-3.5 w-3.5" />
        Checking API...
      </Badge>
    );
  }

  if (isError || !data) {
    return (
      <div className="relative">
        <button
          onClick={() => setShowDetails(!showDetails)}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20 hover:bg-red-500/20 transition-colors"
          title="Click to toggle connection details"
        >
          <XCircle className="h-3.5 w-3.5" />
          <span>API: Offline</span>
        </button>
        {showDetails && (
          <div className="absolute right-0 top-8 z-50 w-72 rounded-lg border bg-popover p-3 text-popover-foreground shadow-lg text-xs">
            <div className="font-semibold text-destructive mb-1">Backend Unreachable</div>
            <p className="text-muted-foreground mb-2">
              FastAPI backend is not responding on <code>/api/v1/health</code>.
            </p>
            <button
              onClick={() => refetch()}
              className="flex items-center gap-1 text-primary hover:underline"
            >
              <RefreshCw className={`h-3 w-3 ${isFetching ? 'animate-spin' : ''}`} />
              Retry Connection
            </button>
          </div>
        )}
      </div>
    );
  }

  const isHealthy = data.status === 'healthy' && data.database === 'connected';

  return (
    <div className="relative">
      <button
        onClick={() => setShowDetails(!showDetails)}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border transition-colors ${
          isHealthy
            ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20 hover:bg-emerald-500/20'
            : 'bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20 hover:bg-amber-500/20'
        }`}
        title="Click for system health details"
      >
        {isHealthy ? (
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
        ) : (
          <AlertTriangle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
        )}
        <span>Backend: {isHealthy ? 'Connected' : 'Degraded'}</span>
      </button>

      {showDetails && (
        <div className="absolute right-0 top-8 z-50 w-72 rounded-lg border bg-popover p-3 text-popover-foreground shadow-lg text-xs space-y-1.5">
          <div className="font-semibold flex items-center justify-between border-b pb-1">
            <span>System Health</span>
            <span className="text-[10px] text-muted-foreground uppercase">{data.environment}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">API Status:</span>
            <span className="font-mono font-medium capitalize">{data.status}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">PostgreSQL:</span>
            <span className={`font-mono font-medium ${data.database === 'connected' ? 'text-emerald-600' : 'text-amber-600'}`}>
              {data.database}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Version:</span>
            <span className="font-mono">{data.version}</span>
          </div>
          <div className="pt-1 border-t text-[10px] text-muted-foreground flex justify-between items-center">
            <span>Updated: {new Date(data.timestamp).toLocaleTimeString()}</span>
            <button
              onClick={() => refetch()}
              className="hover:text-foreground inline-flex items-center gap-0.5"
            >
              <RefreshCw className={`h-2.5 w-2.5 ${isFetching ? 'animate-spin' : ''}`} />
              Sync
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
