package com.resolveai.repository;

import com.resolveai.model.ComplaintCase;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ComplaintCaseRepository extends JpaRepository<ComplaintCase, UUID> {
    List<ComplaintCase> findByUserIdOrderByCreatedAtDesc(UUID userId);
    Optional<ComplaintCase> findByIdAndUserId(UUID id, UUID userId);
}
