import React, { useEffect } from "react";

interface FullTextModalProps {
  open: boolean;
  translatedText: string;
  englishText: string;
  languageLabel: string;
  onClose: () => void;
}

export const FullTextModal: React.FC<FullTextModalProps> = ({
  open,
  translatedText,
  englishText,
  languageLabel,
  onClose,
}) => {
  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="fulltext-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-card">
        <div className="panel-header" style={{ paddingBottom: "0.5rem" }}>
          <h2 id="fulltext-modal-title" className="panel-title">
            Show Message ({languageLabel})
          </h2>
          <button type="button" className="btn btn-sm" onClick={onClose} autoFocus>
            Close (Esc)
          </button>
        </div>
        <p className="modal-large-text indic-text">{translatedText}</p>
        {englishText && englishText !== translatedText && (
          <p className="muted-note" style={{ fontSize: "1.05rem" }}>
            English draft: {englishText}
          </p>
        )}
      </div>
    </div>
  );
};
