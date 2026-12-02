export function personalQrUrl(router, attemptId, code) {
  const { href } = router.resolve({ name: 'personal-attempt', params: { id: attemptId }, hash: `#${code}` })
  return new URL(href, window.location.origin).href
}
