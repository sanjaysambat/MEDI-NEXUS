"use client";

import { useEffect, useState, useTransition } from "react";
import Link from "next/link";
import {
  Bell,
  CheckCheck,
  Info,
  Inbox,
  ArrowLeft,
  Clock,
  CheckCircle2,
} from "lucide-react";
import { employeeService } from "@/services/employee.service";
import { notificationService } from "@/services/notification.service";
import type { AppNotification } from "@/types";

export default function EmployeeNotificationsPage() {
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [isPending, startTransition] = useTransition();

  const deliveryNotice = employeeService.getNotificationDeliveryNotice();

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const items = await employeeService.getMyNotifications();
      setNotifications(items);
    } catch {
      // Fallback
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNotifications();
  }, []);

  const handleMarkAsRead = (id: string) => {
    startTransition(async () => {
      try {
        await notificationService.markAsRead(id);
        setNotifications((prev) =>
          prev.map((n) => (n.id === id ? { ...n, isRead: true } : n))
        );
      } catch {
        // Fallback
      }
    });
  };

  const handleMarkAllRead = () => {
    startTransition(async () => {
      try {
        await notificationService.markAllAsRead();
        setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
      } catch {
        // Fallback
      }
    });
  };

  const unreadCount = notifications.filter((n) => !n.isRead).length;

  return (
    <div className="space-y-6">
      {/* ── Breadcrumb & Header ── */}
      <div className="space-y-2 border-b border-slate-800 pb-4">
        <Link
          href="/employee/dashboard"
          className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 font-medium"
        >
          <ArrowLeft className="h-3 w-3" />
          <span>Back to Workforce Dashboard</span>
        </Link>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-xl sm:text-2xl font-black text-white tracking-tight flex items-center gap-2">
              <Bell className="h-6 w-6 text-rose-400" />
              <span>Workforce Notifications & Alerts</span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Personalized institutional alerts, clinical roster updates, and system notices.
            </p>
          </div>

          {unreadCount > 0 && (
            <button
              onClick={handleMarkAllRead}
              disabled={isPending}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700 transition-colors"
            >
              <CheckCheck className="h-3.5 w-3.5 text-indigo-400" />
              <span>Mark All as Read ({unreadCount})</span>
            </button>
          )}
        </div>
      </div>

      {/* ── Truthful External Delivery Notice ── */}
      <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex items-center gap-3 text-xs text-slate-400">
        <Info className="h-4 w-4 shrink-0 text-amber-400" />
        <span>
          <strong>Delivery Channel Status:</strong> In-app notifications are operational. {deliveryNotice} External telecom SMS gateways and transactional email dispatches require future gateway provider integration.
        </span>
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-400">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-rose-500 border-t-transparent mb-2" />
          <p className="text-xs">Loading notifications...</p>
        </div>
      ) : notifications.length === 0 ? (
        <div className="bg-slate-800/40 rounded-2xl p-12 border border-dashed border-slate-800 text-center space-y-3">
          <Inbox className="h-12 w-12 text-slate-600 mx-auto" />
          <h3 className="text-base font-bold text-slate-300">
            No notifications on file
          </h3>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            You are fully up to date! System notifications and clinical alerts will appear here as they are generated.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => (
            <div
              key={n.id}
              className={`p-4 rounded-2xl border transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                n.isRead
                  ? "bg-slate-800/40 border-slate-800/80 text-slate-400"
                  : "bg-slate-800/90 border-slate-700 text-slate-200 shadow-sm"
              }`}
            >
              <div className="space-y-1 flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-sm text-white">
                    {n.title || n.message}
                  </span>
                  {!n.isRead && (
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-950 text-indigo-300 border border-indigo-800">
                      NEW
                    </span>
                  )}
                </div>
                {n.title && <p className="text-xs text-slate-300">{n.message}</p>}
                <div className="flex items-center gap-3 text-[11px] text-slate-500 pt-1 font-mono">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {new Date(n.createdAt || (n as any).created_at || Date.now()).toLocaleString()}
                  </span>
                  {n.type && (
                    <span className="uppercase text-[10px] bg-slate-900 px-2 py-0.5 rounded border border-slate-800">
                      {n.type}
                    </span>
                  )}
                </div>
              </div>

              {!n.isRead && (
                <button
                  onClick={() => handleMarkAsRead(n.id)}
                  disabled={isPending}
                  className="px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-xs text-slate-300 border border-slate-700 font-medium self-start sm:self-center shrink-0 transition-colors"
                >
                  Mark as Read
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
