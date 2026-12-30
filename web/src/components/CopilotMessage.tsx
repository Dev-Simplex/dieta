/** Shared Copiloto message, quote reveal, and dark surfaces. */
import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router";
import type { CopilotMessage as CopilotMessageData, CopilotQuoteData, CopilotSummary } from "../lib/types";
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
    <figure className="copilot-message-quote">
      <blockquote className={`copilot-message-quote-text${quote.text.length > 80 ? " is-long" : ""}${animate ? " is-illuminating" : ""}`}>
        <span className="sr-only">“{quote.text}”</span>
        <span aria-hidden="true">
          {words.map((word, index) => (
            <span
              key={index}
              className="copilot-message-word"
              style={{ "--quote-delay": `${Math.min(index * 90, 1600)}ms` } as CSSProperties}
            >
              {word}{index < words.length - 1 ? " " : null}
            </span>
          ))}
        </span>
      </blockquote>
      <figcaption className="copilot-message-credit">{quote.author} · {quote.source}</figcaption>
    </figure>
  );
}

function MessageContent({
  date, message, quote, heading, announce = false,
}: {
  date: string;
  message: CopilotMessageData;
  quote?: CopilotQuoteData;
  heading: "span" | "h3";
  announce?: boolean;
}) {
  const Heading = heading;
  const positive = message.kind === "improved" || message.kind === "ahead";
  return (
    <>
      {quote && <span className="copilot-message-mark" aria-hidden="true">”</span>}
      <div className="copilot-message-content">
        <div aria-live={announce ? "polite" : undefined} aria-atomic={announce || undefined}>
          <Heading className={`copilot-message-title${positive ? " is-positive" : ""}`}>
            {positive && <IconCheck size={heading === "h3" ? 19 : 17} />}
            {message.title}
          </Heading>
          <p className="copilot-message-context">{message.text}</p>
        </div>
        {quote && <AnimatedQuote key={JSON.stringify([date, quote.text])} date={date} quote={quote} />}
      </div>
    </>
  );
}

export function TodayCopilotCard({ date, day }: { date: string; day: CopilotSummary["day"] }) {
  return (
    <Link to="/treino" className="card copilot-message-card mt-4 block">
      <MessageContent date={date} message={day.message} quote={day.quote} heading="span" />
    </Link>
  );
}

export function CopilotMessagePanel({
  date, message, quote,
}: {
  date: string;
  message: CopilotMessageData;
  quote?: CopilotQuoteData;
}) {
  return (
    <div className="copilot-message-panel">
      <MessageContent date={date} message={message} quote={quote} heading="h3" announce />
    </div>
  );
}

export function CopilotMessageSkeleton({ panel = false, showQuote = true }: { panel?: boolean; showQuote?: boolean }) {
  return (
    <div
      className={`${panel ? "copilot-message-panel" : "card copilot-message-card mt-4"} copilot-message-skeleton${showQuote ? "" : " is-brief"}`}
      aria-label="carregando Copiloto"
    >
      <div className="copilot-message-skeleton-bar" style={{ width: "52%", height: 16 }} />
      <div className="copilot-message-skeleton-bar" style={{ width: "85%", height: 18, marginTop: 12 }} />
      {showQuote && (
        <>
          <div className="copilot-message-skeleton-bar" style={{ width: "95%", height: 54, marginTop: 24 }} />
          <div className="copilot-message-skeleton-bar" style={{ width: "48%", height: 13, marginTop: 16 }} />
        </>
      )}
    </div>
  );
}
