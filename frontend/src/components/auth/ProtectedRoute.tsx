import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import type { AppRole } from '@/types/auth';

interface ProtectedRouteProps {
  allowedRoles?: AppRole[];
}

export function ProtectedRoute({ allowedRoles }: ProtectedRouteProps) {
  const { isAuthenticated, isLoading, sessionExpired, hasAnyRole } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <LoadingSpinner size={32} />
      </div>
    );
  }

  if (!isAuthenticated) {
    if (sessionExpired) {
      return (
        <Navigate
          to="/unauthorized"
          state={{ from: location, reason: 'session_expired' }}
          replace
        />
      );
    }
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && allowedRoles.length > 0 && !hasAnyRole(allowedRoles)) {
    return (
      <Navigate
        to="/forbidden"
        state={{ from: location, requiredRoles: allowedRoles }}
        replace
      />
    );
  }

  return <Outlet />;
}
