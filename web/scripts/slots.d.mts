export function rewriteTargets(
  slots: Array<[string, string]>,
  existing: Array<{ id?: number; platform?: string; format?: string; hook?: string; source?: string }>,
  poolSize: number
): Array<{ platform: string; format: string; previousId: number | null }>;

export function dropLeftoverEngine(
  digest: { ideas?: Array<{ topic_key?: string; source?: string }> },
  floor?: number
): number;

export function dropInvalidCards<T extends { topic_key?: string }>(
  digest: { topics?: Array<{ key?: string; fa?: string; label?: string }>; ideas?: T[] },
  isValid: (idea: T, topic?: { key?: string; fa?: string; label?: string }) => boolean,
  floor?: number
): number;
