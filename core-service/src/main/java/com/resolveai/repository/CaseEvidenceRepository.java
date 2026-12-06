package com.resolveai.repository;

import com.resolveai.model.CaseEvidence;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CaseEvidenceRepository extends JpaRepository<CaseEvidence, UUID> {
    List<CaseEvidence> findByComplaintCaseIdOrderByUploadedAtAsc(UUID caseId);
}
