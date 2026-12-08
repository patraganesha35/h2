import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Calendar,
  CheckCircle2,
  ClipboardList,
  MapPin,
  QrCode,
  UtensilsCrossed,
} from 'lucide-react';
import { attendanceService } from '@/services/attendanceService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function StudentAttendancePage() {
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['student-attendance-history', page],
    queryFn: () => attendanceService.listMyAttendanceHistory(page, 15),
    retry: false,
  });

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ClipboardList className="h-6 w-6 text-primary" />
            Attendance History
          </h1>
          <p className="text-sm text-muted-foreground">
            Verified QR meal check-ins across your partner hotels, including food served for each service slot.
          </p>
        </div>
        <Link to="/student/scanner">
          <Button size="sm" className="gap-1.5 w-full sm:w-auto">
            <QrCode className="h-4 w-4" />
            Scan QR Now
          </Button>
        </Link>
      </div>

      {isLoading ? (
        <div className="py-12 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : isError ? (
        <Card className="p-6 text-center text-xs text-destructive">
          Unable to load attendance history right now. Please try again shortly.
        </Card>
      ) : !data || data.items.length === 0 ? (
        <Card className="p-10 text-center space-y-3">
          <QrCode className="h-9 w-9 text-muted-foreground mx-auto" />
          <p className="font-semibold text-sm">No meal check-ins recorded yet</p>
          <p className="text-xs text-muted-foreground max-w-md mx-auto">
            Visit an approved partner hotel during meal hours and scan their counter QR code to log your first meal check-in.
          </p>
          <Link to="/student/scanner">
            <Button size="sm" variant="outline">
              Open QR Scanner
            </Button>
          </Link>
        </Card>
      ) : (
        <div className="space-y-3">
          {data.items.map((row) => (
            <Card key={row.id} className="overflow-hidden">
              <CardHeader className="pb-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-muted/20 border-b">
                <div className="space-y-1">
                  <CardTitle className="text-base flex items-center gap-2">
                    <MapPin className="h-4 w-4 text-primary shrink-0" />
                    <span>{row.hotel_name}</span>
                  </CardTitle>
                  <CardDescription className="text-xs flex flex-wrap items-center gap-2 font-mono">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5" />
                      {row.service_date}
                    </span>
                    <span>&bull;</span>
                    <span>{row.meal_type.replace(/_/g, ' ')}</span>
                    <span>&bull;</span>
                    <span>{new Date(row.scanned_at).toLocaleTimeString()}</span>
                  </CardDescription>
                </div>
                <Badge
                  variant="outline"
                  className="gap-1 self-start sm:self-center text-emerald-700 border-emerald-500/30 bg-emerald-500/10"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {row.status}
                </Badge>
              </CardHeader>
              <CardContent className="pt-3 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-muted-foreground font-medium inline-flex items-center gap-1 mr-1">
                    <UtensilsCrossed className="h-3.5 w-3.5 text-primary" />
                    Food Served:
                  </span>
                  {row.food_served && row.food_served.length > 0 ? (
                    row.food_served.map((dish, idx) => (
                      <Badge key={`${row.id}-food-${idx}`} variant="secondary" className="text-[11px]">
                        {dish}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-muted-foreground">
                      Standard hotel service menu (menu items not itemized)
                    </span>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}

          {data.pages > 1 && (
            <div className="flex items-center justify-between pt-3 text-xs text-muted-foreground">
              <span>
                Page {data.page} of {data.pages} ({data.total} check-ins)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= data.pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
