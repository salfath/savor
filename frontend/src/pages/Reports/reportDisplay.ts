const WEEKDAYS_ID: Record<string, string> = {
  Sunday: 'Minggu',
  Monday: 'Senin',
  Tuesday: 'Selasa',
  Wednesday: 'Rabu',
  Thursday: 'Kamis',
  Friday: 'Jumat',
  Saturday: 'Sabtu',
};

const MONTHS_ID: Record<string, string> = {
  January: 'Januari',
  February: 'Februari',
  March: 'Maret',
  April: 'April',
  May: 'Mei',
  June: 'Juni',
  July: 'Juli',
  August: 'Agustus',
  September: 'September',
  October: 'Oktober',
  November: 'November',
  December: 'Desember',
};

export const REPORT_EMPTY_MESSAGE = 'Belum ada data pada rentang ini.';
export const REPORT_LOAD_ERROR = 'Data laporan gagal dimuat.';

export function formatWeekdayId(day: string): string {
  return WEEKDAYS_ID[day] ?? day;
}

export function formatMonthYearId(value: string): string {
  return value.replace(
    /\b(January|February|March|April|May|June|July|August|September|October|November|December)\b/g,
    (month) => MONTHS_ID[month] ?? month,
  );
}

const ORDER_TYPES_ID: Record<string, string> = {
  'Dine In': 'Makan di tempat',
  'Take Away': 'Bawa pulang',
  Takeaway: 'Bawa pulang',
  Delivery: 'Antar',
  'Phone In': 'Pesan telepon',
  Aggregator: 'Aplikasi pesan-antar',
};

const PAYMENT_MODES_ID: Record<string, string> = {
  Cash: 'Tunai',
  QRIS: 'QRIS',
  Kartu: 'Kartu',
  'Credit Card': 'Kartu kredit',
  'Debit Card': 'Kartu debit',
  Card: 'Kartu',
  'Bank Transfer': 'Transfer bank',
  'Wire Transfer': 'Transfer bank',
  Cheque: 'Cek',
  Check: 'Cek',
};

export function formatOrderTypeId(value: string): string {
  return ORDER_TYPES_ID[value] ?? value;
}

export function formatPaymentModeId(value: string | null | undefined): string {
  if (!value) return '—';
  return PAYMENT_MODES_ID[value] ?? value;
}

function formatHourClockId(hourText: string, period: string): string {
  let hour = Number(hourText) % 12;
  if (period.toUpperCase() === 'PM') hour += 12;
  return `${String(hour).padStart(2, '0')}.00`;
}

export function formatHourLabelId(value: string): string {
  return value.replace(/\b(\d{1,2})\s*(AM|PM)\b/gi, (_match, hourText: string, period: string) =>
    formatHourClockId(hourText, period),
  );
}
