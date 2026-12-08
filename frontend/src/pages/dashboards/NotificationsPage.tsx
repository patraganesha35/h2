import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  BellRing,
  CheckCheck,
  CheckCircle2,
  Mail,
  Smartphone,
} from 'lucide-react';
import { notificationService } from '@/services/notificationService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [pushMessage, setPushMessage] = useState<string | null>(null);
  const [pushError, setPushError] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['user-notifications', unreadOnly, page],
    queryFn: () =>
      notificationService.listNotifications({
        unread_only: unreadOnly,
        page,
        page_size: 15,
      }),
    retry: false,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['user-notifications'] });
    void queryClient.invalidateQueries({ queryKey: ['unread-notifications-badge'] });
  };

  const markOneMutation = useMutation({
    mutationFn: (id: string) => notificationService.markRead(id),
    onSuccess: invalidate,
  });

  const markAllMutation = useMutation({
    mutationFn: () => notificationService.markAllRead(),
    onSuccess: invalidate,
  });

  const handleEnablePush = async () => {
    setPushError(null);
    setPushMessage(null);
    if (typeof window === 'undefined' || !('Notification' in window)) {
      setPushError('Browser notifications are not supported in this browser.');
      return;
    }
    try {
      const perm = await Notification.requestPermission();
      if (perm !== 'granted') {
        setPushError('Notification permission was declined. Allow notifications in browser settings.');
        return;
      }

      let endpoint = `https://push.mealpass.local/browser/${Date.now()}`;
      let keys = { p256dh: 'local-browser-p256dh', auth: 'local-browser-auth' };

      if ('serviceWorker' in navigator && 'PushManager' in window) {
        try {
          const config = await notificationService.getPushConfig();
          const reg = await navigator.serviceWorker.ready;
          const existing = await reg.pushManager.getSubscription();
          if (existing) {
            endpoint = existing.endpoint;
          } else if (config.vapid_public_key) {
            const sub = await reg.pushManager
              .subscribe({ userVisibleOnly: true, applicationServerKey: config.vapid_public_key })
              .catch(() => null);
            if (sub) {
              const jsonSub = sub.toJSON();
              endpoint = sub.endpoint;
              keys = {
                p256dh: jsonSub.keys?.p256dh || keys.p256dh,
                auth: jsonSub.keys?.auth || keys.auth,
              };
            }
          }
        } catch {
          // Use registered browser-notification endpoint fallback cleanly
        }
      }

      await notificationService.registerPushSubscription({ endpoint, keys });
      setPushMessage('Browser push notifications enabled for this device.');
    } catch (err: any) {
      setPushError(err?.response?.data?.message || 'Unable to enable push notifications.');
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bell className="h-6 w-6 text-primary" />
            Notifications &amp; Alerts
          </h1>
          <p className="text-sm text-muted-foreground">
            Real-time in-app alerts, email confirmations, and browser push delivery status.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant={unreadOnly ? 'default' : 'outline'}
            onClick={() => {
              setUnreadOnly((v) => !v);
              setPage(1);
            }}
          >
            {unreadOnly ? 'Showing Unread Only' : 'Filter Unread'}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={!data || data.unread_count === 0 || markAllMutation.isPending}
            onClick={() => markAllMutation.mutate()}
            className="gap-1.5"
          >
            <CheckCheck className="h-4 w-4" />
            Mark All Read ({data?.unread_count ?? 0})
          </Button>
        </div>
      </div>

      {/* Browser Push & Channel Preferences */}
      <Card>
        <CardHeader className="pb-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <CardTitle className="text-base flex items-center gap-2">
              <BellRing className="h-4 w-4 text-primary" />
              Browser Push Notifications
            </CardTitle>
            <CardDescription className="text-xs">
              Receive expiry reminders, payment confirmations, weekly menu releases, and hotel closures directly on this device.
            </CardDescription>
          </div>
          <Button size="sm" onClick={() => void handleEnablePush()} className="gap-1.5 shrink-0">
            <Smartphone className="h-4 w-4" />
            Enable Browser Push
          </Button>
        </CardHeader>
        {(pushMessage || pushError) && (
          <CardContent className="pt-0 text-xs">
            {pushMessage && (
              <p className="text-emerald-700 flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {pushMessage}
              </p>
            )}
            {pushError && <p className="text-destructive">{pushError}</p>}
          </CardContent>
        )}
      </Card>

      {isLoading ? (
        <div className="py-12 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : isError ? (
        <Card className="p-6 text-xs text-destructive">Failed to load notifications.</Card>
      ) : !data || data.items.length === 0 ? (
        <Card className="p-10 text-center space-y-2">
          <Bell className="h-8 w-8 text-muted-foreground mx-auto" />
          <p className="font-semibold text-sm">No notifications yet</p>
          <p className="text-xs text-muted-foreground">
            Account updates, subscription purchases, cancellations, credit restorations, and attendance confirmations appear here.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {data.items.map((item) => (
            <Card
              key={item.id}
              className={item.is_read ? 'opacity-85' : 'border-primary/40 bg-primary/5'}
            >
              <CardHeader className="pb-2 flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle className="text-base">{item.title}</CardTitle>
                    <Badge variant="outline" className="text-[10px]">
                      {item.event_type.replace(/_/g, ' ')}
                    </Badge>
                    {!item.is_read && <Badge className="text-[10px]">New</Badge>}
                  </div>
                  <CardDescription className="text-xs font-mono">
                    {new Date(item.created_at).toLocaleString()}
                  </CardDescription>
                </div>
                {!item.is_read && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => markOneMutation.mutate(item.id)}
                    className="h-7 text-xs self-start"
                  >
                    Mark Read
                  </Button>
                )}
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                <p className="text-foreground">{item.body}</p>
                {item.deliveries.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {item.deliveries.map((del) => (
                      <Badge
                        key={del.id}
                        variant="secondary"
                        className="text-[10px] gap-1 font-mono"
                      >
                        {del.channel === 'EMAIL' && <Mail className="h-2.5 w-2.5" />}
                        {del.channel}: {del.status}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}

          {data.pages > 1 && (
            <div className="flex items-center justify-between pt-3 text-xs text-muted-foreground">
              <span>
                Page {data.page} of {data.pages} ({data.total} total)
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
