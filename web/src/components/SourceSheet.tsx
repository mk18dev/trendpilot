import { useEffect, useRef } from "react";
import { prettyHook } from "../lib/data";
import { fa } from "../lib/format";
import { SOURCES } from "../lib/sources";
import { Icon, vars } from "../lib/ui";
import { useApp } from "../state/store";

export function SourceSheet() {
  const { sheet, setSheet, digest, content, openStudioFor, source } = useApp();
  const ref = useRef<HTMLDialogElement | null>(null);
  const picks = digest.picks ?? [];
  const topics = digest.topics ?? [];

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (sheet && !node.open) node.showModal();
    if (!sheet && node.open) node.close();
  }, [sheet]);

  return (
    <dialog
      className="sheet"
      ref={ref}
      onClose={() => setSheet(false)}
      onClick={(event) => {
        if (event.target === ref.current) setSheet(false);
      }}
    >
      <div className="sheet-wrap">
        <div className="sheet-grip" aria-hidden="true" />
        <header className="sheet-head">
          <div>
            <h2>انتخاب منبع</h2>
            <p>
              {fa(topics.length)} موضوع · {fa(picks.length)} انتخاب
            </p>
          </div>
          <button
            type="button"
            className="icobtn"
            aria-label="بستن"
            style={{ marginInlineStart: "auto" }}
            onClick={() => setSheet(false)}
          >
            <Icon name="close.svg" />
          </button>
        </header>
        <div className="sheet-body">
          {picks.map((pick, index) => (
            <button
              type="button"
              className={`sheet-row${source.topicKey === pick.topic_key ? " on" : ""}`}
              key={`pick-${pick.id ?? index}`}
              style={vars({ "--hue": `var(--p-${pick.platform})` })}
              onClick={() => {
                openStudioFor(pick.topic_key ?? "");
                setSheet(false);
              }}
            >
              <span className="m">
                <Icon name={SOURCES[pick.platform ?? ""]?.icon ?? "radar.svg"} />
              </span>
              <span className="txt">
                <b>{pick.hook}</b>
                <small>
                  انتخاب {fa(index + 1)} · {SOURCES[pick.platform ?? ""]?.fa ?? pick.platform}
                </small>
              </span>
            </button>
          ))}
          {topics.map((topic) => {
            const first = (topic.platforms ?? [])[0] ?? "x";
            return (
              <button
                type="button"
                className={`sheet-row${source.topicKey === topic.key ? " on" : ""}`}
                key={`topic-${topic.key}`}
                style={vars({ "--hue": `var(--p-${first})` })}
                onClick={() => {
                  openStudioFor(topic.key);
                  setSheet(false);
                }}
              >
                <span className="m">
                  <Icon name={SOURCES[first]?.icon ?? "radar.svg"} />
                </span>
                <span className="txt">
                  <b>{prettyHook(digest, content, topic, topic.fa ?? topic.label ?? "")}</b>
                  <small>
                    موضوع · {fa(topic.post_count ?? 0)} پست
                  </small>
                </span>
              </button>
            );
          })}
        </div>
      </div>
    </dialog>
  );
}
