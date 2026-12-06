package com.resolveai.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.atLeast;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.resolveai.dto.AiDtos.AiAnalyzeResponse;
import com.resolveai.dto.AiDtos.AiCitation;
import com.resolveai.dto.AiDtos.AiExtractedEntities;
import com.resolveai.dto.CaseDtos.CaseDetailResponse;
import com.resolveai.dto.CaseDtos.CreateCaseRequest;
import com.resolveai.dto.CaseDtos.UpdateCaseRequest;
import com.resolveai.model.CaseEvent;
import com.resolveai.model.ComplaintCase;
import com.resolveai.model.User;
import com.resolveai.repository.CaseEventRepository;
import com.resolveai.repository.CaseEvidenceRepository;
import com.resolveai.repository.ComplaintCaseRepository;
import com.resolveai.repository.UserRepository;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class CaseServiceTest {

    @Mock
    private ComplaintCaseRepository complaintCaseRepository;
    @Mock
    private CaseEvidenceRepository caseEvidenceRepository;
    @Mock
    private CaseEventRepository caseEventRepository;
    @Mock
    private UserRepository userRepository;
    @Mock
    private AiGatewayService aiGatewayService;
    @Mock
    private RateLimitService rateLimitService;

    @InjectMocks
    private CaseService caseService;

    @Test
    void createAndAnalyzeCasePersistsCaseAndLogsAuditEvents() {
        UUID userId = UUID.randomUUID();
        UUID caseId = UUID.randomUUID();
        User user = User.builder()
                .id(userId)
                .fullName("Rohan Verma")
                .email("rohan@example.com")
                .passwordHash("hash")
                .preferredLanguage("en")
                .build();

        AiAnalyzeResponse aiResp = new AiAnalyzeResponse(
                new AiExtractedEntities("E-Commerce", "ShopKart", 4999.0, null, "ORD-123", List.of("Refund delayed")),
                "Under E-Commerce Rules 2020 Rule 4(5)...",
                List.of("Write to Grievance Officer"),
                List.of("Order invoice"),
                "Dear Grievance Officer, ...",
                List.of(new AiCitation("CPA 2019", "CCPA", "Rule 4(5)", "2020-07-20", 0.032)),
                "Informational guidance only.",
                false
        );

        when(userRepository.findById(userId)).thenReturn(Optional.of(user));
        when(aiGatewayService.analyzeAndDraft(any())).thenReturn(aiResp);
        when(complaintCaseRepository.save(any(ComplaintCase.class))).thenAnswer(inv -> {
            ComplaintCase c = inv.getArgument(0);
            c.setId(caseId);
            c.setCreatedAt(Instant.now());
            c.setUpdatedAt(Instant.now());
            return c;
        });
        when(caseEvidenceRepository.findByComplaintCaseIdOrderByUploadedAtAsc(caseId)).thenReturn(List.of());
        when(caseEventRepository.findByComplaintCaseIdOrderByCreatedAtAsc(caseId)).thenReturn(
                List.of(
                        CaseEvent.builder().id(UUID.randomUUID()).eventType("CASE_CREATED").notes("created").build(),
                        CaseEvent.builder().id(UUID.randomUUID()).eventType("AI_ANALYSIS_COMPLETED").notes("done").build()
                )
        );

        CreateCaseRequest req = new CreateCaseRequest(
                null,
                "My online shopping order was cancelled, but I haven't received my ₹4,999 refund even after 15 days.",
                "en",
                null,
                null,
                null,
                null
        );

        CaseDetailResponse result = caseService.createAndAnalyzeCase(userId, req);

        verify(rateLimitService).checkAnalyzeRateLimit(userId);
        assertThat(result.id()).isEqualTo(caseId);
        assertThat(result.category()).isEqualTo("E-Commerce");
        assertThat(result.merchantName()).isEqualTo("ShopKart");
        assertThat(result.disputedAmount()).isEqualByComparingTo(BigDecimal.valueOf(4999.0));
        assertThat(result.generatedDraft()).isEqualTo("Dear Grievance Officer, ...");
        assertThat(result.events()).extracting("eventType")
                .containsExactly("CASE_CREATED", "AI_ANALYSIS_COMPLETED");

        ArgumentCaptor<CaseEvent> eventCaptor = ArgumentCaptor.forClass(CaseEvent.class);
        verify(caseEventRepository, atLeast(2)).save(eventCaptor.capture());
        assertThat(eventCaptor.getAllValues()).extracting(CaseEvent::getEventType)
                .containsExactly("CASE_CREATED", "AI_ANALYSIS_COMPLETED");
    }

    @Test
    void updateCaseLogsDraftAndStatusEvents() {
        UUID userId = UUID.randomUUID();
        UUID caseId = UUID.randomUUID();
        ComplaintCase existing = ComplaintCase.builder()
                .id(caseId)
                .title("Test Case")
                .category("E-Commerce")
                .rawDescription("Test description")
                .generatedDraft("Old draft")
                .status("DRAFT")
                .build();

        when(complaintCaseRepository.findByIdAndUserId(caseId, userId)).thenReturn(Optional.of(existing));
        when(complaintCaseRepository.save(any(ComplaintCase.class))).thenAnswer(inv -> inv.getArgument(0));
        when(caseEvidenceRepository.findByComplaintCaseIdOrderByUploadedAtAsc(caseId)).thenReturn(List.of());
        when(caseEventRepository.findByComplaintCaseIdOrderByCreatedAtAsc(caseId)).thenReturn(List.of());

        CaseDetailResponse updated = caseService.updateCase(
                userId,
                caseId,
                new UpdateCaseRequest("Edited draft", "READY_TO_SUBMIT")
        );

        assertThat(updated.generatedDraft()).isEqualTo("Edited draft");
        assertThat(updated.status()).isEqualTo("READY_TO_SUBMIT");

        ArgumentCaptor<CaseEvent> eventCaptor = ArgumentCaptor.forClass(CaseEvent.class);
        verify(caseEventRepository, atLeast(2)).save(eventCaptor.capture());
        assertThat(eventCaptor.getAllValues()).extracting(CaseEvent::getEventType)
                .containsExactly("DRAFT_EDITED", "STATUS_UPDATED");
    }
}
