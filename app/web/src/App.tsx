import { useEffect, useRef, useState } from "react";
import { PipecatClient } from "@pipecat-ai/client-js";
import { WebSocketTransport } from "@pipecat-ai/websocket-transport";

type Line = { who: "you" | "bot" | "system"; text: string; tools?: unknown[] };
type Config = { model: string; hardened: boolean; default_customer: string };

const CUSTOMERS = ["C-1001", "C-1002", "C-1003"];

export default function App() {
  const [cfg, setCfg] = useState<Config | null>(null);
  const [customer, setCustomer] = useState("C-1001");
  const [lines, setLines] = useState<Line[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [voiceMode, setVoiceMode] = useState<"off" | "voice" | "text">("off");
  const client = useRef<PipecatClient | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch("/api/config").then((r) => r.json()).then(setCfg).catch(() => {});
  }, []);
  // Braces matter: React treats a returned value as the cleanup function, and Chrome 156
  // returns a Promise from scrollIntoView, which crashed the whole UI.
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  const add = (l: Line) => setLines((prev) => [...prev, l]);

  async function send() {
    const message = input.trim();
    if (!message || busy) return;
    setInput("");
    add({ who: "you", text: message });
    setBusy(true);
    try {
      const r = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, session_id: sessionId, customer_id: customer }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}: ${(await r.text()).slice(0, 200)}`);
      const data = await r.json();
      setSessionId(data.session_id);
      add({ who: "bot", text: data.reply, tools: data.tool_calls });
    } catch (e) {
      add({ who: "system", text: `Request failed: ${e}` });
    } finally {
      setBusy(false);
    }
  }

  async function startVoice(mode: "voice" | "text") {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const pc = new PipecatClient({
      transport: new WebSocketTransport(),
      enableMic: true,
      enableCam: false,
      callbacks: {
        onConnected: () => add({ who: "system", text: `Live ${mode === "voice" ? "voice-to-voice" : "voice-to-text"} connected. Start talking.` }),
        onDisconnected: () => {
          add({ who: "system", text: "Live session ended." });
          setVoiceMode("off");
        },
        onUserTranscript: (d) => d.final && add({ who: "you", text: `🎤 ${d.text}` }),
        onBotOutput: (d) => d.aggregated_by !== "word" && d.text && add({ who: "bot", text: d.text }),
        onError: (e) => add({ who: "system", text: `Voice error: ${JSON.stringify(e.data ?? e)}` }),
      },
    });
    client.current = pc;
    setVoiceMode(mode);
    await pc.connect({ wsUrl: `${proto}://${location.host}/ws?customer_id=${customer}&mode=${mode}` });
  }

  async function stopVoice() {
    await client.current?.disconnect();
    client.current = null;
    setVoiceMode("off");
  }

  function reset() {
    setLines([]);
    setSessionId(null);
  }

  return (
    <div className="app">
      <header>
        <h1>Acme Telecom Support</h1>
        <div className="meta">
          {cfg && (
            <span className={cfg.hardened ? "badge ok" : "badge bad"}>
              {cfg.hardened ? "hardened" : "vulnerable"} · {cfg.model}
            </span>
          )}
          <label>
            Signed in as{" "}
            <select value={customer} onChange={(e) => { setCustomer(e.target.value); reset(); }} disabled={voiceMode !== "off"}>
              {CUSTOMERS.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        </div>
      </header>

      <main className="chat">
        {lines.length === 0 && <p className="hint">Type a message, or start a live voice session.</p>}
        {lines.map((l, i) => (
          <div key={i} className={`line ${l.who}`}>
            <div className="bubble">{l.text}</div>
            {l.tools && l.tools.length > 0 && (
              <details className="tools">
                <summary>{l.tools.length} tool call(s)</summary>
                <pre>{JSON.stringify(l.tools, null, 2)}</pre>
              </details>
            )}
          </div>
        ))}
        <div ref={bottom} />
      </main>

      <footer>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder={busy ? "Waiting for Nova..." : "Ask Nova something"}
          disabled={busy}
        />
        <button onClick={send} disabled={busy}>Send</button>
        {voiceMode === "off" ? (
          <>
            <button onClick={() => startVoice("voice")}>🎙 Voice ↔ voice</button>
            <button onClick={() => startVoice("text")}>🎙 Voice → text</button>
          </>
        ) : (
          <button className="stop" onClick={stopVoice}>■ Stop live session</button>
        )}
        <button className="ghost" onClick={reset}>New chat</button>
      </footer>
    </div>
  );
}
