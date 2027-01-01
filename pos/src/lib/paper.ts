export type PaperWidth = '58' | '80';
export type PrintFontSize = 'small' | 'normal';

export interface PaperSetting {
  paperWidth: PaperWidth;
  fontSize: PrintFontSize;
  tableWidth: number;
  totalLine: number;
}

export const PAPER_DEFAULTS: Record<PaperWidth, Pick<PaperSetting, 'tableWidth' | 'totalLine'>> = {
  '58': { tableWidth: 20, totalLine: 32 },
  '80': { tableWidth: 32, totalLine: 48 },
};

const STORAGE_KEY = 'savor.print.paper';

export function resolvePaperSetting(input?: Partial<PaperSetting> | null): PaperSetting {
  const paperWidth: PaperWidth = input?.paperWidth === '80' ? '80' : '58';
  const defaults = PAPER_DEFAULTS[paperWidth];
  const tableWidth = Number(input?.tableWidth);
  const totalLine = Number(input?.totalLine);
  return {
    paperWidth,
    fontSize: input?.fontSize === 'normal' ? 'normal' : 'small',
    tableWidth: tableWidth > 0 ? tableWidth : defaults.tableWidth,
    totalLine: totalLine > 0 ? totalLine : defaults.totalLine,
  };
}

export function paperSettingForWidth(paperWidth: PaperWidth, fontSize: PrintFontSize = 'small'): PaperSetting {
  return resolvePaperSetting({ paperWidth, fontSize, ...PAPER_DEFAULTS[paperWidth] });
}

export function loadLocalPaperSetting(): PaperSetting | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    return resolvePaperSetting(JSON.parse(raw) as Partial<PaperSetting>);
  } catch {
    return null;
  }
}

export function saveLocalPaperSetting(setting: PaperSetting): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(resolvePaperSetting(setting)));
}

export function paperSettingFromProfile(profile?: {
  paperWidth?: string | null;
  printFontSize?: string | null;
  printTableWidth?: number | null;
  printTotalLine?: number | null;
} | null): PaperSetting {
  return (
    loadLocalPaperSetting() ||
    resolvePaperSetting({
      paperWidth: profile?.paperWidth === '80' ? '80' : '58',
      fontSize: profile?.printFontSize === 'normal' ? 'normal' : 'small',
      tableWidth: profile?.printTableWidth ?? undefined,
      totalLine: profile?.printTotalLine ?? undefined,
    })
  );
}
