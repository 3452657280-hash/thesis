package com.legal.consult.qa;

import com.legal.consult.common.BizException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 问答算法服务的客户端。业务系统只通过这里与算法模块交互：
 * 提交问题拿回结构化答复、读取模型信息、在法条维护后推送条文重建索引。
 */
@Slf4j
@Component
public class QaEngineClient {

    private static final ParameterizedTypeReference<Map<String, Object>> MAP = new ParameterizedTypeReference<>() {
    };

    private final RestClient client;

    public QaEngineClient(QaProperties props) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(props.getConnectTimeoutMs());
        factory.setReadTimeout(props.getReadTimeoutMs());
        RestClient.Builder builder = RestClient.builder()
                .baseUrl(props.getBaseUrl())
                .requestFactory(factory)
                .defaultHeader(HttpHeaders.CONTENT_TYPE, MediaType.APPLICATION_JSON_VALUE);
        if (props.getToken() != null && !props.getToken().isBlank()) {
            builder.defaultHeader("X-Service-Token", props.getToken());
        }
        this.client = builder.build();
    }

    /** 提问：返回分类概率、检索到的条文及得分、四段式答复和各阶段耗时。 */
    public Map<String, Object> ask(String question, String category, boolean polish) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("question", question);
        body.put("category", category);
        body.put("top_k", 5);
        body.put("polish", polish);
        return post("/qa/ask", body);
    }

    public Map<String, Object> info() {
        return get("/model/info");
    }

    public Map<String, Object> health() {
        return get("/health");
    }

    public Map<String, Object> latestEval() {
        return get("/eval/latest");
    }

    /** 把业务库中的全部条文推送给算法服务，重建 TF-IDF 索引并重新训练分类器。 */
    public Map<String, Object> rebuild(List<Map<String, Object>> articles) {
        return post("/model/rebuild", Map.of("articles", articles));
    }

    private Map<String, Object> get(String path) {
        try {
            return client.get().uri(path).retrieve().body(MAP);
        } catch (ResourceAccessException e) {
            throw unavailable(e);
        } catch (RestClientResponseException e) {
            throw fromResponse(e);
        }
    }

    private Map<String, Object> post(String path, Object body) {
        try {
            return client.post().uri(path).body(body).retrieve().body(MAP);
        } catch (ResourceAccessException e) {
            throw unavailable(e);
        } catch (RestClientResponseException e) {
            throw fromResponse(e);
        }
    }

    private BizException unavailable(Exception e) {
        log.warn("问答算法服务不可用：{}", e.getMessage());
        return new BizException(503, "问答服务暂不可用，请确认算法服务已启动");
    }

    private BizException fromResponse(RestClientResponseException e) {
        log.warn("问答算法服务返回错误 {}：{}", e.getStatusCode().value(), e.getResponseBodyAsString());
        int code = e.getStatusCode().value();
        return new BizException(code == 404 ? 404 : 502, code == 404 ? "暂无数据" : "问答服务处理失败");
    }
}
