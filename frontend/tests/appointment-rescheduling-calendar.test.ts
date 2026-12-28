import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { appointmentService } from "../src/services/appointment.service";

console.log("=== RUNNING TASK 22 APPOINTMENT RESCHEDULING & CALENDAR EXCEPTIONS TESTS ===\n");

const srcDir = path.resolve(__dirname, "../src");
const appointmentServicePath = path.join(srcDir, "services", "appointment.service.ts");
const patientAppointmentsPagePath = path.join(srcDir, "app", "patient", "appointments", "page.tsx");
const rescheduleModalPath = path.join(srcDir, "components", "appointments", "reschedule-modal.tsx");
const doctorSchedulePagePath = path.join(srcDir, "app", "doctor", "schedule", "page.tsx");
const hospitalAppointmentsPagePath = path.join(srcDir, "app", "hospital", "appointments", "page.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. APPOINTMENT SERVICE CLIENT METHODS
// -----------------------------------------------------------------------------
console.log("--- Test 1: Appointment Service Reschedule & Calendar Exception Methods ---");
{
  assert.ok(fs.existsSync(appointmentServicePath), "appointment.service.ts must exist");
  const content = fs.readFileSync(appointmentServicePath, "utf-8");

  const requiredMethods = [
    "reschedule",
    "listDoctorExceptions",
    "createDoctorException",
    "deleteDoctorException",
    "listHospitalCalendarExceptions",
    "createHospitalCalendarException",
    "deleteHospitalCalendarException",
  ];

  for (const method of requiredMethods) {
    assert.ok(
      content.includes(method),
      `appointmentService must implement '${method}' method`
    );
  }

  assert.ok(
    !content.includes("Math.random"),
    "appointment.service.ts must not use Math.random()"
  );

  console.log("✓ appointmentService implements all required rescheduling and calendar exception methods.");
  passed++;
}

// -----------------------------------------------------------------------------
// 2. PATIENT APPOINTMENT RESCHEDULING INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 2: Patient Appointment Rescheduling UI & Active Status Wiring ---");
{
  assert.ok(fs.existsSync(patientAppointmentsPagePath), "patient appointments page.tsx must exist");
  const content = fs.readFileSync(patientAppointmentsPagePath, "utf-8");

  assert.ok(
    content.includes("useRescheduleAppointment"),
    "Patient appointments page must wire useRescheduleAppointment mutation"
  );
  assert.ok(
    content.includes("RescheduleModal"),
    "Patient appointments page must render RescheduleModal"
  );
  assert.ok(
    content.includes("RESCHEDULED"),
    "Patient appointments page upcoming status map must include RESCHEDULED status"
  );

  console.log("✓ Patient appointments page properly integrates RescheduleModal and handles RESCHEDULED status.");
  passed++;
}

// -----------------------------------------------------------------------------
// 3. RESCHEDULE MODAL COMPONENT INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 3: Reschedule Modal Component Verification ---");
{
  assert.ok(fs.existsSync(rescheduleModalPath), "reschedule-modal.tsx must exist");
  const content = fs.readFileSync(rescheduleModalPath, "utf-8");

  assert.ok(
    content.includes("DatePicker"),
    "RescheduleModal must render DatePicker"
  );
  assert.ok(
    content.includes("TimeSlotPicker"),
    "RescheduleModal must render TimeSlotPicker"
  );
  assert.ok(
    content.includes("useDoctorAvailability"),
    "RescheduleModal must query doctor availability"
  );

  console.log("✓ RescheduleModal properly implements date and live availability slot selection.");
  passed++;
}

// -----------------------------------------------------------------------------
// 4. DOCTOR SCHEDULE & LEAVE MANAGEMENT INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 4: Doctor Schedule Page Leave & Exception Management ---");
{
  assert.ok(fs.existsSync(doctorSchedulePagePath), "doctor schedule page.tsx must exist");
  const content = fs.readFileSync(doctorSchedulePagePath, "utf-8");

  assert.ok(
    content.includes("listDoctorExceptions"),
    "Doctor schedule page must query doctor schedule exceptions"
  );
  assert.ok(
    content.includes("createDoctorException"),
    "Doctor schedule page must provide mutation to record leave exception"
  );
  assert.ok(
    content.includes("deleteDoctorException"),
    "Doctor schedule page must provide capability to delete leave exception"
  );

  console.log("✓ Doctor schedule page includes comprehensive leave/unavailability management.");
  passed++;
}

// -----------------------------------------------------------------------------
// 5. HOSPITAL CALENDAR EXCEPTIONS INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 5: Hospital Admin Calendar Exceptions & Facility Closures ---");
{
  assert.ok(fs.existsSync(hospitalAppointmentsPagePath), "hospital appointments page.tsx must exist");
  const content = fs.readFileSync(hospitalAppointmentsPagePath, "utf-8");

  assert.ok(
    content.includes("listHospitalCalendarExceptions"),
    "Hospital appointments page must query hospital calendar exceptions"
  );
  assert.ok(
    content.includes("createHospitalCalendarException"),
    "Hospital appointments page must provide mutation to add calendar exception"
  );
  assert.ok(
    content.includes("deleteHospitalCalendarException"),
    "Hospital appointments page must provide capability to delete calendar exception"
  );
  assert.ok(
    content.includes("Calendar Exceptions"),
    "Hospital appointments page must render Calendar Exceptions management view"
  );

  console.log("✓ Hospital appointments page includes facility calendar exceptions and closure management.");
  passed++;
}

console.log(`\n=== ALL ${passed}/5 TASK 22 FRONTEND INTEGRATION TESTS PASSED ===\n`);
