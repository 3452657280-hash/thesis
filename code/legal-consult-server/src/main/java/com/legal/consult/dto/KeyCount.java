package com.legal.consult.dto;

import lombok.Data;

/** 分组计数：item 为分组键（类别 code 或答复状态），cnt 为数量。 */
@Data
public class KeyCount {

    private String item;
    private Long cnt;
}
