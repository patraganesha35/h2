import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Lock,
  Printer,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Unlock,
  Users,
  XCircle,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { attendanceService } from '@/services/attendanceService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function HotelAttendancePage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const isOwner = activeMembership?.role === 'HOTEL_OWNER';

  const [targetDate, setTargetDate] = useState('');
  const [replaceReason, setReplaceReason] = useState('');
  const [showReplaceForm, setShowReplaceForm] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: qrData, isLoading: qrLoading } = useQuery({
    queryKey: ['owner-permanent-qr', hotelId],
    queryFn: () => attendanceService.getPermanentQr(hotelId!),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const { data: summary, isLoading: summaryLoading } = useQuery({
    queryKey: ['owner-attendance-summary', hotelId, targetDate],
    queryFn: () =>
      attendanceService.getOwnerAttendanceSummary(hotelId!, targetDate || undefined),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['owner-permanent-qr', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['owner-attendance-summary', hotelId] });
  };

  const replaceMutation = useMutation({
    mutationFn: () => attendanceService.revokeAndReplaceQr(hotelId!, replaceReason.trim()),
    onSuccess: (nextQr) => {
      setErrorMsg(null);
      setShowReplaceForm(false);
      setReplaceReason('');
      setFeedback(
        `Permanent QR replaced (v${nextQr.version}). Previous QR is now revoked and cannot be scanned.`
      );
      refreshAll();
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to replace permanent QR.');
    },
  });

  const toggleServiceMutation = useMutation({
    mutationFn: ({ mealType, isOpen }: { mealType: string; isOpen: boolean }) =>
      attendanceService.setServiceOpenState(hotelId!, mealType, {
        service_date: summary?.service_date,
        is_open: isOpen,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `${res.meal_type} attendance on ${res.service_date} is now ${res.is_open ? 'OPEN' : 'CLOSED'}.`
      );
      refreshAll();
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.message || 'Unable to toggle meal service status.');
    },
  });

  const handleDownloadSvg = () => {
    if (!qrData?.svg_markup) return;
    const blob = new Blob([qrData.svg_markup], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${qrData.hotel_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-permanent-qr-v${qrData.version}.svg`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadPng = () => {
    if (!qrData?.svg_markup) return;
    const svgBlob = new Blob([qrData.svg_markup], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = 600;
      canvas.height = 600;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const pngUrl = canvas.toDataURL('image/png');
        const a = document.createElement('a');
        a.href = pngUrl;
        a.download = `${qrData.hotel_name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-permanent-qr-v${qrData.version}.png`;
        a.click();
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  if (!hotelId || !isOwner) {
    return (
      <Card className="p-8 text-center space-y-3">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Owner-Only QR &amp; Attendance Controls</h1>
        <p className="text-xs text-muted-foreground">
          Permanent hotel QR management and meal service attendance gates are restricted exclusively to HOTEL_OWNER accounts.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <QrCode className="h-6 w-6 text-primary" />
            Permanent Hotel QR &amp; Daily Attendance
          </h1>
          <p className="text-sm text-muted-foreground">
            One static, printable QR code for all meal services — backed by atomic server-side eligibility checks.
          </p>
        </div>
        <div className="flex items-center gap-2 print:hidden">
          <Input
            type="date"
            aria-label="Attendance summary date"
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
            className="w-40"
          />
          <Button variant="outline" size="sm" onClick={refreshAll} className="gap-1.5">
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}
      {errorMsg && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
        >
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Permanent QR Display Card + Print/Download/Revoke */}
      <Card className="border-primary/30">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-base">Permanent Hotel Counter QR Code</CardTitle>
              <CardDescription className="text-xs">
                Works across Breakfast, Lunch, Evening Snacks, and Dinner without daily rotation or expiry.
              </CardDescription>
            </div>
            {qrData && (
              <Badge variant="outline" className="border-emerald-500/40 text-emerald-700">
                Active Permanent QR &bull; v{qrData.version}
              </Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="grid gap-6 md:grid-cols-12 items-center">
          <div className="md:col-span-5 flex flex-col items-center justify-center p-6 rounded-xl border bg-white text-black space-y-2">
            {qrLoading ? (
              <LoadingSpinner size={32} />
            ) : qrData ? (
              <>
                <img
                  src={`data:image/svg+xml;utf8,${encodeURIComponent(qrData.svg_markup)}`}
                  alt={`Permanent QR code for ${qrData.hotel_name}`}
                  className="w-48 h-48 object-contain"
                />
                <p className="font-bold text-sm text-center">{qrData.hotel_name}</p>
                <p className="text-[11px] font-mono text-gray-600">
                  Scan with MealPass Student App &bull; v{qrData.version}
                </p>
              </>
            ) : (
              <p className="text-xs text-muted-foreground">QR available upon hotel approval.</p>
            )}
          </div>

          <div className="md:col-span-7 space-y-4 text-xs">
            {qrData && (
              <div className="p-3 rounded-lg border bg-muted/20 space-y-1 font-mono break-all">
                <span className="text-muted-foreground block text-[10px] uppercase">
                  Opaque QR Token
                </span>
                <strong>{qrData.qr_token}</strong>
              </div>
            )}

            <div className="flex flex-wrap gap-2 print:hidden">
              <Button
                size="sm"
                variant="outline"
                disabled={!qrData}
                onClick={handleDownloadPng}
                className="gap-1.5"
              >
                <Download className="h-3.5 w-3.5" />
                Download PNG
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!qrData}
                onClick={handleDownloadSvg}
                className="gap-1.5"
              >
                <Download className="h-3.5 w-3.5" />
                Download SVG
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!qrData}
                onClick={() => window.print()}
                className="gap-1.5"
              >
                <Printer className="h-3.5 w-3.5" />
                Print QR Poster
              </Button>
              <Button
                size="sm"
                variant="destructive"
                disabled={!qrData}
                onClick={() => setShowReplaceForm((v) => !v)}
              >
                Revoke &amp; Replace QR
              </Button>
            </div>

            {showReplaceForm && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  replaceMutation.mutate();
                }}
                className="p-3 rounded-lg border border-destructive/30 bg-destructive/5 space-y-2"
              >
                <Label htmlFor="qr-replace-reason">Reason for Revoking Current QR</Label>
                <Input
                  id="qr-replace-reason"
                  required
                  placeholder="e.g., Counter poster photographed or compromised"
                  value={replaceReason}
                  onChange={(e) => setReplaceReason(e.target.value)}
                />
                <div className="flex gap-2">
                  <Button
                    type="submit"
                    size="sm"
                    variant="destructive"
                    disabled={!replaceReason.trim() || replaceMutation.isPending}
                  >
                    {replaceMutation.isPending ? 'Replacing...' : 'Confirm Revoke & Replace'}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowReplaceForm(false)}
                  >
                    Cancel
                  </Button>
                </div>
              </form>
            )}

            <div className="p-3 rounded-lg border bg-amber-500/10 border-amber-500/30 text-amber-900 dark:text-amber-200 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
              <span>
                <strong>Permanent QR Security Notice:</strong> Because this QR code never rotates, it can be photographed or shared and cannot independently prove physical presence. Attendance relies on server-side service windows, subscription validity, duplicate locks, rate limits, and owner service toggles.
              </span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Daily Attendance KPIs */}
      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Expected Meals</CardDescription>
            <CardTitle className="text-3xl font-bold">
              {summary?.expected_meals ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Active subscribers minus cancellations
          </CardContent>
        </Card>
        <Card className="border-emerald-500/30 bg-emerald-500/5">
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Checked-In Students</CardDescription>
            <CardTitle className="text-3xl font-bold text-emerald-600">
              {summary?.total_checked_in ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Verified via permanent QR
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Cancelled Meals</CardDescription>
            <CardTitle className="text-3xl font-bold">
              {summary?.cancelled_meals ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Cancelled before deadline
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Pending Arrivals</CardDescription>
            <CardTitle className="text-3xl font-bold text-primary">
              {summary?.pending_arrivals ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Expected minus checked-in
          </CardContent>
        </Card>
      </div>

      {/* Meal-Wise Breakdown + Open/Close Attendance Controls */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Clock className="h-4 w-4 text-primary" />
            Meal-Wise Attendance &amp; Service Gates ({summary?.service_date || 'Today'})
          </CardTitle>
          <CardDescription className="text-xs">
            Open or close check-in attendance for each meal service at {summary?.hotel_timezone || 'hotel local time'}.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {summaryLoading ? (
            <LoadingSpinner size={24} />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {(summary?.meal_breakdown || []).map((item) => (
                <div key={item.meal_type} className="p-3.5 rounded-lg border space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-sm">{item.meal_type}</span>
                      <span className="text-muted-foreground ml-2 font-mono">
                        {item.service_start}–{item.service_end}
                      </span>
                    </div>
                    <Button
                      size="sm"
                      variant={item.is_open ? 'outline' : 'default'}
                      disabled={toggleServiceMutation.isPending}
                      onClick={() =>
                        toggleServiceMutation.mutate({
                          mealType: item.meal_type,
                          isOpen: !item.is_open,
                        })
                      }
                      className="gap-1.5"
                    >
                      {item.is_open ? (
                        <>
                          <Lock className="h-3.5 w-3.5" />
                          Close Attendance
                        </>
                      ) : (
                        <>
                          <Unlock className="h-3.5 w-3.5" />
                          Open Attendance
                        </>
                      )}
                    </Button>
                  </div>
                  <div className="grid grid-cols-4 gap-2 pt-2 border-t text-center font-mono">
                    <div>
                      <span className="block text-[10px] text-muted-foreground">Expected</span>
                      <strong>{item.expected_meals}</strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-muted-foreground">Checked-In</span>
                      <strong className="text-emerald-600">{item.checked_in_count}</strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-muted-foreground">Cancelled</span>
                      <strong>{item.cancelled_count}</strong>
                    </div>
                    <div>
                      <span className="block text-[10px] text-muted-foreground">Pending</span>
                      <strong className="text-primary">{item.pending_arrivals}</strong>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Recent Attendance List */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Users className="h-4 w-4 text-primary" />
            Recent Attendance Check-Ins
          </CardTitle>
          <CardDescription className="text-xs">
            Verified student names, meal services, and check-in timestamps.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {(summary?.recent_attendance || []).length === 0 ? (
            <div className="py-6 text-center text-xs text-muted-foreground space-y-1">
              <XCircle className="h-6 w-6 mx-auto text-muted-foreground/60" />
              <p>No student check-ins recorded for this date yet.</p>
            </div>
          ) : (
            <div className="space-y-2">
              {(summary?.recent_attendance || []).map((rec) => (
                <div
                  key={rec.id}
                  className="p-3 rounded-lg border flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-sm">{rec.student_name}</p>
                    <p className="text-muted-foreground font-mono">
                      {rec.student_email || rec.student_user_id} &bull; Sub {rec.subscription_id.slice(0, 8)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 font-mono">
                    <Badge variant="secondary">{rec.meal_type}</Badge>
                    <Badge variant="outline" className="border-emerald-500/30 text-emerald-700">
                      {rec.status}
                    </Badge>
                    <span className="text-muted-foreground">
                      {rec.scanned_at.slice(0, 19).replace('T', ' ')}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
