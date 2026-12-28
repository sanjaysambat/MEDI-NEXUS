# Entity Relationship Overview

Users
-> Patients
-> Doctors
-> Hospitals

Patients
-> Encounters
-> Appointments
-> Medical Records
-> Reports
-> Prescriptions
-> Insurance Policies
-> AI Analysis Results
-> Consents

Doctors
-> Appointments
-> Prescriptions
-> Medical Records
-> Doctor Schedules

Hospitals
-> Departments
-> Doctor Assignments
-> Appointments
-> Claims

Medical Records
-> Documents
-> Reports
-> X-ray Records

Appointments
-> Lab Orders
-> Insurance Claims
-> Encounters

Insurance
-> Claims
-> Pre-Authorizations

AI
-> Conversations
-> Messages
-> Analysis Results
-> Predictions

Consent and Audit
-> Consents
-> Audit Logs

This is the main longitudinal healthcare data flow used by MediNexus.
