package com.resolveai.exception;

public class UpstreamAiException extends RuntimeException {
    public UpstreamAiException(String message, Throwable cause) {
        super(message, cause);
    }

    public UpstreamAiException(String message) {
        super(message);
    }
}
