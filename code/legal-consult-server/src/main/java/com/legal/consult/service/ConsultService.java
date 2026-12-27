package com.legal.consult.service;

import com.legal.consult.dto.ConsultRequests;
import com.legal.consult.dto.FavoriteVO;
import com.legal.consult.entity.ConsultMessage;
import com.legal.consult.entity.ConsultSession;

import java.util.List;
import java.util.Map;

public interface ConsultService {

    List<ConsultSession> listSessions(Long uid);

    ConsultSession createSession(Long uid);

    void renameSession(Long uid, Long sessionId, String title);

    void deleteSession(Long uid, Long sessionId);

    List<ConsultMessage> listMessages(Long uid, Long sessionId);

    /** 提问：调用问答算法服务，保存提问与答复，返回结构化结果。 */
    Map<String, Object> ask(Long uid, Long sessionId, ConsultRequests.Ask req);

    void addFavorite(Long uid, Long messageId);

    void removeFavorite(Long uid, Long messageId);

    List<FavoriteVO> listFavorites(Long uid);

    void feedback(Long uid, Long messageId, Integer score, String comment);
}
