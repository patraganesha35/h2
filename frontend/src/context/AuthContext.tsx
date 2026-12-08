import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useNavigate } from 'react-router-dom';
import {
  getCsrfToken,
  registerSessionExpiredHandler,
  setAuthTokens,
} from '@/services/api';
import { authService } from '@/services/authService';
import type {
  AppRole,
  LoginPayload,
  MembershipSummary,
  RegisterPayload,
  RegistrationOtpInitResponse,
  ResendRegistrationOtpPayload,
  UserProfile,
  VerifyRegistrationOtpPayload,
} from '@/types/auth';

interface AuthContextValue {
  user: UserProfile | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  sessionExpired: boolean;
  activeMembership: MembershipSummary | null;
  setActiveHotelId: (hotelId: string) => void;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  register: (payload: RegisterPayload) => Promise<RegistrationOtpInitResponse>;
  verifyRegistrationOtp: (payload: VerifyRegistrationOtpPayload) => Promise<UserProfile>;
  resendRegistrationOtp: (
    payload: ResendRegistrationOtpPayload
  ) => Promise<RegistrationOtpInitResponse>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<void>;
  clearSessionExpired: () => void;
  hasAnyRole: (allowedRoles: AppRole[]) => boolean;
  getDefaultDashboardPath: (profile?: UserProfile | null) => string;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const HOTEL_MANAGEMENT_ROLES = new Set(['HOTEL_OWNER', 'HOTEL_MANAGER', 'HOTEL_STAFF']);

export function resolveDefaultDashboardPath(
  profile: UserProfile | null | undefined,
  activeMembership?: MembershipSummary | null
): string {
  if (!profile) {
    return '/login';
  }
  if (profile.is_superuser) {
    return '/admin';
  }
  const membership =
    activeMembership ?? profile.memberships.find((m) => m.is_active) ?? null;
  if (membership) {
    if (HOTEL_MANAGEMENT_ROLES.has(membership.role)) {
      return '/hotel';
    }
    if (membership.role === 'STUDENT') {
      return '/student';
    }
  }
  if (profile.account_type === 'HOTEL_OWNER') {
    return '/hotels/onboard';
  }
  return '/student';
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [sessionExpired, setSessionExpired] = useState<boolean>(false);
  const [activeHotelId, setActiveHotelId] = useState<string | null>(null);
  const navigate = useNavigate();

  const activeMembership = useMemo(() => {
    if (!user || user.memberships.length === 0) {
      return null;
    }
    const activeList = user.memberships.filter((m) => m.is_active);
    if (activeList.length === 0) {
      return null;
    }
    if (activeHotelId) {
      const matched = activeList.find((m) => m.hotel_id === activeHotelId);
      if (matched) {
        return matched;
      }
    }
    return activeList[0];
  }, [user, activeHotelId]);

  useEffect(() => {
    registerSessionExpiredHandler(() => {
      setUser(null);
      setAuthTokens(null, null);
      setSessionExpired(true);
      navigate('/unauthorized', { replace: true, state: { reason: 'session_expired' } });
    });
    return () => registerSessionExpiredHandler(null);
  }, [navigate]);

  useEffect(() => {
    let mounted = true;
    async function bootstrapSession() {
      try {
        const csrf = getCsrfToken();
        if (!csrf) {
          return;
        }
        const refreshed = await authService.refresh();
        if (mounted && refreshed?.user) {
          setUser(refreshed.user);
          setSessionExpired(false);
        }
      } catch {
        if (mounted) {
          setUser(null);
        }
      } finally {
        if (mounted) {
          setIsLoading(false);
        }
      }
    }
    bootstrapSession();
    return () => {
      mounted = false;
    };
  }, []);

  const login = useCallback(async (payload: LoginPayload): Promise<UserProfile> => {
    const res = await authService.login(payload);
    setUser(res.user);
    setSessionExpired(false);
    const firstActive = res.user.memberships.find((m) => m.is_active);
    setActiveHotelId(firstActive ? firstActive.hotel_id : null);
    return res.user;
  }, []);

  const register = useCallback(
    async (payload: RegisterPayload): Promise<RegistrationOtpInitResponse> => {
      return authService.register(payload);
    },
    []
  );

  const verifyRegistrationOtp = useCallback(
    async (payload: VerifyRegistrationOtpPayload): Promise<UserProfile> => {
      return authService.verifyRegistrationOtp(payload);
    },
    []
  );

  const resendRegistrationOtp = useCallback(
    async (payload: ResendRegistrationOtpPayload): Promise<RegistrationOtpInitResponse> => {
      return authService.resendRegistrationOtp(payload);
    },
    []
  );

  const logout = useCallback(async () => {
    try {
      await authService.logout();
    } finally {
      setUser(null);
      setActiveHotelId(null);
      setSessionExpired(false);
      navigate('/login', { replace: true });
    }
  }, [navigate]);

  const logoutAll = useCallback(async () => {
    try {
      await authService.logoutAll();
    } finally {
      setUser(null);
      setActiveHotelId(null);
      setSessionExpired(false);
      navigate('/login', { replace: true });
    }
  }, [navigate]);

  const refreshUser = useCallback(async () => {
    const profile = await authService.getCurrentUser();
    setUser(profile);
  }, []);

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  const hasAnyRole = useCallback(
    (allowedRoles: AppRole[]): boolean => {
      if (!user) {
        return false;
      }
      if (allowedRoles.includes('SUPER_ADMIN') && user.is_superuser) {
        return true;
      }
      const activeRoles = new Set(
        user.memberships.filter((m) => m.is_active).map((m) => m.role)
      );
      const hasHotelManagement = user.memberships.some(
        (m) => m.is_active && HOTEL_MANAGEMENT_ROLES.has(m.role)
      );
      if (
        allowedRoles.includes('HOTEL_OWNER') &&
        user.account_type === 'HOTEL_OWNER' &&
        !hasHotelManagement
      ) {
        return true;
      }
      if (
        allowedRoles.includes('STUDENT') &&
        !user.is_superuser &&
        !hasHotelManagement &&
        user.account_type !== 'HOTEL_OWNER'
      ) {
        return true;
      }
      return allowedRoles.some((role) => role !== 'SUPER_ADMIN' && activeRoles.has(role));
    },
    [user]
  );

  const getDefaultDashboardPath = useCallback(
    (profile?: UserProfile | null) =>
      resolveDefaultDashboardPath(profile ?? user, activeMembership),
    [user, activeMembership]
  );

  const value: AuthContextValue = {
    user,
    isAuthenticated: Boolean(user),
    isLoading,
    sessionExpired,
    activeMembership,
    setActiveHotelId,
    login,
    register,
    verifyRegistrationOtp,
    resendRegistrationOtp,
    logout,
    logoutAll,
    refreshUser,
    clearSessionExpired,
    hasAnyRole,
    getDefaultDashboardPath,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
