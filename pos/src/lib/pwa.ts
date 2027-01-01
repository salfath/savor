export const POS_SW_PATH = '/pos/sw.js';
export const POS_SW_SCOPE = '/pos/';

export function applySurfaceManifest() {
  if (typeof document === 'undefined') {
    return;
  }
  const link = document.querySelector('link[rel="manifest"]');
  if (!link) {
    return;
  }
  if (window.location.pathname.includes('/order')) {
    link.setAttribute('href', '/assets/ury/savor/captain.webmanifest');
  }
}

export function registerPosServiceWorker() {
  if (typeof window === 'undefined' || !('serviceWorker' in navigator)) {
    return;
  }

  window.addEventListener('load', () => {
    navigator.serviceWorker.register(POS_SW_PATH, { scope: POS_SW_SCOPE }).catch(() => {
      // Installability is optional; the cashier and captain screens still work online.
    });
  });
}
