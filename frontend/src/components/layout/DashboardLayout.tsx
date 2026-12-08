import { useState } from 'react';
import { Outlet, Link, useLocation, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';
import { notificationService } from '@/services/notificationService';
import { usePwaInstall } from '@/utils/pwa';
import { BackendStatusBadge } from '@/components/common/BackendStatusBadge';
import { Avatar } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import {
  UtensilsCrossed,
  LayoutDashboard,
  QrCode,
  CalendarCheck,
  CreditCard,
  Building2,
  Users,
  ShieldCheck,
  FileText,
  Home,
  LogOut,
  UserCog,
  ClipboardList,
  Wallet,
  BarChart3,
  Settings,
  PackageCheck,
  Compass,
  Menu,
  X,
  Download,
  User,
  Bell,
} from 'lucide-react';
import type { AppRole } from '@/types/auth';

interface NavLinkItem {
  label: string;
  path: string;
  icon: typeof LayoutDashboard;
}

function getRoleNavLinks(effectiveRole: AppRole | null): NavLinkItem[] {
  switch (effectiveRole) {
    case 'STUDENT':
      return [
        { label: 'Home', path: '/student', icon: Home },
        { label: 'Explore Hotels', path: '/student/explore', icon: Compass },
        { label: 'My Subscriptions', path: '/student/subscriptions', icon: PackageCheck },
        { label: 'My Meals', path: '/student/menus', icon: UtensilsCrossed },
        { label: 'Scan QR', path: '/student/scanner', icon: QrCode },
        { label: 'Meal Wallet', path: '/student/wallet', icon: Wallet },
        { label: 'Attendance History', path: '/student/attendance', icon: ClipboardList },
        { label: 'Payments', path: '/student/payments', icon: CreditCard },
        { label: 'Profile', path: '/student/profile', icon: User },
      ];
    case 'HOTEL_OWNER':
      return [
        { label: 'Overview', path: '/hotel', icon: LayoutDashboard },
        { label: 'Students', path: '/hotel/students', icon: Users },
        { label: 'Subscriptions', path: '/hotel/subscriptions', icon: PackageCheck },
        { label: 'Meal Plans', path: '/hotel/plans', icon: CreditCard },
        { label: 'Food Items', path: '/hotel/foods', icon: UtensilsCrossed },
        { label: 'Weekly Menus', path: '/hotel/menus', icon: CalendarCheck },
        { label: 'QR Attendance', path: '/hotel/attendance', icon: QrCode },
        { label: 'Attendance History', path: '/hotel/attendance/history', icon: ClipboardList },
        { label: 'Meal Credits', path: '/hotel/credits', icon: Wallet },
        { label: 'Payments', path: '/hotel/payments', icon: CreditCard },
        { label: 'Reports', path: '/hotel/reports', icon: BarChart3 },
        { label: 'Staff Management', path: '/hotel?tab=staff', icon: Users },
        { label: 'Hotel Settings', path: '/hotel?tab=settings', icon: Settings },
      ];
    case 'HOTEL_MANAGER':
      return [
        { label: 'Overview', path: '/hotel', icon: LayoutDashboard },
        { label: 'Students', path: '/hotel/students', icon: Users },
        { label: 'Subscriptions', path: '/hotel/subscriptions', icon: PackageCheck },
        { label: 'Meal Plans', path: '/hotel/plans', icon: CreditCard },
        { label: 'Food Items', path: '/hotel/foods', icon: UtensilsCrossed },
        { label: 'Weekly Menus', path: '/hotel/menus', icon: CalendarCheck },
        { label: 'Meal Credits', path: '/hotel/credits', icon: Wallet },
        { label: 'Staff Management', path: '/hotel?tab=staff', icon: Users },
      ];
    case 'HOTEL_STAFF':
      return [
        { label: 'Overview', path: '/hotel', icon: LayoutDashboard },
        { label: 'Students', path: '/hotel/students', icon: Users },
        { label: 'Weekly Menus', path: '/hotel/menus', icon: CalendarCheck },
      ];
    case 'SUPER_ADMIN':
      return [
        { label: 'System Overview', path: '/admin', icon: LayoutDashboard },
        { label: 'Partner Hotels', path: '/admin#hotels', icon: Building2 },
        { label: 'Platform Billing', path: '/admin#billing', icon: CreditCard },
        { label: 'Platform Users', path: '/admin#users', icon: Users },
        { label: 'System Health', path: '/admin#health', icon: ShieldCheck },
        { label: 'Audit Logs', path: '/admin#audit', icon: FileText },
      ];
    default:
      return [];
  }
}

export function DashboardLayout() {
  const { user, activeMembership, setActiveHotelId, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { canInstall, promptInstall } = usePwaInstall();

  const { data: notifBadgeData } = useQuery({
    queryKey: ['unread-notifications-badge'],
    queryFn: async () => {
      try {
        return await notificationService.listNotifications({ page: 1, page_size: 1 });
      } catch {
        return null;
      }
    },
    enabled: Boolean(user),
    retry: false,
    refetchInterval: 30000,
  });
  const unreadNotifs = notifBadgeData?.unread_count ?? 0;

  const resolveEffectiveRole = (): AppRole | null => {
    if (location.pathname.startsWith('/admin') && user?.is_superuser) {
      return 'SUPER_ADMIN';
    }
    if (location.pathname.startsWith('/student')) {
      return 'STUDENT';
    }
    if (location.pathname.startsWith('/hotel') && activeMembership) {
      return activeMembership.role;
    }
    if (user?.is_superuser) {
      return 'SUPER_ADMIN';
    }
    if (activeMembership) {
      return activeMembership.role;
    }
    if (user?.account_type === 'HOTEL_OWNER') {
      return 'HOTEL_OWNER';
    }
    return user ? 'STUDENT' : null;
  };

  const effectiveRole = resolveEffectiveRole();
  const activeMemberships = (user?.memberships || []).filter((m) => m.is_active);
  const navLinks =
    effectiveRole === 'HOTEL_OWNER' && activeMemberships.length === 0
      ? [
          { label: 'Overview', path: '/hotel', icon: LayoutDashboard },
          { label: 'Onboard a Hotel', path: '/hotels/onboard', icon: Building2 },
        ]
      : getRoleNavLinks(effectiveRole);
  const displayName = user?.full_name || user?.email || 'MealPass User';

  const handleHotelSwitch = (hotelId: string) => {
    setActiveHotelId(hotelId);
    const chosen = activeMemberships.find((m) => m.hotel_id === hotelId);
    if (chosen) {
      navigate(chosen.role === 'STUDENT' ? '/student' : '/hotel');
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <div className="flex-1 flex">
        {/* Sidebar */}
        <aside className="w-64 border-r bg-card hidden md:flex flex-col justify-between p-4">
          <div className="space-y-6">
            <Link to="/" className="flex items-center gap-2.5 font-bold text-lg tracking-tight px-2">
              <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground shadow-sm">
                <UtensilsCrossed className="h-4 w-4" />
              </div>
              <span>Meal<span className="text-primary">Pass</span></span>
            </Link>

            {activeMemberships.length > 0 && (
              <div className="space-y-1.5 px-1">
                <label
                  htmlFor="hotel-workspace-select"
                  className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground"
                >
                  Active Hotel Workspace
                </label>
                <select
                  id="hotel-workspace-select"
                  value={activeMembership?.hotel_id || ''}
                  onChange={(e) => handleHotelSwitch(e.target.value)}
                  className="w-full rounded-md border bg-background px-2.5 py-1.5 text-xs font-medium focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  {activeMemberships.map((m) => (
                    <option key={m.id} value={m.hotel_id}>
                      {m.hotel_name} ({m.role})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="space-y-1">
              <div className="px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {effectiveRole ? `${effectiveRole.replace('_', ' ')} WORKSPACE` : 'ACCOUNT'}
              </div>
              <nav className="space-y-1 pt-1">
                {navLinks.map((item) => {
                  const Icon = item.icon;
                  const [pathAndQuery, rawHash] = item.path.split('#');
                  const [itemPath, itemQuery] = pathAndQuery.split('?');
                  const itemHash = rawHash ? '#' + rawHash : '';
                  const isActive = itemHash
                    ? location.pathname === itemPath && location.hash === itemHash
                    : itemQuery
                      ? location.pathname === itemPath && location.search === `?${itemQuery}`
                      : location.pathname === itemPath && !location.search && (!location.hash || location.hash === '');
                  return (
                    <Link
                      key={item.label}
                      to={item.path}
                      className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-primary/10 text-primary font-semibold'
                          : 'text-muted-foreground hover:bg-muted hover:text-foreground'
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}

                {user?.is_superuser && effectiveRole !== 'SUPER_ADMIN' && (
                  <Link
                    to="/admin"
                    className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
                  >
                    <ShieldCheck className="h-4 w-4 shrink-0" />
                    <span>Super Admin Console</span>
                  </Link>
                )}

                {effectiveRole !== 'STUDENT' && (
                  <Link
                    to="/dashboard"
                    className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                      location.pathname === '/dashboard'
                        ? 'bg-primary/10 text-primary font-semibold'
                        : 'text-muted-foreground hover:bg-muted hover:text-foreground'
                    }`}
                  >
                    <UserCog className="h-4 w-4 shrink-0" />
                    <span>Account &amp; Sessions</span>
                  </Link>
                )}
              </nav>
            </div>
          </div>

          <div className="pt-4 border-t space-y-2">
            {canInstall && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => void promptInstall()}
                className="w-full justify-start gap-2 text-xs border-primary/30 text-primary"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Install MealPass App</span>
              </Button>
            )}
            <Link
              to="/"
              className="flex items-center gap-2 px-3 py-2 text-xs font-medium text-muted-foreground hover:text-foreground rounded-md hover:bg-muted transition-colors"
            >
              <Home className="h-3.5 w-3.5" />
              <span>Back to Public Site</span>
            </Link>
            <div className="p-2 rounded-lg bg-muted/50 flex items-center gap-2.5">
              <Avatar fallback={displayName.charAt(0).toUpperCase()} className="h-8 w-8 text-xs" />
              <div className="overflow-hidden text-xs">
                <p className="font-semibold truncate">{displayName}</p>
                <p className="text-muted-foreground text-[10px] truncate">{user?.email}</p>
              </div>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void logout()}
              className="w-full justify-start gap-2 text-xs text-muted-foreground hover:text-destructive"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign Out</span>
            </Button>
          </div>
        </aside>

        {/* Mobile Slide-Over Navigation Drawer */}
        {mobileMenuOpen && (
          <div className="fixed inset-0 z-50 md:hidden flex">
            <div
              className="fixed inset-0 bg-black/50"
              onClick={() => setMobileMenuOpen(false)}
              aria-hidden="true"
            />
            <div className="relative z-10 w-72 max-w-[82vw] bg-card border-r flex flex-col justify-between p-4 shadow-xl overflow-y-auto">
              <div className="space-y-5">
                <div className="flex items-center justify-between">
                  <Link
                    to="/"
                    onClick={() => setMobileMenuOpen(false)}
                    className="flex items-center gap-2 font-bold text-base"
                  >
                    <div className="h-7 w-7 rounded-lg bg-primary flex items-center justify-center text-primary-foreground">
                      <UtensilsCrossed className="h-4 w-4" />
                    </div>
                    <span>
                      Meal<span className="text-primary">Pass</span>
                    </span>
                  </Link>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label="Close mobile navigation"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    <X className="h-4 w-4" />
                  </Button>
                </div>

                {activeMemberships.length > 0 && (
                  <div className="space-y-1">
                    <label
                      htmlFor="mobile-hotel-select"
                      className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground"
                    >
                      Active Hotel Workspace
                    </label>
                    <select
                      id="mobile-hotel-select"
                      value={activeMembership?.hotel_id || ''}
                      onChange={(e) => {
                        handleHotelSwitch(e.target.value);
                        setMobileMenuOpen(false);
                      }}
                      className="w-full rounded-md border bg-background px-2.5 py-1.5 text-xs font-medium"
                    >
                      {activeMemberships.map((m) => (
                        <option key={m.id} value={m.hotel_id}>
                          {m.hotel_name} ({m.role})
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <nav className="space-y-1">
                  {navLinks.map((item) => {
                    const Icon = item.icon;
                    return (
                      <Link
                        key={`mobile-${item.label}`}
                        to={item.path}
                        onClick={() => setMobileMenuOpen(false)}
                        className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-foreground hover:bg-muted"
                      >
                        <Icon className="h-4 w-4 text-primary shrink-0" />
                        <span>{item.label}</span>
                      </Link>
                    );
                  })}
                </nav>
              </div>

              <div className="pt-4 border-t space-y-2">
                {canInstall && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void promptInstall()}
                    className="w-full justify-start gap-2 text-xs text-primary border-primary/30"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Install MealPass App
                  </Button>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    void logout();
                  }}
                  className="w-full justify-start gap-2 text-xs text-destructive"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Main View Area */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Top Bar */}
          <header className="h-16 border-b px-4 sm:px-6 flex items-center justify-between bg-card/60 backdrop-blur-sm sticky top-0 z-30">
            <div className="flex items-center gap-2.5">
              <Button
                variant="outline"
                size="sm"
                aria-label="Open navigation menu"
                onClick={() => setMobileMenuOpen(true)}
                className="md:hidden px-2.5"
              >
                <Menu className="h-4 w-4" />
              </Button>
              <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20">
                {effectiveRole ? effectiveRole.replace('_', ' ') : 'AUTHENTICATED'}
              </span>
              {activeMembership && (
                <span className="text-xs text-muted-foreground hidden sm:inline">
                  {activeMembership.hotel_name}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              {canInstall && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void promptInstall()}
                  className="hidden sm:inline-flex md:hidden gap-1.5 text-xs"
                >
                  <Download className="h-3.5 w-3.5" />
                  Install App
                </Button>
              )}
              <Link
                to="/notifications"
                aria-label="Notifications"
                className="relative inline-flex items-center justify-center h-9 w-9 rounded-md border bg-background hover:bg-muted transition-colors"
              >
                <Bell className="h-4 w-4 text-foreground" />
                {unreadNotifs > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[16px] px-1 rounded-full bg-primary text-primary-foreground text-[10px] font-bold flex items-center justify-center">
                    {unreadNotifs > 99 ? '99+' : unreadNotifs}
                  </span>
                )}
              </Link>
              <BackendStatusBadge />
              <Button
                variant="outline"
                size="sm"
                onClick={() => void logout()}
                className="md:hidden gap-1.5"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden xs:inline">Sign Out</span>
              </Button>
            </div>
          </header>

          {/* Page Content */}
          <main className="flex-1 p-4 sm:p-6 md:p-8 pb-24 md:pb-8 overflow-y-auto">
            <Outlet />
          </main>

          {/* Mobile Bottom Navigation Bar for Student App */}
          {effectiveRole === 'STUDENT' && (
            <nav
              aria-label="Mobile quick navigation"
              className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t bg-card/95 backdrop-blur-md grid grid-cols-5 h-16 px-1"
            >
              {[
                { label: 'Home', path: '/student', icon: Home },
                { label: 'Explore', path: '/student/explore', icon: Compass },
                { label: 'Scan', path: '/student/scanner', icon: QrCode },
                { label: 'Meals', path: '/student/menus', icon: UtensilsCrossed },
                { label: 'Wallet', path: '/student/wallet', icon: Wallet },
              ].map((item) => {
                const Icon = item.icon;
                const active = location.pathname === item.path;
                return (
                  <Link
                    key={`bnav-${item.path}`}
                    to={item.path}
                    className={`flex flex-col items-center justify-center gap-0.5 text-[10px] font-medium transition-colors ${
                      active ? 'text-primary font-semibold' : 'text-muted-foreground'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          )}
        </div>
      </div>
    </div>
  );
}
