import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  Building2,
  Download,
  KeyRound,
  LogOut,
  MonitorSmartphone,
  PlusCircle,
  ShieldCheck,
  Smartphone,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { usePwaInstall } from '@/utils/pwa';
import { authService } from '@/services/authService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';

export function AccountDashboard() {
  const { user, setActiveHotelId, logoutAll } = useAuth();
  const { canInstall, isStandalone, promptInstall } = usePwaInstall();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: sessions = [], isLoading: sessionsLoading } = useQuery({
    queryKey: ['auth-sessions'],
    queryFn: authService.listSessions,
  });

  const revokeMutation = useMutation({
    mutationFn: (sessionId: string) => authService.revokeSession(sessionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['auth-sessions'] });
    },
  });

  const handleOpenWorkspace = (hotelId: string, role: string) => {
    setActiveHotelId(hotelId);
    if (role === 'STUDENT') {
      navigate('/student');
    } else {
      navigate('/hotel');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Account & Security Center</h1>
          <p className="text-sm text-muted-foreground">
            Manage your MealPass identity, hotel role memberships, and active sessions.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void logoutAll()}
          className="gap-1.5 text-destructive border-destructive/30 hover:bg-destructive/10 self-start"
        >
          <LogOut className="h-4 w-4" />
          Sign Out All Devices
        </Button>
        <Link to="/hotels/onboard">
          <Button size="sm" className="gap-1.5">
            <PlusCircle className="h-4 w-4" />
            Onboard a Hotel
          </Button>
        </Link>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-base flex items-center gap-2">
                <UserCheck className="h-4 w-4 text-primary" />
                Identity Profile
              </CardTitle>
              {user?.is_superuser && (
                <Badge className="gap-1">
                  <ShieldCheck className="h-3 w-3" />
                  SUPER_ADMIN
                </Badge>
              )}
            </div>
            <CardDescription className="text-xs">
              Verified global identity details
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <div className="flex justify-between py-1.5 border-b">
              <span className="text-muted-foreground">Full Name</span>
              <span className="font-medium">{user?.full_name || '—'}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b">
              <span className="text-muted-foreground">Email</span>
              <span className="font-mono">{user?.email}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b">
              <span className="text-muted-foreground">Phone</span>
              <span className="font-mono">{user?.phone_number || '—'}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b">
              <span className="text-muted-foreground">Account Type</span>
              <Badge variant="secondary">
                {user?.is_superuser
                  ? 'Super Admin'
                  : user?.account_type === 'HOTEL_OWNER' ||
                      user?.memberships?.some((m) => m.is_active && m.role === 'HOTEL_OWNER')
                    ? 'Hotel Owner'
                    : 'Student'}
              </Badge>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-muted-foreground">Account Status</span>
              <Badge variant="outline" className="text-emerald-600 border-emerald-500/30">
                {user?.is_active ? 'Active' : 'Inactive'}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Building2 className="h-4 w-4 text-primary" />
              Hotel Memberships
            </CardTitle>
            <CardDescription className="text-xs">
              Your hotel-scoped roles across MealPass partner dining halls
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {user?.memberships && user.memberships.length > 0 ? (
              user.memberships.map((m) => (
                <div
                  key={m.id}
                  className="p-3 rounded-lg border bg-muted/30 flex items-center justify-between gap-3"
                >
                  <div>
                    <p className="font-semibold text-sm">{m.hotel_name}</p>
                    <p className="text-muted-foreground font-mono text-[11px]">{m.hotel_slug}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    {m.hotel_status && <Badge variant="outline">{m.hotel_status}</Badge>}
                    <Badge variant="secondary">{m.role}</Badge>
                    {m.is_active && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleOpenWorkspace(m.hotel_id, m.role)}
                      >
                        Open
                      </Button>
                    )}
                  </div>
                </div>
              ))
            ) : (
              <p className="text-muted-foreground py-2">
                No hotel memberships assigned yet. A hotel owner or platform administrator can add you to a hotel workspace.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <MonitorSmartphone className="h-4 w-4 text-primary" />
            Active Sessions
          </CardTitle>
          <CardDescription className="text-xs">
            Sessions backed by rotating HttpOnly refresh tokens. Revoking a session immediately invalidates its access tokens.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2.5 text-xs">
          {sessionsLoading ? (
            <p className="text-muted-foreground">Loading active sessions...</p>
          ) : sessions.length === 0 ? (
            <p className="text-muted-foreground">No active sessions found.</p>
          ) : (
            sessions.map((s) => (
              <div
                key={s.id}
                className="p-3 rounded-lg border flex flex-col sm:flex-row sm:items-center justify-between gap-2"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <KeyRound className="h-3.5 w-3.5 text-primary" />
                    <span className="font-medium truncate max-w-md">
                      {s.user_agent || 'Browser / API Session'}
                    </span>
                    {s.is_current && (
                      <Badge variant="outline" className="text-emerald-600 border-emerald-500/30">
                        Current
                      </Badge>
                    )}
                  </div>
                  <p className="text-muted-foreground font-mono text-[11px]">
                    IP: {s.ip_address || 'unknown'} &bull; Created:{' '}
                    {new Date(s.created_at).toLocaleString()}
                  </p>
                </div>
                {!s.is_current && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-destructive hover:bg-destructive/10 gap-1 self-start sm:self-center"
                    disabled={revokeMutation.isPending}
                    onClick={() => revokeMutation.mutate(s.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Revoke
                  </Button>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Smartphone className="h-4 w-4 text-primary" />
            Mobile App &amp; PWA Installation
          </CardTitle>
          <CardDescription className="text-xs">
            Install MealPass on Android, iOS, or desktop for instant counter QR scanning and mobile bottom navigation.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
          <div className="space-y-1">
            <p className="font-semibold">
              {isStandalone
                ? 'Running in Installed App Mode'
                : canInstall
                  ? 'Ready to Install on This Device'
                  : 'Use Browser Menu → "Add to Home Screen"'}
            </p>
            <p className="text-muted-foreground">
              Works offline for quick pass access with live camera QR check-in when online.
            </p>
          </div>
          {canInstall && (
            <Button size="sm" onClick={() => void promptInstall()} className="gap-1.5 shrink-0">
              <Download className="h-4 w-4" />
              Install MealPass PWA
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
