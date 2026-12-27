package com.legal.consult.qa;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 问题类别与条文归类规则，与算法模块 qa/categories.py 保持一致。
 * 管理员新增或修改条文时，按"法律名称 + 所在编章"给条文打上类别标签。
 */
public final class CategoryRules {

    public static final Map<String, String> NAMES = new LinkedHashMap<>();

    static {
        NAMES.put("labor", "劳动");
        NAMES.put("consumer", "消费");
        NAMES.put("contract", "合同借贷");
        NAMES.put("traffic", "交通事故");
        NAMES.put("family", "婚姻家庭");
        NAMES.put("general", "其他");
    }

    private CategoryRules() {
    }

    public static String label(String lawName, String chapter) {
        String law = lawName == null ? "" : lawName.trim();
        String ch = chapter == null ? "" : chapter.replace(" ", "");
        switch (law) {
            case "中华人民共和国劳动法", "中华人民共和国劳动合同法", "中华人民共和国劳动争议调解仲裁法" -> {
                return "labor";
            }
            case "中华人民共和国消费者权益保护法" -> {
                return "consumer";
            }
            case "中华人民共和国道路交通安全法" -> {
                return "traffic";
            }
            case "中华人民共和国民法典" -> {
                if (ch.contains("合同编") || ch.startsWith("第三编合同")) {
                    return "contract";
                }
                if (ch.contains("婚姻家庭") || ch.contains("第六编继承")) {
                    return "family";
                }
                if (ch.contains("侵权责任")) {
                    if (ch.contains("机动车交通事故责任") || ch.contains("损害赔偿")) {
                        return "traffic";
                    }
                    return ch.contains("产品责任") ? "consumer" : "general";
                }
                if (ch.contains("总则") && ch.contains("诉讼时效")) {
                    return "contract";
                }
                return "general";
            }
            default -> {
                return "general";
            }
        }
    }

    /** "第一千零六十三条" -> 1063，解析失败返回 null。 */
    public static Integer articleNum(String articleNo) {
        if (articleNo == null) {
            return null;
        }
        String s = articleNo.trim();
        if (s.startsWith("第")) {
            s = s.substring(1);
        }
        if (s.endsWith("条")) {
            s = s.substring(0, s.length() - 1);
        }
        if (s.isEmpty()) {
            return null;
        }
        if (s.chars().allMatch(Character::isDigit)) {
            // 条号最多四位（1~9999）；过长的数字按格式错误处理，避免 parseInt 溢出
            return s.length() <= 4 ? Integer.parseInt(s) : null;
        }
        int total = 0;
        int num = 0;
        for (char c : s.toCharArray()) {
            int d = "零一二三四五六七八九".indexOf(c);
            if (c == '〇') {
                d = 0;
            }
            if (d >= 0) {
                num = d;
            } else if (c == '十' || c == '百' || c == '千') {
                int unit = c == '十' ? 10 : c == '百' ? 100 : 1000;
                total += (num == 0 ? 1 : num) * unit;
                num = 0;
            } else {
                return null;
            }
        }
        return total + num;
    }

    /** 1063 -> "第一千零六十三条"，与条文原文和算法模块的条号写法一致。 */
    public static String articleLabel(int n) {
        if (n <= 0 || n > 9999) {
            throw new IllegalArgumentException("条号超出范围：" + n);
        }
        String digits = "零一二三四五六七八九";
        String[] units = {"", "十", "百", "千"};
        String s = String.valueOf(n);
        StringBuilder sb = new StringBuilder("第");
        boolean zero = false;
        for (int i = 0; i < s.length(); i++) {
            int d = s.charAt(i) - '0';
            int pos = s.length() - 1 - i;
            if (d == 0) {
                zero = true;
                continue;
            }
            if (zero && sb.length() > 1) {
                sb.append('零');
            }
            zero = false;
            // 十一到十九开头不写“一”：第十一条，而不是第一十一条
            if (!(d == 1 && pos == 1 && sb.length() == 1)) {
                sb.append(digits.charAt(d));
            }
            sb.append(units[pos]);
        }
        return sb.append('条').toString();
    }
}
