import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ForecastClock, LAST_HOUR } from "./clock";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "performance"] });
  // Node has no animation frames.
  vi.stubGlobal("requestAnimationFrame", (run: FrameRequestCallback) =>
    setTimeout(() => run(performance.now()), 16),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("ForecastClock", () => {
  it("jumps its target but glides what it shows", () => {
    const clock = new ForecastClock();
    clock.seek(10);
    expect(clock.target).toBe(10);
    vi.advanceTimersByTime(40);
    expect(clock.shown).toBeGreaterThan(0);
    expect(clock.shown).toBeLessThan(10);
    vi.advanceTimersByTime(1000);
    expect(clock.shown).toBe(10);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("stops on whole hours between 0 and 48", () => {
    const clock = new ForecastClock();
    clock.seek(7.6);
    expect(clock.target).toBe(8);
    clock.seek(-5);
    expect(clock.target).toBe(0);
    clock.seek(99);
    expect(clock.target).toBe(LAST_HOUR);
  });

  it("plays to the end, then stops, and plays again from the start", () => {
    const clock = new ForecastClock();
    clock.toggle();
    vi.advanceTimersByTime(13_000);
    expect(clock.target).toBe(LAST_HOUR);
    expect(clock.playing).toBe(false);
    clock.toggle();
    expect(clock.target).toBe(0);
    expect(clock.playing).toBe(true);
  });

  it("settles on the nearest hour when paused", () => {
    const clock = new ForecastClock();
    clock.toggle();
    vi.advanceTimersByTime(900);
    clock.toggle();
    vi.advanceTimersByTime(1000);
    expect(clock.shown).toBe(clock.target);
    expect(Number.isInteger(clock.shown)).toBe(true);
  });

  it("does not glide when the driver prefers reduced motion", () => {
    const clock = new ForecastClock(() => true);
    const shown: number[] = [];
    clock.subscribeToFrames(() => shown.push(clock.shown));
    clock.seek(10);
    vi.advanceTimersByTime(100);
    expect(shown).toEqual([10]);
  });
});
