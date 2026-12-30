/** The daily Copiloto message and its once-per-day quote reveal. */
import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router";
import type { CopilotQuoteData, CopilotSummary } from "../lib/types";
import { IconCheck } from "../lib/icons";

const SEEN_KEY = "dieta.frase-vista";
const seenInMemory = new Set<string>();

function storedPhrases(date: string): string[] {
  try {
    const stored = JSON.parse(localStorage.getItem(SEEN_KEY) ?? "null") as
      { date?: unknown; phrases?: unknown } | null;
    if (stored?.date !== date || !Array.isArray(stored.phrases)) return [];
    return stored.phrases.filter((phrase): phrase is string => typeof phrase === "string");
  } catch {
    return [];
  }
}

function wasSeen(date: string, phrase: string): boolean {
  return seenInMemory.has(JSON.stringify([date, phrase])) || storedPhrases(date).includes(phrase);
}

function markSeen(date: string, phrase: string): void {
  seenInMemory.add(JSON.stringify([date, phrase]));
  try {
    const phrases = [...new Set([...storedPhrases(date), phrase])];
    localStorage.setItem(SEEN_KEY, JSON.stringify({ date, phrases }));
  } catch {
    // Private browsing can block storage; the in-memory record still avoids replay.
  }
}

function AnimatedQuote({ date, quote }: { date: string; quote: CopilotQuoteData }) {
  const [animate] = useState(() => !wasSeen(date, quote.text));
  useEffect(() => {
    if (animate) markSeen(date, quote.text);
  }, [animate, date, quote.text]);

  const words = `“${quote.text}”`.split(" ");
  return (
    <figure className="today-copilot-quote">
      <blockquote className={`today-copilot-quote-text${quote.text.length > 80 ? " is-long" : ""}${animate ? " is-illuminating" : ""}`}>
        <span className="sr-only">“{quote.text}”</span>
        <span aria-hidden="true">
          {words.map((word, index) => (
            <span
              key={index}
              className="today-copilot-word"
              style={{ "--quote-delay": `${Math.min(index * 90, 1600)}ms` } as CSSProperties}
            >
              {word}{index < words.length - 1 ? " " : null}
            </span>
          ))}
        </span>
      </blockquote>
      <figcaption className="today-copilot-credit">{quote.author} · {quote.source}</figcaption>
    </figure>
  );
}

export function TodayCopilotCard({ date, day }: { date: string; day: CopilotSummary["day"] }) {
  return (
    <Link to="/treino" className="card today-copilot-card mt-4 block">
      {day.quote && <span className="today-copilot-mark" aria-hidden="true">”</span>}
      <div className="today-copilot-content">
        <span className={`today-copilot-title${day.message.kind === "improved" ? " is-improved" : ""}`}>
          {day.message.kind === "improved" && <IconCheck size={17} />}
          {day.message.title}
        </span>
        <span className="today-copilot-context">{day.message.text}</span>
        {day.quote && <AnimatedQuote key={JSON.stringify([date, day.quote.text])} date={date} quote={day.quote} />}
      </div>
    </Link>
  );
}
