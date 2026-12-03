/** Live "about N s left" note while the assistant prepares an answer. The API sends estimates
 * from the latest system evaluation run: one when the question is sent and one as each data
 * lookup starts ("seconds": usual time still to go, "upper": rarely exceeded). */
import type { Locale } from "./model";

export type Estimate = { seconds: number; upper: number; at: number };

export function parseEstimate(event: Record<string, unknown>, now: number): Estimate | null {
  const seconds = Number(event.seconds), upper = Number(event.upper);
  if (!Number.isFinite(seconds) || seconds < 0 || !Number.isFinite(upper)) return null;
  return { seconds, upper: Math.max(upper, seconds), at: now };
}

export type EstimateState = { kind: "left"; seconds: number } | { kind: "almost" } | { kind: "longer" };

export function estimateState(estimate: Estimate, now: number): EstimateState {
  const elapsed = Math.max(0, (now - estimate.at) / 1000), left = estimate.seconds - elapsed;
  if (left >= 1.5) return { kind: "left", seconds: Math.round(left) };
  if (elapsed < estimate.upper) return { kind: "almost" };
  return { kind: "longer" };
}

export function estimateText(estimate: Estimate, now: number, locale: Locale): string {
  const state = estimateState(estimate, now), en = locale === "en";
  if (state.kind === "left") return en ? `about ${state.seconds} s left` : `残り約${state.seconds}秒`;
  if (state.kind === "almost") return en ? "almost done" : "まもなく完了";
  return en ? "taking longer than usual" : "通常より時間がかかっています";
}
