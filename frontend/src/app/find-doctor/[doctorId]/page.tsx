"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useDoctor, useDoctorAvailability } from "@/hooks/use-queries";
import { Navbar } from "@/components/layout/navbar";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/ui/badge";
import { MapPin, Star, Clock, FileText } from "lucide-react";
import { DatePicker } from "@/components/appointments/date-picker";
import { TimeSlotPicker } from "@/components/appointments/time-slot-picker";
import { Button } from "@/components/ui/button";

export default function DoctorDetailPage({ params }: { params: Promise<{ doctorId: string }> }) {
  const { doctorId } = use(params);
  const { data: doctor, isLoading } = useDoctor(doctorId);
  const [date, setDate] = useState<string>("");
  const { data: availability, isLoading: isAvailabilityLoading } = useDoctorAvailability(doctorId, date);
  const [selectedTime, setSelectedTime] = useState("");

  if (isLoading) {
    return <div className="min-h-screen bg-mist p-8"><Skeleton className="h-96 max-w-4xl mx-auto rounded-card" /></div>;
  }

  if (!doctor) {
    return <div className="min-h-screen bg-mist p-8 text-center text-slate-500">Doctor not found</div>;
  }

  const isVerified = doctor.verification === "VERIFIED";

  return (
    <div className="min-h-screen bg-mist flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8">
        <div className="grid md:grid-cols-3 gap-8">
          
          <div className="md:col-span-2 space-y-6">
            <div className="bg-white rounded-card p-6 sm:p-8 shadow-sm border border-slate-200">
              <div className="flex justify-between items-start mb-6">
                <div>
                  <div className="flex items-center gap-3 mb-2">
                    <h1 className="text-3xl font-bold text-navy-900">{doctor.name}</h1>
                    {isVerified && <StatusBadge status="Verified" tone="ok" />}
                  </div>
                  <p className="text-lg text-medical-600 font-medium">{doctor.specialty} {doctor.subSpecialty ? `· ${doctor.subSpecialty}` : ""}</p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4 mb-8">
                <div className="flex items-center gap-2 text-slate-600">
                  <Star className="w-5 h-5 text-amber-400" />
                  <span>{doctor.experienceYears} years experience</span>
                </div>
                <div className="flex items-center gap-2 text-slate-600">
                  <MapPin className="w-5 h-5 text-slate-400" />
                  <span>{doctor.hospital || "Independent Practice"}</span>
                </div>
                <div className="flex items-center gap-2 text-slate-600">
                  <FileText className="w-5 h-5 text-slate-400" />
                  <span>{doctor.qualification}</span>
                </div>
                <div className="flex items-center gap-2 text-slate-600">
                  <Clock className="w-5 h-5 text-slate-400" />
                  <span>{doctor.consultationModes.replace("_", " ")}</span>
                </div>
              </div>

              {doctor.bio && (
                <div>
                  <h2 className="text-xl font-semibold text-navy-900 mb-3">About</h2>
                  <p className="text-slate-600 leading-relaxed">{doctor.bio}</p>
                </div>
              )}
            </div>

            <div className="bg-white rounded-card p-6 shadow-sm border border-slate-200">
              <h2 className="text-xl font-semibold text-navy-900 mb-4">Check Availability</h2>
              <div className="flex flex-col sm:flex-row gap-6">
                <div>
                  <DatePicker selected={date} onChange={setDate} minDate={new Date().toISOString().split("T")[0]} />
                </div>
                <div className="flex-1">
                  {date ? (
                    <div className="space-y-4">
                      <h3 className="font-medium text-navy-900">Available Slots</h3>
                      <TimeSlotPicker 
                        slots={availability} 
                        selected={selectedTime} 
                        onSelect={setSelectedTime} 
                        isLoading={isAvailabilityLoading} 
                      />
                    </div>
                  ) : (
                    <div className="h-full flex items-center justify-center text-slate-500 bg-slate-50 rounded-xl border border-dashed border-slate-200 p-8 text-center">
                      Select a date to view available time slots
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="md:col-span-1 space-y-6">
            <div className="bg-white rounded-card p-6 shadow-sm border border-slate-200 sticky top-24">
              <h3 className="font-semibold text-navy-900 text-lg mb-4">Book Appointment</h3>
              
              <div className="space-y-4 mb-6">
                <div className="flex justify-between py-2 border-b border-mist">
                  <span className="text-slate-500">Consultation Fee</span>
                  <span className="font-medium text-navy-900">${doctor.consultationFee || 0}</span>
                </div>
                {date && selectedTime && (
                  <>
                    <div className="flex justify-between py-2 border-b border-mist">
                      <span className="text-slate-500">Date</span>
                      <span className="font-medium text-navy-900">{date}</span>
                    </div>
                    <div className="flex justify-between py-2 border-b border-mist">
                      <span className="text-slate-500">Time</span>
                      <span className="font-medium text-navy-900">{selectedTime}</span>
                    </div>
                  </>
                )}
              </div>

              <Link href={`/find-doctor/${doctor.id}/book${date && selectedTime ? `?date=${date}&time=${selectedTime}` : ''}`}>
                <Button className="w-full h-12 text-lg">Proceed to Booking</Button>
              </Link>
            </div>
          </div>
          
        </div>
      </main>
    </div>
  );
}
