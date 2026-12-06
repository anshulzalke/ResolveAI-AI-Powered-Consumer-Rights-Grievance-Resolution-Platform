package com.resolveai.service;

import com.resolveai.dto.AiDtos.AiAnalyzeRequest;
import com.resolveai.dto.AiDtos.AiAnalyzeResponse;
import com.resolveai.dto.AiDtos.AiEvidenceExtractResponse;
import com.resolveai.dto.AiDtos.AiExtractedEntities;
import com.resolveai.dto.CaseDtos.CaseDetailResponse;
import com.resolveai.dto.CaseDtos.CaseEventDto;
import com.resolveai.dto.CaseDtos.CaseEvidenceDto;
import com.resolveai.dto.CaseDtos.CaseSummaryResponse;
import com.resolveai.dto.CaseDtos.CreateCaseRequest;
import com.resolveai.dto.CaseDtos.EvidenceUploadResponse;
import com.resolveai.dto.CaseDtos.UpdateCaseRequest;
import com.resolveai.exception.ResourceNotFoundException;
import com.resolveai.model.CaseEvent;
import com.resolveai.model.CaseEvidence;
import com.resolveai.model.ComplaintCase;
import com.resolveai.model.User;
import com.resolveai.repository.CaseEventRepository;
import com.resolveai.repository.CaseEvidenceRepository;
import com.resolveai.repository.ComplaintCaseRepository;
import com.resolveai.repository.UserRepository;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Collectors;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

@Service
@RequiredArgsConstructor
public class CaseService {

    private final ComplaintCaseRepository complaintCaseRepository;
    private final CaseEvidenceRepository caseEvidenceRepository;
    private final CaseEventRepository caseEventRepository;
    private final UserRepository userRepository;
    private final AiGatewayService aiGatewayService;
    private final RateLimitService rateLimitService;

    @Transactional
    public CaseDetailResponse createAndAnalyzeCase(UUID userId, CreateCaseRequest request) {
        rateLimitService.checkAnalyzeRateLimit(userId);

        User user = userRepository.findById(userId)
                .orElseThrow(() -> new ResourceNotFoundException("User not found"));

        String language = resolveLanguage(request.language(), user.getPreferredLanguage());
        Double requestedAmount = request.disputedAmount() != null
                ? request.disputedAmount().doubleValue()
                : null;

        AiAnalyzeResponse aiResponse = aiGatewayService.analyzeAndDraft(
                new AiAnalyzeRequest(
                        request.complaintText(),
                        language,
                        request.merchantName(),
                        requestedAmount,
                        request.evidenceContext()
                )
        );

        AiExtractedEntities extracted = aiResponse.extractedEntities();
        String category = truncate(
                extracted != null && extracted.category() != null && !extracted.category().isBlank()
                        ? extracted.category()
                        : "Consumer Dispute",
                60
        );
        String merchantName = truncate(
                firstNonBlank(request.merchantName(), extracted != null ? extracted.merchantName() : null),
                150
        );
        BigDecimal disputedAmount = request.disputedAmount() != null
                ? request.disputedAmount()
                : (extracted != null && extracted.disputedAmount() != null
                        ? BigDecimal.valueOf(extracted.disputedAmount())
                        : null);
        LocalDate incidentDate = request.incidentDate() != null
                ? request.incidentDate()
                : parseOptionalDate(extracted != null ? extracted.incidentDate() : null);

        String title = truncate(
                firstNonBlank(request.title(), buildDefaultTitle(category, merchantName, request.complaintText())),
                200
        );

        ComplaintCase complaintCase = ComplaintCase.builder()
                .user(user)
                .title(title)
                .category(category)
                .merchantName(merchantName)
                .disputedAmount(disputedAmount)
                .incidentDate(incidentDate)
                .rawDescription(request.complaintText())
                .structuredAnalysis(buildStructuredAnalysisMap(aiResponse))
                .generatedDraft(aiResponse.complaintDraft())
                .status("DRAFT")
                .build();

        ComplaintCase savedCase = complaintCaseRepository.save(complaintCase);

        recordEvent(savedCase, "CASE_CREATED", "Consumer grievance case created.");
        recordEvent(
                savedCase,
                "AI_ANALYSIS_COMPLETED",
                "AI hybrid RAG analysis and draft generated in language '" + language + "'."
        );

        return buildCaseDetailResponse(savedCase);
    }

    @Transactional
    public EvidenceUploadResponse uploadEvidence(
            UUID userId,
            UUID caseId,
            MultipartFile file,
            boolean regenerateDraft
    ) {
        if (file == null || file.isEmpty()) {
            throw new IllegalArgumentException("Evidence file is required");
        }

        ComplaintCase complaintCase = findOwnedCase(userId, caseId);
        AiEvidenceExtractResponse ocrResult = aiGatewayService.extractEvidence(file);

        String fileName = truncate(
                firstNonBlank(ocrResult.fileName(), file.getOriginalFilename(), "evidence"),
                255
        );
        String fileType = truncate(
                firstNonBlank(file.getContentType(), "application/octet-stream"),
                60
        );

        CaseEvidence evidence = CaseEvidence.builder()
                .complaintCase(complaintCase)
                .fileName(fileName)
                .fileType(fileType)
                .extractedText(ocrResult.extractedText())
                .extractedEntities(ocrResult.extractedEntities())
                .build();

        CaseEvidence savedEvidence = caseEvidenceRepository.save(evidence);
        recordEvent(complaintCase, "EVIDENCE_UPLOADED", "Uploaded evidence file: " + fileName);

        if (regenerateDraft) {
            rateLimitService.checkAnalyzeRateLimit(userId);
            List<CaseEvidence> allEvidence = caseEvidenceRepository.findByComplaintCaseIdOrderByUploadedAtAsc(caseId);
            String evidenceContext = formatEvidenceContext(allEvidence);
            String lang = complaintCase.getUser().getPreferredLanguage() != null
                    ? complaintCase.getUser().getPreferredLanguage()
                    : "en";

            AiAnalyzeResponse refreshed = aiGatewayService.analyzeAndDraft(
                    new AiAnalyzeRequest(
                            complaintCase.getRawDescription(),
                            lang,
                            complaintCase.getMerchantName(),
                            complaintCase.getDisputedAmount() != null
                                    ? complaintCase.getDisputedAmount().doubleValue()
                                    : null,
                            evidenceContext
                    )
            );
            complaintCase.setStructuredAnalysis(buildStructuredAnalysisMap(refreshed));
            complaintCase.setGeneratedDraft(refreshed.complaintDraft());
            complaintCase = complaintCaseRepository.save(complaintCase);

            recordEvent(
                    complaintCase,
                    "AI_ANALYSIS_COMPLETED",
                    "Regenerated analysis and complaint draft with uploaded evidence context."
            );
        }

        return new EvidenceUploadResponse(toEvidenceDto(savedEvidence), buildCaseDetailResponse(complaintCase));
    }

    @Transactional(readOnly = true)
    public List<CaseSummaryResponse> getUserCases(UUID userId) {
        return complaintCaseRepository.findByUserIdOrderByCreatedAtDesc(userId).stream()
                .map(c -> new CaseSummaryResponse(
                        c.getId(),
                        c.getTitle(),
                        c.getCategory(),
                        c.getMerchantName(),
                        c.getDisputedAmount(),
                        c.getIncidentDate(),
                        c.getStatus(),
                        c.getCreatedAt(),
                        c.getUpdatedAt()
                ))
                .toList();
    }

    @Transactional(readOnly = true)
    public CaseDetailResponse getCaseDetail(UUID userId, UUID caseId) {
        ComplaintCase complaintCase = findOwnedCase(userId, caseId);
        return buildCaseDetailResponse(complaintCase);
    }

    @Transactional
    public CaseDetailResponse updateCase(UUID userId, UUID caseId, UpdateCaseRequest request) {
        ComplaintCase complaintCase = findOwnedCase(userId, caseId);

        boolean updated = false;
        if (request.generatedDraft() != null) {
            complaintCase.setGeneratedDraft(request.generatedDraft());
            recordEvent(complaintCase, "DRAFT_EDITED", "Complaint draft manually edited by user.");
            updated = true;
        }
        if (request.status() != null && !request.status().isBlank()) {
            String previousStatus = complaintCase.getStatus();
            complaintCase.setStatus(request.status());
            recordEvent(
                    complaintCase,
                    "STATUS_UPDATED",
                    "Status updated from " + previousStatus + " to " + request.status() + "."
            );
            updated = true;
        }

        if (!updated) {
            throw new IllegalArgumentException("At least one of generatedDraft or status must be provided");
        }

        ComplaintCase saved = complaintCaseRepository.save(complaintCase);
        return buildCaseDetailResponse(saved);
    }

    @Transactional
    public void deleteCase(UUID userId, UUID caseId) {
        ComplaintCase complaintCase = findOwnedCase(userId, caseId);
        complaintCaseRepository.delete(complaintCase);
    }

    private ComplaintCase findOwnedCase(UUID userId, UUID caseId) {
        return complaintCaseRepository.findByIdAndUserId(caseId, userId)
                .orElseThrow(() -> new ResourceNotFoundException("Complaint case not found: " + caseId));
    }

    private CaseDetailResponse buildCaseDetailResponse(ComplaintCase complaintCase) {
        List<CaseEvidenceDto> evidenceDtos = caseEvidenceRepository
                .findByComplaintCaseIdOrderByUploadedAtAsc(complaintCase.getId())
                .stream()
                .map(this::toEvidenceDto)
                .toList();

        List<CaseEventDto> eventDtos = caseEventRepository
                .findByComplaintCaseIdOrderByCreatedAtAsc(complaintCase.getId())
                .stream()
                .map(e -> new CaseEventDto(e.getId(), e.getEventType(), e.getNotes(), e.getCreatedAt()))
                .toList();

        return new CaseDetailResponse(
                complaintCase.getId(),
                complaintCase.getTitle(),
                complaintCase.getCategory(),
                complaintCase.getMerchantName(),
                complaintCase.getDisputedAmount(),
                complaintCase.getIncidentDate(),
                complaintCase.getRawDescription(),
                complaintCase.getStructuredAnalysis(),
                complaintCase.getGeneratedDraft(),
                complaintCase.getStatus(),
                complaintCase.getCreatedAt(),
                complaintCase.getUpdatedAt(),
                evidenceDtos,
                eventDtos
        );
    }

    private CaseEvidenceDto toEvidenceDto(CaseEvidence evidence) {
        return new CaseEvidenceDto(
                evidence.getId(),
                evidence.getFileName(),
                evidence.getFileType(),
                evidence.getExtractedText(),
                evidence.getExtractedEntities(),
                evidence.getUploadedAt()
        );
    }

    private void recordEvent(ComplaintCase complaintCase, String eventType, String notes) {
        caseEventRepository.save(
                CaseEvent.builder()
                        .complaintCase(complaintCase)
                        .eventType(eventType)
                        .notes(notes)
                        .build()
        );
    }

    private Map<String, Object> buildStructuredAnalysisMap(AiAnalyzeResponse aiResponse) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("extracted_entities", aiResponse.extractedEntities());
        map.put("rights_explanation", aiResponse.rightsExplanation());
        map.put("escalation_steps", aiResponse.escalationSteps());
        map.put("evidence_checklist", aiResponse.evidenceChecklist());
        map.put("citations", aiResponse.citations());
        map.put("disclaimer", aiResponse.disclaimer());
        map.put("cache_hit", aiResponse.cacheHit());
        return map;
    }

    private String formatEvidenceContext(List<CaseEvidence> evidenceList) {
        return evidenceList.stream()
                .map(ev -> {
                    String entitiesStr = ev.getExtractedEntities() != null
                            ? ev.getExtractedEntities().toString()
                            : "{}";
                    return "File: " + ev.getFileName()
                            + " | Entities: " + entitiesStr
                            + " | Text: " + (ev.getExtractedText() != null ? ev.getExtractedText() : "");
                })
                .collect(Collectors.joining("\n---\n"));
    }

    private String resolveLanguage(String requested, String userPreferred) {
        if (requested != null && !requested.isBlank()) {
            return requested;
        }
        return userPreferred != null && !userPreferred.isBlank() ? userPreferred : "en";
    }

    private String buildDefaultTitle(String category, String merchantName, String complaintText) {
        if (merchantName != null && !merchantName.isBlank()) {
            return category + " - " + merchantName;
        }
        String compact = complaintText.replaceAll("\\s+", " ").trim();
        return compact.length() <= 80 ? compact : compact.substring(0, 77) + "...";
    }

    private LocalDate parseOptionalDate(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        try {
            return LocalDate.parse(value.trim());
        } catch (DateTimeParseException ignored) {
            return null;
        }
    }

    private String firstNonBlank(String... candidates) {
        for (String candidate : candidates) {
            if (candidate != null && !candidate.isBlank()) {
                return candidate.trim();
            }
        }
        return null;
    }

    private String truncate(String value, int maxLen) {
        if (value == null) {
            return null;
        }
        return value.length() <= maxLen ? value : value.substring(0, maxLen);
    }
}
