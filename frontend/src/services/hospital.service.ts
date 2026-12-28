import { api, authApi } from "@/lib/api";
import type { Hospital, HospitalDetail, HospitalDepartment, Doctor, DoctorDetail, HospitalServiceItem } from "@/types";

interface PaginatedResponse<T> {
  success: boolean;
  data: T[];
  meta: { page: number; limit: number; total: number };
}

interface SingleResponse<T> {
  success: boolean;
  data: T;
  message?: string;
}

export interface HospitalStats {
  departmentCount: number;
  doctorCount: number;
  serviceCount: number;
  appointmentCount: number;
  todayAppointmentsCount?: number;
}

export interface HospitalDepartmentCreatePayload {
  name: string;
  description?: string;
  headDoctorId?: string | null;
  isActive?: boolean;
}

export interface HospitalServiceCreatePayload {
  serviceType: string;
  name: string;
  description?: string;
  isActive?: boolean;
}

export interface HospitalUpdatePayload {
  name?: string;
  description?: string;
  address?: string;
  city?: string;
  state?: string;
  postalCode?: string;
  phone?: string;
  email?: string;
  website?: string;
  operatingHours?: string;
  emergency?: boolean;
  ambulanceAvailable?: boolean;
  latitude?: number;
  longitude?: number;
  departments?: string[];
  facilities?: string[];
  insurancePartners?: string[];
}

export const hospitalService = {
  // Public directory discovery
  list: async (params?: {
    page?: number;
    search?: string;
    type?: string;
    city?: string;
    emergency?: boolean;
    limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.search) q.set("search", params.search);
    if (params?.type) q.set("type", params.type);
    if (params?.city) q.set("city", params.city);
    if (params?.emergency !== undefined) q.set("emergency", String(params.emergency));
    const res = await api<PaginatedResponse<Hospital>>(`/api/v1/hospitals?${q}`);
    return res.data;
  },

  getById: async (id: string) => {
    const res = await api<SingleResponse<HospitalDetail>>(`/api/v1/hospitals/${id}`);
    return res.data;
  },

  getDepartments: async (id: string) => {
    const res = await api<SingleResponse<HospitalDepartment[]>>(`/api/v1/hospitals/${id}/departments`);
    return res.data;
  },

  getDoctors: async (id: string) => {
    const res = await api<SingleResponse<Doctor[]>>(`/api/v1/hospitals/${id}/doctors`);
    return res.data;
  },

  getServices: async (id: string) => {
    const res = await api<SingleResponse<HospitalServiceItem[]>>(`/api/v1/hospitals/${id}/services`);
    return res.data;
  },

  // Hospital Administrator Operations (/api/v1/hospitals/me/*)
  getMyHospital: async (): Promise<HospitalDetail> => {
    const res = await authApi<SingleResponse<HospitalDetail>>("/api/v1/hospitals/me");
    return res.data;
  },

  getMyStats: async (): Promise<HospitalStats> => {
    const res = await authApi<SingleResponse<HospitalStats>>("/api/v1/hospitals/me/stats");
    return res.data;
  },

  getMyDepartments: async (): Promise<HospitalDepartment[]> => {
    const res = await authApi<SingleResponse<HospitalDepartment[]>>("/api/v1/hospitals/me/departments");
    return res.data || [];
  },

  getMyDoctors: async (): Promise<DoctorDetail[]> => {
    const res = await authApi<SingleResponse<DoctorDetail[]>>("/api/v1/hospitals/me/doctors");
    return res.data || [];
  },

  getMyServices: async (): Promise<HospitalServiceItem[]> => {
    const res = await authApi<SingleResponse<HospitalServiceItem[]>>("/api/v1/hospitals/me/services");
    return res.data || [];
  },

  getMyAppointments: async (): Promise<any[]> => {
    const res = await authApi<SingleResponse<any[]>>("/api/v1/hospitals/me/appointments");
    return res.data || [];
  },

  // Administrative mutations
  updateHospital: async (id: string, data: HospitalUpdatePayload): Promise<HospitalDetail> => {
    const res = await authApi<SingleResponse<HospitalDetail>>(`/api/v1/hospitals/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    });
    return res.data;
  },

  createDepartment: async (
    hospitalId: string,
    data: HospitalDepartmentCreatePayload
  ): Promise<HospitalDepartment> => {
    const res = await authApi<SingleResponse<HospitalDepartment>>(`/api/v1/hospitals/${hospitalId}/departments`, {
      method: "POST",
      body: JSON.stringify({
        name: data.name,
        description: data.description,
        head_doctor_id: data.headDoctorId ?? null,
        is_active: data.isActive ?? true,
      }),
    });
    return res.data;
  },

  createService: async (
    hospitalId: string,
    data: HospitalServiceCreatePayload
  ): Promise<HospitalServiceItem> => {
    const res = await authApi<SingleResponse<HospitalServiceItem>>(`/api/v1/hospitals/${hospitalId}/services`, {
      method: "POST",
      body: JSON.stringify({
        service_type: data.serviceType,
        name: data.name,
        description: data.description,
        is_active: data.isActive ?? true,
      }),
    });
    return res.data;
  },

  updateDepartment: async (
    hospitalId: string,
    departmentId: string,
    data: Partial<HospitalDepartmentCreatePayload>
  ): Promise<HospitalDepartment> => {
    const res = await authApi<SingleResponse<HospitalDepartment>>(
      `/api/v1/hospitals/${hospitalId}/departments/${departmentId}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          name: data.name,
          description: data.description,
          head_doctor_id: data.headDoctorId,
          is_active: data.isActive,
        }),
      }
    );
    return res.data;
  },

  deleteDepartment: async (hospitalId: string, departmentId: string): Promise<void> => {
    await authApi<void>(`/api/v1/hospitals/${hospitalId}/departments/${departmentId}`, {
      method: "DELETE",
    });
  },

  updateService: async (
    hospitalId: string,
    serviceId: string,
    data: Partial<HospitalServiceCreatePayload>
  ): Promise<HospitalServiceItem> => {
    const res = await authApi<SingleResponse<HospitalServiceItem>>(
      `/api/v1/hospitals/${hospitalId}/services/${serviceId}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          service_type: data.serviceType,
          name: data.name,
          description: data.description,
          is_active: data.isActive,
        }),
      }
    );
    return res.data;
  },

  deleteService: async (hospitalId: string, serviceId: string): Promise<void> => {
    await authApi<void>(`/api/v1/hospitals/${hospitalId}/services/${serviceId}`, {
      method: "DELETE",
    });
  },
};
