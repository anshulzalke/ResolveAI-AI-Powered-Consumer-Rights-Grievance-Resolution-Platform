package com.resolveai.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

public final class AiDtos {

    private AiDtos() {
    }

    public record AiAnalyzeRequest(
            @JsonProperty("complaint_text") String complaintText,
            @JsonProperty("language") String language,
            @JsonProperty("merchant_name") String merchantName,
            @JsonProperty("disputed_amount") Double disputedAmount,
            @JsonProperty("evidence_context") String evidenceContext
    ) {
    }

    public record AiExtractedEntities(
            @JsonProperty("category") String category,
            @JsonProperty("merchant_name") String merchantName,
            @JsonProperty("disputed_amount") Double disputedAmount,
            @JsonProperty("incident_date") String incidentDate,
            @JsonProperty("order_or_reference_id") String orderOrReferenceId,
            @JsonProperty("key_issues") List<String> keyIssues
    ) {
    }

    public record AiCitation(
            @JsonProperty("source_title") String sourceTitle,
            @JsonProperty("authority") String authority,
            @JsonProperty("section_ref") String sectionRef,
            @JsonProperty("effective_date") String effectiveDate,
            @JsonProperty("rrf_score") double rrfScore
    ) {
    }

    public record AiAnalyzeResponse(
            @JsonProperty("extracted_entities") AiExtractedEntities extractedEntities,
            @JsonProperty("rights_explanation") String rightsExplanation,
            @JsonProperty("escalation_steps") List<String> escalationSteps,
            @JsonProperty("evidence_checklist") List<String> evidenceChecklist,
            @JsonProperty("complaint_draft") String complaintDraft,
            @JsonProperty("citations") List<AiCitation> citations,
            @JsonProperty("disclaimer") String disclaimer,
            @JsonProperty("cache_hit") boolean cacheHit
    ) {
    }

    public record AiEvidenceExtractResponse(
            @JsonProperty("file_name") String fileName,
            @JsonProperty("extracted_text") String extractedText,
            @JsonProperty("extracted_entities") Map<String, Object> extractedEntities
    ) {
    }
}
