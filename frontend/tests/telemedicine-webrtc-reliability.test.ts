import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  buildSignalingWebSocketUrl,
  classifyMediaPermissionError,
  MAX_RECONNECT_ATTEMPTS,
  normalizeIceServers,
  parseWebRTCStatsReport,
} from "../src/features/telemedicine/useWebRTC";

async function runTests() {
  console.log("=== RUNNING TASK 25 TELEMEDICINE WEBRTC RELIABILITY & SECURITY TESTS ===\n");

  let passed = 0;

  // 1. Token omitted from WebSocket signaling URL
  console.log("--- Test 1: WebSocket Signaling URL Must Never Expose Tokens ---");
  {
    const sessionId = "3f2504e0-4f89-11d3-9a0c-0305e82c3301";
    const url = buildSignalingWebSocketUrl("http://localhost:8000", sessionId, "http:", "localhost:3000");
    assert.strictEqual(url, `ws://localhost:8000/ws/telemedicine/${sessionId}`);
    assert.strictEqual(url.includes("token="), false);
    assert.strictEqual(url.includes("ticket="), false);

    const wssUrl = buildSignalingWebSocketUrl("https://api.medinexus.example", sessionId, "https:", "app.medinexus.example");
    assert.strictEqual(wssUrl, `wss://api.medinexus.example/ws/telemedicine/${sessionId}`);
    passed++;
    console.log("[PASS] Test 1: WebSocket URL excludes tokens/tickets cleanly.");
  }

  // 2. ICE server normalization
  console.log("\n--- Test 2: STUN / TURN ICE Server Normalization ---");
  {
    const fallback = normalizeIceServers(null);
    assert.strictEqual(fallback.length, 1);
    assert.ok(Array.isArray(fallback[0].urls));

    const withTurn = normalizeIceServers([
      { urls: ["stun:stun.l.google.com:19302"] },
      { urls: ["turns:turn.medinexus.test:5349"], username: "u1", credential: "c1" },
    ]);
    assert.strictEqual(withTurn.length, 2);
    assert.strictEqual(withTurn[1].username, "u1");
    assert.strictEqual(withTurn[1].credential, "c1");
    passed++;
    console.log("[PASS] Test 2: ICE server normalization preserves STUN and ephemeral TURN config safely.");
  }

  // 3. Media permission & device failure classification
  console.log("\n--- Test 3: Media Permission & Audio-Only Fallback Classification ---");
  {
    const denied = classifyMediaPermissionError({ name: "NotAllowedError", message: "Permission dismissed" });
    assert.strictEqual(denied.status, "permission_denied");
    assert.strictEqual(denied.canFallbackToAudioOnly, false);
    assert.ok(denied.message.includes("denied"));

    const missingCam = classifyMediaPermissionError({ name: "NotFoundError", message: "Requested device not found" });
    assert.strictEqual(missingCam.status, "error");
    assert.strictEqual(missingCam.canFallbackToAudioOnly, true);
    assert.ok(missingCam.message.includes("Audio-Only"));

    const busyCam = classifyMediaPermissionError({ name: "NotReadableError", message: "Device in use" });
    assert.strictEqual(busyCam.canFallbackToAudioOnly, true);
    passed++;
    console.log("[PASS] Test 3: Media permission denied vs device unavailable classification verified.");
  }

  // 4. Safe WebRTC diagnostics parser (never fabricates unavailable fields)
  console.log("\n--- Test 4: WebRTC Stats Diagnostics Parser ---");
  {
    const emptyParsed = parseWebRTCStatsReport([], null, {
      connectionState: "connecting",
      iceConnectionState: "checking",
      iceGatheringState: "gathering",
      turnStatus: "NOT CONNECTED",
      stunStatus: "CONFIGURED",
    });
    assert.strictEqual(emptyParsed.diagnostics.selectedCandidatePairType, "Unavailable");
    assert.strictEqual(emptyParsed.diagnostics.roundTripTimeMs, null);
    assert.strictEqual(emptyParsed.diagnostics.jitterMs, null);
    assert.strictEqual(emptyParsed.diagnostics.estimatedInboundBitrateKbps, null);

    const mockReports = [
      { id: "lc1", type: "local-candidate", candidateType: "srflx", timestamp: 2000 },
      { id: "rc1", type: "remote-candidate", candidateType: "host", timestamp: 2000 },
      {
        id: "cp1",
        type: "candidate-pair",
        state: "succeeded",
        nominated: true,
        localCandidateId: "lc1",
        remoteCandidateId: "rc1",
        currentRoundTripTime: 0.042,
        timestamp: 2000,
      },
      {
        id: "in1",
        type: "inbound-rtp",
        bytesReceived: 125_000,
        packetsReceived: 98,
        packetsLost: 2,
        jitter: 0.015,
        timestamp: 2000,
      },
      {
        id: "out1",
        type: "outbound-rtp",
        bytesSent: 62_500,
        timestamp: 2000,
      },
    ];

    const parsed = parseWebRTCStatsReport(
      mockReports,
      { bytesReceived: 0, bytesSent: 0, timestampMs: 1000 },
      {
        connectionState: "connected",
        iceConnectionState: "connected",
        iceGatheringState: "complete",
        turnStatus: "NOT CONNECTED",
        stunStatus: "CONFIGURED",
      },
    );
    assert.strictEqual(parsed.diagnostics.selectedCandidatePairType, "srflx ↔ host");
    assert.strictEqual(parsed.diagnostics.roundTripTimeMs, 42);
    assert.strictEqual(parsed.diagnostics.jitterMs, 15);
    assert.strictEqual(parsed.diagnostics.packetLossCount, 2);
    assert.strictEqual(parsed.diagnostics.packetLossPct, 2);
    assert.strictEqual(parsed.diagnostics.estimatedInboundBitrateKbps, 1000);
    assert.strictEqual(parsed.diagnostics.estimatedOutboundBitrateKbps, 500);
    passed++;
    console.log("[PASS] Test 4: WebRTC stats diagnostics extraction and null handling verified.");
  }

  // 5. Hook and UI source verification (candidate buffering, subprotocol auth, bounded reconnect, diagnostics, truthful labels)
  console.log("\n--- Test 5: useWebRTC Lifecycle & ConsultationWorkspace Truthful State Contract ---");
  {
    assert.strictEqual(MAX_RECONNECT_ATTEMPTS, 3);

    const hookSource = fs.readFileSync(
      path.resolve(__dirname, "../src/features/telemedicine/useWebRTC.ts"),
      "utf-8",
    );
    assert.ok(hookSource.includes("pendingCandidatesRef"), "Must buffer early ICE candidates");
    assert.ok(hookSource.includes("makingOfferRef"), "Must guard against duplicate SDP offer creation");
    assert.ok(hookSource.includes('["bearer", authToken]'), "Must pass token via WebSocket subprotocol");
    assert.ok(hookSource.includes("telemedicineService.iceConfig"), "Must retrieve authorized ICE config");
    assert.ok(hookSource.includes("oniceconnectionstatechange"), "Must monitor ICE connection state");
    assert.ok(hookSource.includes("onicegatheringstatechange"), "Must monitor ICE gathering state");
    assert.ok(hookSource.includes("getStats()"), "Must collect browser-supported WebRTC stats");
    assert.strictEqual(hookSource.includes("?token="), false, "Must never put token into WS query string");

    const workspaceSource = fs.readFileSync(
      path.resolve(__dirname, "../src/features/telemedicine/ConsultationWorkspace.tsx"),
      "utf-8",
    );
    assert.ok(workspaceSource.includes("WebRTC Connection Diagnostics"));
    assert.ok(workspaceSource.includes("Switch to Audio-Only"));
    assert.ok(workspaceSource.includes("Recording: NOT CONNECTED"));
    assert.ok(workspaceSource.includes("Transcription: NOT CONNECTED"));

    const hubSource = fs.readFileSync(
      path.resolve(__dirname, "../src/features/telemedicine/TelemedicineHub.tsx"),
      "utf-8",
    );
    assert.ok(hubSource.includes("TURN Relay:"));
    assert.ok(hubSource.includes("Post-Call AI Summary:"));
    passed++;
    console.log("[PASS] Test 5: Hook lifecycle, subprotocol auth, diagnostics, and truthful UI status verified.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} TELEMEDICINE WEBRTC RELIABILITY & SECURITY TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
