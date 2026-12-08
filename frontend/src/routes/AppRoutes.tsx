import { Routes, Route, Navigate } from 'react-router-dom';
import { PublicLayout } from '@/components/layout/PublicLayout';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import { ProtectedRoute } from '@/components/auth/ProtectedRoute';
import { LandingPage } from '@/pages/public/LandingPage';
import { DiscoverHotelsPage } from '@/pages/public/DiscoverHotelsPage';
import { LoginPage } from '@/pages/public/LoginPage';
import { RegisterPage } from '@/pages/public/RegisterPage';
import { ForgotPasswordPage } from '@/pages/public/ForgotPasswordPage';
import { ResetPasswordPage } from '@/pages/public/ResetPasswordPage';
import { AccountDashboard } from '@/pages/dashboards/AccountDashboard';
import { HotelOnboardingPage } from '@/pages/dashboards/HotelOnboardingPage';
import { FoodManagementPage } from '@/pages/dashboards/FoodManagementPage';
import { MenuCalendarPage } from '@/pages/dashboards/MenuCalendarPage';
import { MealPlansPage } from '@/pages/dashboards/MealPlansPage';
import { StudentMenusPage } from '@/pages/dashboards/StudentMenusPage';
import { CheckoutPage } from '@/pages/dashboards/CheckoutPage';
import { PaymentStatusPage } from '@/pages/dashboards/PaymentStatusPage';
import { SubscriptionConfirmationPage } from '@/pages/dashboards/SubscriptionConfirmationPage';
import { MySubscriptionsPage } from '@/pages/dashboards/MySubscriptionsPage';
import { HotelPaymentsPage } from '@/pages/dashboards/HotelPaymentsPage';
import { MealWalletPage } from '@/pages/dashboards/MealWalletPage';
import { StudentScannerPage } from '@/pages/dashboards/StudentScannerPage';
import { StudentAttendancePage } from '@/pages/dashboards/StudentAttendancePage';
import { StudentPaymentsPage } from '@/pages/dashboards/StudentPaymentsPage';
import { NotificationsPage } from '@/pages/dashboards/NotificationsPage';
import { HotelAttendancePage } from '@/pages/dashboards/HotelAttendancePage';
import { HotelStudentsPage } from '@/pages/dashboards/HotelStudentsPage';
import { HotelSubscriptionsPage } from '@/pages/dashboards/HotelSubscriptionsPage';
import { HotelAttendanceHistoryPage } from '@/pages/dashboards/HotelAttendanceHistoryPage';
import { HotelCreditsPage } from '@/pages/dashboards/HotelCreditsPage';
import { HotelReportsPage } from '@/pages/dashboards/HotelReportsPage';
import { StudentDashboard } from '@/pages/dashboards/StudentDashboard';
import { HotelDashboard } from '@/pages/dashboards/HotelDashboard';
import { AdminDashboard } from '@/pages/dashboards/AdminDashboard';
import { UnauthorizedPage } from '@/pages/UnauthorizedPage';
import { ForbiddenPage } from '@/pages/ForbiddenPage';
import { NotFoundPage } from '@/pages/NotFoundPage';

export function AppRoutes() {
  return (
    <Routes>
      {/* Public Pages */}
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/discover" element={<DiscoverHotelsPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/unauthorized" element={<UnauthorizedPage />} />
        <Route path="/forbidden" element={<ForbiddenPage />} />
        <Route path="/404" element={<NotFoundPage />} />
      </Route>

      {/* Protected Authenticated Workspaces */}
      <Route element={<ProtectedRoute />}>
        <Route element={<DashboardLayout />}>
          <Route path="/dashboard" element={<AccountDashboard />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/hotels/onboard" element={<HotelOnboardingPage />} />
          <Route path="/checkout" element={<CheckoutPage />} />
          <Route path="/payments/status/:subscriptionId" element={<PaymentStatusPage />} />
          <Route
            path="/subscriptions/:subscriptionId/confirmation"
            element={<SubscriptionConfirmationPage />}
          />
          <Route path="/student/explore" element={<DiscoverHotelsPage />} />
          <Route path="/student/subscriptions" element={<MySubscriptionsPage />} />
          <Route path="/student/wallet" element={<MealWalletPage />} />
          <Route path="/student/scanner" element={<StudentScannerPage />} />
          <Route path="/student/attendance" element={<StudentAttendancePage />} />
          <Route path="/student/payments" element={<StudentPaymentsPage />} />
          <Route path="/student/profile" element={<AccountDashboard />} />

          <Route element={<ProtectedRoute allowedRoles={['STUDENT']} />}>
            <Route path="/student" element={<StudentDashboard />} />
            <Route path="/student/menus" element={<StudentMenusPage />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['HOTEL_OWNER']} />}>
            <Route path="/hotel/payments" element={<HotelPaymentsPage />} />
            <Route path="/hotel/attendance" element={<HotelAttendancePage />} />
            <Route path="/hotel/attendance/history" element={<HotelAttendanceHistoryPage />} />
            <Route path="/hotel/reports" element={<HotelReportsPage />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['HOTEL_OWNER', 'HOTEL_MANAGER']} />}>
            <Route path="/hotel/subscriptions" element={<HotelSubscriptionsPage />} />
            <Route path="/hotel/credits" element={<HotelCreditsPage />} />
            <Route path="/hotel/foods" element={<FoodManagementPage />} />
            <Route path="/hotel/plans" element={<MealPlansPage />} />
          </Route>

          <Route
            element={
              <ProtectedRoute
                allowedRoles={['HOTEL_OWNER', 'HOTEL_MANAGER', 'HOTEL_STAFF']}
              />
            }
          >
            <Route path="/hotel" element={<HotelDashboard />} />
            <Route path="/hotel/students" element={<HotelStudentsPage />} />
            <Route path="/hotel/menus" element={<MenuCalendarPage />} />
          </Route>

          <Route element={<ProtectedRoute allowedRoles={['SUPER_ADMIN']} />}>
            <Route path="/admin" element={<AdminDashboard />} />
          </Route>
        </Route>
      </Route>

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/404" replace />} />
    </Routes>
  );
}
