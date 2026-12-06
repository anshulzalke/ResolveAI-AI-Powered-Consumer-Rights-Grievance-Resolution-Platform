package com.resolveai.service;

import com.resolveai.dto.AiDtos.AiAnalyzeRequest;
import com.resolveai.dto.AiDtos.AiAnalyzeResponse;
import com.resolveai.dto.AiDtos.AiEvidenceExtractResponse;
import com.resolveai.exception.UpstreamAiException;
import java.io.IOException;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.multipart.MultipartFile;

@Service
@RequiredArgsConstructor
public class AiGatewayService {

    private final RestClient aiServiceRestClient;

    public AiAnalyzeResponse analyzeAndDraft(AiAnalyzeRequest request) {
        try {
            AiAnalyzeResponse response = aiServiceRestClient.post()
                    .uri("/internal/analyze-and-draft")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(request)
                    .retrieve()
                    .body(AiAnalyzeResponse.class);

            if (response == null) {
                throw new UpstreamAiException("AI service returned an empty response for analyze-and-draft");
            }
            return response;
        } catch (RestClientException ex) {
            throw new UpstreamAiException("Failed to invoke AI service analyze-and-draft: " + ex.getMessage(), ex);
        }
    }

    public AiEvidenceExtractResponse extractEvidence(MultipartFile file) {
        byte[] bytes;
        try {
            bytes = file.getBytes();
        } catch (IOException ex) {
            throw new IllegalArgumentException("Failed to read uploaded evidence file", ex);
        }

        String filename = file.getOriginalFilename() != null && !file.getOriginalFilename().isBlank()
                ? file.getOriginalFilename()
                : "evidence";

        ByteArrayResource resource = new ByteArrayResource(bytes) {
            @Override
            public String getFilename() {
                return filename;
            }
        };

        HttpHeaders partHeaders = new HttpHeaders();
        if (file.getContentType() != null && !file.getContentType().isBlank()) {
            partHeaders.setContentType(MediaType.parseMediaType(file.getContentType()));
        } else {
            partHeaders.setContentType(MediaType.APPLICATION_OCTET_STREAM);
        }

        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("file", new HttpEntity<>(resource, partHeaders));

        try {
            AiEvidenceExtractResponse response = aiServiceRestClient.post()
                    .uri("/internal/extract-evidence")
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(body)
                    .retrieve()
                    .body(AiEvidenceExtractResponse.class);

            if (response == null) {
                throw new UpstreamAiException("AI service returned an empty response for extract-evidence");
            }
            return response;
        } catch (RestClientException ex) {
            throw new UpstreamAiException("Failed to invoke AI service extract-evidence: " + ex.getMessage(), ex);
        }
    }
}
