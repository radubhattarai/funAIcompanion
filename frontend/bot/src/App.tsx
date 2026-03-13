import { useState, useEffect, useRef } from "react";

const API = "https://hierarchical-stalagmitical-jon.ngrok-free.dev";

interface ChatMessage {
  sender: "user" | "ai";
  text: string;
  facialExpression?: string;
}

const moodEmoji: Record<string, string> = {
  smile: "😊", sad: "😢", angry: "😤", surprised: "😲", flirty: "😏", default: "",
};

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function App() {
  const [message, setMessage] = useState("");
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatHistory, loading]);

  useEffect(() => {
    const init = async () => {
      const saved = localStorage.getItem("conversation_id");
      if (saved) {
        try {
          const res = await fetch(`${API}/conversation/${saved}`);
          if (res.ok) {
            const data = await res.json();
            setConversationId(saved);
            const restored: ChatMessage[] = data.messages.map(
              (m: { role: string; content: string }) => ({
                sender: m.role === "user" ? ("user" as const) : ("ai" as const),
                text: m.content,
              })
            );
            setChatHistory(
              restored.length > 0
                ? restored
                : [{ sender: "ai", text: "Hey! 💕 I'm Aria. How's your day going?" }]
            );
            return;
          }
        } catch { /* ignore */ }
        localStorage.removeItem("conversation_id");
      }
      try {
        const res = await fetch(`${API}/create-conversation`, { method: "POST" });
        const data = await res.json();
        setConversationId(data.conversation_id);
        localStorage.setItem("conversation_id", data.conversation_id);
        setChatHistory([{ sender: "ai", text: "Hey! 💕 I'm Aria. Tell me, how's your day going?" }]);
      } catch {
        console.error("Backend not reachable");
      }
    };
    if (!conversationId) init();
  }, [conversationId]);

  const startNewChat = async () => {
    if (conversationId) {
      try { await fetch(`${API}/conversation/${conversationId}`, { method: "DELETE" }); } catch { /* */ }
    }
    localStorage.removeItem("conversation_id");
    setConversationId(null);
    setChatHistory([]);
  };

  const sendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!message.trim() || !conversationId) return;
    const text = message;
    setMessage("");
    setChatHistory((h) => [...h, { sender: "user", text }]);
    setLoading(true);
    try {
      const res = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: text, conversation_id: conversationId }),
      });
      if (!res.ok) throw new Error();
      const data = await res.json();
      const msgs: { text: string; facialExpression?: string }[] = data.messages ?? [{ text: data.response }];
      for (let i = 0; i < msgs.length; i++) {
        if (i > 0) await delay(600);
        setChatHistory((h) => [...h, {
          sender: "ai",
          text: msgs[i].text,
          facialExpression: msgs[i].facialExpression || "default",
        }]);
      }
    } catch {
      setChatHistory((h) => [...h, { sender: "ai", text: "Something went wrong... try again? 🙈" }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      height: "100vh", width: "100%",
      background: "linear-gradient(135deg,#4a1942 0%,#1a1a2e 50%,#2d1b4e 100%)",
      display: "flex", flexDirection: "column", alignItems: "center",
      padding: 20, boxSizing: "border-box", overflow: "hidden",
      fontFamily: "system-ui,-apple-system,sans-serif",
    }}>
      <div style={{ textAlign: "center", marginBottom: 12, flexShrink: 0, position: "relative", width: "100%", maxWidth: 700 }}>
        <button onClick={startNewChat} style={{
          position: "absolute", right: 0, top: 10,
          padding: "10px 20px", borderRadius: 50,
          border: "1px solid rgba(255,255,255,.15)", background: "rgba(255,255,255,.08)",
          color: "rgba(255,255,255,.8)", fontSize: 14, cursor: "pointer",
        }}>✨ New Chat</button>
        <div style={{
          width: 80, height: 80, borderRadius: "50%",
          background: "linear-gradient(135deg,#ec4899,#a855f7)",
          display: "flex", alignItems: "center", justifyContent: "center",
          margin: "0 auto 12px", fontSize: 32, color: "white", fontWeight: "bold",
          boxShadow: "0 10px 40px rgba(236,72,153,.4)", position: "relative" as const,
        }}>
          A
          <div style={{
            position: "absolute", bottom: 5, right: 5, width: 18, height: 18,
            background: "#4ade80", borderRadius: "50%", border: "3px solid #1a1a2e",
          }} />
        </div>
        <h1 style={{ color: "white", fontSize: 24, margin: 0, fontWeight: 600 }}>Aria 💕</h1>
        <p style={{ color: "rgba(244,114,182,.7)", fontSize: 16, marginTop: 4 }}>Your companion</p>
      </div>

      <div style={{
        flex: 1, width: "100%", maxWidth: 700,
        background: "rgba(255,255,255,.03)", borderRadius: 30,
        border: "1px solid rgba(255,255,255,.1)",
        display: "flex", flexDirection: "column", overflow: "hidden", minHeight: 0,
      }}>
        <div style={{ flex: 1, overflowY: "auto", padding: 20, display: "flex", flexDirection: "column", gap: 10, minHeight: 0 }}>
          {chatHistory.map((msg, i) => (
            <div key={i} style={{
              display: "flex", justifyContent: msg.sender === "user" ? "flex-end" : "flex-start",
              alignItems: "flex-end", gap: 8, animation: "fadeIn .3s ease-out",
            }}>
              {msg.sender === "ai" && msg.facialExpression && moodEmoji[msg.facialExpression] && (
                <span style={{ fontSize: 20, marginBottom: 4 }}>{moodEmoji[msg.facialExpression]}</span>
              )}
              <div style={{
                maxWidth: "70%", padding: "14px 22px", color: "white", fontSize: 16, lineHeight: 1.6,
                borderRadius: msg.sender === "user" ? "24px 24px 8px 24px" : "24px 24px 24px 8px",
                background: msg.sender === "user"
                  ? "linear-gradient(135deg,#ec4899,#a855f7)"
                  : "rgba(255,255,255,.1)",
                boxShadow: msg.sender === "user" ? "0 4px 20px rgba(236,72,153,.3)" : "none",
                border: msg.sender === "user" ? "none" : "1px solid rgba(255,255,255,.1)",
              }}>
                {msg.text}
              </div>
            </div>
          ))}
          {loading && (
            <div style={{ display: "flex", gap: 6, padding: "10px 18px" }}>
              {[0, 1, 2].map((i) => (
                <div key={i} style={{
                  width: 10, height: 10, borderRadius: "50%", background: "rgba(236,72,153,.6)",
                  animation: `bounce .6s ${i * 0.15}s infinite`,
                }} />
              ))}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={sendMessage} style={{
          padding: "16px 20px", borderTop: "1px solid rgba(255,255,255,.05)",
          background: "rgba(0,0,0,.2)", display: "flex", gap: 12, alignItems: "center", flexShrink: 0,
        }}>
          <input value={message} onChange={(e) => setMessage(e.target.value)}
            placeholder="Say something sweet..."
            style={{
              flex: 1, padding: "12px 20px", borderRadius: 50,
              border: "1px solid rgba(255,255,255,.1)", background: "rgba(255,255,255,.05)",
              color: "white", fontSize: 15, outline: "none",
            }}
          />
          <button type="submit" disabled={loading} style={{
            width: 48, height: 48, borderRadius: "50%",
            background: loading ? "rgba(255,255,255,.1)" : "linear-gradient(135deg,#ec4899,#a855f7)",
            border: "none", color: "white", fontSize: 20, cursor: loading ? "not-allowed" : "pointer",
            display: "flex", alignItems: "center", justifyContent: "center",
          }}>➤</button>
        </form>
      </div>

      <style>{`
        @keyframes fadeIn { from{opacity:0;transform:translateY(8px)} to{opacity:1;transform:translateY(0)} }
        @keyframes bounce { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-6px)} }
        input::placeholder { color:rgba(255,255,255,.35) }
      `}</style>
    </div>
  );
}