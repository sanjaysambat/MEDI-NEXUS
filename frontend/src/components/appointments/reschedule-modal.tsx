"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { DatePicker } from "./date-picker";
import { TimeSlotPicker } from "./time-slot-picker";
import { useDoctorAvailability } from "@/hooks/use-queries";

interface RescheduleModalProps {
  open: boolean;
  onClose: () => void;
  onConfirm: (date: string, time: string) => void;
  doctorId: string;
  isLoading?: boolean;
}

export function RescheduleModal({ open, onClose, onConfirm, doctorId, isLoading }: RescheduleModalProps) {
  const [date, setDate] = useState<string>("");
  const [time, setTime] = useState<string>("");

  const { data: availability, isLoading: isSlotsLoading } = useDoctorAvailability(doctorId, date);

  const handleConfirm = () => {
    if (date && time) {
      onConfirm(date, time);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Reschedule Appointment" className="max-w-3xl">
      <div className="grid md:grid-cols-2 gap-6">
        <div>
          <h3 className="text-sm font-medium text-navy-900 mb-3">Select New Date</h3>
          <DatePicker selected={date} onChange={(d) => { setDate(d); setTime(""); }} />
        </div>
        <div>
          <h3 className="text-sm font-medium text-navy-900 mb-3">Select New Time</h3>
          {date ? (
            <TimeSlotPicker 
              slots={availability} 
              selected={time} 
              onSelect={setTime} 
              isLoading={isSlotsLoading} 
            />
          ) : (
            <div className="text-sm text-slate-500 p-4 border border-dashed rounded-lg text-center">
              Please select a date first
            </div>
          )}
        </div>
      </div>
      <div className="flex justify-end gap-3 mt-6 pt-4 border-t border-mist">
        <Button variant="ghost" onClick={onClose} disabled={isLoading}>Cancel</Button>
        <Button onClick={handleConfirm} disabled={!date || !time || isLoading} isLoading={isLoading}>
          Confirm Reschedule
        </Button>
      </div>
    </Modal>
  );
}
