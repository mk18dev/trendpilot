import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { cacheDigest, fetchJson, readCachedDigest, readTranslationCache } from "../lib/api";
import { anglesFor, faTitle } from "../lib/data";
import type {
  Content,
  Counts,
  Digest,
  FeedResponse,
  FeedsResponse,
  Health,
  SourceSelection,
} from "../lib/types";

export type Tab = "today" | "ideas" | "feeds" | "studio" | "settings";

export interface Route {
  tab: Tab;
  feed?: string;
}

export interface Draft {
  platform: string;
  tone: string;
  length: string;
  seed: number;
}

const TABS: Tab[] = ["today", "ideas", "feeds", "studio", "settings"];

export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#/, "");
  if (raw.startsWith("feed/")) {
    const key = raw.slice(5);
    if (key) return { tab: "feeds", feed: key };
  }
  if (TABS.includes(raw as Tab)) return { tab: raw as Tab };
  return { tab: "today" };
}

interface StoreValue {
  digest: Digest;
  content: Content;
  health: Health;
  counts: Counts;
  setCount: (key: string, value: number) => void;
  translations: Record<string, string>;
  rememberTranslation: (key: string, value: string) => void;
  route: Route;
  navigate: (hash: string) => void;
  theme: "day" | "night";
  setTheme: (theme: "day" | "night") => void;
  toast: (message: string) => void;
  toastMessage: string;
  offline: boolean;
  source: SourceSelection;
  setSource: (selection: SourceSelection) => void;
  openStudioFor: (topicKey: string, angleIndex?: number) => void;
  openStudioForPost: (selection: SourceSelection) => void;
  draft: Draft;
  setDraft: (patch: Partial<Draft>) => void;
  bumpSeed: () => void;
  sheet: boolean;
  setSheet: (open: boolean) => void;
}

const Store = createContext<StoreValue | null>(null);

export function useApp(): StoreValue {
  const value = useContext(Store);
  if (!value) throw new Error("useApp must be used inside AppProvider");
  return value;
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | {
      status: "ready";
      digest: Digest;
      content: Content;
      health: Health;
      counts: Counts;
      offline: boolean;
    };

/** The studio always needs a source; the best pick of the run is a sane default. */
function defaultSource(digest: Digest, content: Content): SourceSelection {
  const topic = (digest.topics ?? [])[0];
  if (!topic) {
    return {
      key: "none",
      angleIndex: 0,
      label: "بدون موضوع",
      hook: "هنوز موضوعی ساخته نشده",
      angle: "اولین اجرا را بساز تا زاویه‌ها اینجا بیایند.",
      why: "",
      platform: "x",
      topicKey: null,
      quote: "",
      author: "",
      url: "",
    };
  }
  const angle = anglesFor(digest, content, topic.key)[0];
  const evidence = (topic.evidence ?? [])[0];
  return {
    key: topic.key,
    angleIndex: 0,
    label: faTitle(content, topic),
    hook: angle?.hook ?? faTitle(content, topic),
    angle: angle?.angle ?? topic.label ?? "",
    why: angle?.why_now ?? "",
    platform: angle?.platform ?? (topic.platforms ?? [])[0] ?? "x",
    topicKey: topic.key,
    quote: evidence?.title ?? topic.label ?? "",
    author: evidence?.author ?? "",
    url: evidence?.url ?? "",
  };
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  const [theme, setThemeState] = useState<"day" | "night">(() => {
    try {
      return localStorage.getItem("radar-theme") === "night" ? "night" : "day";
    } catch {
      return "day";
    }
  });
  const [toastMessage, setToastMessage] = useState("");
  const toastTimer = useRef<number>(0);
  const [translations, setTranslations] = useState<Record<string, string>>(() =>
    readTranslationCache()
  );
  const [counts, setCounts] = useState<Counts>({});
  const [rawSource, setRawSource] = useState<SourceSelection | null>(null);
  const [sheet, setSheet] = useState(false);
  const [draft, setDraftState] = useState<Draft>({
    platform: "x",
    tone: "analytic",
    length: "long",
    seed: 0,
  });

  const navigate = useCallback((hash: string) => {
    if (window.location.hash === `#${hash}`) {
      setRoute(parseHash(hash));
      return;
    }
    window.location.hash = hash;
  }, []);

  const toast = useCallback((message: string) => {
    setToastMessage(message);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToastMessage(""), 1800);
  }, []);

  useEffect(() => {
    const onHash = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("radar-theme", theme);
    } catch {
      /* private mode */
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "night" ? "#080d0c" : "#eef2f1");
  }, [theme]);

  useEffect(() => {
    let cancelled = false;
    async function start() {
      try {
        const [digest, feeds, content, health] = await Promise.all([
          fetchJson<Digest>("data/digest.json"),
          fetchJson<FeedsResponse>("data/feeds.json"),
          fetchJson<Content>("data/content.json").catch(() => ({ topics: [], translations: {} })),
          fetchJson<Health>("data/health.json").catch(() => ({})),
        ]);
        if (cancelled) return;
        cacheDigest(digest);
        setCounts(feeds.counts ?? {});
        setTranslations((current) => ({ ...current, ...flattenTranslations(content) }));
        setLoad({
          status: "ready",
          digest,
          content,
          health,
          counts: feeds.counts ?? {},
          offline: false,
        });
      } catch (error) {
        if (cancelled) return;
        const cached = readCachedDigest();
        if (cached) {
          setLoad({
            status: "ready",
            digest: cached,
            content: { topics: [], translations: {} },
            health: {},
            counts: {},
            offline: true,
          });
          toast("آفلاین · آخرین نسخهٔ ذخیره‌شده");
          return;
        }
        setLoad({
          status: "error",
          message: error instanceof Error ? error.message : String(error),
        });
      }
    }
    void start();
    return () => {
      cancelled = true;
    };
  }, [toast]);

  useEffect(() => {
    const on = () =>
      setLoad((value) => (value.status === "ready" ? { ...value, offline: false } : value));
    const off = () =>
      setLoad((value) => (value.status === "ready" ? { ...value, offline: true } : value));
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);

  const openStudioFor = useCallback(
    (topicKey: string, angleIndex = 0) => {
      if (load.status !== "ready") return;
      const { digest, content } = load;
      const topic = (digest.topics ?? []).find((row) => row.key === topicKey);
      if (!topic) return;
      const list = anglesFor(digest, content, topicKey);
      const angle = list[angleIndex] ?? list[0];
      const evidence = (topic.evidence ?? [])[0];
      const label = faTitle(content, topic);
      setRawSource({
        key: topicKey,
        angleIndex,
        label,
        hook: angle?.hook ?? label,
        angle: angle?.angle ?? topic.label ?? "",
        why: angle?.why_now ?? "",
        platform: angle?.platform ?? (topic.platforms ?? [])[0] ?? "x",
        topicKey,
        quote: evidence?.title ?? topic.label ?? "",
        author: evidence?.author ?? "",
        url: evidence?.url ?? "",
      });
      if (angle?.platform) {
        setDraftState((current) => ({ ...current, platform: angle.platform ?? current.platform }));
      }
      navigate("studio");
    },
    [load, navigate]
  );

  const openStudioForPost = useCallback(
    (selection: SourceSelection) => {
      setRawSource(selection);
      setDraftState((current) => ({ ...current, platform: selection.platform }));
      navigate("studio");
    },
    [navigate]
  );

  const rememberTranslation = useCallback((key: string, value: string) => {
    setTranslations((current) => ({ ...current, [key]: value }));
  }, []);

  const setTheme = useCallback((next: "day" | "night") => setThemeState(next), []);
  const setCount = useCallback(
    (key: string, value: number) =>
      setCounts((current) => (current[key] === value ? current : { ...current, [key]: value })),
    []
  );
  const setDraft = useCallback(
    (patch: Partial<Draft>) => setDraftState((current) => ({ ...current, ...patch })),
    []
  );
  const bumpSeed = useCallback(
    () => setDraftState((current) => ({ ...current, seed: current.seed + 1 })),
    []
  );

  const value = useMemo<StoreValue | null>(() => {
    if (load.status !== "ready") return null;
    return {
      digest: load.digest,
      content: load.content,
      health: load.health,
      counts,
      setCount,
      translations,
      rememberTranslation,
      route,
      navigate,
      theme,
      setTheme,
      toast,
      toastMessage,
      offline: load.offline,
      source: rawSource ?? defaultSource(load.digest, load.content),
      setSource: setRawSource,
      openStudioFor,
      openStudioForPost,
      draft,
      setDraft,
      bumpSeed,
      sheet,
      setSheet,
    };
  }, [
    load,
    counts,
    setCount,
    translations,
    rememberTranslation,
    route,
    navigate,
    theme,
    setTheme,
    toast,
    toastMessage,
    rawSource,
    openStudioFor,
    openStudioForPost,
    draft,
    setDraft,
    bumpSeed,
    sheet,
  ]);

  if (load.status === "loading") return <Loading />;
  if (load.status === "error") return <LoadError message={load.message} />;
  return <Store.Provider value={value}>{children}</Store.Provider>;
}

export async function loadFeed(key: string): Promise<FeedResponse> {
  return fetchJson<FeedResponse>(`data/feed/${key}.json`);
}

function flattenTranslations(content: Content): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, row] of Object.entries(content.translations ?? {})) {
    if (typeof row === "string") out[key] = row;
    else if (row?.fa) out[key] = row.fa;
  }
  return out;
}

function Loading() {
  return (
    <main className="view" aria-live="polite">
      <div className="masthead">
        <div className="kicker">
          <b>LOADING</b>
        </div>
        <h1 className="display">رادار</h1>
        <p className="deck">در حال خواندن آخرین اجرا…</p>
      </div>
      <div className="skel" />
      <div className="skel" />
    </main>
  );
}

function LoadError({ message }: { message: string }) {
  return (
    <main className="view" aria-live="polite">
      <div className="masthead">
        <div className="kicker">
          <b>OFFLINE</b>
        </div>
        <h1 className="display">داده‌ای نیست</h1>
        <p className="deck">سرور جواب نداد و نسخهٔ ذخیره‌شده هم پیدا نشد.</p>
      </div>
      <p className="note">{message}</p>
      <button className="btn accent" onClick={() => window.location.reload()}>
        تلاش دوباره
      </button>
    </main>
  );
}
