import type { Doctor, Hospital, Appointment } from "@/types";
export const doctors: Doctor[] = [
  { id: "d1", name: "Dr. Ananya Rao", specialty: "Cardiology", experienceYears: 12, hospital: "City Care Hospital", available: true, nextSlot: "Today, 4:30 PM", rating: 4.9, mode: "Both" },
  { id: "d2", name: "Dr. Karthik Raman", specialty: "Orthopedics", experienceYears: 9, hospital: "Metro General", available: false, nextSlot: "Tomorrow, 10:00 AM", rating: 4.7, mode: "In-person" },
  { id: "d3", name: "Dr. Meera Nair", specialty: "General Medicine", experienceYears: 15, hospital: "City Care Hospital", available: true, nextSlot: "Today, 6:00 PM", rating: 4.8, mode: "Video" },
];
export const hospitals: Hospital[] = [
  { id: "h1", name: "City Care Hospital", type: "PRIVATE", distanceKm: 2.4, emergency: true, departments: ["Cardiology", "Radiology"], facilities: ["Pharmacy", "Diagnostic imaging"], insurance: ["MediCare Plus", "HealthFirst"] },
  { id: "h2", name: "District Government Hospital", type: "GOVERNMENT", distanceKm: 4.1, emergency: true, departments: ["General", "Orthopedics"], facilities: ["Emergency care", "Laboratory"], insurance: ["National Health Scheme"] },
];
export const appointments: Appointment[] = [
  { id: "a1", doctorId: "d1", doctorName: "Dr. Ananya Rao", date: "2026-10-06", time: "10:30", status: "PENDING" },
];
export const stats = [
  { label: "Patients served", value: 12400 }, { label: "Verified doctors", value: 860 },
  { label: "Partner hospitals", value: 120 }, { label: "AI-assisted analyses", value: 48200 },
];
export const glucoseTrend = [{ m: "May", v: 102 }, { m: "Jun", v: 98 }, { m: "Jul", v: 105 }, { m: "Aug", v: 96 }, { m: "Sep", v: 99 }];
