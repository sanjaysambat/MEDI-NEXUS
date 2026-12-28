"use client";

import { use, useState, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useDoctor, useDoctorAvailability, useBookAppointment } from "@/hooks/use-queries";
import { Navbar } from "@/components/layout/navbar";
import { DatePicker } from "@/components/appointments/date-picker";
import { TimeSlotPicker } from "@/components/appointments/time-slot-picker";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/store/auth-store";
import { Skeleton } from "@/components/ui/skeleton";
import { CheckCircle2, ChevronLeft, ChevronRight, Stethoscope, Video, User } from "lucide-react";

const steps = ["Type", "Schedule", "Details", "Review"];

export default function BookAppointmentPage({ params }: { params: Promise<{ doctorId: string }> }) {
  const { doctorId } = use(params);
  const searchParams = useSearchParams();
  const router = useRouter();
  
  const { session } = useAuthStore();
  const { data: doctor, isLoading: isDoctorLoading } = useDoctor(doctorId);
  const { mutateAsync: bookAppointment, isPending: isBooking } = useBookAppointment();

  const [step, setStep] = useState(0);
  const [type, setType] = useState<string>("CONSULTATION");
  const [date, setDate] = useState<string>(searchParams.get("date") || "");
  const [time, setTime] = useState<string>(searchParams.get("time") || "");
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [isSuccess, setIsSuccess] = useState(false);

  const { data: availability, isLoading: isAvailabilityLoading } = useDoctorAvailability(doctorId, date);

  useEffect(() => {
    if (!session) {
      router.push(`/login?redirect=/find-doctor/${doctorId}/book`);
    }
  }, [session, router, doctorId]);

  if (isDoctorLoading) return <div className="min-h-screen bg-mist p-8"><Skeleton className="h-[600px] max-w-3xl mx-auto rounded-card" /></div>;
  if (!doctor) return <div className="p-8 text-center">Doctor not found</div>;

  const handleNext = () => setStep(s => Math.min(s + 1, steps.length - 1));
  const handlePrev = () => setStep(s => Math.max(s - 1, 0));

  const handleBook = async () => {
    try {
      await bookAppointment({
        doctorId,
        doctorName: doctor.name,
        date,
        time,
        appointmentType: type,
        reason,
        patientNotes: notes,
      });
      setIsSuccess(true);
    } catch (err) {
      console.error(err);
      alert("Failed to book appointment. Please try again.");
    }
  };

  if (isSuccess) {
    return (
      <div className="min-h-screen bg-mist flex flex-col items-center justify-center p-4">
        <div className="bg-white rounded-card shadow-sm p-8 max-w-md w-full text-center">
          <CheckCircle2 className="w-16 h-16 text-green-500 mx-auto mb-4" />
          <h1 className="text-2xl font-bold text-navy-900 mb-2">Booking Confirmed!</h1>
          <p className="text-slate-600 mb-6">Your appointment with {doctor.name} is confirmed for {date} at {time}.</p>
          <Button onClick={() => router.push("/patient/appointments")} className="w-full">
            View My Appointments
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-mist flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-8">
        <div className="bg-white rounded-card shadow-sm border border-slate-200 overflow-hidden">
          
          <div className="bg-navy-900 p-6 text-white">
            <h1 className="text-2xl font-bold mb-2">Book Appointment</h1>
            <p className="text-slate-300">with Dr. {doctor.name} ({doctor.specialty})</p>
            
            <div className="flex items-center justify-between mt-6">
              {steps.map((s, i) => (
                <div key={s} className="flex flex-col items-center gap-2 relative z-10 flex-1">
                  <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium transition-colors ${i <= step ? "bg-medical-500 text-white" : "bg-white/20 text-white/50"}`}>
                    {i + 1}
                  </div>
                  <span className={`text-xs ${i <= step ? "text-white" : "text-white/50"}`}>{s}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="p-6 sm:p-8">
            {step === 0 && (
              <div className="space-y-4">
                <h2 className="text-xl font-semibold mb-4">Select Appointment Type</h2>
                {[
                  { id: "CONSULTATION", icon: User, title: "In-Person Consultation", desc: "Visit the clinic for a checkup" },
                  { id: "TELEMEDICINE", icon: Video, title: "Video Consultation", desc: "Consult online from home" },
                  { id: "FOLLOW_UP", icon: Stethoscope, title: "Follow-up", desc: "Follow up on a previous visit" },
                ].map(opt => (
                  <button
                    key={opt.id}
                    onClick={() => setType(opt.id)}
                    className={`w-full p-4 rounded-xl border-2 text-left flex items-start gap-4 transition-all ${type === opt.id ? "border-medical-500 bg-medical-50/50" : "border-slate-200 hover:border-medical-300"}`}
                  >
                    <div className={`p-3 rounded-full ${type === opt.id ? "bg-medical-500 text-white" : "bg-slate-100 text-slate-500"}`}>
                      <opt.icon className="w-6 h-6" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-navy-900">{opt.title}</h3>
                      <p className="text-sm text-slate-500 mt-1">{opt.desc}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}

            {step === 1 && (
              <div>
                <h2 className="text-xl font-semibold mb-4">Select Date & Time</h2>
                <div className="grid md:grid-cols-2 gap-6">
                  <div>
                    <DatePicker selected={date} onChange={(d) => { setDate(d); setTime(""); }} minDate={new Date().toISOString().split("T")[0]} />
                  </div>
                  <div>
                    {date ? (
                      <TimeSlotPicker slots={availability} selected={time} onSelect={setTime} isLoading={isAvailabilityLoading} />
                    ) : (
                      <div className="text-center p-8 border border-dashed rounded-xl text-slate-500 bg-slate-50">Select a date first</div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-4">
                <h2 className="text-xl font-semibold mb-4">Appointment Details</h2>
                <div>
                  <label className="block text-sm font-medium text-navy-900 mb-1">Reason for visit <span className="text-red-500">*</span></label>
                  <input
                    type="text"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="e.g. Routine checkup, Headache"
                    className="w-full px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-medical-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-navy-900 mb-1">Additional Notes (Optional)</label>
                  <textarea
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Any specific symptoms or questions..."
                    rows={4}
                    className="w-full px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-medical-500 resize-none"
                  />
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-6">
                <h2 className="text-xl font-semibold">Review & Confirm</h2>
                <div className="bg-slate-50 rounded-xl p-5 space-y-4 border border-slate-200">
                  <div className="flex justify-between pb-3 border-b border-slate-200">
                    <span className="text-slate-500">Doctor</span>
                    <span className="font-medium text-navy-900">{doctor.name}</span>
                  </div>
                  <div className="flex justify-between pb-3 border-b border-slate-200">
                    <span className="text-slate-500">Type</span>
                    <span className="font-medium text-navy-900">{type.replace("_", " ")}</span>
                  </div>
                  <div className="flex justify-between pb-3 border-b border-slate-200">
                    <span className="text-slate-500">Date & Time</span>
                    <span className="font-medium text-navy-900">{date} at {time}</span>
                  </div>
                  <div className="flex justify-between pb-3 border-b border-slate-200">
                    <span className="text-slate-500">Reason</span>
                    <span className="font-medium text-navy-900">{reason}</span>
                  </div>
                  <div className="flex justify-between pt-2">
                    <span className="text-slate-600 font-medium">Total Fee</span>
                    <span className="text-xl font-bold text-navy-900">${doctor.consultationFee || 0}</span>
                  </div>
                </div>
              </div>
            )}

            <div className="flex justify-between mt-8 pt-6 border-t border-mist">
              <Button variant="ghost" onClick={handlePrev} disabled={step === 0}>
                <ChevronLeft className="w-4 h-4 mr-2" /> Back
              </Button>
              
              {step < 3 ? (
                <Button 
                  onClick={handleNext} 
                  disabled={(step === 1 && (!date || !time)) || (step === 2 && !reason.trim())}
                >
                  Next <ChevronRight className="w-4 h-4 ml-2" />
                </Button>
              ) : (
                <Button onClick={handleBook} isLoading={isBooking}>
                  Confirm Booking
                </Button>
              )}
            </div>
            
          </div>
        </div>
      </main>
    </div>
  );
}
