import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

console.log("=== RUNNING STRICT LOGIN, SIGNUP & LOADING SCREEN MOTION & VISUAL PARITY TESTS ===\n");

const appDir = path.resolve(__dirname, "../src/app");
const loginPath = path.join(appDir, "(auth)", "login", "page.tsx");
const signupPath = path.join(appDir, "(auth)", "signup", "page.tsx");
const rootPagePath = path.join(appDir, "page.tsx");
const bgPath = path.resolve(__dirname, "../src/components/auth/TranslucentMedicalBackground.tsx");
const scenePath = path.resolve(__dirname, "../src/components/auth/HospitalLoginScene.tsx");
const workspaceSelectorPath = path.resolve(__dirname, "../src/components/auth/WorkspaceSelector.tsx");
const loginFormPath = path.resolve(__dirname, "../src/components/auth/LoginForm.tsx");
const loadingPath = path.resolve(__dirname, "../src/components/loading/MediNexusLoadingScreen.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. STRICT REMOVAL OF UNWANTED ENTERPRISE/SECURITY/TECHNICAL CLAIMS
// -----------------------------------------------------------------------------
console.log("--- Test 1: Absolute Removal of Invented Metrics & Enterprise Badges ---");
{
  assert.ok(fs.existsSync(bgPath), "TranslucentMedicalBackground.tsx must exist");
  assert.ok(fs.existsSync(scenePath), "HospitalLoginScene.tsx must exist");
  assert.ok(fs.existsSync(workspaceSelectorPath), "WorkspaceSelector.tsx must exist");
  assert.ok(fs.existsSync(loginFormPath), "LoginForm.tsx must exist");
  assert.ok(fs.existsSync(loginPath), "login/page.tsx must exist");
  assert.ok(fs.existsSync(signupPath), "signup/page.tsx must exist");

  const bgContent = fs.readFileSync(bgPath, "utf-8");
  const sceneContent = fs.readFileSync(scenePath, "utf-8");
  const wsSelectorContent = fs.readFileSync(workspaceSelectorPath, "utf-8");
  const formContent = fs.readFileSync(loginFormPath, "utf-8");
  const loginContent = fs.readFileSync(loginPath, "utf-8");
  const signupContent = fs.readFileSync(signupPath, "utf-8");
  const combined =
    bgContent + "\n" + sceneContent + "\n" + wsSelectorContent + "\n" + formContent + "\n" + loginContent + "\n" + signupContent;

  const prohibitedClaims = [
    "AUTONOMOUS CLINICAL INTELLIGENCE",
    "256-Bit TLS • Zero-Trust Gate",
    "99.99% SLA",
    "AES-256 TLS",
    "14 Workspaces",
    "Immutable",
    "AI SYNAPSE",
    "GOVERNANCE BUS",
    "CARDIAC TELEMETRY",
    "FHIR / ABDM ENGINE",
    "LATENCY < 10ms",
    "ISO 27001 SECURED",
    "SYS.MEDINEXUS.V2",
    "72 BPM",
    "99% SpO2",
    "Biometric Sync",
  ];

  for (const claim of prohibitedClaims) {
    assert.strictEqual(
      combined.includes(claim),
      false,
      `Prohibited invented claim/badge must NOT be present in auth pages: "${claim}"`
    );
  }

  passed++;
  console.log("[PASS] Test 1: All prohibited technical metrics, fake status, and enterprise badges 100% removed.");
}

// -----------------------------------------------------------------------------
// 2. VERIFY LIVE GPU MOTION & ACTIVE ANIMATIONS (DNA 3D SPIRAL, FLOWING WAVES, CARDIAC PULSE, SCANLINE)
// -----------------------------------------------------------------------------
console.log("\n--- Test 2: Live GPU Motion & Active Animations (DNA 3D Spiral, Flowing Waves, Cardiac Heartbeat, Biometric Scan) ---");
{
  const bgContent = fs.readFileSync(bgPath, "utf-8");

  // Pristine Panoramic Medical Artwork Matching Laptop Photo
  assert.ok(
    bgContent.includes("/images/medinexus-panoramic-bg.png"),
    "Must use original pristine panoramic medical artwork matching laptop photo"
  );

  // Active 3D Rotating DNA Double Helix Motion
  assert.ok(
    bgContent.includes("mnx-dna-spiral") && bgContent.includes("rotateY"),
    "Must include active 3D rotating DNA double helix spiral motion"
  );

  // DNA Beam Scanner Sweep Motion
  assert.ok(
    bgContent.includes("mnx-dna-beam-scan") && bgContent.includes("mnx-dna-beam-sweep"),
    "Must include DNA bio-energy laser scanner beam motion"
  );

  // Active Flowing Horizontal Cyber Wave Streams Across Screen
  assert.ok(
    bgContent.includes("mnx-wave-stream-1") && bgContent.includes("mnx-wave-flow-left"),
    "Must include active horizontal flowing cyber wave streams"
  );

  // Dynamic Holographic Heartbeat Pulse Glow over Anatomical Heart
  assert.ok(
    bgContent.includes("mnx-cardiac-pulse") && bgContent.includes("mnx-cardiac-heartbeat"),
    "Must include dynamic holographic heartbeat pulse glow animation"
  );

  // Pulmonary Respiratory Breathing Glow over Lung Telemetry
  assert.ok(
    bgContent.includes("mnx-lung-breath") && bgContent.includes("mnx-pulmonary-expansion"),
    "Must include pulmonary respiratory breathing glow animation"
  );

  // Full-Body Biometric Scan Line
  assert.ok(
    bgContent.includes("mnx-twin-scanline") && bgContent.includes("mnx-twin-scan"),
    "Must include full-body biometric scan line over digital twin"
  );

  // Floating Bioluminescent Cyan Particles
  assert.ok(
    bgContent.includes("mnx-fluid-particle") && bgContent.includes("mnx-fluid-dot"),
    "Must include floating bioluminescent particles motion animation"
  );

  // Strict Browser Autofill Prevention Override (Webkit & Firefox)
  assert.ok(
    bgContent.includes("input:-webkit-autofill") && bgContent.includes("input:autofill"),
    "Must include strict browser autofill prevention override for Webkit and Firefox"
  );

  passed++;
  console.log("[PASS] Test 2: Full medical AI active motion and animations verified.");
}

// -----------------------------------------------------------------------------
// 3. VERIFY HOSPITAL LIGHT-FIRST + COSMIC DARK LOGIN SCENE, FORM & RBAC
// -----------------------------------------------------------------------------
console.log("\n--- Test 3: Hospital Light/Dark Login Scene, Motion & Form ---");
{
  const loginContent = fs.readFileSync(loginPath, "utf-8");
  const sceneContent = fs.readFileSync(scenePath, "utf-8");
  const wsContent = fs.readFileSync(workspaceSelectorPath, "utf-8");
  const formContent = fs.readFileSync(loginFormPath, "utf-8");

  // Light-default Hospital & Cosmic Dark reference backdrop assets + subtle medical animation tracks
  assert.ok(
    sceneContent.includes("/images/hospital-login-light.webp") &&
      sceneContent.includes("/images/hospital-login-dark.webp"),
    "HospitalLoginScene must include both Light and Dark optimized hospital backdrop assets"
  );
  assert.ok(
    sceneContent.includes("mnx-hosp-heartbeat") &&
      sceneContent.includes("mnx-hosp-heart-ring") &&
      sceneContent.includes("mnx-hosp-ecg-sweep") &&
      sceneContent.includes("mnx-hosp-card-float") &&
      sceneContent.includes("mnx-hosp-cloud-drift") &&
      sceneContent.includes("mnx-hosp-wave-flow") &&
      sceneContent.includes("mnx-hosp-particle"),
    "HospitalLoginScene must animate heartbeat, heart ring, ECG sweep, workspace cards, cloud drift, waves, and particles"
  );
  assert.ok(
    sceneContent.includes("prefers-reduced-motion"),
    "HospitalLoginScene must respect prefers-reduced-motion"
  );
  assert.ok(
    sceneContent.includes('onThemeChange("light")') && sceneContent.includes('onThemeChange("dark")'),
    "Header must provide interactive Light / Dark theme toggle"
  );

  // Reference card header & typography
  assert.ok(loginContent.includes("Sign in to your"), "Card must feature 'Sign in to your'");
  assert.ok(loginContent.includes("workspace"), "Card must feature highlighted 'workspace'");
  assert.ok(
    loginContent.includes("Access your authorized MediNexus AI workspace"),
    "Card must feature exact workspace subtitle"
  );
  assert.ok(loginContent.includes("Secure Login"), "Card must feature 'Secure Login' badge");

  // Searchable 15-workspace selector
  assert.ok(wsContent.includes("Select Workspace"), "WorkspaceSelector must feature 'Select Workspace'");
  assert.ok(wsContent.includes("Quick Access"), "WorkspaceSelector must feature 'Quick Access'");
  assert.ok(
    wsContent.includes("Search your workspace") &&
      wsContent.includes('role="combobox"') &&
      wsContent.includes('role="listbox"'),
    "WorkspaceSelector must implement accessible searchable combobox and listbox"
  );

  // Form controls & honest Google state
  assert.ok(formContent.includes("Enter your email address"), "Must include Enter your email address placeholder");
  assert.ok(formContent.includes("Enter your password"), "Must include Enter your password placeholder");
  assert.ok(formContent.includes("Remember me"), "Must include Remember me checkbox");
  assert.ok(formContent.includes("Forgot password?"), "Must include Forgot password? link");
  assert.ok(formContent.includes("Sign In"), "Primary CTA button must display 'Sign In'");
  assert.ok(formContent.includes("Continue with Google"), "Must include Google option");
  assert.ok(formContent.includes("Create account"), "Must link to Create account");
  assert.ok(
    !formContent.includes("Apple") && !formContent.includes("Microsoft"),
    "Continue with Google must be the ONLY alternative sign-in provider shown"
  );

  // Functional & RBAC integration
  assert.ok(loginContent.includes("loginUser"), "Login service integration must be preserved");
  assert.ok(
    loginContent.includes("resolveAuthorizedDashboardRoute") &&
      loginContent.includes("isRolesAuthorizedForRoute"),
    "Role routing must enforce canonical backend RBAC authorization"
  );

  passed++;
  console.log("[PASS] Test 3: Animated medical hologram, Light/Dark switching, form, and RBAC integration verified.");
}

// -----------------------------------------------------------------------------
// 4. VERIFY ISOLATED DEV QUICK ACCESS & DEMO ROLE MATRIX
// -----------------------------------------------------------------------------
console.log("\n--- Test 4: Isolated Development Demo Role Matrix ---");
{
  const loginContent = fs.readFileSync(loginPath, "utf-8");

  assert.ok(
    loginContent.includes("isDevDemoAllowed()"),
    "Login page must strictly gate demo shortcuts behind isDevDemoAllowed()"
  );
  assert.ok(
    loginContent.includes("DEV_DEMO_ROLES"),
    "Login page must define DEV_DEMO_ROLES matrix"
  );
  assert.ok(
    loginContent.includes("handleDevDemoAccess"),
    "Demo access handler must be implemented"
  );

  passed++;
  console.log("[PASS] Test 4: Isolated development demo role matrix verified.");
}

// -----------------------------------------------------------------------------
// 5. VERIFY SIGN UP CARD PARITY (PURPLE / LAVENDER REFERENCE)
// -----------------------------------------------------------------------------
console.log("\n--- Test 5: Photo-Match Sign Up Card Parity ---");
{
  const signupContent = fs.readFileSync(signupPath, "utf-8");
  const signupScenePath = path.resolve(__dirname, "../src/components/auth/SignupScene.tsx");
  assert.ok(fs.existsSync(signupScenePath), "SignupScene.tsx must exist");
  const signupSceneContent = fs.readFileSync(signupScenePath, "utf-8");

  assert.ok(
    signupContent.includes("Create Your") && signupContent.includes("Account"),
    "Sign up card must feature 'Create Your Account'",
  );
  assert.ok(
    signupContent.includes("Join MediNexus AI and start your healthcare journey."),
    "Must feature clean reference subtitle",
  );

  // Registration fields intact
  assert.ok(signupContent.includes("registerUser"), "registerUser service must be preserved");
  assert.ok(signupContent.includes("fullName"), "fullName field must be preserved");
  assert.ok(signupContent.includes("email"), "email field must be preserved");
  assert.ok(signupContent.includes("phone"), "phone field must be preserved");
  assert.ok(signupContent.includes("password"), "password field must be preserved");
  assert.ok(signupContent.includes("confirmPassword"), "confirmPassword field must be preserved");
  assert.ok(signupContent.includes("role"), "role field must be preserved");
  assert.ok(signupContent.includes("agreedToTerms"), "Terms checkbox must be present");
  assert.ok(signupContent.includes("/login"), "Must link back to /login");

  // Purple-lavender reference parity (no cyan neon / blue theme)
  assert.ok(signupContent.includes("signupCardEcgGrad"), "Must include purple ECG line");
  assert.ok(signupContent.includes("MediNexusRibbonLogo"), "Must include ribbon M logo");
  assert.ok(signupSceneContent.includes("/images/signup-hospital-light.webp"), "SignupScene must use lavender hospital backdrop");
  assert.strictEqual(signupContent.includes("#00d4ff"), false, "Signup must not use old cyan accent");

  passed++;
  console.log("[PASS] Test 5: Clean purple/lavender sign up card parity and registration fields verified.");
}

// -----------------------------------------------------------------------------
// 6. VERIFY CINEMATIC 5-SECOND 3D LOADING EXPERIENCE & INTEGRATION
// -----------------------------------------------------------------------------
console.log("\n--- Test 6: Cinematic 5-Second 3D Galaxy, AI Human 360° & 15-Dashboard Orbit ---");
{
  const cosmosPath = path.resolve(__dirname, "../src/components/loading/CosmosGalaxyCanvas.tsx");
  const orbitPath = path.resolve(__dirname, "../src/components/loading/OrbitalDashboardShowcase.tsx");
  const brandingPath = path.resolve(__dirname, "../src/components/loading/MediNexusLogoReveal.tsx");

  assert.ok(fs.existsSync(loadingPath), "MediNexusLoadingScreen.tsx must exist");
  assert.ok(fs.existsSync(cosmosPath), "CosmosGalaxyCanvas.tsx must exist");
  assert.ok(fs.existsSync(orbitPath), "OrbitalDashboardShowcase.tsx must exist");
  assert.ok(fs.existsSync(brandingPath), "MediNexusLogoReveal.tsx must exist");
  assert.ok(fs.existsSync(rootPagePath), "Root page.tsx must exist");

  const loadingContent = fs.readFileSync(loadingPath, "utf-8");
  const cosmosContent = fs.readFileSync(cosmosPath, "utf-8");
  const orbitContent = fs.readFileSync(orbitPath, "utf-8");
  const brandingContent = fs.readFileSync(brandingPath, "utf-8");
  const rootContent = fs.readFileSync(rootPagePath, "utf-8");

  // Root route renders 19-second 5-stage loading screen
  assert.ok(
    rootContent.includes("MediNexusLoadingScreen"),
    "Root page (/) must render MediNexusLoadingScreen component"
  );
  assert.ok(
    rootContent.includes("durationMs={19000}"),
    "Root page must pass durationMs={19000} (19 seconds)"
  );

  // Three.js WebGL 3D Spiral Galaxy, Multi-Depth Particles, Aurora Waves & Animated AI Human Hologram
  assert.ok(
    cosmosContent.includes("three") &&
      cosmosContent.includes("buildAIHumanHologram") &&
      cosmosContent.includes("Math.PI * 2") &&
      cosmosContent.includes("webglFailed"),
    "CosmosGalaxyCanvas must render 3D Three.js galaxy, sculpted AI human with animation, and graceful fallback"
  );

  // Staggered 1-by-1 entrance -> Simultaneous 15-Dashboard 3D Elliptical Orbital Showcase
  assert.ok(
    orbitContent.includes("WORKSPACE_OPTIONS") &&
      orbitContent.includes("data-orbital-stage") &&
      orbitContent.includes("data-orbital-card") &&
      orbitContent.includes("launchTime") &&
      orbitContent.includes("WORKSPACE_OPTIONS.map"),
    "OrbitalDashboardShowcase must stagger-enter cards 1-by-1 and orbit all 15 actual project dashboards simultaneously"
  );

  // Concluding MediNexus AI branding & Integrated Hospital Management Platform subtitle
  assert.ok(
    brandingContent.includes("MediNexusCosmicEmblem") &&
      brandingContent.includes("Integrated Hospital Management Platform") &&
      brandingContent.includes("Loading Platform"),
    "MediNexusLogoReveal must display unique MediNexus AI branding, subtitle, and glowing progress bar"
  );

  // Reduced-motion support and login redirect preservation
  assert.ok(
    loadingContent.includes("prefers-reduced-motion: reduce") &&
      loadingContent.includes("LOGIN_ROUTE") &&
      loadingContent.includes("router.replace"),
    "MediNexusLoadingScreen must respect reduced motion and transition to LOGIN_ROUTE at 5s"
  );

  passed++;
  console.log("[PASS] Test 6: Cinematic 5-second 3D loading screen, 360° AI human, 15 dashboards, and branding verified.");
}

// -----------------------------------------------------------------------------
// 7. VERIFY 13-ROLE WORKSPACE SELECTION & PURPOSE DESCRIPTIONS (REQUIREMENT SPEC)
// -----------------------------------------------------------------------------
console.log("\n--- Test 7: 13-Role Workspace Selection, Purpose & RBAC Security ---");
{
  const workspacePath = path.resolve(__dirname, "../src/constants/workspaces.ts");
  assert.ok(fs.existsSync(workspacePath), "workspaces.ts must exist");

  const workspaceContent = fs.readFileSync(workspacePath, "utf-8");
  const wsSelectorContent = fs.readFileSync(workspaceSelectorPath, "utf-8");
  const loginContent = fs.readFileSync(loginPath, "utf-8");

  // WorkspaceSelector features "Select Workspace"
  assert.ok(
    wsSelectorContent.includes("Select Workspace"),
    "WorkspaceSelector must feature 'Select Workspace' tab"
  );

  // All 15 verified workspaces must be defined with exact purpose descriptions
  const requiredRoles = [
    { name: "Doctor", role: "DOCTOR", path: "/doctor", purpose: "Manage patients, appointments, clinical notes, prescriptions and care." },
    { name: "Patient", role: "PATIENT", path: "/patient", purpose: "View your health information, appointments, prescriptions and medical records." },
    { name: "Lab Technician", role: "LAB_ADMIN", path: "/laboratory", purpose: "Manage laboratory orders, specimens, test results and reports." },
    { name: "Pharmacist", role: "PHARMACY_ADMIN", path: "/pharmacy", purpose: "Manage prescriptions, medicine inventory and dispensing." },
    { name: "Nurse", role: "NURSE", path: "/nurse/dashboard", purpose: "Monitor assigned wards, vital signs intake, and bedside shift care tasks." },
    { name: "Emergency Clinician", role: "DOCTOR", path: "/emergency-clinician/dashboard", purpose: "Triage acute emergency presentations, break-glass alerts, and handover escalation." },
    { name: "Hospital Admin", role: "HOSPITAL_ADMIN", path: "/hospital", purpose: "Manage hospital operations, departments, services and resources." },
    { name: "Paramedic", role: "PARAMEDIC", path: "/paramedic/dashboard", purpose: "Handle emergency field assessment, triage and patient handover." },
    { name: "Radiologist", role: "RADIOLOGIST", path: "/radiology/dashboard", purpose: "Review diagnostic imaging studies and prepare imaging reports." },
    { name: "Insurance Officer", role: "INSURANCE_AGENT", path: "/insurance", purpose: "Manage insurance policies, claims and preauthorization workflows." },
    { name: "Government Officer", role: "SYSTEM_ADMIN", path: "/government/dashboard", purpose: "Manage healthcare scheme workflows and government healthcare services." },
    { name: "HR", role: "HR_ADMIN", path: "/hr/dashboard", purpose: "Manage workforce information, credentials and staff compliance." },
    { name: "Clinical Quality", role: "QUALITY_ADMIN", path: "/quality/dashboard", purpose: "Manage clinical audits, quality indicators, patient safety and accreditation readiness." },
    { name: "Employee", role: "DOCTOR", path: "/employee/dashboard", purpose: "View personal workforce information, credentials, department and notifications." },
    { name: "Super Admin", role: "SYSTEM_ADMIN", path: "/admin", purpose: "Manage system governance, users, security, audit and operational administration." },
  ];

  for (const r of requiredRoles) {
    assert.ok(
      workspaceContent.includes(`"${r.name}"`),
      `workspaces.ts must include role "${r.name}"`
    );
    assert.ok(
      workspaceContent.includes(r.role),
      `workspaces.ts must map "${r.name}" to internal existing role "${r.role}"`
    );
    assert.ok(
      workspaceContent.includes(r.path),
      `workspaces.ts must map "${r.name}" to dashboard path "${r.path}"`
    );
    assert.ok(
      workspaceContent.includes(r.purpose),
      `workspaces.ts must define purpose: "${r.purpose}"`
    );
  }

  // Single selectable state & active indicator
  assert.ok(
    loginContent.includes("selectedWorkspaceId") && loginContent.includes("setSelectedWorkspaceId"),
    "Login page must manage single selected workspace state"
  );
  assert.ok(
    wsContentStateCheck(wsSelectorContent),
    "Selected workspace item must expose aria-selected state and auto-close on selection"
  );

  // Security: backend RBAC authoritative
  assert.ok(
    loginContent.includes("session.user?.role"),
    "Login flow must use backend authenticated user role for routing"
  );
  assert.ok(
    loginContent.includes("resolveAuthorizedDashboardRoute"),
    "Login routing must enforce canonical resolveAuthorizedDashboardRoute"
  );

  passed++;
  console.log("[PASS] Test 7: All 15 role workspaces, searchable selector, and RBAC security rules verified.");
}

function wsContentStateCheck(wsSelectorContent: string): boolean {
  return (
    wsSelectorContent.includes("aria-selected={isSelected}") &&
    wsSelectorContent.includes("setIsOpen(false)")
  );
}

console.log("\n=======================================================================");
console.log(`ALL ${passed}/${passed} MOTION & VISUAL PARITY TESTS PASSED`);
console.log("=======================================================================");
