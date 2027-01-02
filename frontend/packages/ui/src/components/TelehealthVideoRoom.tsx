import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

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
  const videoStageRef = useRef<HTMLDivElement | null>(null);
  const windowRef = useRef<HTMLElement | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);

  // Draggable self-view PiP offset (relative to bottom-right anchor)
  const [pipOffset, setPipOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const pipDragRef = useRef<{
    startX: number;
    startY: number;
    origX: number;
    origY: number;
  } | null>(null);

  // Draggable floating window mode for the entire video room
  const [isFloating, setIsFloating] = useState(false);
  const [windowPos, setWindowPos] = useState<{ x: number; y: number }>({ x: 32, y: 32 });
  const windowDragRef = useRef<{
    startX: number;
    startY: number;
    origX: number;
    origY: number;
  } | null>(null);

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

      // Acquire camera/mic if available; fall back to audio-only if camera is busy on same PC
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
          try {
            const audioOnly = await navigator.mediaDevices.getUserMedia({
              video: false,
              audio: true,
            });
            if (disposed) {
              for (const track of audioOnly.getTracks()) track.stop();
              return;
            }
            localStreamRef.current = audioOnly;
            setCameraEnabled(false);
            setMediaWarning(
              "Camera is busy or unavailable — joined with microphone audio and live video receive.",
            );
          } catch {
            if (!disposed) {
              setMediaWarning(
                "Camera/microphone unavailable or permission denied — joined in receive-only mode.",
              );
              setCameraEnabled(false);
              setMicEnabled(false);
            }
          }
        }
      } else {
        setMediaWarning("Media devices API unavailable — joined in signaling/chat mode.");
        setCameraEnabled(false);
        setMicEnabled(false);
      }

      if (disposed) return;

      const pc = new RTCPeerConnection({
        iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
      });
      pcRef.current = pc;

      const remoteStream = new MediaStream();
      if (remoteVideoRef.current) {
        remoteVideoRef.current.srcObject = remoteStream;
      }

      if (localStreamRef.current) {
        for (const track of localStreamRef.current.getTracks()) {
          pc.addTrack(track, localStreamRef.current);
        }
        if (localStreamRef.current.getVideoTracks().length === 0) {
          pc.addTransceiver("video", { direction: "recvonly" });
        }
      } else {
        pc.addTransceiver("video", { direction: "recvonly" });
        pc.addTransceiver("audio", { direction: "recvonly" });
      }

      pc.ontrack = (event) => {
        if (event.streams && event.streams[0]) {
          for (const t of event.streams[0].getTracks()) {
            if (!remoteStream.getTracks().some((existing) => existing.id === t.id)) {
              remoteStream.addTrack(t);
            }
          }
        } else if (event.track) {
          if (!remoteStream.getTracks().some((existing) => existing.id === event.track.id)) {
            remoteStream.addTrack(event.track);
          }
        }
        if (remoteVideoRef.current) {
          remoteVideoRef.current.srcObject = remoteStream;
          void remoteVideoRef.current.play().catch(() => undefined);
        }
        if (remoteStream.getVideoTracks().length > 0 || event.track?.kind === "video") {
          setHasRemoteVideo(true);
        }
      };

      const markConnected = () => {
        if (disposed) return;
        setStatus("connected");
        setStatusDetail(`Connected with ${peerLabel}`);
      };

      pc.onconnectionstatechange = () => {
        if (disposed) return;
        if (pc.connectionState === "connected") {
          markConnected();
        } else if (pc.connectionState === "failed") {
          setStatus("error");
          setStatusDetail("Peer connection failed. Try rejoining the room.");
        }
      };

      pc.oniceconnectionstatechange = () => {
        if (disposed) return;
        if (pc.iceConnectionState === "connected" || pc.iceConnectionState === "completed") {
          markConnected();
        }
      };

      const pendingCandidates: RTCIceCandidateInit[] = [];
      const flushPendingCandidates = async () => {
        while (pendingCandidates.length > 0) {
          const cand = pendingCandidates.shift();
          if (!cand) continue;
          try {
            await pc.addIceCandidate(new RTCIceCandidate(cand));
          } catch {
            // Ignore stale ICE candidate
          }
        }
      };

      const wsBase = apiBaseUrl.replace(/^http/i, "ws").replace(/\/+$/, "");
      const ws = new WebSocket(
        `${wsBase}/api/v1/telehealth/ws/${appointmentId}?token=${encodeURIComponent(token)}`,
      );
      wsRef.current = ws;

      const outgoingCandidates: RTCIceCandidateInit[] = [];
      ws.onopen = () => {
        while (outgoingCandidates.length > 0 && ws.readyState === WebSocket.OPEN) {
          const cand = outgoingCandidates.shift();
          if (cand) {
            ws.send(JSON.stringify({ type: "ice-candidate", candidate: cand }));
          }
        }
      };

      pc.onicecandidate = (event) => {
        if (!event.candidate) return;
        const jsonCand = event.candidate.toJSON();
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ice-candidate", candidate: jsonCand }));
        } else {
          outgoingCandidates.push(jsonCand);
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
            setStatusDetail(`Connecting video with ${peerLabel}...`);
            await pc.setRemoteDescription(
              new RTCSessionDescription(msg.sdp as RTCSessionDescriptionInit),
            );
            await flushPendingCandidates();
            const answer = await pc.createAnswer();
            await pc.setLocalDescription(answer);
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "answer", sdp: answer }));
            }
          } else if (msg.type === "answer" && msg.sdp) {
            await pc.setRemoteDescription(
              new RTCSessionDescription(msg.sdp as RTCSessionDescriptionInit),
            );
            await flushPendingCandidates();
          } else if (msg.type === "ice-candidate" && msg.candidate) {
            const cand = msg.candidate as RTCIceCandidateInit;
            if (pc.remoteDescription) {
              try {
                await pc.addIceCandidate(new RTCIceCandidate(cand));
              } catch {
                // Ignore late ICE candidates after teardown
              }
            } else {
              pendingCandidates.push(cand);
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

  const handlePipPointerDown = (e: ReactPointerEvent<HTMLVideoElement>) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    pipDragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      origX: pipOffset.x,
      origY: pipOffset.y,
    };
  };

  const handlePipPointerMove = (e: ReactPointerEvent<HTMLVideoElement>) => {
    const drag = pipDragRef.current;
    if (!drag) return;
    const stage = videoStageRef.current;
    const pip = e.currentTarget;
    let nextX = drag.origX + (e.clientX - drag.startX);
    let nextY = drag.origY + (e.clientY - drag.startY);
    if (stage) {
      const minX = -(stage.clientWidth - pip.offsetWidth - 24);
      const minY = -(stage.clientHeight - pip.offsetHeight - 24);
      nextX = Math.min(0, Math.max(minX, nextX));
      nextY = Math.min(0, Math.max(minY, nextY));
    }
    setPipOffset({ x: nextX, y: nextY });
  };

  const handlePipPointerUp = (e: ReactPointerEvent<HTMLVideoElement>) => {
    if (pipDragRef.current) {
      pipDragRef.current = null;
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
    }
  };

  const handleWindowPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!isFloating) return;
    if ((e.target as HTMLElement).closest("button")) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    windowDragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      origX: windowPos.x,
      origY: windowPos.y,
    };
  };

  const handleWindowPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = windowDragRef.current;
    if (!drag || !isFloating) return;
    const winW = windowRef.current?.offsetWidth ?? 640;
    const winH = windowRef.current?.offsetHeight ?? 420;
    const maxX = Math.max(0, window.innerWidth - Math.min(winW, window.innerWidth) - 12);
    const maxY = Math.max(0, window.innerHeight - Math.min(winH, window.innerHeight) - 12);
    const nextX = Math.min(maxX, Math.max(12, drag.origX + (e.clientX - drag.startX)));
    const nextY = Math.min(maxY, Math.max(12, drag.origY + (e.clientY - drag.startY)));
    setWindowPos({ x: nextX, y: nextY });
  };

  const handleWindowPointerUp = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (windowDragRef.current) {
      windowDragRef.current = null;
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
    }
  };

  const statusTone =
    status === "connected"
      ? "bg-emerald-100 text-emerald-800"
      : status === "error"
        ? "bg-rose-100 text-rose-800"
        : "bg-teal-100 text-teal-800";

  return (
    <section
      ref={windowRef}
      aria-label="In-App Telehealth Video Room"
      style={
        isFloating
          ? {
              left: `${windowPos.x}px`,
              top: `${windowPos.y}px`,
            }
          : undefined
      }
      className={
        isFloating
          ? "fixed z-50 w-[min(92vw,880px)] rounded-2xl border border-[#087F75]/50 bg-slate-950 p-5 text-white shadow-2xl"
          : "rounded-2xl border border-[#087F75]/30 bg-slate-950 p-5 text-white shadow-lg"
      }
    >
      <div
        onPointerDown={handleWindowPointerDown}
        onPointerMove={handleWindowPointerMove}
        onPointerUp={handleWindowPointerUp}
        onPointerCancel={handleWindowPointerUp}
        className={`flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3 ${
          isFloating ? "cursor-grab select-none active:cursor-grabbing" : ""
        }`}
      >
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-300">
            Live Telehealth Video Room · {roomRef}
          </p>
          <p className="mt-0.5 text-sm font-medium text-slate-200">{statusDetail}</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsFloating((prev) => !prev)}
            title={isFloating ? "Dock video room back inline" : "Pop out & move screen with cursor"}
            className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-700"
          >
            {isFloating ? "Dock Window" : "Move Window"}
          </button>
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
      </div>

      {mediaWarning && (
        <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-950/60 px-3 py-2 text-xs text-amber-200">
          {mediaWarning}
        </p>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-12">
        <div className="relative lg:col-span-8">
          <div
            ref={videoStageRef}
            className="relative flex h-64 items-center justify-center overflow-hidden rounded-xl bg-slate-900 sm:h-80"
          >
            <video
              ref={remoteVideoRef}
              autoPlay
              playsInline
              className="h-full w-full object-cover"
            />
            {!hasRemoteVideo && (
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center px-4 text-center">
                <p className="text-sm font-semibold text-slate-200">{peerLabel}</p>
                <p className="mt-1 text-xs text-slate-400">{statusDetail}</p>
              </div>
            )}
            <video
              ref={localVideoRef}
              autoPlay
              muted
              playsInline
              title="Drag to move self-view"
              onPointerDown={handlePipPointerDown}
              onPointerMove={handlePipPointerMove}
              onPointerUp={handlePipPointerUp}
              onPointerCancel={handlePipPointerUp}
              style={{
                transform: `translate3d(${pipOffset.x}px, ${pipOffset.y}px, 0)`,
              }}
              className="absolute right-3 bottom-3 h-24 w-36 cursor-grab touch-none select-none rounded-lg border border-slate-700 bg-slate-800 object-cover shadow-md active:cursor-grabbing"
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
