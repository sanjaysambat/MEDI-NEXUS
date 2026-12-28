import uuid
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.clinical import Medicine
from app.models.government import GovernmentScheme
from app.models.insurance import InsuranceProvider
from app.models.reference import ExternalRegistryProvenance, MedicalProcedure
from app.seeds.seed_engine import ReferenceSeedEngine


@pytest.mark.asyncio
async def test_reference_seed_engine_lifecycle_and_provenance():
    async with SessionLocal() as session:
        # Run 1: Initial seed execution
        engine1 = ReferenceSeedEngine(session, dry_run=False)
        stats1 = await engine1.run_all()

        assert stats1["medicines_created"] == 10
        assert stats1["schemes_created"] == 2
        assert stats1["insurers_created"] == 10
        assert stats1["procedures_created"] == 5
        assert stats1["provenance_records"] == 27
        batch_id1 = uuid.UUID(stats1["batch_id"])

        # TC-DATA-02: Idempotency verification - Run 2 must create 0 new records
        engine2 = ReferenceSeedEngine(session, dry_run=False)
        stats2 = await engine2.run_all()

        assert stats2["medicines_created"] == 0
        assert stats2["medicines_updated"] == 10
        assert stats2["schemes_created"] == 0
        assert stats2["schemes_updated"] == 2
        assert stats2["insurers_created"] == 0
        assert stats2["insurers_updated"] == 10
        assert stats2["procedures_created"] == 0
        assert stats2["procedures_updated"] == 5

        # 1. Test WHO EML Medicines
        medicines = (await session.execute(select(Medicine))).scalars().all()
        assert len(medicines) == 10, "Expected exactly 10 reference medicines"
        for med in medicines:
            assert med.name, "Medicine must have a name"
            assert med.generic_name, f"Reference medicine {med.name} must have a generic name"

        # 2. Test Government Schemes (AB PM-JAY and TN CMCHIS)
        schemes = (await session.execute(select(GovernmentScheme))).scalars().all()
        assert len(schemes) == 2, "Expected exactly 2 government schemes"
        scheme_names = {s.name for s in schemes}
        assert any("PM-JAY" in n for n in scheme_names), "AB PM-JAY must be present"
        assert any("CMCHIS" in n for n in scheme_names), "TN CMCHIS must be present"

        for s in schemes:
            assert s.verification_status == "VERIFIED", f"Scheme {s.name} must be VERIFIED with G.O. citation"
            assert s.eligibility_rules is not None, f"Scheme {s.name} must have eligibility_rules JSON"
            assert s.required_documents is not None, f"Scheme {s.name} must have required_documents JSON"

        # 3. Test IRDAI Insurers and Decoupled Status Rule (TC-DATA-05)
        insurers = (await session.execute(select(InsuranceProvider))).scalars().all()
        assert len(insurers) == 10, "Expected 10 statutory IRDAI insurers"
        for ins in insurers:
            assert ins.code.startswith("IRDAI_"), f"Insurer {ins.name} code must start with IRDAI_"
            assert ins.verification_status == "PENDING", f"Insurer {ins.name} must have verification_status PENDING"
            assert ins.website.startswith("https://"), f"Insurer {ins.name} must have valid HTTPS website"

        # 4. Test Medical Procedures Catalog
        procedures = (await session.execute(select(MedicalProcedure))).scalars().all()
        assert len(procedures) == 5, "Expected 5 clinical procedures"
        for proc in procedures:
            assert proc.code, f"Procedure {proc.name} must have a code"
            assert proc.code_system == "PMJAY_HBP", f"Procedure {proc.name} code_system must be PMJAY_HBP"
            assert proc.category, f"Procedure {proc.name} must have a category"
            assert proc.source_url.startswith("https://"), f"Procedure {proc.name} must have valid HTTPS source URL"

        # 5. Test Centralized External Registry Provenance Completeness (TC-DATA-04)
        provenance = (await session.execute(select(ExternalRegistryProvenance))).scalars().all()
        assert len(provenance) == 27, "Expected exactly 27 provenance audit records"
        for p in provenance:
            assert p.entity_table in ("medicines", "government_schemes", "insurance_providers", "medical_procedures")
            assert p.source_url.startswith("https://"), f"Provenance {p.id} must have valid HTTPS source URL"
            assert p.external_record_id, f"Provenance {p.id} must have external_record_id"
            assert p.retrieval_timestamp is not None, f"Provenance {p.id} must have retrieval_timestamp"
            assert p.batch_id is not None, f"Provenance {p.id} must have batch_id"
            assert p.is_manual_override is False, f"Provenance {p.id} is_manual_override should default to False"

        # 6. TC-DATA-09: Test Batch Rollback Integrity
        batch_id2 = uuid.UUID(stats2["batch_id"])
        # Both runs updated batch_id on provenance to batch_id2
        reverted = await ReferenceSeedEngine.rollback_batch(session, batch_id2)
        assert reverted == 27, f"Expected 27 provenance records to be rolled back, got {reverted}"

        # Confirm all 27 records and entities were cleaned up
        assert len((await session.execute(select(Medicine))).scalars().all()) == 0
        assert len((await session.execute(select(GovernmentScheme))).scalars().all()) == 0
        assert len((await session.execute(select(InsuranceProvider))).scalars().all()) == 0
        assert len((await session.execute(select(MedicalProcedure))).scalars().all()) == 0
        assert len((await session.execute(select(ExternalRegistryProvenance))).scalars().all()) == 0
