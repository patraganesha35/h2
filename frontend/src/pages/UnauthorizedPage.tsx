import { Link, useLocation } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { ShieldAlert, LogIn, Home } from 'lucide-react';

export function UnauthorizedPage() {
  const location = useLocation();
  const state = location.state as { reason?: string } | null;
  const isExpired = state?.reason === 'session_expired';

  return (
    <div className="min-h-[70vh] flex flex-col items-center justify-center text-center px-4">
      <div className="h-14 w-14 rounded-2xl bg-amber-500/15 text-amber-600 flex items-center justify-center mb-4">
        <ShieldAlert className="h-7 w-7" />
      </div>
      <span className="text-5xl font-extrabold text-amber-600 mb-2">401</span>
      <h1 className="text-2xl font-bold tracking-tight mb-2">
        {isExpired ? 'Session Expired' : 'Authentication Required'}
      </h1>
      <p className="text-sm text-muted-foreground max-w-md mb-6">
        {isExpired
          ? 'Your session has expired or been revoked for security reasons. Please sign in again to continue.'
          : 'You must be signed in with valid credentials to access this area.'}
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link to="/login" state={{ expired: isExpired }}>
          <Button className="gap-2">
            <LogIn className="h-4 w-4" />
            Sign In
          </Button>
        </Link>
        <Link to="/">
          <Button variant="outline" className="gap-2">
            <Home className="h-4 w-4" />
            Go to Home
          </Button>
        </Link>
      </div>
    </div>
  );
}
