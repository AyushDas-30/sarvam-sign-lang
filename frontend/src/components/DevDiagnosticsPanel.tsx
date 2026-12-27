import React, { useState } from "react";
import type {
  ActiveMode,
  CapabilitiesResponse,
  DiagnosticEvent,
  VisionStats,
} from "../types/api";
import { IconSliders } from "./Icons";

interface DevDiagnosticsPanelProps {
  sessionId: string;
  revision: number;
  activeMode: ActiveMode | "unreachable";
  capabilities: CapabilitiesResponse | null;
  wsConnectionState: "connecting" | "connected" | "closed" | "unavailable";
  visionStats: VisionStats | null;
  diagnostics: DiagnosticEvent[];
  onCloseSession: () => void;
  onNewSession: () => void;
}

export const DevDiagnosticsPanel: React.FC<DevDiagnosticsPanelProps> = ({
  sessionId,
  revision,
  activeMode,
  capabilities,
  wsConnectionState,
  visionStats,
  diagnostics,
  onCloseSession,
  onNewSession,
}) => {
  const [open, setOpen] = useState(false);

  const cacheHits = diagnostics.filter((d) => d.cacheHit).length;

  return (
    <section className="dev-panel" aria-label="Developer diagnostics">
      <button
        type="button"
        className="dev-toggle"
        aria-expanded={open}
        aria-controls="dev-diagnostics-body"
        onClick={() => setOpen((prev) => !prev)}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
          <IconSliders />
          Developer Diagnostics & Session Controls (no message content logged)
        </span>
        <span>{open ? "Hide ▲" : "Show ▼"}</span>
      </button>

      {open && (
        <div id="dev-diagnostics-body" className="dev-body">
          <div className="kv-grid">
            <div className="kv-item">
              <div className="kv-key">Session ID</div>
              <div className="kv-val">{sessionId}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Buffer Revision</div>
              <div className="kv-val">{revision}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Active Mode</div>
              <div className="kv-val">{activeMode}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">API Key in Backend</div>
              <div className="kv-val">
                {capabilities ? (capabilities.has_api_key ? "Configured" : "Not set") : "Unknown"}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Vision WebSocket</div>
              <div className="kv-val">{wsConnectionState}</div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Vocab & Clips</div>
              <div className="kv-val">
                {capabilities
                  ? `Recognized: ${capabilities.recognizable_labels.length} · Manual: ${capabilities.manual_labels.length} · Clips: ${capabilities.verified_clips_count}`
                  : "Unavailable"}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Privacy Flags</div>
              <div className="kv-val">
                {capabilities
                  ? `persist_audio=${String(capabilities.privacy.persist_audio)}, cloud_frames=${String(capabilities.privacy.camera_frames_sent_to_cloud)}`
                  : "persist_audio=false"}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-key">Cache Hits (this view)</div>
              <div className="kv-val">{cacheHits}</div>
            </div>
            {visionStats && (
              <div className="kv-item">
                <div className="kv-key">Live Vision Metrics</div>
                <div className="kv-val">
                  {visionStats.measured_fps} FPS · {visionStats.last_inference_ms} ms (med{" "}
                  {visionStats.median_inference_ms ?? "-"} ms) · dropped{" "}
                  {visionStats.frames_dropped_stale} · acc {visionStats.accepted_events} / rej{" "}
                  {visionStats.rejected_events}
                </div>
              </div>
            )}
          </div>

          <div className="btn-row">
            <button type="button" className="btn btn-danger btn-sm" onClick={onCloseSession}>
              Close Session & Clear Temp Data (DELETE /session)
            </button>
            <button type="button" className="btn btn-sm" onClick={onNewSession}>
              Start New Session ID
            </button>
          </div>

          {capabilities && (
            <p className="muted-note">
              Models: LLM=<code>{capabilities.models.llm}</code> · Translate=
              <code>{capabilities.models.translate}</code> · Formal=
              <code>{capabilities.models.translate_formal}</code> · TTS=
              <code>{capabilities.models.tts}</code> · STT=
              <code>{capabilities.models.stt}</code>
            </p>
          )}

          <div className="diag-table-wrap">
            {diagnostics.length === 0 ? (
              <p className="muted-note">No API requests recorded yet in this session.</p>
            ) : (
              <table className="diag-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Operation</th>
                    <th>Status</th>
                    <th>Latency</th>
                    <th>Cache</th>
                    <th>Mode</th>
                    <th>Note</th>
                  </tr>
                </thead>
                <tbody>
                  {diagnostics.map((ev) => (
                    <tr key={ev.id}>
                      <td>{ev.timestamp}</td>
                      <td>
                        <code>{ev.operation}</code>
                      </td>
                      <td>{ev.status}</td>
                      <td>{ev.latencyMs} ms</td>
                      <td>{ev.cacheHit ? "hit" : "miss"}</td>
                      <td>{ev.mode ?? "-"}</td>
                      <td>{ev.note ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </section>
  );
};
