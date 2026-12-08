import { Link, useLocation } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Lock, LayoutDashboard, LogOut } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import type { AppRole } from '@/types/auth';

export function ForbiddenPage() {
  const { isAuthenticated, user, logout, getDefaultDashboardPath } = useAuth();
  const location = useLocation();
  const state = location.state as { requiredRoles?: AppRole[] } | null;

  return (
    <div className="min-h-[70vh] flex flex-col items-center justify-center text-center px-4">
      <div className="h-14 w-14 rounded-2xl bg-destructive/15 text-destructive flex items-center justify-center mb-4">
        <Lock className="h-7 w-7" />
      </div>
      <span className="text-5xl font-extrabold text-destructive mb-2">403</span>
      <h1 className="text-2xl font-bold tracking-tight mb-2">Access Forbidden</h1>
      <p className="text-sm text-muted-foreground max-w-md mb-4">
        You are signed in{user ? ` as ${user.email}` : ''}, but your account does not have the required role or hotel membership to access this resource.
      </p>
      {state?.requiredRoles && state.requiredRoles.length > 0 && (
        <p className="text-xs font-mono bg-muted px-3 py-1.5 rounded-md text-muted-foreground mb-6">
          Required role: {state.requiredRoles.join(' / ')}
        </p>
      )}
      <div className="flex flex-wrap justify-center gap-3">
        <Link to={isAuthenticated ? getDefaultDashboardPath() : '/'}>
          <Button className="gap-2">
            <LayoutDashboard className="h-4 w-4" />
            {isAuthenticated ? 'Go to My Workspace' : 'Go to Home'}
          </Button>
        </Link>
        {isAuthenticated && (
          <Button variant="outline" onClick={() => void logout()} className="gap-2">
            <LogOut className="h-4 w-4" />
            Sign Out
          </Button>
        )}
      </div>
    </div>
  );
}
