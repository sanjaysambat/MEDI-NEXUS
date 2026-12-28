"use client";

import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";

interface CancelModalProps {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  isLoading?: boolean;
}

export function CancelModal({ open, onClose, onConfirm, isLoading }: CancelModalProps) {
  return (
    <Modal open={open} onClose={onClose} title="Cancel Appointment">
      <div className="space-y-4">
        <p className="text-slate-600">Are you sure you want to cancel this appointment? This action cannot be undone.</p>
        <div className="flex justify-end gap-3 pt-4">
          <Button variant="ghost" onClick={onClose} disabled={isLoading}>Back</Button>
          <Button variant="danger" onClick={onConfirm} isLoading={isLoading}>Yes, Cancel</Button>
        </div>
      </div>
    </Modal>
  );
}
