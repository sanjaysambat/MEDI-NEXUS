import { authApi } from "@/lib/api";
import type { DoctorSchedule, ScheduleException } from "@/types";

interface SingleResponse<T> { success: boolean; data: T; }

export const scheduleService = {
  getSchedule: async (doctorId?: string, dateStr?: string) => {
    if (!doctorId) {
      return [] as DoctorSchedule[];
    }
    const queryDate = dateStr || new Date().toISOString().split("T")[0];
    const res = await authApi<SingleResponse<DoctorSchedule[]>>(
      `/api/v1/appointments/doctors/${doctorId}/availability?date=${encodeURIComponent(queryDate)}`,
    );
    return (res.data ?? res) as DoctorSchedule[];
  },
  updateSchedule: async (_data: Partial<DoctorSchedule>[]) => {
    throw new Error("Doctor schedule availability updates are managed via appointment exceptions.");
  },
  getExceptions: async (doctorId?: string) => {
    if (!doctorId) {
      return [] as ScheduleException[];
    }
    const res = await authApi<SingleResponse<ScheduleException[]>>(
      `/api/v1/appointments/doctors/${doctorId}/exceptions`,
    );
    return (res.data ?? res) as ScheduleException[];
  },
  addException: async (data: Partial<ScheduleException> & { doctorId?: string }) => {
    const doctorId = data.doctorId;
    if (!doctorId) {
      throw new Error("Doctor ID is required to add a schedule exception.");
    }
    const res = await authApi<SingleResponse<ScheduleException>>(
      `/api/v1/appointments/doctors/${doctorId}/exceptions`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
    );
    return (res.data ?? res) as ScheduleException;
  },
  deleteException: async (id: string) => {
    const res = await authApi<SingleResponse<void>>(
      `/api/v1/appointments/doctors/exceptions/${id}`,
      {
        method: "DELETE",
      },
    );
    return (res.data ?? res) as unknown as void;
  },
};
