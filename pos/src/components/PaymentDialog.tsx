import React, { useState, useEffect, useRef, useCallback } from 'react';
import { X, Percent, Coins } from 'lucide-react';
import { usePOSStore } from '../store/pos-store';
import { formatCurrency, call, parseFrappeError } from '@ury/core';
import { Button, Input, Dialog, DialogContent, showToast } from '@ury/ui';
import { DEFAULT_PAYMENT_MODE } from '../data/order-types';
import { t } from '../i18n';
import { isCashMode, isQrisMode, paymentLabel } from '../lib/payment-labels';
import {
  additionalDiscountPercent,
  discountAmountFromPercent,
} from '../lib/payment-discount';
import { applyPaymentState, isQrisTenderReady, paymentStateReady, type PaymentState } from '../lib/payment-qris';

interface BillPreview {
  net_total: number;
  discount_amount: number;
  service_amount: number;
  pbjt_amount: number;
  other_tax_amount: number;
  tax_amount?: number;
  tax_label?: string;
  grand_total: number;
  rounded_total: number;
  payable?: number;
  modified?: string;
}

interface QrisCharge {
  order_id: string;
  amount: number;
  status: string;
  qr_url?: string | null;
}


interface PaymentDialogProps {
  onClose: () => void;
  grandTotal: number;
  roundedTotal: number;
  invoice: string;
  customer: string;
  posProfile: string;
  table: string | null;
  tableLabel?: string | null;
  cashier: string;
  owner: string;
  fetchOrders: () => Promise<void>;
  clearSelectedOrder: () => void;
  discountPercentage?: number;
  discountAmount?: number;
}

const PaymentDialog: React.FC<PaymentDialogProps> = ({
  onClose,
  grandTotal,
  invoice,
  customer,
  posProfile,
  table,
  tableLabel,
  cashier,
  owner,
  fetchOrders,
  clearSelectedOrder,
  discountPercentage,
  discountAmount
}) => {
  const { paymentModes, fetchPaymentModes, posProfile: storePosProfile } = usePOSStore();
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Calculate effective percentage if only amount is provided (for invoice-level discounts)
  const effectivePercentage = discountPercentage 
    ? discountPercentage 
    : (discountAmount && grandTotal + discountAmount > 0 
        ? (discountAmount / (grandTotal + discountAmount)) * 100 
        : 0);
        
  const [discountValue, setDiscountValue] = useState<string>(effectivePercentage > 0 ? String(effectivePercentage) : '');
  const [appliedPercent, setAppliedPercent] = useState<number>(effectivePercentage);
  const [paymentInputs, setPaymentInputs] = useState<{ [mode: string]: string }>({});
  const [preview, setPreview] = useState<BillPreview | null>(null);
  const [paymentState, setPaymentState] = useState<PaymentState | null>(null);
  const [stateReady, setStateReady] = useState(false);
  const [qrisCharge, setQrisCharge] = useState<QrisCharge | null>(null);
  const [qrisStaticConfirmed, setQrisStaticConfirmed] = useState(false);
  const [qrisReference, setQrisReference] = useState('');
  const [qrisBusy, setQrisBusy] = useState(false);
  const requestSeq = useRef(0);

  const dynamicQris = Boolean(paymentState?.dynamic_enabled);
  const settledAmount = paymentState?.settled_amount || 0;
  const intentStatus = paymentState?.intent_status || null;

  useEffect(() => {
    fetchPaymentModes();
  }, [fetchPaymentModes]);

  // baseTotal represents the amount before any invoice-level discount (like pricing rule or manual discount)
  const baseTotal = grandTotal + (discountAmount || 0);
  const appliedDiscount = preview?.discount_amount ?? discountAmountFromPercent(appliedPercent, baseTotal);

  const loadAuthoritativeState = useCallback(async (silent = false) => {
    const seq = ++requestSeq.current;
    setStateReady(false);
    try {
      const [previewResponse, stateResponse] = await Promise.all([
        call.get<{ message: BillPreview }>('ury.ury.api.bill_charges.get_bill_preview', {
          invoice,
          additional_discount: additionalDiscountPercent(appliedPercent) ?? undefined,
        }),
        call.post<{ message: PaymentState }>('ury.ury.api.qris.refresh_payment_state', {
          invoice,
          additional_discount: additionalDiscountPercent(appliedPercent) ?? undefined,
        }),
      ]);
      const nextState = applyPaymentState(requestSeq.current, seq, stateResponse.message || null);
      if (!nextState) return;
      const previewMessage = previewResponse.message;
      const ready = paymentStateReady({
        state: nextState,
        previewModified: previewMessage?.modified,
        previewPayable: previewMessage?.payable ?? previewMessage?.rounded_total,
      });
      setPreview(previewMessage);
      setPaymentState(nextState);
      setStateReady(ready);
      if (!ready) {
        setError('Status pembayaran belum otoritatif. Muat ulang sebelum menutup tagihan.');
      } else if (!silent) {
        setError(null);
      }
      if (nextState.order_id && nextState.intent_status) {
        setQrisCharge({
          order_id: nextState.order_id,
          amount: nextState.intent_amount || 0,
          status: nextState.intent_status,
          qr_url: nextState.qr_url,
        });
      } else {
        setQrisCharge(null);
      }
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setPreview(null);
      setPaymentState(null);
      setQrisCharge(null);
      setStateReady(false);
      setError(parseFrappeError(err, 'Status pembayaran gagal dimuat. Muat ulang sebelum menutup tagihan.'));
    }
  }, [invoice, appliedPercent]);

  useEffect(() => {
    setPreview(null);
    setPaymentState(null);
    setQrisCharge(null);
    setQrisStaticConfirmed(false);
    setQrisReference('');
    setPaymentInputs({});
    void loadAuthoritativeState();
  }, [invoice, loadAuthoritativeState]);

  const handleApplyDiscount = () => {
    const value = parseFloat(discountValue);
    if (isNaN(value) || value <= 0) {
      setError(t('errors.invalid_discount'));
      return;
    }
    if (value > 100) {
      setError(t('errors.discount_exceeds_max'));
      return;
    }
    setAppliedPercent(value);
    setError(null);
  };

  // Order summary logic
  const subtotal = baseTotal;
  const totalDiscount = appliedDiscount;
  const discountedTotal = Math.max(0, subtotal - totalDiscount);
  // Server preview is the source of truth once service and PBJT are applied.
  const finalTotal = paymentState?.payable
    ?? preview?.rounded_total
    ?? (appliedPercent > 0 ? Math.ceil(discountedTotal) : Math.round(discountedTotal));

  // Calculate split payment total
  const payments = paymentModes
    .map((mode) => {
      const amount = parseFloat(paymentInputs[mode] || '');
      return amount > 0 ? { mode_of_payment: mode, amount } : null;
    })
    .filter((payment): payment is { mode_of_payment: string; amount: number } => payment !== null);
  const paymentsTotal = payments.reduce((sum, payment) => sum + payment.amount, 0);
  const shortfall = finalTotal - paymentsTotal;
  const isShort = shortfall > 0.005;
  const qrisAmount = payments
    .filter((payment) => isQrisMode(payment.mode_of_payment))
    .reduce((sum, payment) => sum + payment.amount, 0);
  const cashAmount = payments
    .filter((payment) => isCashMode(payment.mode_of_payment))
    .reduce((sum, payment) => sum + payment.amount, 0);
  const qrisReady = isQrisTenderReady({
    qrisAmount,
    dynamicEnabled: dynamicQris,
    staticConfirmed: qrisStaticConfirmed,
    charge: qrisCharge,
    settledAmount,
    intentStatus,
    stateReady,
    openLedger: paymentState?.open_ledger,
    lookupOk: paymentState?.lookup_ok !== false,
  });
  const invalidChange = paymentsTotal - finalTotal > 0.005 && cashAmount <= 0;

  const finalAdjustment = finalTotal - discountedTotal;
  const roundedFinalAdjustment = Math.round(finalAdjustment * 100) / 100;
  const showFinalAdjustment = Math.abs(roundedFinalAdjustment) > 0.001;

  useEffect(()=>{
    const defaultPaymentModePresent=paymentModes.find((mode)=>mode===DEFAULT_PAYMENT_MODE)
    //only one payment mode should be present, then autofill the final amount, if not do not fill
    const otherPaymentModesNotEntered=Object.keys(paymentInputs).length<=1;
    if(finalTotal && paymentModes && DEFAULT_PAYMENT_MODE && defaultPaymentModePresent && otherPaymentModesNotEntered){
      //check if default payment mode is present in paymentModes
      setPaymentInputs((prev)=>({ 
        ...prev,
        [DEFAULT_PAYMENT_MODE]:String(finalTotal) 
      }))
    }
  },[finalTotal,paymentModes]);

  useEffect(() => {
    if (!qrisCharge || !dynamicQris) return;
    const timer = window.setInterval(() => {
      void loadAuthoritativeState(true);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [qrisCharge, dynamicQris, loadAuthoritativeState]);

  const handleCreateQris = async () => {
    if (qrisAmount <= 0) return;
    setQrisBusy(true);
    setError(null);
    try {
      const response = await call.post<{ message: QrisCharge }>('ury.ury.api.qris.create_qris_charge', {
        invoice,
        amount: qrisAmount,
        additional_discount: additionalDiscountPercent(appliedPercent) ?? undefined,
        expected_modified: paymentState?.modified,
      });
      setQrisCharge(response.message);
      await loadAuthoritativeState();
    } catch (err) {
      setError(parseFrappeError(err, 'QRIS dinamis gagal dibuat.'));
    } finally {
      setQrisBusy(false);
    }
  };

  // Helper to calculate remaining balance
  const getRemainingBalance = (currentId: string) => {
    const totalEntered = Object.entries(paymentInputs)
      .filter(([id]) => id !== currentId)
      .reduce((sum, [, val]) => sum + (parseFloat(val) || 0), 0);
    return Math.max(0, finalTotal - totalEntered);
  };

  // Handler for input focus to auto-fill remaining balance
  const handlePaymentInputFocus = (id: string) => {
    setPaymentInputs(inputs => {
      // Only auto-fill if the field is empty or zero
      if (!inputs[id] || parseFloat(inputs[id]) === 0) {
        const remaining = getRemainingBalance(id);
        return { ...inputs, [id]: remaining > 0 ? String(remaining) : '' };
      }
      return inputs;
    });
  };

  const handlePayment = async () => {
    setIsProcessing(true);
    setError(null);
    try {
      await call.post('ury.ury.doctype.ury_order.ury_order.make_invoice', {
        additionalDiscount: additionalDiscountPercent(appliedPercent),
        cashier,
        customer,
        invoice,
        owner,
        payments,
        pos_profile: posProfile,
        table,
        qris_static_confirmed: qrisStaticConfirmed ? 1 : 0,
        qris_reference: qrisReference || null,
        expected_modified: paymentState?.modified,
      });
      showToast.success(t('payment.success', { amount: formatCurrency(paymentsTotal) }));
      onClose();
      clearSelectedOrder();
      await fetchOrders();
    } catch (err) {
      console.error('Payment failed:', err);
      // parseFrappeError extracts human-readable message from _server_messages (e.g. stock validation error)
      setError(parseFrappeError(err, t('errors.payment_failed')));
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <Dialog open={true} onOpenChange={onClose}>
      <DialogContent variant="xlarge" className="bg-white w-full max-w-4xl max-h-dialog-max-h flex flex-col md:flex-row p-0" showCloseButton={false}>
        {/* Left Column - Discount and Payment Mode */}
        <div className="md:w-1/2 p-6 border-b md:border-b-0 md:border-r border-gray-200 overflow-y-auto">
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-2xl font-bold text-gray-900">{t('payment.title')}</h2>
            <Button
              onClick={onClose}
              variant="ghost"
              size="icon"
              className="p-2"
            >
              <X className="w-5 h-5" />
            </Button>
          </div>

          {/* Discount Section (conditional) */}
          {storePosProfile?.enable_discount === 1 && (
            <div className="space-y-4 mb-6">
              <h3 className="text-lg font-semibold flex items-center gap-2">
                <Percent className="w-5 h-5" />
                {t('payment.apply_discount')}
              </h3>
              <div className="flex gap-2">
                <Input
                  type="number"
                  value={discountValue}
                  onChange={(e) => setDiscountValue(e.target.value)}
                  placeholder={t('payment.discount_placeholder')}
                  size="sm"
                  className="flex-1"
                />
                <Button
                  onClick={handleApplyDiscount}
                  variant="default"
                  size="sm"
                >
                  {t('common.apply')}
                </Button>
              </div>
            </div>
          )}

          {/* Payment Methods Section - Split Payment */}
          <div className="space-y-4 mb-6">
            <h3 className="text-lg font-semibold">{t('payment.payment_methods')}</h3>
            <div className="grid grid-cols-1 gap-3">
              {paymentModes.map((mode) => {
                const id = mode;
                return (
                  <div key={id} className="flex items-center gap-3">
                    <span className="w-24 font-medium">{paymentLabel(mode)}</span>
                    <Input
                      type="number"
                      min="0"
                      step="0.01"
                      value={paymentInputs[id] || ''}
                      onChange={e => setPaymentInputs(inputs => ({ ...inputs, [id]: e.target.value }))}
                      onFocus={() => handlePaymentInputFocus(id)}
                      placeholder={t('payment.amount_placeholder')}
                      className="flex-1"
                      size="sm"
                      disabled={isProcessing}
                    />
                  </div>
                );
              })}
            </div>
            <div className="flex justify-between mt-2 text-sm">
              <span className="font-medium">{t('payment.total_entered')}</span>
              <span className={`${isShort ? 'text-amber-700' : 'text-green-600'} font-semibold flex items-center gap-1`}>
                {formatCurrency(paymentsTotal)} / {formatCurrency(finalTotal)}
                {paymentsTotal > finalTotal && (
                  <span className="text-yellow-700 font-semibold">
                    <Coins className="inline w-4 h-4 ml-1 text-yellow-500" />
                    <span className="text-yellow-500 font-bold ml-1">{formatCurrency(paymentsTotal - finalTotal)}</span>
                  </span>
                )}
              </span>
            </div>
            {isShort && (
              <p role="status" className="text-amber-700 text-sm font-medium">
                {t('payment.short_by', { amount: formatCurrency(shortfall) })}
              </p>
            )}
            {paymentsTotal > finalTotal && cashAmount > 0 && (
              <p className="text-yellow-700 text-sm font-medium">
                {t('payment.change_due', { amount: formatCurrency(paymentsTotal - finalTotal) })}
              </p>
            )}
            {invalidChange && (
              <p role="status" className="text-amber-700 text-sm font-medium">
                Kembalian hanya berlaku untuk tunai. Samakan QRIS atau kartu dengan sisa tagihan.
              </p>
            )}
            {dynamicQris && (intentStatus === 'Pending' || intentStatus === 'Settlement' || settledAmount > 0) && qrisAmount <= 0 && (
              <p role="status" className="text-amber-700 text-sm font-medium">
                Masih ada dana atau intent QRIS. Jangan ganti metode sebelum dibatalkan atau direkonsiliasi.
              </p>
            )}
            {dynamicQris && qrisCharge && qrisAmount > 0 && Math.abs(qrisCharge.amount - qrisAmount) > 0.5 && (
              <p role="status" className="text-amber-700 text-sm font-medium">
                Nominal QRIS tidak sesuai tagihan terbaru. Buat ulang QRIS setelah menyesuaikan pembayaran.
              </p>
            )}
            {qrisAmount > 0 && (
              <div className="rounded-lg border border-gray-200 p-3 space-y-3">
                <p className="text-sm font-medium text-gray-900">QRIS {formatCurrency(qrisAmount)}</p>
                {dynamicQris ? (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={handleCreateQris}
                      disabled={qrisBusy || isProcessing}
                    >
                      {qrisBusy ? 'Membuat QRIS…' : 'Tampilkan QRIS dinamis'}
                    </Button>
                    {qrisCharge?.qr_url && (
                      <img
                        src={qrisCharge.qr_url}
                        alt="Kode QRIS"
                        className="mx-auto h-48 w-48 rounded-md border border-gray-200 bg-white p-2"
                      />
                    )}
                    <p className="text-sm text-gray-600">
                      {qrisCharge?.status === 'Settlement'
                        ? 'QRIS sudah lunas.'
                        : 'Menunggu tamu membayar. Tagihan ditutup setelah settlement.'}
                    </p>
                  </>
                ) : (
                  <>
                    <label className="flex items-start gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        className="mt-1"
                        checked={qrisStaticConfirmed}
                        onChange={(e) => setQrisStaticConfirmed(e.target.checked)}
                      />
                      QRIS statis sudah diterima di rekening resto.
                    </label>
                    <Input
                      value={qrisReference}
                      onChange={(e) => setQrisReference(e.target.value)}
                      placeholder="Referensi QRIS, jika ada"
                      size="sm"
                    />
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right Column - Order Summary and Pay Button */}
        <div className="md:w-1/2 p-6 overflow-y-auto">
          {/* Error Message */}
          {error && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg">
              <p className="text-red-700 text-sm">{error}</p>
            </div>
          )}

          {/* Order Summary */}
          <div className="space-y-3 mb-6">
            <h3 className="text-lg font-semibold">{t('payment.order_summary')}</h3>
            {tableLabel && (
              <div className="flex justify-between text-sm">
                <span className="text-gray-600">{t('tables.table_name')}</span>
                <span className="font-medium">{tableLabel}</span>
              </div>
            )}
            <div className="space-y-2 text-sm">
              {/* Subtotal (Grand Total) */}
              <div className="flex justify-between">
                <span className="text-gray-600">{t('payment.subtotal')}</span>
                <span>{formatCurrency(subtotal)}</span>
              </div>
              {/* Discount */}
              {(preview?.discount_amount || appliedDiscount) > 0 && (
                <div className="flex justify-between text-green-600">
                  <span>{t('payment.discount')}</span>
                  <span>-{formatCurrency(preview?.discount_amount || appliedDiscount)}</span>
                </div>
              )}
              {(preview?.service_amount || 0) > 0 && (
                <div className="flex justify-between">
                  <span className="text-gray-600">Service</span>
                  <span>{formatCurrency(preview?.service_amount || 0)}</span>
                </div>
              )}
              {(preview?.tax_amount || preview?.pbjt_amount || preview?.other_tax_amount || 0) > 0 && (
                <div className="flex justify-between">
                  <span className="text-gray-600">
                    {preview?.tax_label || ((preview?.pbjt_amount || 0) > 0 ? 'PBJT' : 'Pajak')}
                  </span>
                  <span>
                    {formatCurrency(
                      preview?.tax_amount || (preview?.pbjt_amount || 0) + (preview?.other_tax_amount || 0),
                    )}
                  </span>
                </div>
              )}
              {/* Adjustment (if any) */}
              {showFinalAdjustment && !preview && (
                <div className="flex justify-between text-primary">
                  <span>{t('payment.adjustment')}</span>
                  <span>{roundedFinalAdjustment > 0 ? '+' : ''}{formatCurrency(roundedFinalAdjustment)}</span>
                </div>
              )}
              {/* Final Total (Rounded) */}
              <div className="border-t pt-2">
                <div className="flex justify-between font-semibold text-lg">
                  <span>{t('payment.total')}</span>
                  <span>{formatCurrency(finalTotal)}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Payment Button */}
          <Button
            onClick={handlePayment}
            disabled={isProcessing || !stateReady || payments.length === 0 || isShort || !qrisReady || invalidChange}
            variant={isProcessing || !stateReady || payments.length === 0 || isShort || !qrisReady || invalidChange ? "secondary" : "default"}
            className="w-full"
          >
            {isProcessing ? t('payment.processing') : t('payment.pay_button', { amount: formatCurrency(paymentsTotal > 0 ? paymentsTotal : finalTotal) })}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default PaymentDialog; 