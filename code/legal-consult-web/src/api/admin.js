import request from './request'

export const listUsers = (params) => request.get('/admin/users', { params })
export const updateUserStatus = (id, status) => request.put(`/admin/users/${id}/status`, { status })
export const resetUserPassword = (id) => request.put(`/admin/users/${id}/reset-password`)

export const listLawyerAudits = (params) => request.get('/admin/lawyers', { params })
export const auditLawyer = (id, data) => request.put(`/admin/lawyers/${id}/audit`, data)

function crud(base) {
  return {
    list: (params) => request.get(`/admin/${base}`, { params }),
    create: (data) => request.post(`/admin/${base}`, data),
    update: (id, data) => request.put(`/admin/${base}/${id}`, data),
    remove: (id) => request.delete(`/admin/${base}/${id}`)
  }
}

export const lawApi = crud('laws')
export const noticeApi = crud('notices')

export const listConsults = (params) => request.get('/admin/consults', { params })
export const getStats = () => request.get('/admin/stats')

// 算法管理：模型信息、问答调试、评估报告、重建索引
export const getQaHealth = () => request.get('/admin/qa/health')
export const getQaInfo = () => request.get('/admin/qa/info')
export const debugQa = (data) => request.post('/admin/qa/debug', data)
export const getQaEval = () => request.get('/admin/qa/eval')
export const rebuildQa = () => request.post('/admin/qa/rebuild', null, { timeout: 120000 })
