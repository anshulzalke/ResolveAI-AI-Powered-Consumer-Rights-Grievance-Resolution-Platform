package com.resolveai.repository;

import com.resolveai.model.CaseEvent;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CaseEventRepository extends JpaRepository<CaseEvent, UUID> {
    List<CaseEvent> findByComplaintCaseIdOrderByCreatedAtAsc(UUID caseId);
}
