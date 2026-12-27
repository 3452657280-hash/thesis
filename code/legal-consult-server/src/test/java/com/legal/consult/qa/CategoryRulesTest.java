package com.legal.consult.qa;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class CategoryRulesTest {

    @ParameterizedTest
    @CsvSource({"1,第一条", "10,第十条", "11,第十一条", "20,第二十条", "101,第一百零一条",
            "110,第一百一十条", "1063,第一千零六十三条", "1260,第一千二百六十条"})
    void articleNumberRoundTrip(int n, String label) {
        assertEquals(label, CategoryRules.articleLabel(n));
        assertEquals(n, CategoryRules.articleNum(label));
    }

    @Test
    void arabicDigitsAreAccepted() {
        assertEquals(10, CategoryRules.articleNum("第10条"));
        assertNull(CategoryRules.articleNum("第X条"));
        // 超过四位的数字按格式错误处理，不能因为 parseInt 溢出变成系统异常
        assertNull(CategoryRules.articleNum("第99999999999条"));
    }

    @Test
    void categoryFollowsLawAndChapter() {
        assertEquals("labor", CategoryRules.label("中华人民共和国劳动合同法", "第二章 劳动合同的订立"));
        assertEquals("consumer", CategoryRules.label("中华人民共和国消费者权益保护法", null));
        assertEquals("traffic", CategoryRules.label("中华人民共和国道路交通安全法", "第五章 交通事故处理"));
        assertEquals("contract", CategoryRules.label("中华人民共和国民法典", "第三编 合同·第二分编 典型合同·第十二章 借款合同"));
        assertEquals("family", CategoryRules.label("中华人民共和国民法典", "第五编 婚姻家庭·第三章 家庭关系"));
        assertEquals("traffic", CategoryRules.label("中华人民共和国民法典", "第七编 侵权责任·第五章 机动车交通事故责任"));
        assertEquals("general", CategoryRules.label("中华人民共和国民法典", "第二编 物权·第一分编 通则"));
    }
}
