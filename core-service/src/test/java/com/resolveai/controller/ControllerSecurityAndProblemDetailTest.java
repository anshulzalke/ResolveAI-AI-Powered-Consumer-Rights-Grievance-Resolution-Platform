package com.resolveai.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.resolveai.config.JwtAuthenticationFilter;
import com.resolveai.config.JwtService;
import com.resolveai.config.SecurityConfig;
import com.resolveai.dto.AuthDtos.AuthResponse;
import com.resolveai.dto.AuthDtos.UserProfile;
import com.resolveai.exception.TooManyRequestsException;
import com.resolveai.exception.UpstreamAiException;
import com.resolveai.model.User;
import com.resolveai.service.AuthService;
import com.resolveai.service.CaseService;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(controllers = {AuthController.class, CaseController.class})
@Import({SecurityConfig.class, JwtService.class, JwtAuthenticationFilter.class, GlobalExceptionHandler.class})
class ControllerSecurityAndProblemDetailTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtService jwtService;

    @MockitoBean
    private AuthService authService;

    @MockitoBean
    private CaseService caseService;

    @Test
    void unauthenticatedCasesRequestReturns401() throws Exception {
        mockMvc.perform(get("/api/cases"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void registerPermittedWithoutToken() throws Exception {
        UUID userId = UUID.randomUUID();
        when(authService.register(any())).thenReturn(
                new AuthResponse("jwt-token", new UserProfile(userId, "Priya", "priya@example.com", "en"))
        );

        mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "fullName": "Priya",
                                  "email": "priya@example.com",
                                  "password": "password123",
                                  "preferredLanguage": "en"
                                }
                                """))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.token").value("jwt-token"))
                .andExpect(jsonPath("$.user.email").value("priya@example.com"));
    }

    @Test
    void authenticatedCasesListAndRateLimitProblemDetail() throws Exception {
        UUID userId = UUID.randomUUID();
        String token = jwtService.generateToken(
                User.builder().id(userId).email("u@example.com").preferredLanguage("en").build()
        );

        when(caseService.getUserCases(userId)).thenReturn(List.of());
        mockMvc.perform(get("/api/cases")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray());

        when(caseService.createAndAnalyzeCase(eq(userId), any()))
                .thenThrow(new TooManyRequestsException("Rate limit exceeded"));

        mockMvc.perform(post("/api/cases/analyze")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "complaintText": "My order was cancelled and refund not received after 15 days."
                                }
                                """))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.title").value("Too Many Requests"))
                .andExpect(jsonPath("$.status").value(429));

        when(caseService.createAndAnalyzeCase(eq(userId), any()))
                .thenThrow(new UpstreamAiException("AI timeout"));

        mockMvc.perform(post("/api/cases/analyze")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "complaintText": "My order was cancelled and refund not received after 15 days."
                                }
                                """))
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.title").value("Upstream AI Service Error"))
                .andExpect(jsonPath("$.status").value(502));
    }
}
