package com.legal.consult.entity;

import com.baomidou.mybatisplus.annotation.FieldFill;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

@Data
@TableName("consult_message")
public class ConsultMessage {

    @TableId(type = IdType.AUTO)
    private Long id;
    private Long sessionId;
    /** user：用户提问；assistant：系统答复 */
    private String role;
    /** 提问原文，或四段式答复的 Markdown 全文 */
    private String content;
    /** 分类结果（类别 code） */
    private String category;
    /** 分类后验概率 */
    private Double confidence;
    /** ok：已给出依据；insufficient：依据不足；rejected：非法律问题 */
    private String status;
    /** 引用的条文，形如"劳动合同法-10;劳动合同法-82" */
    private String citations;
    /** 算法服务返回的完整结果（JSON），用于页面展示分类概率与检索得分 */
    private String resultJson;
    /** 业务系统端到端耗时（毫秒） */
    private Integer responseMs;
    /** 算法模块内部耗时（毫秒，保留三位小数） */
    private Double algoMs;
    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createTime;
    @TableField(exist = false)
    private Boolean favorited;
    @TableField(exist = false)
    private Integer myScore;
}
