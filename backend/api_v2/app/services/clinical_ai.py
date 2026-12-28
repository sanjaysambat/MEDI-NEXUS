"""MediNexus AI API v2 - Clinical AI & Decision Support Service.

Provides deterministic clinical decision support, drug-drug interaction screening,
medication allergy checks, emergency red-flag detection, and guideline compliance checks.
All outputs are strictly advisory and require clinician oversight.
"""

from collections.abc import Sequence
from datetime import date, datetime, timezone
import re
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.clinical_alert import ClinicalAlert
from app.models.consent import Consent
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyPatientInfo
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.schemas.clinical_ai import (
    STANDARD_CLINICAL_DISCLAIMER,
    ClinicalAlertOut,
    ClinicalDecisionSupportIn,
    ClinicalDecisionSupportOut,
    ClinicalRiskCheckIn,
    ClinicalRiskCheckOut,
    ClinicalRuleResult,
    DrugInteractionCheckIn,
    DrugInteractionCheckOut,
    DrugInteractionItem,
    MedicationSafetyCheckIn,
    MedicationSafetyCheckOut,
    RecommendationType,
    RuleSeverity,
)

# ---------------------------------------------------------------------------
# Emergency Red Flag Terms
# ---------------------------------------------------------------------------
EMERGENCY_RED_FLAGS: tuple[str, ...] = (
    "chest pain",
    "cannot breathe",
    "can't breathe",
    "difficulty breathing",
    "shortness of breath",
    "severe bleeding",
    "unconscious",
    "loss of consciousness",
    "slurred speech",
    "face drooping",
    "sudden weakness",
    "suspected stroke",
    "anaphylaxis",
    "cyanosis",
    "cardiac arrest",
    "overdose",
)

# ---------------------------------------------------------------------------
# Curated High-Risk Reference Drug-Drug Interactions
# ---------------------------------------------------------------------------
KNOWN_DRUG_INTERACTIONS: list[dict[str, Any]] = [
    {
        "pair": frozenset({"warfarin", "aspirin"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACODYNAMIC",
        "description": "Concurrent anticoagulant and antiplatelet therapy significantly increases major gastrointestinal and systemic bleeding risk.",
        "recommendation": "Avoid concurrent use unless specifically indicated for mechanical valves/ACS; monitor INR frequently.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"warfarin", "ibuprofen"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACODYNAMIC",
        "description": "NSAIDs inhibit platelet aggregation and cause gastric mucosal damage, synergistically increasing bleeding with warfarin.",
        "recommendation": "Avoid concurrent NSAID; consider paracetamol/acetaminophen for pain relief.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"metformin", "contrast"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACOKINETIC",
        "description": "Iodinated radiocontrast media may induce acute renal impairment leading to severe lactic acidosis accumulation with metformin.",
        "recommendation": "Withhold metformin 48 hours prior to and post iodinated contrast procedure until renal function is verified normal.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"lisinopril", "spironolactone"}),
        "severity": RuleSeverity.MEDIUM,
        "type": "PHARMACODYNAMIC",
        "description": "Dual renin-angiotensin-aldosterone blockade significantly increases risk of life-threatening hyperkalemia.",
        "recommendation": "Regularly monitor serum potassium and renal function (eGFR/creatinine).",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"simvastatin", "clarithromycin"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACOKINETIC",
        "description": "Clarithromycin strongly inhibits CYP3A4, dramatically increasing statin levels and risk of rhabdomyolysis.",
        "recommendation": "Suspend simvastatin during macrolide therapy or switch to azithromycin.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"ciprofloxacin", "antacid"}),
        "severity": RuleSeverity.MEDIUM,
        "type": "PHARMACOKINETIC",
        "description": "Polyvalent cations (aluminum/magnesium) chelate fluoroquinolones, reducing antibiotic bioavailability by up to 90%.",
        "recommendation": "Administer ciprofloxacin at least 2 hours before or 4 hours after antacid.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"sertraline", "tramadol"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACODYNAMIC",
        "description": "Combined serotonergic activity increases the hazard of Serotonin Syndrome and lowers seizure threshold.",
        "recommendation": "Avoid combination or monitor closely for tremor, rigidity, hyperthermia, and autonomic instability.",
        "evidence_level": "ESTABLISHED",
    },
    {
        "pair": frozenset({"methotrexate", "ibuprofen"}),
        "severity": RuleSeverity.HIGH,
        "type": "PHARMACOKINETIC",
        "description": "NSAIDs decrease renal prostaglandin synthesis and tubular clearance of methotrexate, risking bone marrow suppression.",
        "recommendation": "Avoid high-dose NSAID co-administration; monitor complete blood counts closely.",
        "evidence_level": "ESTABLISHED",
    },
]

# Common allergy cross-reactivity families
ALLERGY_CROSS_CLASSES: dict[str, list[str]] = {
    "penicillin": ["penicillin", "amoxicillin", "ampicillin", "augmentin", "piperacillin", "ticarcillin"],
    "sulfa": ["sulfa", "sulfonamide", "bactrim", "sulfamethoxazole", "trimethoprim-sulfamethoxazole", "septra"],
    "nsaid": ["aspirin", "ibuprofen", "naproxen", "diclofenac", "ketorolac", "meloxicam", "celecoxib", "indomethacin"],
    "aspirin": ["aspirin", "acetylsalicylic acid", "asa", "ibuprofen", "naproxen"],
    "opioid": ["codeine", "morphine", "oxycodone", "hydrocodone", "fentanyl", "tramadol"],
}

# Therapeutic drug classes for duplicate therapy screening
THERAPEUTIC_CLASSES: dict[str, list[str]] = {
    "ACE_INHIBITOR": ["lisinopril", "enalapril", "ramipril", "captopril", "benazepril"],
    "ARB": ["losartan", "valsartan", "candesartan", "irbesartan", "olmesartan"],
    "BETA_BLOCKER": ["metoprolol", "atenolol", "bisoprolol", "carvedilol", "propranolol"],
    "STATIN": ["atorvastatin", "simvastatin", "rosuvastatin", "pravastatin"],
    "NSAID": ["ibuprofen", "naproxen", "diclofenac", "meloxicam", "ketorolac"],
    "SSRI": ["sertraline", "fluoxetine", "citalopram", "escitalopram", "paroxetine"],
}


class ClinicalAIService:
    """Service orchestrating clinical decision support, rule evaluation, and medication safety."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # -----------------------------------------------------------------------
    # Audit Logging
    # -----------------------------------------------------------------------

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Helper to append an audit log entry for compliance tracking."""
        try:
            entry = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=metadata,
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            await self.db.rollback()

    # -----------------------------------------------------------------------
    # Authorization & Profile Resolution
    # -----------------------------------------------------------------------

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        pat = (await self.db.execute(q)).scalar_one_or_none()
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        doc = (await self.db.execute(q)).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        if doc.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor profile must be verified for clinical access",
            )
        return doc

    async def check_doctor_patient_access(
        self, doctor_profile_id: uuid.UUID, patient_profile_id: uuid.UUID
    ) -> tuple[bool, str]:
        """Verify clinical appointment relationship, record authoring, or active consent."""
        patient = await self.db.get(PatientProfile, patient_profile_id)
        if not patient:
            return False, "PATIENT_NOT_FOUND"

        # 1. Appointment relationship
        appt_q = select(func.count(Appointment.id)).where(
            Appointment.doctor_id == doctor_profile_id,
            Appointment.patient_user_id == patient.user_id,
        )
        has_appt = (await self.db.execute(appt_q)).scalar_one() > 0
        if has_appt:
            return True, "DIRECT_APPOINTMENT_RELATIONSHIP"

        # 2. Authoring clinician
        rec_q = select(func.count(MedicalRecord.id)).where(
            MedicalRecord.doctor_id == doctor_profile_id,
            MedicalRecord.patient_id == patient_profile_id,
        )
        has_rec = (await self.db.execute(rec_q)).scalar_one() > 0
        if has_rec:
            return True, "AUTHORING_CLINICIAN"

        # 3. Active, non-expired patient consent grant
        doc_tag = f"doctor:{doctor_profile_id}"
        doc_id_str = str(doctor_profile_id)
        consent_q = select(Consent).where(
            Consent.user_id == patient.user_id,
            Consent.granted == True,
            Consent.revoked_at.is_(None),
            or_(Consent.source == doc_tag, Consent.source == doc_id_str),
        )
        consents = (await self.db.execute(consent_q)).scalars().all()
        now = datetime.now(timezone.utc)
        for c in consents:
            is_expired = False
            if c.version and c.version.startswith("exp:"):
                try:
                    exp_val = c.version.split("exp:")[1].split("|")[0].strip()
                    exp_dt = (
                        datetime.fromtimestamp(int(exp_val), tz=timezone.utc)
                        if exp_val.isdigit()
                        else datetime.fromisoformat(exp_val)
                    )
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if now > exp_dt:
                        is_expired = True
                except Exception:
                    # Fail closed when expiry timestamp cannot be parsed
                    is_expired = True
            if not is_expired:
                return True, "CONSENT_GRANTED"

        return False, "NO_RELATIONSHIP_OR_CONSENT"

    async def _validate_access(self, user: User, patient_id: uuid.UUID) -> PatientProfile:
        """Enforce strict authorization and IDOR protection on patient clinical access."""
        patient = await self.db.get(PatientProfile, patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target patient profile not found",
            )

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            if patient.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only query clinical decision support for your own profile",
                )
        elif actor_role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            allowed, _ = await self.check_doctor_patient_access(doc.id, patient.id)
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No clinical relationship or active consent exists with this patient",
                )
        elif actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to request clinical decision support",
            )

        return patient

    # -----------------------------------------------------------------------
    # Patient Clinical Context Assembly
    # -----------------------------------------------------------------------

    async def _extract_known_allergies(self, patient: PatientProfile) -> list[str]:
        """Extract and normalize all recorded patient allergies."""
        allergies: list[str] = []

        # From EmergencyPatientInfo
        info_q = select(EmergencyPatientInfo).where(EmergencyPatientInfo.patient_id == patient.id)
        info = (await self.db.execute(info_q)).scalar_one_or_none()
        if info and info.allergies:
            for item in re.split(r"[,;\n]+", info.allergies):
                cleaned = item.strip().lower()
                if cleaned and cleaned not in allergies:
                    allergies.append(cleaned)

        # From PatientProfile.emergency_notes
        if patient.emergency_notes:
            lower_notes = patient.emergency_notes.lower()
            if "allergy" in lower_notes or "allergic" in lower_notes:
                for word in ["penicillin", "sulfa", "aspirin", "nsaid", "ibuprofen", "codeine", "morphine"]:
                    if word in lower_notes and word not in allergies:
                        allergies.append(word)

        return allergies

    async def _fetch_active_prescriptions(self, patient_id: uuid.UUID) -> list[str]:
        """Fetch medicine names currently active in patient's prescriptions."""
        q = (
            select(Medicine.name)
            .join(PrescriptionItem, PrescriptionItem.medicine_id == Medicine.id)
            .join(Prescription, Prescription.id == PrescriptionItem.prescription_id)
            .where(Prescription.patient_id == patient_id, Prescription.status == "active")
        )
        rows = (await self.db.execute(q)).scalars().all()
        return [r.lower() for r in rows if r]

    # -----------------------------------------------------------------------
    # Deterministic Rule Evaluation Logic
    # -----------------------------------------------------------------------

    def evaluate_drug_allergy_rules(
        self, medications: list[str], known_allergies: list[str]
    ) -> list[ClinicalRuleResult]:
        """Evaluate medications against patient allergies deterministically."""
        alerts: list[ClinicalRuleResult] = []
        if not known_allergies:
            return alerts

        for med in medications:
            med_clean = med.strip().lower()
            for allergy in known_allergies:
                allergy_clean = allergy.strip().lower()
                is_match = False

                # Direct substring match
                if allergy_clean in med_clean or med_clean in allergy_clean:
                    is_match = True

                # Cross-reactivity family match
                if not is_match:
                    for family, members in ALLERGY_CROSS_CLASSES.items():
                        if any(m in allergy_clean for m in members):
                            if any(m in med_clean for m in members):
                                is_match = True
                                break

                if is_match:
                    alerts.append(
                        ClinicalRuleResult(
                            rule_id=f"RULE-ALLERGY-{allergy_clean.upper()[:8]}",
                            rule_name=f"Documented {allergy_clean.title()} Allergy Contraindication",
                            severity=RuleSeverity.HIGH,
                            status="TRIGGERED",
                            message=f"Proposed medication '{med}' conflicts with documented allergy '{allergy}'.",
                            rationale="Administering a contraindicated allergen carries risk of severe hypersensitivity, bronchospasm, or anaphylaxis.",
                            source_context=f"Known Allergy: {allergy}",
                            affected_entity=med,
                            recommendation_type=RecommendationType.CONTRAINDICATION_WARNING,
                        )
                    )
        return alerts

    def evaluate_duplicate_therapy_rules(
        self, proposed_medications: list[str], active_medications: list[str]
    ) -> list[ClinicalRuleResult]:
        """Detect duplicate active medications or concurrent same-class therapies."""
        alerts: list[ClinicalRuleResult] = []
        all_meds = [m.lower().strip() for m in proposed_medications]

        # 1. Check against active prescriptions
        for prop in all_meds:
            for active in active_medications:
                if prop in active or active in prop:
                    alerts.append(
                        ClinicalRuleResult(
                            rule_id="RULE-MED-DUP-ACTIVE",
                            rule_name="Duplicate Active Prescription Detected",
                            severity=RuleSeverity.MEDIUM,
                            status="TRIGGERED",
                            message=f"Proposed medication '{prop}' is already actively prescribed ('{active}').",
                            rationale="Concurrent duplicate prescriptions increase hazard of supratherapeutic dosing and adverse side effects.",
                            source_context=f"Active Prescription: {active}",
                            affected_entity=prop,
                            recommendation_type=RecommendationType.DUPLICATE_THERAPY,
                        )
                    )

        # 2. Check for therapeutic class duplication
        combined = all_meds + active_medications
        for class_name, members in THERAPEUTIC_CLASSES.items():
            matched = [m for m in combined if any(mem in m for mem in members)]
            if len(set(matched)) > 1:
                alerts.append(
                    ClinicalRuleResult(
                        rule_id=f"RULE-CLASS-DUP-{class_name}",
                        rule_name=f"Duplicate {class_name} Class Therapy",
                        severity=RuleSeverity.MEDIUM,
                        status="TRIGGERED",
                        message=f"Multiple {class_name} medications identified in concurrent regimen: {', '.join(set(matched))}.",
                        rationale="Concurrent use of multiple agents within the same pharmacological class rarely provides additive efficacy and elevates toxicity.",
                        source_context=f"Class: {class_name}",
                        affected_entity=", ".join(set(matched)),
                        recommendation_type=RecommendationType.DUPLICATE_THERAPY,
                    )
                )

        return alerts

    def evaluate_emergency_red_flags(
        self, text_sources: list[str]
    ) -> list[ClinicalRuleResult]:
        """Scan text for emergency symptoms and trigger critical safety alerts."""
        alerts: list[ClinicalRuleResult] = []
        combined_text = " ".join(t.lower() for t in text_sources if t)

        for red_flag in EMERGENCY_RED_FLAGS:
            if re.search(r"\b" + re.escape(red_flag) + r"\b", combined_text):
                alerts.append(
                    ClinicalRuleResult(
                        rule_id="RULE-EMERG-CRITICAL",
                        rule_name="Emergency Red Flag Detected",
                        severity=RuleSeverity.CRITICAL,
                        status="TRIGGERED",
                        message=f"Critical clinical sign/symptom identified: '{red_flag.title()}'.",
                        rationale="Presents potential acute hemodynamic compromise, ischemic event, or life-threatening emergency requiring urgent in-person medical evaluation.",
                        source_context=f"Detected symptom: {red_flag}",
                        affected_entity=red_flag,
                        recommendation_type=RecommendationType.EMERGENCY_ESCALATION,
                    )
                )
        return alerts

    def evaluate_age_guideline_rules(
        self, patient: PatientProfile, medications: list[str]
    ) -> list[ClinicalRuleResult]:
        """Screen medications against patient age precautions (Pediatric / Geriatric)."""
        alerts: list[ClinicalRuleResult] = []
        if not patient.date_of_birth:
            return alerts

        today = date.today()
        dob = patient.date_of_birth
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        for med in medications:
            med_clean = med.lower().strip()
            # Pediatric Aspirin Warning (< 18 yrs)
            if age < 18 and "aspirin" in med_clean:
                alerts.append(
                    ClinicalRuleResult(
                        rule_id="RULE-AGE-ASPIRIN-PEDIATRIC",
                        rule_name="Pediatric Aspirin Contraindication (Reye's Syndrome Risk)",
                        severity=RuleSeverity.HIGH,
                        status="TRIGGERED",
                        message=f"Aspirin is contraindicated in patients under 18 years of age (current age: {age}).",
                        rationale="Use of salicylates during viral illness in children and adolescents is strongly linked to fatal Reye's syndrome.",
                        source_context=f"Patient Age: {age}",
                        affected_entity=med,
                        recommendation_type=RecommendationType.CONTRAINDICATION_WARNING,
                    )
                )
            # Pediatric Fluoroquinolone Warning (< 18 yrs)
            if age < 18 and any(f in med_clean for f in ["ciprofloxacin", "levofloxacin", "moxifloxacin"]):
                alerts.append(
                    ClinicalRuleResult(
                        rule_id="RULE-AGE-FLUOROQUINOLONE",
                        rule_name="Pediatric Fluoroquinolone Precaution",
                        severity=RuleSeverity.MEDIUM,
                        status="TRIGGERED",
                        message=f"Fluoroquinolone '{med}' is generally restricted in pediatrics (age: {age}).",
                        rationale="Fluoroquinolones carry risk of arthropathy and tendon injury in juvenile populations.",
                        source_context=f"Patient Age: {age}",
                        affected_entity=med,
                        recommendation_type=RecommendationType.CLINICAL_REVIEW_REQUIRED,
                    )
                )

        return alerts

    # -----------------------------------------------------------------------
    # Pairwise Drug-Drug Interaction Engine
    # -----------------------------------------------------------------------

    def screen_pairwise_interactions(
        self, medications: list[str]
    ) -> tuple[list[DrugInteractionItem], bool]:
        """Screen all 2-combinations of medications against reference interactions."""
        interactions: list[DrugInteractionItem] = []
        has_insufficient_data = False
        cleaned_meds = [m.lower().strip() for m in medications if m.strip()]

        for i in range(len(cleaned_meds)):
            for j in range(i + 1, len(cleaned_meds)):
                med_a = cleaned_meds[i]
                med_b = cleaned_meds[j]
                pair_matched = False

                for rule in KNOWN_DRUG_INTERACTIONS:
                    target_pair = rule["pair"]
                    item1, item2 = list(target_pair)
                    if (item1 in med_a and item2 in med_b) or (item1 in med_b and item2 in med_a):
                        interactions.append(
                            DrugInteractionItem(
                                drug_a=med_a,
                                drug_b=med_b,
                                severity=rule["severity"],
                                interaction_type=rule["type"],
                                description=rule["description"],
                                clinical_recommendation=rule["recommendation"],
                                evidence_level=rule["evidence_level"],
                                data_source="MEDINEXUS_REFERENCE_RULES",
                            )
                        )
                        pair_matched = True
                        break

                if not pair_matched:
                    # Mark that an external authoritative interaction dataset was not present
                    has_insufficient_data = True

        return interactions, has_insufficient_data

    # -----------------------------------------------------------------------
    # Public Service API Methods
    # -----------------------------------------------------------------------

    async def check_medication_safety(
        self, user: User, payload: MedicationSafetyCheckIn
    ) -> MedicationSafetyCheckOut:
        """Evaluate proposed medications against patient allergies, active prescriptions, and interactions."""
        patient = await self._validate_access(user, payload.patient_id)

        # 1. Extract context
        known_allergies = await self._extract_known_allergies(patient)
        active_prescriptions = await self._fetch_active_prescriptions(patient.id)

        # 2. Run deterministic checks
        allergy_alerts = self.evaluate_drug_allergy_rules(payload.medications, known_allergies)
        duplicate_alerts = self.evaluate_duplicate_therapy_rules(payload.medications, active_prescriptions)
        interactions, _ = self.screen_pairwise_interactions(payload.medications + active_prescriptions)
        age_alerts = self.evaluate_age_guideline_rules(patient, payload.medications)
        allergy_alerts.extend(age_alerts)

        # 3. Compute overall status
        overall_status = "SAFE"
        review_required = False

        if any(a.severity in (RuleSeverity.HIGH, RuleSeverity.CRITICAL) for a in allergy_alerts):
            overall_status = "CONTRAINDICATED"
            review_required = True
        elif any(i.severity == RuleSeverity.HIGH for i in interactions):
            overall_status = "WARNING"
            review_required = True
        elif duplicate_alerts or any(i.severity == RuleSeverity.MEDIUM for i in interactions):
            overall_status = "REQUIRES_REVIEW"
            review_required = True

        # 4. Record audit log
        await self._log_audit(
            user_id=user.id,
            action="MEDICATION_SAFETY_CHECK",
            entity_type="clinical_ai",
            entity_id=str(patient.id),
            metadata={"medications_count": len(payload.medications), "status": overall_status},
        )

        return MedicationSafetyCheckOut(
            patient_id=patient.id,
            screened_medications=payload.medications,
            known_allergies=known_allergies,
            active_prescriptions_count=len(active_prescriptions),
            allergy_alerts=allergy_alerts,
            duplicate_therapy_alerts=duplicate_alerts,
            interactions=interactions,
            overall_safety_status=overall_status,
            clinician_review_required=review_required,
            disclaimer=STANDARD_CLINICAL_DISCLAIMER,
        )

    async def check_drug_interactions(
        self, user: User, payload: DrugInteractionCheckIn
    ) -> DrugInteractionCheckOut:
        """Screen a list of medications for pairwise drug-drug interactions."""
        medications_to_screen = list(payload.medications)

        # If patient_id is provided, include their active prescriptions
        if payload.patient_id:
            patient = await self._validate_access(user, payload.patient_id)
            active_meds = await self._fetch_active_prescriptions(patient.id)
            for am in active_meds:
                if am not in [m.lower() for m in medications_to_screen]:
                    medications_to_screen.append(am)

        interactions, has_insufficient = self.screen_pairwise_interactions(medications_to_screen)
        has_critical = any(i.severity in (RuleSeverity.HIGH, RuleSeverity.CRITICAL) for i in interactions)

        deferred_notice = (
            "Pairwise screening evaluated against MediNexus Reference Rules. Full exhaustive multi-database "
            "pharmacopeia integration (RxNorm/DailyMed) is currently deferred."
            if has_insufficient
            else None
        )

        await self._log_audit(
            user_id=user.id,
            action="DRUG_INTERACTION_CHECK",
            entity_type="clinical_ai",
            entity_id=str(payload.patient_id) if payload.patient_id else "global",
            metadata={"medications_count": len(medications_to_screen), "interactions_found": len(interactions)},
        )

        return DrugInteractionCheckOut(
            screened_medications=medications_to_screen,
            interactions_found=interactions,
            has_critical_interaction=has_critical,
            has_insufficient_data=has_insufficient,
            deferred_data_notice=deferred_notice,
            disclaimer=STANDARD_CLINICAL_DISCLAIMER,
        )

    async def check_clinical_risk(
        self, user: User, payload: ClinicalRiskCheckIn
    ) -> ClinicalRiskCheckOut:
        """Evaluate clinical risk factors, emergency red flags, and guideline alerts."""
        patient = await self._validate_access(user, payload.patient_id)

        text_sources: list[str] = []
        if payload.recent_symptoms:
            text_sources.extend(payload.recent_symptoms)
        if payload.clinical_notes:
            text_sources.append(payload.clinical_notes)

        # 1. Emergency red flag screening
        emergency_flags = self.evaluate_emergency_red_flags(text_sources)
        requires_escalation = len(emergency_flags) > 0

        # 2. Patient guideline alerts
        guideline_alerts: list[ClinicalRuleResult] = []

        # Age guideline check
        age_alerts = self.evaluate_age_guideline_rules(patient, [])
        guideline_alerts.extend(age_alerts)

        # Check recent reports for anomalies
        rep_q = (
            select(MedicalReport)
            .where(MedicalReport.patient_id == patient.id, MedicalReport.status == "verified")
            .order_by(desc(MedicalReport.created_at))
            .limit(5)
        )
        reports = (await self.db.execute(rep_q)).scalars().all()
        for rep in reports:
            if rep.report_text and any(
                w in rep.report_text.lower() for w in ["critical", "abnormal", "elevated troponin", "acute"]
            ):
                guideline_alerts.append(
                    ClinicalRuleResult(
                        rule_id="RULE-LAB-ANOMALY-001",
                        rule_name="Abnormal Diagnostic Report Finding",
                        severity=RuleSeverity.HIGH,
                        status="TRIGGERED",
                        message=f"Verified diagnostic report ({rep.report_type}) indicates significant clinical abnormality.",
                        rationale="Abnormal diagnostic parameters indicate organ dysfunction or acute pathology requiring prompt clinical attention.",
                        source_context=f"Report ID: {rep.id}",
                        affected_entity=rep.report_type,
                        recommendation_type=RecommendationType.CLINICAL_REVIEW_REQUIRED,
                    )
                )

        # Determine risk category
        if requires_escalation:
            risk_category = "CRITICAL"
        elif any(a.severity == RuleSeverity.HIGH for a in guideline_alerts):
            risk_category = "HIGH"
        elif guideline_alerts:
            risk_category = "MODERATE"
        else:
            risk_category = "LOW"

        # Persist alert if high or critical
        if requires_escalation or risk_category in ("HIGH", "CRITICAL"):
            try:
                alert = ClinicalAlert(
                    patient_id=patient.id,
                    alert_category="CLINICAL_SAFETY",
                    severity=risk_category,
                    title="Clinical Decision Support Risk Alert",
                    detail=emergency_flags[0].message if emergency_flags else guideline_alerts[0].message,
                    source_model="clinical_rules_engine_v2",
                    status="ACTIVE",
                    dedup_key=f"risk_{patient.id}_{risk_category}_{datetime.now(timezone.utc).strftime('%Y%m%d%H')}",
                )
                self.db.add(alert)
                await self.db.commit()
            except Exception:
                await self.db.rollback()

        await self._log_audit(
            user_id=user.id,
            action="CLINICAL_RISK_CHECK",
            entity_type="clinical_ai",
            entity_id=str(patient.id),
            metadata={"risk_category": risk_category, "requires_escalation": requires_escalation},
        )

        return ClinicalRiskCheckOut(
            patient_id=patient.id,
            risk_category=risk_category,
            active_alerts_count=len(emergency_flags) + len(guideline_alerts),
            emergency_red_flags=emergency_flags,
            guideline_alerts=guideline_alerts,
            requires_immediate_escalation=requires_escalation,
            disclaimer=STANDARD_CLINICAL_DISCLAIMER,
        )

    async def get_patient_alerts(
        self, user: User, patient_id: uuid.UUID
    ) -> list[ClinicalAlertOut]:
        """Retrieve active clinical intelligence alerts for an authorized patient."""
        patient = await self._validate_access(user, patient_id)

        q = (
            select(ClinicalAlert)
            .where(ClinicalAlert.patient_id == patient.id, ClinicalAlert.status == "ACTIVE")
            .order_by(desc(ClinicalAlert.created_at))
            .limit(50)
        )
        alerts = (await self.db.execute(q)).scalars().all()

        await self._log_audit(
            user_id=user.id,
            action="VIEW_CLINICAL_ALERTS",
            entity_type="clinical_alerts",
            entity_id=str(patient.id),
        )

        return [ClinicalAlertOut.model_validate(a) for a in alerts]

    async def generate_decision_support(
        self, user: User, payload: ClinicalDecisionSupportIn
    ) -> ClinicalDecisionSupportOut:
        """Comprehensive decision support combining rules, interaction screening, and clinical summaries."""
        patient = await self._validate_access(user, payload.patient_id)

        # 1. Gather factual data
        known_allergies = await self._extract_known_allergies(patient)
        active_prescriptions = await self._fetch_active_prescriptions(patient.id)

        records_count = (
            await self.db.execute(
                select(func.count(MedicalRecord.id)).where(MedicalRecord.patient_id == patient.id)
            )
        ).scalar_one()

        reports_count = (
            await self.db.execute(
                select(func.count(MedicalReport.id)).where(
                    MedicalReport.patient_id == patient.id, MedicalReport.status == "verified"
                )
            )
        ).scalar_one()

        # 2. Evaluate proposed medications or existing
        meds_to_evaluate = list(payload.proposed_medications or [])
        allergy_alerts = self.evaluate_drug_allergy_rules(meds_to_evaluate, known_allergies)
        duplicate_alerts = self.evaluate_duplicate_therapy_rules(meds_to_evaluate, active_prescriptions)
        interactions, _ = self.screen_pairwise_interactions(meds_to_evaluate + active_prescriptions)
        age_alerts = self.evaluate_age_guideline_rules(patient, meds_to_evaluate)

        # 3. Evaluate encounter notes for emergency red flags
        text_sources = [payload.encounter_notes] if payload.encounter_notes else []
        emergency_flags = self.evaluate_emergency_red_flags(text_sources)

        all_rules = emergency_flags + allergy_alerts + duplicate_alerts + age_alerts
        requires_escalation = len(emergency_flags) > 0
        review_required = requires_escalation or any(
            r.severity in (RuleSeverity.HIGH, RuleSeverity.CRITICAL) for r in all_rules
        ) or any(i.severity == RuleSeverity.HIGH for i in interactions)

        # 4. Formulate structured clinician suggestions (explicitly advisory)
        ai_suggestions: list[str] = []
        if requires_escalation:
            ai_suggestions.append("Immediate emergency clinical evaluation recommended due to detected red-flag symptoms.")
        if allergy_alerts:
            ai_suggestions.append("Verify patient allergy records and consider non-cross-reactive pharmacological alternatives.")
        if interactions:
            ai_suggestions.append("Review concurrent drug administration schedule to mitigate pharmacodynamic interaction risks.")
        if not all_rules:
            ai_suggestions.append("No immediate contraindications detected based on current formulary rules and documented allergies.")

        deferred_sources = [
            "External comprehensive pharmacopeia (RxNorm/DailyMed API)",
            "Real-time genomic variant contraindication screening",
            "Continuous telemetry AI waveform interpretation",
        ]

        await self._log_audit(
            user_id=user.id,
            action="CLINICAL_DECISION_SUPPORT_REQUEST",
            entity_type="clinical_ai",
            entity_id=str(patient.id),
            metadata={"rules_triggered": len(all_rules), "interactions": len(interactions)},
        )

        return ClinicalDecisionSupportOut(
            patient_id=patient.id,
            patient_summary={
                "blood_group": patient.blood_group,
                "gender": patient.gender,
                "city": patient.city,
                "known_allergies": known_allergies,
            },
            factual_clinical_data={
                "active_prescriptions_count": len(active_prescriptions),
                "total_medical_records": records_count,
                "total_verified_reports": reports_count,
            },
            deterministic_rules=all_rules,
            drug_interactions=interactions,
            ai_suggestions=ai_suggestions,
            deferred_sources=deferred_sources,
            clinician_review_required=review_required,
            requires_emergency_escalation=requires_escalation,
            disclaimer=STANDARD_CLINICAL_DISCLAIMER,
        )
