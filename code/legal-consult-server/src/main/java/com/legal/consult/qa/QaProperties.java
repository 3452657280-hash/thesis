package com.legal.consult.qa;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * 问答算法服务的连接配置（application.yml 中 qa.* ）。
 */
@Data
@Component
@ConfigurationProperties(prefix = "qa")
public class QaProperties {

    /** 算法服务地址，例如 http://localhost:8090 */
    private String baseUrl = "http://localhost:8090";

    /** 服务令牌，与算法服务的 QA_SERVICE_TOKEN 一致；为空表示不校验 */
    private String token = "";

    private int connectTimeoutMs = 3000;

    private int readTimeoutMs = 30000;

    /** 是否允许前端请求大模型润色（还需算法服务端开启 QA_POLISH_ENABLED） */
    private boolean polishEnabled = false;
}
