"use client";
import { Problem } from "./problem";
export default function PageError({ reset }: { reset: () => void }) { return <Problem kind="failed" retry={reset} />; }
