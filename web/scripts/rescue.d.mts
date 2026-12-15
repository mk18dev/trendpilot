export function usableHook(hook: unknown): boolean;

export function pickRow(
  rows: unknown,
  index: number
): { slot?: number; hook?: string; angle?: string; why?: string; title?: string };

export function missingSlots(
  wanted: Array<{ platform: string; format: string }>,
  rows: unknown
): number[];

export function mergeRow(
  rows: unknown,
  index: number,
  row: { hook?: string; angle?: string; why?: string; title?: string }
): Array<{ slot?: number; hook?: string; angle?: string; why?: string; title?: string }>;
