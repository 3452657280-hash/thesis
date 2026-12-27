package com.legal.consult.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
import com.legal.consult.common.BizException;
import com.legal.consult.common.PageQuery;
import com.legal.consult.common.PageResult;
import com.legal.consult.dto.AdminConsultVO;
import com.legal.consult.dto.AdminRequests;
import com.legal.consult.dto.DailyCount;
import com.legal.consult.dto.KeyCount;
import com.legal.consult.dto.ScoreCount;
import com.legal.consult.entity.ConsultMessage;
import com.legal.consult.entity.ConsultSession;
import com.legal.consult.entity.LawArticle;
import com.legal.consult.entity.LawyerProfile;
import com.legal.consult.entity.Notice;
import com.legal.consult.entity.SysUser;
import com.legal.consult.mapper.ConsultMessageMapper;
import com.legal.consult.mapper.ConsultSessionMapper;
import com.legal.consult.mapper.FeedbackMapper;
import com.legal.consult.mapper.LawArticleMapper;
import com.legal.consult.mapper.LawyerProfileMapper;
import com.legal.consult.mapper.NoticeMapper;
import com.legal.consult.mapper.SysUserMapper;
import com.legal.consult.service.AdminService;
import com.legal.consult.service.PublicService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import com.legal.consult.qa.CategoryRules;
import com.legal.consult.qa.QaEngineClient;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.core.task.TaskExecutor;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Slf4j
@Service
@RequiredArgsConstructor
public class AdminServiceImpl implements AdminService {

    private final SysUserMapper userMapper;
    private final LawyerProfileMapper lawyerProfileMapper;
    private final LawArticleMapper lawMapper;
    private final NoticeMapper noticeMapper;
    private final ConsultSessionMapper sessionMapper;
    private final ConsultMessageMapper messageMapper;
    private final FeedbackMapper feedbackMapper;
    private final PasswordEncoder passwordEncoder;
    private final PublicService publicService;
    private final QaEngineClient qaClient;
    @Qualifier("qaExecutor")
    private final TaskExecutor qaExecutor;

    @Override
    public PageResult<SysUser> pageUsers(String keyword, String role, Integer page, Integer size) {
        LambdaQueryWrapper<SysUser> qw = new LambdaQueryWrapper<SysUser>()
                .eq(StringUtils.hasText(role), SysUser::getRole, role);
        if (StringUtils.hasText(keyword)) {
            String k = keyword.trim();
            qw.and(w -> w.like(SysUser::getUsername, k).or().like(SysUser::getNickname, k).or().like(SysUser::getPhone, k));
        }
        qw.orderByDesc(SysUser::getId);
        return PageResult.of(userMapper.selectPage(PageQuery.of(page, size), qw));
    }

    @Override
    public void updateUserStatus(Long operatorId, Long userId, Integer status) {
        SysUser u = requireUser(userId);
        if ("ADMIN".equals(u.getRole()) && status == 0) {
            throw new BizException("不能禁用管理员账号");
        }
        if (u.getId().equals(operatorId)) {
            throw new BizException("不能修改自己的状态");
        }
        userMapper.update(null, new LambdaUpdateWrapper<SysUser>()
                .eq(SysUser::getId, userId)
                .set(SysUser::getStatus, status)
                .set(SysUser::getUpdateTime, LocalDateTime.now()));
    }

    @Override
    public void resetPassword(Long userId) {
        requireUser(userId);
        userMapper.update(null, new LambdaUpdateWrapper<SysUser>()
                .eq(SysUser::getId, userId)
                .set(SysUser::getPassword, passwordEncoder.encode("123456"))
                .set(SysUser::getUpdateTime, LocalDateTime.now()));
    }

    private SysUser requireUser(Long userId) {
        SysUser u = userMapper.selectById(userId);
        if (u == null) {
            throw new BizException(404, "用户不存在");
        }
        return u;
    }

    @Override
    public List<LawyerProfile> listLawyers(Integer auditStatus) {
        return lawyerProfileMapper.selectWithUser(auditStatus);
    }

    @Override
    public void audit(Long profileId, AdminRequests.Audit req) {
        if (lawyerProfileMapper.selectById(profileId) == null) {
            throw new BizException(404, "律师资质信息不存在");
        }
        if (req.getAuditStatus() == 2 && !StringUtils.hasText(req.getAuditRemark())) {
            throw new BizException("驳回时请填写审核意见");
        }
        lawyerProfileMapper.update(null, new LambdaUpdateWrapper<LawyerProfile>()
                .eq(LawyerProfile::getId, profileId)
                .set(LawyerProfile::getAuditStatus, req.getAuditStatus())
                .set(LawyerProfile::getAuditRemark, req.getAuditRemark()));
    }

    @Override
    public PageResult<LawArticle> pageLaws(String keyword, String lawName, String category, Integer page, Integer size) {
        return publicService.pageLaws(keyword, lawName, category, page, size);
    }

    @Override
    public LawArticle getLaw(Long id) {
        LawArticle a = lawMapper.selectById(id);
        if (a == null) {
            throw new BizException(404, "法条不存在");
        }
        return a;
    }

    @Override
    public void saveLaw(Long id, AdminRequests.Law req) {
        String lawName = req.getLawName().trim();
        Integer num = CategoryRules.articleNum(req.getArticleNo().trim());
        if (num == null || num <= 0 || num > 9999) {
            throw new BizException("条号格式应为“第X条”，例如“第八十二条”");
        }
        // 统一写成中文数字（“第10条”保存为“第十条”），与条文原文和算法模块一致
        String articleNo = CategoryRules.articleLabel(num);
        Long dup = lawMapper.selectCount(new LambdaQueryWrapper<LawArticle>()
                .eq(LawArticle::getLawName, lawName).eq(LawArticle::getArticleNum, num)
                .ne(id != null, LawArticle::getId, id));
        if (dup > 0) {
            throw new BizException("该法律中已存在" + articleNo);
        }
        String category = CategoryRules.label(lawName, req.getChapter());
        if (id == null) {
            LawArticle a = new LawArticle();
            a.setLawName(lawName);
            a.setChapter(req.getChapter());
            a.setArticleNo(articleNo);
            a.setArticleNum(num);
            a.setContent(req.getContent());
            a.setCategory(category);
            a.setEffectiveDate(req.getEffectiveDate());
            lawMapper.insert(a);
        } else {
            getLaw(id);
            lawMapper.update(null, new LambdaUpdateWrapper<LawArticle>()
                    .eq(LawArticle::getId, id)
                    .set(LawArticle::getLawName, lawName)
                    .set(LawArticle::getChapter, req.getChapter())
                    .set(LawArticle::getArticleNo, articleNo)
                    .set(LawArticle::getArticleNum, num)
                    .set(LawArticle::getContent, req.getContent())
                    .set(LawArticle::getCategory, category)
                    .set(LawArticle::getEffectiveDate, req.getEffectiveDate()));
        }
        rebuildLater();
    }

    @Override
    public void deleteLaw(Long id) {
        getLaw(id);
        lawMapper.deleteById(id);
        rebuildLater();
    }

    /** 条文变动后在后台线程重建算法索引，不阻塞管理员的保存操作；失败只记日志，可在算法管理页手动重建。 */
    private void rebuildLater() {
        qaExecutor.execute(() -> {
            try {
                rebuildQaIndex();
            } catch (Exception e) {
                log.warn("条文变动后重建算法索引失败：{}", e.getMessage());
            }
        });
    }

    @Override
    public Map<String, Object> rebuildQaIndex() {
        List<Map<String, Object>> list = new ArrayList<>();
        for (LawArticle a : lawMapper.selectList(new LambdaQueryWrapper<LawArticle>()
                .orderByAsc(LawArticle::getLawName).orderByAsc(LawArticle::getArticleNum))) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("law", a.getLawName());
            m.put("article_no", a.getArticleNo());
            m.put("num", a.getArticleNum());
            m.put("chapter", a.getChapter() == null ? "" : a.getChapter());
            m.put("text", a.getContent());
            m.put("category", a.getCategory());
            list.add(m);
        }
        return qaClient.rebuild(list);
    }

    @Override
    public List<Notice> listNotices() {
        return publicService.notices();
    }

    @Override
    public Notice getNotice(Long id) {
        Notice n = noticeMapper.selectById(id);
        if (n == null) {
            throw new BizException(404, "公告不存在");
        }
        return n;
    }

    @Override
    public void saveNotice(Long id, AdminRequests.NoticeReq req) {
        if (id == null) {
            Notice n = new Notice();
            n.setTitle(req.getTitle().trim());
            n.setContent(req.getContent());
            n.setPublishTime(LocalDateTime.now());
            noticeMapper.insert(n);
            return;
        }
        getNotice(id);
        noticeMapper.update(null, new LambdaUpdateWrapper<Notice>()
                .eq(Notice::getId, id)
                .set(Notice::getTitle, req.getTitle().trim())
                .set(Notice::getContent, req.getContent()));
    }

    @Override
    public void deleteNotice(Long id) {
        getNotice(id);
        noticeMapper.deleteById(id);
    }

    @Override
    public PageResult<AdminConsultVO> pageConsults(Integer page, Integer size) {
        return PageResult.of(messageMapper.selectAdminConsults(PageQuery.of(page, size)));
    }

    @Override
    public Map<String, Object> stats() {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("userCount", userMapper.selectCount(new LambdaQueryWrapper<SysUser>().eq(SysUser::getRole, "USER")));
        m.put("lawyerCount", userMapper.selectCount(new LambdaQueryWrapper<SysUser>().eq(SysUser::getRole, "LAWYER")));
        m.put("sessionCount", sessionMapper.selectCount(new LambdaQueryWrapper<ConsultSession>()));
        m.put("questionCount", messageMapper.selectCount(new LambdaQueryWrapper<ConsultMessage>().eq(ConsultMessage::getRole, "user")));
        Double avgScore = feedbackMapper.selectAvgScore();
        // 还没有评价时返回 null，前端显示“暂无”，不把 0 分当成平均分
        m.put("avgScore", avgScore == null ? null : round1(avgScore));
        m.put("avgResponseMs", round1(messageMapper.selectAvgResponseMs()));

        LocalDate today = LocalDate.now();
        LocalDate first = today.minusDays(13);
        Map<LocalDate, Long> counts = new HashMap<>();
        for (DailyCount dc : messageMapper.selectDailyQuestions(first.atStartOfDay())) {
            if (dc.getStatDate() != null) {
                counts.merge(dc.getStatDate(), dc.getCnt() == null ? 0 : dc.getCnt(), Long::sum);
            }
        }
        List<Map<String, Object>> daily = new ArrayList<>();
        for (int i = 0; i < 14; i++) {
            LocalDate d = first.plusDays(i);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("date", d.toString());
            item.put("count", counts.getOrDefault(d, 0L));
            daily.add(item);
        }
        m.put("dailyQuestions", daily);

        Map<Integer, Long> scoreMap = new HashMap<>();
        for (ScoreCount sc : feedbackMapper.selectScoreCounts()) {
            if (sc.getScore() != null) {
                scoreMap.put(sc.getScore(), sc.getCnt() == null ? 0 : sc.getCnt());
            }
        }
        List<Map<String, Object>> dist = new ArrayList<>();
        for (int s = 1; s <= 5; s++) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("score", s);
            item.put("count", scoreMap.getOrDefault(s, 0L));
            dist.add(item);
        }
        m.put("scoreDistribution", dist);

        Map<String, Long> catMap = new HashMap<>();
        for (KeyCount kc : messageMapper.selectCategoryCounts()) {
            catMap.merge(kc.getItem() == null ? "rejected" : kc.getItem(), kc.getCnt() == null ? 0L : kc.getCnt(), Long::sum);
        }
        List<Map<String, Object>> cats = new ArrayList<>();
        for (Map.Entry<String, String> e : CategoryRules.NAMES.entrySet()) {
            if ("general".equals(e.getKey())) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("category", e.getKey());
            item.put("name", e.getValue());
            item.put("count", catMap.getOrDefault(e.getKey(), 0L));
            cats.add(item);
        }
        m.put("categoryDistribution", cats);

        Map<String, Object> statusMap = new LinkedHashMap<>();
        statusMap.put("ok", 0L);
        statusMap.put("insufficient", 0L);
        statusMap.put("rejected", 0L);
        for (KeyCount kc : messageMapper.selectStatusCounts()) {
            if (kc.getItem() != null) {
                statusMap.put(kc.getItem(), kc.getCnt() == null ? 0L : kc.getCnt());
            }
        }
        m.put("statusDistribution", statusMap);
        Double algo = messageMapper.selectAvgAlgoMs();
        m.put("avgAlgoMs", algo == null ? 0.0 : BigDecimal.valueOf(algo).setScale(3, RoundingMode.HALF_UP).doubleValue());
        return m;
    }

    private static double round1(Double v) {
        if (v == null || v.isNaN()) {
            return 0.0;
        }
        return BigDecimal.valueOf(v).setScale(1, RoundingMode.HALF_UP).doubleValue();
    }
}
