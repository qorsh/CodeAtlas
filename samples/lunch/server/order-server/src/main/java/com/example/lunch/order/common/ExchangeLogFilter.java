package com.example.lunch.order.common;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.util.ContentCachingRequestWrapper;
import org.springframework.web.util.ContentCachingResponseWrapper;

/**
 * 비정상 응답(400 이상)의 요청과 응답을 한 줄짜리 JSON 으로 남긴다 (logs/detail/exchange.날짜.jsonl).
 *
 * 접속 로그에는 본문이 없어서, 어떤 값으로 불렀을 때 실패했는지는 이 파일에서 본다.
 *  - 정상 응답은 남기지 않는다. 요청 수는 접속 로그가 센다.
 *  - 비밀 값은 남기기 전에 가린다(SECRET_FIELDS). 본문은 JSON 일 때만, MAX_BODY_BYTES 까지만 남긴다.
 *  - 컨트롤러가 읽기 전에 거절된 요청(로그인하지 않은 요청의 401 등)은 요청 본문이 남지 않는다.
 *  - 누가 보낸 요청인지 알 수 있는 값(사번, 주문 번호)은 그대로 남는다. 운영에서는 남길 칸을 정책에 맞춰 고른다.
 * lunch.exchange-log.enabled=false 로 끈다.
 */
@Component
public class ExchangeLogFilter extends OncePerRequestFilter {
    private static final Logger log = LoggerFactory.getLogger(ExchangeLogFilter.class);
    private static final int MAX_BODY_BYTES = 4096;
    private static final String MASK = "***";
    private static final Set<String> SECRET_FIELDS = Set.of("pin", "password", "token", "authorization", "secret", "cardno");

    private final ObjectMapper json;
    private final boolean enabled;
    private final Path dir;
    private final Object lock = new Object();

    public ExchangeLogFilter(ObjectMapper json,
                             @Value("${lunch.exchange-log.enabled:true}") boolean enabled,
                             @Value("${lunch.exchange-log.dir:logs/detail}") String dir) {
        this.json = json;
        this.enabled = enabled;
        this.dir = Path.of(dir);
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !enabled;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain) throws ServletException, IOException {
        ContentCachingRequestWrapper req = new ContentCachingRequestWrapper(request, MAX_BODY_BYTES);
        ContentCachingResponseWrapper res = new ContentCachingResponseWrapper(response);
        long started = System.nanoTime();
        boolean thrown = true;
        try {
            chain.doFilter(req, res);
            thrown = false;
        } finally {
            int status = thrown ? HttpServletResponse.SC_INTERNAL_SERVER_ERROR : res.getStatus();
            if (status >= 400) {
                write(req, res, status, (System.nanoTime() - started) / 1_000_000.0);
            }
            res.copyBodyToResponse();
        }
    }

    private void write(ContentCachingRequestWrapper req, ContentCachingResponseWrapper res, int status, double ms) {
        try {
            ObjectNode line = json.createObjectNode();
            line.put("ts", OffsetDateTime.now().truncatedTo(ChronoUnit.MILLIS).toString());
            line.put("method", req.getMethod());
            line.put("path", req.getRequestURI());
            if (req.getQueryString() != null) {
                line.put("query", req.getQueryString().replaceAll("(?i)(pin|password|token|secret)=[^&]*", "$1=" + MASK));
            }
            line.put("status", status);
            line.put("duration_ms", Math.round(ms * 10) / 10.0);
            if (req.getHeader("Host") != null) {
                line.put("host", req.getHeader("Host"));
            }
            if (req.getHeader("User-Agent") != null) {
                line.put("user_agent", req.getHeader("User-Agent"));
            }
            body(line, "request_body", req.getContentAsByteArray(), req.getContentLengthLong() > MAX_BODY_BYTES);
            body(line, "response_body", res.getContentAsByteArray(), false);
            String text = json.writeValueAsString(line) + "\n";
            synchronized (lock) {
                Files.createDirectories(dir);
                Files.writeString(dir.resolve("exchange." + LocalDate.now() + ".jsonl"), text, StandardCharsets.UTF_8,
                        StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            }
        } catch (IOException | RuntimeException e) {
            // 상세 로그를 남기지 못했다고 응답까지 실패시키지 않는다.
            log.warn("요청·응답 상세 로그를 남기지 못했습니다: {}", e.toString());
        }
    }

    private void body(ObjectNode line, String name, byte[] bytes, boolean cut) {
        if (bytes.length == 0) {
            return;
        }
        if (cut || bytes.length > MAX_BODY_BYTES) {
            line.put(name + "_note", "본문이 길어 남기지 않음");
            return;
        }
        try {
            line.set(name, mask(json.readTree(bytes)));
        } catch (IOException e) {
            line.put(name + "_note", "JSON 이 아니어서 남기지 않음");
        }
    }

    /** 비밀 값이 든 칸을 가린다. 객체와 배열 안쪽까지 본다. */
    private JsonNode mask(JsonNode node) {
        if (node instanceof ObjectNode object) {
            List<String> names = new ArrayList<>();
            object.fieldNames().forEachRemaining(names::add);
            for (String name : names) {
                if (SECRET_FIELDS.contains(name.toLowerCase(Locale.ROOT))) {
                    object.put(name, MASK);
                } else {
                    mask(object.get(name));
                }
            }
        } else if (node != null && node.isArray()) {
            node.forEach(this::mask);
        }
        return node;
    }
}
