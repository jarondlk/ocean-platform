"use client";
import { Problem } from "./problem";
import "../../app/globals.css";
/** Shown when the layout itself fails, so it brings its own html and body. */
export default function GlobalError({ reset }: { reset: () => void }) {
  return <html lang="en"><body><Problem kind="failed" retry={reset} /></body></html>;
}
