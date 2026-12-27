package com.legal.consult.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import lombok.Data;

public final class ConsultRequests {

    private ConsultRequests() {
    }

    @Data
    public static class Title {
        @NotBlank(message = "标题不能为空")
        @Size(max = 100, message = "标题不能超过100个字符")
        private String title;
    }

    @Data
    public static class Ask {
        @NotBlank(message = "提问内容不能为空")
        @Size(max = 500, message = "提问内容不能超过500个字符")
        private String content;
        /** 用户手动选择的类别（低置信度时由用户确认），为空时由分类器判断 */
        private String category;
        /** 是否请求大模型润色 */
        private Boolean polish;
    }

    @Data
    public static class FeedbackReq {
        @NotNull(message = "请选择评分")
        @Min(value = 1, message = "评分须为1-5分")
        @Max(value = 5, message = "评分须为1-5分")
        private Integer score;
        @Size(max = 500, message = "评价内容不能超过500个字符")
        private String comment;
    }
}
