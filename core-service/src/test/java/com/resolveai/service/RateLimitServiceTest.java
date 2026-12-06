package com.resolveai.service;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.resolveai.exception.TooManyRequestsException;
import java.time.Duration;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;

@ExtendWith(MockitoExtension.class)
class RateLimitServiceTest {

    @Mock
    private StringRedisTemplate stringRedisTemplate;

    @Mock
    private ValueOperations<String, String> valueOperations;

    @InjectMocks
    private RateLimitService rateLimitService;

    @Test
    void shouldAllowUpTo15RequestsAndThrowOn16th() {
        UUID userId = UUID.randomUUID();
        when(stringRedisTemplate.opsForValue()).thenReturn(valueOperations);
        when(valueOperations.increment(anyString())).thenReturn(1L, 15L, 16L);

        assertThatCode(() -> rateLimitService.checkAnalyzeRateLimit(userId)).doesNotThrowAnyException();
        verify(stringRedisTemplate).expire(anyString(), eq(Duration.ofMinutes(1)));

        assertThatCode(() -> rateLimitService.checkAnalyzeRateLimit(userId)).doesNotThrowAnyException();

        assertThatThrownBy(() -> rateLimitService.checkAnalyzeRateLimit(userId))
                .isInstanceOf(TooManyRequestsException.class)
                .hasMessageContaining("15 AI analysis requests per minute");
    }
}
