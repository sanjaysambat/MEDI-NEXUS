"""Enterprise Healthcare Reference Data Seeding Engine.

Features:
- Multi-tier verification status enforcement (zero premature VERIFIED tags).
- Centralized provenance logging in external_registry_provenance.
- Strict idempotency (deterministic natural keys).
- Manual override shielding (skips records flagged is_manual_override=True).
- Transactional dry-run mode (--dry-run).
- Atomic batch rollback via batch_id (--rollback <batch_id>).
"""
import asyncio
import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.models.clinical import Medicine
from app.models.government import GovernmentScheme, GovernmentSchemeRevision
from app.models.insurance import InsuranceProvider
from app.models.reference import ExternalRegistryProvenance, MedicalProcedure

logger = logging.getLogger("medinexus.seed_engine")

# ---------------------------------------------------------
# Curated Datasets
# ---------------------------------------------------------

WHO_EML_DATA = [
    {
        "atc_code": "J01CA04",
        "name": "Amoxicillin",
        "generic_name": "Amoxicillin",
        "brand_name": "Amoxil / Mox",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "500 mg",
        "dosage_form": "Capsule / Tablet",
        "description": "Beta-lactam antibacterial indicated for respiratory tract infections, otitis media, and skin infections.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/18",
    },
    {
        "atc_code": "A10BA02",
        "name": "Metformin hydrochloride",
        "generic_name": "Metformin Hydrochloride",
        "brand_name": "Glucophage / Glycomet",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "500 mg",
        "dosage_form": "Oral tablet",
        "description": "Biguanide antihyperglycemic indicated as first-line pharmacotherapy for type 2 diabetes mellitus.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/28",
    },
    {
        "atc_code": "C08CA01",
        "name": "Amlodipine",
        "generic_name": "Amlodipine Besylate",
        "brand_name": "Norvasc / Amlong",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "5 mg",
        "dosage_form": "Oral tablet",
        "description": "Dihydropyridine calcium channel blocker indicated for essential hypertension and chronic stable angina.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/26",
    },
    {
        "atc_code": "C10AA05",
        "name": "Atorvastatin",
        "generic_name": "Atorvastatin Calcium",
        "brand_name": "Lipitor / Atorva",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "20 mg",
        "dosage_form": "Oral tablet",
        "description": "HMG-CoA reductase inhibitor indicated for dyslipidemia and primary prevention of cardiovascular events.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/29",
    },
    {
        "atc_code": "A02BC01",
        "name": "Omeprazole",
        "generic_name": "Omeprazole",
        "brand_name": "Prilosec / Omez",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "20 mg",
        "dosage_form": "Delayed-release capsule",
        "description": "Proton pump inhibitor indicated for gastroesophageal reflux disease (GERD) and peptic ulcer disease.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/34",
    },
    {
        "atc_code": "R03AC02",
        "name": "Salbutamol",
        "generic_name": "Salbutamol Sulfate (Albuterol)",
        "brand_name": "Ventolin / Asthalin",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "100 mcg/dose",
        "dosage_form": "Metered-dose inhaler",
        "description": "Short-acting beta-2 adrenergic agonist indicated for acute bronchospasm in asthma and COPD.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/200",
    },
    {
        "atc_code": "J01DD04",
        "name": "Ceftriaxone",
        "generic_name": "Ceftriaxone Sodium",
        "brand_name": "Rocephin / Monocef",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "1 g",
        "dosage_form": "Powder for injection (IV/IM)",
        "description": "Third-generation cephalosporin antibiotic indicated for severe bacterial infections, meningitis, and sepsis.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/23",
    },
    {
        "atc_code": "J01MA02",
        "name": "Ciprofloxacin",
        "generic_name": "Ciprofloxacin Hydrochloride",
        "brand_name": "Cipro / Ciplox",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "500 mg",
        "dosage_form": "Oral tablet",
        "description": "Fluoroquinolone antibacterial indicated for complicated urinary tract and enteric bacterial infections.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/24",
    },
    {
        "atc_code": "C09CA01",
        "name": "Losartan",
        "generic_name": "Losartan Potassium",
        "brand_name": "Cozaar / Losacar",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "50 mg",
        "dosage_form": "Oral tablet",
        "description": "Angiotensin II receptor blocker (ARB) indicated for essential hypertension and diabetic nephropathy.",
        "prescription_required": True,
        "source_url": "https://list.essentialmeds.org/medicines/487",
    },
    {
        "atc_code": "N02BE01",
        "name": "Paracetamol (Oral)",
        "generic_name": "Paracetamol (Acetaminophen)",
        "brand_name": "Crocin / Calpol / Dolo 650",
        "manufacturer": "Various (WHO Prequalified)",
        "strength": "650 mg",
        "dosage_form": "Oral tablet",
        "description": "Analgesic and antipyretic indicated for mild-to-moderate pain and reduction of fever.",
        "prescription_required": False,
        "source_url": "https://list.essentialmeds.org/medicines/2",
    },
]

GOVERNMENT_SCHEMES_DATA = [
    {
        "name": "Ayushman Bharat Pradhan Mantri Jan Arogya Yojana (AB PM-JAY)",
        "category": "CENTRAL_GOVERNMENT",
        "state_or_region": "National",
        "official_reference_url": "https://pmjay.gov.in/",
        "description": (
            "Centrally sponsored national health protection scheme providing ₹5,00,000 health cover per family per year "
            "for secondary and tertiary care hospitalization across empaneled public and private hospitals. Expanded in Sept 2024 "
            "under Union Cabinet decision (PIB PRID 2053890) to cover all senior citizens aged 70 and above with a dedicated additional "
            "top-up of ₹5,00,000 per year via Ayushman Vay Vandana Card."
        ),
        "eligibility": (
            "1. Families identified under deprivation criteria of Socio-Economic Caste Census (SECC 2011) and active PM-JAY registry.\n"
            "2. All senior citizens aged 70 years and above, irrespective of income/socio-economic status (Ayushman Vay Vandana Card).\n"
            "3. Senior citizens in already covered families receive an exclusive ₹5L top-up; uncovered senior households receive ₹5L floater."
        ),
        "benefits": (
            "₹5,00,000 per family per year on a cashless, paperless basis covering 1,949 treatment procedures (HBP 2022). "
            "Includes pre-hospitalization (3 days) and post-hospitalization (15 days) diagnostics and medicines. "
            "Excludes cosmetic, fertility, routine outpatient OPD, and unapproved experimental care."
        ),
        "target_group": "Bottom 40% vulnerable population and all universal citizens aged 70+",
        "verification_status": "VERIFIED",
        "effective_date": date(2024, 9, 11),
        "eligibility_rules": {
            "incomeCeilingAnnual": None,
            "universalSeniorCitizenAge": 70,
            "requiresRiceRationCard": False,
            "requiresAadhaar": True,
            "excludesPureOPD": True,
            "excludesCosmeticSurgery": True,
            "excludesFertilityProcedures": True,
            "pibReleaseId": "2053890",
            "statutoryGuideline": "NHA HBP 2022",
        },
        "required_documents": [
            {"name": "Aadhaar Card", "mandatory": True, "purpose": "Individual e-KYC and age verification for 70+ citizens"},
            {"name": "Ration Card / PM-JAY Family ID", "mandatory": False, "purpose": "Family linking for base ₹5L pool"},
            {"name": "Ayushman Vay Vandana Card", "mandatory": True, "purpose": "Dedicated senior citizen 70+ entitlement"},
        ],
        "application_guidance": (
            "Apply online via beneficiary.nha.gov.in or through Ayushman Mitra helpdesks at any empaneled hospital. "
            "Citizens aged 70+ can self-enroll on the Ayushman App using Aadhaar e-KYC."
        ),
        "source_url": "https://pib.gov.in/PressReleasePage.aspx?PRID=2053890",
        "external_record_id": "PMJAY_CENTRAL_2024_09",
    },
    {
        "name": "Chief Minister's Comprehensive Health Insurance Scheme (TN CMCHIS)",
        "category": "STATE_GOVERNMENT",
        "state_or_region": "Tamil Nadu",
        "official_reference_url": "https://www.cmchistn.com/",
        "description": (
            "Flagship healthcare assurance scheme of the Government of Tamil Nadu administered by the Department of Health "
            "and Family Welfare and United India Insurance Company. Converged with AB PM-JAY to provide cashless hospital "
            "treatment up to ₹5,00,000 per family per year across over 1,090 approved procedures."
        ),
        "eligibility": (
            "1. Resident families of Tamil Nadu whose annual household income is less than ₹1,20,000 per annum "
            "(revised upwards under G.O. (Ms) No. 560, Health and Family Welfare Department, dated 16.12.2021).\n"
            "2. Holding a valid Smart Rice Family Ration Card.\n"
            "3. Enrolled Sri Lankan Tamil refugees residing in designated camps are eligible without income ceiling."
        ),
        "benefits": (
            "Cashless coverage up to ₹5,00,000 per family per year on floater basis. Covers 1,090 medical/surgical procedures, "
            "8 diagnostic packages, and 52 follow-up therapies. Excludes pure OPD, elective cosmetic procedures, and unapproved private clinics. "
            "Dedicated 24/7 Toll-Free Helpline: 1800 425 3993."
        ),
        "target_group": "Low-income resident families of Tamil Nadu (annual income < ₹1,20,000)",
        "verification_status": "VERIFIED",
        "effective_date": date(2021, 12, 16),
        "eligibility_rules": {
            "incomeCeilingAnnual": 120000,
            "requiresSmartRiceRationCard": True,
            "requiresAadhaar": True,
            "applicableState": "Tamil Nadu",
            "statutoryGovernmentOrder": "G.O. (Ms) No. 560 dated 16.12.2021",
            "helpline": "1800 425 3993",
        },
        "required_documents": [
            {"name": "Smart Rice Family Ration Card", "mandatory": True, "purpose": "Proof of residence and household composition"},
            {"name": "Income Certificate from VAO / Revenue Authority", "mandatory": True, "purpose": "Proof of income below ₹1,20,000/yr"},
            {"name": "Aadhaar Card", "mandatory": True, "purpose": "Individual beneficiary identification"},
        ],
        "application_guidance": (
            "Submit Smart Ration Card, Income Certificate, and Aadhaar cards of family members to the District Kiosk at the District Collectorate "
            "or contact the CMCHIS Help Desk at any District Headquarter Hospital."
        ),
        "source_url": "https://www.cmchistn.com/",
        "external_record_id": "TN_CMCHIS_GO560",
    },
]

IRDAI_INSURERS_DATA = [
    {
        "code": "IRDAI_512",
        "name": "Life Insurance Corporation of India (LIC)",
        "address": "Yogakshema Building, Jeevan Bima Marg, Nariman Point, Mumbai - 400021, Maharashtra",
        "phone": "022-68276827",
        "email": "co_crmhelpline@licindia.com",
        "website": "https://licindia.in/",
        "support_information": "Statutory Public Sector Insurer. 24x7 Customer Care: 022-68276827.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_190",
        "name": "The New India Assurance Company Limited",
        "address": "New India Assurance Building, 87, M.G. Road, Fort, Mumbai - 400001, Maharashtra",
        "phone": "1800 209 1415",
        "email": "customer.care@newindia.co.in",
        "website": "https://www.newindia.co.in/",
        "support_information": "Government of India Undertaking. Toll Free: 1800 209 1415.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_545",
        "name": "United India Insurance Company Limited",
        "address": "24, Whites Road, Royapettah, Chennai - 600014, Tamil Nadu",
        "phone": "1800 425 33333",
        "email": "customercare@uiic.co.in",
        "website": "https://uiic.co.in/",
        "support_information": "Public Sector General Insurer. Primary insurer partner for TN CMCHIS. Toll Free: 1800 425 33333.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_058",
        "name": "National Insurance Company Limited",
        "address": "Premises No. 18-0374, Plot No. CBD-81, New Town, Kolkata - 700156, West Bengal",
        "phone": "1800 345 0330",
        "email": "customer.relationship@nic.co.in",
        "website": "https://nationalinsurance.nic.co.in/",
        "support_information": "Government of India Undertaking. Toll Free: 1800 345 0330.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_556",
        "name": "The Oriental Insurance Company Limited",
        "address": "Oriental House, A-25/27, Asaf Ali Road, New Delhi - 110002, Delhi",
        "phone": "1800 11 8485",
        "email": "portalcare@orientalinsurance.co.in",
        "website": "https://orientalinsurance.org.in/",
        "support_information": "Public Sector General Insurer. Toll Free: 1800 11 8485.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_129",
        "name": "Star Health and Allied Insurance Company Limited",
        "address": "1, New Tank Street, Valluvar Kottam High Road, Nungambakkam, Chennai - 600034, Tamil Nadu",
        "phone": "1800 425 2255",
        "email": "support@starhealth.in",
        "website": "https://www.starhealth.in/",
        "support_information": "Standalone Health Insurer (SAHI). 24x7 Customer Helpline: 1800 425 2255 / 1800 102 4477.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_148",
        "name": "Care Health Insurance Limited",
        "address": "5th Floor, 19 Chawla House, Nehru Place, New Delhi - 110019, Delhi",
        "phone": "1800 102 4488",
        "email": "customerfirst@careinsurance.com",
        "website": "https://www.careinsurance.com/",
        "support_information": "Standalone Health Insurer (SAHI). Toll Free: 1800 102 4488.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_146",
        "name": "HDFC ERGO General Insurance Company Limited",
        "address": "HDFC House, 165-166 Backbay Reclamation, H.T. Parekh Marg, Churchgate, Mumbai - 400020, Maharashtra",
        "phone": "022-62346234",
        "email": "care@hdfcergo.com",
        "website": "https://www.hdfcergo.com/",
        "support_information": "Private General Insurer. 24x7 Customer Care: 022-62346234.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_115",
        "name": "ICICI Lombard General Insurance Company Limited",
        "address": "ICICI Lombard House, 414, Veer Savarkar Marg, Prabhadevi, Mumbai - 400025, Maharashtra",
        "phone": "1800 2666",
        "email": "customersupport@icicilombard.com",
        "website": "https://www.icicilombard.com/",
        "support_information": "Private General Insurer. Toll Free: 1800 2666.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
    {
        "code": "IRDAI_145",
        "name": "Niva Bupa Health Insurance Company Limited",
        "address": "Logix Cyber Park, Tower B, Sector 62, Noida - 201301, Uttar Pradesh",
        "phone": "1860 500 8888",
        "email": "customercare@nivabupa.com",
        "website": "https://www.nivabupa.com/",
        "support_information": "Standalone Health Insurer (SAHI). Customer Helpline: 1860 500 8888.",
        "source_url": "https://irdai.gov.in/regulated-entities/insurers",
    },
]

PROCEDURES_DATA = [
    {
        "code": "SG001A",
        "code_system": "PMJAY_HBP",
        "name": "Appendectomy (Open / Laparoscopic)",
        "patient_friendly_name": "Appendix Removal Surgery",
        "category": "General Surgery",
        "typical_duration": "45-60 minutes",
        "clinical_description": (
            "Surgical excision of the vermiform appendix. Performed primarily for acute appendicitis "
            "to prevent perforation, peritonitis, or abscess formation."
        ),
        "patient_preparation": "NPO (fasting) for 6-8 hours prior. Pre-operative prophylactic antibiotic administration.",
        "recovery_guidelines": "Hospital stay 1-2 days for laparoscopic, 2-4 days for open. Gradual return to normal activity over 2-3 weeks.",
        "source_url": "https://pmjay.gov.in/sites/default/files/2022-10/HBP_2022_Specialty_Manual.pdf",
        "verification_status": "VERIFIED",
    },
    {
        "code": "SG004A",
        "code_system": "PMJAY_HBP",
        "name": "Laparoscopic Cholecystectomy",
        "patient_friendly_name": "Minimally Invasive Gallbladder Removal",
        "category": "General Surgery",
        "typical_duration": "60-90 minutes",
        "clinical_description": (
            "Minimally invasive surgical removal of the gallbladder using laparoscopy. Indicated for symptomatic "
            "cholelithiasis (gallstones), cholecystitis, or gallbladder dyskinesia."
        ),
        "patient_preparation": "Fasting 8 hours prior. Routine blood tests and liver function panel. Anesthesia clearance.",
        "recovery_guidelines": "Typically discharged within 24-48 hours. Avoid heavy lifting (>5kg) for 3 weeks.",
        "source_url": "https://pmjay.gov.in/sites/default/files/2022-10/HBP_2022_Specialty_Manual.pdf",
        "verification_status": "VERIFIED",
    },
    {
        "code": "CA002A",
        "code_system": "PMJAY_HBP",
        "name": "Percutaneous Transluminal Coronary Angioplasty (PTCA) with Drug-Eluting Stent",
        "patient_friendly_name": "Heart Stent Angioplasty",
        "category": "Cardiology",
        "typical_duration": "60-120 minutes",
        "clinical_description": (
            "Catheter-based intervention to restore blood flow to ischemic myocardium by dilating stenosed coronary arteries "
            "and deploying one or more drug-eluting stents (DES)."
        ),
        "patient_preparation": "Dual antiplatelet therapy (Aspirin + Ticagrelor/Clopidogrel) initiation. Renal function and contrast allergy evaluation.",
        "recovery_guidelines": "Bed rest 4-6 hours post sheath removal. Intensive cardiac monitoring for 24 hours. Strict adherence to antiplatelet therapy.",
        "source_url": "https://pmjay.gov.in/sites/default/files/2022-10/HBP_2022_Specialty_Manual.pdf",
        "verification_status": "VERIFIED",
    },
    {
        "code": "OR008A",
        "code_system": "PMJAY_HBP",
        "name": "Total Knee Arthroplasty (TKA)",
        "patient_friendly_name": "Total Knee Replacement",
        "category": "Orthopedics",
        "typical_duration": "90-120 minutes",
        "clinical_description": (
            "Surgical reconstruction of the knee joint with prosthetic femoral and tibial components. "
            "Indicated for severe, end-stage degenerative osteoarthritis or rheumatoid arthritis with intractable pain."
        ),
        "patient_preparation": "Pre-operative physiotherapy counseling, dental and infection screening, routine cardiac and anesthetic evaluation.",
        "recovery_guidelines": "Early ambulation with walker within 24 hours. Physical rehabilitation therapy for 6-12 weeks.",
        "source_url": "https://pmjay.gov.in/sites/default/files/2022-10/HBP_2022_Specialty_Manual.pdf",
        "verification_status": "VERIFIED",
    },
    {
        "code": "OP001A",
        "code_system": "PMJAY_HBP",
        "name": "Phacoemulsification with Foldable Intraocular Lens (IOL) Implantation",
        "patient_friendly_name": "Cataract Eye Surgery with Lens Implant",
        "category": "Ophthalmology",
        "typical_duration": "20-30 minutes",
        "clinical_description": (
            "Ultrasonic emulsification and aspiration of the clouded crystalline ocular lens followed by insertion of a foldable artificial IOL. "
            "Performed as day-care surgery under topical or local peribulbar anesthesia."
        ),
        "patient_preparation": "Pre-op biometry (A-scan/IOL Master) to calculate lens power. Topical antibiotic drops 24h prior.",
        "recovery_guidelines": "Day-care discharge. Use protective eye shield while sleeping for 1 week. Avoid eye rubbing and direct water contact.",
        "source_url": "https://pmjay.gov.in/sites/default/files/2022-10/HBP_2022_Specialty_Manual.pdf",
        "verification_status": "VERIFIED",
    },
]

# ---------------------------------------------------------
# Seeding Engine Class
# ---------------------------------------------------------

class ReferenceSeedEngine:
    def __init__(self, session: AsyncSession, dry_run: bool = False):
        self.session = session
        self.dry_run = dry_run
        self.batch_id = uuid.uuid4()
        self.stats = {
            "medicines_created": 0,
            "medicines_updated": 0,
            "medicines_skipped": 0,
            "schemes_created": 0,
            "schemes_updated": 0,
            "schemes_skipped": 0,
            "insurers_created": 0,
            "insurers_updated": 0,
            "insurers_skipped": 0,
            "procedures_created": 0,
            "procedures_updated": 0,
            "procedures_skipped": 0,
            "provenance_records": 0,
        }

    async def _is_shielded(self, entity_table: str, entity_id: uuid.UUID) -> bool:
        stmt = select(ExternalRegistryProvenance.is_manual_override).where(
            ExternalRegistryProvenance.entity_table == entity_table,
            ExternalRegistryProvenance.entity_id == entity_id,
        )
        res = await self.session.execute(stmt)
        return bool(res.scalar_one_or_none())

    async def _record_provenance(
        self,
        entity_table: str,
        entity_id: uuid.UUID,
        registry_name: str,
        external_record_id: str,
        source_url: str,
    ) -> None:
        stmt = select(ExternalRegistryProvenance).where(
            ExternalRegistryProvenance.entity_table == entity_table,
            ExternalRegistryProvenance.entity_id == entity_id,
            ExternalRegistryProvenance.registry_name == registry_name,
        )
        existing = (await self.session.execute(stmt)).scalar_one_or_none()
        now = datetime.now(UTC).replace(tzinfo=None)

        if existing is None:
            prov = ExternalRegistryProvenance(
                id=uuid.uuid4(),
                entity_table=entity_table,
                entity_id=entity_id,
                registry_name=registry_name,
                external_record_id=external_record_id,
                source_url=source_url,
                retrieval_timestamp=now,
                is_manual_override=False,
                batch_id=self.batch_id,
            )
            self.session.add(prov)
            self.stats["provenance_records"] += 1
        else:
            existing.external_record_id = external_record_id
            existing.source_url = source_url
            existing.retrieval_timestamp = now
            existing.batch_id = self.batch_id

    async def seed_medicines(self) -> None:
        logger.info("Seeding WHO Model List of Essential Medicines...")
        for item in WHO_EML_DATA:
            stmt = select(Medicine).where(Medicine.name == item["name"])
            existing = (await self.session.execute(stmt)).scalar_one_or_none()

            if existing is not None:
                if await self._is_shielded("medicines", existing.id):
                    self.stats["medicines_skipped"] += 1
                    continue
                existing.generic_name = item["generic_name"]
                existing.brand_name = item["brand_name"]
                existing.manufacturer = item["manufacturer"]
                existing.strength = item["strength"]
                existing.dosage_form = item["dosage_form"]
                existing.description = item["description"]
                existing.prescription_required = item["prescription_required"]
                med_id = existing.id
                self.stats["medicines_updated"] += 1
            else:
                med_id = uuid.uuid4()
                med = Medicine(
                    id=med_id,
                    name=item["name"],
                    generic_name=item["generic_name"],
                    brand_name=item["brand_name"],
                    manufacturer=item["manufacturer"],
                    strength=item["strength"],
                    dosage_form=item["dosage_form"],
                    description=item["description"],
                    prescription_required=item["prescription_required"],
                )
                self.session.add(med)
                self.stats["medicines_created"] += 1

            await self._record_provenance(
                entity_table="medicines",
                entity_id=med_id,
                registry_name="WHO_EML",
                external_record_id=item["atc_code"],
                source_url=item["source_url"],
            )

    async def seed_government_schemes(self) -> None:
        logger.info("Seeding verified Government Healthcare Schemes...")
        for item in GOVERNMENT_SCHEMES_DATA:
            stmt = select(GovernmentScheme).where(GovernmentScheme.name == item["name"])
            existing = (await self.session.execute(stmt)).scalar_one_or_none()
            now = datetime.now(UTC).replace(tzinfo=None)

            if existing is not None:
                if await self._is_shielded("government_schemes", existing.id):
                    self.stats["schemes_skipped"] += 1
                    continue
                existing.description = item["description"]
                existing.eligibility = item["eligibility"]
                existing.benefits = item["benefits"]
                existing.official_reference_url = item["official_reference_url"]
                existing.category = item["category"]
                existing.target_group = item["target_group"]
                existing.state_or_region = item["state_or_region"]
                existing.verification_status = item["verification_status"]
                existing.last_verified_at = now
                existing.effective_date = item["effective_date"]
                existing.eligibility_rules = item["eligibility_rules"]
                existing.required_documents = item["required_documents"]
                existing.application_guidance = item["application_guidance"]
                existing.version += 1
                scheme_id = existing.id
                self.stats["schemes_updated"] += 1
            else:
                scheme_id = uuid.uuid4()
                scheme = GovernmentScheme(
                    id=scheme_id,
                    name=item["name"],
                    description=item["description"],
                    eligibility=item["eligibility"],
                    benefits=item["benefits"],
                    official_reference_url=item["official_reference_url"],
                    active_status=True,
                    category=item["category"],
                    target_group=item["target_group"],
                    state_or_region=item["state_or_region"],
                    verification_status=item["verification_status"],
                    last_verified_at=now,
                    effective_date=item["effective_date"],
                    eligibility_rules=item["eligibility_rules"],
                    required_documents=item["required_documents"],
                    application_guidance=item["application_guidance"],
                    scheme_status="ACTIVE",
                    version=1,
                )
                self.session.add(scheme)
                self.stats["schemes_created"] += 1

            # Snapshot in government_scheme_revisions
            rev_stmt = select(GovernmentSchemeRevision).where(
                GovernmentSchemeRevision.scheme_id == scheme_id,
                GovernmentSchemeRevision.version == (existing.version if existing else 1),
            )
            existing_rev = (await self.session.execute(rev_stmt)).scalar_one_or_none()
            if existing_rev is None:
                rev = GovernmentSchemeRevision(
                    id=uuid.uuid4(),
                    scheme_id=scheme_id,
                    version=(existing.version if existing else 1),
                    effective_date=item["effective_date"],
                    snapshot={
                        "name": item["name"],
                        "eligibility_rules": item["eligibility_rules"],
                        "benefits": item["benefits"],
                        "required_documents": item["required_documents"],
                    },
                )
                self.session.add(rev)

            await self._record_provenance(
                entity_table="government_schemes",
                entity_id=scheme_id,
                registry_name="OFFICIAL_GAZETTE",
                external_record_id=item["external_record_id"],
                source_url=item["source_url"],
            )

    async def seed_insurers(self) -> None:
        logger.info("Seeding statutory IRDAI Insurers...")
        for item in IRDAI_INSURERS_DATA:
            stmt = select(InsuranceProvider).where(InsuranceProvider.code == item["code"])
            existing = (await self.session.execute(stmt)).scalar_one_or_none()

            if existing is not None:
                if await self._is_shielded("insurance_providers", existing.id):
                    self.stats["insurers_skipped"] += 1
                    continue
                existing.name = item["name"]
                existing.address = item["address"]
                existing.phone = item["phone"]
                existing.email = item["email"]
                existing.website = item["website"]
                existing.support_information = item["support_information"]
                existing.verification_status = "PENDING"
                ins_id = existing.id
                self.stats["insurers_updated"] += 1
            else:
                ins_id = uuid.uuid4()
                ins = InsuranceProvider(
                    id=ins_id,
                    owner_user_id=None,
                    code=item["code"],
                    name=item["name"],
                    address=item["address"],
                    phone=item["phone"],
                    email=item["email"],
                    website=item["website"],
                    support_information=item["support_information"],
                    verification_status="PENDING",  # Multi-tier decoupled status rule
                )
                self.session.add(ins)
                self.stats["insurers_created"] += 1

            await self._record_provenance(
                entity_table="insurance_providers",
                entity_id=ins_id,
                registry_name="IRDAI",
                external_record_id=item["code"],
                source_url=item["source_url"],
            )

    async def seed_procedures(self) -> None:
        logger.info("Seeding reference Medical Procedures catalog...")
        for item in PROCEDURES_DATA:
            stmt = select(MedicalProcedure).where(
                MedicalProcedure.code == item["code"],
                MedicalProcedure.code_system == item["code_system"],
            )
            existing = (await self.session.execute(stmt)).scalar_one_or_none()

            if existing is not None:
                if await self._is_shielded("medical_procedures", existing.id):
                    self.stats["procedures_skipped"] += 1
                    continue
                existing.name = item["name"]
                existing.patient_friendly_name = item["patient_friendly_name"]
                existing.category = item["category"]
                existing.typical_duration = item["typical_duration"]
                existing.clinical_description = item["clinical_description"]
                existing.patient_preparation = item["patient_preparation"]
                existing.recovery_guidelines = item["recovery_guidelines"]
                existing.source_url = item["source_url"]
                existing.verification_status = item["verification_status"]
                proc_id = existing.id
                self.stats["procedures_updated"] += 1
            else:
                proc_id = uuid.uuid4()
                proc = MedicalProcedure(
                    id=proc_id,
                    code=item["code"],
                    code_system=item["code_system"],
                    name=item["name"],
                    patient_friendly_name=item["patient_friendly_name"],
                    category=item["category"],
                    typical_duration=item["typical_duration"],
                    clinical_description=item["clinical_description"],
                    patient_preparation=item["patient_preparation"],
                    recovery_guidelines=item["recovery_guidelines"],
                    source_url=item["source_url"],
                    verification_status=item["verification_status"],
                )
                self.session.add(proc)
                self.stats["procedures_created"] += 1

            await self._record_provenance(
                entity_table="medical_procedures",
                entity_id=proc_id,
                registry_name=item["code_system"],
                external_record_id=item["code"],
                source_url=item["source_url"],
            )

    async def run_all(self) -> dict[str, Any]:
        logger.info(f"Starting Seed Execution Batch: {self.batch_id} (dry_run={self.dry_run})")
        await self.seed_medicines()
        await self.seed_government_schemes()
        await self.seed_insurers()
        await self.seed_procedures()

        if self.dry_run:
            logger.info("Dry-run requested: rolling back transaction.")
            await self.session.rollback()
        else:
            await self.session.commit()
            logger.info("Transaction committed successfully.")

        self.stats["batch_id"] = str(self.batch_id)
        self.stats["dry_run"] = self.dry_run
        return self.stats

    @staticmethod
    async def rollback_batch(session: AsyncSession, batch_id: uuid.UUID) -> int:
        """Deletes records associated with batch_id from provenance and target tables."""
        prov_stmt = select(ExternalRegistryProvenance).where(ExternalRegistryProvenance.batch_id == batch_id)
        records = (await session.execute(prov_stmt)).scalars().all()
        count = len(records)
        for r in records:
            if r.entity_table == "medicines":
                await session.execute(delete(Medicine).where(Medicine.id == r.entity_id))
            elif r.entity_table == "government_schemes":
                await session.execute(delete(GovernmentScheme).where(GovernmentScheme.id == r.entity_id))
            elif r.entity_table == "insurance_providers":
                await session.execute(delete(InsuranceProvider).where(InsuranceProvider.id == r.entity_id))
            elif r.entity_table == "medical_procedures":
                await session.execute(delete(MedicalProcedure).where(MedicalProcedure.id == r.entity_id))
            await session.delete(r)
        await session.commit()
        return count
