import { useEffect, useState } from 'react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

let deferredInstallPrompt: BeforeInstallPromptEvent | null = null;
const listeners = new Set<() => void>();

export function initPwaSupport(): void {
  if (typeof window === 'undefined') return;

  window.addEventListener('beforeinstallprompt', (e: Event) => {
    e.preventDefault();
    deferredInstallPrompt = e as BeforeInstallPromptEvent;
    listeners.forEach((fn) => fn());
  });

  window.addEventListener('appinstalled', () => {
    deferredInstallPrompt = null;
    listeners.forEach((fn) => fn());
  });

  if (
    'serviceWorker' in navigator &&
    import.meta.env.MODE !== 'test' &&
    window.location.protocol !== 'file:'
  ) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js').catch(() => {
        // Ignore service worker registration failures in restricted local contexts
      });
    });
  }
}

export function usePwaInstall() {
  const [canInstall, setCanInstall] = useState<boolean>(Boolean(deferredInstallPrompt));
  const [isStandalone, setIsStandalone] = useState<boolean>(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(display-mode: standalone)').matches;
  });

  useEffect(() => {
    const sync = () => {
      setCanInstall(Boolean(deferredInstallPrompt));
      if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
        setIsStandalone(window.matchMedia('(display-mode: standalone)').matches);
      }
    };
    listeners.add(sync);
    return () => {
      listeners.delete(sync);
    };
  }, []);

  const promptInstall = async (): Promise<'accepted' | 'dismissed' | 'unavailable'> => {
    if (!deferredInstallPrompt) return 'unavailable';
    await deferredInstallPrompt.prompt();
    const { outcome } = await deferredInstallPrompt.userChoice;
    if (outcome === 'accepted') {
      deferredInstallPrompt = null;
      listeners.forEach((fn) => fn());
    }
    return outcome;
  };

  return { canInstall, isStandalone, promptInstall };
}
