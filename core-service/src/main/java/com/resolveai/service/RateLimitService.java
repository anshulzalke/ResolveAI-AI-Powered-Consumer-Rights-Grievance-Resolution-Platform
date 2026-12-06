package com.resolveai.service;

import com.resolveai.exception.TooManyRequestsException;
import java.time.Duration;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class RateLimitService {

    public static final int MAX_ANALYZE_REQUESTS_PER_MINUTE = 15;
    private static final Duration WINDOW_TTL = Duration.ofMinutes(1);

    private final StringRedisTemplate stringRedisTemplate;

    public void checkAnalyzeRateLimit(UUID userId) {
        long currentMinuteBucket = System.currentTimeMillis() / 60_000L;
        String key = "rate_limit:analyze:" + userId + ":" + currentMinuteBucket;

        Long count = stringRedisTemplate.opsForValue().increment(key);
        if (count != null && count == 1L) {
            stringRedisTemplate.expire(key, WINDOW_TTL);
        }

        if (count != null && count > MAX_ANALYZE_REQUESTS_PER_MINUTE) {
            throw new TooManyRequestsException(
                    "Rate limit exceeded: maximum "
                            + MAX_ANALYZE_REQUESTS_PER_MINUTE
                            + " AI analysis requests per minute per user."
            );
        }
    }
}
