import { Activity, Ambulance, Bot, Building2, CalendarCheck, FileHeart, FileText, FlaskConical, Landmark, Pill, ScanLine, ShieldCheck, type LucideIcon } from "lucide-react";

export type Service = { title: string; text: string; href: string; icon: LucideIcon };
export const services: Service[] = [
  { title: "AI Medical Assistant", text: "Ask questions about reports, medicines and next steps.", href: "/#assistant", icon: Bot },
  { title: "X-Ray Analysis", text: "AI-assisted screening with clinician review.", href: "/patient/xray-analysis", icon: ScanLine },
  { title: "Medical Report Analysis", text: "Plain-language explanations of lab values.", href: "/patient/dashboard", icon: FileText },
  { title: "Doctor Appointment", text: "Find a specialist and book a slot.", href: "/find-doctor", icon: CalendarCheck },
  { title: "Nearby Hospitals", text: "Compare facilities, distance and emergency cover.", href: "/hospitals", icon: Building2 },
  { title: "Medicine Search", text: "Look up uses, forms and availability.", href: "/patient/dashboard", icon: Pill },
  { title: "Laboratory Services", text: "Order tests and receive results digitally.", href: "/laboratory/dashboard", icon: FlaskConical },
  { title: "Insurance & Claims", text: "Track policies, pre-authorization and claims.", href: "/insurance/dashboard", icon: ShieldCheck },
  { title: "Government Healthcare", text: "Public hospitals and scheme information.", href: "/government/dashboard", icon: Landmark },
  { title: "Emergency Care", text: "Quick access to emergency information.", href: "/patient/emergency", icon: Ambulance },
  { title: "Health Analytics", text: "Trends across your readings over time.", href: "/patient/dashboard", icon: Activity },
  { title: "Digital Medical Records", text: "One secure place for your documents.", href: "/patient/dashboard", icon: FileHeart },
];
