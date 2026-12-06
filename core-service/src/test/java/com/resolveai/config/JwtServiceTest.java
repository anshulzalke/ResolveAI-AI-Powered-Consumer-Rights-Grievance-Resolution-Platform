package com.resolveai.config;

import static org.assertj.core.api.Assertions.assertThat;

import com.resolveai.model.User;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class JwtServiceTest {

    private final JwtService jwtService = new JwtService(
            "resolveai-test-jwt-secret-key-with-more-than-32-bytes",
            86_400_000L
    );

    @Test
    void shouldGenerateAndValidateTokenWithUserClaims() {
        UUID userId = UUID.randomUUID();
        User user = User.builder()
                .id(userId)
                .fullName("Asha Sharma")
                .email("asha@example.com")
                .passwordHash("hashed")
                .preferredLanguage("hi")
                .build();

        String token = jwtService.generateToken(user);
        assertThat(jwtService.isTokenValid(token)).isTrue();

        AuthenticatedUser parsed = jwtService.parseAndValidate(token);
        assertThat(parsed.userId()).isEqualTo(userId);
        assertThat(parsed.email()).isEqualTo("asha@example.com");
        assertThat(parsed.preferredLanguage()).isEqualTo("hi");
    }

    @Test
    void shouldRejectTamperedToken() {
        assertThat(jwtService.isTokenValid("invalid.jwt.token")).isFalse();
    }
}
