// Ranking for the portfolio view (PAN-260): the projects that most need the person
// float to the top. Pure so it can be reasoned about (and reused by the health signals).
import type { BoardSummary } from "./api";

// Higher = needs you sooner. Overdue decisions outrank a plain flag, which outranks a
// blocked card; ties fall to the board that has been quiet longest-in-progress, then
// the most recently active.
export function attentionScore(b: BoardSummary): number {
  return b.overdue_decisions * 1000 + b.needs_human * 100 + b.blocked * 10;
}

export function rankByAttention(boards: BoardSummary[]): BoardSummary[] {
  return [...boards].sort((a, b) => {
    const d = attentionScore(b) - attentionScore(a);
    if (d !== 0) return d;
    const age = (b.oldest_in_progress_seconds ?? -1) - (a.oldest_in_progress_seconds ?? -1);
    if (age !== 0) return age;
    return (b.last_activity_at ?? "").localeCompare(a.last_activity_at ?? "");
  });
}

export function ago(iso: string | null, now = Date.now()): string {
  if (!iso) return "no activity";
  const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
  if (s < 172800) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}
