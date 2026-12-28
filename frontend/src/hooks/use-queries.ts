"use client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { doctorService } from "@/services/doctor.service";
import { hospitalService } from "@/services/hospital.service";
import { appointmentService } from "@/services/appointment.service";
import { notificationService } from "@/services/notification.service";
import { patientService, type PatientProfileUpdatePayload } from "@/services/patient.service";

export const useDoctors = (params?: any) => useQuery({ queryKey: ["doctors", params], queryFn: () => doctorService.list(params) });
export const useHospitals = (params?: any) => useQuery({ queryKey: ["hospitals", params], queryFn: () => hospitalService.list(params) });
export const useAppointments = () => useQuery({ queryKey: ["appointments"], queryFn: () => appointmentService.list() });

// Doctor hooks
export const useDoctor = (id: string) => useQuery({ queryKey: ["doctor", id], queryFn: () => doctorService.getById(id), enabled: !!id });
export const useDoctorAvailability = (id: string, date: string) => useQuery({ queryKey: ["doctor-availability", id, date], queryFn: () => doctorService.getAvailability(id, date), enabled: !!id && !!date });

// Appointment hooks
export const useMyAppointments = (params?: { status?: string }) => useQuery({ queryKey: ["my-appointments", params], queryFn: () => appointmentService.list(params) });
export const useBookAppointment = () => { 
  const qc = useQueryClient(); 
  return useMutation({ 
    mutationFn: appointmentService.book, 
    onSuccess: () => { 
      qc.invalidateQueries({ queryKey: ["my-appointments"] }); 
      qc.invalidateQueries({ queryKey: ["doctor-availability"] }); 
    } 
  }); 
};
export const useCancelAppointment = () => { 
  const qc = useQueryClient(); 
  return useMutation({ 
    mutationFn: (id: string) => appointmentService.cancel(id), 
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-appointments"] }) 
  }); 
};
export const useRescheduleAppointment = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: { date: string; time: string } }) => appointmentService.reschedule(id, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-appointments"] })
  });
};
export const useCheckInAppointment = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: appointmentService.checkIn,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-appointments"] })
  });
};
export const useCompleteAppointment = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data?: { doctorNotes?: string } }) => appointmentService.complete(id, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-appointments"] })
  });
};

// Hospital hooks
export const useHospital = (id: string) => useQuery({ queryKey: ["hospital", id], queryFn: () => hospitalService.getById(id), enabled: !!id });
export const useHospitalDepartments = (id: string) => useQuery({ queryKey: ["hospital-departments", id], queryFn: () => hospitalService.getDepartments(id), enabled: !!id });
export const useHospitalDoctors = (id: string) => useQuery({ queryKey: ["hospital-doctors", id], queryFn: () => hospitalService.getDoctors(id), enabled: !!id });
export const useHospitalServices = (id: string) => useQuery({ queryKey: ["hospital-services", id], queryFn: () => hospitalService.getServices(id), enabled: !!id });

// Notification hooks
export const useNotifications = () => useQuery({ queryKey: ["notifications"], queryFn: () => notificationService.list() });

// Patient Profile hooks
export const usePatientProfile = () =>
  useQuery({
    queryKey: ["patient-profile"],
    queryFn: () => patientService.getProfile(),
  });

export const useUpdatePatientProfile = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: PatientProfileUpdatePayload) => patientService.updateProfile(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["patient-profile"] });
    },
  });
};

export const useUpdateAppointmentStatus = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      appointmentService.updateStatus(id, status),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["my-appointments"] });
    },
  });
};
