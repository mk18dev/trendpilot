export function rewriteTargets(
  slots: Array<[string, string]>,
  existing: Array<{ id?: number; platform?: string; format?: string; hook?: string; source?: string }>,
  poolSize: number
): Array<{ platform: string; format: string; previousId: number | null }>;

export function dropLeftoverEngine(
  digest: { ideas?: Array<{ topic_key?: string; source?: string }> },
  floor?: number
): number;
