import { useEffect, useRef, useState } from 'react'
import { extractOrderToken } from '../lib/qr'

type BarcodeDetectorLike = {
  detect: (source: HTMLVideoElement) => Promise<Array<{ rawValue: string }>>
}

function getBarcodeDetector(): (new (options: { formats: string[] }) => BarcodeDetectorLike) | undefined {
  return (window as Window & { BarcodeDetector?: new (options: { formats: string[] }) => BarcodeDetectorLike }).BarcodeDetector
}

export default function ScanQrPanel() {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const [manual, setManual] = useState('')
  const [scanError, setScanError] = useState<string | null>(null)

  useEffect(() => {
    let stream: MediaStream | null = null
    let timer = 0
    let cancelled = false

    async function start() {
      const Detector = getBarcodeDetector()
      if (!navigator.mediaDevices?.getUserMedia || !Detector) {
        setScanError('Kamera pemindai tidak tersedia di peramban ini. Tempel tautan QR meja.')
        return
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        if (!videoRef.current || cancelled) return
        videoRef.current.srcObject = stream
        await videoRef.current.play()
        const detector = new Detector({ formats: ['qr_code'] })
        const tick = async () => {
          if (cancelled || !videoRef.current) return
          try {
            const codes = await detector.detect(videoRef.current)
            const token = codes[0] ? extractOrderToken(codes[0].rawValue, window.location.origin) : null
            if (token) {
              window.location.href = `/order?t=${encodeURIComponent(token)}`
              return
            }
          } catch {
            // Keep scanning until a readable code appears.
          }
          timer = window.setTimeout(tick, 400)
        }
        tick()
      } catch {
        setScanError('Kamera tidak bisa dibuka. Tempel tautan QR meja.')
      }
    }

    start()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
      stream?.getTracks().forEach((track) => track.stop())
    }
  }, [])

  function openManual() {
    const token = extractOrderToken(manual, window.location.origin)
    if (!token) {
      setScanError('Tautan atau kode QR tidak dikenali.')
      return
    }
    window.location.href = `/order?t=${encodeURIComponent(token)}`
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 bg-background p-6">
      <div className="rounded-3xl border border-border bg-card p-6 shadow-sm">
        <img src="/assets/ury/savor/logo.svg" alt="Savor" className="mb-5 h-9 w-auto" />
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-primary">Pesan dari meja</p>
        <h1 className="mt-1 text-2xl font-semibold">Pindai QR meja</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Arahkan kamera ke kode QR di meja, atau tempel tautan pesanan.
        </p>
        <video ref={videoRef} className="mt-5 aspect-square w-full rounded-2xl bg-[#1c1410] object-cover" muted playsInline />
        {scanError && <p className="mt-3 text-sm text-destructive">{scanError}</p>}
        <div className="mt-4 flex gap-2">
          <input
            value={manual}
            onChange={(event) => setManual(event.target.value)}
            placeholder="Tempel tautan QR"
            className="flex-1 rounded-full border border-border bg-background px-4 py-2.5 text-sm"
          />
          <button onClick={openManual} className="rounded-full bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground">
            Buka
          </button>
        </div>
      </div>
    </div>
  )
}
