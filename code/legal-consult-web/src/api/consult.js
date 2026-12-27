import request from './request'

export const listSessions = () => request.get('/consult/sessions')
export const createSession = () => request.post('/consult/sessions')
export const renameSession = (id, title) => request.put(`/consult/sessions/${id}`, { title })
export const deleteSession = (id) => request.delete(`/consult/sessions/${id}`)
export const listMessages = (id) => request.get(`/consult/sessions/${id}/messages`)
// 提问：后端调用问答算法服务，返回分类概率、检索条文及得分、四段式答复和各阶段耗时
export const askQuestion = (id, data) => request.post(`/consult/sessions/${id}/ask`, data)
export const getConsultOptions = () => request.get('/consult/options')

export const addFavorite = (messageId) => request.post(`/consult/messages/${messageId}/favorite`)
export const removeFavorite = (messageId) => request.delete(`/consult/messages/${messageId}/favorite`)
export const listFavorites = () => request.get('/consult/favorites')
export const sendFeedback = (messageId, data) => request.post(`/consult/messages/${messageId}/feedback`, data)
