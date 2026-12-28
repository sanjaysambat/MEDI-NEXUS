import { z } from "zod";

export const roles = ["patient", "doctor", "hospital", "laboratory", "pharmacy", "insurance"] as const;
export type Role = (typeof roles)[number];

const email = z.string().min(1, "Enter your email").email("Enter a valid email address");
const password = z
  .string()
  .min(8, "Use at least 8 characters")
  .regex(/[A-Z]/, "Add an uppercase letter")
  .regex(/[0-9]/, "Add a number");
const phone = z.string().regex(/^[0-9+\-\s]{8,15}$/, "Enter a valid phone number");

export const loginSchema = z.object({
  role: z.enum(roles),
  email,
  password: z.string().min(1, "Enter your password"),
  remember: z.boolean().optional(),
});
export type LoginValues = z.infer<typeof loginSchema>;

const base = {
  email,
  phone,
  password,
  confirmPassword: z.string(),
  terms: z.literal(true, { errorMap: () => ({ message: "Accept the terms to continue" }) }),
};
const match = (v: { password: string; confirmPassword: string }) => v.password === v.confirmPassword;
const matchMsg = { message: "Passwords do not match", path: ["confirmPassword"] };

export const patientSchema = z
  .object({
    role: z.literal("patient"),
    fullName: z.string().min(2, "Enter your full name"),
    dob: z.string().min(1, "Select your date of birth"),
    gender: z.string().min(1, "Select a gender"),
    bloodGroup: z.string().min(1, "Select a blood group"),
    ...base,
  })
  .refine(match, matchMsg);

export const doctorSchema = z
  .object({
    role: z.literal("doctor"),
    fullName: z.string().min(2, "Enter your full name"),
    specialty: z.string().min(2, "Enter your specialty"),
    qualification: z.string().min(2, "Enter your qualification"),
    registrationNumber: z.string().min(4, "Enter your registration number"),
    experience: z.string().min(1, "Enter years of experience"),
    hospital: z.string().min(2, "Enter your hospital"),
    ...base,
  })
  .refine(match, matchMsg);

export const organisationSchema = z
  .object({
    role: z.enum(["hospital", "laboratory", "pharmacy", "insurance"]),
    organisationName: z.string().min(2, "Enter the organisation name"),
    registrationDetails: z.string().min(4, "Enter registration details"),
    address: z.string().min(5, "Enter the address"),
    adminName: z.string().min(2, "Enter the administrator's name"),
    ...base,
  })
  .refine(match, matchMsg);

export const forgotSchema = z.object({ contact: z.string().min(5, "Enter your email or phone number") });
export const resetSchema = z.object({ password, confirmPassword: z.string() }).refine(match, matchMsg);
