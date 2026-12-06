"""Topic clustering: greedy, overlap-scored, no transitive chaining.

Why not embeddings: a local embedding model is 100-500 MB, needs a download and
turns a zero-dependency deployment into a GPU question. Shared rare terms plus
a time window is weaker but explainable: every cluster can list exactly which
words joined it, which is what an editor needs in order to trust the digest.

Why not union-find: single-link chaining collapses a news corpus into one giant
cluster (A-B share "chips", B-C share "china", ...). Here a pair may only start
or join a cluster when it shares at least two rare terms, clusters never merge
with each other, and size is capped. Result: several tight topics instead of one
blob.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .topics import document_frequency, tokenize


@dataclass
class Cluster:
    items: list[dict[str, Any]] = field(default_factory=list)
    terms: Counter = field(default_factory=Counter)

    @property
    def cardinality(self) -> int:
        return len(self.items)

    def label(self) -> str:
        return ", ".join(term for term, _ in self.terms.most_common(3))


def build_clusters(
    items: list[dict[str, Any]],
    *,
    now: int,
    window_hours: int = 96,
    max_df_ratio: float = 0.04,
    max_term_items: int = 6,
    min_terms_shared: int | None = None,
    min_pair_overlap: float = 0.18,
    max_cluster_size: int = 12,
) -> list[Cluster]:
    """Group recent items that share at least two rare terms.

    A pair also has to be *about* the same thing: two long forum posts can share
    two leftover filler words and nothing else. ``min_pair_overlap`` rejects that
    case by requiring the shared words to be a real fraction of the shorter post.
    """
    cutoff = now - window_hours * 3600
    recent = [item for item in items if int(item.get("created_at") or 0) >= cutoff]
    if not recent:
        return []
    # The same post can arrive through two subreddits (crosspost) or two feeds.
    # Counting it twice would fake both velocity and corroboration.
    seen_ids: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for item in recent:
        key = f"{item.get('platform')}:{item.get('external_id') or ''}"
        if item.get("external_id") and key in seen_ids:
            continue
        if item.get("external_id"):
            seen_ids.add(key)
        deduped.append(item)
    recent = deduped
    if min_terms_shared is None:
        # Two shared words were already the rule on real feeds; the one-word
        # exception for tiny corpora was the hole that merged unrelated posts.
        min_terms_shared = 2

    token_sets = [set(tokenize(item.get("text", ""))) for item in recent]
    sizes = [len(tokens) for tokens in token_sets]

    # Rewrites and syndicated copies: the same post under two ids, or one press
    # release reprinted by five outlets. Two items that are 80% the same words
    # are one story, so only the first one counts. Very short texts are skipped:
    # with four words, equality says nothing about being the same story.
    unique_items: list[dict[str, Any]] = []
    unique_sets: list[set[str]] = []
    unique_platforms: list[str] = []
    for item, tokens in zip(recent, token_sets, strict=True):
        duplicate = False
        if len(tokens) >= 6:
            for kept, platform in zip(unique_sets, unique_platforms, strict=True):
                if platform != item.get("platform") or not kept:
                    continue
                union = len(tokens | kept)
                if union and len(tokens & kept) / union >= 0.8:
                    duplicate = True
                    break
        if not duplicate:
            unique_items.append(item)
            unique_sets.append(tokens)
            unique_platforms.append(str(item.get("platform") or ""))
    recent, token_sets = unique_items, unique_sets

    # Labels come from the headline zone. Body text is what joins a cluster,
    # but "ago", "please" or "interesting" only ever live in the body and
    # produced meaningless labels when they were allowed to win.
    header_lists = [tokenize(item.get("text", "")[:200]) for item in recent]
    header_sets = [set(tokens) for tokens in header_lists]
    df = document_frequency(token_sets)
    # Small corpora have no "corpus-wide" noise to filter: a term in 6 of 9
    # items is still the topic. Only on real feeds (40+ items) does the ratio
    # cap start excluding connectors.
    if len(recent) < 40:
        limit = len(recent)
    else:
        limit = max(2, min(int(len(recent) * max_df_ratio), max_term_items))

    def rare(token: str) -> bool:
        return 2 <= df[token] <= limit

    pair_shared: Counter = Counter()
    inverted: dict[str, list[int]] = {}
    for position, tokens in enumerate(token_sets):
        for token in tokens:
            if rare(token):
                inverted.setdefault(token, []).append(position)
    for positions in inverted.values():
        for i in range(len(positions)):
            for j in range(i + 1, len(positions)):
                pair_shared[(positions[i], positions[j])] += 1

    clusters: list[Cluster] = []
    owner: dict[int, int] = {}
    cores: list[set[str]] = []

    def core_terms(cluster_index: int) -> set[str]:
        """Terms shared by most members, not merely by one neighbour.

        Chaining starts when A-B share a word and B-C share another: A and C
        end up in one "topic" with nothing in common. Requiring every candidate
        to match the cluster's majority core stops that drift.
        """
        return cores[cluster_index]

    for (left, right), shared in sorted(pair_shared.items(), key=lambda kv: -kv[1]):
        if shared < min_terms_shared:
            continue
        # Two rare terms in two 300-word posts is noise, not a shared story.
        total_shared = len(token_sets[left] & token_sets[right])
        if total_shared / max(1, min(sizes[left], sizes[right])) < min_pair_overlap:
            continue
        left_owner = owner.get(left)
        right_owner = owner.get(right)
        if left_owner is not None and right_owner is not None:
            continue  # never merge two existing clusters: that is how chaining starts
        if left_owner is None and right_owner is None:
            cluster = Cluster()
            clusters.append(cluster)
            cluster_index = len(clusters) - 1
            for position in (left, right):
                cluster.items.append(recent[position])
                owner[position] = cluster_index
            shared_terms = {token for token in token_sets[left] & token_sets[right] if rare(token)}
            cores.append(shared_terms)
        else:
            cluster_index = left_owner if left_owner is not None else int(right_owner or 0)
            if clusters[cluster_index].cardinality >= max_cluster_size:
                continue
            new_position = right if left_owner is not None else left
            matches = token_sets[new_position] & core_terms(cluster_index)
            if len(matches) < min_terms_shared:
                continue  # shares words with one member, not with the topic
            clusters[cluster_index].items.append(recent[new_position])
            owner[new_position] = cluster_index

    # Members per cluster, so filtering can work on positions (token sets are
    # already computed; re-tokenizing every item again was wasteful and slow).
    members: dict[int, list[int]] = {}
    for position, cluster_index in owner.items():
        members.setdefault(cluster_index, []).append(position)

    out: list[Cluster] = []
    for positions in members.values():
        if len(positions) < 2:
            continue
        size = len(positions)
        header_counts: Counter = Counter()
        body_counts: Counter = Counter()
        for position in positions:
            header_counts.update(header_sets[position])
            body_counts.update(token_sets[position])

        # Prefer terms that appear in most headlines; fall back to body terms
        # only for very tight clusters (identical wording, no shared title).
        top_terms = [
            term
            for term, count in header_counts.most_common(10)
            if rare(term) and count / size >= 0.5
        ]
        if len(top_terms) < 2:
            top_terms = [
                term
                for term, count in body_counts.most_common(10)
                if rare(term) and count / size >= 0.6
            ]
        if not top_terms or len(top_terms) < 2:
            continue  # a topic needs two shared words, not one connector
        needed = 2 if len(top_terms) >= 2 else 1
        kept_positions = [
            position
            for position in positions
            if len(token_sets[position] & set(top_terms)) >= needed
        ]
        if len(kept_positions) < 2:
            continue
        final_counts: Counter = Counter()
        for position in kept_positions:
            ordered = [token for token in header_lists[position] if token in set(top_terms)]
            for index, token in enumerate(ordered):
                # Early headline words carry the story; later ones are context.
                final_counts[token] += 2 if index < 5 else 1
        if not final_counts:
            for position in kept_positions:
                for token in token_sets[position]:
                    if token in set(top_terms):
                        final_counts[token] += 1
        out.append(
            Cluster(
                items=[recent[position] for position in kept_positions],
                terms=final_counts,
            )
        )
    return out
