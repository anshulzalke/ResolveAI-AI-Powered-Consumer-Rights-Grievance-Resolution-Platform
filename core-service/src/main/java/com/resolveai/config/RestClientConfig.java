package com.resolveai.config;

import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

@Configuration
public class RestClientConfig {

    public static final String INTERNAL_SECRET_HEADER = "X-Internal-Secret";

    @Bean
    public RestClient aiServiceRestClient(
            @Value("${resolveai.ai-service.base-url}") String baseUrl,
            @Value("${resolveai.ai-service.internal-secret}") String internalSecret
    ) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(Duration.ofSeconds(10));
        requestFactory.setReadTimeout(Duration.ofSeconds(90));

        return RestClient.builder()
                .baseUrl(baseUrl)
                .requestFactory(requestFactory)
                .requestInterceptor((request, body, execution) -> {
                    request.getHeaders().set(INTERNAL_SECRET_HEADER, internalSecret);
                    return execution.execute(request, body);
                })
                .build();
    }
}
