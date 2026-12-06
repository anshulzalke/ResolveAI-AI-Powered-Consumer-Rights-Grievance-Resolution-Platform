package com.resolveai.controller;

import com.resolveai.config.AuthenticatedUser;
import com.resolveai.dto.CaseDtos.CaseDetailResponse;
import com.resolveai.dto.CaseDtos.CaseSummaryResponse;
import com.resolveai.dto.CaseDtos.CreateCaseRequest;
import com.resolveai.dto.CaseDtos.EvidenceUploadResponse;
import com.resolveai.dto.CaseDtos.UpdateCaseRequest;
import com.resolveai.service.CaseService;
import jakarta.validation.Valid;
import java.util.List;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/cases")
@RequiredArgsConstructor
public class CaseController {

    private final CaseService caseService;

    @PostMapping("/analyze")
    public ResponseEntity<CaseDetailResponse> analyzeAndCreateCase(
            @AuthenticationPrincipal AuthenticatedUser user,
            @Valid @RequestBody CreateCaseRequest request
    ) {
        CaseDetailResponse response = caseService.createAndAnalyzeCase(user.userId(), request);
        return ResponseEntity.status(HttpStatus.CREATED).body(response);
    }

    @GetMapping
    public ResponseEntity<List<CaseSummaryResponse>> listCases(
            @AuthenticationPrincipal AuthenticatedUser user
    ) {
        return ResponseEntity.ok(caseService.getUserCases(user.userId()));
    }

    @GetMapping("/{id}")
    public ResponseEntity<CaseDetailResponse> getCaseDetail(
            @AuthenticationPrincipal AuthenticatedUser user,
            @PathVariable UUID id
    ) {
        return ResponseEntity.ok(caseService.getCaseDetail(user.userId(), id));
    }

    @PatchMapping("/{id}")
    public ResponseEntity<CaseDetailResponse> updateCase(
            @AuthenticationPrincipal AuthenticatedUser user,
            @PathVariable UUID id,
            @Valid @RequestBody UpdateCaseRequest request
    ) {
        return ResponseEntity.ok(caseService.updateCase(user.userId(), id, request));
    }

    @PostMapping(value = "/{id}/evidence", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<EvidenceUploadResponse> uploadEvidence(
            @AuthenticationPrincipal AuthenticatedUser user,
            @PathVariable UUID id,
            @RequestParam("file") MultipartFile file,
            @RequestParam(value = "regenerateDraft", defaultValue = "false") boolean regenerateDraft
    ) {
        return ResponseEntity.ok(caseService.uploadEvidence(user.userId(), id, file, regenerateDraft));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> deleteCase(
            @AuthenticationPrincipal AuthenticatedUser user,
            @PathVariable UUID id
    ) {
        caseService.deleteCase(user.userId(), id);
        return ResponseEntity.noContent().build();
    }
}
