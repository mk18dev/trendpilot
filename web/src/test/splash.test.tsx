import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import axe from "axe-core";
import { Splash } from "../components/Splash";

/** Advance fake time inside act so the timer-driven state updates are flushed. */
async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

/** Render and let the decode/font promises settle inside act. */
async function mount() {
  const view = render(<Splash />);
  await act(async () => {
    await Promise.resolve();
  });
  return view;
}

function setReducedMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: reduce && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    }))
  );
}

describe("SplashKit contract", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setReducedMotion(false);
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("keeps the first-visit layer for 6s and removes it after the 320ms fade", async () => {
    await mount();
    expect(screen.getByTestId("boot-splash")).toBeInTheDocument();

    await tick(5000);
    expect(screen.getByTestId("boot-splash")).toBeInTheDocument();

    await tick(1100); // now at 6.1s: fading, still mounted
    expect(screen.getByTestId("boot-splash")).toHaveAttribute("data-leaving", "true");

    await tick(400); // past 6s + 320ms
    expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
  });

  it("drops to 3s for a later visit in the same session", async () => {
    window.sessionStorage.setItem("trendpilot-boot-seen", "1");
    await mount();

    await tick(2900);
    expect(screen.getByTestId("boot-splash")).toBeInTheDocument();

    await tick(600);
    expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
  });

  it("closes under reduced motion in well under a second", async () => {
    setReducedMotion(true);
    await mount();

    await tick(599);
    expect(screen.getByTestId("boot-splash")).toBeInTheDocument();

    await tick(200);
    expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
  });

  it("has an indeterminate bar: aria-valuetext and no aria-valuenow", async () => {
    await mount();
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuetext");
    expect(bar).not.toHaveAttribute("aria-valuenow");
  });

  it("never shows a percent, a step counter, or the word for skip", async () => {
    await mount();
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/[٪%]/);
    expect(text).not.toMatch(/درصد/);
    expect(text).not.toMatch(/گام\s*\d/);
    expect(text).not.toMatch(/\d\s*از\s*\d/);
    expect(text).not.toContain("رد کردن");
  });

  it("closes on the icon button, which is 44px and labelled", async () => {
    await mount();
    const button = screen.getByTestId("boot-skip");
    expect(button).toHaveAttribute("aria-label", "رد کردن");
    expect(button.textContent?.trim()).toBe("");
    fireEvent.click(button);
    await tick(400);
    expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
  });

  it("closes on Escape, Enter and Space", async () => {
    for (const key of ["Escape", "Enter", " "]) {
      await mount();
      fireEvent.keyDown(window, { key });
      await tick(400);
      expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
      window.sessionStorage.clear();
    }
  });

  it("closes on a pointerdown anywhere on the layer", async () => {
    await mount();
    fireEvent.pointerDown(screen.getByTestId("boot-splash"));
    await tick(400);
    expect(screen.queryByTestId("boot-splash")).not.toBeInTheDocument();
  });

  it("marks the session as seen so the next mount uses the short dwell", async () => {
    await mount();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(window.sessionStorage.getItem("trendpilot-boot-seen")).toBe("1");
  });

  it(
    "has zero axe violations on its own",
    async () => {
      vi.useRealTimers();
      const { container } = await mount();
      const result = await axe.run(container, {
        rules: { "color-contrast": { enabled: false } },
      });
      expect(result.violations.map((v) => `${v.id}: ${v.help}`).join(" | ")).toBe("");
    },
    30000
  );
});
