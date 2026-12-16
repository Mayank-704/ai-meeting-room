import { useEffect, useRef, useState } from "react";
import "./App.css";

type MeetingMessage = {
  agent: string;
  name: string;
  message: string;
  turn: number;
};

type MessageTarget = "alpha" | "beta" | "both";

const WS_URL = "ws://localhost:8000/ws/meeting";

function App() {
  const [topic, setTopic] = useState(
    "Will artificial intelligence replace software developers?"
  );
  const [moderatorMessage, setModeratorMessage] = useState("");
  const [messages, setMessages] = useState<MeetingMessage[]>([]);
  const [status, setStatus] = useState("idle");
  const [speakingAgent, setSpeakingAgent] = useState("");
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [error, setError] = useState("");

  const socketRef = useRef<WebSocket | null>(null);

  function speak(agent: string, text: string) {
    if (!voiceEnabled || !("speechSynthesis" in window)) {
      return;
    }

    window.speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    const englishVoices = window.speechSynthesis
      .getVoices()
      .filter((voice) => voice.lang.startsWith("en"));

    if (englishVoices.length > 0) {
      const index = agent === "alpha" ? 0 : 1;
      utterance.voice = englishVoices[index % englishVoices.length];
    }

    utterance.rate = 0.95;
    utterance.pitch = agent === "alpha" ? 1.1 : 0.85;
    utterance.onstart = () => setSpeakingAgent(agent);
    utterance.onend = () => setSpeakingAgent("");
    utterance.onerror = () => setSpeakingAgent("");

    window.speechSynthesis.speak(utterance);
  }

  function connectAndStart() {
    if (!topic.trim()) {
      setError("Enter a meeting topic before starting.");
      return;
    }

    setMessages([]);
    setModeratorMessage("");
    setError("");
    setStatus("connecting");

    const socket = new WebSocket(WS_URL);
    socketRef.current = socket;

    socket.onopen = () => {
      socket.send(JSON.stringify({ type: "start", topic: topic.trim() }));
    };

    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data);

      switch (payload.type) {
        case "meeting_started":
          setStatus("running");
          break;

        case "waiting_for_moderator":
          setStatus("waiting_for_moderator");
          break;

        case "agent_thinking":
          setStatus("thinking");
          break;

        case "moderator_message":
          setMessages((previous) => [...previous, payload.data]);
          break;

        case "agent_message": {
          const data = payload.data as MeetingMessage;
          setMessages((previous) => [...previous, data]);
          speak(data.agent, data.message);
          break;
        }

        case "paused":
          setStatus("paused");
          break;

        case "resumed":
          setStatus("running");
          break;

        case "meeting_completed":
          setStatus("completed");
          socket.close();
          break;

        case "error":
          setError(payload.data.message);
          setStatus((current) =>
            current === "connecting" ? "error" : current
          );
          break;
      }
    };

    socket.onerror = () => {
      setError("Unable to connect to the meeting server.");
      setStatus("error");
    };

    socket.onclose = () => {
      setStatus((current) =>
        current === "completed" || current === "error" ? current : "idle"
      );
    };
  }

  function sendControl(type: string) {
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ type }));
    }
  }

  function sendModeratorMessage(target: MessageTarget) {
    const message = moderatorMessage.trim();
    if (!message || status !== "waiting_for_moderator") {
      return;
    }

    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("The meeting connection is not available.");
      return;
    }

    setError("");
    setStatus("thinking");
    setModeratorMessage("");
    socket.send(
      JSON.stringify({
        type: "moderator_message",
        message,
        target
      })
    );
  }

  function callAgent(agent: "alpha" | "beta") {
    if (status !== "waiting_for_moderator") {
      return;
    }

    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("The meeting connection is not available.");
      return;
    }

    setError("");
    setStatus("thinking");
    socket.send(JSON.stringify({ type: "call_agent", agent }));
  }

  function continueMeeting() {
    if (status !== "waiting_for_moderator") {
      return;
    }

    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setError("The meeting connection is not available.");
      return;
    }

    setError("");
    setStatus("thinking");
    socket.send(JSON.stringify({ type: "continue" }));
  }

  function pauseMeeting() {
    window.speechSynthesis.pause();
    sendControl("pause");
  }

  function resumeMeeting() {
    window.speechSynthesis.resume();
    sendControl("resume");
  }

  function stopMeeting() {
    sendControl("stop");
    window.speechSynthesis.cancel();
    setSpeakingAgent("");
    setStatus("completed");
  }

  useEffect(() => {
    return () => {
      window.speechSynthesis.cancel();
      socketRef.current?.close();
    };
  }, []);

  const active = [
    "connecting",
    "running",
    "thinking",
    "waiting_for_moderator",
    "paused"
  ].includes(status);
  const canModerate = status === "waiting_for_moderator";

  return (
    <main className="app">
      <header className="header">
        <div>
          <h1>AI Meeting Room</h1>
          <p>Two agents. You moderate the conversation.</p>
        </div>

        <span className={`status ${status}`}>
          ● {status.replace(/_/g, " ").toUpperCase()}
        </span>
      </header>

      <section className="setup">
        <label htmlFor="meeting-topic">Meeting topic</label>
        <input
          id="meeting-topic"
          value={topic}
          onChange={(event) => setTopic(event.target.value)}
          disabled={active}
          placeholder="Enter a meeting topic..."
        />

        <div className="controls">
          {!active && (
            <button onClick={connectAndStart}>Start Meeting</button>
          )}

          {(status === "running" ||
            status === "thinking" ||
            status === "waiting_for_moderator") && (
            <button className="secondary" onClick={pauseMeeting}>
              Pause
            </button>
          )}

          {status === "paused" && (
            <button onClick={resumeMeeting}>Resume</button>
          )}

          {active && (
            <button className="danger" onClick={stopMeeting}>
              End Meeting
            </button>
          )}

          <label className="voice-toggle">
            <input
              type="checkbox"
              checked={voiceEnabled}
              onChange={(event) => setVoiceEnabled(event.target.checked)}
            />
            Enable agent voices
          </label>
        </div>
      </section>

      {active && (
        <section className="moderator-panel">
          <h2>Moderator controls</h2>
          <p>
            Send a prompt to one or both agents, or call an agent to continue
            the discussion.
          </p>
          <textarea
            value={moderatorMessage}
            onChange={(event) => setModeratorMessage(event.target.value)}
            disabled={!canModerate}
            maxLength={2000}
            placeholder="Add context, ask a question, or redirect the discussion..."
            rows={3}
          />

          <div className="moderator-actions">
            <button
              onClick={() => sendModeratorMessage("alpha")}
              disabled={!canModerate || !moderatorMessage.trim()}
            >
              Send to Alpha
            </button>
            <button
              onClick={() => sendModeratorMessage("beta")}
              disabled={!canModerate || !moderatorMessage.trim()}
            >
              Send to Beta
            </button>
            <button
              className="secondary"
              onClick={() => sendModeratorMessage("both")}
              disabled={!canModerate || !moderatorMessage.trim()}
            >
              Send to Both
            </button>
            <button
              className="secondary"
              onClick={continueMeeting}
              disabled={!canModerate}
            >
              Continue with Next Agent
            </button>
            <button
              className="secondary"
              onClick={() => callAgent("alpha")}
              disabled={!canModerate}
            >
              Call Alpha
            </button>
            <button
              className="secondary"
              onClick={() => callAgent("beta")}
              disabled={!canModerate}
            >
              Call Beta
            </button>
          </div>

          <p className="moderator-hint">
            {status === "thinking"
              ? "An agent is preparing a response..."
              : status === "paused"
                ? "The meeting is paused."
                : status === "waiting_for_moderator"
                  ? "Your turn to moderate."
                  : ""}
          </p>
        </section>
      )}

      <section className="agents">
        <div
          className={`agent alpha ${
            speakingAgent === "alpha" ? "speaking" : ""
          }`}
        >
          <div className="avatar">🤖</div>
          <h2>Agent Alpha</h2>
          <p>Researcher &amp; Solution Designer</p>
          <span>
            {speakingAgent === "alpha" ? "Speaking..." : "Participant"}
          </span>
        </div>

        <div
          className={`agent beta ${
            speakingAgent === "beta" ? "speaking" : ""
          }`}
        >
          <div className="avatar">🤖</div>
          <h2>Agent Beta</h2>
          <p>Critical Thinker &amp; Challenger</p>
          <span>
            {speakingAgent === "beta" ? "Speaking..." : "Participant"}
          </span>
        </div>
      </section>

      <section className="transcript">
        <h2>Meeting Transcript</h2>

        {messages.length === 0 && (
          <p className="empty">
            Start the meeting and send the agents your first prompt.
          </p>
        )}

        {messages.map((item) => (
          <div className="message" key={item.turn}>
            <strong className={item.agent}>{item.name}</strong>
            <p>{item.message}</p>
          </div>
        ))}

        {error && <p className="error">{error}</p>}
      </section>
    </main>
  );
}

export default App;
