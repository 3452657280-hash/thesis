package com.legal.consult.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.conditions.update.LambdaUpdateWrapper;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.legal.consult.common.BizException;
import com.legal.consult.dto.ConsultRequests;
import com.legal.consult.dto.FavoriteVO;
import com.legal.consult.entity.ConsultMessage;
import com.legal.consult.entity.ConsultSession;
import com.legal.consult.entity.Favorite;
import com.legal.consult.entity.Feedback;
import com.legal.consult.mapper.ConsultMessageMapper;
import com.legal.consult.mapper.ConsultSessionMapper;
import com.legal.consult.mapper.FavoriteMapper;
import com.legal.consult.mapper.FeedbackMapper;
import com.legal.consult.qa.CategoryRules;
import com.legal.consult.qa.QaEngineClient;
import com.legal.consult.qa.QaProperties;
import com.legal.consult.service.ConsultService;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;

@Slf4j
@Service
public class ConsultServiceImpl implements ConsultService {

    private static final String DEFAULT_TITLE = "新的咨询";

    private final ConsultSessionMapper sessionMapper;
    private final ConsultMessageMapper messageMapper;
    private final FavoriteMapper favoriteMapper;
    private final FeedbackMapper feedbackMapper;
    private final QaEngineClient qaClient;
    private final QaProperties qaProperties;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate transactionTemplate;
    /** 同一会话同一时刻只处理一个问题 */
    private final Set<Long> runningSessions = ConcurrentHashMap.newKeySet();

    public ConsultServiceImpl(ConsultSessionMapper sessionMapper, ConsultMessageMapper messageMapper,
                              FavoriteMapper favoriteMapper, FeedbackMapper feedbackMapper,
                              QaEngineClient qaClient, QaProperties qaProperties, ObjectMapper objectMapper,
                              TransactionTemplate transactionTemplate) {
        this.sessionMapper = sessionMapper;
        this.messageMapper = messageMapper;
        this.favoriteMapper = favoriteMapper;
        this.feedbackMapper = feedbackMapper;
        this.qaClient = qaClient;
        this.qaProperties = qaProperties;
        this.objectMapper = objectMapper;
        this.transactionTemplate = transactionTemplate;
    }

    @Override
    public List<ConsultSession> listSessions(Long uid) {
        return sessionMapper.selectList(new LambdaQueryWrapper<ConsultSession>()
                .eq(ConsultSession::getUserId, uid)
                .orderByDesc(ConsultSession::getUpdateTime)
                .orderByDesc(ConsultSession::getId));
    }

    @Override
    public ConsultSession createSession(Long uid) {
        ConsultSession s = new ConsultSession();
        s.setUserId(uid);
        s.setTitle(DEFAULT_TITLE);
        sessionMapper.insert(s);
        return s;
    }

    @Override
    public void renameSession(Long uid, Long sessionId, String title) {
        ownedSession(uid, sessionId);
        sessionMapper.update(null, new LambdaUpdateWrapper<ConsultSession>()
                .eq(ConsultSession::getId, sessionId)
                .set(ConsultSession::getTitle, title.trim()));
    }

    @Override
    @Transactional
    public void deleteSession(Long uid, Long sessionId) {
        ownedSession(uid, sessionId);
        if (runningSessions.contains(sessionId)) {
            throw new BizException("该会话正在处理问题，请稍后再删除");
        }
        List<Long> ids = messageMapper.selectList(new LambdaQueryWrapper<ConsultMessage>()
                        .select(ConsultMessage::getId).eq(ConsultMessage::getSessionId, sessionId))
                .stream().map(ConsultMessage::getId).toList();
        if (!ids.isEmpty()) {
            favoriteMapper.delete(new LambdaQueryWrapper<Favorite>().in(Favorite::getMessageId, ids));
            feedbackMapper.delete(new LambdaQueryWrapper<Feedback>().in(Feedback::getMessageId, ids));
            messageMapper.delete(new LambdaQueryWrapper<ConsultMessage>().eq(ConsultMessage::getSessionId, sessionId));
        }
        sessionMapper.deleteById(sessionId);
    }

    @Override
    public List<ConsultMessage> listMessages(Long uid, Long sessionId) {
        ownedSession(uid, sessionId);
        List<ConsultMessage> list = messageMapper.selectList(new LambdaQueryWrapper<ConsultMessage>()
                .eq(ConsultMessage::getSessionId, sessionId)
                .orderByAsc(ConsultMessage::getCreateTime)
                .orderByAsc(ConsultMessage::getId));
        if (list.isEmpty()) {
            return list;
        }
        List<Long> ids = list.stream().map(ConsultMessage::getId).toList();
        Set<Long> favIds = favoriteMapper.selectList(new LambdaQueryWrapper<Favorite>()
                        .eq(Favorite::getUserId, uid).in(Favorite::getMessageId, ids))
                .stream().map(Favorite::getMessageId).collect(Collectors.toSet());
        Map<Long, Integer> scores = feedbackMapper.selectList(new LambdaQueryWrapper<Feedback>()
                        .eq(Feedback::getUserId, uid).in(Feedback::getMessageId, ids))
                .stream().collect(Collectors.toMap(Feedback::getMessageId, Feedback::getScore, (a, b) -> b));
        for (ConsultMessage m : list) {
            m.setFavorited(favIds.contains(m.getId()));
            m.setMyScore(scores.get(m.getId()));
        }
        return list;
    }

    @Override
    public Map<String, Object> ask(Long uid, Long sessionId, ConsultRequests.Ask req) {
        ownedSession(uid, sessionId);
        String question = req.getContent().trim();
        String category = req.getCategory() != null && CategoryRules.NAMES.containsKey(req.getCategory())
                && !"general".equals(req.getCategory()) ? req.getCategory() : null;
        boolean polish = qaProperties.isPolishEnabled() && Boolean.TRUE.equals(req.getPolish());
        if (!runningSessions.add(sessionId)) {
            throw new BizException("上一条问题还在处理，请稍候");
        }
        try {
            long start = System.nanoTime();
            Map<String, Object> result = qaClient.ask(question, category, polish);
            int responseMs = (int) Math.max(1, (System.nanoTime() - start) / 1_000_000);
            return transactionTemplate.execute(st -> saveExchange(sessionId, question, result, responseMs));
        } finally {
            runningSessions.remove(sessionId);
        }
    }

    /** 算法服务返回后，在一个事务里保存提问、答复并更新会话。 */
    private Map<String, Object> saveExchange(Long sessionId, String question, Map<String, Object> result, int responseMs) {
        Long userCount = messageMapper.selectCount(new LambdaQueryWrapper<ConsultMessage>()
                .eq(ConsultMessage::getSessionId, sessionId).eq(ConsultMessage::getRole, "user"));
        ConsultMessage userMsg = new ConsultMessage();
        userMsg.setSessionId(sessionId);
        userMsg.setRole("user");
        userMsg.setContent(question);
        messageMapper.insert(userMsg);

        @SuppressWarnings("unchecked")
        Map<String, Object> answer = (Map<String, Object>) result.getOrDefault("answer", Map.of());
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> articles = (List<Map<String, Object>>) result.getOrDefault("articles", List.of());
        String status = String.valueOf(result.getOrDefault("status", "ok"));
        ConsultMessage reply = new ConsultMessage();
        reply.setSessionId(sessionId);
        reply.setRole("assistant");
        reply.setContent(String.valueOf(answer.getOrDefault("markdown", "")));
        reply.setStatus(status);
        reply.setCategory("rejected".equals(status) ? null : (String) result.get("category"));
        reply.setConfidence(result.get("confidence") instanceof Number n ? n.doubleValue() : null);
        reply.setCitations(articles.stream().map(a -> String.valueOf(a.get("id"))).collect(Collectors.joining(";")));
        reply.setResponseMs(responseMs);
        @SuppressWarnings("unchecked")
        Map<String, Object> timings = (Map<String, Object>) result.getOrDefault("timings_ms", Map.of());
        reply.setAlgoMs(timings.get("total") instanceof Number n ? n.doubleValue() : null);
        try {
            reply.setResultJson(objectMapper.writeValueAsString(result));
        } catch (JsonProcessingException e) {
            reply.setResultJson(null);
        }
        messageMapper.insert(reply);

        LambdaUpdateWrapper<ConsultSession> uw = new LambdaUpdateWrapper<ConsultSession>()
                .eq(ConsultSession::getId, sessionId)
                .set(ConsultSession::getUpdateTime, LocalDateTime.now());
        if (reply.getCategory() != null) {
            uw.set(ConsultSession::getCategory, reply.getCategory());
        }
        if (userCount == 0) {
            uw.set(ConsultSession::getTitle, buildTitle(question));
        }
        sessionMapper.update(null, uw);

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("userMessageId", userMsg.getId());
        data.put("messageId", reply.getId());
        data.put("responseMs", responseMs);
        data.put("result", result);
        return data;
    }

    private String buildTitle(String question) {
        String t = question.replaceAll("\\s+", " ").trim();
        if (t.isEmpty()) {
            return DEFAULT_TITLE;
        }
        int end = t.offsetByCodePoints(0, Math.min(20, t.codePointCount(0, t.length())));
        return t.substring(0, end);
    }

    private ConsultSession ownedSession(Long uid, Long sessionId) {
        ConsultSession s = sessionMapper.selectById(sessionId);
        if (s == null || !s.getUserId().equals(uid)) {
            throw new BizException(404, "会话不存在");
        }
        return s;
    }

    private ConsultMessage ownedMessage(Long uid, Long messageId) {
        Long id = messageMapper.selectOwnedMessageId(messageId, uid);
        if (id == null) {
            throw new BizException(404, "消息不存在");
        }
        return messageMapper.selectById(id);
    }

    @Override
    public void addFavorite(Long uid, Long messageId) {
        ownedMessage(uid, messageId);
        Long exists = favoriteMapper.selectCount(new LambdaQueryWrapper<Favorite>()
                .eq(Favorite::getUserId, uid).eq(Favorite::getMessageId, messageId));
        if (exists > 0) {
            return;
        }
        Favorite f = new Favorite();
        f.setUserId(uid);
        f.setMessageId(messageId);
        try {
            favoriteMapper.insert(f);
        } catch (org.springframework.dao.DuplicateKeyException ignored) {
        }
    }

    @Override
    public void removeFavorite(Long uid, Long messageId) {
        favoriteMapper.delete(new LambdaQueryWrapper<Favorite>()
                .eq(Favorite::getUserId, uid).eq(Favorite::getMessageId, messageId));
    }

    @Override
    public List<FavoriteVO> listFavorites(Long uid) {
        return messageMapper.selectFavorites(uid);
    }

    @Override
    public void feedback(Long uid, Long messageId, Integer score, String comment) {
        ConsultMessage m = ownedMessage(uid, messageId);
        if (!"assistant".equals(m.getRole())) {
            throw new BizException("只能评价系统的答复");
        }
        Feedback existing = feedbackMapper.selectOne(new LambdaQueryWrapper<Feedback>()
                .eq(Feedback::getUserId, uid).eq(Feedback::getMessageId, messageId));
        if (existing != null) {
            feedbackMapper.update(null, new LambdaUpdateWrapper<Feedback>()
                    .eq(Feedback::getId, existing.getId())
                    .set(Feedback::getScore, score)
                    .set(Feedback::getComment, comment));
            return;
        }
        Feedback f = new Feedback();
        f.setUserId(uid);
        f.setMessageId(messageId);
        f.setScore(score);
        f.setComment(comment);
        feedbackMapper.insert(f);
    }
}
