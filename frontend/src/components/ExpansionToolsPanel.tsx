import React, { useEffect, useRef, useState } from "react";
import { ApiClientError, type SignSetuApiClient } from "../lib/api";
import type {
  ActiveMode,
  DocAIExplainResult,
  DocAIJobResult,
  FAQSearchResult,
} from "../types/api";
import { IconShield, IconSpinner, IconTrash, IconUpload, IconWarning } from "./Icons";

interface ExpansionToolsPanelProps {
  client: SignSetuApiClient;
  sessionId: string;
  targetLang: string;
  activeMode: ActiveMode | "unreachable";
  docAiEnabled: boolean;
  faqEnabled: boolean;
}

export const ExpansionToolsPanel: React.FC<ExpansionToolsPanelProps> = ({
  client,
  sessionId,
  targetLang,
  activeMode,
  docAiEnabled,
  faqEnabled,
}) => {
  const [docConsent, setDocConsent] = useState(false);
  const [docSourceLang, setDocSourceLang] = useState("en-IN");
  const [docLoading, setDocLoading] = useState(false);
  const [docError, setDocError] = useState<string | null>(null);
  const [docJob, setDocJob] = useState<DocAIJobResult | null>(null);
  const [docExplain, setDocExplain] = useState<DocAIExplainResult | null>(null);
  const [docExplainLoading, setDocExplainLoading] = useState(false);

  const [faqQuery, setFaqQuery] = useState("");
  const [faqExplain, setFaqExplain] = useState(false);
  const [faqLoading, setFaqLoading] = useState(false);
  const [faqError, setFaqError] = useState<string | null>(null);
  const [faqResult, setFaqResult] = useState<FAQSearchResult | null>(null);
  const docSeq = useRef(0);
  const pendingDocId = useRef<string | null>(null);
  const explainSeq = useRef(0);
  const faqSeq = useRef(0);

  useEffect(() => {
    explainSeq.current += 1;
    setDocExplain(null);
    setDocExplainLoading(false);
  }, [targetLang]);

  useEffect(() => () => {
    docSeq.current += 1;
    explainSeq.current += 1;
    faqSeq.current += 1;
  }, []);

  if (!docAiEnabled && !faqEnabled) {
    return null;
  }

  const available = activeMode !== "offline_demo" && activeMode !== "unreachable";

  const handleDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!docConsent) {
      setDocError("Confirm external-processing consent before uploading a public PDF notice.");
      return;
    }
    const seq = ++docSeq.current;
    const requestId = typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `doc-${Date.now()}-${seq}`;
    pendingDocId.current = requestId;
    explainSeq.current += 1;
    if (docJob) void client.deleteDocument(docJob.job_id, sessionId).catch(() => undefined);
    setDocJob(null);
    setDocExplainLoading(false);
    setDocLoading(true);
    setDocError(null);
    setDocExplain(null);
    try {
      const { data } = await client.parseDocument({
        file,
        session_id: sessionId,
        language: docSourceLang,
        consent_external_processing: true,
        request_id: requestId,
      });
      if (seq !== docSeq.current) {
        void client.deleteDocument(data.job_id, sessionId).catch(() => undefined);
        return;
      }
      setDocJob(data);
    } catch (err) {
      if (seq === docSeq.current) setDocError(err instanceof ApiClientError ? err.message : "Could not parse the PDF notice.");
    } finally {
      if (seq === docSeq.current) { pendingDocId.current = null; setDocLoading(false); }
    }
  };

  const handleExplainDoc = async () => {
    if (!docJob) return;
    const seq = ++explainSeq.current;
    setDocExplainLoading(true);
    setDocError(null);
    try {
      const { data } = await client.explainDocument({
        job_id: docJob.job_id,
        session_id: sessionId,
        target_lang: targetLang,
      });
      if (seq === explainSeq.current) setDocExplain(data);
    } catch (err) {
      if (seq === explainSeq.current) setDocError(err instanceof ApiClientError ? err.message : "Could not explain the notice.");
    } finally {
      if (seq === explainSeq.current) setDocExplainLoading(false);
    }
  };

  const handleClearDoc = async () => {
    const current = docJob;
    const pending = pendingDocId.current;
    pendingDocId.current = null;
    docSeq.current += 1;
    explainSeq.current += 1;
    setDocLoading(false);
    setDocExplainLoading(false);
    setDocJob(null);
    setDocExplain(null);
    setDocError(null);
    if (current) {
      await client.deleteDocument(current.job_id, sessionId).catch(() => undefined);
    }
    if (pending) await client.deleteDocument(pending, sessionId).catch(() => undefined);
  };

  const handleFaqSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = faqQuery.trim();
    if (!cleaned) return;
    const seq = ++faqSeq.current;
    setFaqResult(null);
    setFaqLoading(true);
    setFaqError(null);
    try {
      const { data } = await client.searchFaq({
        query: cleaned,
        top_k: 3,
        explain: faqExplain,
      });
      if (seq === faqSeq.current) setFaqResult(data);
    } catch (err) {
      if (seq === faqSeq.current) setFaqError(err instanceof ApiClientError ? err.message : "FAQ search failed.");
    } finally {
      if (seq === faqSeq.current) setFaqLoading(false);
    }
  };

  return (
    <section className="panel" aria-labelledby="expansion-tools-title">
      <div className="panel-header">
        <h2 id="expansion-tools-title" className="panel-title">
          Optional Help-Desk Tools
        </h2>
        <span className="panel-role">Feature-flagged Sarvam Extensions</span>
      </div>

      {docAiEnabled && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
          <div className="section-label">
            <span>Public Notice Reader (Document AI)</span>
            <span className="muted-note">PDF only · max 5 pages · max 2 MiB</span>
          </div>
          <div className="banner banner-info" role="note">
            <IconShield />
            <div className="banner-body">
              <strong>External processing notice</strong>
              <span>
                Upload only public or synthetic college notices (no ID cards, student records, or private forms).
                Provider-side deletion is not guaranteed.
              </span>
            </div>
          </div>
          <label className="checkbox-row" htmlFor="doc-ai-consent">
            <input
              id="doc-ai-consent"
              type="checkbox"
              checked={docConsent}
              onChange={(e) => setDocConsent(e.target.checked)}
            />
            <span>I confirm this PDF is a public/synthetic notice and consent to external parsing.</span>
          </label>
          <label className="field">
            Notice source language
            <select className="select" value={docSourceLang} disabled={docLoading} onChange={(e) => setDocSourceLang(e.target.value)}>
              <option value="en-IN">English</option><option value="hi-IN">Hindi</option><option value="od-IN">Odia</option>
            </select>
          </label>
          <div className="btn-row">
            <label className="btn" aria-disabled={!docConsent || docLoading || !available}>
              {docLoading ? <IconSpinner /> : <IconUpload />}
              {docLoading ? "Parsing notice…" : "Upload Public PDF"}
              <input
                type="file"
                accept="application/pdf,.pdf"
                className="sr-only"
                aria-label="Upload public PDF notice"
                disabled={!docConsent || docLoading || !available}
                onChange={handleDocUpload}
              />
            </label>
            {docLoading && <button type="button" className="btn btn-sm" onClick={() => void handleClearDoc()}>Discard Pending Notice</button>}
            {docJob && (
              <>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={docExplainLoading || !available}
                  onClick={() => void handleExplainDoc()}
                >
                  {docExplainLoading ? "Explaining…" : `Explain in Plain Language (${targetLang})`}
                </button>
                <button type="button" className="btn btn-sm" onClick={() => void handleClearDoc()}>
                  <IconTrash />
                  Clear Notice
                </button>
              </>
            )}
          </div>
          {docError && (
            <div className="banner banner-error" role="alert">
              <IconWarning />
              <div className="banner-body">
                <span>{docError}</span>
              </div>
            </div>
          )}
          {docJob && (
            <div className="caption-card" aria-live="polite">
              <div className="draft-meta">
                <strong>
                  Source Notice: {docJob.filename} ({docJob.page_count} page{docJob.page_count === 1 ? "" : "s"})
                </strong>
                <span>{docJob.status} ({docJob.mode})</span>
              </div>
              {docJob.pages.map((p) => (
                <p key={p.page} className="muted-note" style={{ marginTop: "0.35rem" }}>
                  <strong>Page {p.page}:</strong> {p.text}
                </p>
              ))}
              {docJob.warnings.length > 0 && (
                <ul className="warning-list" style={{ marginTop: "0.4rem" }}>
                  {docJob.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              )}
              {docExplain && (
                <div style={{ marginTop: "0.6rem", borderTop: "1px solid var(--border)", paddingTop: "0.5rem" }}>
                  <p>
                    <strong>Plain-language summary:</strong> {docExplain.plain_language}
                  </p>
                  <p className="indic-text" style={{ marginTop: "0.3rem" }}>
                    <strong>Translation ({docExplain.target_lang}):</strong> {docExplain.translated_text}
                  </p>
                  {docExplain.warnings.length > 0 && (
                    <ul className="warning-list" style={{ marginTop: "0.35rem" }}>
                      {docExplain.warnings.map((w, idx) => (
                        <li key={idx}>{w}</li>
                      ))}
                    </ul>
                  )}
                  <p className="muted-note">Verify dates, times, and room IDs against the source notice above. Playback is never automatic.</p>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {faqEnabled && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem", marginTop: docAiEnabled ? "1rem" : 0 }}>
          <div className="section-label">
            <span>Grounded Campus FAQ (Token Factory Embeddings)</span>
            <span className="muted-note">Synthetic approved corpus · abstains if weak match</span>
          </div>
          <form onSubmit={handleFaqSubmit} className="custom-token-form">
            <label htmlFor="faq-query-input" className="sr-only">
              Search approved campus FAQ
            </label>
            <input
              id="faq-query-input"
              type="text"
              className="input"
              placeholder="Ask e.g. When is the help desk open? or Where do I submit Form 2?"
              value={faqQuery}
              maxLength={300}
              onChange={(e) => { faqSeq.current += 1; setFaqLoading(false); setFaqResult(null); setFaqError(null); setFaqQuery(e.target.value); }}
            />
            <button type="submit" className="btn btn-primary" disabled={!faqQuery.trim() || faqLoading || !available}>
              {faqLoading ? "Searching…" : "Search FAQ"}
            </button>
          </form>
          <label className="checkbox-row" htmlFor="faq-explain-toggle">
            <input
              id="faq-explain-toggle"
              type="checkbox"
              checked={faqExplain}
              onChange={(e) => { faqSeq.current += 1; setFaqLoading(false); setFaqResult(null); setFaqError(null); setFaqExplain(e.target.checked); }}
            />
            <span>Include plain-language 105B explanation grounded in matched citations</span>
          </label>
          <p className="muted-note">English sample FAQs only. In live mode, your question is sent to Sarvam for retrieval. Do not enter private student information.</p>
          {faqError && (
            <div className="banner banner-error" role="alert">
              <IconWarning />
              <div className="banner-body">
                <span>{faqError}</span>
              </div>
            </div>
          )}
          {faqResult && (
            <div className="caption-card" aria-live="polite">
              {faqResult.abstained ? (
                <p className="muted-note">
                  <strong>No confident FAQ match:</strong> {faqResult.reason}
                </p>
              ) : (
                <>
                  {faqResult.explanation && (
                    <p style={{ marginBottom: "0.5rem" }}>
                      <strong>Summary:</strong> {faqResult.explanation}
                    </p>
                  )}
                  <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                    {faqResult.hits.map((hit) => (
                      <li key={hit.id}>
                        <strong>
                          [{hit.id}] {hit.title}
                        </strong>{" "}
                        <span className="muted-note">(score {hit.score.toFixed(2)} · {hit.citation})</span>
                        <p className="muted-note" style={{ marginTop: "0.15rem" }}>
                          {hit.answer}
                        </p>
                      </li>
                    ))}
                  </ul>
                  {faqResult.warnings.length > 0 && (
                    <p className="muted-note" style={{ marginTop: "0.4rem" }}>
                      {faqResult.warnings.join(" ")}
                    </p>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
