import { authApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth-store";
import type { Appointment, AppointmentDetail, TimeSlot } from "@/types";

export interface DoctorScheduleExceptionItem {
  id: string;
  doctorId: string;
  exceptionDate: string;
  reason?: string | null;
  isAvailable: boolean;
  createdAt: string;
}

export interface HospitalCalendarExceptionItem {
  id: string;
  hospitalId: string;
  exceptionDate: string;
  reason?: string | null;
  exceptionType: string;
  isClosed: boolean;
  createdAt: string;
  updatedAt: string;
}

const normalizeAppointment = (item: any): AppointmentDetail => {
  if (!item) return item;
  const startTime = item.startTime || item.start_time || "";
  const endTime = item.endTime || item.end_time || "";
  const date = item.date || (startTime && startTime.includes("T") ? startTime.split("T")[0] : (startTime || ""));
  const time = item.time || (startTime && startTime.includes("T") ? startTime.split("T")[1]?.slice(0, 5) : (startTime || ""));
  const endFormatted = endTime && endTime.includes("T") ? endTime.split("T")[1]?.slice(0, 5) : endTime;
  return {
    ...item,
    id: String(item.id),
    doctorId: String(item.doctorId || item.doctor_id || ""),
    doctorName: item.doctorName || item.doctor_name || "Doctor",
    patientId: String(item.patientId || item.patient_id || item.patientUserId || item.patient_user_id || ""),
    patientUserId: item.patientUserId || item.patient_user_id ? String(item.patientUserId || item.patient_user_id) : undefined,
    patientName: item.patientName || item.patient_name || null,
    date,
    time,
    endTime: item.endTime || endFormatted,
    status: item.status,
    appointmentType: item.appointmentType || item.appointment_type || "CONSULTATION",
    reason: item.reason || null,
    patientNotes: item.patientNotes || item.patient_notes || null,
    doctorNotes: item.doctorNotes || item.doctor_notes || null,
  };
};

export const appointmentService = {
  /**
   * List appointments scoped by user role.
   * If caller is a DOCTOR, queries /api/v1/appointments/doctor.
   * If caller is a PATIENT, queries /api/v1/appointments.
   */
  list: async (params?: { status?: string; date?: string; role?: string; page?: number; pageSize?: number }) => {
    const q = new URLSearchParams();
    if (params?.status && !params.status.includes(",")) {
      q.set("status", params.status);
    }
    if (params?.date) {
      q.set("date", params.date);
    }
    if (params?.page) {
      q.set("page", String(params.page));
    }
    if (params?.pageSize) {
      q.set("page_size", String(params.pageSize));
    }
    const currentRole = params?.role || useAuthStore.getState().session?.user?.role;
    const normalizedRole = String(currentRole || "").toUpperCase().trim();
    const endpoint =
      normalizedRole === "DOCTOR"
        ? "/api/v1/appointments/doctor"
        : normalizedRole === "NURSE"
          ? "/api/v1/appointments/nurse/shift"
          : "/api/v1/appointments";
    const qs = q.toString();
    const res = await authApi<any>(`${endpoint}${qs ? `?${qs}` : ""}`);
    const rawItems = (res.items ?? res.data ?? (Array.isArray(res) ? res : [])) as any[];
    let items = rawItems.map(normalizeAppointment);
    if (params?.status && params.status.includes(",")) {
      const allowed = params.status.split(",");
      items = items.filter((item) => allowed.includes(item.status));
    }
    return items as AppointmentDetail[];
  },

  /**
   * Dedicated doctor appointments query targeting /api/v1/appointments/doctor
   */
  listDoctorAppointments: async (params?: { status?: string; date?: string; page?: number; pageSize?: number }): Promise<AppointmentDetail[]> => {
    return appointmentService.list({ ...params, role: "DOCTOR" });
  },

  /**
   * Dedicated nurse/staff shift appointments query targeting /api/v1/appointments/nurse/shift
   */
  listShiftAppointments: async (params?: { status?: string; date?: string; page?: number; pageSize?: number }): Promise<AppointmentDetail[]> => {
    return appointmentService.list({ ...params, role: "NURSE" });
  },

  /**
   * Practitioner schedule availability slots for a specific date
   */
  getDoctorAvailability: async (doctorId: string, date?: string): Promise<TimeSlot[]> => {
    const query = date ? `?date=${encodeURIComponent(date)}` : "";
    const res = await authApi<any>(`/api/v1/appointments/doctors/${doctorId}/availability${query}`);
    return (res.available_slots ?? res.data ?? res) as TimeSlot[];
  },

  get: async (id: string) => {
    const res = await authApi<any>(`/api/v1/appointments/${id}`);
    return normalizeAppointment(res.data ?? res);
  },

  book: async (data: Partial<AppointmentDetail> & { date?: string; time?: string; startTime?: string }) => {
    let startTime = data.startTime;
    if (!startTime && data.date && data.time) {
      startTime = `${data.date}T${data.time.length === 5 ? `${data.time}:00` : data.time}`;
    }
    const payload = {
      doctor_id: data.doctorId,
      start_time: startTime || new Date().toISOString(),
      reason: data.reason || null,
      appointment_type: data.appointmentType || "CONSULTATION",
      patient_notes: data.patientNotes || null,
    };
    const res = await authApi<any>("/api/v1/appointments", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return (res.data ?? res) as AppointmentDetail;
  },

  cancel: async (id: string, reason?: string) => {
    const res = await authApi<any>(`/api/v1/appointments/${id}/cancel`, {
      method: "POST",
      body: JSON.stringify({ cancellation_reason: reason || "Cancelled by patient" }),
    });
    return (res.data ?? res) as AppointmentDetail;
  },

  reschedule: async (id: string, data: { date?: string; time?: string; newStartTime?: string; reason?: string }) => {
    let newStartTime = data.newStartTime;
    if (!newStartTime && data.date && data.time) {
      newStartTime = `${data.date}T${data.time.length === 5 ? `${data.time}:00` : data.time}`;
    }
    const payload = {
      new_start_time: newStartTime || new Date().toISOString(),
      reason: data.reason || null,
    };
    const res = await authApi<any>(`/api/v1/appointments/${id}/reschedule`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return (res.data ?? res) as AppointmentDetail;
  },

  updateStatus: async (id: string, status: string) => {
    const res = await authApi<any>(`/api/v1/appointments/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    return (res.data ?? res) as AppointmentDetail;
  },

  checkIn: async (id: string) => {
    const res = await authApi<any>(`/api/v1/appointments/${id}/check-in`, { method: "POST" });
    return (res.data ?? res) as AppointmentDetail;
  },

  complete: async (id: string, data?: { doctorNotes?: string }) => {
    const res = await authApi<any>(`/api/v1/appointments/${id}/complete`, {
      method: "POST",
      body: data ? JSON.stringify(data) : undefined,
    });
    return (res.data ?? res) as AppointmentDetail;
  },

  listDoctorExceptions: async (doctorId: string, params?: { fromDate?: string; toDate?: string }): Promise<DoctorScheduleExceptionItem[]> => {
    const q = new URLSearchParams();
    if (params?.fromDate) q.set("from_date", params.fromDate);
    if (params?.toDate) q.set("to_date", params.toDate);
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/appointments/doctors/${doctorId}/exceptions${qs ? `?${qs}` : ""}`);
    const items = (Array.isArray(res) ? res : res.data ?? []) as any[];
    return items.map((x) => ({
      id: String(x.id),
      doctorId: String(x.doctor_id || x.doctorId),
      exceptionDate: x.exception_date || x.exceptionDate,
      reason: x.reason,
      isAvailable: Boolean(x.is_available ?? x.isAvailable),
      createdAt: x.created_at || x.createdAt,
    }));
  },

  createDoctorException: async (doctorId: string, data: { exceptionDate: string; reason?: string; isAvailable?: boolean }): Promise<DoctorScheduleExceptionItem> => {
    const res = await authApi<any>(`/api/v1/appointments/doctors/${doctorId}/exceptions`, {
      method: "POST",
      body: JSON.stringify({
        exception_date: data.exceptionDate,
        reason: data.reason || null,
        is_available: data.isAvailable ?? false,
      }),
    });
    const x = res.data ?? res;
    return {
      id: String(x.id),
      doctorId: String(x.doctor_id || x.doctorId),
      exceptionDate: x.exception_date || x.exceptionDate,
      reason: x.reason,
      isAvailable: Boolean(x.is_available ?? x.isAvailable),
      createdAt: x.created_at || x.createdAt,
    };
  },

  deleteDoctorException: async (exceptionId: string): Promise<void> => {
    await authApi<void>(`/api/v1/appointments/doctors/exceptions/${exceptionId}`, {
      method: "DELETE",
    });
  },

  listHospitalCalendarExceptions: async (hospitalId: string, params?: { fromDate?: string; toDate?: string }): Promise<HospitalCalendarExceptionItem[]> => {
    const q = new URLSearchParams();
    if (params?.fromDate) q.set("from_date", params.fromDate);
    if (params?.toDate) q.set("to_date", params.toDate);
    const qs = q.toString();
    const res = await authApi<any>(`/api/v1/appointments/hospitals/${hospitalId}/calendar-exceptions${qs ? `?${qs}` : ""}`);
    const items = (Array.isArray(res) ? res : res.data ?? []) as any[];
    return items.map((x) => ({
      id: String(x.id),
      hospitalId: String(x.hospital_id || x.hospitalId),
      exceptionDate: x.exception_date || x.exceptionDate,
      reason: x.reason,
      exceptionType: x.exception_type || x.exceptionType || "CLOSURE",
      isClosed: Boolean(x.is_closed ?? x.isClosed ?? true),
      createdAt: x.created_at || x.createdAt,
      updatedAt: x.updated_at || x.updatedAt,
    }));
  },

  createHospitalCalendarException: async (hospitalId: string, data: { exceptionDate: string; reason?: string; exceptionType?: string; isClosed?: boolean }): Promise<HospitalCalendarExceptionItem> => {
    const res = await authApi<any>(`/api/v1/appointments/hospitals/${hospitalId}/calendar-exceptions`, {
      method: "POST",
      body: JSON.stringify({
        exception_date: data.exceptionDate,
        reason: data.reason || null,
        exception_type: data.exceptionType || "CLOSURE",
        is_closed: data.isClosed ?? true,
      }),
    });
    const x = res.data ?? res;
    return {
      id: String(x.id),
      hospitalId: String(x.hospital_id || x.hospitalId),
      exceptionDate: x.exception_date || x.exceptionDate,
      reason: x.reason,
      exceptionType: x.exception_type || x.exceptionType || "CLOSURE",
      isClosed: Boolean(x.is_closed ?? x.isClosed ?? true),
      createdAt: x.created_at || x.createdAt,
      updatedAt: x.updated_at || x.updatedAt,
    };
  },

  deleteHospitalCalendarException: async (exceptionId: string): Promise<void> => {
    await authApi<void>(`/api/v1/appointments/hospitals/calendar-exceptions/${exceptionId}`, {
      method: "DELETE",
    });
  },
};
