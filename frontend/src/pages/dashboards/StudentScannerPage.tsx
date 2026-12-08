import { ChangeEvent, useEffect, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useSearchParams, Link } from 'react-router-dom';
import jsQR from 'jsqr';
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  CreditCard,
  ImageUp,
  QrCode,
  RefreshCw,
  ShieldAlert,
  UtensilsCrossed,
} from 'lucide-react';
import { attendanceService } from '@/services/attendanceService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { CheckInConfirmation, QrScanResolution } from '@/types/attendance';

function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `mp_att_${Date.now()}_${Math.random().toString(36).slice(2, 12)}`;
}

export function StudentScannerPage() {
  const [searchParams] = useSearchParams();
  const initialQr = searchParams.get('qr') || '';

  const [qrInput, setQrInput] = useState(initialQr);
  const [resolution, setResolution] = useState<QrScanResolution | null>(null);
  const [selectedSubId, setSelectedSubId] = useState('');
  const [selectedMeal, setSelectedMeal] = useState('');
  const [idempotencyKey, setIdempotencyKey] = useState(generateIdempotencyKey);
  const [confirmation, setConfirmation] = useState<CheckInConfirmation | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [cameraActive, setCameraActive] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const scanTimerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const stopCamera = () => {
    if (scanTimerRef.current !== null) {
      window.clearTimeout(scanTimerRef.current);
      scanTimerRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  useEffect(() => () => stopCamera(), []);

  const scanMutation = useMutation({
    mutationFn: (raw: string) => attendanceService.scanPermanentQr(raw),
    onSuccess: (res) => {
      setErrorMsg(null);
      setConfirmation(null);
      setResolution(res);
      setIdempotencyKey(generateIdempotencyKey());
      const firstSub = res.subscriptions[0];
      if (firstSub) {
        setSelectedSubId(firstSub.subscription_id);
        const eligibleSvc =
          firstSub.eligible_services.find((s) => s.eligible_to_check_in) ||
          firstSub.eligible_services[0];
        setSelectedMeal(eligibleSvc ? eligibleSvc.meal_type : '');
      } else {
        setSelectedSubId('');
        setSelectedMeal('');
      }
    },
    onError: (err: any) => {
      setResolution(null);
      setConfirmation(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to verify hotel QR code.');
    },
  });

  useEffect(() => {
    if (initialQr) {
      scanMutation.mutate(initialQr);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQr]);

  const handleDecodedValue = (rawValue: string) => {
    const cleaned = rawValue.trim();
    if (!cleaned) return;
    setQrInput(cleaned);
    stopCamera();
    scanMutation.mutate(cleaned);
  };

  const decodeCanvasQr = (
    ctx: CanvasRenderingContext2D,
    source: CanvasImageSource,
    srcWidth: number,
    srcHeight: number,
    canvas: HTMLCanvasElement
  ): string | null => {
    const maxDim = 720;
    const scale = Math.min(1, maxDim / Math.max(srcWidth, srcHeight));
    const targetW = Math.max(1, Math.round(srcWidth * scale));
    const targetH = Math.max(1, Math.round(srcHeight * scale));
    canvas.width = targetW;
    canvas.height = targetH;
    ctx.drawImage(source, 0, 0, targetW, targetH);

    const imgData = ctx.getImageData(0, 0, targetW, targetH);
    const fullDecode = jsQR(imgData.data, imgData.width, imgData.height, {
      inversionAttempts: 'attemptBoth',
    });
    if (fullDecode?.data) {
      return fullDecode.data;
    }

    // Center-crop fallback helps when a small QR code sits in the middle of a wide frame
    if (srcWidth >= 320 && srcHeight >= 320) {
      const cropSize = Math.round(Math.min(srcWidth, srcHeight) * 0.65);
      const sx = Math.round((srcWidth - cropSize) / 2);
      const sy = Math.round((srcHeight - cropSize) / 2);
      const cropOut = Math.min(480, cropSize);
      canvas.width = cropOut;
      canvas.height = cropOut;
      ctx.drawImage(source, sx, sy, cropSize, cropSize, 0, 0, cropOut, cropOut);
      const cropData = ctx.getImageData(0, 0, cropOut, cropOut);
      const cropDecode = jsQR(cropData.data, cropData.width, cropData.height, {
        inversionAttempts: 'attemptBoth',
      });
      if (cropDecode?.data) {
        return cropDecode.data;
      }
    }

    return null;
  };

  // Attach the MediaStream and start frame decoding only AFTER <video> has mounted
  useEffect(() => {
    if (!cameraActive || !streamRef.current || !videoRef.current) {
      return;
    }

    let cancelled = false;
    const video = videoRef.current;
    const stream = streamRef.current;
    video.srcObject = stream;

    const startPlayback = async () => {
      try {
        await video.play();
      } catch {
        // Autoplay/play may resolve on loadedmetadata or user interaction
      }
    };
    void startPlayback();

    const BarcodeDetectorCtor = (window as any).BarcodeDetector;
    let detector: any = null;
    if (BarcodeDetectorCtor) {
      try {
        detector = new BarcodeDetectorCtor({ formats: ['qr_code'] });
      } catch {
        detector = null;
      }
    }

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d', { willReadFrequently: true });

    const tick = async () => {
      if (cancelled || !streamRef.current || !videoRef.current) return;

      if (video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0) {
        if (detector) {
          try {
            const codes = await detector.detect(video);
            if (cancelled) return;
            if (codes?.length > 0 && codes[0]?.rawValue) {
              handleDecodedValue(String(codes[0].rawValue));
              return;
            }
          } catch {
            // Fall back cleanly to jsQR on the same frame
          }
        }

        if (ctx) {
          try {
            const decoded = decodeCanvasQr(ctx, video, video.videoWidth, video.videoHeight, canvas);
            if (cancelled) return;
            if (decoded) {
              handleDecodedValue(decoded);
              return;
            }
          } catch {
            // Continue scanning next frame
          }
        }
      }

      if (!cancelled && streamRef.current) {
        scanTimerRef.current = window.setTimeout(() => void tick(), 120);
      }
    };

    scanTimerRef.current = window.setTimeout(() => void tick(), 120);

    return () => {
      cancelled = true;
      if (scanTimerRef.current !== null) {
        window.clearTimeout(scanTimerRef.current);
        scanTimerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraActive]);

  const startCameraScanner = async () => {
    setErrorMsg(null);
    if (
      typeof window !== 'undefined' &&
      !window.isSecureContext &&
      window.location.hostname !== 'localhost' &&
      window.location.hostname !== '127.0.0.1'
    ) {
      setErrorMsg(
        'Camera scanning requires HTTPS (or localhost). Open MealPass over HTTPS or paste the hotel QR code below.'
      );
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorMsg('Camera access is not supported in this browser. Paste or enter the QR code below.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);
    } catch (err: any) {
      const errName = String(err?.name || '');
      if (errName === 'NotAllowedError' || errName === 'PermissionDeniedError') {
        setErrorMsg(
          'Camera permission was denied. Allow camera access in your browser site settings and tap Retry Camera, or paste the QR code below.'
        );
      } else if (errName === 'NotFoundError' || errName === 'DevicesNotFoundError') {
        setErrorMsg(
          'No camera device was detected on this device. Enter or paste the hotel QR code below.'
        );
      } else if (errName === 'NotReadableError' || errName === 'TrackStartError') {
        setErrorMsg(
          'Your camera is currently in use by another application. Close the other app and tap Retry Camera, or paste the QR code below.'
        );
      } else {
        setErrorMsg('Could not access camera permission. Enter or paste the hotel QR code below.');
      }
      stopCamera();
    }
  };

  const handleScanImageFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    setErrorMsg(null);
    const objectUrl = URL.createObjectURL(file);
    try {
      const img = await new Promise<HTMLImageElement>((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = () => reject(new Error('Invalid image file'));
        el.src = objectUrl;
      });

      const BarcodeDetectorCtor = (window as any).BarcodeDetector;
      if (BarcodeDetectorCtor) {
        try {
          const detector = new BarcodeDetectorCtor({ formats: ['qr_code'] });
          const codes = await detector.detect(img);
          if (codes?.length > 0 && codes[0]?.rawValue) {
            handleDecodedValue(String(codes[0].rawValue));
            return;
          }
        } catch {
          // Fall back to jsQR
        }
      }

      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) {
        setErrorMsg('Unable to initialize image decoder in this browser.');
        return;
      }
      const w = img.naturalWidth || img.width || 600;
      const h = img.naturalHeight || img.height || 600;
      canvas.width = w;
      canvas.height = h;
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);
      const imgData = ctx.getImageData(0, 0, w, h);
      const decoded = jsQR(imgData.data, imgData.width, imgData.height, {
        inversionAttempts: 'attemptBoth',
      });
      if (decoded?.data) {
        handleDecodedValue(decoded.data);
      } else {
        setErrorMsg('No MealPass QR code was detected in that image. Try a clearer QR image or paste the QR token below.');
      }
    } catch {
      setErrorMsg('Could not read the selected QR image file.');
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  };

  const checkInMutation = useMutation({
    mutationFn: () =>
      attendanceService.checkIn({
        qr_input: qrInput.trim(),
        subscription_id: selectedSubId,
        meal_type: selectedMeal,
        idempotency_key: idempotencyKey,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setConfirmation(res);
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.message || 'Unable to complete meal check-in.';
      setErrorMsg(msg);
    },
  });

  const activeSub =
    resolution?.subscriptions.find((s) => s.subscription_id === selectedSubId) || null;
  const activeService =
    activeSub?.eligible_services.find((s) => s.meal_type === selectedMeal) || null;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <QrCode className="h-6 w-6 text-primary" />
            Scan Permanent Hotel QR
          </h1>
          <p className="text-sm text-muted-foreground">
            Scan the partner hotel&apos;s permanent counter QR code. Eligibility, service hours, and credit deduction are verified atomically on the server.
          </p>
        </div>
        <Link to="/student/wallet">
          <Button variant="outline" size="sm">
            Meal Wallet
          </Button>
        </Link>
      </div>

      {/* Step 1: Scan or Paste QR */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Step 1: Identify Hotel via Permanent QR</CardTitle>
          <CardDescription className="text-xs">
            The QR contains only an unguessable opaque hotel identifier. Use your smartphone camera or paste the QR payload/URL below.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {!cameraActive ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void startCameraScanner()}
                className="gap-1.5"
              >
                <Camera className="h-4 w-4" />
                Open Camera Scanner
              </Button>
            ) : (
              <Button type="button" variant="destructive" size="sm" onClick={stopCamera}>
                Stop Camera
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => fileInputRef.current?.click()}
              className="gap-1.5"
            >
              <ImageUp className="h-4 w-4" />
              Scan QR Image
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              aria-label="Scan QR Image File"
              className="hidden"
              onChange={(e) => void handleScanImageFile(e)}
            />
          </div>

          {cameraActive && (
            <div className="rounded-lg overflow-hidden border bg-black relative">
              <video
                ref={videoRef}
                className="w-full max-h-72 object-cover"
                muted
                playsInline
                autoPlay
              />
              <div className="px-3 py-1.5 bg-black/75 text-white text-[11px] flex items-center justify-between">
                <span>Point your camera directly at the hotel QR code...</span>
                <span className="font-mono text-emerald-400">Scanning</span>
              </div>
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (qrInput.trim()) {
                scanMutation.mutate(qrInput.trim());
              }
            }}
            className="flex flex-col sm:flex-row gap-2"
          >
            <div className="flex-1 space-y-1">
              <Label htmlFor="qr-input" className="sr-only">
                Hotel QR Code or URL
              </Label>
              <Input
                id="qr-input"
                placeholder="Paste permanent QR URL or opaque token (mp_qr_...)"
                value={qrInput}
                onChange={(e) => setQrInput(e.target.value)}
              />
            </div>
            <Button
              type="submit"
              disabled={!qrInput.trim() || scanMutation.isPending}
              className="gap-1.5"
            >
              <QrCode className="h-4 w-4" />
              {scanMutation.isPending ? 'Verifying QR...' : 'Resolve Hotel QR'}
            </Button>
          </form>
        </CardContent>
      </Card>

      {errorMsg && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-start gap-2.5"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-semibold">Check-In Verification Notice</p>
            <p>{errorMsg}</p>
          </div>
        </div>
      )}

      {/* Server-Confirmed Check-In Receipt */}
      {confirmation && (
        <Card className="border-emerald-500/40 bg-emerald-500/5">
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="text-lg flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
                <CheckCircle2 className="h-5 w-5" />
                Attendance Confirmed
              </CardTitle>
              <Badge variant="outline" className="border-emerald-500/40 text-emerald-700">
                {confirmation.status}
              </Badge>
            </div>
            <CardDescription className="text-xs">
              {confirmation.message}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 text-xs">
            <div className="p-3 rounded-lg border bg-card">
              <span className="text-muted-foreground block">Hotel</span>
              <strong>{confirmation.hotel_name}</strong>
            </div>
            <div className="p-3 rounded-lg border bg-card">
              <span className="text-muted-foreground block">Meal Service</span>
              <strong>
                {confirmation.meal_type} ({confirmation.service_date})
              </strong>
            </div>
            <div className="p-3 rounded-lg border bg-card">
              <span className="text-muted-foreground block">Credits Remaining</span>
              <strong className="text-primary text-base">{confirmation.available_credits}</strong>
            </div>
            <div className="p-3 rounded-lg border bg-card">
              <span className="text-muted-foreground block">Check-In Timestamp</span>
              <strong className="font-mono">
                {confirmation.scanned_at.slice(0, 19).replace('T', ' ')}
              </strong>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 2: Select Owned Subscription & Open Meal Service */}
      {resolution && !confirmation && (
        <Card className="border-primary/30">
          <CardHeader>
            <div className="flex items-start justify-between gap-2">
              <div>
                <CardTitle className="text-lg">{resolution.hotel_name}</CardTitle>
                <CardDescription className="text-xs">
                  {resolution.hotel_city || 'Partner Campus Mess'} &bull; Service Date:{' '}
                  {resolution.service_date} ({resolution.hotel_timezone}) &bull; QR v
                  {resolution.qr_version}
                </CardDescription>
              </div>
              <Badge variant="outline">Approved Hotel</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5 text-xs">
            {resolution.subscriptions.length === 0 ? (
              <div className="p-4 rounded-lg border bg-amber-500/10 border-amber-500/30 text-amber-900 dark:text-amber-200 space-y-2">
                <div className="flex items-center gap-2 font-semibold">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  No Active Subscription at {resolution.hotel_name}
                </div>
                <p>
                  You can only check in with an active subscription belonging to your account at this hotel.
                </p>
                <Link to="/discover">
                  <Button size="sm" variant="outline">
                    Subscribe to {resolution.hotel_name}
                  </Button>
                </Link>
              </div>
            ) : (
              <>
                <div className="space-y-2">
                  <Label htmlFor="sub-select">Select Active Subscription</Label>
                  <select
                    id="sub-select"
                    value={selectedSubId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setSelectedSubId(nextId);
                      const matched = resolution.subscriptions.find(
                        (s) => s.subscription_id === nextId
                      );
                      const firstSvc =
                        matched?.eligible_services.find((s) => s.eligible_to_check_in) ||
                        matched?.eligible_services[0];
                      setSelectedMeal(firstSvc ? firstSvc.meal_type : '');
                      setIdempotencyKey(generateIdempotencyKey());
                    }}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    {resolution.subscriptions.map((sub) => (
                      <option key={sub.subscription_id} value={sub.subscription_id}>
                        {sub.plan_name} — {sub.available_credits} credits available
                      </option>
                    ))}
                  </select>
                </div>

                {activeSub && (
                  <div className="space-y-2">
                    <Label>Select Meal Service for {resolution.service_date}</Label>
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      {activeSub.eligible_services.map((svc) => {
                        const isSelected = selectedMeal === svc.meal_type;
                        return (
                          <button
                            type="button"
                            key={svc.meal_type}
                            onClick={() => {
                              setSelectedMeal(svc.meal_type);
                              setIdempotencyKey(generateIdempotencyKey());
                              setErrorMsg(null);
                            }}
                            className={`p-3 rounded-lg border text-left transition-all space-y-1 ${
                              isSelected
                                ? 'border-primary bg-primary/5 ring-1 ring-primary'
                                : 'bg-card hover:bg-muted/40'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold flex items-center gap-1.5">
                                <UtensilsCrossed className="h-3.5 w-3.5 text-primary" />
                                {svc.meal_type}
                              </span>
                              <Badge
                                variant="outline"
                                className={
                                  svc.already_checked_in
                                    ? 'border-blue-500/30 text-blue-700'
                                    : svc.eligible_to_check_in
                                      ? 'border-emerald-500/30 text-emerald-700'
                                      : 'border-amber-500/30 text-amber-700'
                                }
                              >
                                {svc.already_checked_in
                                  ? 'ALREADY_CHECKED_IN'
                                  : svc.eligible_to_check_in
                                    ? 'Open & Eligible'
                                    : 'Unavailable'}
                              </Badge>
                            </div>
                            <p className="text-muted-foreground font-mono text-[11px]">
                              {svc.service_start}–{svc.service_end}
                            </p>
                            {svc.block_reason && (
                              <p className="text-[11px] text-amber-700">{svc.block_reason}</p>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t">
                  <div className="flex items-center gap-2 text-muted-foreground">
                    <CreditCard className="h-4 w-4 text-primary" />
                    <span>1 credit will be deducted upon check-in</span>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => scanMutation.mutate(qrInput.trim())}
                      className="gap-1.5"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Refresh
                    </Button>
                    <Button
                      type="button"
                      disabled={
                        !selectedSubId ||
                        !selectedMeal ||
                        checkInMutation.isPending ||
                        Boolean(activeService?.already_checked_in)
                      }
                      onClick={() => checkInMutation.mutate()}
                    >
                      {checkInMutation.isPending
                        ? 'Checking In...'
                        : 'Confirm Meal Check-In (-1 Credit)'}
                    </Button>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
