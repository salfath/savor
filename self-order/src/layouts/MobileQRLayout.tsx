import { formatCurrency } from '@ury/core'
import { useOrderingSession } from '../hooks/useOrderingSession'
import type { OrderingContext } from '../lib/api'
import ScanQrPanel from '../components/ScanQrPanel'
import GuestBrandHeader from '../components/GuestBrandHeader'

interface LayoutProps {
  initialContext?: OrderingContext
}

function MobileQRLayout({ initialContext }: LayoutProps) {
  const {
    context,
    menu,
    order,
    cart,
    loading,
    submitting,
    error,
    billRequested,
    paymentRequest,
    payingOnline,
    addToCart,
    decrementCart,
    submitCart,
    handleRequestBill,
    payOnline,
    resetSession,
    cartItems,
    cartCount,
    cartTotal,
  } = useOrderingSession(initialContext)

  function handleStartOver() {
    if (window.confirm('Mulai ulang? Keranjang Anda akan dikosongkan.')) {
      resetSession()
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-muted-foreground">
        Memuat menu…
      </div>
    )
  }

  if (error && !context) {
    if (error.includes('kode meja') || error.includes('Pindai')) {
      return <ScanQrPanel />
    }
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-center text-destructive">
        {error}
      </div>
    )
  }

  // `source` (not the absence of a table) is the authoritative signal for
  // pickup mode — set server-side by _verify_qr_token/_resolve_device, never
  // guessed from context.table being falsy.
  const isPickup = context?.source === 'QR Pickup'

  return (
    <div className="min-h-screen bg-background pb-28">
      <GuestBrandHeader
        title={isPickup ? 'Ambil sendiri' : context?.table ? `Meja ${context.table}` : 'Pesanan'}
        kicker={isPickup ? 'Ambil sendiri' : 'Pesan dari meja'}
        action={
          <button
            onClick={handleStartOver}
            className="rounded-full border border-border bg-background px-3 py-1.5 text-xs font-medium text-muted-foreground"
          >
            Mulai ulang
          </button>
        }
      />

      {error && (
        <div className="mx-4 mt-3 rounded-md bg-destructive/10 p-3 text-sm text-destructive">{error}</div>
      )}

      {order && order.items.length > 0 && (
        <section className="mx-4 mt-4 rounded-2xl border border-border bg-card p-4 shadow-sm">
          <h2 className="mb-2 text-sm font-medium text-muted-foreground">Pesanan Anda</h2>
          {isPickup && order.pickup_code && (
            <p className="mb-2 rounded-md bg-muted p-2 text-center text-sm font-semibold">
              Kode ambil sendiri: {order.pickup_code}
            </p>
          )}
          {order.billed && (
            <p className="mb-2 rounded-md bg-muted p-2 text-sm">Tagihan sudah dicetak. Silakan bayar di kasir.</p>
          )}
          <ul className="space-y-1 text-sm">
            {order.items.map((row, idx) => (
              <li key={`${row.item_code}-${idx}`} className="flex justify-between gap-3">
                <span>
                  {row.item_name} × {row.qty}
                  {row.kitchen_status_label && (
                    <span className="mt-0.5 block text-xs text-muted-foreground">{row.kitchen_status_label}</span>
                  )}
                </span>
                <span>{formatCurrency(row.amount)}</span>
              </li>
            ))}
          </ul>
          <div className="mt-2 flex justify-between border-t pt-2 text-sm font-semibold">
            <span>Total</span>
            <span>{order.grand_total}</span>
          </div>
          {context?.capabilities.customer_payment_enabled && !order.billed && (
            <button
              className="mt-3 w-full rounded-md bg-primary py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
              disabled={payingOnline}
              onClick={payOnline}
            >
              {payingOnline ? 'Memulai pembayaran…' : 'Bayar daring'}
            </button>
          )}
          {paymentRequest && !paymentRequest.payment_url && (
            <p className="mt-2 text-xs text-muted-foreground">
              Permintaan pembayaran dibuat ({paymentRequest.amount} {paymentRequest.currency}) — staf
              akan membantu pembayaran.
            </p>
          )}
          {!isPickup && context?.capabilities.request_bill_enabled && !order.billed && (
            <button
              className="mt-3 w-full rounded-md border py-2 text-sm font-medium disabled:opacity-50"
              disabled={billRequested}
              onClick={handleRequestBill}
            >
              {billRequested ? 'Tagihan diminta — staf sudah diberi tahu' : 'Minta tagihan'}
            </button>
          )}
        </section>
      )}

      <section className="mx-4 mt-4 grid grid-cols-2 gap-3">
        {menu.map((item) => (
          <button
            key={item.item}
            onClick={() => addToCart(item)}
            className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card text-left shadow-sm transition active:scale-[0.98]"
          >
            {context?.capabilities.show_item_images && item.item_image && (
              <img src={item.item_image} alt={item.item_name} className="h-24 w-full object-cover" />
            )}
            <div className="p-2">
              <div className="text-sm font-medium">{item.item_name}</div>
              <div className="text-sm text-muted-foreground tabular-nums">{formatCurrency(item.rate)}</div>
              {cart[item.item] && (
                <div className="mt-1 text-xs font-semibold text-primary">Di keranjang: {cart[item.item].qty}</div>
              )}
            </div>
          </button>
        ))}
      </section>

      {cartCount > 0 && (
        <div className="fixed inset-x-0 bottom-0 border-t border-border bg-card p-4 shadow-[0_-12px_32px_rgba(28,20,16,0.08)]">
          <ul className="mb-2 max-h-32 space-y-1 overflow-y-auto text-sm">
            {cartItems.map((entry) => (
              <li key={entry.item.item} className="flex items-center justify-between">
                <span>{entry.item.item_name}</span>
                <span className="flex items-center gap-2">
                  <button
                    onClick={() => decrementCart(entry.item.item)}
                    className="h-6 w-6 rounded-full border text-xs leading-none"
                    aria-label={`Kurangi satu ${entry.item.item_name}`}
                  >
                    −
                  </button>
                  {entry.qty}
                  <button
                    onClick={() => addToCart(entry.item)}
                    className="h-6 w-6 rounded-full border text-xs leading-none"
                    aria-label={`Tambah satu ${entry.item.item_name}`}
                  >
                    +
                  </button>
                </span>
              </li>
            ))}
          </ul>
          <div className="mb-2 flex items-center justify-between text-sm font-semibold">
            <span>{cartCount} menu</span>
            <span className="tabular-nums">{formatCurrency(cartTotal)}</span>
          </div>
          <button
            onClick={submitCart}
            disabled={submitting}
            className="w-full rounded-full bg-primary py-3 font-medium text-primary-foreground disabled:opacity-50"
          >
            {submitting ? 'Mengirim pesanan…' : 'Kirim pesanan'}
          </button>
        </div>
      )}
    </div>
  )
}

export default MobileQRLayout
