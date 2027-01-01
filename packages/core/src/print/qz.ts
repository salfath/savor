import qz from 'qz-tray';
import axios from 'axios';
import { call } from '../frappe/client';

let printingInitialized = false;

function unwrapMessage<T>(response: T | { message?: T }): T {
  if (response && typeof response === 'object' && 'message' in (response as object)) {
    return ((response as { message?: T }).message ?? response) as T;
  }
  return response as T;
}

async function loadQzCertificate(): Promise<string> {
  try {
    const response = await call.get('ury.ury.api.ury_print.qz_certificate');
    const cert = unwrapMessage<string | null>(response);
    if (typeof cert === 'string' && cert.trim()) {
      return cert;
    }
  } catch {
    // Fall back to the published certificate asset when the endpoint is empty.
  }

  const { data } = await axios.get('/assets/ury/files/cert.pem');
  return data;
}

function configureQzSecurity(): void {
  qz.security.setCertificatePromise((resolve: (data: string) => void, reject: (err?: string) => void) => {
    loadQzCertificate()
      .then((cert) => resolve(cert))
      .catch((err) => reject('Error fetching certificate: ' + String(err)));
  });

  qz.security.setSignatureAlgorithm('SHA512');
  qz.security.setSignaturePromise((toSign: string) => (resolve: (sig: string) => void, reject: (err?: string) => void) => {
    call
      .post('ury.ury.api.ury_print.signature_promise', { toSign })
      .then((response) => {
        const signature = unwrapMessage<string>(response);
        if (signature) {
          resolve(signature);
        } else {
          reject('No signature returned by the server');
        }
      })
      .catch((err) => reject(String(err)));
  });
}

export function initPrinting() {
  configureQzSecurity();
  printingInitialized = true;
}

function ensurePrintingInitialized(): void {
  if (!printingInitialized) {
    throw new Error(
      'QZ printing has not been initialized. Call initPrinting() before using printWithQz.'
    );
  }
}

export async function loadQzPrinter(host: string): Promise<void> {
  ensurePrintingInitialized();
  configureQzSecurity();
  if (!qz.websocket.isActive()) {
    await qz.websocket.connect({ host, usingSecure: false });
  }
}

export function disconnectQzPrinter(): void {
  if (qz.websocket.isActive()) qz.websocket.disconnect();
}

export async function printWithQz(host: string, htmlToPrint: string): Promise<void> {
  ensurePrintingInitialized();
  configureQzSecurity();

  const printing = async () => {
    const printer = await qz.printers.getDefault();
    const data = [{ type: 'html', format: 'plain', data: htmlToPrint }];
    const config = qz.configs.create(printer);
    await qz.print(config, data as any);
  };

  if (qz.websocket.isActive()) {
    await printing();
  } else {
    await loadQzPrinter(host);
    await printing();
  }
}
