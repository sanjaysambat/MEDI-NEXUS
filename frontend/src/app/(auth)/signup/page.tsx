"use client";

import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  Check,
  ChevronDown,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Phone,
  UserPlus,
  UserRound,
  Users,
  X,
} from "lucide-react";
import { Suspense, useEffect, useId, useRef, useState } from "react";
import { registerUser } from "@/services/auth.service";
import {
  MediNexusRibbonLogo,
  SignupScene,
  type SignupTheme,
} from "@/components/auth/SignupScene";

// ─── Types (Only roles permitted by backend PUBLIC_ROLES) ─────────────────────

type SelectableRole = "" | "PATIENT" | "DOCTOR";

interface FormState {
  fullName: string;
  email: string;
  phone: string;
  role: SelectableRole;
  password: string;
  confirmPassword: string;
  agreedToTerms: boolean;
}

interface FieldErrors {
  fullName?: string;
  email?: string;
  phone?: string;
  role?: string;
  password?: string;
  confirmPassword?: string;
  agreedToTerms?: string;
}

// ─── Password Strength Helper (Strictly Violet/Lavender Palette) ──────────────

function getPasswordStrength(pw: string): { score: number; label: string } {
  if (pw.length === 0) return { score: 0, label: "" };
  let score = 0;
  if (pw.length >= 10) score++;
  if (pw.length >= 14) score++;
  if (/[A-Z]/.test(pw)) score++;
  if (/[0-9]/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  if (score <= 2) return { score, label: "Weak" };
  if (score <= 3) return { score, label: "Fair" };
  if (score <= 4) return { score, label: "Good" };
  return { score, label: "Strong" };
}

// ─── Field Validation ─────────────────────────────────────────────────────────

function validateField(
  name: keyof FieldErrors,
  form: FormState,
): string {
  switch (name) {
    case "fullName": {
      const val = form.fullName.trim();
      if (!val) return "Full name is required.";
      if (val.length < 2) return "Name must be at least 2 characters.";
      if (val.length > 200) return "Name is too long.";
      return "";
    }
    case "email":
      if (!form.email.trim()) return "Email address is required.";
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
        return "Enter a valid email address.";
      }
      return "";
    case "phone":
      if (form.phone.trim() && !/^[+]?[\d\s\-()]{7,20}$/.test(form.phone.trim())) {
        return "Enter a valid phone number.";
      }
      return "";
    case "role":
      if (form.role !== "PATIENT" && form.role !== "DOCTOR") {
        return "Please select your role (Patient or Doctor).";
      }
      return "";
    case "password":
      if (!form.password) return "Password is required.";
      if (form.password.length < 10) return "Password must be at least 10 characters.";
      if (form.password.length > 128) return "Password is too long.";
      return "";
    case "confirmPassword":
      if (!form.confirmPassword) return "Please confirm your password.";
      if (form.confirmPassword !== form.password) return "Passwords do not match.";
      return "";
    case "agreedToTerms":
      if (!form.agreedToTerms) {
        return "You must agree to the Terms of Service and Privacy Policy.";
      }
      return "";
    default:
      return "";
  }
}

function FieldErrorText({
  id,
  error,
  touched,
  isDark,
}: {
  id: string;
  error?: string;
  touched?: boolean;
  isDark: boolean;
}) {
  if (!touched || !error) return null;
  return (
    <p
      id={`${id}-error`}
      role="alert"
      className={`px-3 pt-1 text-[11px] font-medium ${
        isDark ? "text-[#C8A2FF]" : "text-[#4B0082]"
      }`}
    >
      {error}
    </p>
  );
}

// ─── Sign-Up Card Content ─────────────────────────────────────────────────────

function SignupContent() {
  const router = useRouter();
  const uid = useId();
  const prefersReduced = useReducedMotion();

  const [theme, setTheme] = useState<SignupTheme>("light");
  const isDark = theme === "dark";

  const [form, setForm] = useState<FormState>({
    fullName: "",
    email: "",
    phone: "",
    role: "",
    password: "",
    confirmPassword: "",
    agreedToTerms: true,
  });

  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [touched, setTouched] = useState<Partial<Record<keyof FieldErrors, boolean>>>({});
  const [serverError, setServerError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [roleOpen, setRoleOpen] = useState(false);
  const roleBoxRef = useRef<HTMLDivElement>(null);
  const [legalDialog, setLegalDialog] = useState<"terms" | "privacy" | null>(null);

  useEffect(() => {
    if (!roleOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (roleBoxRef.current && !roleBoxRef.current.contains(e.target as Node)) {
        setRoleOpen(false);
        setTouched((prev) => ({ ...prev, role: true }));
        const err = validateField("role", form);
        setFieldErrors((prev) => ({ ...prev, role: err || undefined }));
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRoleOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [roleOpen, form]);

  function updateField<K extends keyof FormState>(name: K, value: FormState[K]) {
    const updated = { ...form, [name]: value };
    setForm(updated);

    if (touched[name as keyof FieldErrors]) {
      const err = validateField(name as keyof FieldErrors, updated);
      setFieldErrors((prev) => ({ ...prev, [name]: err || undefined }));
    }
    if (name === "password" && touched.confirmPassword) {
      const confirmErr = validateField("confirmPassword", updated);
      setFieldErrors((prev) => ({ ...prev, confirmPassword: confirmErr || undefined }));
    }
  }

  function handleBlur(name: keyof FieldErrors) {
    setTouched((prev) => ({ ...prev, [name]: true }));
    const err = validateField(name, form);
    setFieldErrors((prev) => ({ ...prev, [name]: err || undefined }));
  }

  function validateAll(): boolean {
    const keys: (keyof FieldErrors)[] = [
      "fullName",
      "email",
      "phone",
      "role",
      "password",
      "confirmPassword",
      "agreedToTerms",
    ];
    const nextErrors: FieldErrors = {};
    const nextTouched: Partial<Record<keyof FieldErrors, boolean>> = {};
    for (const k of keys) {
      nextTouched[k] = true;
      const err = validateField(k, form);
      if (err) nextErrors[k] = err;
    }
    setTouched(nextTouched);
    setFieldErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setServerError("");

    if (!validateAll()) return;

    setIsSubmitting(true);
    try {
      await registerUser({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim() || undefined,
        role: form.role as "PATIENT" | "DOCTOR",
      });
      router.push("/login?registered=1");
    } catch (err) {
      setServerError(
        err instanceof Error
          ? err.message
          : "Registration failed. Please verify your details and try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  const pwStrength = getPasswordStrength(form.password);

  function inputClass(name: keyof FieldErrors, extraPadRight = "pr-4") {
    const hasError = Boolean(touched[name] && fieldErrors[name]);
    if (isDark) {
      return `w-full rounded-full border pl-10 ${extraPadRight} py-2.5 text-[13px] text-[#FFFFFF] placeholder:text-[#C8A2FF]/75 transition-all duration-200 focus:outline-none focus:ring-2 ${
        hasError
          ? "border-[#9400FF] bg-[#4B0082]/40 focus:ring-[#9400FF]/40"
          : "border-[#C8A2FF]/35 bg-[#17132B]/70 hover:border-[#C8A2FF]/70 focus:border-[#9400FF] focus:bg-[#17132B]/90 focus:ring-[#9400FF]/35 focus:shadow-[0_0_16px_rgba(148,0,255,0.35)]"
      }`;
    }
    return `w-full rounded-full border pl-10 ${extraPadRight} py-2.5 text-[13px] text-[#17132B] placeholder:text-[#17132B]/65 transition-all duration-200 focus:outline-none focus:ring-2 ${
      hasError
        ? "border-[#7000D8] bg-[#EDE2FF]/90 focus:ring-[#7000D8]/30"
        : "border-[#C8A2FF]/65 bg-[#EDE2FF]/75 hover:border-[#9400FF]/70 focus:border-[#7000D8] focus:bg-[#FFFFFF]/95 focus:ring-[#9400FF]/25 focus:shadow-[0_0_16px_rgba(148,0,255,0.22)]"
    }`;
  }

  return (
    <SignupScene theme={theme} onThemeChange={setTheme}>
      <motion.div
        initial={prefersReduced ? false : { opacity: 0, y: 18, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
        className={`relative w-full max-w-[465px] lg:w-[465px] xl:w-[490px] rounded-[30px] border-2 px-6 py-6 sm:px-8 sm:py-7 backdrop-blur-2xl transition-colors duration-300 ${
          isDark
            ? "border-[#C8A2FF]/55 bg-[#17132B]/80 text-[#FFFFFF] shadow-[0_22px_65px_rgba(75,0,130,0.6),0_0_45px_rgba(148,0,255,0.35),inset_0_0_24px_rgba(200,162,255,0.16)]"
            : "border-[#FFFFFF]/90 bg-[#FFFFFF]/75 text-[#17132B] shadow-[0_22px_65px_rgba(112,0,216,0.25),0_0_45px_rgba(148,0,255,0.22),inset_0_0_28px_rgba(255,255,255,0.85)]"
        }`}
      >
        {/* Subtle Inner Luminous Glass Rim */}
        <div
          className={`pointer-events-none absolute inset-2.5 rounded-[22px] border ${
            isDark ? "border-[#C8A2FF]/15" : "border-[#FFFFFF]/65"
          }`}
          aria-hidden="true"
        />

        {/* 1. Card Brand Header: Ribbon M + MediNexus AI */}
        <div className="relative flex items-center justify-center gap-2">
          <MediNexusRibbonLogo className="h-7 w-10" />
          <span className="text-[20px] font-extrabold tracking-tight leading-none">
            <span className={isDark ? "text-[#FFFFFF]" : "text-[#17132B]"}>MediNexus </span>
            <span className={isDark ? "text-[#C8A2FF]" : "text-[#7000D8]"}>AI</span>
          </span>
        </div>

        {/* 2 & 3. Card Heading + Subtitle */}
        <div className="relative mt-2.5 text-center">
          <h1 className="text-[24px] sm:text-[26px] font-extrabold tracking-tight leading-tight">
            <span className={isDark ? "text-[#FFFFFF]" : "text-[#17132B]"}>Create Your </span>
            <span className={isDark ? "text-[#C8A2FF]" : "text-[#7000D8]"}>Account</span>
          </h1>
          <p
            className={`mt-1 text-[12.5px] font-medium ${
              isDark ? "text-[#EDE2FF]/85" : "text-[#17132B]/80"
            }`}
          >
            Join MediNexus AI and start your healthcare journey.
          </p>
        </div>

        {/* 4. Decorative Purple ECG Line with Central Heart Emblem */}
        <div className="relative my-3 flex items-center justify-center" aria-hidden="true">
          <svg viewBox="0 0 380 34" className="h-8 w-full overflow-visible">
            <defs>
              <linearGradient id="signupCardEcgGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#C8A2FF" stopOpacity="0.2" />
                <stop offset="30%" stopColor="#7000D8" stopOpacity="0.95" />
                <stop offset="50%" stopColor="#9400FF" stopOpacity="1" />
                <stop offset="70%" stopColor="#7000D8" stopOpacity="0.95" />
                <stop offset="100%" stopColor="#C8A2FF" stopOpacity="0.2" />
              </linearGradient>
            </defs>
            {/* Base ECG line */}
            <path
              d="M12 17 H126 L133 17 L138 7 L144 27 L150 10 L155 21 L160 17 H220 L225 17 L230 7 L236 27 L242 10 L247 21 L252 17 H368"
              fill="none"
              stroke="url(#signupCardEcgGrad)"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            {/* Animated traveling pulse stroke */}
            {!prefersReduced && (
              <motion.path
                d="M12 17 H126 L133 17 L138 7 L144 27 L150 10 L155 21 L160 17 H220 L225 17 L230 7 L236 27 L242 10 L247 21 L252 17 H368"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="2"
                strokeLinecap="round"
                strokeDasharray="48 340"
                animate={{ strokeDashoffset: [388, 0] }}
                transition={{ duration: 3.2, repeat: Infinity, ease: "linear" }}
                opacity="0.75"
              />
            )}
          </svg>

          {/* Center Purple Heart Emblem */}
          <motion.div
            animate={prefersReduced ? undefined : { scale: [1, 1.07, 1] }}
            transition={{ duration: 2.8, repeat: Infinity, ease: "easeInOut" }}
            className="absolute flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-[#9400FF] to-[#4B0082] shadow-[0_4px_14px_rgba(112,0,216,0.45)] ring-2 ring-[#FFFFFF]"
          >
            <svg viewBox="0 0 24 24" className="h-4.5 w-4.5">
              <path
                d="M12 20.5C12 20.5 4.5 15.2 4.5 9.8C4.5 7 6.7 5 9.2 5C10.7 5 11.6 5.8 12 6.8C12.4 5.8 13.3 5 14.8 5C17.3 5 19.5 7 19.5 9.8C19.5 15.2 12 20.5 12 20.5Z"
                fill="#FFFFFF"
              />
              <path
                d="M7.5 11.5 H9.8 L10.9 9 L12.3 14 L13.6 10.2 L14.5 11.5 H16.5"
                fill="none"
                stroke="#7000D8"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </motion.div>
        </div>

        {/* Server Error Alert */}
        <AnimatePresence>
          {serverError && (
            <motion.div
              role="alert"
              initial={prefersReduced ? false : { opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className={`mb-3 flex items-start gap-2 rounded-2xl border px-3.5 py-2.5 text-xs ${
                isDark
                  ? "border-[#9400FF]/60 bg-[#4B0082]/45 text-[#EDE2FF]"
                  : "border-[#7000D8]/40 bg-[#EDE2FF] text-[#4B0082]"
              }`}
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{serverError}</span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Registration Form */}
        <form
          onSubmit={onSubmit}
          noValidate
          aria-label="Create account form"
          className="relative space-y-2.5"
        >
          {/* 5. Full name */}
          <div>
            <label htmlFor={`${uid}-fullName`} className="sr-only">
              Full name
            </label>
            <div className="relative">
              <UserRound
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <input
                id={`${uid}-fullName`}
                name="fullName"
                type="text"
                autoComplete="name"
                value={form.fullName}
                onChange={(e) => updateField("fullName", e.target.value)}
                onBlur={() => handleBlur("fullName")}
                placeholder="Full name"
                className={inputClass("fullName")}
                aria-describedby={
                  touched.fullName && fieldErrors.fullName ? `${uid}-fullName-error` : undefined
                }
                aria-invalid={Boolean(touched.fullName && fieldErrors.fullName)}
                required
              />
            </div>
            <FieldErrorText
              id={`${uid}-fullName`}
              error={fieldErrors.fullName}
              touched={touched.fullName}
              isDark={isDark}
            />
          </div>

          {/* 6. Email address */}
          <div>
            <label htmlFor={`${uid}-email`} className="sr-only">
              Email address
            </label>
            <div className="relative">
              <Mail
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <input
                id={`${uid}-email`}
                name="email"
                type="email"
                autoComplete="email"
                value={form.email}
                onChange={(e) => updateField("email", e.target.value)}
                onBlur={() => handleBlur("email")}
                placeholder="Email address"
                className={inputClass("email")}
                aria-describedby={
                  touched.email && fieldErrors.email ? `${uid}-email-error` : undefined
                }
                aria-invalid={Boolean(touched.email && fieldErrors.email)}
                required
              />
            </div>
            <FieldErrorText
              id={`${uid}-email`}
              error={fieldErrors.email}
              touched={touched.email}
              isDark={isDark}
            />
          </div>

          {/* 7. Phone number (Optional) */}
          <div>
            <label htmlFor={`${uid}-phone`} className="sr-only">
              Phone number (Optional)
            </label>
            <div className="relative">
              <Phone
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <input
                id={`${uid}-phone`}
                name="phone"
                type="tel"
                autoComplete="tel"
                value={form.phone}
                onChange={(e) => updateField("phone", e.target.value)}
                onBlur={() => handleBlur("phone")}
                placeholder="Phone number (Optional)"
                className={inputClass("phone")}
                aria-describedby={
                  touched.phone && fieldErrors.phone ? `${uid}-phone-error` : undefined
                }
                aria-invalid={Boolean(touched.phone && fieldErrors.phone)}
              />
            </div>
            <FieldErrorText
              id={`${uid}-phone`}
              error={fieldErrors.phone}
              touched={touched.phone}
              isDark={isDark}
            />
          </div>

          {/* 8. Role Selection Dropdown (Only backend-supported PATIENT / DOCTOR) */}
          <div ref={roleBoxRef} className="relative">
            <label htmlFor={`${uid}-role`} className="sr-only">
              Select your role
            </label>
            <div className="relative">
              <Users
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <button
                id={`${uid}-role`}
                type="button"
                role="combobox"
                aria-controls={`${uid}-role-listbox`}
                aria-expanded={roleOpen}
                aria-haspopup="listbox"
                aria-describedby={
                  touched.role && fieldErrors.role ? `${uid}-role-error` : undefined
                }
                aria-invalid={Boolean(touched.role && fieldErrors.role)}
                onClick={() => setRoleOpen((v) => !v)}
                className={`${inputClass("role", "pr-10")} flex items-center justify-between text-left cursor-pointer`}
              >
                <span
                  className={
                    form.role
                      ? isDark
                        ? "text-[#FFFFFF]"
                        : "text-[#17132B]"
                      : isDark
                        ? "text-[#C8A2FF]/75"
                        : "text-[#17132B]/65"
                  }
                >
                  {form.role === "PATIENT"
                    ? "Patient"
                    : form.role === "DOCTOR"
                      ? "Doctor"
                      : "Select your role"}
                </span>
              </button>
              <ChevronDown
                className={`pointer-events-none absolute right-3.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-transform duration-200 ${
                  roleOpen ? "rotate-180" : ""
                } ${isDark ? "text-[#C8A2FF]" : "text-[#17132B]/75"}`}
                aria-hidden="true"
              />
            </div>

            <AnimatePresence>
              {roleOpen && (
                <motion.ul
                  id={`${uid}-role-listbox`}
                  role="listbox"
                  aria-label="Account role options"
                  initial={prefersReduced ? false : { opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.15 }}
                  className={`absolute left-0 right-0 z-30 mt-1.5 overflow-hidden rounded-2xl border p-1 shadow-[0_14px_34px_rgba(75,0,130,0.28)] backdrop-blur-xl ${
                    isDark
                      ? "border-[#C8A2FF]/45 bg-[#17132B]/95 text-[#FFFFFF]"
                      : "border-[#C8A2FF] bg-[#FFFFFF]/95 text-[#17132B]"
                  }`}
                >
                  {(
                    [
                      { value: "PATIENT", label: "Patient", desc: "Health records, lab reports, prescriptions & appointments" },
                      { value: "DOCTOR", label: "Doctor", desc: "Consultations, digital prescriptions & clinical workflows" },
                    ] as const
                  ).map((opt) => {
                    const selected = form.role === opt.value;
                    return (
                      <li
                        key={opt.value}
                        role="option"
                        aria-selected={selected}
                        onClick={() => {
                          setTouched((prev) => ({ ...prev, role: true }));
                          updateField("role", opt.value);
                          setRoleOpen(false);
                        }}
                        className={`flex cursor-pointer items-center justify-between rounded-xl px-3.5 py-2 text-xs transition ${
                          selected
                            ? isDark
                              ? "bg-[#7000D8] text-[#FFFFFF]"
                              : "bg-[#EDE2FF] text-[#4B0082]"
                            : isDark
                              ? "hover:bg-[#4B0082]/60"
                              : "hover:bg-[#EDE2FF]/70"
                        }`}
                      >
                        <div>
                          <p className="font-semibold">{opt.label}</p>
                          <p className={`text-[10.5px] ${isDark ? "text-[#C8A2FF]/80" : "text-[#17132B]/65"}`}>
                            {opt.desc}
                          </p>
                        </div>
                        {selected && <Check className="h-3.5 w-3.5 shrink-0 text-[#7000D8]" aria-hidden="true" />}
                      </li>
                    );
                  })}
                </motion.ul>
              )}
            </AnimatePresence>

            <FieldErrorText
              id={`${uid}-role`}
              error={fieldErrors.role}
              touched={touched.role}
              isDark={isDark}
            />
          </div>

          {/* 9. Password (Min. 10 chars) */}
          <div>
            <label htmlFor={`${uid}-password`} className="sr-only">
              Password (Min. 10 chars)
            </label>
            <div className="relative">
              <Lock
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <input
                id={`${uid}-password`}
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => updateField("password", e.target.value)}
                onBlur={() => handleBlur("password")}
                placeholder="Password (Min. 10 chars)"
                className={inputClass("password", "pr-11")}
                aria-describedby={`${uid}-pw-strength`}
                aria-invalid={Boolean(touched.password && fieldErrors.password)}
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                className={`absolute right-3.5 top-1/2 -translate-y-1/2 rounded-full p-1 transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#7000D8] ${
                  isDark
                    ? "text-[#C8A2FF] hover:text-[#FFFFFF]"
                    : "text-[#17132B]/70 hover:text-[#7000D8]"
                }`}
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>

            {form.password && (
              <div id={`${uid}-pw-strength`} className="mt-1.5 flex items-center gap-2 px-3" aria-live="polite">
                <div className="flex flex-1 gap-1">
                  {[1, 2, 3, 4, 5].map((seg) => (
                    <div
                      key={seg}
                      className={`h-1 flex-1 rounded-full transition-all duration-300 ${
                        seg <= pwStrength.score
                          ? seg <= 2
                            ? "bg-[#C8A2FF]"
                            : seg <= 4
                              ? "bg-[#9400FF]"
                              : "bg-[#7000D8]"
                          : isDark
                            ? "bg-[#4B0082]/40"
                            : "bg-[#C8A2FF]/35"
                      }`}
                    />
                  ))}
                </div>
                <span
                  className={`text-[10.5px] font-semibold ${
                    isDark ? "text-[#C8A2FF]" : "text-[#4B0082]"
                  }`}
                >
                  {pwStrength.label}
                </span>
              </div>
            )}

            <FieldErrorText
              id={`${uid}-password`}
              error={fieldErrors.password}
              touched={touched.password}
              isDark={isDark}
            />
          </div>

          {/* 10. Confirm password */}
          <div>
            <label htmlFor={`${uid}-confirmPassword`} className="sr-only">
              Confirm password
            </label>
            <div className="relative">
              <Lock
                className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 ${
                  isDark ? "text-[#C8A2FF]" : "text-[#4B0082]/80"
                }`}
                aria-hidden="true"
              />
              <input
                id={`${uid}-confirmPassword`}
                name="confirmPassword"
                type={showConfirm ? "text" : "password"}
                autoComplete="new-password"
                value={form.confirmPassword}
                onChange={(e) => updateField("confirmPassword", e.target.value)}
                onBlur={() => handleBlur("confirmPassword")}
                placeholder="Confirm password"
                className={inputClass("confirmPassword", "pr-11")}
                aria-describedby={
                  touched.confirmPassword && fieldErrors.confirmPassword
                    ? `${uid}-confirmPassword-error`
                    : undefined
                }
                aria-invalid={Boolean(touched.confirmPassword && fieldErrors.confirmPassword)}
                required
              />
              <button
                type="button"
                onClick={() => setShowConfirm((v) => !v)}
                aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
                aria-pressed={showConfirm}
                className={`absolute right-3.5 top-1/2 -translate-y-1/2 rounded-full p-1 transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#7000D8] ${
                  isDark
                    ? "text-[#C8A2FF] hover:text-[#FFFFFF]"
                    : "text-[#17132B]/70 hover:text-[#7000D8]"
                }`}
              >
                {showConfirm ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
            <FieldErrorText
              id={`${uid}-confirmPassword`}
              error={fieldErrors.confirmPassword}
              touched={touched.confirmPassword}
              isDark={isDark}
            />
          </div>

          {/* 11. Terms of Service and Privacy Policy Checkbox */}
          <div className="pt-0.5">
            <label className="flex cursor-pointer select-none items-center gap-2.5 px-1 text-[11.5px] font-medium">
              <span className="relative flex h-4 w-4 shrink-0 items-center justify-center">
                <input
                  id={`${uid}-terms`}
                  type="checkbox"
                  checked={form.agreedToTerms}
                  onChange={(e) => {
                    setTouched((prev) => ({ ...prev, agreedToTerms: true }));
                    updateField("agreedToTerms", e.target.checked);
                  }}
                  className="peer sr-only"
                />
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded-[4px] border transition ${
                    form.agreedToTerms
                      ? "border-[#7000D8] bg-[#7000D8] text-[#FFFFFF] shadow-[0_2px_8px_rgba(112,0,216,0.35)]"
                      : isDark
                        ? "border-[#C8A2FF]/50 bg-[#17132B]"
                        : "border-[#C8A2FF] bg-[#FFFFFF]"
                  }`}
                >
                  {form.agreedToTerms && <Check className="h-3 w-3 stroke-[3]" aria-hidden="true" />}
                </span>
              </span>

              <span className={isDark ? "text-[#EDE2FF]" : "text-[#17132B]"}>
                I agree to the{" "}
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setLegalDialog("terms");
                  }}
                  className={`font-semibold underline-offset-2 hover:underline ${
                    isDark ? "text-[#C8A2FF]" : "text-[#7000D8]"
                  }`}
                >
                  Terms of Service
                </button>{" "}
                and{" "}
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    setLegalDialog("privacy");
                  }}
                  className={`font-semibold underline-offset-2 hover:underline ${
                    isDark ? "text-[#C8A2FF]" : "text-[#7000D8]"
                  }`}
                >
                  Privacy Policy
                </button>
              </span>
            </label>
            <FieldErrorText
              id={`${uid}-terms`}
              error={fieldErrors.agreedToTerms}
              touched={touched.agreedToTerms}
              isDark={isDark}
            />
          </div>

          {/* 12. Create Account Pill Button */}
          <motion.button
            type="submit"
            disabled={isSubmitting}
            whileHover={prefersReduced || isSubmitting ? undefined : { y: -1, scale: 1.005 }}
            whileTap={prefersReduced || isSubmitting ? undefined : { scale: 0.985 }}
            className="relative mt-2 flex w-full items-center justify-center rounded-full bg-gradient-to-r from-[#7000D8] via-[#9400FF] to-[#4B0082] py-3 px-6 text-[14px] font-bold text-[#FFFFFF] shadow-[0_10px_28px_rgba(112,0,216,0.42)] transition-all duration-200 hover:shadow-[0_14px_34px_rgba(148,0,255,0.55)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            <span className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 stroke-[2.2]" aria-hidden="true" />
              <span>{isSubmitting ? "Creating Account..." : "Create Account"}</span>
            </span>
            <ArrowRight
              className="absolute right-5 h-4 w-4 stroke-[2.2]"
              aria-hidden="true"
            />
          </motion.button>

          {/* 13. Sign In Link */}
          <p
            className={`pt-1 text-center text-[12.5px] font-medium ${
              isDark ? "text-[#EDE2FF]/85" : "text-[#17132B]"
            }`}
          >
            Already have an account?{" "}
            <Link
              href="/login"
              className={`font-bold underline-offset-2 transition hover:underline ${
                isDark ? "text-[#C8A2FF] hover:text-[#FFFFFF]" : "text-[#7000D8] hover:text-[#4B0082]"
              }`}
            >
              Sign In
            </Link>
          </p>
        </form>
      </motion.div>

      {/* Lightweight Terms / Privacy Disclosure Modal */}
      <AnimatePresence>
        {legalDialog && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setLegalDialog(null)}
              className="fixed inset-0 bg-[#17132B]/55 backdrop-blur-sm"
            />
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label={legalDialog === "terms" ? "Terms of Service" : "Privacy Policy"}
              initial={prefersReduced ? false : { opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              className="relative z-10 w-full max-w-md rounded-2xl border border-[#C8A2FF] bg-[#FFFFFF] p-6 text-[#17132B] shadow-[0_20px_60px_rgba(75,0,130,0.35)]"
            >
              <div className="flex items-center justify-between pb-3 border-b border-[#EDE2FF]">
                <h2 className="text-base font-bold text-[#4B0082]">
                  {legalDialog === "terms" ? "MediNexus AI Terms of Service" : "MediNexus AI Privacy Policy"}
                </h2>
                <button
                  type="button"
                  onClick={() => setLegalDialog(null)}
                  aria-label="Close"
                  className="rounded-lg p-1 text-[#17132B]/70 hover:bg-[#EDE2FF]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-[#17132B]/85">
                {legalDialog === "terms"
                  ? "By creating a MediNexus AI account, you agree to provide accurate identity information and use clinical portals only within your authorized Patient or Doctor role boundaries."
                  : "MediNexus AI protects patient health records with role-based access control, patient-managed consent scopes, encrypted vault storage, and audited access logs."}
              </p>
              <div className="mt-4 flex justify-end">
                <button
                  type="button"
                  onClick={() => setLegalDialog(null)}
                  className="rounded-full bg-[#7000D8] px-4 py-1.5 text-xs font-semibold text-[#FFFFFF] hover:bg-[#4B0082]"
                >
                  Close
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </SignupScene>
  );
}

export default function SignupPage() {
  return (
    <Suspense fallback={<div className="min-h-screen w-full bg-[#EDE2FF]" aria-busy="true" />}>
      <SignupContent />
    </Suspense>
  );
}
