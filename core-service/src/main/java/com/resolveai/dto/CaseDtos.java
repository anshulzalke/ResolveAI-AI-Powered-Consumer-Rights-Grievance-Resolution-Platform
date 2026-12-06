package com.resolveai.dto;

import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public final class CaseDtos {

    private CaseDtos() {
    }

    public record CreateCaseRequest(
            @Size(max = 200)
            String title,

            @NotBlank(message = "Complaint description is required")
            @Size(min = 10, max = 12000, message = "Complaint description must be between 10 and 12000 characters")
            String complaintText,

            @Pattern(regexp = "^(en|hi|mr)$", message = "Language must be en, hi, or mr")
            String language,

            @Size(max = 150)
            String merchantName,

            @DecimalMin(value = "0.0", message = "Disputed amount must be non-negative")
            BigDecimal disputedAmount,

            LocalDate incidentDate,

            String evidenceContext
    ) {
    }

    public record UpdateCaseRequest(
            String generatedDraft,

            @Pattern(
                    regexp = "^(DRAFT|READY_TO_FILE|SUBMITTED_EXTERNALLY|READY_TO_SUBMIT|ESCALATED_NCH|ESCALATED_EJAGRITI|ESCALATED_RBI|RESOLVED)$",
                    message = "Invalid case status"
            )
            String status
    ) {
    }

    public record CaseEvidenceDto(
            UUID id,
            String fileName,
            String fileType,
            String extractedText,
            Map<String, Object> extractedEntities,
            Instant uploadedAt
    ) {
    }

    public record CaseEventDto(
            UUID id,
            String eventType,
            String notes,
            Instant createdAt
    ) {
    }

    public record CaseSummaryResponse(
            UUID id,
            String title,
            String category,
            String merchantName,
            BigDecimal disputedAmount,
            LocalDate incidentDate,
            String status,
            Instant createdAt,
            Instant updatedAt
    ) {
    }

    public record CaseDetailResponse(
            UUID id,
            String title,
            String category,
            String merchantName,
            BigDecimal disputedAmount,
            LocalDate incidentDate,
            String rawDescription,
            Map<String, Object> structuredAnalysis,
            String generatedDraft,
            String status,
            Instant createdAt,
            Instant updatedAt,
            List<CaseEvidenceDto> evidence,
            List<CaseEventDto> events
    ) {
    }

    public record EvidenceUploadResponse(
            CaseEvidenceDto evidence,
            CaseDetailResponse caseDetail
    ) {
    }
}
