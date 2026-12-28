import { authApi } from "@/lib/api";
import type { AppNotification } from "@/types";

interface PaginatedResponse<T> { success: boolean; data: T[]; }
interface SingleResponse<T> { success: boolean; data: T; }

export const notificationService = {
  list: async () => {
    const res = await authApi<PaginatedResponse<AppNotification>>(`/api/v1/notifications`);
    return res.data;
  },
  markAsRead: async (id: string) => {
    const res = await authApi<SingleResponse<AppNotification>>(`/api/v1/notifications/${id}/read`, {
      method: "PUT",
    });
    return res.data;
  },
  markAllAsRead: async () => {
    const res = await authApi<SingleResponse<void>>(`/api/v1/notifications/read-all`, {
      method: "PUT",
    });
    return res.data;
  }
};
