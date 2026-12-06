package com.resolveai.config;

import java.util.UUID;

public record AuthenticatedUser(
        UUID userId,
        String email,
        String preferredLanguage
) {
}
