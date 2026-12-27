import React, { useState } from "react";
import type { OfflineExample } from "../types/api";
import { IconWarning } from "./Icons";

interface OfflineExamplesPanelProps {
  examples: OfflineExample[];
  onLoadExample: (example: OfflineExample) => void;
  unreachable: boolean;
  defaultOpen?: boolean;
}

export const OfflineExamplesPanel: React.FC<OfflineExamplesPanelProps> = ({
  examples,
  onLoadExample,
  unreachable,
  defaultOpen = false,
}) => {
  const [manualOpen, setManualOpen] = useState(false);
  const open = defaultOpen || manualOpen;

  if (examples.length === 0 && !unreachable) return null;

  return (
    <section className="panel offline-panel" aria-labelledby="offline-examples-title">
      <div className="panel-header" style={open ? undefined : { borderBottom: "none", paddingBottom: 0 }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
          <h2 id="offline-examples-title" className="panel-title">
            Offline Curated Examples
          </h2>
          <span className="pill pill-offline">OFFLINE DEMO · Not live</span>
        </div>
        {!defaultOpen && (
          <button
            type="button"
            className="btn btn-sm"
            aria-expanded={open}
            aria-controls="offline-examples-body"
            onClick={() => setManualOpen((prev) => !prev)}
          >
            {open ? "Hide Examples ▲" : `Show Examples (${examples.length}) ▼`}
          </button>
        )}
      </div>

      {open && (
        <div id="offline-examples-body" style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <div className="banner banner-offline" role="note">
            <IconWarning />
            <div className="banner-body">
              <strong>Curated recorded examples only</strong>
              <span>
                No live camera recognition, translation, speech synthesis, or transcription occurs in
                offline examples.
                {unreachable
                  ? " Local backend is currently unreachable — start FastAPI on 127.0.0.1:8000 for live or mock interactive turns."
                  : ""}
              </span>
            </div>
          </div>

          {examples.length > 0 && (
            <div className="offline-grid">
              {examples.map((ex) => (
                <article key={ex.id} className="offline-card">
                  <strong style={{ fontSize: "0.95rem" }}>{ex.label}</strong>
                  <span className="muted-note">
                    live_recognition: false · live_synthesis: false
                  </span>
                  <p style={{ margin: 0, fontSize: "0.88rem" }}>
                    <strong>Glosses:</strong> {ex.glosses.join(" + ")}
                  </p>
                  <p style={{ margin: 0, fontSize: "0.92rem" }}>
                    <strong>Draft ({ex.target_lang}):</strong>{" "}
                    <span className="indic-text">{ex.translated_text}</span>
                  </p>
                  <p style={{ margin: 0, fontSize: "0.88rem" }}>
                    <strong>Staff caption:</strong>{" "}
                    <span className="indic-text">{ex.staff_reply_caption}</span>
                  </p>
                  {ex.unsupported_spans.length > 0 && (
                    <p className="muted-note" style={{ fontSize: "0.82rem" }}>
                      Unsupported: {ex.unsupported_spans.join(", ")}
                    </p>
                  )}
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onLoadExample(ex)}
                  >
                    Inspect example caption
                  </button>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
