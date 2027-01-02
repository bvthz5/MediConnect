import { useEffect, useRef, useState } from "react";

export interface TelehealthVideoRoomProps {
  appointmentId: number;
  roomRef: string;
  selfRole: "doctor" | "patient";
  peerLabel: string;
  apiBaseUrl: string;
  getAccessToken: () => Promise<string | null>;
  onLeave: () => void;
}

type CallStatus =
  | "connecting"
  | "waiting"
  | "negotiating"
  | "connected"
  | "ended"
  | "error";

interface ChatMessage {
  id: string;
  sender: string;
  text: string;
  timestamp: string;
}

export function TelehealthVideoRoom({
  appointmentId,
  roomRef,
  selfRole,
  peerLabel,
  apiBaseUrl,
  getAccessToken,
  onLeave,
}: TelehealthVideoRoomProps) {
  const localVideoRef = useRef<HTMLVideoElement | null>(null);
  const remoteVideoRef = useRef<HTMLVideoElement | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);

  const [status, setStatus] = useState<CallStatus>("connecting");
  const [statusDetail, setStatusDetail] = useState("Connecting to telehealth room...");
  const [mediaWarning, setMediaWarning] = useState<string | null>(null);
  const [cameraEnabled, setCameraEnabled] = useState(true);
  const [micEnabled, setMicEnabled] = useState(true);
  const [hasRemoteVideo, setHasRemoteVideo] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  useEffect(() => {
    let disposed = false;

    const cleanup = () => {
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
      if (pcRef.current) {
        pcRef.current.close();
        pcRef.current = null;
      }
      if (localStreamRef.current) {
        for (const track of localStreamRef.current.getTracks()) {
          track.stop();
        }
        localStreamRef.current = null;
      }
    };

    const startCall = async () => {
      const token = await getAccessToken();
      if (!token || disposed) {
        if (!disposed) {
          setStatus("error");
          setStatusDetail("Authentication token is required to join the video room.");
        }
        return;
      }

      // Acquire camera/mic if available; degrade gracefully in headless/no-device environments
      if (navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === "function") {
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
          if (disposed) {
            for (const track of stream.getTracks()) track.stop();
            return;
          }
          localStreamRef.current = stream;
          if (localVideoRef.current) {
            localVideoRef.current.srcObject = stream;
          }
        } catch {
          if (!disposed) {
            setMediaWarning(
              "Camera/microphone unavailable or permission denied — joined in receive-only mode.",
            );
            setCameraEnabled(false);
            setMicEnabled(false);
          }
        }
      } else {
        setMediaWarning("Media devices API unavailable — joined in signaling/chat mode.");
        setCameraEnabled(false);
        setMicEnabled(false);
      }

      const pc = new RTCPeerConnection({
        iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
      });
      pcRef.current = pc;

      if (localStreamRef.current) {
        for (const track of localStreamRef.current.getTracks()) {
          pc.addTrack(track, localStreamRef.current);
        }
      }

      pc.ontrack = (event) => {
        const [remoteStream] = event.streams;
        if (remoteStream && remoteVideoRef.current) {
          remoteVideoRef.current.srcObject = remoteStream;
          setHasRemoteVideo(true);
        }
      };

      pc.onconnectionstatechange = () => {
        if (disposed) return;
        if (pc.connectionState === "connected") {
          setStatus("connected");
          setStatusDetail(`Connected with ${peerLabel}`);
        } else if (pc.connectionState === "failed") {
          setStatus("error");
          setStatusDetail("Peer connection failed. Try rejoining the room.");
        }
      };

      const wsBase = apiBaseUrl.replace(/^http/i, "ws").replace(/\/+$/, "");
      const ws = new WebSocket(
        `${wsBase}/api/v1/telehealth/ws/${appointmentId}?token=${encodeURIComponent(token)}`,
      );
      wsRef.current = ws;

      pc.onicecandidate = (event) => {
        if (event.candidate && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ice-candidate", candidate: event.candidate }));
        }
      };

      const createAndSendOffer = async () => {
        setStatus("negotiating");
        setStatusDetail(`Connecting with ${peerLabel}...`);
        const offer = await pc.createOffer({
          offerToReceiveAudio: true,
          offerToReceiveVideo: true,
        });
        await pc.setLocalDescription(offer);
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "offer", sdp: offer }));
        }
      };

      ws.onmessage = async (event) => {
        if (disposed) return;
        try {
          const msg = JSON.parse(String(event.data)) as Record<string, unknown>;
          if (msg.type === "room-state") {
            const peers = Array.isArray(msg.peers) ? msg.peers : [];
            if (peers.length > 0) {
              if (selfRole === "doctor") {
                await createAndSendOffer();
              } else {
                setStatus("negotiating");
                setStatusDetail(`${peerLabel} is in the room. Establishing video...`);
              }
            } else {
              setStatus("waiting");
              setStatusDetail(`Waiting for ${peerLabel} to join...`);
            }
          } else if (msg.type === "peer-joined") {
            if (selfRole === "doctor") {
              await createAndSendOffer();
            } else {
              setStatus("negotiating");
              setStatusDetail(`${peerLabel} joined. Establishing video...`);
            }
          } else if (msg.type === "offer" && msg.sdp) {
            setStatus("negotiating");
            await pc.setRemoteDescription(
              new RTCSessionDescription(msg.sdp as RTCSessionDescriptionInit),
            );
            const answer = await pc.createAnswer();
            await pc.setLocalDescription(answer);
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "answer", sdp: answer }));
            }
            setStatus("connected");
            setStatusDetail(`Connected with ${peerLabel}`);
          } else if (msg.type === "answer" && msg.sdp) {
            await pc.setRemoteDescription(
              new RTCSessionDescription(msg.sdp as RTCSessionDescriptionInit),
            );
            setStatus("connected");
            setStatusDetail(`Connected with ${peerLabel}`);
          } else if (msg.type === "ice-candidate" && msg.candidate) {
            try {
              await pc.addIceCandidate(new RTCIceCandidate(msg.candidate as RTCIceCandidateInit));
            } catch {
              // Ignore late ICE candidates after teardown
            }
          } else if (msg.type === "chat" && typeof msg.text === "string") {
            setMessages((prev) => [
              ...prev,
              {
                id: `${Date.now()}-${Math.random()}`,
                sender: msg.fromRole === "doctor" ? "Doctor" : "Patient",
                text: msg.text as string,
                timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
              },
            ]);
          } else if (msg.type === "peer-left") {
            setHasRemoteVideo(false);
            setStatus("waiting");
            setStatusDetail(`${peerLabel} left the video call.`);
          }
        } catch {
          // Ignore malformed signaling payloads
        }
      };

      ws.onerror = () => {
        if (!disposed) {
          setStatus("error");
          setStatusDetail("Telehealth signaling connection error.");
        }
      };
    };

    void startCall();

    return () => {
      disposed = true;
      cleanup();
    };
  }, [appointmentId, apiBaseUrl, getAccessToken, peerLabel, selfRole]);

  const toggleCamera = () => {
    if (!localStreamRef.current) return;
    const next = !cameraEnabled;
    for (const track of localStreamRef.current.getVideoTracks()) {
      track.enabled = next;
    }
    setCameraEnabled(next);
  };

  const toggleMic = () => {
    if (!localStreamRef.current) return;
    const next = !micEnabled;
    for (const track of localStreamRef.current.getAudioTracks()) {
      track.enabled = next;
    }
    setMicEnabled(next);
  };

  const sendChatMessage = () => {
    const trimmed = chatInput.trim();
    if (!trimmed || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "chat", text: trimmed }));
    setMessages((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${Math.random()}`,
        sender: "You",
        text: trimmed,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      },
    ]);
    setChatInput("");
  };

  const statusTone =
    status === "connected"
      ? "bg-emerald-100 text-emerald-800"
      : status === "error"
        ? "bg-rose-100 text-rose-800"
        : "bg-teal-100 text-teal-800";

  return (
    <section
      aria-label="In-App Telehealth Video Room"
      className="rounded-2xl border border-[#087F75]/30 bg-slate-950 p-5 text-white shadow-lg"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-300">
            Live Telehealth Video Room · {roomRef}
          </p>
          <p className="mt-0.5 text-sm font-medium text-slate-200">{statusDetail}</p>
        </div>
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${statusTone}`}>
          {status === "connected"
            ? "Connected"
            : status === "waiting"
              ? "Waiting for Peer"
              : status === "negotiating"
                ? "Negotiating"
                : status === "error"
                  ? "Connection Error"
                  : "Connecting"}
        </span>
      </div>

      {mediaWarning && (
        <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-950/60 px-3 py-2 text-xs text-amber-200">
          {mediaWarning}
        </p>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-12">
        <div className="relative lg:col-span-8">
          <div className="relative flex h-64 items-center justify-center overflow-hidden rounded-xl bg-slate-900 sm:h-80">
            <video
              ref={remoteVideoRef}
              autoPlay
              playsInline
              className="h-full w-full object-cover"
            />
            {!hasRemoteVideo && (
              <div className="absolute inset-0 flex flex-col items-center justify-center px-4 text-center">
                <p className="text-sm font-semibold text-slate-200">{peerLabel}</p>
                <p className="mt-1 text-xs text-slate-400">{statusDetail}</p>
              </div>
            )}
            <video
              ref={localVideoRef}
              autoPlay
              muted
              playsInline
              className="absolute right-3 bottom-3 h-24 w-36 rounded-lg border border-slate-700 bg-slate-800 object-cover shadow-md"
            />
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={toggleCamera}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-700"
              >
                {cameraEnabled ? "Turn Camera Off" : "Turn Camera On"}
              </button>
              <button
                type="button"
                onClick={toggleMic}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-700"
              >
                {micEnabled ? "Mute Mic" : "Unmute Mic"}
              </button>
            </div>
            <button
              type="button"
              onClick={onLeave}
              className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700"
            >
              End Video Call
            </button>
          </div>
        </div>

        <div className="flex h-64 flex-col rounded-xl border border-slate-800 bg-slate-900 p-3 sm:h-80 lg:col-span-4">
          <p className="border-b border-slate-800 pb-2 text-xs font-semibold text-slate-300">
            In-Call Chat
          </p>
          <div className="mt-2 flex-1 space-y-2 overflow-y-auto pr-1 text-xs">
            {messages.length === 0 ? (
              <p className="text-slate-500">No messages yet.</p>
            ) : (
              messages.map((m) => (
                <div key={m.id} className="rounded-lg bg-slate-800 px-2.5 py-1.5">
                  <p className="text-[10px] font-semibold text-teal-300">
                    {m.sender} · {m.timestamp}
                  </p>
                  <p className="text-slate-100">{m.text}</p>
                </div>
              ))
            )}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendChatMessage();
            }}
            className="mt-2 flex gap-1.5"
          >
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder="Type a message..."
              aria-label="In-call chat message"
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-white placeholder-slate-400 focus:border-teal-400 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-lg bg-[#087F75] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#066B63]"
            >
              Send
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}
