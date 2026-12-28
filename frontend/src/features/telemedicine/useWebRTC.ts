"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";
import {
  telemedicineService,
  type IceServerConfig,
  type TelemedicineIceConfig,
} from "@/services/telemedicine.service";

export const MAX_RECONNECT_ATTEMPTS = 3;

export type WebRTCConnectionStatus =
  | "idle"
  | "requesting_devices"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected"
  | "failed"
  | "permission_denied"
  | "error";

export interface WebRTCDiagnostics {
  connectionState: string;
  iceConnectionState: string;
  iceGatheringState: string;
  selectedCandidatePairType: string;
  roundTripTimeMs: number | null;
  packetLossCount: number | null;
  packetLossPct: number | null;
  jitterMs: number | null;
  estimatedInboundBitrateKbps: number | null;
  estimatedOutboundBitrateKbps: number | null;
  turnStatus: string;
  stunStatus: string;
  lastUpdatedAt: string | null;
  metricsNote: string;
}

export interface StatsByteSnapshot {
  bytesReceived: number;
  bytesSent: number;
  timestampMs: number;
}

export const INITIAL_DIAGNOSTICS: WebRTCDiagnostics = {
  connectionState: "new",
  iceConnectionState: "new",
  iceGatheringState: "new",
  selectedCandidatePairType: "Unavailable",
  roundTripTimeMs: null,
  packetLossCount: null,
  packetLossPct: null,
  jitterMs: null,
  estimatedInboundBitrateKbps: null,
  estimatedOutboundBitrateKbps: null,
  turnStatus: "NOT CONNECTED",
  stunStatus: "CONFIGURED",
  lastUpdatedAt: null,
  metricsNote: "Estimated browser WebRTC diagnostics; unavailable fields remain unpopulated until media flows.",
};

/**
 * Build WebSocket signaling URL strictly WITHOUT attaching access or signaling tokens in query params.
 * Tokens are delivered separately via Sec-WebSocket-Protocol (`["bearer", token]`).
 */
export function buildSignalingWebSocketUrl(
  apiBase: string,
  sessionId: string,
  pageProtocol: string = "http:",
  pageHost: string = "localhost:3000",
): string {
  const wsProto = pageProtocol === "https:" ? "wss:" : "ws:";
  let wsHost = pageHost;
  try {
    const parsedApi = new URL(apiBase.startsWith("http") ? apiBase : `http://${apiBase}`);
    wsHost = parsedApi.host;
  } catch {
    // Fallback to page host
  }
  return `${wsProto}//${wsHost}/ws/telemedicine/${encodeURIComponent(sessionId)}`;
}

/**
 * Normalize backend-supplied ICE servers safely for RTCPeerConnection.
 */
export function normalizeIceServers(servers?: IceServerConfig[] | null): RTCIceServer[] {
  if (!servers || servers.length === 0) {
    return [{ urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"] }];
  }
  const normalized: RTCIceServer[] = [];
  for (const srv of servers) {
    if (!srv || !srv.urls) continue;
    const entry: RTCIceServer = { urls: srv.urls };
    if (srv.username) entry.username = srv.username;
    if (srv.credential) entry.credential = srv.credential;
    normalized.push(entry);
  }
  return normalized.length > 0
    ? normalized
    : [{ urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"] }];
}

/**
 * Classify getUserMedia errors into deterministic status, fallback capability, and actionable UI messages.
 */
export function classifyMediaPermissionError(err: unknown): {
  status: WebRTCConnectionStatus;
  canFallbackToAudioOnly: boolean;
  message: string;
} {
  const name = typeof err === "object" && err !== null && "name" in err ? String((err as { name: string }).name) : "";
  const rawMsg = typeof err === "object" && err !== null && "message" in err ? String((err as { message: string }).message) : "";

  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return {
      status: "permission_denied",
      canFallbackToAudioOnly: false,
      message:
        "Camera & microphone permissions were denied by your browser. Click the site lock/camera icon in the address bar, allow Camera and Microphone access, then select Retry.",
    };
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return {
      status: "error",
      canFallbackToAudioOnly: true,
      message:
        "No camera or microphone was detected on this device. Connect media hardware or switch to Audio-Only fallback.",
    };
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return {
      status: "error",
      canFallbackToAudioOnly: true,
      message:
        "Camera or microphone is currently locked by another application. Close the conflicting app or try Audio-Only mode.",
    };
  }
  if (name === "OverconstrainedError") {
    return {
      status: "error",
      canFallbackToAudioOnly: true,
      message: "Requested HD video constraints are unsupported by this camera. Retry with standard video or Audio-Only.",
    };
  }
  return {
    status: "error",
    canFallbackToAudioOnly: true,
    message: `Unable to initialize media devices${rawMsg ? `: ${rawMsg}` : "."}`,
  };
}

/**
 * Extract safe WebRTC call diagnostics from RTCStatsReport entries without fabricating unavailable fields.
 */
export function parseWebRTCStatsReport(
  statsIterable: Iterable<any>,
  prevBytes: StatsByteSnapshot | null,
  base: Pick<WebRTCDiagnostics, "connectionState" | "iceConnectionState" | "iceGatheringState" | "turnStatus" | "stunStatus">,
): { diagnostics: WebRTCDiagnostics; nextBytes: StatsByteSnapshot } {
  const entries = Array.from(statsIterable);
  const byId = new Map<string, any>();
  for (const report of entries) {
    if (report && report.id) byId.set(report.id, report);
  }

  let selectedCandidatePairType = "Unavailable";
  let roundTripTimeMs: number | null = null;
  let packetLossCount: number | null = null;
  let totalPacketsReceived = 0;
  let totalPacketsLost = 0;
  let jitterMs: number | null = null;
  let totalBytesReceived = 0;
  let totalBytesSent = 0;
  let latestTs = Date.now();

  for (const report of entries) {
    if (!report) continue;
    if (typeof report.timestamp === "number" && report.timestamp > 0) {
      latestTs = report.timestamp;
    }

    if (
      report.type === "candidate-pair" &&
      (report.state === "succeeded" || report.nominated)
    ) {
      const localCand = report.localCandidateId ? byId.get(report.localCandidateId) : null;
      const remoteCand = report.remoteCandidateId ? byId.get(report.remoteCandidateId) : null;
      const localType = localCand?.candidateType;
      const remoteType = remoteCand?.candidateType;
      if (localType || remoteType) {
        selectedCandidatePairType =
          localType === "relay" || remoteType === "relay"
            ? "relay (TURN)"
            : `${localType || "unknown"} ↔ ${remoteType || "unknown"}`;
      }
      if (typeof report.currentRoundTripTime === "number") {
        roundTripTimeMs = Math.round(report.currentRoundTripTime * 1000);
      }
    } else if (report.type === "remote-inbound-rtp") {
      if (typeof report.roundTripTime === "number" && roundTripTimeMs === null) {
        roundTripTimeMs = Math.round(report.roundTripTime * 1000);
      }
      if (typeof report.jitter === "number") {
        jitterMs = Math.round(report.jitter * 1000 * 10) / 10;
      }
      if (typeof report.packetsLost === "number") {
        totalPacketsLost += Math.max(0, report.packetsLost);
      }
    } else if (report.type === "inbound-rtp") {
      if (typeof report.bytesReceived === "number") {
        totalBytesReceived += report.bytesReceived;
      }
      if (typeof report.packetsReceived === "number") {
        totalPacketsReceived += report.packetsReceived;
      }
      if (typeof report.packetsLost === "number") {
        totalPacketsLost += Math.max(0, report.packetsLost);
      }
      if (typeof report.jitter === "number" && jitterMs === null) {
        jitterMs = Math.round(report.jitter * 1000 * 10) / 10;
      }
    } else if (report.type === "outbound-rtp") {
      if (typeof report.bytesSent === "number") {
        totalBytesSent += report.bytesSent;
      }
    }
  }

  if (totalPacketsLost > 0 || totalPacketsReceived > 0) {
    packetLossCount = totalPacketsLost;
  }
  const packetLossPct =
    totalPacketsReceived + totalPacketsLost > 0
      ? Math.round((totalPacketsLost / (totalPacketsReceived + totalPacketsLost)) * 1000) / 10
      : null;

  let estimatedInboundBitrateKbps: number | null = null;
  let estimatedOutboundBitrateKbps: number | null = null;
  if (prevBytes && latestTs > prevBytes.timestampMs) {
    const elapsedSec = (latestTs - prevBytes.timestampMs) / 1000;
    if (elapsedSec > 0.25) {
      const rxDelta = totalBytesReceived - prevBytes.bytesReceived;
      const txDelta = totalBytesSent - prevBytes.bytesSent;
      if (rxDelta >= 0) {
        estimatedInboundBitrateKbps = Math.round((rxDelta * 8) / elapsedSec / 1000);
      }
      if (txDelta >= 0) {
        estimatedOutboundBitrateKbps = Math.round((txDelta * 8) / elapsedSec / 1000);
      }
    }
  }

  return {
    diagnostics: {
      connectionState: base.connectionState,
      iceConnectionState: base.iceConnectionState,
      iceGatheringState: base.iceGatheringState,
      selectedCandidatePairType,
      roundTripTimeMs,
      packetLossCount,
      packetLossPct,
      jitterMs,
      estimatedInboundBitrateKbps,
      estimatedOutboundBitrateKbps,
      turnStatus: base.turnStatus,
      stunStatus: base.stunStatus,
      lastUpdatedAt: new Date().toISOString(),
      metricsNote: INITIAL_DIAGNOSTICS.metricsNote,
    },
    nextBytes: {
      bytesReceived: totalBytesReceived,
      bytesSent: totalBytesSent,
      timestampMs: latestTs,
    },
  };
}

interface UseWebRTCOptions {
  sessionId: string;
  token: string | null;
  signalingToken?: string | null;
  initialIceServers?: IceServerConfig[];
  userRole: "PATIENT" | "DOCTOR";
  enabled: boolean;
  onCallEnded?: () => void;
}

export function useWebRTC({
  sessionId,
  token,
  signalingToken,
  initialIceServers,
  userRole,
  enabled,
  onCallEnded,
}: UseWebRTCOptions) {
  const [localStream, setLocalStream] = useState<MediaStream | null>(null);
  const [remoteStream, setRemoteStream] = useState<MediaStream | null>(null);
  const [connectionStatus, setConnectionStatus] =
    useState<WebRTCConnectionStatus>("idle");
  const [peerJoined, setPeerJoined] = useState(false);
  const [peerName, setPeerName] = useState<string | null>(null);
  const [isAudioMuted, setIsAudioMuted] = useState(false);
  const [isVideoOff, setIsVideoOff] = useState(false);
  const [audioOnlyFallback, setAudioOnlyFallback] = useState(false);
  const [deviceNotice, setDeviceNotice] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState(0);
  const [diagnostics, setDiagnostics] = useState<WebRTCDiagnostics>(INITIAL_DIAGNOSTICS);

  const pcRef = useRef<RTCPeerConnection | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const pendingCandidatesRef = useRef<RTCIceCandidateInit[]>([]);
  const pingIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const statsIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const reconnectTimerRef = useRef<NodeJS.Timeout | null>(null);
  const attemptIdRef = useRef(0);
  const intentionalCloseRef = useRef(false);
  const reconnectAttemptRef = useRef(0);
  const makingOfferRef = useRef(false);
  const prevBytesRef = useRef<StatsByteSnapshot | null>(null);
  const iceMetaRef = useRef<{ turnStatus: string; stunStatus: string }>({
    turnStatus: "NOT CONNECTED",
    stunStatus: "CONFIGURED",
  });

  const isInitiator = userRole === "DOCTOR";

  const clearTimers = useCallback(() => {
    if (pingIntervalRef.current) {
      clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = null;
    }
    if (statsIntervalRef.current) {
      clearInterval(statsIntervalRef.current);
      statsIntervalRef.current = null;
    }
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, []);

  const cleanup = useCallback(() => {
    attemptIdRef.current += 1;
    clearTimers();

    if (wsRef.current) {
      const ws = wsRef.current;
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      try {
        ws.close(1000, "Client cleanup");
      } catch {
        // ignore
      }
      wsRef.current = null;
    }

    if (pcRef.current) {
      const pc = pcRef.current;
      pc.onicecandidate = null;
      pc.ontrack = null;
      pc.onconnectionstatechange = null;
      pc.oniceconnectionstatechange = null;
      pc.onicegatheringstatechange = null;
      try {
        pc.close();
      } catch {
        // ignore
      }
      pcRef.current = null;
    }

    if (localStreamRef.current) {
      localStreamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // ignore
        }
      });
      localStreamRef.current = null;
    }

    setLocalStream(null);
    setRemoteStream(null);
    setPeerJoined(false);
    pendingCandidatesRef.current = [];
    makingOfferRef.current = false;
    prevBytesRef.current = null;
  }, [clearTimers]);

  const toggleAudio = useCallback(() => {
    if (localStreamRef.current) {
      const audioTracks = localStreamRef.current.getAudioTracks();
      const nextState = !isAudioMuted;
      audioTracks.forEach((track) => {
        track.enabled = !nextState;
      });
      setIsAudioMuted(nextState);
    }
  }, [isAudioMuted]);

  const toggleVideo = useCallback(() => {
    if (localStreamRef.current) {
      const videoTracks = localStreamRef.current.getVideoTracks();
      if (videoTracks.length === 0) return;
      const nextState = !isVideoOff;
      videoTracks.forEach((track) => {
        track.enabled = !nextState;
      });
      setIsVideoOff(nextState);
    }
  }, [isVideoOff]);

  const startSessionInternal = useCallback(
    async (opts?: { audioOnly?: boolean; isAutoReconnect?: boolean }) => {
      const authToken = signalingToken || token;
      if (!enabled || !sessionId || !authToken || typeof window === "undefined") {
        return;
      }

      intentionalCloseRef.current = false;
      const attemptId = attemptIdRef.current + 1;
      cleanup();
      attemptIdRef.current = attemptId;

      if (!opts?.isAutoReconnect) {
        reconnectAttemptRef.current = 0;
        setReconnectAttempt(0);
      }

      setConnectionStatus(opts?.isAutoReconnect ? "reconnecting" : "requesting_devices");
      setErrorMessage(null);
      setDeviceNotice(null);

      // 1. Resolve authorized ICE (STUN/TURN) configuration from server
      let fetchedIceConfig: TelemedicineIceConfig | null = null;
      try {
        fetchedIceConfig = await telemedicineService.iceConfig(sessionId);
      } catch {
        // Fallback to joinInfo.iceServers or default STUN if direct token was used
      }

      if (attemptIdRef.current !== attemptId) return;

      const resolvedIceServers = normalizeIceServers(
        fetchedIceConfig?.iceServers ?? initialIceServers,
      );
      const turnStatus = fetchedIceConfig?.turnStatus || "NOT CONNECTED";
      const stunStatus = fetchedIceConfig?.stunStatus || "CONFIGURED";
      iceMetaRef.current = { turnStatus, stunStatus };

      // 2. Acquire camera + microphone with automatic audio-only fallback when camera is unavailable
      if (!navigator.mediaDevices?.getUserMedia) {
        setConnectionStatus("error");
        setErrorMessage("Browser WebRTC media devices API is unavailable in this environment.");
        return;
      }

      let stream: MediaStream;
      let usingAudioOnly = Boolean(opts?.audioOnly);

      if (usingAudioOnly) {
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: false,
            audio: {
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
            },
          });
          setIsVideoOff(true);
          setAudioOnlyFallback(true);
          setDeviceNotice("Connected in Audio-Only mode (camera disabled).");
        } catch (err: unknown) {
          if (attemptIdRef.current !== attemptId) return;
          const classified = classifyMediaPermissionError(err);
          setConnectionStatus(classified.status);
          setErrorMessage(classified.message);
          return;
        }
      } else {
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: {
              width: { ideal: 1280 },
              height: { ideal: 720 },
              facingMode: "user",
            },
            audio: {
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
            },
          });
          setIsVideoOff(false);
          setAudioOnlyFallback(false);
        } catch (err: unknown) {
          const classified = classifyMediaPermissionError(err);
          if (classified.canFallbackToAudioOnly) {
            try {
              stream = await navigator.mediaDevices.getUserMedia({
                video: false,
                audio: {
                  echoCancellation: true,
                  noiseSuppression: true,
                  autoGainControl: true,
                },
              });
              usingAudioOnly = true;
              setAudioOnlyFallback(true);
              setIsVideoOff(true);
              setDeviceNotice("Camera unavailable or busy — connected automatically in Audio-Only fallback.");
            } catch (audioErr: unknown) {
              if (attemptIdRef.current !== attemptId) return;
              const audioClassified = classifyMediaPermissionError(audioErr);
              setConnectionStatus(audioClassified.status);
              setErrorMessage(audioClassified.message);
              return;
            }
          } else {
            if (attemptIdRef.current !== attemptId) return;
            setConnectionStatus(classified.status);
            setErrorMessage(classified.message);
            return;
          }
        }
      }

      if (attemptIdRef.current !== attemptId) {
        stream.getTracks().forEach((t) => {
          try {
            t.stop();
          } catch {
            // ignore
          }
        });
        return;
      }

      localStreamRef.current = stream;
      setLocalStream(stream);

      // 3. Initialize RTCPeerConnection
      setConnectionStatus(opts?.isAutoReconnect ? "reconnecting" : "connecting");
      const pc = new RTCPeerConnection({
        iceServers: resolvedIceServers,
        iceTransportPolicy: fetchedIceConfig?.iceTransportPolicy ?? "all",
      });
      pcRef.current = pc;

      stream.getTracks().forEach((track) => {
        pc.addTrack(track, stream);
      });

      const remoteMediaStream = new MediaStream();
      pc.ontrack = (event) => {
        if (attemptIdRef.current !== attemptId) return;
        if (event.streams && event.streams[0]) {
          setRemoteStream(event.streams[0]);
        } else if (event.track) {
          remoteMediaStream.addTrack(event.track);
          setRemoteStream(remoteMediaStream);
        }
      };

      const scheduleBoundedReconnect = (reason: string) => {
        if (intentionalCloseRef.current || attemptIdRef.current !== attemptId) return;
        const nextAttempt = reconnectAttemptRef.current + 1;
        if (nextAttempt > MAX_RECONNECT_ATTEMPTS) {
          setConnectionStatus("failed");
          const turnNote =
            iceMetaRef.current.turnStatus !== "CONNECTED"
              ? ` TURN relay is ${iceMetaRef.current.turnStatus} (strict NAT networks may block direct peer connections).`
              : "";
          setErrorMessage(`${reason}${turnNote}`);
          return;
        }
        reconnectAttemptRef.current = nextAttempt;
        setReconnectAttempt(nextAttempt);
        setConnectionStatus("reconnecting");
        setErrorMessage(`Connection interrupted. Attempting recovery (${nextAttempt}/${MAX_RECONNECT_ATTEMPTS})…`);
        const backoffMs = 1500 * Math.pow(2, nextAttempt - 1);
        reconnectTimerRef.current = setTimeout(() => {
          if (!intentionalCloseRef.current && attemptIdRef.current === attemptId) {
            void startSessionInternal({ audioOnly: usingAudioOnly, isAutoReconnect: true });
          }
        }, backoffMs);
      };

      const syncStateFields = () => {
        if (!pcRef.current) return;
        setDiagnostics((prev) => ({
          ...prev,
          connectionState: pcRef.current?.connectionState || "unknown",
          iceConnectionState: pcRef.current?.iceConnectionState || "unknown",
          iceGatheringState: pcRef.current?.iceGatheringState || "unknown",
          turnStatus: iceMetaRef.current.turnStatus,
          stunStatus: iceMetaRef.current.stunStatus,
        }));
      };

      pc.onicegatheringstatechange = () => {
        syncStateFields();
      };

      pc.oniceconnectionstatechange = () => {
        if (!pcRef.current || attemptIdRef.current !== attemptId) return;
        syncStateFields();
        const iceState = pcRef.current.iceConnectionState;
        if (iceState === "connected" || iceState === "completed") {
          reconnectAttemptRef.current = 0;
          setReconnectAttempt(0);
          setConnectionStatus("connected");
          setErrorMessage(null);
        } else if (iceState === "failed") {
          scheduleBoundedReconnect("WebRTC ICE connection failed.");
        }
      };

      pc.onconnectionstatechange = () => {
        if (!pcRef.current || attemptIdRef.current !== attemptId) return;
        syncStateFields();
        const state = pcRef.current.connectionState;
        if (state === "connected") {
          reconnectAttemptRef.current = 0;
          setReconnectAttempt(0);
          setConnectionStatus("connected");
          setErrorMessage(null);
        } else if (state === "disconnected") {
          setConnectionStatus("reconnecting");
        } else if (state === "failed") {
          scheduleBoundedReconnect("WebRTC peer connection failed.");
        }
      };

      // 4. Connect to WebSocket Signaling Gateway using subprotocol auth (NO token in URL)
      const wsUrl = buildSignalingWebSocketUrl(
        API_BASE,
        sessionId,
        window.location.protocol,
        window.location.host,
      );
      const ws = new WebSocket(wsUrl, ["bearer", authToken]);
      wsRef.current = ws;

      pc.onicecandidate = (event) => {
        if (event.candidate && wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(
            JSON.stringify({
              type: "candidate",
              candidate: event.candidate.toJSON(),
            }),
          );
        }
      };

      pingIntervalRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);

      statsIntervalRef.current = setInterval(async () => {
        if (!pcRef.current || pcRef.current.signalingState === "closed") return;
        try {
          const stats = await pcRef.current.getStats();
          const parsed = parseWebRTCStatsReport(stats.values(), prevBytesRef.current, {
            connectionState: pcRef.current.connectionState,
            iceConnectionState: pcRef.current.iceConnectionState,
            iceGatheringState: pcRef.current.iceGatheringState,
            turnStatus: iceMetaRef.current.turnStatus,
            stunStatus: iceMetaRef.current.stunStatus,
          });
          prevBytesRef.current = parsed.nextBytes;
          setDiagnostics(parsed.diagnostics);
        } catch {
          // ignore stats errors on teardown
        }
      }, 3000);

      const flushCandidateBuffer = async () => {
        if (!pcRef.current || pcRef.current.signalingState === "closed" || !pcRef.current.remoteDescription) {
          return;
        }
        while (pendingCandidatesRef.current.length > 0) {
          const cand = pendingCandidatesRef.current.shift();
          if (cand && pcRef.current.remoteDescription) {
            try {
              await pcRef.current.addIceCandidate(new RTCIceCandidate(cand));
            } catch {
              // ignore stale candidate during renegotiation
            }
          }
        }
      };

      const createAndSendOffer = async () => {
        if (!pcRef.current || makingOfferRef.current || pcRef.current.signalingState !== "stable") {
          return;
        }
        try {
          makingOfferRef.current = true;
          const offer = await pcRef.current.createOffer();
          if (pcRef.current.signalingState !== "stable") return;
          await pcRef.current.setLocalDescription(offer);
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "offer", sdp: offer.sdp }));
          }
        } catch (err: any) {
          setErrorMessage(`Offer creation error: ${err?.message || "Negotiation failure"}`);
        } finally {
          makingOfferRef.current = false;
        }
      };

      ws.onmessage = async (event) => {
        if (attemptIdRef.current !== attemptId || !pcRef.current || pcRef.current.signalingState === "closed") {
          return;
        }
        try {
          const data = JSON.parse(event.data);

          if (data.type === "room-info") {
            if (data.peerPresent) {
              setPeerJoined(true);
              if (isInitiator) {
                await createAndSendOffer();
              }
            }
          } else if (data.type === "peer-joined" || data.type === "peer-connected") {
            setPeerJoined(true);
            if (data.userName) setPeerName(data.userName);
            if (isInitiator) {
              await createAndSendOffer();
            }
          } else if (data.type === "offer") {
            await pcRef.current.setRemoteDescription(
              new RTCSessionDescription({ type: "offer", sdp: data.sdp }),
            );
            await flushCandidateBuffer();
            const answer = await pcRef.current.createAnswer();
            await pcRef.current.setLocalDescription(answer);
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: "answer", sdp: answer.sdp }));
            }
          } else if (data.type === "answer") {
            if (pcRef.current.signalingState === "have-local-offer") {
              await pcRef.current.setRemoteDescription(
                new RTCSessionDescription({ type: "answer", sdp: data.sdp }),
              );
              await flushCandidateBuffer();
            }
          } else if (data.type === "candidate" || data.type === "ice-candidate") {
            if (pcRef.current.remoteDescription) {
              await pcRef.current.addIceCandidate(new RTCIceCandidate(data.candidate));
            } else {
              pendingCandidatesRef.current.push(data.candidate);
            }
          } else if (data.type === "ice-restart" && isInitiator) {
            await createAndSendOffer();
          } else if (data.type === "peer-left" || data.type === "peer-disconnected") {
            setPeerJoined(false);
            setRemoteStream(null);
            setConnectionStatus("connecting");
          } else if (data.type === "error") {
            setErrorMessage(data.message);
          }
        } catch (err: any) {
          console.warn("Signaling message handling error:", err?.message || "Unknown");
        }
      };

      ws.onerror = () => {
        if (attemptIdRef.current !== attemptId || intentionalCloseRef.current) return;
        setConnectionStatus("error");
        setErrorMessage("Signaling gateway connection encountered an error.");
      };

      ws.onclose = (event) => {
        if (attemptIdRef.current !== attemptId || intentionalCloseRef.current) return;
        if (event.code === 4401) {
          setConnectionStatus("error");
          setErrorMessage("Authentication failed or signaling session token has expired.");
        } else if (event.code === 4403) {
          setConnectionStatus("permission_denied");
          setErrorMessage(
            "Access denied: You are not an authorized participant in this consultation.",
          );
        } else if (event.code === 4404) {
          setConnectionStatus("error");
          setErrorMessage("Consultation session could not be found.");
        } else if (event.code === 4409) {
          setConnectionStatus("disconnected");
          setErrorMessage("This consultation session is closed, expired, or outside the join window.");
        } else if (event.code !== 1000) {
          scheduleBoundedReconnect("Signaling connection lost unexpectedly.");
        } else {
          setConnectionStatus("disconnected");
        }
      };
    },
    [cleanup, enabled, initialIceServers, isInitiator, sessionId, signalingToken, token],
  );

  const endCall = useCallback(() => {
    intentionalCloseRef.current = true;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      try {
        wsRef.current.send(JSON.stringify({ type: "hangup" }));
      } catch {
        // ignore
      }
    }
    cleanup();
    setConnectionStatus("disconnected");
    if (onCallEnded) onCallEnded();
  }, [cleanup, onCallEnded]);

  useEffect(() => {
    if (enabled && sessionId && (token || signalingToken)) {
      void startSessionInternal();
    }
    return () => {
      intentionalCloseRef.current = true;
      cleanup();
    };
  }, [enabled, sessionId, token, signalingToken, startSessionInternal, cleanup]);

  const retry = useCallback(() => {
    void startSessionInternal({ audioOnly: audioOnlyFallback, isAutoReconnect: false });
  }, [startSessionInternal, audioOnlyFallback]);

  const startAudioOnly = useCallback(() => {
    void startSessionInternal({ audioOnly: true, isAutoReconnect: false });
  }, [startSessionInternal]);

  return {
    localStream,
    remoteStream,
    connectionStatus,
    peerJoined,
    peerName,
    isAudioMuted,
    isVideoOff,
    audioOnlyFallback,
    deviceNotice,
    reconnectAttempt,
    diagnostics,
    errorMessage,
    toggleAudio,
    toggleVideo,
    endCall,
    retry,
    startAudioOnly,
  };
}
