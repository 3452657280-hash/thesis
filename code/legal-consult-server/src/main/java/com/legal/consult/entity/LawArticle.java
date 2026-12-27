package com.legal.consult.entity;

import com.baomidou.mybatisplus.annotation.FieldFill;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.fasterxml.jackson.annotation.JsonFormat;
import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
@TableName("law_article")
public class LawArticle {

    @TableId(type = IdType.AUTO)
    private Long id;
    private String lawName;
    /** 所在编/分编/章/节，用"·"连接 */
    private String chapter;
    private String articleNo;
    /** 条号的数字形式，用于排序和与算法模块对齐 */
    private Integer articleNum;
    private String content;
    /** 所属问题类别：labor/consumer/contract/traffic/family，不属于五类的为 general */
    private String category;
    @JsonFormat(pattern = "yyyy-MM-dd")
    private LocalDate effectiveDate;
    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createTime;
}
