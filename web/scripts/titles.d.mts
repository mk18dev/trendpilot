export const PLACEHOLDER_TITLE: RegExp;

export function usableTitle(title: unknown, evidence?: Array<string | undefined | null>): boolean;

export function needsName(topic: { fa?: string } | undefined): boolean;

export function applyTopicName(
  digest: {
    topics?: Array<{ key?: string; fa?: string }>;
    ideas?: Array<{ topic_key?: string; topic_fa?: string }>;
  },
  key: string,
  title: string
): boolean;

export function cardTitle(
  idea: { title?: string; topic_fa?: string; topic?: string } | undefined,
  topic: { fa?: string; label?: string } | undefined
): string;

export function backfillTitles(digest: {
  topics?: Array<{ key?: string; fa?: string; label?: string }>;
  ideas?: Array<{ topic_key?: string; topic_fa?: string; title?: string }>;
}): number;
