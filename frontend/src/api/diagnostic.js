import { http } from 'sk-ui'

const get = async (url, config) => (await http.get(url, config)).data
const post = async (url, body) => (await http.post(url, body)).data
const put = async (url, body) => (await http.put(url, body)).data
const patch = async (url, body) => (await http.patch(url, body)).data

// Ученик
export const myAttempts = () => get('/v1/my/attempts')
export const myAttempt = (id) => get(`/v1/my/attempts/${id}`)
export const startAttempt = (id, birthDate = null) => post(`/v1/my/attempts/${id}/start`, { birth_date: birthDate })
export const saveAnswer = (id, questionId, answer) => put(`/v1/my/attempts/${id}/answers/${questionId}`, answer)
export const submitAttempt = (id) => http.post(`/v1/my/attempts/${id}/submit`)
export const guestAttempt = (token) => get(`/v1/public/assignments/${token}`)
export const startGuestAttempt = (token, body) => post(`/v1/public/assignments/${token}/start`, body)
export const saveGuestAnswer = (token, questionId, answer) => put(`/v1/public/assignments/${token}/answers/${questionId}`, answer)
export const submitGuestAttempt = (token) => http.post(`/v1/public/assignments/${token}/submit`)
const personalPath = (id) => `/v1/personal-attempts/${id}`
export const personalAttempt = (id) => get(personalPath(id))
export const redeemPersonalAttempt = (id, code) => post(`${personalPath(id)}/redeem`, { code })
export const startPersonalAttempt = (id, birthDate) => post(`${personalPath(id)}/start`, { birth_date: birthDate })
export const savePersonalAnswer = (id, questionId, answer) => put(`${personalPath(id)}/answers/${questionId}`, answer)
export const submitPersonalAttempt = (id) => http.post(`${personalPath(id)}/submit`)

// Психологическая служба
export const listTests = () => get('/v1/tests')
export const listClasses = () => get('/v1/classes')
export const listParticipants = (params, signal) => get('/v1/participants', { params, signal })
export const setBirthDate = (personId, birthDate) => put(`/v1/persons/${personId}/birth-date`, { birth_date: birthDate })
export const listAssignments = () => get('/v1/assignments')
export const createAssignment = (body) => post('/v1/assignments', body)
export const getAssignment = (id) => get(`/v1/assignments/${id}`)
export const issuePrintCodes = (id) => post(`/v1/assignments/${id}/personal-access`)
export const updateAssignment = (id, body) => patch(`/v1/assignments/${id}`, body)
export const deleteAssignment = (id) => http.delete(`/v1/assignments/${id}`)
export const syncAssignment = (id) => post(`/v1/assignments/${id}/sync`)
export const addStudents = (id, personIds) => post(`/v1/assignments/${id}/students`, { person_ids: personIds })
export const recalculateAssignment = (id) => post(`/v1/assignments/${id}/recalculate`)
export const exportUrl = (id) => `/api/v1/assignments/${id}/export.xlsx`
export const getAttempt = (id) => get(`/v1/attempts/${id}`)
export const setAttemptBirthDate = (id, birthDate) => put(`/v1/attempts/${id}/birth-date`, { birth_date: birthDate })
export const recalculateAttempt = (id) => post(`/v1/attempts/${id}/recalculate`)
export const deleteAttempt = (id) => http.delete(`/v1/attempts/${id}`)
export const issuePersonalAccess = (id) => post(`/v1/attempts/${id}/personal-access`)
export const revokePersonalAccess = (id) => http.delete(`/v1/attempts/${id}/personal-access`)

// Администратор
export const listPsychologists = () => get('/v1/psychologists')
export const setPsychologists = (personIds) => put('/v1/psychologists', { person_ids: personIds })
export const getPerson = (id) => get(`/v1/persons/${id}`)
export const updatePerson = (id, body) => patch(`/v1/persons/${id}`, body)
export const searchEmployees = (q) => get('/v1/directory/employees', { params: { q } })

// Администратор: методики и скрипты расчёта
export const listAdminTests = () => get('/v1/admin/tests')
export const getAdminTest = (id) => get(`/v1/admin/tests/${id}`)
export const createTest = (body) => post('/v1/admin/tests', body)
export const copyTest = (id, body) => post(`/v1/admin/tests/${id}/copy`, body)
export const getTestContent = (id) => get(`/v1/admin/tests/${id}/content`)
export const saveTestContent = (id, body) => put(`/v1/admin/tests/${id}/content`, body)
export const createScale = (testId, body) => post(`/v1/admin/tests/${testId}/scales`, body)
export const saveScale = (testId, scaleId, body) => put(`/v1/admin/tests/${testId}/scales/${scaleId}`, body)
export const getTestReadiness = (id) => get(`/v1/admin/tests/${id}/readiness`)
export const getTestPreview = (id) => get(`/v1/admin/tests/${id}/preview`)
export const previewResult = (id, body) => post(`/v1/admin/tests/${id}/preview/result`, body)
export const importTest = (test, replace = false) => post('/v1/admin/tests/import', { test, replace })
export const exportTest = (id) => get(`/v1/admin/tests/${id}/export`)
export const patchAdminTest = (id, body) => patch(`/v1/admin/tests/${id}`, body)
export const deleteAdminTest = (id) => http.delete(`/v1/admin/tests/${id}`)
export const saveTestScript = (id, script) => put(`/v1/admin/tests/${id}/script`, { script })
export const getSampleInput = (id, mode) => get(`/v1/admin/tests/${id}/sample-input`, { params: { mode } })
export const runTestScript = (id, script, input) => post(`/v1/admin/tests/${id}/run`, { script, input })
