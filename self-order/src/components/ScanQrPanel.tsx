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
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-xl font-semibold">Pindai QR meja</h1>
      <p className="text-sm text-muted-foreground">
        Arahkan kamera ke kode QR di meja, atau tempel tautan pesanan.
      </p>
      <video ref={videoRef} className="aspect-square w-full rounded-lg bg-black object-cover" muted playsInline />
      {scanError && <p className="text-sm text-destructive">{scanError}</p>}
      <div className="flex gap-2">
        <input
          value={manual}
          onChange={(event) => setManual(event.target.value)}
          placeholder="Tempel tautan QR"
          className="flex-1 rounded-md border px-3 py-2 text-sm"
        />
        <button onClick={openManual} className="rounded-md bg-primary px-3 py-2 text-sm text-primary-foreground">
          Buka
        </button>
      </div>
    </div>
  )
}
