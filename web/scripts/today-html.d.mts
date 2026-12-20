export function cardHeading(
  idea: { title?: string; hook?: string } | undefined,
  topic: { fa?: string; label?: string } | undefined
): { heading: string; hook: string };

export function renderToday(digest: {
  topics?: Array<{ key?: string; fa?: string; label?: string; platforms?: string[]; post_count?: number }>;
  ideas?: Array<{
    topic_key?: string;
    topic_fa?: string;
    title?: string;
    hook?: string;
    source_quote?: string;
    source_url?: string;
    source_platform?: string;
  }>;
  date?: string;
  date_label?: string;
  stats?: { citations?: { with_quote?: number } };
}): string | null;
