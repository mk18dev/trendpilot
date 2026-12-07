import type { ReactNode } from "react";
import { fa } from "../lib/format";
import { vars } from "../lib/ui";

export function Masthead({
  kicker,
  title,
  deck,
}: {
  kicker: string;
  title: ReactNode;
  deck: string;
}) {
  return (
    <header className="masthead">
      <div className="kicker">
        <b>{kicker}</b>
      </div>
      <h1 className="display">{title}</h1>
      <p className="deck">{deck}</p>
    </header>
  );
}

export function Section({
  persian,
  english,
  side,
}: {
  persian: string;
  english: string;
  side?: string;
}) {
  return (
    <div className="shead">
      <h2>
        {persian} <i>{english}</i>
      </h2>
      <span className="side">{side ?? ""}</span>
    </div>
  );
}

/** One engagement bar, shared by the hero cards and the angle cards. */
export function Heat({ value, w }: { value: number; w?: string }) {
  const v = Math.round(value);
  return (
    <div className="heat">
      <span>کشش</span>
      <i style={vars({ "--w": w ?? `${Math.max(6, Math.min(100, v))}%` })} />
      <b>{fa(v)}</b>
    </div>
  );
}
