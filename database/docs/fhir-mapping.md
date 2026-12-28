# FHIR Mapping Notes

This file outlines how the MediNexus schema can map to common FHIR resources in the future.

## Core mapping

- Users -> FHIR Patient or Practitioner depending on role
- Patients -> FHIR Patient
- Doctors -> FHIR Practitioner
- Hospitals -> FHIR Organization
- Encounters -> FHIR Encounter
- Appointments -> FHIR Appointment
- Medical Records -> FHIR DiagnosticReport / DocumentReference
- Observations -> FHIR Observation
- Prescriptions -> FHIR MedicationRequest
- Medicines -> FHIR Medication
- Insurance Policies -> FHIR Coverage
- Claim Documents -> FHIR DocumentReference
- AI results -> FHIR DiagnosticReport with provenance metadata

## Notes

- Keep a separate clinical data model and a future FHIR mapping layer.
- Do not treat AI-generated output as a definitive diagnosis.
- Preserve source IDs and timestamps for traceability.

## Recommended future step

Add a dedicated `fhir_resource_map` table or service layer that stores source entity IDs and FHIR resource identifiers as the integration grows.
